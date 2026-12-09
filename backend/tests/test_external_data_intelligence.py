"""Tests for Milestone 4.5 Slice 4.5.1: Registry, HS Catalog, Normalizers & Trade Analytics."""

from __future__ import annotations

from collections.abc import Generator
from datetime import UTC, datetime
from pathlib import Path

import httpx
import pytest
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text
from sqlalchemy.orm import sessionmaker

from alembic import command
from app.agents.import_intelligence import parse_un_comtrade_payload
from app.connectors.literature_scout import scout_openalex_works
from app.connectors.patent_and_filings import (
    scout_epo_ops_patents,
    scout_patentsview_patents,
)
from app.connectors.un_comtrade import (
    MONTHLY_DATA_API_URL,
    ComtradeRateLimiter,
    fetch_un_comtrade_raw,
)
from app.core.config import get_settings
from app.db.session import create_session_factory, get_db
from app.fixtures.anchor_data import seed_anchor_fixtures
from app.main import app
from app.models.entities import ExternalSourceRegistryORM, ExternalSyncRunORM
from app.schemas.domain import TradeObservationSchema
from app.services.hs_catalog import STRATEGIC_HS_CATALOG, resolve_hs_concordance
from app.services.normalization import (
    compute_unit_value_usd_per_t,
    normalize_quantity_to_tonnes,
    normalize_usd_to_inr_crore,
)
from app.services.source_registry import list_external_sync_runs, record_external_sync_run
from app.services.trade_analytics import (
    compute_cagr_pct,
    compute_corridor_analytics,
    compute_hhi_from_values,
    compute_mirror_discrepancy_pct,
    compute_rca_index,
)


def test_hs_catalog_covers_5_verticals_and_concordance_splits() -> None:
    """Verify strategic catalog covers all 5 verticals and resolves HS 2017->2022 splits."""
    verticals = {spec.sector_vertical for spec in STRATEGIC_HS_CATALOG}
    assert verticals == {
        "li_ion_battery",
        "solar_pv",
        "critical_minerals",
        "copper_alu_silver_ree",
        "ewaste_pcb",
    }
    assert len(STRATEGIC_HS_CATALOG) >= 25

    pv_split = resolve_hs_concordance("854140")
    assert pv_split.matched is True
    assert pv_split.exact_match is None
    assert {t.hs_code_8 for t in pv_split.related_hs2022_targets} == {"85414200", "85414300"}

    blackmass = resolve_hs_concordance("854810")
    assert blackmass.matched is True
    assert {t.hs_code_8 for t in blackmass.related_hs2022_targets} == {"85491100", "85491300"}


def test_quantity_and_fx_normalization_preserves_raw_values() -> None:
    """Ensure kg->t and period USD->INR conversions log exact factors without faking weights."""
    kg_res = normalize_quantity_to_tonnes(25_000.0, "kg")
    assert kg_res.normalized_tonnes == 25.0
    assert kg_res.log_entry and "0.001" in kg_res.log_entry

    pcs_res = normalize_quantity_to_tonnes(10_000.0, "u")
    assert pcs_res.normalized_tonnes is None
    assert pcs_res.log_entry and "Skipped mass normalization" in pcs_res.log_entry

    unit_val = compute_unit_value_usd_per_t(500_000.0, kg_res.normalized_tonnes)
    assert unit_val == 20_000.0

    fx = normalize_usd_to_inr_crore(1_000_000.0, period="2024")
    assert fx.fx_rate_used == 83.68
    assert fx.fx_source_id == "src-fx-rbi-cy2024"
    assert fx.inr_crore == pytest.approx(8.368, abs=1e-4)

    missing_fx = normalize_usd_to_inr_crore(1_000_000.0, period="1999")
    assert missing_fx.inr_crore is None
    assert missing_fx.log_entry and "INR conversion omitted" in missing_fx.log_entry


