"""API contract tests for Phase 0 anchor opportunities and evidence findings."""

from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)


def test_list_opportunities_exposes_illustrative_flag_and_evidence_gate() -> None:
    response = client.get("/api/v1/opportunities")
    assert response.status_code == 200
    items = response.json()
    assert len(items) == 3
    assert all(item["is_illustrative"] is True for item in items)

    by_id = {item["opportunity_id"]: item for item in items}
    assert by_id["opp-li-blackmass-hydromet"]["score_status"] == "scored"
    assert by_id["opp-li-blackmass-hydromet"]["attractiveness_score"] is not None

    # Direct LFP must remain gated as insufficient_evidence with null attractiveness
    lfp = by_id["opp-lfp-direct-cathode"]
    assert lfp["score_status"] == "insufficient_evidence"
    assert lfp["attractiveness_score"] is None
    assert "lab_only_trl_without_pilot" in lfp["blocking_risk_flags"]


def test_opportunity_detail_preserves_unknown_financials() -> None:
    response = client.get("/api/v1/opportunities/opp-li-blackmass-hydromet")
    assert response.status_code == 200
    detail = response.json()
    assert detail["is_illustrative"] is True
    assert len(detail["trade_observations"]) == 2
    assert len(detail["process_routes"]) == 1

    scenario = detail["financial_scenarios"][0]
    assert scenario["deterministic_outputs"]["capex_inr_crore"] is None
    assert scenario["deterministic_outputs"]["irr_pct"] is None
    assert "capex_inr_crore" in scenario["required_measurements"]


def test_opportunity_not_found_returns_404() -> None:
    response = client.get("/api/v1/opportunities/does-not-exist")
    assert response.status_code == 404


def test_findings_endpoint_returns_conflicting_lfp_claims() -> None:
    response = client.get("/api/v1/findings?category=direct_lfp_recovery")
    assert response.status_code == 200
    payload = response.json()
    findings = payload["items"]
    assert payload["total"] == 2
    assert len(findings) == 2
    assert len(findings[0]["conflicts"]) == 1
    assert len(findings[1]["conflicts"]) == 1


def test_command_centre_and_sources_endpoints() -> None:
    sources_res = client.get("/api/v1/sources")
    assert sources_res.status_code == 200
    sources = sources_res.json()
    assert len(sources) == 7
    assert any(src["freshness"] == "stale_data" for src in sources)

    cc_res = client.get("/api/v1/command-centre")
    assert cc_res.status_code == 200
    cc = cc_res.json()
    assert cc["is_illustrative"] is True
    assert cc["total_opportunities"] == 3
    assert cc["scored_opportunities"] == 2
    assert cc["insufficient_evidence_opportunities"] == 1
    assert cc["conflicting_claims_count"] == 2
    assert cc["stale_sources_count"] >= 1
    assert len(cc["review_queue"]) >= 2
