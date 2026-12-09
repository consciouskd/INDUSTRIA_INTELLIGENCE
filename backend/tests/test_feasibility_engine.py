"""Unit, analytical, API, and migration tests for Phase 4 Milestone 4A Feasibility Lab."""

from __future__ import annotations

from collections.abc import Generator
from pathlib import Path

import pytest
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.pool import StaticPool

from alembic import command
from app.core.config import get_settings
from app.db.session import create_session_factory, get_db
from app.fixtures.anchor_data import seed_anchor_fixtures
from app.main import app
from app.models.entities import AuditEventORM, Base, FinancialScenarioORM
from app.schemas.domain import FeasibilityAssumptionsInput, FeasibilityComputeRequest
from app.services.feasibility import (
    delete_feasibility_scenario,
    evaluate_and_save_feasibility,
    evaluate_feasibility_pure,
    get_feasibility_scenario,
    solve_irr_with_diagnostics,
)


def _make_full_assumptions(**overrides: object) -> FeasibilityAssumptionsInput:
    """Build explicit user assumptions for tests (nothing silently defaulted to zero)."""
    base: dict[str, object] = {
        "currency_basis": "Constant FY26 INR",
        "horizon_years": 5,
        "usd_inr_rate": 85.0,
        "annual_feedstock_capacity_tpa": 1000.0,
        "year1_utilization_pct": 100.0,
        "year2_utilization_pct": 100.0,
        "year3_plus_utilization_pct": 100.0,
        "recovery_yield_pct": 50.0,
        "product_purity_pct": 99.5,
        "selling_price_inr_per_tonne": 1_000_000.0,  # Rs 10L / tonne recovered
        "capex_inr_crore": 100.0,
        "cluster_preset": "custom",
        "land_lease_inr_lakh_per_year": 0.0,
        "feedstock_cost_inr_per_tonne": 100_000.0,
        "reagent_cost_inr_per_tonne": 50_000.0,
        "power_source": "grid_industrial",
        "power_kwh_per_tonne": 1000.0,
        "power_tariff_inr_per_kwh": 10.0,  # 10,000 INR/t
        "logistics_inr_per_tonne": 40_000.0,  # total var cost = 200,000 INR/t feedstock
        "fixed_om_inr_crore_per_year": 5.0,
        "corporate_tax_rate_pct": 25.0,
        "depreciation_years": 5,
        "receivable_days": 0.0,
        "inventory_days": 0.0,
        "payable_days": 0.0,
        "gst_itc_lag_days": 0.0,
        "gst_rate_pct": 18.0,
        "wacc_pct": 10.0,
    }
    base.update(overrides)
    return FeasibilityAssumptionsInput.model_validate(base)


