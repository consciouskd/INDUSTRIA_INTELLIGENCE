"""Deterministic Python trade analytics: CAGR, HHI, RCA, trade balance, unit value & mirror."""

from __future__ import annotations

import re
from collections import defaultdict
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Literal

from app.schemas.domain import (
    TradeAnalyticsResponse,
    TradeCorridorAnalyticsItemSchema,
    TradeObservationSchema,
)
from app.services.hs_catalog import lookup_catalog_spec


@dataclass(frozen=True)
class ParsedPeriod:
    """Chronological decomposition of CY/FY annual, half-year, and monthly periods."""

    raw_label: str
    end_year: int
    end_month: int
    span_rank: int
    span_kind: Literal["annual", "half_year", "quarterly", "monthly", "unknown"]
    calendar_system: Literal["cy", "fy", "unknown"]
    series_year: int | None

    @property
    def sort_key(self) -> tuple[int, int, int, str]:
        return (self.end_year, self.end_month, self.span_rank, self.raw_label)


def parse_period_chronology(period: str) -> ParsedPeriod:
    """Parse period label chronologically without lexicographical distortion."""
    raw = period.strip()
    clean = raw.upper()

    # Monthly: YYYYMM or CY2024-05 or 2024-05
    m_mon = re.match(r"^(?:CY)?(20\d{2})[-/]?(0[1-9]|1[0-2])$", clean)
    if m_mon:
        yr = int(m_mon.group(1))
        mo = int(m_mon.group(2))
        return ParsedPeriod(raw, yr, mo, 1, "monthly", "cy", None)

    # Annual CY: CY2024 or 2024
    m_cy = re.match(r"^(?:CY)?(20\d{2})$", clean)
    if m_cy:
        yr = int(m_cy.group(1))
        return ParsedPeriod(raw, yr, 12, 3, "annual", "cy", yr)

    # Indian Fiscal Year Half-Year: FY26-H1 (Apr-Sep 2025), FY26-H2 (Oct 2025-Mar 2026)
    m_fy_h = re.match(r"^FY(\d{2})[-_]?H([12])$", clean)
    if m_fy_h:
        fy_end_yr = 2000 + int(m_fy_h.group(1))
        half = int(m_fy_h.group(2))
        if half == 1:
            return ParsedPeriod(raw, fy_end_yr - 1, 9, 2, "half_year", "fy", None)
        return ParsedPeriod(raw, fy_end_yr, 3, 2, "half_year", "fy", None)

    # Indian Fiscal Year Quarter: FY26-Q1..Q4
    m_fy_q = re.match(r"^FY(\d{2})[-_]?Q([1-4])$", clean)
    if m_fy_q:
        fy_end_yr = 2000 + int(m_fy_q.group(1))
        q = int(m_fy_q.group(2))
        q_end_map = {
            1: (fy_end_yr - 1, 6),
            2: (fy_end_yr - 1, 9),
            3: (fy_end_yr - 1, 12),
            4: (fy_end_yr, 3),
        }
        ey, em = q_end_map[q]
        return ParsedPeriod(raw, ey, em, 1, "quarterly", "fy", None)

    # Full Indian Fiscal Year: FY25 (Apr 2024-Mar 2025) or FY2025
    m_fy = re.match(r"^FY(\d{2}|\d{4})$", clean)
    if m_fy:
        num = int(m_fy.group(1))
        fy_end_yr = num if num >= 2000 else 2000 + num
        return ParsedPeriod(raw, fy_end_yr, 3, 3, "annual", "fy", fy_end_yr)

    return ParsedPeriod(raw, 0, 0, 0, "unknown", "unknown", None)


def _extract_period_year(period: str) -> int | None:
    """Return comparable annual year ONLY for true full-year periods (never H1/monthly)."""
    parsed = parse_period_chronology(period)
    return parsed.series_year if parsed.span_kind == "annual" else None


def compute_cagr_pct(
    start_value: float,
    end_value: float,
    years_elapsed: int | float,
) -> float | None:
    """Compute Compound Annual Growth Rate (%) cleanly; returns None when undefined."""
    if start_value <= 0.0 or end_value <= 0.0 or years_elapsed <= 0:
        return None
    cagr = ((end_value / start_value) ** (1.0 / years_elapsed)) - 1.0
    return round(cagr * 100.0, 2)


def compute_hhi_from_values(partner_values: dict[str, float]) -> float | None:
    """Compute Herfindahl-Hirschman Index (0..10,000 scale) from partner USD flows."""
    positive = {k: v for k, v in partner_values.items() if v > 0.0}
    total = sum(positive.values())
    if total <= 0.0:
        return None
    shares_pct = [(val / total) * 100.0 for val in positive.values()]
    return round(sum(s * s for s in shares_pct), 1)


