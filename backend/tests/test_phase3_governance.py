"""Tests for Phase 3 Milestone 3A: finding review, dedup, approval gates & weight scenarios."""

from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.exc import OperationalError

from app.core.config import get_settings
from app.db.session import create_session_factory
from app.main import app
from app.models.entities import AuditEventORM, OpportunityORM, OpportunityScoreORM
from app.schemas.domain import (
    FindingReviewRequest,
    OpportunityApprovalRequest,
    PromoteCandidateRequest,
)
from app.services.governance import (
    ApprovalGateBlockedError,
    review_finding_in_db,
    review_opportunity_in_db,
)
from app.services.research_store import promote_finding_to_candidate_in_db

client = TestClient(app)


def _get_postgres_factory_or_skip():
    url = get_settings().database_url
    if not url.startswith("postgresql"):
        pytest.skip("DATABASE_URL is not configured for PostgreSQL.")
    factory = create_session_factory(url)
    try:
        with factory() as db:
            db.execute(text("SELECT 1"))
    except OperationalError:
        factory.kw["bind"].dispose()
        pytest.skip("PostgreSQL container is not reachable.")
    return factory


def test_finding_review_preserves_historical_claim_and_writes_audit_trail() -> None:
    before = next(
        f
        for f in client.get("/api/v1/findings?page_size=100").json()["items"]
        if f["finding_id"] == "find-demo-003"
    )
    res = client.post(
        "/api/v1/findings/find-demo-003/review",
        json={
            "status": "validated",
            "reviewer": "lead_metallurgist",
            "rationale": "Verified pilot extraction curve matches vendor mass balance sheet.",
        },
    )
    assert res.status_code == 200
    payload = res.json()
    assert payload["finding"]["status"] == "validated"
    assert payload["finding"]["claim"] == before["claim"]
    assert payload["finding"]["value"] == before["value"]
    assert payload["finding"]["source_id"] == before["source_id"]
    assert payload["audit_event"]["action"] == "finding_marked_validated"
    assert payload["audit_event"]["actor"] == "lead_metallurgist"

    # Superseded transition requires valid distinct replacement finding ID
    bad_sup = client.post(
        "/api/v1/findings/find-demo-004/review",
        json={"status": "superseded", "rationale": "Superseded test"},
    )
    assert bad_sup.status_code == 400

    self_sup = client.post(
        "/api/v1/findings/find-demo-004/review",
        json={
            "status": "superseded",
            "rationale": "Self supersede test",
            "superseded_by_finding_id": "find-demo-004",
        },
    )
    assert self_sup.status_code == 400

    good_sup = client.post(
        "/api/v1/findings/find-demo-004/review",
        json={
            "status": "superseded",
            "reviewer": "lead_metallurgist",
            "rationale": "Preserved lab claim superseded by mixed EOL feedstock Study B.",
            "superseded_by_finding_id": "find-demo-005",
        },
    )
    assert good_sup.status_code == 200
    assert good_sup.json()["finding"]["status"] == "superseded"
    assert "find-demo-005" in good_sup.json()["audit_event"]["detail"]

    assert (
        client.post(
            "/api/v1/findings/missing-finding/review",
            json={"status": "validated", "rationale": "Missing check"},
        ).status_code
        == 404
    )


def test_non_destructive_deduplication_surfaces_conflicts_and_shared_hs_corridors() -> None:
    # Ensure Agent 2 & Agent 3 findings and opportunities are also present
    assert client.post("/api/v1/agents/manufacturing-opportunity/run", json={}).status_code == 201

    findings_before = client.get("/api/v1/findings").json()["total"]
    opps_before = len(client.get("/api/v1/opportunities").json())

    dup = client.get("/api/v1/intelligence/duplicates")
    assert dup.status_code == 200
    report = dup.json()
    assert report["auto_merged_count"] == 0
    assert report["canonical_aliases_checked"] >= 5

    # Side-by-side conflicts (find-demo-004 vs find-demo-005) stay preserved side-by-side
    conflict_clusters = [
        c
        for c in report["finding_clusters"]
        if {i["record_id"] for i in c["items"]} == {"find-demo-004", "find-demo-005"}
    ]
    assert conflict_clusters
    assert conflict_clusters[0]["recommended_action"] == "preserve_side_by_side_conflict"

    # HS 85076000 corridors linked transparently without mutating opportunities
    assert any(
        any("shared_hs_codes" in reason for reason in c["match_reasons"])
        for c in report["opportunity_clusters"]
    )
    assert client.get("/api/v1/findings").json()["total"] == findings_before
    assert len(client.get("/api/v1/opportunities").json()) == opps_before


