"""Phase B/C/D verification tests: UN Comtrade parsing, retries, data quality, and persistence."""

from datetime import UTC, datetime
from pathlib import Path

import httpx
import pytest
from alembic.config import Config

from alembic import command
from app.agents.import_intelligence import (
    INDIA_COMTRADE_REPORTER_CODE,
    fetch_un_comtrade_observations,
    parse_un_comtrade_payload,
    run_import_intelligence_agent,
)
from app.db.session import create_session_factory
from app.providers.base import MockModelProvider
from app.services.import_flows import build_import_flows
from app.services.trade_store import load_agent_runs_from_db, load_findings_from_db

SAMPLE_COMTRADE_DATA = [
    {
        "period": "2024",
        "reporterCode": 699,
        "flowCode": "M",
        "partnerCode": 0,
        "partner2Code": 0,
        "classificationCode": "H6",
        "cmdCode": "850760",
        "customsCode": "C00",
        "motCode": 0,
        "qtyUnitCode": 5,
        "qty": 1113656075.0,
        "netWgt": 55376505.886,
        "primaryValue": 2795936197.845,
    },
    {
        "period": "2024",
        "reporterCode": 699,
        "flowCode": "M",
        "partnerCode": 156,
        "partner2Code": 0,
        "classificationCode": "H6",
        "cmdCode": "850760",
        "customsCode": "C00",
        "motCode": 0,
        "qtyUnitCode": 5,
        "qty": 1078847162.0,
        "netWgt": 50568458.258,
        "primaryValue": 2553179920.841,
    },
    # Non-zero partner2Code row must be excluded to prevent double counting
    {
        "period": "2024",
        "reporterCode": 699,
        "flowCode": "M",
        "partnerCode": 156,
        "partner2Code": 156,
        "classificationCode": "H6",
        "cmdCode": "850760",
        "customsCode": "C00",
        "motCode": 0,
        "qtyUnitCode": 5,
        "qty": 100.0,
        "netWgt": 10.0,
        "primaryValue": 9999999.0,
    },
    # qtyUnitCode == -1 and missing netWgt must become None (not 0.0)
    {
        "period": "2024",
        "reporterCode": 699,
        "flowCode": "M",
        "partnerCode": 0,
        "partner2Code": 0,
        "classificationCode": "H6",
        "cmdCode": "854143",
        "customsCode": "C00",
        "motCode": 0,
        "qtyUnitCode": -1,
        "qty": 0.0,
        "netWgt": 0.0,
        "primaryValue": 2875192304.711,
    },
    {
        "period": "2024",
        "reporterCode": 699,
        "flowCode": "M",
        "partnerCode": 156,
        "partner2Code": 0,
        "classificationCode": "H6",
        "cmdCode": "854143",
        "customsCode": "C00",
        "motCode": 0,
        "qtyUnitCode": 5,
        "qty": 41619019.0,
        "netWgt": 797019615.409,
        "primaryValue": 2312251755.739,
    },
]


def test_comtrade_parser_derives_rest_of_world_and_prevents_false_zero() -> None:
    now = datetime(2026, 12, 7, 0, 0, tzinfo=UTC)
    obs = parse_un_comtrade_payload(SAMPLE_COMTRADE_DATA, source_id="src-test", retrieved_at=now)

    assert len(obs) == 4  # 2 HS codes x (China + Rest of World)
    by_id = {item.observation_id: item for item in obs}

    chn_8507 = by_id["trd-live-85076000-cy2024-chn"]
    row_8507 = by_id["trd-live-85076000-cy2024-row"]
    assert chn_8507.period == "CY2024"
    assert chn_8507.is_illustrative is False
    assert chn_8507.china_share_pct == 91.3
    assert chn_8507.import_value_inr_crore is None
    assert pytest.approx(2795936197.85, abs=0.02) == (
        (chn_8507.import_value_usd or 0.0) + (row_8507.import_value_usd or 0.0)
    )

    # 854143 World had netWgt=0.0 and qtyUnitCode=-1 -> must yield None, not 0.0
    row_8541 = by_id["trd-live-85414300-cy2024-row"]
    assert row_8541.quantity is None
    assert row_8541.quantity_unit == "unknown"


