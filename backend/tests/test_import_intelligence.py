"""Tests for Agent 1 (Import Intelligence) ingestion, concordance, and Sankey DAG."""

from collections.abc import Generator

import pytest
from fastapi.testclient import TestClient

from app.agents.import_intelligence import reset_import_agent_state
from app.connectors import un_comtrade
from app.main import app
from app.services.import_flows import build_import_flows

client = TestClient(app)


@pytest.fixture(autouse=True)
def _clean_import_state() -> Generator[None, None, None]:
    reset_import_agent_state()
    yield
    reset_import_agent_state()


def test_import_flows_sankey_dag_and_china_share() -> None:
    response = client.get("/api/v1/trade/flows?period=FY26-H1")
    assert response.status_code == 200
    payload = response.json()

    assert payload["period"] == "FY26-H1"
    assert payload["is_illustrative"] is True
    assert payload["has_live_data"] is False
    assert payload["total_india_imports_usd_million"] > payload["china_imports_usd_million"] > 0
    assert 50.0 < payload["china_dependency_pct"] < 100.0
    assert len(payload["sankey_nodes"]) >= 10
    assert len(payload["sankey_links"]) >= 10

    # Verify DAG layers move strictly left-to-right with zero self-loops
    node_layers = {node["name"]: node["layer"] for node in payload["sankey_nodes"]}
    layer_order = {
        "origin": 0,
        "hs_chapter": 1,
        "product": 2,
        "application": 3,
        "buyer_sector": 4,
    }
    for link in payload["sankey_links"]:
        assert link["source"] != link["target"]
        assert layer_order[node_layers[link["source"]]] < layer_order[node_layers[link["target"]]]
        assert len(link["observation_ids"]) >= 1


def test_import_flows_filters_by_hs_code_and_concordance() -> None:
    response = client.get("/api/v1/trade/flows?period=FY26-H1&hs_code=85414300")
    assert response.status_code == 200
    payload = response.json()
    assert len(payload["observations"]) == 2
    assert any("8541.40" in note for note in payload["concordance_notes"])


def test_import_intelligence_agent_run_is_idempotent_and_persisted() -> None:
    run1 = client.post("/api/v1/agents/import-intelligence/run", json={"use_live_comtrade": False})
    assert run1.status_code == 201
    r1 = run1.json()
    assert r1["status"] == "completed"
    assert r1["source_mode"] == "curated_snapshot"
    assert r1["observations_ingested"] == 14
    assert r1["findings_emitted"] >= 5

    obs_after_first = len(client.get("/api/v1/trade/flows?period=all").json()["observations"])
    assert obs_after_first == 14

    # Second run must not duplicate persisted observations
    run2 = client.post("/api/v1/agents/import-intelligence/run", json={"use_live_comtrade": False})
    assert run2.status_code == 201
    assert len(client.get("/api/v1/trade/flows?period=all").json()["observations"]) == 14

    runs = client.get("/api/v1/agents/runs").json()
    assert runs["total"] == 2

    findings = client.get("/api/v1/findings?category=import_dependency").json()["items"]
    assert any(f["finding_id"].startswith("find-imp-") for f in findings)


def test_live_comtrade_network_failure_falls_back_with_warning(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def _mock_fail(*args: object, **kwargs: object) -> tuple[None, None, str]:
        return None, None, "UN Comtrade request failed (TimeoutException)."

    from app.core.config import get_settings

    settings = get_settings()
    monkeypatch.setattr(settings, "un_comtrade_subscription_key", None)
    monkeypatch.setattr(un_comtrade, "_request_page_with_retry", _mock_fail)

    res = client.post("/api/v1/agents/import-intelligence/run", json={"use_live_comtrade": True})
    assert res.status_code == 201
    payload = res.json()
    assert payload["source_mode"] == "curated_snapshot"
    assert any("UN_COMTRADE_SUBSCRIPTION_KEY" in w for w in payload["warnings"])
    assert any("TimeoutException" in w for w in payload["warnings"])


def test_min_china_share_high_threshold_returns_empty_cleanly() -> None:
    flows = build_import_flows(period="FY26-H1", min_china_share=99.0)
    assert flows.observations == []
    assert flows.sankey_links == []
    assert flows.china_dependency_pct is None