def compute_rca_index(
    india_hs_export_usd: float | None,
    india_total_exports_usd: float | None,
    world_hs_export_usd: float | None,
    world_total_exports_usd: float | None,
) -> tuple[float | None, str]:
    """Compute Balassa Revealed Comparative Advantage (RCA) when denominators exist."""
    if (
        india_hs_export_usd is None
        or india_total_exports_usd is None
        or world_hs_export_usd is None
        or world_total_exports_usd is None
    ):
        return (
            None,
            "RCA requires India total merchandise exports and global HS export benchmarks.",
        )
    if india_total_exports_usd <= 0 or world_hs_export_usd <= 0 or world_total_exports_usd <= 0:
        return None, "Invalid zero benchmark denominator for RCA computation."

    india_share = india_hs_export_usd / india_total_exports_usd
    world_share = world_hs_export_usd / world_total_exports_usd
    if world_share <= 0:
        return None, "Zero global HS share denominator."
    return round(india_share / world_share, 3), "Balassa RCA computed against global benchmark."


@dataclass(frozen=True)
class CanonicalHsImportSummary:
    """Canonical single-HS import exposure summary used across Agents 1, 3, and Command Centre."""

    hs_code: str
    commodity_name: str
    latest_period: str
    latest_scope: list[TradeObservationSchema]
    imports_latest: list[TradeObservationSchema]
    exports_latest: list[TradeObservationSchema]
    total_import_usd: float
    china_import_usd: float
    rest_of_world_import_usd: float
    china_share_pct: float | None
    normalized_import_tonnes: float | None
    unit_value_usd_per_t: float | None
    mirror_reported_usd: float | None
    partner_import_map: dict[str, float]
    total_export_usd: float | None
    trade_balance_usd: float | None
    source_id: str
    is_illustrative: bool


def compute_canonical_hs_import_summary(
    observations: list[TradeObservationSchema],
    hs_code: str,
    *,
    prefer_live: bool = True,
) -> CanonicalHsImportSummary | None:
    """Compute canonical latest-period import metrics for an HS code without mixing exports."""
    obs_list = [
        o
        for o in observations
        if o.hs_code == hs_code and not o.origin_country.casefold().startswith("world")
    ]
    if not obs_list:
        return None

    all_periods = {o.period for o in obs_list}
    live_periods = {o.period for o in obs_list if not o.is_illustrative}
    candidate_periods = live_periods if (prefer_live and live_periods) else all_periods
    annual_candidates = [
        p for p in candidate_periods if parse_period_chronology(p).span_kind == "annual"
    ]
    pool = annual_candidates if annual_candidates else list(candidate_periods)
    latest_period = max(pool, key=lambda p: parse_period_chronology(p).sort_key)

    latest_scope = [o for o in obs_list if o.period == latest_period]
    imports_latest = [o for o in latest_scope if o.flow_direction == "import"]
    exports_latest = [o for o in latest_scope if o.flow_direction == "export"]

    if prefer_live and any(not o.is_illustrative for o in imports_latest):
        imports_latest = [o for o in imports_latest if not o.is_illustrative]
    if prefer_live and any(not o.is_illustrative for o in exports_latest):
        exports_latest = [o for o in exports_latest if not o.is_illustrative]

    partner_imp_map: dict[str, float] = defaultdict(float)
    china_imp = 0.0
    row_imp = 0.0
    norm_tonnes_sum = 0.0
    has_tonnes = False
    mirror_sum = 0.0
    has_mirror = False

    for o in imports_latest:
        val = o.import_value_usd or 0.0
        partner_imp_map[o.origin_country] += val
        if o.is_china:
            china_imp += val
        else:
            row_imp += val
        if o.normalized_qty_tonnes is not None:
            norm_tonnes_sum += o.normalized_qty_tonnes
            has_tonnes = True
        if o.mirror_reported_usd is not None:
            mirror_sum += o.mirror_reported_usd
            has_mirror = True

    total_imp = china_imp + row_imp
    china_share = round((china_imp / total_imp) * 100.0, 1) if total_imp > 0.0 else None
    unit_val = (
        round(total_imp / norm_tonnes_sum, 2)
        if has_tonnes and norm_tonnes_sum > 0.0 and total_imp > 0.0
        else None
    )

    total_exp: float | None = None
    trade_balance: float | None = None
    if exports_latest:
        total_exp = round(sum(o.import_value_usd or 0.0 for o in exports_latest), 2)
        trade_balance = round(total_exp - total_imp, 2)

    spec = lookup_catalog_spec(hs_code)
    commodity_name = spec.commodity_label if spec else obs_list[0].commodity_name
    rep = imports_latest[0] if imports_latest else latest_scope[0]

    return CanonicalHsImportSummary(
        hs_code=hs_code,
        commodity_name=commodity_name,
        latest_period=latest_period,
        latest_scope=latest_scope,
        imports_latest=imports_latest,
        exports_latest=exports_latest,
        total_import_usd=round(total_imp, 2),
        china_import_usd=round(china_imp, 2),
        rest_of_world_import_usd=round(row_imp, 2),
        china_share_pct=china_share,
        normalized_import_tonnes=round(norm_tonnes_sum, 4) if has_tonnes else None,
        unit_value_usd_per_t=unit_val,
        mirror_reported_usd=round(mirror_sum, 2) if has_mirror else None,
        partner_import_map=dict(partner_imp_map),
        total_export_usd=total_exp,
        trade_balance_usd=trade_balance,
        source_id=rep.source_id,
        is_illustrative=all(o.is_illustrative for o in (imports_latest or latest_scope)),
    )