def test_comtrade_fetcher_uses_reporter_699_and_retries_429() -> None:
    attempts = {"count": 0}

    def handler(request: httpx.Request) -> httpx.Response:
        attempts["count"] += 1
        assert request.url.params["reporterCode"] == INDIA_COMTRADE_REPORTER_CODE
        if attempts["count"] == 1:
            return httpx.Response(429, json={"error": "rate limit"})
        return httpx.Response(200, json={"count": 2, "data": SAMPLE_COMTRADE_DATA[:2]})

    with httpx.Client(transport=httpx.MockTransport(handler)) as client:
        obs, sources, mode, err, warnings = fetch_un_comtrade_observations(
            hs_codes=["85076000"],
            subscription_key=None,
            period="2024",
            client=client,
        )

    assert attempts["count"] == 2
    assert err is None
    assert mode == "un_comtrade_public_preview"
    assert any("UN_COMTRADE_SUBSCRIPTION_KEY" in w for w in warnings)
    assert len(obs) == 2
    assert sources[0].content_hash is not None
    assert sources[0].content_hash.startswith("sha256:")


def test_china_only_filter_preserves_true_scope_denominator() -> None:
    flows_all = build_import_flows(period="FY26-H1", origin_filter="all")
    flows_china = build_import_flows(period="FY26-H1", origin_filter="china_only")

    assert flows_all.china_dependency_pct == 71.8
    # Filtering to China Only must NOT inflate China Share to 100.0%
    assert flows_china.china_dependency_pct == 71.8
    assert flows_china.total_india_imports_usd_million == flows_all.total_india_imports_usd_million
    assert flows_china.filtered_flow_usd_million == flows_china.china_imports_usd_million


def test_sankey_layer_totals_match_filtered_observations() -> None:
    flows = build_import_flows(period="FY26-H1", origin_filter="all")
    origin_to_chapter = sum(
        link.value for link in flows.sankey_links if link.source.startswith("Origin:")
    )
    app_to_sector = sum(
        link.value for link in flows.sankey_links if link.target.startswith("Sector:")
    )
    assert pytest.approx(flows.total_india_imports_usd_million, abs=0.1) == origin_to_chapter
    assert pytest.approx(flows.total_india_imports_usd_million, abs=0.1) == app_to_sector


def test_alembic_0002_persistence_across_engine_restart(tmp_path: Path) -> None:
    db_file = tmp_path / "restart_verify.db"
    db_url = f"sqlite:///{db_file.as_posix()}"

    backend_dir = Path(__file__).resolve().parents[1]
    alembic_cfg = Config(str(backend_dir / "alembic.ini"))
    alembic_cfg.set_main_option("script_location", str(backend_dir / "alembic"))
    alembic_cfg.set_main_option("sqlalchemy.url", db_url)
    command.upgrade(alembic_cfg, "head")

    provider = MockModelProvider()

    # Session 1: run Import Intelligence agent and dispose engine (simulating backend restart)
    factory_1 = create_session_factory(db_url)
    with factory_1() as db1:
        run_rec = run_import_intelligence_agent(provider=provider, db=db1)
    factory_1.kw["bind"].dispose()

    # Session 2: fresh engine & session factory must read persisted runs, obs, and findings
    factory_2 = create_session_factory(db_url)
    with factory_2() as db2:
        runs = load_agent_runs_from_db(db2)
        findings = load_findings_from_db(db2, agent_id="import_intelligence")
        flows = build_import_flows(period="FY26-H1", db=db2)

        assert len(runs) == 1
        assert runs[0].run_id == run_rec.run_id
        assert len(findings) == run_rec.findings_emitted
        assert len(flows.observations) == 10
    factory_2.kw["bind"].dispose()