def test_trade_analytics_cagr_hhi_rca_balance_and_mirror() -> None:
    """Validate deterministic math for CAGR, HHI, RCA, trade balance, and mirror gaps."""
    assert compute_cagr_pct(100.0, 144.0, 2) == pytest.approx(20.0, abs=1e-2)
    assert compute_hhi_from_values({"China": 60.0, "South Korea": 40.0}) == 5200.0
    assert compute_mirror_discrepancy_pct(115.0, 100.0) == pytest.approx(15.0, abs=1e-2)

    rca, _ = compute_rca_index(
        india_hs_export_usd=100.0,
        india_total_exports_usd=10_000.0,
        world_hs_export_usd=5_000.0,
        world_total_exports_usd=1_000_000.0,
    )
    assert rca == pytest.approx(2.0, abs=1e-3)

    now = datetime.now(UTC)
    obs = [
        TradeObservationSchema(
            observation_id="obs-c1",
            hs_code="28369100",
            hs_revision="HS 2022",
            commodity_name="Lithium Carbonates",
            period="2022",
            frequency="annual",
            flow_direction="import",
            origin_country="China",
            is_china=True,
            import_value_usd=100_000_000.0,
            normalized_qty_tonnes=5_000.0,
            source_id="src-demo-trade-001",
            retrieved_at=now,
            is_illustrative=False,
        ),
        TradeObservationSchema(
            observation_id="obs-c2",
            hs_code="28369100",
            hs_revision="HS 2022",
            commodity_name="Lithium Carbonates",
            period="2024",
            frequency="annual",
            flow_direction="import",
            origin_country="China",
            is_china=True,
            import_value_usd=120_000_000.0,
            normalized_qty_tonnes=6_000.0,
            mirror_reported_usd=100_000_000.0,
            source_id="src-demo-trade-001",
            retrieved_at=now,
            is_illustrative=False,
        ),
        TradeObservationSchema(
            observation_id="obs-k2",
            hs_code="28369100",
            hs_revision="HS 2022",
            commodity_name="Lithium Carbonates",
            period="2024",
            frequency="annual",
            flow_direction="import",
            origin_country="South Korea",
            is_china=False,
            import_value_usd=80_000_000.0,
            normalized_qty_tonnes=4_000.0,
            source_id="src-demo-trade-001",
            retrieved_at=now,
            is_illustrative=False,
        ),
        TradeObservationSchema(
            observation_id="obs-exp2",
            hs_code="28369100",
            hs_revision="HS 2022",
            commodity_name="Lithium Carbonates",
            period="2024",
            frequency="annual",
            flow_direction="export",
            origin_country="World",
            is_china=False,
            import_value_usd=10_000_000.0,
            source_id="src-demo-trade-001",
            retrieved_at=now,
            is_illustrative=False,
        ),
    ]
    # Note: analytics excludes origin "World" on imports; include partner-specific export cleanly
    obs[3].origin_country = "UAE"
    report = compute_corridor_analytics(obs, include_illustrative=False)
    assert report.corridor_count == 1
    item = report.items[0]
    assert item.total_import_usd == 200_000_000.0
    assert item.total_export_usd == 10_000_000.0
    assert item.trade_balance_usd == -190_000_000.0
    assert item.china_share_pct == 60.0
    assert item.hhi_basis == "full_partner_disaggregation"
    assert item.hhi_score == 5200.0
    assert item.unit_value_usd_per_t == 20_000.0
    assert item.cagr_pct == pytest.approx(41.42, abs=0.05)  # 100M -> 200M over 2 yrs
    assert item.mirror_gap_pct == pytest.approx(20.0, abs=0.05)
    assert item.rca_index is None


def test_alembic_0006_registry_catalog_and_analytics_api(tmp_path: Path) -> None:
    """Verify Alembic 0006 migration + Source Registry, Sync Runs, Catalog & Analytics routes."""
    db_file = tmp_path / "alembic_0006.db"
    db_url = f"sqlite:///{db_file.as_posix()}"
    backend_dir = Path(__file__).resolve().parents[1]
    alembic_cfg = Config(str(backend_dir / "alembic.ini"))
    alembic_cfg.set_main_option("script_location", str(backend_dir / "alembic"))
    alembic_cfg.set_main_option("sqlalchemy.url", db_url)
    command.upgrade(alembic_cfg, "head")

    engine = create_engine(db_url, connect_args={"check_same_thread": False})
    session_local = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    with session_local() as db:
        seed_anchor_fixtures(db)

    def _override_db() -> Generator[object, None, None]:
        db = session_local()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = _override_db
    try:
        with TestClient(app) as client:
            reg = client.get("/api/v1/sources/registry")
            assert reg.status_code == 200
            reg_items = reg.json()
            assert len(reg_items) == 18
            by_key = {item["source_key"]: item for item in reg_items}
            assert by_key["src-reg-tradestat"]["access_mechanism"] == "manual_import"
            assert by_key["src-reg-cpcb-epr"]["license_classification"] == "restricted_portal"
            assert by_key["src-reg-usgs-mcs"]["access_mechanism"] == "official_download"
            assert by_key["src-reg-ibm-myb"]["access_mechanism"] == "document_parse"
            assert by_key["src-reg-ibm-nmi"]["access_mechanism"] == "document_parse"
            assert by_key["src-reg-minmines-ncmm"]["access_mechanism"] == "document_parse"
            assert by_key["src-reg-kabil"]["access_mechanism"] == "document_parse"
            assert by_key["src-reg-gsi-ngdr"]["access_mechanism"] == "manual_import"
            assert by_key["src-reg-gsi-ngdr"]["license_classification"] == "restricted_portal"

            cat = client.get("/api/v1/trade/catalog")
            assert cat.status_code == 200
            assert len(cat.json()) >= 25

            conc = client.get("/api/v1/trade/concordance/854140")
            assert conc.status_code == 200
            assert conc.json()["matched"] is True

            analytics = client.get("/api/v1/trade/analytics")
            assert analytics.status_code == 200
            assert analytics.json()["corridor_count"] >= 1

            runs = client.get("/api/v1/sources/sync-runs")
            assert runs.status_code == 200
            assert isinstance(runs.json(), list)
    finally:
        app.dependency_overrides.clear()
        engine.dispose()


