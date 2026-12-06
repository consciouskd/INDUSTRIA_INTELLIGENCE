"""Tests for PostgreSQL persistence of Research Canvas workspace, pins, compares & promotion."""

from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.exc import OperationalError

from app.core.config import get_settings
from app.db.session import create_session_factory
from app.main import app
from app.models.entities import (
    AuditEventORM,
    CompareSelectionORM,
    OpportunityORM,
    OpportunityScoreORM,
    PinnedEvidenceORM,
    ResearchHistoryORM,
    ResearchNoteORM,
)
from app.providers.base import MockModelProvider
from app.schemas.domain import PromoteCandidateRequest, ResearchNoteCreate
from app.services.research_canvas import answer_research_question
from app.services.research_store import (
    create_note_in_db,
    get_opportunity_detail_from_db,
    list_compare_selection_from_db,
    list_notes_from_db,
    list_opportunities_from_db,
    list_pinned_findings_from_db,
    list_research_history_from_db,
    pin_finding_in_db,
    promote_finding_to_candidate_in_db,
    replace_compare_selection_in_db,
    save_research_history_in_db,
)

client = TestClient(app)


def _get_postgres_url_or_skip() -> str:
    url = get_settings().database_url
    if not url.startswith("postgresql"):
        pytest.skip("DATABASE_URL is not configured for PostgreSQL.")
    factory = create_session_factory(url)
    try:
        with factory() as db:
            db.execute(text("SELECT 1"))
    except OperationalError:
        pytest.skip("PostgreSQL container is not reachable.")
    finally:
        factory.kw["bind"].dispose()
    return url


def test_workspace_pins_compare_notes_history_and_isolation_via_api() -> None:
    headers_a = {"X-Workspace-Id": "analyst-alpha"}
    headers_b = {"X-Workspace-Id": "analyst-beta"}

    # Anchor opportunities load cleanly for any workspace
    opps = client.get("/api/v1/opportunities", headers=headers_a)
    assert opps.status_code == 200
    assert len(opps.json()) >= 3

    # Pinning a finding persists and is idempotent on duplicate POST
    pin1 = client.post(
        "/api/v1/research/pins/find-demo-004",
        json={"note": "Primary LFP relithiation claim"},
        headers=headers_a,
    )
    assert pin1.status_code == 201
    pin2 = client.post(
        "/api/v1/research/pins/find-demo-004",
        json={"note": "Updated note"},
        headers=headers_a,
    )
    assert pin2.status_code == 201
    assert pin2.json()["pin_id"] == pin1.json()["pin_id"]
    assert pin2.json()["note"] == "Updated note"

    # Workspace B cannot see Workspace A's pins
    assert len(client.get("/api/v1/research/pins", headers=headers_a).json()) == 1
    assert client.get("/api/v1/research/pins", headers=headers_b).json() == []

    # Invalid finding pin fails with 404
    assert client.post("/api/v1/research/pins/does-not-exist", headers=headers_a).status_code == 404

    # Compare selection persists up to 3 IDs and rejects unknown IDs
    bad_cmp = client.put(
        "/api/v1/research/compare",
        json={"opportunity_ids": ["opp-lfp-direct-cathode", "missing-opp"]},
        headers=headers_a,
    )
    assert bad_cmp.status_code == 400

    good_cmp = client.put(
        "/api/v1/research/compare",
        json={"opportunity_ids": ["opp-lfp-direct-cathode", "opp-li-blackmass-hydromet"]},
        headers=headers_a,
    )
    assert good_cmp.status_code == 200
    assert client.get("/api/v1/research/compare", headers=headers_a).json()["opportunity_ids"] == [
        "opp-lfp-direct-cathode",
        "opp-li-blackmass-hydromet",
    ]
    assert client.get("/api/v1/research/compare", headers=headers_b).json()["opportunity_ids"] == []

    # Ask Industria logs Q&A history per workspace
    ask_res = client.post(
        "/api/v1/research/ask",
        json={"question": "Compare LiFePO4 direct relithiation lithium recovery claims"},
        headers=headers_a,
    )
    assert ask_res.status_code == 200
    hist_a = client.get("/api/v1/research/history", headers=headers_a).json()
    assert len(hist_a) == 1
    assert hist_a[0]["evidence_status"] == "grounded"
    assert client.get("/api/v1/research/history", headers=headers_b).json() == []

    # Candidate promotion creates owner-scoped opportunity invisible to Workspace B
    promo = client.post(
        "/api/v1/research/promote-candidate",
        json={
            "finding_id": "find-demo-006",
            "title": "Workspace Alpha Solar Cullet Plant",
            "sector": "Green Energy & Circular Economy",
            "rationale": "Verified utility cluster density supports feasibility study.",
        },
        headers=headers_a,
    )
    assert promo.status_code == 201
    cand_id = promo.json()["candidate"]["opportunity_id"]

    ids_a = {
        item["opportunity_id"]
        for item in client.get("/api/v1/opportunities", headers=headers_a).json()
    }
    ids_b = {
        item["opportunity_id"]
        for item in client.get("/api/v1/opportunities", headers=headers_b).json()
    }
    assert cand_id in ids_a
    assert cand_id not in ids_b
    assert client.get(f"/api/v1/opportunities/{cand_id}", headers=headers_a).status_code == 200
    assert client.get(f"/api/v1/opportunities/{cand_id}", headers=headers_b).status_code == 404

    # Unpin works cleanly
    unpin = client.delete("/api/v1/research/pins/find-demo-004", headers=headers_a)
    assert unpin.status_code == 200
    assert unpin.json()["unpinned"] is True
    assert client.get("/api/v1/research/pins", headers=headers_a).json() == []


