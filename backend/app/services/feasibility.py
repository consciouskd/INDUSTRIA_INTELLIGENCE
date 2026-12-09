"""Deterministic INR Feasibility Lab engine and PostgreSQL scenario persistence.

Zero fabricated economics guarantee:
- Missing required inputs stay explicit `None` and force `evaluation_status="insufficient_data"`.
- Sourced benchmarks are read-only context from Agents 1, 2, and 3; user assumptions are
  stored separately and never overwrite evidence or opportunity scores.
"""

from __future__ import annotations

from datetime import UTC, datetime
from uuid import uuid4

from sqlalchemy.orm import Session

from app.models.entities import (
    AuditEventORM,
    EvidenceFindingORM,
    FinancialScenarioORM,
    OpportunityORM,
    OpportunityScoreORM,
    ProcessRouteORM,
    TradeObservationORM,
)
from app.schemas.domain import (
    BreakEvenResultSchema,
    ClusterBenchmarkPresetSchema,
    FeasibilityAssumptionsInput,
    FeasibilityComputeRequest,
    FeasibilityContextResponse,
    FeasibilityScenarioDetailSchema,
    FinancialLayerMetrics,
    IrrComputationSchema,
    SourcedContextNoteSchema,
    TornadoBarSchema,
    UnitEconomicsSteadyStateSchema,
    YearlyCashFlowRow,
)
from app.services.research_store import (
    DEFAULT_WORKSPACE_OWNER,
    _ensure_utc,
    _to_summary,
    ensure_anchor_workspace_seeded,
)

INR_PER_CRORE = 10_000_000.0
INR_LAKH_TO_CRORE = 0.01

INDIA_CLUSTER_PRESETS: list[ClusterBenchmarkPresetSchema] = [
    ClusterBenchmarkPresetSchema(
        preset_id="gidc_gujarat",
        label="GIDC Gujarat (Dahej / Dholera Corridor)",
        state="Gujarat",
        grid_tariff_inr_per_kwh=7.8,
        re_open_access_tariff_inr_per_kwh=5.4,
        typical_land_lease_inr_lakh_per_year=18.0,
        disclosure_note=(
            "Illustrative planning assumption preset — replace with GERC tariff order and "
            "allotted GIDC plot lease schedule."
        ),
    ),
    ClusterBenchmarkPresetSchema(
        preset_id="midc_maharashtra",
        label="MIDC Maharashtra (Chakan / Patalganga Belt)",
        state="Maharashtra",
        grid_tariff_inr_per_kwh=8.9,
        re_open_access_tariff_inr_per_kwh=5.9,
        typical_land_lease_inr_lakh_per_year=24.0,
        disclosure_note=(
            "Illustrative planning assumption preset — replace with MERC HT industrial tariff "
            "and MIDC lease deed terms."
        ),
    ),
    ClusterBenchmarkPresetSchema(
        preset_id="sipcot_tamil_nadu",
        label="SIPCOT Tamil Nadu (Sriperumbudur / Hosur Belt)",
        state="Tamil Nadu",
        grid_tariff_inr_per_kwh=8.2,
        re_open_access_tariff_inr_per_kwh=5.3,
        typical_land_lease_inr_lakh_per_year=16.0,
        disclosure_note=(
            "Illustrative planning assumption preset — replace with TNERC HT industrial tariff "
            "and SIPCOT allotment terms."
        ),
    ),
]


def identify_missing_inputs(assumptions: FeasibilityAssumptionsInput) -> list[str]:
    """Return explicit list of missing required financial/technical inputs without zeroing."""
    missing: list[str] = []
    if assumptions.capex_inr_crore is None:
        missing.append("capex_inr_crore")
    if assumptions.annual_feedstock_capacity_tpa is None:
        missing.append("annual_feedstock_capacity_tpa")
    if assumptions.recovery_yield_pct is None:
        missing.append("recovery_yield_pct")

    if assumptions.selling_price_inr_per_tonne is None:
        if assumptions.selling_price_usd_per_tonne is None:
            missing.append(
                "selling_price_inr_per_tonne (or selling_price_usd_per_tonne + usd_inr_rate)"
            )
        elif assumptions.usd_inr_rate is None:
            missing.append("usd_inr_rate (required to convert USD selling price to INR)")

    if assumptions.feedstock_cost_inr_per_tonne is None:
        missing.append("feedstock_cost_inr_per_tonne")
    if assumptions.reagent_cost_inr_per_tonne is None:
        missing.append("reagent_cost_inr_per_tonne")
    if assumptions.power_kwh_per_tonne is None:
        missing.append("power_kwh_per_tonne")
    if assumptions.power_tariff_inr_per_kwh is None:
        missing.append("power_tariff_inr_per_kwh")
    if assumptions.logistics_inr_per_tonne is None:
        missing.append("logistics_inr_per_tonne")
    if assumptions.fixed_om_inr_crore_per_year is None:
        missing.append("fixed_om_inr_crore_per_year")
    if assumptions.land_lease_inr_lakh_per_year is None:
        missing.append("land_lease_inr_lakh_per_year")
    return missing