def test_postgres_0006_registry_and_sync_run_restart_persistence() -> None:
    """Verify Alembic 0006 upgrade + External Source Registry sync runs survive PG restart."""
    settings = get_settings()
    if not settings.database_url.startswith("postgresql"):
        pytest.skip("PostgreSQL database_url not configured")

    backend_dir = Path(__file__).resolve().parents[1]
    alembic_cfg = Config(str(backend_dir / "alembic.ini"))
    alembic_cfg.set_main_option("script_location", str(backend_dir / "alembic"))
    alembic_cfg.set_main_option("sqlalchemy.url", settings.database_url)
    command.upgrade(alembic_cfg, "head")

    try:
        factory_1 = create_session_factory(settings.database_url)
        with factory_1() as db:
            db.execute(text("SELECT 1"))
    except Exception as exc:
        pytest.skip(f"Live PostgreSQL not reachable: {exc}")

    created_sync_id: str | None = None
    try:
        with factory_1() as db1:
            sync_res = record_external_sync_run(
                db1,
                source_key="src-reg-un-comtrade",
                endpoint_or_file="https://comtradeapi.un.org/data/v1/get/C/A/HS",
                access_mechanism="official_api",
                query_params={"period": "2024", "hs_count": "29"},
                content_hash="sha256:test_0006_restart",
                records_fetched=10,
                records_upserted=10,
                warnings=[],
                status="completed",
                cursor_updates={"last_period": "2024"},
            )
            created_sync_id = sync_res.sync_run_id
    finally:
        factory_1.kw["bind"].dispose()

    factory_2 = create_session_factory(settings.database_url)
    try:
        with factory_2() as db2:
            runs = list_external_sync_runs(db2, source_key="src-reg-un-comtrade", limit=5)
            assert any(r.sync_run_id == created_sync_id for r in runs)
            reg = db2.get(ExternalSourceRegistryORM, "src-reg-un-comtrade")
            assert reg is not None
            assert reg.cursor_state_json.get("last_period") == "2024"
    finally:
        if created_sync_id:
            with factory_2() as db2:
                db2.query(ExternalSyncRunORM).filter(
                    ExternalSyncRunORM.sync_run_id == created_sync_id
                ).delete()
                db2.commit()
        factory_2.kw["bind"].dispose()


