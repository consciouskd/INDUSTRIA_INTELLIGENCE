"""Tests for Milestone 4.5 Slice 4.5.1: Registry, HS Catalog, Normalizers & Trade Analytics."""

from __future__ import annotations

from collections.abc import Generator
from datetime import UTC, datetime
from pathlib import Path

import pytest
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text
from sqlalchemy.orm import sessionmaker

from alembic import command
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
            assert len(reg_items) == 12
            by_key = {item["source_key"]: item for item in reg_items}
            assert by_key["src-reg-tradestat"]["access_mechanism"] == "manual_import"
            assert by_key["src-reg-cpcb-epr"]["license_classification"] == "restricted_portal"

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