def _resolve_selling_price_inr(assumptions: FeasibilityAssumptionsInput) -> float | None:
    if assumptions.selling_price_inr_per_tonne is not None:
        return assumptions.selling_price_inr_per_tonne
    if (
        assumptions.selling_price_usd_per_tonne is not None
        and assumptions.usd_inr_rate is not None
    ):
        return assumptions.selling_price_usd_per_tonne * assumptions.usd_inr_rate
    return None


def _npv_at_rate(cashflows: list[float], rate: float) -> float:
    return sum(cf / ((1.0 + rate) ** idx) for idx, cf in enumerate(cashflows))


def solve_irr_with_diagnostics(cashflows: list[float]) -> IrrComputationSchema:
    """Solve post-tax project IRR cleanly while catching unachievable or multiple roots."""
    if not cashflows or len(cashflows) < 2:
        return IrrComputationSchema(
            irr_pct=None,
            status="insufficient_data",
            sign_changes_count=0,
            note="Cash flow stream must contain at least investment year 0 and one operating year.",
        )

    signs = [1 if cf > 1e-12 else (-1 if cf < -1e-12 else 0) for cf in cashflows]
    non_zero = [s for s in signs if s != 0]
    sign_changes = sum(1 for a, b in zip(non_zero, non_zero[1:], strict=False) if a != b)

    if sign_changes == 0:
        return IrrComputationSchema(
            irr_pct=None,
            status="no_real_root",
            sign_changes_count=0,
            note="Cash flows never change sign; no real internal rate of return exists.",
        )

    # Scan across [-90%, +500%] in 0.5% increments and refine bracketed crossings via bisection
    grid = [-0.90 + i * 0.005 for i in range(1181)]
    roots: list[float] = []
    prev_r = grid[0]
    prev_val = _npv_at_rate(cashflows, prev_r)

    for r in grid[1:]:
        val = _npv_at_rate(cashflows, r)
        if abs(val) < 1e-12:
            if not roots or abs(r - roots[-1]) > 1e-4:
                roots.append(r)
        elif prev_val * val < 0.0:
            lo, hi = prev_r, r
            f_lo = prev_val
            for _ in range(64):
                mid = 0.5 * (lo + hi)
                f_mid = _npv_at_rate(cashflows, mid)
                if abs(f_mid) < 1e-12:
                    lo = hi = mid
                    break
                if f_lo * f_mid <= 0.0:
                    hi = mid
                else:
                    lo = mid
                    f_lo = f_mid
            root = 0.5 * (lo + hi)
            if not roots or abs(root - roots[-1]) > 1e-4:
                roots.append(root)
        prev_r, prev_val = r, val

    if not roots:
        return IrrComputationSchema(
            irr_pct=None,
            status="no_real_root",
            sign_changes_count=sign_changes,
            note="No IRR root found within [-90%, +500%] for the cash flow schedule.",
        )

    if len(roots) > 1 or sign_changes > 1:
        root_list = ", ".join(f"{r * 100.0:.2f}%" for r in roots[:4])
        return IrrComputationSchema(
            irr_pct=None,
            status="multiple_sign_changes_ambiguous",
            sign_changes_count=sign_changes,
            note=(
                f"Detected {sign_changes} sign changes (roots: {root_list}); IRR withheld as "
                "ambiguous — rely on NPV and discounted payback instead."
            ),
        )

    return IrrComputationSchema(
        irr_pct=round(roots[0] * 100.0, 2),
        status="unique_solution",
        sign_changes_count=sign_changes,
        note="Unique real post-tax FCFF IRR solution converged via bracketed bisection.",
    )


def _interpolate_payback(years: list[int], cumulative: list[float]) -> float | None:
    if not years or cumulative[0] >= 0.0:
        return 0.0 if cumulative and cumulative[0] >= 0.0 else None
    for idx in range(1, len(cumulative)):
        prev_cum = cumulative[idx - 1]
        curr_cum = cumulative[idx]
        if prev_cum < 0.0 <= curr_cum and curr_cum > prev_cum:
            frac = (-prev_cum) / (curr_cum - prev_cum)
            return round((years[idx - 1]) + frac, 2)
    return None