def test_comtrade_monthly_export_multipartner_and_mirror() -> None:
    """Verify monthly C/M/HS routing, M+X flows, multi-partner parsing & mirror gap."""
    captured_urls: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        captured_urls.append(str(request.url))
        reporter = request.url.params.get("reporterCode")
        if reporter == "156":
            # China mirror export reported to India (partnerCode=699, flowCode=X)
            return httpx.Response(
                200,
                json={
                    "data": [
                        {
                            "period": "202405",
                            "reporterCode": 156,
                            "flowCode": "X",
                            "partnerCode": 699,
                            "partner2Code": 0,
                            "classificationCode": "H6",
                            "cmdCode": "280530",
                            "customsCode": "C00",
                            "motCode": 0,
                            "netWgt": 90_000.0,
                            "primaryValue": 10_000_000.0,
                        }
                    ]
                },
            )
        # India (699) monthly C/M/HS import & export with World, China, and Australia
        return httpx.Response(
            200,
            json={
                "data": [
                    {
                        "period": "202405",
                        "reporterCode": 699,
                        "flowCode": "M",
                        "partnerCode": 0,
                        "partner2Code": 0,
                        "classificationCode": "H6",
                        "cmdCode": "280530",
                        "customsCode": "C00",
                        "motCode": 0,
                        "netWgt": 200_000.0,
                        "primaryValue": 20_000_000.0,
                    },
                    {
                        "period": "202405",
                        "reporterCode": 699,
                        "flowCode": "M",
                        "partnerCode": 156,
                        "partner2Code": 0,
                        "classificationCode": "H6",
                        "cmdCode": "280530",
                        "customsCode": "C00",
                        "motCode": 0,
                        "netWgt": 100_000.0,
                        "primaryValue": 12_000_000.0,
                    },
                    {
                        "period": "202405",
                        "reporterCode": 699,
                        "flowCode": "M",
                        "partnerCode": 36,
                        "partnerDesc": "Australia",
                        "partner2Code": 0,
                        "classificationCode": "H6",
                        "cmdCode": "280530",
                        "customsCode": "C00",
                        "motCode": 0,
                        "netWgt": 50_000.0,
                        "primaryValue": 5_000_000.0,
                    },
                    {
                        "period": "202405",
                        "reporterCode": 699,
                        "flowCode": "X",
                        "partnerCode": 0,
                        "partner2Code": 0,
                        "classificationCode": "H6",
                        "cmdCode": "280530",
                        "customsCode": "C00",
                        "motCode": 0,
                        "netWgt": 10_000.0,
                        "primaryValue": 2_000_000.0,
                    },
                    {
                        "period": "202405",
                        "reporterCode": 699,
                        "flowCode": "X",
                        "partnerCode": 156,
                        "partner2Code": 0,
                        "classificationCode": "H6",
                        "cmdCode": "280530",
                        "customsCode": "C00",
                        "motCode": 0,
                        "netWgt": 5_000.0,
                        "primaryValue": 1_000_000.0,
                    },
                ]
            },
        )

    with httpx.Client(transport=httpx.MockTransport(handler)) as client:
        # First verify connector hits monthly Data API endpoint
        raw_res = fetch_un_comtrade_raw(
            hs_codes=["28053000"],
            period="202405",
            subscription_key="secret-test-key",
            frequency="monthly",
            flow_codes="M,X",
            client=client,
            rate_limiter=ComtradeRateLimiter(min_interval_seconds=0.0),
            sleep_fn=lambda _: None,
        )
        assert raw_res.source_endpoint == MONTHLY_DATA_API_URL
        assert any(u.startswith(MONTHLY_DATA_API_URL) for u in captured_urls)

        # Verify parse_un_comtrade_payload preserves all named partners + derived RoW + mirror gap
        obs = parse_un_comtrade_payload(
            raw_res.raw_rows,
            source_id="src-test-monthly",
            retrieved_at=datetime.now(UTC),
            frequency="monthly",
            mirror_map={("28053000", "202405"): 10_000_000.0},
            apply_fx_normalization=True,
        )
        imp = [o for o in obs if o.flow_direction == "import"]
        exp = [o for o in obs if o.flow_direction == "export"]
        assert len(imp) == 3  # Australia (36), China (156), Rest of World (3M residual)
        assert len(exp) == 2  # China + Rest of World export
        chn_imp = next(o for o in imp if o.origin_country == "China")
        row_imp = next(o for o in imp if o.origin_country == "Rest of World")
        assert chn_imp.frequency == "monthly"
        assert chn_imp.period == "202405"
        assert chn_imp.normalized_qty_tonnes == 100.0
        assert chn_imp.unit_value_usd_per_t == 120_000.0
        assert chn_imp.mirror_reported_usd == 10_000_000.0
        assert chn_imp.mirror_gap_pct == pytest.approx(20.0, abs=0.05)
        assert chn_imp.fx_rate_used == 83.68
        assert row_imp.import_value_usd == 3_000_000.0  # 20M - (12M + 5M)


def test_tradestat_dgcis_csv_importer_and_rollback(tmp_path: Path) -> None:
    """Validate CSV ingestion sets access_mechanism=manual_import & rolls back bad rows."""
    db_file = tmp_path / "csv_import.db"
    engine = create_engine(
        f"sqlite:///{db_file.as_posix()}", connect_args={"check_same_thread": False}
    )
    from app.models.entities import Base

    Base.metadata.create_all(bind=engine)
    session_local = sessionmaker(autocommit=False, autoflush=False, bind=engine)

    def _override_db() -> Generator[object, None, None]:
        db = session_local()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = _override_db
    try:
        with TestClient(app) as client:
            bad = client.post(
                "/api/v1/trade/import-csv",
                json={
                    "source_authority": "tradestat",
                    "file_name": "bad_export.csv",
                    "source_url": "https://tradestat.commerce.gov.in/",
                    "csv_content": "hs_code,period,partner,value_usd\n8507,2024,China,bad_number",
                },
            )
            assert bad.status_code == 400

            good_csv = (
                "hs_code,period,partner,flow,value_usd,quantity,unit\n"
                "85051190,2024,China,import,80000000,1500000,kg\n"
                "85051190,2024,Japan,import,20000000,250000,kg\n"
                "85051190,2024,Germany,export,5000000,50000,kg\n"
            )
            ok = client.post(
                "/api/v1/trade/import-csv",
                json={
                    "source_authority": "dgcis",
                    "file_name": "dgcis_magnets_2024.csv",
                    "source_url": "https://ftddp.dgciskol.gov.in/",
                    "publication_date": "2026-10-15",
                    "csv_content": good_csv,
                },
            )
            assert ok.status_code == 201
            body = ok.json()
            assert body["access_mechanism"] == "manual_import"
            assert body["observations_imported"] == 3
            assert all(o["is_illustrative"] is False for o in body["imported_observations"])
            assert body["imported_observations"][0]["normalized_qty_tonnes"] == 1500.0
            assert body["imported_observations"][0]["china_share_pct"] == 80.0

            analytics = client.get("/api/v1/trade/analytics?sector_vertical=copper_alu_silver_ree")
            assert analytics.status_code == 200
            item = analytics.json()["items"][0]
            assert item["hs_code"] == "85051190"
            assert item["total_import_usd"] == 100_000_000.0
            assert item["total_export_usd"] == 5_000_000.0
            assert item["trade_balance_usd"] == -95_000_000.0
            assert item["hhi_basis"] == "full_partner_disaggregation"
    finally:
        app.dependency_overrides.clear()
        engine.dispose()