def _sqlite_client(tmp_path: Path) -> Generator[TestClient, None, None]:
    db_file = tmp_path / "phase4_test.db"
    engine = create_engine(
        f"sqlite:///{db_file.as_posix()}",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(bind=engine)
    factory = create_session_factory(f"sqlite:///{db_file.as_posix()}")
    # Override factory to share the exact sqlite file via Alembic or SessionLocal
    from sqlalchemy.orm import sessionmaker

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
            yield client
    finally:
        app.dependency_overrides.clear()
        _ = factory
        engine.dispose()


def test_analytical_closed_form_dcf_npv_irr_and_wc_conservation() -> None:
    """Verify exact analytical match on revenue, EBITDA, depreciation tax shield, NPV & IRR."""
    # With zero WC days:
    # Revenue = 1000 * 0.50 * 1,000,000 / 1e7 = Rs 50 Cr/yr
    # Var OPEX = 1000 * (100k + 50k + 10k + 40k) / 1e7 = Rs 20 Cr/yr
    # Fixed OPEX = Rs 5 Cr/yr
    # EBITDA = 50 - 20 - 5 = Rs 25 Cr/yr
    # Dep = 100 / 5 = Rs 20 Cr/yr -> EBIT = 5 Cr -> Tax (25%) = 1.25 Cr
    # FCFF(1..5) = 25 - 1.25 = Rs 23.75 Cr/yr; Year 0 = -100 Cr
    # PV at 10% = 23.75 * (1 - 1.1^-5)/0.1 = 23.75 * 3.7907867694 = 90.03118577 -> NPV = -9.9688
    assumptions = _make_full_assumptions()
    result = evaluate_feasibility_pure(
        opportunity_id="opp-li-blackmass-hydromet",
        scenario_name="Closed Form Analytical Test",
        assumptions=assumptions,
    )

    assert result.evaluation_status == "evaluated"
    assert len(result.cashflow_schedule) == 6
    yr1 = result.cashflow_schedule[1]
    assert yr1.revenue_inr_crore == pytest.approx(50.0, abs=1e-4)
    assert yr1.variable_opex_inr_crore == pytest.approx(20.0, abs=1e-4)
    assert yr1.fixed_opex_inr_crore == pytest.approx(5.0, abs=1e-4)
    assert yr1.ebitda_inr_crore == pytest.approx(25.0, abs=1e-4)
    assert yr1.depreciation_inr_crore == pytest.approx(20.0, abs=1e-4)
    assert yr1.tax_inr_crore == pytest.approx(1.25, abs=1e-4)
    assert yr1.free_cash_flow_inr_crore == pytest.approx(23.75, abs=1e-4)

    expected_npv = -100.0 + 23.75 * sum(1.0 / (1.1**t) for t in range(1, 6))
    assert result.npv_inr_crore == pytest.approx(expected_npv, rel=1e-4)
    assert result.irr_detail.status == "unique_solution"
    assert result.irr_detail.irr_pct == pytest.approx(6.02, abs=0.01)
    assert result.payback_years == pytest.approx(100.0 / 23.75, abs=0.02)

    # Enable receivable/inventory/payable + GST ITC lag days; check WC conservation
    wc_assumptions = _make_full_assumptions(
        receivable_days=45.0, inventory_days=30.0, payable_days=30.0, gst_itc_lag_days=60.0
    )
    wc_res = evaluate_feasibility_pure(
        opportunity_id="opp-li-blackmass-hydromet",
        scenario_name="WC Conservation Check",
        assumptions=wc_assumptions,
    )
    total_delta_wc = sum(r.delta_working_capital_inr_crore for r in wc_res.cashflow_schedule)
    assert total_delta_wc == pytest.approx(0.0, abs=1e-3)
    assert wc_res.cashflow_schedule[-1].working_capital_level_inr_crore == 0.0
    assert wc_res.npv_inr_crore is not None and wc_res.npv_inr_crore < result.npv_inr_crore


def test_analytical_breakeven_and_negative_contribution_gate() -> None:
    """Verify exact EBITDA break-even identity and negative contribution handling."""
    assumptions = _make_full_assumptions()
    # Revenue per feed t = 500k; Var cost = 200k => contribution = 300k
    # Fixed OPEX = Rs 5 Cr => BE feedstock = 166.67 tpa (16.67%)
    res = evaluate_feasibility_pure("opp-1", "BreakEven Positive", assumptions)
    assert res.break_even.status == "achievable"
    assert res.break_even.contribution_margin_inr_per_feedstock_tonne == pytest.approx(
        300_000.0, abs=1.0
    )
    assert res.break_even.break_even_annual_feedstock_tonnes == pytest.approx(166.67, abs=0.05)
    assert res.break_even.break_even_utilization_pct == pytest.approx(16.67, abs=0.05)

    # 150k revenue < 200k variable cost => unachievable
    neg_assumptions = _make_full_assumptions(selling_price_inr_per_tonne=300_000.0)
    neg_res = evaluate_feasibility_pure("opp-1", "BreakEven Negative", neg_assumptions)
    assert neg_res.break_even.status == "unachievable_negative_contribution"
    assert neg_res.break_even.break_even_annual_feedstock_tonnes is None
    assert neg_res.break_even.break_even_utilization_pct is None


def test_missing_inputs_force_insufficient_data_without_silent_zeros() -> None:
    """Verify missing CAPEX, price, or FX rate locks evaluation to insufficient_data."""
    incomplete = FeasibilityAssumptionsInput(
        capex_inr_crore=None,
        annual_feedstock_capacity_tpa=1000.0,
        recovery_yield_pct=85.0,
        selling_price_usd_per_tonne=12_000.0,
        usd_inr_rate=None,  # Missing FX conversion rate!
    )
    res = evaluate_feasibility_pure("opp-li-blackmass-hydromet", "Incomplete Case", incomplete)
    assert res.evaluation_status == "insufficient_data"
    assert res.npv_inr_crore is None
    assert res.irr_detail.status == "insufficient_data"
    assert res.irr_detail.irr_pct is None
    assert res.break_even.status == "insufficient_data"
    assert "capex_inr_crore" in res.required_measurements
    assert any("usd_inr_rate" in m for m in res.required_measurements)
    assert "feedstock_cost_inr_per_tonne" in res.required_measurements

    # Also verify USD conversion matches equivalent INR price cleanly
    usd_case = _make_full_assumptions(
        selling_price_inr_per_tonne=None,
        selling_price_usd_per_tonne=12_000.0,
        usd_inr_rate=85.0,  # 12,000 * 85 = 1,020,000 INR/t
    )
    inr_equiv = _make_full_assumptions(selling_price_inr_per_tonne=1_020_000.0)
    usd_res = evaluate_feasibility_pure("opp-1", "USD Case", usd_case)
    inr_res = evaluate_feasibility_pure("opp-1", "INR Case", inr_equiv)
    assert usd_res.npv_inr_crore == pytest.approx(inr_res.npv_inr_crore or 0.0, abs=1e-4)
    assert any(bar.parameter_key == "usd_inr_rate" for bar in usd_res.tornado_sensitivity)


def test_irr_diagnostic_handles_no_root_and_multiple_sign_changes() -> None:
    """Ensure IRR solver refuses to fabricate or pick arbitrary roots on non-conventional flows."""
    # Exact dual roots at 10% and 20%: -100 + 230/(1+r) - 132/(1+r)^2 = 0
    ambiguous = solve_irr_with_diagnostics([-100.0, 230.0, -132.0])
    assert ambiguous.status == "multiple_sign_changes_ambiguous"
    assert ambiguous.sign_changes_count == 2
    assert ambiguous.irr_pct is None

    no_root = solve_irr_with_diagnostics([-100.0, -20.0, -10.0])
    assert no_root.status == "no_real_root"
    assert no_root.irr_pct is None

    normal = solve_irr_with_diagnostics([-100.0, 60.0, 60.0])
    assert normal.status == "unique_solution"
    assert normal.irr_pct == pytest.approx(13.07, abs=0.05)


def test_tornado_sensitivity_ordering_and_monotonicity() -> None:
    """Check sensitivity bars are sorted descending and respect economic directionality."""
    res = evaluate_feasibility_pure("opp-1", "Tornado Test", _make_full_assumptions())
    spreads = [bar.npv_spread_inr_crore for bar in res.tornado_sensitivity]
    assert spreads == sorted(spreads, reverse=True)
    by_key = {b.parameter_key: b for b in res.tornado_sensitivity}
    # Higher selling price => higher NPV; higher CAPEX & feedstock => lower NPV
    price_bar = by_key["selling_price_inr_per_tonne"]
    capex_bar = by_key["capex_inr_crore"]
    feed_bar = by_key["feedstock_cost_inr_per_tonne"]
    assert price_bar.high_input_npv_inr_crore > price_bar.low_input_npv_inr_crore
    assert capex_bar.high_input_npv_inr_crore < capex_bar.low_input_npv_inr_crore
    assert feed_bar.high_input_npv_inr_crore < feed_bar.low_input_npv_inr_crore


def test_feasibility_alembic_0005_and_api_crud(tmp_path: Path) -> None:
    """Verify Alembic 0005 upgrade + context, dry-run evaluate, save, list & delete API."""
    db_file = tmp_path / "alembic_0005.db"
    db_url = f"sqlite:///{db_file.as_posix()}"
    backend_dir = Path(__file__).resolve().parents[1]
    alembic_cfg = Config(str(backend_dir / "alembic.ini"))
    alembic_cfg.set_main_option("script_location", str(backend_dir / "alembic"))
    alembic_cfg.set_main_option("sqlalchemy.url", db_url)
    command.upgrade(alembic_cfg, "head")

    engine = create_engine(db_url, connect_args={"check_same_thread": False})
    from sqlalchemy.orm import sessionmaker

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
            ctx = client.get("/api/v1/feasibility/context/opp-li-blackmass-hydromet")
            assert ctx.status_code == 200
            ctx_body = ctx.json()
            assert ctx_body["opportunity"]["opportunity_id"] == "opp-li-blackmass-hydromet"
            assert len(ctx_body["cluster_presets"]) == 3
            assert ctx_body["sourced_benchmarks"]["capex_inr_crore"] is None

            # Dry run (save_scenario=False)
            payload = {
                "opportunity_id": "opp-li-blackmass-hydromet",
                "scenario_name": "Gujarat GIDC 5k TPA Case",
                "save_scenario": False,
                "assumptions": _make_full_assumptions(
                    annual_feedstock_capacity_tpa=5000.0,
                    capex_inr_crore=120.0,
                    cluster_preset="gidc_gujarat",
                    power_tariff_inr_per_kwh=7.8,
                    land_lease_inr_lakh_per_year=18.0,
                    horizon_years=10,
                    depreciation_years=10,
                ).model_dump(),
            }
            dry = client.post("/api/v1/feasibility/evaluate", json=payload)
            assert dry.status_code == 200
            dry_body = dry.json()
            assert dry_body["saved"] is False
            assert dry_body["scenario_id"] is None
            assert dry_body["evaluation_status"] == "evaluated"
            assert len(dry_body["cashflow_schedule"]) == 11

            # Save scenario (save_scenario=True)
            payload["save_scenario"] = True
            saved = client.post("/api/v1/feasibility/evaluate", json=payload)
            assert saved.status_code == 200
            saved_body = saved.json()
            assert saved_body["saved"] is True
            scenario_id = saved_body["scenario_id"]
            assert scenario_id and scenario_id.startswith("scn-")

            fetched = client.get(f"/api/v1/feasibility/scenarios/{scenario_id}")
            assert fetched.status_code == 200
            assert fetched.json()["npv_inr_crore"] == pytest.approx(saved_body["npv_inr_crore"])

            # Delete user-saved scenario works; deleting seeded baseline is rejected (400)
            baseline_del = client.delete("/api/v1/feasibility/scenarios/fin-demo-hydromet-base")
            assert baseline_del.status_code == 400

            user_del = client.delete(f"/api/v1/feasibility/scenarios/{scenario_id}")
            assert user_del.status_code == 200
            assert user_del.json()["deleted"] is True
            assert client.get(f"/api/v1/feasibility/scenarios/{scenario_id}").status_code == 404
    finally:
        app.dependency_overrides.clear()
        engine.dispose()


def test_postgres_feasibility_scenario_restart_persistence() -> None:
    """Verify Alembic 0005 + saved Feasibility Lab scenarios survive fresh engine restart."""
    settings = get_settings()
    if not settings.database_url.startswith("postgresql"):
        pytest.skip("PostgreSQL database_url not configured")

    backend_dir = Path(__file__).resolve().parents[1]
    alembic_cfg = Config(str(backend_dir / "alembic.ini"))
    alembic_cfg.set_main_option("script_location", str(backend_dir / "alembic"))
    alembic_cfg.set_main_option("sqlalchemy.url", settings.database_url)
    command.upgrade(alembic_cfg, "head")

    from sqlalchemy import text

    try:
        factory_1 = create_session_factory(settings.database_url)
        with factory_1() as db:
            db.execute(text("SELECT 1"))
    except Exception as exc:
        pytest.skip(f"Live PostgreSQL not reachable: {exc}")

    created_id: str | None = None
    owner_id = "pg-p4-verifier"
    try:
        with factory_1() as db1:
            saved = evaluate_and_save_feasibility(
                db1,
                FeasibilityComputeRequest(
                    opportunity_id="opp-li-blackmass-hydromet",
                    scenario_name="PG Restart Persistence Case",
                    save_scenario=True,
                    assumptions=_make_full_assumptions(),
                ),
                owner_id=owner_id,
            )
            assert saved.saved is True
            assert saved.scenario_id is not None
            created_id = saved.scenario_id
    finally:
        factory_1.kw["bind"].dispose()

    # Brand new engine simulating backend process restart
    factory_2 = create_session_factory(settings.database_url)
    try:
        with factory_2() as db2:
            assert created_id is not None
            loaded = get_feasibility_scenario(db2, created_id, owner_id=owner_id)
            assert loaded.scenario_name == "PG Restart Persistence Case"
            assert loaded.evaluation_status == "evaluated"
            assert len(loaded.cashflow_schedule) == 6
            assert loaded.npv_inr_crore is not None

            audits = (
                db2.query(AuditEventORM)
                .filter(AuditEventORM.entity_id == created_id)
                .all()
            )
            assert len(audits) == 1
            assert audits[0].action == "feasibility_scenario_saved"
    finally:
        if created_id:
            with factory_2() as db2:
                delete_feasibility_scenario(db2, created_id, owner_id=owner_id)
                db2.query(AuditEventORM).filter(AuditEventORM.entity_id == created_id).delete()
                db2.query(FinancialScenarioORM).filter(
                    FinancialScenarioORM.scenario_id == created_id
                ).delete()
                db2.commit()
        factory_2.kw["bind"].dispose()