def _run_deterministic_core(
    assumptions: FeasibilityAssumptionsInput,
) -> tuple[
    list[YearlyCashFlowRow],
    UnitEconomicsSteadyStateSchema,
    float,
    float | None,
    float | None,
    IrrComputationSchema,
    BreakEvenResultSchema,
]:
    """Execute exact INR cash flow, unit economics, break-even, NPV & IRR math."""
    assert assumptions.capex_inr_crore is not None
    assert assumptions.annual_feedstock_capacity_tpa is not None
    assert assumptions.recovery_yield_pct is not None
    assert assumptions.feedstock_cost_inr_per_tonne is not None
    assert assumptions.reagent_cost_inr_per_tonne is not None
    assert assumptions.power_kwh_per_tonne is not None
    assert assumptions.power_tariff_inr_per_kwh is not None
    assert assumptions.logistics_inr_per_tonne is not None
    assert assumptions.fixed_om_inr_crore_per_year is not None
    assert assumptions.land_lease_inr_lakh_per_year is not None

    effective_price = _resolve_selling_price_inr(assumptions)
    assert effective_price is not None

    capex = assumptions.capex_inr_crore
    capacity = assumptions.annual_feedstock_capacity_tpa
    yield_frac = assumptions.recovery_yield_pct / 100.0
    tax_frac = assumptions.corporate_tax_rate_pct / 100.0
    wacc = assumptions.wacc_pct / 100.0
    var_cost_per_feed_t = (
        assumptions.feedstock_cost_inr_per_tonne
        + assumptions.reagent_cost_inr_per_tonne
        + (assumptions.power_kwh_per_tonne * assumptions.power_tariff_inr_per_kwh)
        + assumptions.logistics_inr_per_tonne
    )
    fixed_opex_annual = (
        assumptions.fixed_om_inr_crore_per_year
        + assumptions.land_lease_inr_lakh_per_year * INR_LAKH_TO_CRORE
    )

    schedule: list[YearlyCashFlowRow] = [
        YearlyCashFlowRow(
            year=0,
            utilization_pct=0.0,
            feedstock_tonnes=0.0,
            recovered_output_tonnes=0.0,
            revenue_inr_crore=0.0,
            variable_opex_inr_crore=0.0,
            fixed_opex_inr_crore=0.0,
            ebitda_inr_crore=0.0,
            depreciation_inr_crore=0.0,
            ebit_inr_crore=0.0,
            tax_inr_crore=0.0,
            working_capital_level_inr_crore=0.0,
            delta_working_capital_inr_crore=0.0,
            capex_outflow_inr_crore=round(capex, 4),
            free_cash_flow_inr_crore=round(-capex, 4),
            cumulative_fcf_inr_crore=round(-capex, 4),
            discounted_fcf_inr_crore=round(-capex, 4),
            cumulative_discounted_fcf_inr_crore=round(-capex, 4),
        )
    ]

    raw_fcfs: list[float] = [-capex]
    raw_cum_fcf: list[float] = [-capex]
    raw_cum_disc: list[float] = [-capex]
    prev_wc = 0.0
    steady_state: UnitEconomicsSteadyStateSchema | None = None

    for yr in range(1, assumptions.horizon_years + 1):
        if yr == 1:
            util = assumptions.year1_utilization_pct
        elif yr == 2:
            util = assumptions.year2_utilization_pct
        else:
            util = assumptions.year3_plus_utilization_pct

        feed_t = capacity * (util / 100.0)
        rec_t = feed_t * yield_frac
        revenue = (rec_t * effective_price) / INR_PER_CRORE
        var_opex = (feed_t * var_cost_per_feed_t) / INR_PER_CRORE
        ebitda = revenue - var_opex - fixed_opex_annual
        dep = (
            capex / assumptions.depreciation_years
            if yr <= assumptions.depreciation_years
            else 0.0
        )
        ebit = ebitda - dep
        tax = max(0.0, ebit) * tax_frac

        gst_tieup = (
            var_opex * (assumptions.gst_rate_pct / 100.0) * (assumptions.gst_itc_lag_days / 365.0)
        )
        if yr == assumptions.horizon_years:
            # Working capital releases cleanly at end of project horizon
            wc_level = 0.0
        else:
            wc_level = (
                revenue * (assumptions.receivable_days / 365.0)
                + var_opex * (assumptions.inventory_days / 365.0)
                - var_opex * (assumptions.payable_days / 365.0)
                + gst_tieup
            )
        delta_wc = wc_level - prev_wc
        prev_wc = wc_level

        fcf = ebitda - tax - delta_wc
        disc_fcf = fcf / ((1.0 + wacc) ** yr)
        cum_fcf = raw_cum_fcf[-1] + fcf
        cum_disc = raw_cum_disc[-1] + disc_fcf

        raw_fcfs.append(fcf)
        raw_cum_fcf.append(cum_fcf)
        raw_cum_disc.append(cum_disc)

        schedule.append(
            YearlyCashFlowRow(
                year=yr,
                utilization_pct=round(util, 2),
                feedstock_tonnes=round(feed_t, 2),
                recovered_output_tonnes=round(rec_t, 2),
                revenue_inr_crore=round(revenue, 4),
                variable_opex_inr_crore=round(var_opex, 4),
                fixed_opex_inr_crore=round(fixed_opex_annual, 4),
                ebitda_inr_crore=round(ebitda, 4),
                depreciation_inr_crore=round(dep, 4),
                ebit_inr_crore=round(ebit, 4),
                tax_inr_crore=round(tax, 4),
                working_capital_level_inr_crore=round(wc_level, 4),
                delta_working_capital_inr_crore=round(delta_wc, 4),
                capex_outflow_inr_crore=0.0,
                free_cash_flow_inr_crore=round(fcf, 4),
                cumulative_fcf_inr_crore=round(cum_fcf, 4),
                discounted_fcf_inr_crore=round(disc_fcf, 4),
                cumulative_discounted_fcf_inr_crore=round(cum_disc, 4),
            )
        )

        if yr == min(3, assumptions.horizon_years):
            feedstock_opex = (feed_t * assumptions.feedstock_cost_inr_per_tonne) / INR_PER_CRORE
            reagent_opex = (feed_t * assumptions.reagent_cost_inr_per_tonne) / INR_PER_CRORE
            power_opex = (
                feed_t * assumptions.power_kwh_per_tonne * assumptions.power_tariff_inr_per_kwh
            ) / INR_PER_CRORE
            logistics_opex = (feed_t * assumptions.logistics_inr_per_tonne) / INR_PER_CRORE
            total_opex = var_opex + fixed_opex_annual
            cost_per_rec_t = ((total_opex * INR_PER_CRORE) / rec_t) if rec_t > 0 else 0.0
            gross_margin_pct = ((revenue - var_opex) / revenue * 100.0) if revenue > 0 else 0.0
            ebitda_margin_pct = (ebitda / revenue * 100.0) if revenue > 0 else 0.0
            steady_state = UnitEconomicsSteadyStateSchema(
                steady_state_year=yr,
                annual_feedstock_tonnes=round(feed_t, 2),
                annual_recovered_tonnes=round(rec_t, 2),
                effective_selling_price_inr_per_tonne=round(effective_price, 2),
                revenue_inr_crore=round(revenue, 4),
                feedstock_opex_inr_crore=round(feedstock_opex, 4),
                reagent_opex_inr_crore=round(reagent_opex, 4),
                power_opex_inr_crore=round(power_opex, 4),
                logistics_opex_inr_crore=round(logistics_opex, 4),
                fixed_om_and_lease_inr_crore=round(fixed_opex_annual, 4),
                total_opex_inr_crore=round(total_opex, 4),
                cost_per_recovered_tonne_inr=round(cost_per_rec_t, 2),
                ebitda_inr_crore=round(ebitda, 4),
                gross_margin_pct=round(gross_margin_pct, 2),
                ebitda_margin_pct=round(ebitda_margin_pct, 2),
                gst_working_capital_tieup_inr_crore=round(gst_tieup, 4),
            )

    assert steady_state is not None
    years_axis = [row.year for row in schedule]
    npv = round(raw_cum_disc[-1], 4)
    payback = _interpolate_payback(years_axis, raw_cum_fcf)
    disc_payback = _interpolate_payback(years_axis, raw_cum_disc)
    irr_detail = solve_irr_with_diagnostics(raw_fcfs)

    rev_per_feed_t = yield_frac * effective_price
    contribution_per_feed_t = rev_per_feed_t - var_cost_per_feed_t
    if contribution_per_feed_t <= 0.0:
        break_even = BreakEvenResultSchema(
            status="unachievable_negative_contribution",
            contribution_margin_inr_per_feedstock_tonne=round(contribution_per_feed_t, 2),
            break_even_annual_feedstock_tonnes=None,
            break_even_annual_output_tonnes=None,
            break_even_utilization_pct=None,
            note=(
                "Variable operating cost exceeds revenue per feedstock tonne; positive EBITDA "
                "break-even cannot be reached by increasing utilization alone."
            ),
        )
    else:
        be_feed_tpa = (fixed_opex_annual * INR_PER_CRORE) / contribution_per_feed_t
        be_out_tpa = be_feed_tpa * yield_frac
        be_util_pct = (be_feed_tpa / capacity) * 100.0
        break_even = BreakEvenResultSchema(
            status="achievable",
            contribution_margin_inr_per_feedstock_tonne=round(contribution_per_feed_t, 2),
            break_even_annual_feedstock_tonnes=round(be_feed_tpa, 2),
            break_even_annual_output_tonnes=round(be_out_tpa, 2),
            break_even_utilization_pct=round(be_util_pct, 2),
            note=(
                "EBITDA break-even where annual contribution equals fixed O&M + industrial "
                "estate lease."
            ),
        )

    return schedule, steady_state, npv, payback, disc_payback, irr_detail, break_even


