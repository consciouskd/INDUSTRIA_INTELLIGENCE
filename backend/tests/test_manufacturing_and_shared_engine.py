"""Tests for Agent 3 (Manufacturing) & Shared Intelligence Engine (Agents 1->2->3)."""

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.exc import OperationalError

from app.agents.advanced_recycling import CORRIDOR_LI_ION_LFP
from app.agents.manufacturing_opportunity import AGENT_ID as MFG_AGENT_ID
from app.agents.orchestrator import run_shared_intelligence_pipeline
from app.core.config import get_settings
from app.db.session import create_session_factory
from app.main import app
from app.providers.base import MockModelProvider
from app.services.shared_engine import build_material_to_market_chain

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


def test_agent3_priorities_purity_gates_and_no_fabricated_economics() -> None:
    run_res = client.post("/api/v1/agents/manufacturing-opportunity/run", json={})
    assert run_res.status_code == 201
    run_payload = run_res.json()
    assert run_payload["agent_id"] == MFG_AGENT_ID
    assert run_payload["status"] == "completed"
    assert run_payload["observations_ingested"] == 4
    assert run_payload["findings_emitted"] == 4

    eval_res = client.get("/api/v1/manufacturing/opportunities")
    assert eval_res.status_code == 200
    data = eval_res.json()
    assert data["corridor_id"] == CORRIDOR_LI_ION_LFP

    cands = data["candidates"]
    assert [c["priority_rank"] for c in cands] == [1, 2, 3, 4]
    assert cands[0]["opportunity_id"] == "opp-mfg-li-refining-polishing"
    assert cands[1]["opportunity_id"] == "opp-mfg-lfp-pcam-precursor"
    assert cands[2]["opportunity_id"] == "opp-mfg-lfp-cam-powder"
    assert cands[3]["opportunity_id"] == "opp-mfg-lfp-cell-acc"

    for c in cands:
        assert c["capex_inr_crore"] is None
        assert c["opex_status"] == "unknown"
        assert c["gross_margin_pct"] is None
        assert c["operating_margin_pct"] is None
        assert c["score"]["status"] == "insufficient_evidence"
        assert c["score"]["attractiveness_score"] is None
        assert c["import_dependencies"]
        assert c["circular_feedstock_inputs"]
        for feed in c["circular_feedstock_inputs"]:
            assert feed["meets_battery_grade_directly"] is False
            notes_lc = feed["purity_gap_notes"].lower()
            assert "99.5" in notes_lc or "pilot" in notes_lc

    # All 4 persisted opportunities must appear in Opportunity Explorer with unknown financials
    opp_ids = {item["opportunity_id"] for item in client.get("/api/v1/opportunities").json()}
    assert {c["opportunity_id"] for c in cands} <= opp_ids
    detail = client.get("/api/v1/opportunities/opp-mfg-li-refining-polishing").json()
    assert detail["financial_scenarios"][0]["sourced_benchmarks"]["capex_inr_crore"] is None
    assert detail["score"]["status"] == "insufficient_evidence"


def test_agent3_defers_solar_pv_and_ewaste_cleanly() -> None:
    res = client.post(
        "/api/v1/agents/manufacturing-opportunity/run",
        json={"corridors": ["li_ion_cathode_battery", "solar_pv", "ewaste_pcb"]},
    )
    assert res.status_code == 201
    warnings_text = " ".join(res.json()["warnings"])
    assert "solar_pv" in warnings_text and "ewaste_pcb" in warnings_text


def test_shared_pipeline_connects_agents_1_2_3_into_material_chain() -> None:
    pipe = client.post(
        "/api/v1/intelligence/pipeline/run",
        json={"use_live_comtrade": False, "use_live_literature": False},
    )
    assert pipe.status_code == 201
    p_data = pipe.json()
    assert [r["agent_id"] for r in p_data["agent_runs"]] == [
        "import_intelligence",
        "advanced_recycling",
        "manufacturing_opportunity",
    ]
    assert p_data["import_observations_count"] >= 14
    assert p_data["recycling_routes_count"] == 3
    assert p_data["manufacturing_candidates_count"] == 4
    assert p_data["material_links_count"] >= 13

    chain = client.get("/api/v1/intelligence/material-chain")
    assert chain.status_code == 200
    c_data = chain.json()
    node_ids = {n["entity_id"] for n in c_data["nodes"]}
    assert {
        "ent-hs-85076000",
        "ent-mat-black-mass",
        "ent-proc-li-hydromet",
        "ent-mat-li2co3",
        "ent-mfg-li-refining",
        "ent-mfg-pcam",
        "ent-mfg-lfp-cam",
        "ent-mfg-cell-acc",
        "ent-mkt-ev-bess-in",
        "ent-mkt-export-global",
    } <= node_ids

    rel_types = {lk["relationship_type"] for lk in c_data["links"]}
    assert {
        "generates_feedstock",
        "processed_by",
        "recovers_material",
        "supplies_manufacturing",
        "targets_market",
        "substitutes_import",
    } <= rel_types
    assert any("99.5" in w for w in c_data["boundary_warnings"])

    # Observatory endpoint surfaces runs across all 3 agents cleanly
    all_runs = client.get("/api/v1/agents/runs").json()["items"]
    assert {r["agent_id"] for r in all_runs} >= {
        "import_intelligence",
        "advanced_recycling",
        "manufacturing_opportunity",
    }


def test_postgres_agent3_and_shared_chain_restart_persistence() -> None:
    factory_1 = _get_postgres_factory_or_skip()
    try:
        with factory_1() as db1:
            pipe_res = run_shared_intelligence_pipeline(db=db1, provider=MockModelProvider())
            assert pipe_res.manufacturing_candidates_count == 4
            assert pipe_res.material_links_count >= 13
    finally:
        factory_1.kw["bind"].dispose()

    factory_2 = _get_postgres_factory_or_skip()
    try:
        with factory_2() as db2:
            chain = build_material_to_market_chain(db=db2)
            assert len(chain.recycling_routes) == 3
            assert len(chain.manufacturing_routes) == 2
            assert len(chain.manufacturing_candidates) == 4
            # Live CY2024 UN Comtrade rows already persisted on PG propagate into cell brief
            if chain.has_live_trade_data:
                cell_cand = next(
                    c for c in chain.manufacturing_candidates if "85076000" in c.hs_codes
                )
                assert any(not dep.is_illustrative for dep in cell_cand.import_dependencies)
    finally:
        factory_2.kw["bind"].dispose()