def test_openalex_cursor_pagination_incremental_and_doi_deduplication() -> None:
    """Verify cursor=* paging with API key, updated_date filter, and DOI dedup."""
    captured_params: list[dict[str, str]] = []

    def handler(request: httpx.Request) -> httpx.Response:
        params = dict(request.url.params)
        captured_params.append(params)
        cur = params.get("cursor")
        if cur == "*":
            return httpx.Response(
                200,
                json={
                    "meta": {"next_cursor": "cursor-page-2"},
                    "results": [
                        {
                            "id": "https://openalex.org/W1001",
                            "doi": "https://doi.org/10.1000/EXISTING.DOI",
                            "title": "Already ingested study",
                            "publication_date": "2025-01-10",
                            "updated_date": "2026-11-10",
                            "cited_by_count": 12,
                        },
                        {
                            "id": "https://openalex.org/W1002",
                            "doi": "https://doi.org/10.1000/NEW.STUDY.1",
                            "title": "Novel LFP Black Mass Leaching Process",
                            "publication_date": "2025-06-15",
                            "updated_date": "2026-11-28",
                            "cited_by_count": 19,
                        },
                    ],
                },
            )
        return httpx.Response(
            200,
            json={
                "meta": {"next_cursor": None},
                "results": [
                    {
                        "id": "https://openalex.org/W1003",
                        "doi": "https://doi.org/10.1000/NEW.STUDY.2",
                        "title": "Direct Cathode Regeneration Pilot Report",
                        "publication_date": "2026-02-01",
                        "updated_date": "2026-12-01",
                        "cited_by_count": 8,
                    }
                ],
            },
        )

    with httpx.Client(transport=httpx.MockTransport(handler)) as client:
        res = scout_openalex_works(
            query="LFP recycling",
            agent_id="global_tech_scout",
            run_id="run-oa-cur",
            entity_ids=["ent-mat-lfp"],
            per_page=2,
            max_pages=2,
            api_key="test-oa-free-key",
            from_updated_date="2026-11-01",
            existing_dois={"10.1000/existing.doi"},
            client=client,
        )

    assert res.error is None
    assert res.pages_fetched == 2
    assert res.duplicates_skipped == 1
    assert len(res.findings) == 2
    assert res.latest_updated_date == "2026-12-01"
    assert res.content_hash.startswith("sha256:")
    assert captured_params[0]["cursor"] == "*"
    assert "from_updated_date:2026-11-01" in captured_params[0]["filter"]
    assert captured_params[1]["cursor"] == "cursor-page-2"