def _compute_tornado(assumptions: FeasibilityAssumptionsInput) -> list[TornadoBarSchema]:
    """Run deterministic ±20% one-at-a-time sensitivity sweeps sorted by NPV swing."""
    swing = 0.20

    def _run_variant(patch: dict[str, float]) -> tuple[float, float | None]:
        variant = assumptions.model_copy(update=patch)
        _, _, npv, _, _, irr, _ = _run_deterministic_core(variant)
        return npv, irr.irr_pct

    eff_price = _resolve_selling_price_inr(assumptions)
    assert eff_price is not None
    assert assumptions.capex_inr_crore is not None
    assert assumptions.recovery_yield_pct is not None
    assert assumptions.feedstock_cost_inr_per_tonne is not None
    assert assumptions.reagent_cost_inr_per_tonne is not None
    assert assumptions.power_tariff_inr_per_kwh is not None
    assert assumptions.logistics_inr_per_tonne is not None
    assert assumptions.annual_feedstock_capacity_tpa is not None

    sweeps: list[tuple[str, str, str, dict[str, float], dict[str, float]]] = []

    def _add_pct_sweep(
        key: str,
        label: str,
        disp: str,
        base_val: float,
        lo_floor: float = 0.0,
        hi_cap: float | None = None,
    ) -> None:
        lo_val = max(lo_floor, base_val * (1.0 - swing))
        hi_val = base_val * (1.0 + swing)
        if hi_cap is not None:
            hi_val = min(hi_cap, hi_val)
        sweeps.append((key, label, disp, {key: lo_val}, {key: hi_val}))

    if assumptions.selling_price_inr_per_tonne is not None:
        _add_pct_sweep(
            "selling_price_inr_per_tonne",
            "Selling Price (INR/t)",
            f"₹{assumptions.selling_price_inr_per_tonne:,.0f}/t",
            assumptions.selling_price_inr_per_tonne,
        )
    elif (
        assumptions.selling_price_usd_per_tonne is not None
        and assumptions.usd_inr_rate is not None
    ):
        _add_pct_sweep(
            "selling_price_usd_per_tonne",
            "Selling Price (USD/t)",
            f"${assumptions.selling_price_usd_per_tonne:,.0f}/t",
            assumptions.selling_price_usd_per_tonne,
        )
        _add_pct_sweep(
            "usd_inr_rate",
            "USD / INR FX Rate",
            f"{assumptions.usd_inr_rate:.2f}",
            assumptions.usd_inr_rate,
        )

    _add_pct_sweep(
        "recovery_yield_pct",
        "Recovery Yield (%)",
        f"{assumptions.recovery_yield_pct:.1f}%",
        assumptions.recovery_yield_pct,
        lo_floor=1.0,
        hi_cap=100.0,
    )
    _add_pct_sweep(
        "capex_inr_crore",
        "Plant CAPEX (INR Cr)",
        f"₹{assumptions.capex_inr_crore:.1f} Cr",
        assumptions.capex_inr_crore,
    )
    _add_pct_sweep(
        "feedstock_cost_inr_per_tonne",
        "Feedstock Cost (INR/t)",
        f"₹{assumptions.feedstock_cost_inr_per_tonne:,.0f}/t",
        assumptions.feedstock_cost_inr_per_tonne,
    )
    _add_pct_sweep(
        "annual_feedstock_capacity_tpa",
        "Throughput / Scale (TPA)",
        f"{assumptions.annual_feedstock_capacity_tpa:,.0f} TPA",
        assumptions.annual_feedstock_capacity_tpa,
    )
    _add_pct_sweep(
        "reagent_cost_inr_per_tonne",
        "Reagent & Consumables (INR/t)",
        f"₹{assumptions.reagent_cost_inr_per_tonne:,.0f}/t",
        assumptions.reagent_cost_inr_per_tonne,
    )
    _add_pct_sweep(
        "power_tariff_inr_per_kwh",
        "Power Tariff (INR/kWh)",
        f"₹{assumptions.power_tariff_inr_per_kwh:.2f}/kWh",
        assumptions.power_tariff_inr_per_kwh,
    )
    _add_pct_sweep(
        "logistics_inr_per_tonne",
        "Logistics Cost (INR/t)",
        f"₹{assumptions.logistics_inr_per_tonne:,.0f}/t",
        assumptions.logistics_inr_per_tonne,
    )

    bars: list[TornadoBarSchema] = []
    for key, label, disp, low_patch, high_patch in sweeps:
        low_npv, low_irr = _run_variant(low_patch)
        high_npv, high_irr = _run_variant(high_patch)
        bars.append(
            TornadoBarSchema(
                parameter_key=key,
                parameter_label=label,
                base_value_display=disp,
                swing_pct=swing * 100.0,
                low_input_npv_inr_crore=low_npv,
                high_input_npv_inr_crore=high_npv,
                low_case_irr_pct=low_irr,
                high_case_irr_pct=high_irr,
                npv_spread_inr_crore=round(abs(high_npv - low_npv), 4),
            )
        )

    bars.sort(key=lambda b: b.npv_spread_inr_crore, reverse=True)
    return bars