def test_postgres_workspace_restart_survival_and_rollback() -> None:
    pg_url = _get_postgres_url_or_skip()
    owner_id = f"pg-restart-{uuid4().hex[:8]}"
    created_opp_ids: list[str] = []

    factory_1 = create_session_factory(pg_url)
    try:
        with factory_1() as db:
            # 1. Seed & create note, pin, compare selection, Q&A history, promoted candidate
            note = create_note_in_db(
                db,
                ResearchNoteCreate(
                    title="Restart Verification Note",
                    body="Verifying PostgreSQL durability across engine restart.",
                    pinned_finding_ids=["find-demo-004"],
                    opportunity_id="opp-lfp-direct-cathode",
                ),
                owner_id=owner_id,
            )
            pin = pin_finding_in_db(db, "find-demo-005", owner_id=owner_id)
            replace_compare_selection_in_db(
                db,
                ["opp-lfp-direct-cathode", "opp-solar-pv-recovery"],
                owner_id=owner_id,
            )
            ask_resp = answer_research_question(
                "What is India HS 8507 dependency on China?",
                provider=MockModelProvider(),
                db=db,
            )
            save_research_history_in_db(
                db,
                question="What is India HS 8507 dependency on China?",
                opportunity_id=None,
                response=ask_resp,
                owner_id=owner_id,
            )
            promo = promote_finding_to_candidate_in_db(
                db,
                PromoteCandidateRequest(
                    finding_id="find-demo-006",
                    title="Postgres Restart Survival Candidate",
                    sector="Green Energy & Circular Economy",
                    rationale="Durable candidate persistence verification across backend restart.",
                ),
                owner_id=owner_id,
            )
            created_opp_ids.append(promo.candidate.opportunity_id)

            # 2. Verify transaction rollback when invalid compare opportunity_id is supplied
            with pytest.raises(ValueError):
                replace_compare_selection_in_db(
                    db,
                    ["opp-lfp-direct-cathode", "nonexistent-opp-id"],
                    owner_id=owner_id,
                )
    finally:
        # Simulate full backend process restart by disposing connection pool/engine
        factory_1.kw["bind"].dispose()

    factory_2 = create_session_factory(pg_url)
    try:
        with factory_2() as db:
            notes = list_notes_from_db(db, owner_id=owner_id)
            pins = list_pinned_findings_from_db(db, owner_id=owner_id)
            compare = list_compare_selection_from_db(db, owner_id=owner_id)
            history = list_research_history_from_db(db, owner_id=owner_id)
            opps = list_opportunities_from_db(db, owner_id=owner_id)
            cand_detail = get_opportunity_detail_from_db(
                db, created_opp_ids[0], owner_id=owner_id
            )

            assert any(n.note_id == note.note_id for n in notes)
            assert any(p.pin_id == pin.pin_id and p.finding is not None for p in pins)
            # Rollback preserved previous valid compare selection!
            assert compare.opportunity_ids == [
                "opp-lfp-direct-cathode",
                "opp-solar-pv-recovery",
            ]
            assert len(history) == 1
            assert history[0].evidence_status == "grounded"
            assert any(o.opportunity_id == created_opp_ids[0] for o in opps)
            assert cand_detail is not None
            assert cand_detail.score.status == "insufficient_evidence"
            assert cand_detail.audit_events[0].action == "candidate_promoted_from_canvas"
    finally:
        # Clean up synthetic test records from PostgreSQL
        with factory_2() as db:
            db.query(PinnedEvidenceORM).filter(PinnedEvidenceORM.owner_id == owner_id).delete()
            db.query(CompareSelectionORM).filter(CompareSelectionORM.owner_id == owner_id).delete()
            db.query(ResearchNoteORM).filter(ResearchNoteORM.owner_id == owner_id).delete()
            db.query(ResearchHistoryORM).filter(ResearchHistoryORM.owner_id == owner_id).delete()
            for oid in created_opp_ids:
                db.query(AuditEventORM).filter(AuditEventORM.entity_id == oid).delete()
                db.query(OpportunityScoreORM).filter(
                    OpportunityScoreORM.opportunity_id == oid
                ).delete()
                db.query(OpportunityORM).filter(OpportunityORM.opportunity_id == oid).delete()
            db.commit()
        factory_2.kw["bind"].dispose()