def test_approval_gate_blocks_insufficient_evidence_unless_justified_and_audited() -> None:
    # 1. opp-lfp-direct-cathode is gated (insufficient_evidence + lab_only_trl_without_pilot)
    blocked = client.post(
        "/api/v1/opportunities/opp-lfp-direct-cathode/review",
        json={
            "action": "approve_for_feasibility",
            "reviewer": "investment_committee",
            "rationale": "Attempt approval without override",
        },
    )
    assert blocked.status_code == 409
    detail = blocked.json()["detail"]
    assert "insufficient_evidence_gate" in detail["blockers"]
    assert "lab_only_trl_without_pilot" in detail["blockers"]

    # Short/missing written justification must also stay blocked
    short_override = client.post(
        "/api/v1/opportunities/opp-lfp-direct-cathode/review",
        json={
            "action": "approve_for_feasibility",
            "reviewer": "investment_committee",
            "rationale": "Approve for exploratory sensitivity only",
            "override_gate": True,
            "override_justification": "too short",
        },
    )
    assert short_override.status_code == 409

    # Valid written override clears needs_human_review and records immutable audit event
    overridden = client.post(
        "/api/v1/opportunities/opp-lfp-direct-cathode/review",
        json={
            "action": "approve_for_feasibility",
            "reviewer": "investment_committee",
            "rationale": "Authorize exploratory Feasibility Lab capex bounding exercise.",
            "override_gate": True,
            "override_justification": (
                "Approved solely for early Feasibility Lab boundary screening; "
                "commercial deployment remains conditional on TRL 6 continuous pilot data."
            ),
        },
    )
    assert overridden.status_code == 200
    over_data = overridden.json()
    assert over_data["gate_overridden"] is True
    assert over_data["opportunity"]["needs_human_review"] is False
    assert over_data["audit_event"]["action"] == "approve_for_feasibility_with_override"

    opp_detail = client.get("/api/v1/opportunities/opp-lfp-direct-cathode").json()
    assert opp_detail["needs_human_review"] is False
    assert any(
        evt["action"] == "approve_for_feasibility_with_override"
        for evt in opp_detail["audit_events"]
    )

    # 2. Scored opportunity without blockers approves cleanly without override
    scored_ok = client.post(
        "/api/v1/opportunities/opp-li-blackmass-hydromet/review",
        json={
            "action": "approve_for_feasibility",
            "reviewer": "investment_committee",
            "rationale": "Baseline 9-dimension score passed all evidence gates.",
        },
    )
    assert scored_ok.status_code == 200
    assert scored_ok.json()["gate_overridden"] is False
    assert scored_ok.json()["opportunity"]["needs_human_review"] is False


def test_weight_scenario_simulation_does_not_mutate_baseline_scores() -> None:
    before_detail = client.get("/api/v1/opportunities/opp-li-blackmass-hydromet").json()
    before_score = before_detail["score"]["attractiveness_score"]

    bad_weights = client.post(
        "/api/v1/opportunities/opp-li-blackmass-hydromet/score-scenario",
        json={
            "scenario_name": "Invalid sum",
            "weight_overrides": {"import_substitution_potential": 0.90},
        },
    )
    assert bad_weights.status_code == 400

    sim = client.post(
        "/api/v1/opportunities/opp-li-blackmass-hydromet/score-scenario",
        json={
            "scenario_name": "Strategic Import Dependency Emphasis",
            "weight_overrides": {
                "market_demand_growth": 0.10,
                "profitability_potential": 0.15,
                "technology_advantage": 0.10,
                "import_substitution_potential": 0.35,
                "environmental_impact": 0.10,
                "manufacturing_feasibility": 0.05,
                "export_potential": 0.05,
                "capital_efficiency": 0.05,
                "government_support": 0.05,
            },
        },
    )
    assert sim.status_code == 200
    sim_data = sim.json()
    assert sim_data["baseline_mutated"] is False
    assert sim_data["baseline_score"]["attractiveness_score"] == before_score
    assert sim_data["simulated_score"]["attractiveness_score"] is not None
    assert sim_data["delta_attractiveness"] is not None

    # Confirm DB baseline remained completely untouched
    after_detail = client.get("/api/v1/opportunities/opp-li-blackmass-hydromet").json()
    assert after_detail["score"]["attractiveness_score"] == before_score