def evaluate_feasibility_pure(
    opportunity_id: str,
    scenario_name: str,
    assumptions: FeasibilityAssumptionsInput,
    sourced_benchmarks: FinancialLayerMetrics | None = None,
) -> FeasibilityScenarioDetailSchema:
    """Evaluate a Feasibility Lab scenario purely deterministically without touching DB."""
    benchmarks = sourced_benchmarks or FinancialLayerMetrics()
    missing = identify_missing_inputs(assumptions)
    disclosures = [
        (
            "All outputs are deterministically computed in Constant FY26 INR Crore; "
            "no LLM arithmetic used."
        ),
        (
            "Sourced benchmarks from Agents 1/2/3 remain read-only and separate from "
            "user assumptions."
        ),
    ]
    if assumptions.selling_price_usd_per_tonne is not None and assumptions.usd_inr_rate is not None:
        disclosures.append(
            f"Selling price converted from ${assumptions.selling_price_usd_per_tonne:,.2f}/t at "
            f"user FX assumption ₹{assumptions.usd_inr_rate:.2f}/USD."
        )
    if assumptions.cluster_preset != "custom":
        disclosures.append(
            f"Cluster tag '{assumptions.cluster_preset}' reflects user-confirmed planning rates "
            "(not an unverified quote)."
        )

    if missing:
        return FeasibilityScenarioDetailSchema(
            scenario_id=None,
            opportunity_id=opportunity_id,
            scenario_name=scenario_name,
            evaluation_status="insufficient_data",
            currency_basis=assumptions.currency_basis,
            horizon_years=assumptions.horizon_years,
            sourced_benchmarks=benchmarks,
            assumptions=assumptions,
            deterministic_outputs=FinancialLayerMetrics(
                capex_inr_crore=assumptions.capex_inr_crore,
                power_tariff_inr_per_kwh=assumptions.power_tariff_inr_per_kwh,
                usd_inr_rate=assumptions.usd_inr_rate,
            ),
            irr_detail=IrrComputationSchema(
                irr_pct=None,
                status="insufficient_data",
                sign_changes_count=0,
                note="Provide all missing required measurements before calculating DCF / IRR.",
            ),
            npv_inr_crore=None,
            payback_years=None,
            discounted_payback_years=None,
            steady_state_unit_economics=None,
            break_even=BreakEvenResultSchema(
                status="insufficient_data",
                note="Missing required cost/yield/price inputs; break-even stays unknown.",
            ),
            cashflow_schedule=[],
            tornado_sensitivity=[],
            required_measurements=missing,
            disclosure_notes=disclosures,
            saved=False,
        )

    schedule, steady, npv, payback, disc_payback, irr_detail, break_even = _run_deterministic_core(
        assumptions
    )
    tornado = _compute_tornado(assumptions)

    return FeasibilityScenarioDetailSchema(
        scenario_id=None,
        opportunity_id=opportunity_id,
        scenario_name=scenario_name,
        evaluation_status="evaluated",
        currency_basis=assumptions.currency_basis,
        horizon_years=assumptions.horizon_years,
        sourced_benchmarks=benchmarks,
        assumptions=assumptions,
        deterministic_outputs=FinancialLayerMetrics(
            capex_inr_crore=assumptions.capex_inr_crore,
            steady_state_ebitda_margin_pct=steady.ebitda_margin_pct,
            gross_margin_pct=steady.gross_margin_pct,
            payback_years=payback,
            irr_pct=irr_detail.irr_pct,
            power_tariff_inr_per_kwh=assumptions.power_tariff_inr_per_kwh,
            usd_inr_rate=assumptions.usd_inr_rate,
        ),
        irr_detail=irr_detail,
        npv_inr_crore=npv,
        payback_years=payback,
        discounted_payback_years=disc_payback,
        steady_state_unit_economics=steady,
        break_even=break_even,
        cashflow_schedule=schedule,
        tornado_sensitivity=tornado,
        required_measurements=[],
        disclosure_notes=disclosures,
        saved=False,
    )


