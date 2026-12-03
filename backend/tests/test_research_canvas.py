"""Tests for Research Canvas / Ask Industria grounded Q&A, notes, and promotion."""

from collections.abc import Generator

import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.services.research_canvas import reset_canvas_state

client = TestClient(app)


@pytest.fixture(autouse=True)
def _clean_canvas_state() -> Generator[None, None, None]:
    reset_canvas_state()
    yield
    reset_canvas_state()


def test_ask_grounded_lfp_surfaces_conflicting_claims() -> None:
    response = client.post(
        "/api/v1/research/ask",
        json={"question": "Compare LiFePO4 direct relithiation lithium recovery claims"},
    )
    assert response.status_code == 200
    data = response.json()
    assert data["evidence_status"] == "grounded"
    assert data["conflicting_claims_detected"] is True
    assert data["provider_used"] == "mock"
    assert data["is_illustrative"] is True
    finding_ids = {c["finding_id"] for c in data["citations"]}
    assert {"find-demo-004", "find-demo-005"} <= finding_ids


def test_ask_uncovered_topic_returns_insufficient_evidence() -> None:
    response = client.post(
        "/api/v1/research/ask",
        json={"question": "What is the yield for semiconductor EUV lithography in Assam?"},
    )
    assert response.status_code == 200
    data = response.json()
    assert data["evidence_status"] == "insufficient_evidence"
    assert data["citations"] == []
    assert "Insufficient evidence" in data["answer"]


def test_ask_economics_marks_missing_capex_irr_unknown() -> None:
    response = client.post(
        "/api/v1/research/ask",
        json={"question": "What is the CAPEX and IRR for hydrometallurgical black mass?"},
    )
    assert response.status_code == 200
    data = response.json()
    assert any("CAPEX" in note for note in data["unknowns_noted"])
    assert "unknown" in data["answer"].lower()


def test_create_and_list_research_notes() -> None:
    bad = client.post(
        "/api/v1/research/notes",
        json={"title": "Invalid", "body": "Test body", "pinned_finding_ids": ["missing-id"]},
    )
    assert bad.status_code == 400

    created = client.post(
        "/api/v1/research/notes",
        json={
            "title": "LFP Pilot Verification Needed",
            "body": "Study A and Study B conflict (88% vs 74%); schedule pilot check.",
            "pinned_finding_ids": ["find-demo-004", "find-demo-005"],
            "opportunity_id": "opp-lfp-direct-cathode",
        },
    )
    assert created.status_code == 201
    note = created.json()
    assert note["title"] == "LFP Pilot Verification Needed"

    listed = client.get("/api/v1/research/notes")
    assert listed.status_code == 200
    assert len(listed.json()) == 1


def test_promote_finding_creates_gated_candidate() -> None:
    response = client.post(
        "/api/v1/research/promote-candidate",
        json={
            "finding_id": "find-demo-006",
            "title": "Gujarat Solar Glass Cullet Recovery Facility",
            "sector": "Green Energy & Circular Economy",
            "rationale": "High regional utility repowering density justifies feasibility review.",
        },
    )
    assert response.status_code == 201
    payload = response.json()
    candidate = payload["candidate"]
    assert candidate["score_status"] == "insufficient_evidence"
    assert candidate["attractiveness_score"] is None
    assert candidate["needs_human_review"] is True
    assert payload["audit_event"]["action"] == "candidate_promoted_from_canvas"

    opps = client.get("/api/v1/opportunities").json()
    assert any(item["opportunity_id"] == candidate["opportunity_id"] for item in opps)