def test_patent_adapters_and_manual_corporate_filing_import(tmp_path: Path) -> None:
    """Verify EPO OPS, PatentsView & BSE/NSE manual filing preserve non-API labels."""
    # Unconfigured keys degrade cleanly with explicit warning
    skipped = scout_epo_ops_patents("ic=H01M10/54", None, None, "run-1", [])
    assert skipped.findings == []
    assert any("EPO_OPS_KEY" in w for w in skipped.warnings)

    def patent_handler(request: httpx.Request) -> httpx.Response:
        if "auth/accesstoken" in str(request.url):
            return httpx.Response(200, json={"access_token": "tok-123"})
        if "ops.epo.org" in str(request.url):
            return httpx.Response(
                200,
                json={
                    "ops:world-patent-data": {
                        "ops:biblio-search": {
                            "ops:search-result": {
                                "exchange-documents": [
                                    {
                                        "@country": "EP",
                                        "@doc-number": "4123456",
                                        "@kind": "A1",
                                        "@date-publ": "20250912",
                                        "bibliographic-data": {
                                            "invention-title": [
                                                {"$": "Hydrometallurgical LFP Li Recovery"}
                                            ]
                                        },
                                    }
                                ]
                            }
                        }
                    }
                },
            )
        return httpx.Response(
            200,
            json={
                "patents": [
                    {
                        "patent_id": "12004567",
                        "patent_title": "Selective Lithium Extraction from Black Mass",
                        "patent_date": "2025-11-03",
                    }
                ]
            },
        )

    with httpx.Client(transport=httpx.MockTransport(patent_handler)) as pclient:
        epo = scout_epo_ops_patents(
            "ic=H01M10/54",
            "epo-key",
            "epo-secret",
            "run-pat-1",
            ["ent-mat-lfp"],
            client=pclient,
        )
        pv = scout_patentsview_patents(
            "Lithium Extraction",
            "pv-key",
            "run-pat-2",
            ["ent-mat-lfp"],
            client=pclient,
        )

    assert epo.error is None and len(epo.findings) == 1
    assert epo.findings[0].value == "EP4123456A1"
    assert epo.findings[0].is_illustrative is False
    assert pv.error is None and len(pv.findings) == 1
    assert pv.findings[0].value == "US12004567"

    # Verify POST /api/v1/ingestion/filings/import persists BSE/NSE manual filing cleanly
    db_file = tmp_path / "filings.db"
    engine = create_engine(
        f"sqlite:///{db_file.as_posix()}", connect_args={"check_same_thread": False}
    )
    from app.models.entities import Base

    Base.metadata.create_all(bind=engine)
    session_local = sessionmaker(autocommit=False, autoflush=False, bind=engine)

    def _override_db() -> Generator[object, None, None]:
        db = session_local()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = _override_db
    try:
        with TestClient(app) as client:
            res = client.post(
                "/api/v1/ingestion/filings/import",
                json={
                    "filing_authority": "bse_nse",
                    "entity_name": "Lohum / Listed Recycling Peer",
                    "reference_code": "BSE-543210-FY26",
                    "title": "FY26 Investor Presentation: Commercial Hydromet Plant Capacity",
                    "document_url": "https://www.bseindia.com/xml-data/corpfiling/AttachHis/demo.pdf",
                    "publication_date": "2026-10-28",
                    "excerpt": (
                        "Announced 10,000 TPA black mass hydromet processing line commissioning."
                    ),
                    "numeric_value": 10000,
                    "unit": "TPA",
                    "access_mechanism": "manual_import",
                },
            )
            assert res.status_code == 201
            body = res.json()
            assert body["source"]["access_mechanism"] == "manual_import"
            assert body["finding"]["claim_type"] == "company_claim"
            assert body["finding"]["status"] == "needs_validation"
            assert body["content_hash"].startswith("sha256:")
    finally:
        app.dependency_overrides.clear()
        engine.dispose()


def test_policy_ingestion_parsing_and_review_audit(tmp_path: Path) -> None:
    """Verify baseline policy seeding, deterministic document parsing, and review audit."""
    db_file = tmp_path / "policy.db"
    engine = create_engine(
        f"sqlite:///{db_file.as_posix()}", connect_args={"check_same_thread": False}
    )
    from app.models.entities import Base

    Base.metadata.create_all(bind=engine)
    session_local = sessionmaker(autocommit=False, autoflush=False, bind=engine)

    def _override_db() -> Generator[object, None, None]:
        db = session_local()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = _override_db
    try:
        with TestClient(app) as client:
            list_res = client.get("/api/v1/policy/regulations")
            assert list_res.status_code == 200
            regs = list_res.json()
            assert len(regs) >= 6
            authorities = {item["authority"] for item in regs}
            assert {"CPCB", "MNRE", "MHI", "CBIC", "BIS"}.issubset(authorities)

            parse_res = client.post(
                "/api/v1/ingestion/policy/parse",
                json={
                    "authority": "CBIC",
                    "instrument_type": "customs_tariff",
                    "title": (
                        "CBIC Notification No. 14/2026-Customs — Cathode Precursor BCD Exemption"
                    ),
                    "notification_ref": "Notification No. 14/2026-Customs",
                    "source_url": (
                        "https://www.cbic.gov.in/resources/htdocs-cbec/customs/cs-act/"
                        "notifications/notfns-2026/cs14-2026.pdf"
                    ),
                    "effective_date": "2026-11-15",
                    "document_text": (
                        "Exempts lithium carbonate (HS 28369100) and LiFePO4 cathode materials "
                        "(HS 28429090) from Basic Customs Duty BCD 0% effective immediately, "
                        "subject to BIS IS 16046 verification."
                    ),
                    "access_mechanism": "document_parse",
                },
            )
            assert parse_res.status_code == 201
            parsed = parse_res.json()
            reg = parsed["regulation"]
            assert reg["authority"] == "CBIC"
            assert reg["access_mechanism"] == "document_parse"
            assert reg["review_status"] == "needs_validation"
            assert reg["is_illustrative"] is False
            assert "28369100" in reg["hs_codes"]
            assert "28429090" in reg["hs_codes"]
            assert "28369100" in parsed["extracted_hs_codes"]
            assert any("0%" in rate for rate in parsed["extracted_rates"])
            assert any("IS 16046" in std for std in parsed["extracted_standards"])
            assert parsed["content_hash"].startswith("sha256:")

            reg_id = reg["regulation_id"]
            rev_res = client.post(
                f"/api/v1/policy/regulations/{reg_id}/review",
                json={
                    "review_status": "validated",
                    "reviewer": "compliance_analyst",
                    "rationale": "Cross-checked Notification No. 14/2026-Customs gazette PDF.",
                },
            )
            assert rev_res.status_code == 200
            assert rev_res.json()["review_status"] == "validated"
    finally:
        app.dependency_overrides.clear()
        engine.dispose()