def _extract_sourced_benchmarks_and_signals(
    db: Session, opp: OpportunityORM
) -> tuple[FinancialLayerMetrics, list[SourcedContextNoteSchema], list[str]]:
    """Aggregate read-only benchmarks and unknowns from linked routes, trades & findings."""
    fin_rows = (
        db.query(FinancialScenarioORM)
        .filter(FinancialScenarioORM.opportunity_id == opp.opportunity_id)
        .order_by(FinancialScenarioORM.created_at.asc())
        .all()
    )
    benchmarks = FinancialLayerMetrics()
    req_measurements: list[str] = []
    if fin_rows:
        benchmarks = FinancialLayerMetrics.model_validate(fin_rows[0].sourced_benchmarks_json)
        for item in fin_rows[0].required_measurements_json:
            if item not in req_measurements:
                req_measurements.append(item)

    signals: list[SourcedContextNoteSchema] = []
    routes = (
        db.query(ProcessRouteORM)
        .filter(ProcessRouteORM.opportunity_id == opp.opportunity_id)
        .all()
    )
    for route in routes:
        yields = [
            f"{s.get('stage_name')}: yield {s.get('recovery_yield_pct')}%"
            for s in route.stages_json
            if s.get("recovery_yield_pct") is not None
        ]
        signals.append(
            SourcedContextNoteSchema(
                source_domain="manufacturing_route"
                if route.route_category == "manufacturing"
                else "recycling_route",
                reference_id=route.route_id,
                title=f"{route.route_name} ({route.trl_scale})",
                metric_summary="; ".join(yields) if yields else route.recovery_definition,
                source_id=route.source_id,
                is_illustrative=route.is_illustrative,
            )
        )

    trades = (
        db.query(TradeObservationORM)
        .filter(TradeObservationORM.opportunity_id == opp.opportunity_id)
        .limit(5)
        .all()
    )
    for obs in trades:
        share = (
            f"{obs.china_share_pct}% China share"
            if obs.china_share_pct is not None
            else "import signal"
        )
        val = (
            f"${obs.import_value_usd / 1_000_000:.2f}M USD"
            if obs.import_value_usd is not None
            else "value unknown"
        )
        signals.append(
            SourcedContextNoteSchema(
                source_domain="trade",
                reference_id=obs.observation_id,
                title=f"HS {obs.hs_code} — {obs.commodity_name} ({obs.period})",
                metric_summary=f"{val} · {share}",
                source_id=obs.source_id,
                is_illustrative=obs.is_illustrative,
            )
        )

    findings = (
        db.query(EvidenceFindingORM)
        .filter(EvidenceFindingORM.opportunity_id == opp.opportunity_id)
        .limit(6)
        .all()
    )
    for f in findings:
        signals.append(
            SourcedContextNoteSchema(
                source_domain="finding",
                reference_id=f.finding_id,
                title=f.title,
                metric_summary=f"{f.claim} ({f.claim_type} · {f.status})",
                source_id=f.source_id,
                is_illustrative=f.is_illustrative,
            )
        )

    return benchmarks, signals, req_measurements


