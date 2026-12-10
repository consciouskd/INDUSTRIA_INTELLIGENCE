"""Tests for Agent 2 (Advanced Recycling Intelligence): Li-ion/LFP vertical slice & graph."""

import httpx
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.exc import OperationalError

from app.agents.advanced_recycling import (
    AGENT_ID,
    CORRIDOR_LI_ION_LFP,
    get_recycling_agent_runs,
    get_recycling_comparison_view,
    run_advanced_recycling_agent,
)
from app.connectors.literature_scout import OPENALEX_WORKS_URL, scout_openalex_works
from app.core.config import get_settings
from app.db.session import create_session_factory
from app.main import app
from app.models.entities import MaterialMarketLinkORM, ProcessRouteORM
from app.providers.base import MockModelProvider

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


def test_agent2_run_is_idempotent_and_lists_in_observatory_runs() -> None:
    r1 = client.post("/api/v1/agents/advanced-recycling/run", json={"use_live_literature": False})
    assert r1.status_code == 201
    p1 = r1.json()
    assert p1["agent_id"] == AGENT_ID
    assert p1["status"] == "completed"
    assert p1["source_mode"] == "curated_recycling_corpus"
    assert p1["observations_ingested"] == 3
    assert p1["findings_emitted"] >= 5
    assert p1["is_illustrative"] is True

    # Running a second time must be idempotent on routes & links while recording new run trail
    r2 = client.post("/api/v1/agents/advanced-recycling/run", json={"use_live_literature": False})
    assert r2.status_code == 201

    runs = client.get("/api/v1/agents/runs?agent_id=advanced_recycling")
    assert runs.status_code == 200
    assert runs.json()["total"] == 2
    assert len(runs.json()["items"]) == 2

    routes_resp = client.get("/api/v1/recycling/routes?vertical=li_ion_lfp")
    assert routes_resp.status_code == 200
    data = routes_resp.json()
    assert data["corridor_id"] == CORRIDOR_LI_ION_LFP
    assert len(data["routes"]) == 3


def test_recycling_routes_preserve_trl_separation_conflicts_and_unknown_economics() -> None:
    res = client.get("/api/v1/recycling/routes")
    assert res.status_code == 200
    payload = res.json()

    routes_by_id = {r["route_id"]: r for r in payload["routes"]}
    assert set(routes_by_id) == {
        "route-li-hydromet-commercial",
        "route-lfp-direct-pilot",
        "route-li-pyromet-hydromet-hybrid",
    }
    assert routes_by_id["route-li-hydromet-commercial"]["trl_scale"] == "commercial"
    assert routes_by_id["route-lfp-direct-pilot"]["trl_scale"] == "pilot"

    # Never fabricate India greenfield CAPEX or OPEX
    for route in payload["routes"]:
        assert route["capex_basis"]["status"] == "unknown"
        assert route["capex_basis"]["capex_inr_crore"] is None
        assert len(route["stages"]) >= 5

    # Explicit scale, feedstock, and economics boundary warnings must surface
    warnings_text = " ".join(payload["boundary_warnings"]).lower()
    assert "laboratory" in warnings_text or "pilot" in warnings_text
    assert "feedstock" in warnings_text
    assert "capex" in warnings_text

    # Conflicting LFP direct claims (88% vs 74%) preserved side-by-side
    findings_by_id = {f["finding_id"]: f for f in payload["findings"]}
    lab_88 = findings_by_id["find-rec-lfp-direct-lab-88"]
    eol_74 = findings_by_id["find-rec-lfp-direct-eol-74"]
    assert lab_88["conflicts"]
    assert eol_74["conflicts"]
    assert {c["conflicting_finding_id"] for c in lab_88["conflicts"]} == {
        "find-rec-lfp-direct-eol-74"
    }

    # Canonical links connect HS 85076000 -> Black Mass -> Hydromet -> Li2CO3 -> Cathode
    rel_types = {lk["relationship_type"] for lk in payload["material_links"]}
    assert {
        "generates_feedstock",
        "regulated_by",
        "processed_by",
        "recovers_material",
        "supplies_manufacturing",
    } <= rel_types


def test_openalex_literature_scout_and_error_fallback() -> None:
    def ok_handler(request: httpx.Request) -> httpx.Response:
        assert str(request.url).startswith(OPENALEX_WORKS_URL)
        return httpx.Response(
            200,
            json={
                "results": [
                    {
                        "id": "https://openalex.org/W4399001122",
                        "doi": "https://doi.org/10.1016/j.resconrec.2025.107999",
                        "title": "Hydrometallurgical vs direct LFP recycling mass balance review",
                        "publication_date": "2025-05-14",
                        "publication_year": 2025,
                        "cited_by_count": 42,
                        "primary_location": {
                            "source": {"display_name": "Resources, Conservation and Recycling"}
                        },
                    }
                ]
            },
        )

    with httpx.Client(transport=httpx.MockTransport(ok_handler)) as mock_client:
        ok = scout_openalex_works(
            query="LFP recycling",
            agent_id=AGENT_ID,
            run_id="run-test-oa",
            entity_ids=["ent-mat-lfp"],
            client=mock_client,
        )
    assert ok.error is None
    assert len(ok.sources) == 1
    assert ok.sources[0].content_hash and ok.sources[0].content_hash.startswith("sha256:")
    assert ok.findings[0].is_illustrative is False
    assert ok.findings[0].status == "needs_validation"

    def err_handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(503, json={"error": "service unavailable"})

    with httpx.Client(transport=httpx.MockTransport(err_handler)) as err_client:
        bad = scout_openalex_works(
            query="LFP recycling",
            agent_id=AGENT_ID,
            run_id="run-test-oa-err",
            entity_ids=["ent-mat-lfp"],
            client=err_client,
        )
    assert bad.error is not None
    assert bad.findings == []
    assert bad.warnings


def test_postgres_agent2_restart_persistence() -> None:
    factory_1 = _get_postgres_factory_or_skip()
    try:
        with factory_1() as db1:
            r1 = run_advanced_recycling_agent(provider=MockModelProvider(), db=db1)
            r2 = run_advanced_recycling_agent(provider=MockModelProvider(), db=db1)
            assert r1.run_id != r2.run_id
            route_count = db1.query(ProcessRouteORM).filter_by(agent_id=AGENT_ID).count()
            link_count = (
                db1.query(MaterialMarketLinkORM)
                .filter_by(corridor_id=CORRIDOR_LI_ION_LFP, agent_id=AGENT_ID)
                .count()
            )
            assert route_count == 3
            assert link_count == 6
    finally:
        factory_1.kw["bind"].dispose()

    factory_2 = _get_postgres_factory_or_skip()
    try:
        with factory_2() as db2:
            view = get_recycling_comparison_view(db=db2, vertical="li_ion_lfp")
            runs = get_recycling_agent_runs(db=db2)
            assert len(view.routes) == 3
            assert len(view.material_links) == 6
            assert any(r.run_id == r1.run_id for r in runs)
            assert any(r.run_id == r2.run_id for r in runs)
    finally:
        factory_2.kw["bind"].dispose()