def test_postgres_policy_regulation_restart_persistence() -> None:
    """Verify policy parsing & review persist across fresh PostgreSQL sessions."""
    settings = get_settings()
    if not settings.database_url.startswith("postgresql"):
        pytest.skip("PostgreSQL not configured in settings.database_url")

    factory = create_session_factory(settings.database_url)
    reg_id: str
    with factory() as db:
        from app.schemas.domain import PolicyParseRequest
        from app.services.policy_ingestion import (
            parse_and_ingest_policy_document,
            review_policy_regulation,
        )

        parsed = parse_and_ingest_policy_document(
            db,
            PolicyParseRequest(
                authority="BIS",
                instrument_type="qco",
                title="BIS Quality Control Order — Solar PV Modules Test Check",
                notification_ref="S.O. 9999(E) Test",
                source_url="https://www.bis.gov.in/wp-content/uploads/test-qco.pdf",
                document_text=(
                    "Mandatory conformity to IS 14286 for crystalline silicon PV modules "
                    "classified under HS 85414300."
                ),
                access_mechanism="document_parse",
            ),
        )
        reg_id = parsed.regulation.regulation_id
        review_policy_regulation(
            db,
            regulation_id=reg_id,
            review_status="validated",
            reviewer="pytest_pg_audit",
            rationale="Verified PostgreSQL persistence across session teardown.",
        )

    # New session simulates restart
    with factory() as db2:
        from app.models.entities import PolicyRegulationORM

        row = db2.get(PolicyRegulationORM, reg_id)
        assert row is not None
        assert row.review_status == "validated"
        assert "85414300" in (row.hs_codes_json or [])
        db2.execute(
            text("DELETE FROM audit_events WHERE entity_id = :eid"), {"eid": reg_id}
        )
        db2.execute(
            text(
                "DELETE FROM external_sync_runs "
                "WHERE endpoint_or_file = 'https://www.bis.gov.in/wp-content/uploads/test-qco.pdf'"
            )
        )
        db2.delete(row)
        db2.commit()


def test_rem01_chronological_period_sorting_and_cagr_isolation() -> None:
    """Verify REM-01: chronological CY/FY/H1/monthly parsing and live-vs-illustrative CAGR."""
    from app.services.trade_analytics import parse_period_chronology

    p_cy24 = parse_period_chronology("CY2024")
    p_fy25 = parse_period_chronology("FY25")
    p_h1 = parse_period_chronology("FY26-H1")
    p_may24 = parse_period_chronology("202405")

    assert p_cy24.span_kind == "annual" and p_cy24.series_year == 2024
    assert p_fy25.span_kind == "annual" and p_fy25.series_year == 2025
    assert p_h1.span_kind == "half_year" and p_h1.series_year is None
    assert p_may24.span_kind == "monthly" and p_may24.series_year is None
    assert p_may24.sort_key < p_cy24.sort_key < p_fy25.sort_key < p_h1.sort_key

    now = datetime.now(UTC)
    obs_mixed = [
        TradeObservationSchema(
            observation_id="obs-live-2024",
            hs_code="28369100",
            hs_revision="HS2022",
            commodity_name="Lithium Carbonates",
            origin_country="China",
            is_china=True,
            period="CY2024",
            frequency="annual",
            flow_direction="import",
            import_value_usd=100_000_000.0,
            quantity=5_000_000.0,
            quantity_unit="kg",
            normalized_qty_tonnes=5000.0,
            unit_value_usd_per_t=20_000.0,
            source_id="src-live",
            retrieved_at=now,
            is_illustrative=False,
        ),
        TradeObservationSchema(
            observation_id="obs-illus-fy26h1",
            hs_code="28369100",
            hs_revision="HS2022",
            commodity_name="Lithium Carbonates",
            origin_country="China",
            is_china=True,
            period="FY26-H1",
            frequency="annual",  # intentionally mislabeled like fixture to verify guard
            flow_direction="import",
            import_value_usd=210_000_000.0,
            quantity=None,
            quantity_unit="unknown_mixed_units",
            source_id="src-illus",
            retrieved_at=now,
            is_illustrative=True,
        ),
        TradeObservationSchema(
            observation_id="obs-live-202405",
            hs_code="28369100",
            hs_revision="HS2022",
            commodity_name="Lithium Carbonates",
            origin_country="China",
            is_china=True,
            period="202405",
            frequency="monthly",
            flow_direction="import",
            import_value_usd=12_000_000.0,
            source_id="src-live",
            retrieved_at=now,
            is_illustrative=False,
        ),
    ]
    res = compute_corridor_analytics(obs_mixed, include_illustrative=True)
    assert res.corridor_count == 1
    item = res.items[0]
    # Live CY2024 MUST NOT be masked by illustrative FY26-H1
    assert item.latest_period == "CY2024"
    assert item.unit_value_usd_per_t == 20_000.0
    # Half-year FY26-H1 and monthly 202405 MUST NOT be mixed into annual CAGR
    assert item.cagr_pct is None

    # Adding live CY2022 computes clean 2-year CAGR (64M -> 100M = +25.0%)
    obs_mixed.append(
        TradeObservationSchema(
            observation_id="obs-live-2022",
            hs_code="28369100",
            hs_revision="HS2022",
            commodity_name="Lithium Carbonates",
            origin_country="China",
            is_china=True,
            period="CY2022",
            frequency="annual",
            flow_direction="import",
            import_value_usd=64_000_000.0,
            source_id="src-live",
            retrieved_at=now,
            is_illustrative=False,
        )
    )
    res2 = compute_corridor_analytics(obs_mixed, include_illustrative=True)
    assert res2.items[0].cagr_pct == 25.0
    assert res2.items[0].cagr_periods_used == "CY2022..CY2024"