def _hydrate_scenario_orm(row: FinancialScenarioORM) -> FeasibilityScenarioDetailSchema:
    assumptions = (
        FeasibilityAssumptionsInput.model_validate(row.inputs_json)
        if row.inputs_json
        else FeasibilityAssumptionsInput(
            currency_basis=row.currency_basis,
            horizon_years=row.horizon_years,
        )
    )
    benchmarks = FinancialLayerMetrics.model_validate(row.sourced_benchmarks_json)
    outputs = FinancialLayerMetrics.model_validate(row.deterministic_outputs_json)
    sens = row.sensitivity_json or {}

    schedule = [YearlyCashFlowRow.model_validate(r) for r in (row.cashflow_schedule_json or [])]
    tornado = [TornadoBarSchema.model_validate(b) for b in sens.get("tornado_sensitivity", [])]
    break_even = (
        BreakEvenResultSchema.model_validate(sens["break_even"])
        if "break_even" in sens
        else BreakEvenResultSchema(
            status="insufficient_data",
            note="Missing required cost/yield/price inputs; break-even stays unknown.",
        )
    )
    irr_detail = (
        IrrComputationSchema.model_validate(sens["irr_detail"])
        if "irr_detail" in sens
        else IrrComputationSchema(
            irr_pct=outputs.irr_pct,
            status="insufficient_data" if outputs.irr_pct is None else "unique_solution",
            sign_changes_count=0,
            note="Stored baseline financial placeholder without full user assumptions.",
        )
    )
    steady = (
        UnitEconomicsSteadyStateSchema.model_validate(sens["steady_state_unit_economics"])
        if sens.get("steady_state_unit_economics")
        else None
    )

    return FeasibilityScenarioDetailSchema(
        scenario_id=row.scenario_id,
        opportunity_id=row.opportunity_id,
        scenario_name=row.scenario_name,
        evaluation_status=(
            "evaluated" if row.evaluation_status == "evaluated" else "insufficient_data"
        ),
        currency_basis=row.currency_basis,
        horizon_years=row.horizon_years,
        sourced_benchmarks=benchmarks,
        assumptions=assumptions,
        deterministic_outputs=outputs,
        irr_detail=irr_detail,
        npv_inr_crore=sens.get("npv_inr_crore"),
        payback_years=sens.get("payback_years", outputs.payback_years),
        discounted_payback_years=sens.get("discounted_payback_years"),
        steady_state_unit_economics=steady,
        break_even=break_even,
        cashflow_schedule=schedule,
        tornado_sensitivity=tornado,
        required_measurements=list(row.required_measurements_json),
        disclosure_notes=list(sens.get("disclosure_notes", [])),
        saved=True,
        is_illustrative=row.is_illustrative,
        created_at=_ensure_utc(row.created_at),
        updated_at=_ensure_utc(row.updated_at),
    )


def get_feasibility_context(
    db: Session,
    opportunity_id: str,
    owner_id: str = DEFAULT_WORKSPACE_OWNER,
) -> FeasibilityContextResponse:
    """Load sourced benchmarks, cluster presets, and saved scenarios for an opportunity."""
    ensure_anchor_workspace_seeded(db)
    opp = db.get(OpportunityORM, opportunity_id)
    if opp is None or opp.owner_id not in {DEFAULT_WORKSPACE_OWNER, owner_id}:
        raise LookupError(f"Opportunity '{opportunity_id}' not found.")

    score_row = (
        db.query(OpportunityScoreORM)
        .filter(OpportunityScoreORM.opportunity_id == opportunity_id)
        .first()
    )
    benchmarks, signals, req_measurements = _extract_sourced_benchmarks_and_signals(db, opp)

    saved_rows = (
        db.query(FinancialScenarioORM)
        .filter(
            FinancialScenarioORM.opportunity_id == opportunity_id,
            FinancialScenarioORM.owner_id.in_([DEFAULT_WORKSPACE_OWNER, owner_id]),
        )
        .order_by(FinancialScenarioORM.updated_at.desc(), FinancialScenarioORM.scenario_id.asc())
        .all()
    )

    return FeasibilityContextResponse(
        opportunity=_to_summary(opp, score_row),
        sourced_benchmarks=benchmarks,
        sourced_signals=signals,
        required_measurements=req_measurements,
        cluster_presets=INDIA_CLUSTER_PRESETS,
        saved_scenarios=[_hydrate_scenario_orm(r) for r in saved_rows],
    )