def test_postgres_phase3_governance_restart_persistence() -> None:
    factory_1 = _get_postgres_factory_or_skip()
    owner_id = f"pg-p3-{uuid4().hex[:8]}"
    created_opp_id: str | None = None

    try:
        with factory_1() as db1:
            promo = promote_finding_to_candidate_in_db(
                db1,
                PromoteCandidateRequest(
                    finding_id="find-demo-006",
                    title="Phase 3 PG Governance Persistence Candidate",
                    sector="Green Energy & Circular Economy",
                    rationale="Verify approval gate & audit durability across PG restart.",
                ),
                owner_id=owner_id,
            )
            created_opp_id = promo.candidate.opportunity_id

            with pytest.raises(ApprovalGateBlockedError):
                review_opportunity_in_db(
                    db1,
                    created_opp_id,
                    OpportunityApprovalRequest(
                        action="approve_for_feasibility",
                        reviewer="pg_verifier",
                        rationale="Blocked without written override",
                    ),
                    owner_id=owner_id,
                )

            approved = review_opportunity_in_db(
                db1,
                created_opp_id,
                OpportunityApprovalRequest(
                    action="approve_for_feasibility",
                    reviewer="pg_verifier",
                    rationale="Audited test approval override.",
                    override_gate=True,
                    override_justification=(
                        "Valid written justification for Phase 3 PG restart check."
                    ),
                ),
                owner_id=owner_id,
            )
            assert approved.gate_overridden is True

            # Verify finding review round-trip & restore in cleanup
            f_rev = review_finding_in_db(
                db1,
                "find-demo-003",
                FindingReviewRequest(
                    status="validated",
                    reviewer="pg_verifier",
                    rationale="Confirmed against Phase 3 PG check.",
                ),
            )
            assert f_rev.finding.status == "validated"
    finally:
        factory_1.kw["bind"].dispose()

    factory_2 = _get_postgres_factory_or_skip()
    try:
        with factory_2() as db2:
            assert created_opp_id is not None
            opp = db2.get(OpportunityORM, created_opp_id)
            assert opp is not None
            assert opp.needs_human_review is False
            audits = (
                db2.query(AuditEventORM)
                .filter(AuditEventORM.entity_id == created_opp_id)
                .all()
            )
            assert any(a.action == "approve_for_feasibility_with_override" for a in audits)
    finally:
        with factory_2() as db2:
            # Restore baseline status on shared anchor finding & clean test candidate
            review_finding_in_db(
                db2,
                "find-demo-003",
                FindingReviewRequest(
                    status="needs_validation",
                    reviewer="pg_cleanup",
                    rationale="Restored anchor test baseline after Phase 3 verification.",
                ),
            )
            db2.query(AuditEventORM).filter(AuditEventORM.entity_id == "find-demo-003").filter(
                AuditEventORM.actor.in_(["pg_verifier", "pg_cleanup"])
            ).delete(synchronize_session=False)
            if created_opp_id:
                db2.query(AuditEventORM).filter(AuditEventORM.entity_id == created_opp_id).delete()
                db2.query(OpportunityScoreORM).filter(
                    OpportunityScoreORM.opportunity_id == created_opp_id
                ).delete()
                db2.query(OpportunityORM).filter(
                    OpportunityORM.opportunity_id == created_opp_id
                ).delete()
            db2.commit()
        factory_2.kw["bind"].dispose()