def test_rem02_idempotent_normalization_backfill(tmp_path: Path) -> None:
    """Verify REM-02 normalization backfill preserves raw values and is idempotent."""
    from app.models.entities import AuditEventORM, Base, TradeObservationORM
    from app.services.trade_store import backfill_live_trade_normalization

    db_file = tmp_path / "rem02.db"
    engine = create_engine(
        f"sqlite:///{db_file.as_posix()}", connect_args={"check_same_thread": False}
    )
    Base.metadata.create_all(bind=engine)
    session_local = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    now = datetime.now(UTC)

    with session_local() as db:
        db.add(
            TradeObservationORM(
                observation_id="obs-rem02-cy24",
                hs_code="28369100",
                hs_revision="HS2022",
                commodity_name="Lithium Carbonates",
                period="CY2024",
                frequency="annual",
                flow_direction="import",
                origin_country="China",
                partner_code="156",
                is_china=True,
                import_value_usd=10_000_000.0,
                quantity=500_000.0,
                quantity_unit="kg",
                normalized_qty_tonnes=None,
                unit_value_usd_per_t=None,
                fx_rate_used=None,
                fx_source_id=None,
                import_value_inr_crore=None,
                source_id="src-test",
                retrieved_at=now,
                is_illustrative=False,
            )
        )
        # Unknown period retains NULL FX without fabrication
        db.add(
            TradeObservationORM(
                observation_id="obs-rem02-cy19",
                hs_code="28369100",
                hs_revision="HS2022",
                commodity_name="Lithium Carbonates",
                period="CY2019",
                frequency="annual",
                flow_direction="import",
                origin_country="China",
                partner_code="156",
                is_china=True,
                import_value_usd=5_000_000.0,
                quantity=250_000.0,
                quantity_unit="kg",
                normalized_qty_tonnes=None,
                unit_value_usd_per_t=None,
                fx_rate_used=None,
                fx_source_id=None,
                import_value_inr_crore=None,
                source_id="src-test",
                retrieved_at=now,
                is_illustrative=False,
            )
        )
        db.commit()

        first = backfill_live_trade_normalization(db)
        assert first == {"inspected": 2, "updated": 2}
        row24 = db.get(TradeObservationORM, "obs-rem02-cy24")
        assert row24 is not None
        assert row24.quantity == 500_000.0  # preserved raw kg
        assert row24.import_value_usd == 10_000_000.0  # preserved raw USD
        assert row24.normalized_qty_tonnes == 500.0
        assert row24.unit_value_usd_per_t == 20_000.0
        assert row24.fx_rate_used == 83.68
        assert row24.fx_source_id == "src-fx-rbi-cy2024"
        assert row24.import_value_inr_crore == 83.68

        row19 = db.get(TradeObservationORM, "obs-rem02-cy19")
        assert row19 is not None
        assert row19.normalized_qty_tonnes == 250.0
        assert row19.unit_value_usd_per_t == 20_000.0
        assert row19.fx_rate_used is None
        assert row19.import_value_inr_crore is None

        # Second run must be idempotent (0 updates)
        second = backfill_live_trade_normalization(db)
        assert second == {"inspected": 2, "updated": 0}
        assert db.query(AuditEventORM).filter_by(action="trade_normalization_backfill").count() == 1
    engine.dispose()