def evaluate_and_save_feasibility(
    db: Session,
    payload: FeasibilityComputeRequest,
    owner_id: str = DEFAULT_WORKSPACE_OWNER,
) -> FeasibilityScenarioDetailSchema:
    """Compute a Feasibility Lab scenario and optionally save it to PostgreSQL."""
    ensure_anchor_workspace_seeded(db)
    opp = db.get(OpportunityORM, payload.opportunity_id)
    if opp is None or opp.owner_id not in {DEFAULT_WORKSPACE_OWNER, owner_id}:
        raise LookupError(f"Opportunity '{payload.opportunity_id}' not found.")

    benchmarks, _, _ = _extract_sourced_benchmarks_and_signals(db, opp)
    result = evaluate_feasibility_pure(
        opportunity_id=payload.opportunity_id,
        scenario_name=payload.scenario_name.strip(),
        assumptions=payload.assumptions,
        sourced_benchmarks=benchmarks,
    )

    if not payload.save_scenario:
        return result

    now = datetime.now(UTC)
    scenario_id = f"scn-{uuid4().hex[:10]}"
    user_summary_metrics = FinancialLayerMetrics(
        capex_inr_crore=payload.assumptions.capex_inr_crore,
        power_tariff_inr_per_kwh=payload.assumptions.power_tariff_inr_per_kwh,
        usd_inr_rate=payload.assumptions.usd_inr_rate,
    )
    sensitivity_blob = {
        "npv_inr_crore": result.npv_inr_crore,
        "payback_years": result.payback_years,
        "discounted_payback_years": result.discounted_payback_years,
        "irr_detail": result.irr_detail.model_dump(mode="json"),
        "break_even": result.break_even.model_dump(mode="json"),
        "steady_state_unit_economics": (
            result.steady_state_unit_economics.model_dump(mode="json")
            if result.steady_state_unit_economics
            else None
        ),
        "tornado_sensitivity": [b.model_dump(mode="json") for b in result.tornado_sensitivity],
        "disclosure_notes": list(result.disclosure_notes),
    }

    row = FinancialScenarioORM(
        scenario_id=scenario_id,
        opportunity_id=payload.opportunity_id,
        owner_id=owner_id,
        scenario_name=result.scenario_name,
        currency_basis=result.currency_basis,
        horizon_years=result.horizon_years,
        evaluation_status=result.evaluation_status,
        sourced_benchmarks_json=result.sourced_benchmarks.model_dump(mode="json"),
        user_inputs_json=user_summary_metrics.model_dump(mode="json"),
        inputs_json=result.assumptions.model_dump(mode="json"),
        deterministic_outputs_json=result.deterministic_outputs.model_dump(mode="json"),
        cashflow_schedule_json=[r.model_dump(mode="json") for r in result.cashflow_schedule],
        sensitivity_json=sensitivity_blob,
        required_measurements_json=list(result.required_measurements),
        is_illustrative=opp.is_illustrative,
        created_at=now,
        updated_at=now,
    )
    audit = AuditEventORM(
        event_id=f"aud-fin-{uuid4().hex[:8]}",
        entity_type="financial_scenario",
        entity_id=scenario_id,
        action="feasibility_scenario_saved",
        actor=owner_id,
        detail=(
            f"Saved '{result.scenario_name}' for {payload.opportunity_id} "
            f"(status={result.evaluation_status}, npv={result.npv_inr_crore}, "
            f"irr={result.irr_detail.irr_pct})"
        ),
        created_at=now,
    )
    try:
        db.add(row)
        db.add(audit)
        db.commit()
    except Exception:
        db.rollback()
        raise

    return _hydrate_scenario_orm(row)


def list_feasibility_scenarios(
    db: Session,
    opportunity_id: str | None = None,
    owner_id: str = DEFAULT_WORKSPACE_OWNER,
) -> list[FeasibilityScenarioDetailSchema]:
    """List saved Feasibility Lab scenarios scoped to workspace owner."""
    ensure_anchor_workspace_seeded(db)
    query = db.query(FinancialScenarioORM).filter(
        FinancialScenarioORM.owner_id.in_([DEFAULT_WORKSPACE_OWNER, owner_id])
    )
    if opportunity_id:
        query = query.filter(FinancialScenarioORM.opportunity_id == opportunity_id)
    rows = query.order_by(
        FinancialScenarioORM.updated_at.desc(), FinancialScenarioORM.scenario_id.asc()
    ).all()
    return [_hydrate_scenario_orm(r) for r in rows]


def get_feasibility_scenario(
    db: Session,
    scenario_id: str,
    owner_id: str = DEFAULT_WORKSPACE_OWNER,
) -> FeasibilityScenarioDetailSchema:
    """Fetch a single saved Feasibility Lab scenario by ID."""
    ensure_anchor_workspace_seeded(db)
    row = db.get(FinancialScenarioORM, scenario_id)
    if row is None or row.owner_id not in {DEFAULT_WORKSPACE_OWNER, owner_id}:
        raise LookupError(f"Financial scenario '{scenario_id}' not found.")
    return _hydrate_scenario_orm(row)


def delete_feasibility_scenario(
    db: Session,
    scenario_id: str,
    owner_id: str = DEFAULT_WORKSPACE_OWNER,
) -> dict[str, str | bool]:
    """Delete a user-created scenario while protecting seeded baseline placeholders."""
    ensure_anchor_workspace_seeded(db)
    row = db.get(FinancialScenarioORM, scenario_id)
    if row is None or row.owner_id not in {DEFAULT_WORKSPACE_OWNER, owner_id}:
        raise LookupError(f"Financial scenario '{scenario_id}' not found.")
    if row.scenario_id.startswith("fin-") and not row.inputs_json:
        raise ValueError(
            f"Seeded baseline financial record '{scenario_id}' is read-only and cannot be deleted."
        )

    now = datetime.now(UTC)
    audit = AuditEventORM(
        event_id=f"aud-fin-{uuid4().hex[:8]}",
        entity_type="financial_scenario",
        entity_id=scenario_id,
        action="feasibility_scenario_deleted",
        actor=owner_id,
        detail=f"Deleted saved scenario '{row.scenario_name}' on {row.opportunity_id}",
        created_at=now,
    )
    try:
        db.delete(row)
        db.add(audit)
        db.commit()
    except Exception:
        db.rollback()
        raise

    return {"deleted": True, "scenario_id": scenario_id}