def compute_mirror_discrepancy_pct(
    reporter_import_usd: float | None,
    partner_reported_export_usd: float | None,
) -> float | None:
    """Compare India CIF import against partner FOB export: (M_india - X_partner) / X_partner."""
    if (
        reporter_import_usd is None
        or partner_reported_export_usd is None
        or partner_reported_export_usd <= 0.0
    ):
        return None
    return round(
        ((reporter_import_usd - partner_reported_export_usd) / partner_reported_export_usd)
        * 100.0,
        2,
    )


def compute_corridor_analytics(
    observations: list[TradeObservationSchema],
    *,
    sector_vertical: str | None = None,
    include_illustrative: bool = True,
    india_total_exports_usd: float | None = None,
    world_hs_exports_map: dict[str, tuple[float, float]] | None = None,
) -> TradeAnalyticsResponse:
    """Compute per-HS-code deterministic trade analytics from stored observations."""
    filtered = [
        o
        for o in observations
        if (include_illustrative or not o.is_illustrative)
        and not o.origin_country.casefold().startswith("world")
    ]
    by_hs: dict[str, list[TradeObservationSchema]] = defaultdict(list)
    for obs in filtered:
        spec = lookup_catalog_spec(obs.hs_code)
        vertical = spec.sector_vertical if spec else "other"
        if sector_vertical and sector_vertical != "all" and vertical != sector_vertical:
            continue
        by_hs[obs.hs_code].append(obs)

    items: list[TradeCorridorAnalyticsItemSchema] = []
    for hs_code in sorted(by_hs.keys()):
        obs_list = by_hs[hs_code]
        spec = lookup_catalog_spec(hs_code)
        vertical = spec.sector_vertical if spec else "other"
        commodity_name = spec.commodity_label if spec else obs_list[0].commodity_name
        concordance_flag = spec.split_merge_flag if spec else "one_to_one"

        annual_imports_live: dict[str, list[TradeObservationSchema]] = defaultdict(list)
        annual_imports_illus: dict[str, list[TradeObservationSchema]] = defaultdict(list)
        all_periods: set[str] = set()
        live_periods: set[str] = set()
        for o in obs_list:
            all_periods.add(o.period)
            if not o.is_illustrative:
                live_periods.add(o.period)
            parsed_p = parse_period_chronology(o.period)
            if o.flow_direction == "import" and parsed_p.span_kind == "annual":
                if o.is_illustrative:
                    annual_imports_illus[o.period].append(o)
                else:
                    annual_imports_live[o.period].append(o)

        canonical = compute_canonical_hs_import_summary(
            obs_list, hs_code, prefer_live=True
        )
        assert canonical is not None
        latest_period = canonical.latest_period
        partner_imp_map = canonical.partner_import_map
        china_imp = canonical.china_import_usd
        row_imp = canonical.rest_of_world_import_usd
        total_imp = canonical.total_import_usd
        china_share = canonical.china_share_pct
        norm_tonnes_sum = canonical.normalized_import_tonnes or 0.0
        has_tonnes = canonical.normalized_import_tonnes is not None
        unit_val = canonical.unit_value_usd_per_t
        total_exp = canonical.total_export_usd
        trade_balance = canonical.trade_balance_usd
        has_mirror = canonical.mirror_reported_usd is not None
        mirror_sum = canonical.mirror_reported_usd or 0.0

        partner_keys = set(partner_imp_map.keys())
        if not partner_imp_map or total_imp <= 0.0:
            hhi_score = None
            hhi_basis = "insufficient_data"
        elif any("rest of world" in k.casefold() for k in partner_keys) and len(partner_keys) <= 2:
            hhi_score = compute_hhi_from_values(partner_imp_map)
            hhi_basis = "lower_bound_china_vs_row"
        else:
            hhi_score = compute_hhi_from_values(partner_imp_map)
            hhi_basis = "full_partner_disaggregation"

        # Multi-year CAGR strictly across comparable full-year series of matching provenance
        # (never mix live vs illustrative or CY vs FY or half-year H1 into annual CAGR).
        source_annual_map = (
            annual_imports_live if annual_imports_live else annual_imports_illus
        )
        by_system: dict[str, list[tuple[int, str, float]]] = defaultdict(list)
        for p, rows in source_annual_map.items():
            parsed_p = parse_period_chronology(p)
            if parsed_p.span_kind != "annual" or parsed_p.series_year is None:
                continue
            s_val = sum(r.import_value_usd or 0.0 for r in rows)
            if s_val > 0:
                by_system[parsed_p.calendar_system].append((parsed_p.series_year, p, s_val))

        period_totals: list[tuple[int, str, float]] = []
        for sys_list in by_system.values():
            if len(sys_list) >= len(period_totals):
                period_totals = sorted(sys_list, key=lambda item: item[0])

        cagr_pct: float | None = None
        cagr_periods_used: str | None = None
        if len(period_totals) >= 2 and period_totals[-1][0] > period_totals[0][0]:
            start_yr, start_lbl, start_v = period_totals[0]
            end_yr, end_lbl, end_v = period_totals[-1]
            cagr_periods_used = f"{start_lbl}..{end_lbl}"
            if concordance_flag != "one_to_one" and start_yr < 2022 <= end_yr:
                cagr_note = (
                    "HS 2017->2022 structural split crosses series boundary; aggregate under "
                    "legacy heading before interpreting CAGR."
                )
            else:
                cagr_pct = compute_cagr_pct(start_v, end_v, end_yr - start_yr)
                prov_lbl = "live" if annual_imports_live else "illustrative"
                cagr_note = (
                    f"Computed across {end_yr - start_yr} comparable {prov_lbl} annual steps "
                    f"({cagr_periods_used})."
                )
        else:
            cagr_note = (
                "Requires >=2 comparable full-year periods of same provenance "
                "(sub-annual H1/monthly excluded)."
            )

        world_hs_exp, world_tot_exp = (
            world_hs_exports_map.get(hs_code, (None, None))
            if world_hs_exports_map
            else (None, None)
        )
        rca_index, rca_note = compute_rca_index(
            india_hs_export_usd=total_exp,
            india_total_exports_usd=india_total_exports_usd,
            world_hs_export_usd=world_hs_exp,
            world_total_exports_usd=world_tot_exp,
        )

        mirror_reported = round(mirror_sum, 2) if has_mirror else None
        mirror_gap = compute_mirror_discrepancy_pct(
            china_imp if has_mirror and china_imp > 0 else total_imp,
            mirror_reported,
        )

        sorted_periods = sorted(
            all_periods, key=lambda p: parse_period_chronology(p).sort_key
        )
        period_range = (
            sorted_periods[0]
            if len(sorted_periods) == 1
            else f"{sorted_periods[0]} .. {sorted_periods[-1]}"
        )
        items.append(
            TradeCorridorAnalyticsItemSchema(
                hs_code=hs_code,
                commodity_name=commodity_name,
                sector_vertical=vertical,
                period_range=period_range,
                latest_period=latest_period,
                total_import_usd=round(total_imp, 2),
                total_export_usd=total_exp,
                trade_balance_usd=trade_balance,
                china_import_usd=round(china_imp, 2),
                rest_of_world_import_usd=round(row_imp, 2),
                china_share_pct=china_share,
                normalized_import_tonnes=round(norm_tonnes_sum, 4) if has_tonnes else None,
                unit_value_usd_per_t=unit_val,
                hhi_score=hhi_score,
                hhi_basis=hhi_basis,  # type: ignore[arg-type]
                cagr_pct=cagr_pct,
                cagr_periods_used=cagr_periods_used,
                cagr_note=cagr_note,
                rca_index=rca_index,
                rca_note=rca_note,
                mirror_reported_usd=mirror_reported,
                mirror_gap_pct=mirror_gap,
                concordance_flag=concordance_flag,
                has_live_data=any(not o.is_illustrative for o in obs_list),
            )
        )

    return TradeAnalyticsResponse(
        generated_at=datetime.now(UTC),
        corridor_count=len(items),
        items=items,
        methodology_notes=[
            "All trade indicators computed deterministically in Python from stored observations.",
            (
                "HHI flags 'lower_bound_china_vs_row' when partner rows are bucketed as "
                "China vs Rest of World."
            ),
            "Missing export, weight, or global denominator fields stay explicit None (unknown).",
        ],
    )
