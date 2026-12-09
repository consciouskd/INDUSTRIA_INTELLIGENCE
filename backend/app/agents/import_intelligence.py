"""Runtime Agent 1: Import Intelligence (India-China & total HS trade flow analysis)."""

import time
from dataclasses import dataclass
from datetime import UTC, date, datetime
from typing import Any
from uuid import uuid4

import httpx
from sqlalchemy.orm import Session

from app.connectors.un_comtrade import (
    CHINA_COMTRADE_PARTNER_CODE,
    INDIA_COMTRADE_REPORTER_CODE,
    STRATEGIC_PARTNER_CODES,
    fetch_un_comtrade_raw,
    redact_secrets,
)
from app.core.config import get_settings
from app.providers.base import ModelProvider
from app.schemas.domain import (
    AgentRunRecordSchema,
    AuditEventSchema,
    EvidenceFindingSchema,
    ImportIntelligenceRunRequest,
    SourceRecordSchema,
    TradeObservationSchema,
)
from app.services.hs_catalog import CATALOG_BY_HS8, STRATEGIC_HS_CATALOG
from app.services.normalization import (
    compute_unit_value_usd_per_t,
    normalize_quantity_to_tonnes,
    normalize_usd_to_inr_crore,
)
from app.services.trade_store import (
    load_agent_runs_from_db,
    load_findings_from_db,
    load_trade_observations_from_db,
    persist_import_agent_batch,
)
from app.services.validation import compute_freshness_state

AGENT_ID = "import_intelligence"
AGENT_NAME = "Import Intelligence"
AGENT_CHARTER = (
    "Track India-China and total Indian import flows across strategic HS codes, "
    "preserve HS revisions and concordances, separate value from physical units, "
    "and emit provenance-backed import-substitution findings."
)
CADENCE = "monthly"
PERMITTED_SOURCE_TYPES = ("official_trade_portal", "un_comtrade_api", "curated_trade_snapshot")


@dataclass(frozen=True)
class HSCorridorSpec:
    """Canonical HS 2022 mapping to downstream application and Indian buyer sector."""

    hs_code: str
    hs_revision: str
    hs_chapter_label: str
    product_label: str
    application_label: str
    buyer_sector_label: str
    concordance_note: str
    policy_levers: tuple[str, ...]
    opportunity_id: str | None


HS_CORRIDOR_MAP: dict[str, HSCorridorSpec] = {
    item.hs_code_8: HSCorridorSpec(
        hs_code=item.hs_code_8,
        hs_revision="HS 2022",
        hs_chapter_label=item.hs_chapter_label,
        product_label=f"HS {item.hs_code_8} · {item.commodity_label.split('(', 1)[0].strip()}",
        application_label=item.application_label,
        buyer_sector_label=item.buyer_sector_label,
        concordance_note=item.concordance_note,
        policy_levers=item.policy_levers,
        opportunity_id=item.opportunity_id,
    )
    for item in STRATEGIC_HS_CATALOG
}

SNAPSHOT_TIMESTAMP = datetime(2026, 11, 25, 9, 0, tzinfo=UTC)

SNAPSHOT_SOURCES: list[SourceRecordSchema] = [
    SourceRecordSchema(
        source_id="src-trade-snapshot-hs2022",
        canonical_url="https://comtradeplus.un.org/TradeFlow",
        title="[ILLUSTRATIVE PHASE 2 FIXTURE] India Strategic Imports HS 2022 Snapshot",
        publisher="Curated UN Comtrade / DGCI&S Schema Snapshot (Illustrative)",
        source_type="curated_trade_snapshot",
        cadence="monthly",
        publication_date=date(2026, 10, 25),
        retrieved_at=SNAPSHOT_TIMESTAMP,
        content_hash="sha256:curated_india_hs2022_v1",
        license_notes=(
            "Illustrative development snapshot; use live UN Comtrade mode for verified CY data."
        ),
        quality_tier="primary_official",
        limitations="Illustrative baseline figures; FY periods must not be mixed with CY series.",
    )
]

_RAW_SNAPSHOT_ROWS: list[dict[str, object]] = [
    # FY26-H1
    {
        "hs_code": "85076000",
        "period": "FY26-H1",
        "origin_country": "China",
        "is_china": True,
        "import_value_usd": 1820_000_000.0,
        "import_value_inr_crore": 15288.0,
        "yoy_growth_pct": 21.4,
    },
    {
        "hs_code": "85076000",
        "period": "FY26-H1",
        "origin_country": "Rest of World",
        "is_china": False,
        "import_value_usd": 575_000_000.0,
        "import_value_inr_crore": 4830.0,
        "yoy_growth_pct": 9.1,
    },
    {
        "hs_code": "28369100",
        "period": "FY26-H1",
        "origin_country": "China",
        "is_china": True,
        "import_value_usd": 148_000_000.0,
        "import_value_inr_crore": 1243.2,
        "yoy_growth_pct": 16.5,
    },
    {
        "hs_code": "28369100",
        "period": "FY26-H1",
        "origin_country": "Rest of World",
        "is_china": False,
        "import_value_usd": 62_000_000.0,
        "import_value_inr_crore": 520.8,
        "yoy_growth_pct": 5.4,
    },
    {
        "hs_code": "28252000",
        "period": "FY26-H1",
        "origin_country": "China",
        "is_china": True,
        "import_value_usd": 94_000_000.0,
        "import_value_inr_crore": 789.6,
        "yoy_growth_pct": 24.0,
    },
    {
        "hs_code": "28252000",
        "period": "FY26-H1",
        "origin_country": "Rest of World",
        "is_china": False,
        "import_value_usd": 31_000_000.0,
        "import_value_inr_crore": 260.4,
        "yoy_growth_pct": 4.2,
    },
    {
        "hs_code": "85414300",
        "period": "FY26-H1",
        "origin_country": "China",
        "is_china": True,
        "import_value_usd": 910_000_000.0,
        "import_value_inr_crore": 7644.0,
        "yoy_growth_pct": -14.2,
    },
    {
        "hs_code": "85414300",
        "period": "FY26-H1",
        "origin_country": "Rest of World",
        "is_china": False,
        "import_value_usd": 490_000_000.0,
        "import_value_inr_crore": 4116.0,
        "yoy_growth_pct": 11.8,
    },
    {
        "hs_code": "70071900",
        "period": "FY26-H1",
        "origin_country": "China",
        "is_china": True,
        "import_value_usd": 215_000_000.0,
        "import_value_inr_crore": 1806.0,
        "yoy_growth_pct": 19.3,
    },
    {
        "hs_code": "70071900",
        "period": "FY26-H1",
        "origin_country": "Rest of World",
        "is_china": False,
        "import_value_usd": 95_000_000.0,
        "import_value_inr_crore": 798.0,
        "yoy_growth_pct": 7.5,
    },
    # FY25 (Full Year)
    {
        "hs_code": "85076000",
        "period": "FY25",
        "origin_country": "China",
        "is_china": True,
        "import_value_usd": 3010_000_000.0,
        "import_value_inr_crore": 25284.0,
        "yoy_growth_pct": 18.7,
    },
    {
        "hs_code": "85076000",
        "period": "FY25",
        "origin_country": "Rest of World",
        "is_china": False,
        "import_value_usd": 1050_000_000.0,
        "import_value_inr_crore": 8820.0,
        "yoy_growth_pct": 10.2,
    },
    {
        "hs_code": "85414300",
        "period": "FY25",
        "origin_country": "China",
        "is_china": True,
        "import_value_usd": 2120_000_000.0,
        "import_value_inr_crore": 17808.0,
        "yoy_growth_pct": -6.5,
    },
    {
        "hs_code": "85414300",
        "period": "FY25",
        "origin_country": "Rest of World",
        "is_china": False,
        "import_value_usd": 880_000_000.0,
        "import_value_inr_crore": 7392.0,
        "yoy_growth_pct": 15.0,
    },
]

# Fallback memory cache used only when calling functions without a DB Session
_INGESTED_OBSERVATIONS: dict[tuple[str, str, str, str, str, bool], TradeObservationSchema] = {}
_EMITTED_FINDINGS: dict[str, EvidenceFindingSchema] = {}
_AGENT_RUNS: list[AgentRunRecordSchema] = []

HS6_TO_HS8: dict[str, str] = {item.hs6_code: item.hs_code_8 for item in STRATEGIC_HS_CATALOG}
PARTNER_NAMES: dict[int, str] = {
    156: "China",
    410: "South Korea",
    392: "Japan",
    704: "Vietnam",
    276: "Germany",
    842: "USA",
    784: "UAE",
    36: "Australia",
    152: "Chile",
    360: "Indonesia",
    458: "Malaysia",
    699: "India",
}


def reset_import_agent_state() -> None:
    """Reset in-memory fallback agent store (used in unit tests without DB)."""
    _INGESTED_OBSERVATIONS.clear()
    _EMITTED_FINDINGS.clear()
    _AGENT_RUNS.clear()


def build_snapshot_observations(
    periods: list[str] | None = None,
    hs_codes: list[str] | None = None,
) -> list[TradeObservationSchema]:
    """Build deterministic illustrative HS 2022 trade observations."""
    totals_by_key: dict[tuple[str, str], float] = {}
    china_by_key: dict[tuple[str, str], float] = {}

    for row in _RAW_SNAPSHOT_ROWS:
        hs = str(row["hs_code"])
        period = str(row["period"])
        usd = float(row["import_value_usd"])  # type: ignore[arg-type]
        totals_by_key[(hs, period)] = totals_by_key.get((hs, period), 0.0) + usd
        if bool(row["is_china"]):
            china_by_key[(hs, period)] = china_by_key.get((hs, period), 0.0) + usd

    results: list[TradeObservationSchema] = []
    for row in _RAW_SNAPSHOT_ROWS:
        hs = str(row["hs_code"])
        period = str(row["period"])
        if periods and period not in periods:
            continue
        if hs_codes and hs not in hs_codes:
            continue

        spec = HS_CORRIDOR_MAP[hs]
        total_usd = totals_by_key[(hs, period)]
        china_usd = china_by_key.get((hs, period), 0.0)
        china_share = round((china_usd / total_usd) * 100.0, 1) if total_usd > 0 else None
        origin = str(row["origin_country"])
        obs_id = f"trd-{hs}-{period.lower()}-{'chn' if row['is_china'] else 'row'}"

        results.append(
            TradeObservationSchema(
                observation_id=obs_id,
                hs_code=hs,
                hs_revision=spec.hs_revision,
                commodity_name=f"[DEMO] {spec.product_label.split('·', 1)[-1].strip()}",
                period=period,
                origin_country=origin,
                is_china=bool(row["is_china"]),
                import_value_usd=float(row["import_value_usd"]),  # type: ignore[arg-type]
                import_value_inr_crore=float(
                    row["import_value_inr_crore"]  # type: ignore[arg-type]
                ),
                quantity=None,
                quantity_unit="unknown_mixed_units",
                china_share_pct=china_share,
                yoy_growth_pct=float(row["yoy_growth_pct"]),  # type: ignore[arg-type]
                policy_levers=list(spec.policy_levers),
                source_id="src-trade-snapshot-hs2022",
                publication_date=date(2026, 10, 25),
                retrieved_at=SNAPSHOT_TIMESTAMP,
                is_illustrative=True,
            )
        )
    return results


def _resolve_hs8(cmd_raw: str) -> str | None:
    cleaned = cmd_raw.strip()
    if cleaned in HS_CORRIDOR_MAP:
        return cleaned
    if len(cleaned) == 6:
        candidate = cleaned.ljust(8, "0")
        if candidate in HS_CORRIDOR_MAP:
            return candidate
        return HS6_TO_HS8.get(cleaned)
    return HS6_TO_HS8.get(cleaned[:6])


def _extract_net_kg(row: dict[str, Any]) -> float | None:
    wgt = row.get("netWgt")
    if wgt is None:
        return None
    val = float(wgt)
    return round(val, 2) if val > 0 else None


def parse_un_comtrade_payload(
    raw_data: list[dict[str, Any]],
    source_id: str,
    retrieved_at: datetime,
    *,
    frequency: str = "annual",
    mirror_map: dict[tuple[str, str], float] | None = None,
    apply_fx_normalization: bool = False,
) -> list[TradeObservationSchema]:
    """Normalize UN Comtrade rows without double-counting across annual/monthly & M/X."""
    grouped: dict[tuple[str, str, str], dict[int, dict[str, Any]]] = {}
    is_monthly = frequency.strip().casefold() == "monthly"
    freq_val: str = "monthly" if is_monthly else "annual"

    for item in raw_data:
        if not isinstance(item, dict):
            continue
        if item.get("partner2Code", 0) != 0:
            continue
        if str(item.get("customsCode", "C00")) != "C00":
            continue
        if int(item.get("motCode", 0) or 0) != 0:
            continue

        flow_raw = str(item.get("flowCode", "M")).strip().upper()
        if flow_raw == "M":
            flow_dir = "import"
        elif flow_raw == "X":
            flow_dir = "export"
        else:
            continue

        cmd8 = _resolve_hs8(str(item.get("cmdCode", "")))
        if cmd8 is None:
            continue

        partner = int(item.get("partnerCode", -1))
        if partner < 0:
            continue

        raw_period = str(item.get("period", "")).strip()
        if not raw_period:
            continue
        if is_monthly or (len(raw_period) == 6 and raw_period.isdigit()):
            period_label = raw_period
        elif raw_period.startswith(("CY", "FY")):
            period_label = raw_period
        else:
            period_label = f"CY{raw_period}"

        grouped.setdefault((cmd8, period_label, flow_dir), {})[partner] = item

    observations: list[TradeObservationSchema] = []
    for (hs8, period_label, flow_dir), partners in sorted(grouped.items()):
        world_row = partners.get(0)
        if world_row is None:
            continue

        world_usd_raw = world_row.get("primaryValue")
        if world_usd_raw is None:
            continue
        world_usd = float(world_usd_raw)
        if world_usd <= 0:
            continue

        named_ids = sorted(p for p in partners.keys() if p != 0)
        if not named_ids:
            continue

        spec = HS_CORRIDOR_MAP[hs8]
        base_name = spec.product_label.split("·", 1)[-1].strip()
        cls_code = str(world_row.get("classificationCode", "H6"))
        hs_rev = "HS 2022" if cls_code == "H6" else f"HS ({cls_code})"
        world_kg = _extract_net_kg(world_row)

        china_row = partners.get(156)
        china_usd_for_share = (
            float(china_row["primaryValue"])
            if china_row is not None and china_row.get("primaryValue") is not None
            else 0.0
        )
        china_share = min(100.0, max(0.0, round((china_usd_for_share / world_usd) * 100.0, 1)))

        id_flow_suffix = "" if flow_dir == "import" else "-exp"
        sum_reported_usd = 0.0
        sum_reported_kg = 0.0
        all_reported_have_kg = world_kg is not None

        for p_code in named_ids:
            prow = partners[p_code]
            pusd_raw = prow.get("primaryValue")
            if pusd_raw is None:
                continue
            pusd = round(float(pusd_raw), 2)
            pkg = _extract_net_kg(prow)
            sum_reported_usd += pusd
            if pkg is None:
                all_reported_have_kg = False
            else:
                sum_reported_kg += pkg

            p_name = PARTNER_NAMES.get(p_code) or str(
                prow.get("partnerDesc") or f"Partner {p_code}"
            )
            is_chn = p_code == 156
            p_slug = "chn" if is_chn else f"p{p_code}"

            qty_norm = normalize_quantity_to_tonnes(pkg, "kg" if pkg is not None else None)
            unit_val = compute_unit_value_usd_per_t(pusd, qty_norm.normalized_tonnes)
            tlog: list[str] = []
            if qty_norm.log_entry:
                tlog.append(qty_norm.log_entry)

            fx_inr: float | None = None
            fx_rate: float | None = None
            fx_src: str | None = None
            if apply_fx_normalization:
                fx_res = normalize_usd_to_inr_crore(pusd, period=period_label)
                fx_inr = fx_res.inr_crore
                fx_rate = fx_res.fx_rate_used
                fx_src = fx_res.fx_source_id
                if fx_res.log_entry:
                    tlog.append(fx_res.log_entry)

            m_usd = mirror_map.get((hs8, period_label)) if (is_chn and mirror_map) else None
            m_gap = (
                round(((pusd - m_usd) / m_usd) * 100.0, 2)
                if (m_usd is not None and m_usd > 0.0)
                else None
            )

            observations.append(
                TradeObservationSchema(
                    observation_id=f"trd-live-{hs8}-{period_label.lower()}{id_flow_suffix}-{p_slug}",
                    hs_code=hs8,
                    hs_revision=hs_rev,
                    commodity_name=base_name,
                    period=period_label,
                    frequency=freq_val,  # type: ignore[arg-type]
                    flow_direction=flow_dir,  # type: ignore[arg-type]
                    origin_country=p_name,
                    partner_code=str(p_code),
                    is_china=is_chn,
                    import_value_usd=pusd,
                    import_value_inr_crore=fx_inr,
                    quantity=pkg,
                    quantity_unit="kg" if pkg is not None else "unknown",
                    normalized_qty_tonnes=qty_norm.normalized_tonnes,
                    unit_value_usd_per_t=unit_val,
                    fx_rate_used=fx_rate,
                    fx_source_id=fx_src,
                    mirror_reported_usd=m_usd,
                    mirror_gap_pct=m_gap,
                    access_mechanism="official_api",
                    transformation_log=tlog,
                    china_share_pct=china_share,
                    yoy_growth_pct=None,
                    policy_levers=list(spec.policy_levers),
                    source_id=source_id,
                    publication_date=retrieved_at.date(),
                    retrieved_at=retrieved_at,
                    is_illustrative=False,
                )
            )

        rest_usd = max(0.0, round(world_usd - sum_reported_usd, 2))
        rest_kg = (
            round(max(0.0, world_kg - sum_reported_kg), 2)
            if (world_kg is not None and all_reported_have_kg)
            else None
        )
        rest_qty_norm = normalize_quantity_to_tonnes(rest_kg, "kg" if rest_kg is not None else None)
        rest_uval = compute_unit_value_usd_per_t(rest_usd, rest_qty_norm.normalized_tonnes)
        rest_tlog: list[str] = []
        if rest_qty_norm.log_entry:
            rest_tlog.append(rest_qty_norm.log_entry)
        rest_fx_inr: float | None = None
        rest_fx_rate: float | None = None
        rest_fx_src: str | None = None
        if apply_fx_normalization:
            rest_fx = normalize_usd_to_inr_crore(rest_usd, period=period_label)
            rest_fx_inr = rest_fx.inr_crore
            rest_fx_rate = rest_fx.fx_rate_used
            rest_fx_src = rest_fx.fx_source_id
            if rest_fx.log_entry:
                rest_tlog.append(rest_fx.log_entry)

        observations.append(
            TradeObservationSchema(
                observation_id=f"trd-live-{hs8}-{period_label.lower()}{id_flow_suffix}-row",
                hs_code=hs8,
                hs_revision=hs_rev,
                commodity_name=base_name,
                period=period_label,
                frequency=freq_val,  # type: ignore[arg-type]
                flow_direction=flow_dir,  # type: ignore[arg-type]
                origin_country="Rest of World",
                partner_code="ROW",
                is_china=False,
                import_value_usd=rest_usd,
                import_value_inr_crore=rest_fx_inr,
                quantity=rest_kg,
                quantity_unit="kg" if rest_kg is not None else "unknown",
                normalized_qty_tonnes=rest_qty_norm.normalized_tonnes,
                unit_value_usd_per_t=rest_uval,
                fx_rate_used=rest_fx_rate,
                fx_source_id=rest_fx_src,
                access_mechanism="official_api",
                transformation_log=rest_tlog,
                china_share_pct=china_share,
                yoy_growth_pct=None,
                policy_levers=list(spec.policy_levers),
                source_id=source_id,
                publication_date=retrieved_at.date(),
                retrieved_at=retrieved_at,
                is_illustrative=False,
            )
        )

    return observations


def fetch_un_comtrade_observations(
    hs_codes: list[str],
    subscription_key: str | None = None,
    period: str = "2024",
    *,
    frequency: str = "annual",
    include_exports: bool = False,
    include_top_partners: bool = False,
    include_china_mirror: bool = False,
    apply_fx_normalization: bool = False,
    client: httpx.Client | None = None,
) -> tuple[
    list[TradeObservationSchema], list[SourceRecordSchema], str, str | None, list[str]
]:
    """Fetch live UN Comtrade annual/monthly HS flows for India (reporter 699)."""
    flow_codes = "M,X" if include_exports else "M"
    partner_codes = STRATEGIC_PARTNER_CODES if include_top_partners else "0,156"
    res = fetch_un_comtrade_raw(
        hs_codes=hs_codes,
        period=period,
        subscription_key=subscription_key,
        timeout_seconds=get_settings().ai_request_timeout_seconds,
        frequency=frequency,
        flow_codes=flow_codes,
        partner_codes=partner_codes,
        client=client,
    )
    if res.error:
        return [], [], "curated_snapshot", res.error, res.warnings
    if not res.raw_rows:
        return [], [], "curated_snapshot", "UN Comtrade returned 0 records.", res.warnings

    mirror_map: dict[tuple[str, str], float] = {}
    if include_china_mirror:
        mirror_res = fetch_un_comtrade_raw(
            hs_codes=hs_codes,
            period=period,
            subscription_key=subscription_key,
            timeout_seconds=get_settings().ai_request_timeout_seconds,
            frequency=frequency,
            flow_codes="X",
            partner_codes=INDIA_COMTRADE_REPORTER_CODE,
            reporter_code=CHINA_COMTRADE_PARTNER_CODE,
            client=client,
        )
        res.warnings.extend(mirror_res.warnings)
        if not mirror_res.error:
            for mrow in mirror_res.raw_rows:
                hs8 = _resolve_hs8(str(mrow.get("cmdCode", "")))
                mp = str(mrow.get("period", "")).strip()
                mp_lbl = (
                    mp
                    if (frequency == "monthly" or mp.startswith(("CY", "FY")))
                    else f"CY{mp}"
                )
                val = mrow.get("primaryValue")
                if hs8 and val is not None:
                    mirror_map[(hs8, mp_lbl)] = round(float(val), 2)

    clean_period = period.replace("CY", "").strip()
    freq_tag = "m" if frequency == "monthly" else "cy"
    source_id = (
        f"src-comtrade-live-{freq_tag}{clean_period}"
        if res.source_mode == "un_comtrade_live"
        else f"src-comtrade-preview-{freq_tag}{clean_period}"
    )
    observations = parse_un_comtrade_payload(
        res.raw_rows,
        source_id=source_id,
        retrieved_at=res.retrieved_at,
        frequency=frequency,
        mirror_map=mirror_map or None,
        apply_fx_normalization=apply_fx_normalization,
    )
    if not observations:
        return (
            [],
            [],
            "curated_snapshot",
            "No valid World/China pairs mapped from UN Comtrade response.",
            res.warnings,
        )

    source_record = SourceRecordSchema(
        source_id=source_id,
        canonical_url=(
            f"{res.source_endpoint}?reporterCode={INDIA_COMTRADE_REPORTER_CODE}"
            f"&period={clean_period}&flowCode={flow_codes}"
        ),
        title=(
            f"UN Comtrade Official {'Monthly' if frequency == 'monthly' else 'Annual'} "
            f"HS Flows — India ({clean_period})"
        ),
        publisher="United Nations Statistics Division (UN Comtrade)",
        source_type="un_comtrade_api",
        cadence="monthly" if frequency == "monthly" else "annual",
        publication_date=res.retrieved_at.date(),
        retrieved_at=res.retrieved_at,
        content_hash=res.content_hash,
        license_notes=(
            f"UN Comtrade API v1 feed ({frequency}, flows={flow_codes}). "
            f"Pages={res.pages_fetched}, RawRows={len(res.raw_rows)}."
        ),
        quality_tier="primary_official",
        limitations=(
            "Official CIF/FOB USD values; Rest-of-World derived as World minus reported partners."
        ),
        access_mechanism="official_api",
        license_classification="free_key_required"
        if res.source_mode == "un_comtrade_live"
        else "open_public",
        last_sync_status="completed",
    )
    return observations, [source_record], res.source_mode, None, res.warnings


def run_import_intelligence_agent(
    provider: ModelProvider,
    request: ImportIntelligenceRunRequest | None = None,
    db: Session | None = None,
) -> AgentRunRecordSchema:
    """Execute Import Intelligence ingestion, validation, persistence, and finding emission."""
    started = datetime.now(UTC)
    t0 = time.perf_counter()
    req = request or ImportIntelligenceRunRequest()
    settings = get_settings()
    warnings: list[str] = []
    source_mode: str = "curated_snapshot"
    used_sources: list[SourceRecordSchema] = list(SNAPSHOT_SOURCES)
    observations: list[TradeObservationSchema] = []

    selected_hs = req.hs_codes
    if not selected_hs and req.sector_verticals:
        selected_hs = [
            code
            for code, meta in CATALOG_BY_HS8.items()
            if meta.sector_vertical in req.sector_verticals
        ]

    if req.use_live_comtrade:
        key_secret = settings.un_comtrade_subscription_key
        key_val = key_secret.get_secret_value() if key_secret else None
        target_period = (
            ",".join(p.replace("CY", "") for p in req.periods)
            if req.periods
            else ("202401,202402,202403" if req.frequency == "monthly" else "2024")
        )
        live_obs, live_sources, live_mode, warn, connector_warnings = (
            fetch_un_comtrade_observations(
                hs_codes=selected_hs or list(HS_CORRIDOR_MAP.keys()),
                subscription_key=key_val,
                period=target_period,
                frequency=req.frequency,
                include_exports=req.include_exports,
                include_top_partners=req.include_top_partners,
                include_china_mirror=req.include_china_mirror,
                apply_fx_normalization=req.apply_fx_normalization,
            )
        )
        for cw in connector_warnings:
            warnings.append(redact_secrets(cw, key_val))
        if warn:
            warnings.append(redact_secrets(warn, key_val))
        if live_obs:
            observations = live_obs
            used_sources = live_sources
            source_mode = live_mode
        if db is not None:
            from app.services.source_registry import record_external_sync_run

            src_hash = live_sources[0].content_hash if live_sources else ""
            src_url = (
                live_sources[0].canonical_url
                if live_sources
                else "https://comtradeapi.un.org/data/v1/get/C/A/HS"
            )
            record_external_sync_run(
                db,
                source_key="src-reg-un-comtrade",
                endpoint_or_file=src_url,
                access_mechanism="official_api",
                query_params={
                    "period": target_period,
                    "frequency": req.frequency,
                    "hs_count": str(len(selected_hs or HS_CORRIDOR_MAP)),
                },
                content_hash=src_hash or "",
                records_fetched=len(live_obs),
                records_upserted=len(live_obs),
                warnings=warnings,
                status="completed" if live_obs else "fallback_to_snapshot",
                error_message=redact_secrets(warn, key_val) if warn and not live_obs else None,
                cursor_updates={"last_period": target_period, "frequency": req.frequency},
                started_at=started,
                finished_at=datetime.now(UTC),
            )

    if not observations:
        observations = build_snapshot_observations(
            periods=req.periods,
            hs_codes=selected_hs,
        )
        used_sources = list(SNAPSHOT_SOURCES)

    run_id = f"run-imp-{uuid4().hex[:8]}"
    emitted_findings: list[EvidenceFindingSchema] = []
    primary_source = used_sources[0]

    for obs in observations:
        if (
            obs.flow_direction != "import"
            or not obs.is_china
            or obs.china_share_pct is None
            or obs.china_share_pct < 50.0
        ):
            continue
        prefix = "find-imp-live" if not obs.is_illustrative else "find-imp"
        finding_id = f"{prefix}-{obs.hs_code}-{obs.period.lower()}"
        spec = HS_CORRIDOR_MAP[obs.hs_code]
        claim_text = (
            f"China accounted for {obs.china_share_pct:.1f}% of India's {obs.hs_code} "
            f"({spec.product_label}) imports in {obs.period}."
        )
        summary_text = provider.summarise_evidence(claim_text, max_words=40)
        title_prefix = "" if not obs.is_illustrative else "[DEMO] "
        finding_title = (
            f"{title_prefix}{obs.china_share_pct:.0f}% China import share in HS {obs.hs_code}"
        )
        finding = EvidenceFindingSchema(
            finding_id=finding_id,
            agent_id=AGENT_ID,
            run_id=run_id,
            title=finding_title,
            summary=summary_text,
            category="import_dependency",
            geography="India",
            entity_ids=[f"ent-hs-{obs.hs_code}"],
            claim_type="official_statistic",
            claim=claim_text,
            value=obs.china_share_pct,
            unit="%_import_share",
            period=obs.period,
            event_date=obs.publication_date,
            source_id=obs.source_id,
            source_url=primary_source.canonical_url,
            source_title=primary_source.title,
            publisher=primary_source.publisher,
            publication_date=obs.publication_date,
            retrieved_at=obs.retrieved_at,
            evidence_excerpt_or_location=f"HS {obs.hs_code} ({obs.hs_revision}), {obs.period}",
            source_quality=(
                "UN Comtrade official API record"
                if not obs.is_illustrative
                else "Illustrative curated snapshot"
            ),
            confidence_score=0.92 if not obs.is_illustrative else 0.84,
            confidence_rationale="Derived deterministically from China vs. World HS import totals.",
            limitations=spec.concordance_note,
            next_validation_step=(
                "Cross-check against monthly DGCI&S 8-digit series."
                if not obs.is_illustrative
                else "Verify against live UN Comtrade / DGCI&S release."
            ),
            status="validated" if not obs.is_illustrative else "needs_validation",
            freshness=compute_freshness_state(
                obs.retrieved_at, primary_source.cadence, now=started
            ),
            is_illustrative=obs.is_illustrative,
        )
        emitted_findings.append(finding)

    finished = datetime.now(UTC)
    duration_ms = max(1, int((time.perf_counter() - t0) * 1000))
    audit_id = f"aud-{uuid4().hex[:8]}"
    audit_event = AuditEventSchema(
        event_id=audit_id,
        entity_type="agent_run",
        entity_id=run_id,
        action="import_intelligence_completed",
        actor=AGENT_ID,
        detail=(
            f"Ingested {len(observations)} observations ({source_mode}), "
            f"emitted {len(emitted_findings)} dependency findings."
        ),
        created_at=finished,
    )

    run_record = AgentRunRecordSchema(
        run_id=run_id,
        agent_id=AGENT_ID,
        agent_name=AGENT_NAME,
        charter_summary=AGENT_CHARTER,
        status="completed",
        started_at=started,
        finished_at=finished,
        duration_ms=duration_ms,
        provider_used=provider.health_check().provider,
        source_mode=source_mode,  # type: ignore[arg-type]
        observations_ingested=len(observations),
        findings_emitted=len(emitted_findings),
        warnings=warnings,
        audit_event_id=audit_id,
        is_illustrative=(source_mode == "curated_snapshot"),
    )

    if db is not None:
        persist_import_agent_batch(
            db=db,
            sources=used_sources,
            observations=observations,
            findings=emitted_findings,
            run_record=run_record,
            audit_event=audit_event,
        )
    else:
        for obs in observations:
            key = (
                obs.hs_code,
                obs.period,
                obs.origin_country,
                obs.flow_direction,
                obs.frequency,
                obs.is_illustrative,
            )
            _INGESTED_OBSERVATIONS[key] = obs
        for finding in emitted_findings:
            _EMITTED_FINDINGS[finding.finding_id] = finding
        _AGENT_RUNS.append(run_record)

    return run_record


def get_trade_observations(db: Session | None = None) -> list[TradeObservationSchema]:
    """Return persisted trade observations from DB, seeding snapshot once if empty."""
    if db is not None:
        from app.services.trade_store import seed_baseline_trade_snapshot

        rows = load_trade_observations_from_db(db)
        if not rows:
            seed_baseline_trade_snapshot(db, SNAPSHOT_SOURCES, build_snapshot_observations())
            rows = load_trade_observations_from_db(db)
        return rows

    if not _INGESTED_OBSERVATIONS:
        for obs in build_snapshot_observations():
            key = (
                obs.hs_code,
                obs.period,
                obs.origin_country,
                obs.flow_direction,
                obs.frequency,
                obs.is_illustrative,
            )
            _INGESTED_OBSERVATIONS[key] = obs
    return list(_INGESTED_OBSERVATIONS.values())


def get_agent_runs(db: Session | None = None) -> list[AgentRunRecordSchema]:
    """Return recorded agent runs newest first."""
    if db is not None:
        return load_agent_runs_from_db(db, agent_id=AGENT_ID)
    return list(reversed(_AGENT_RUNS))


def get_emitted_trade_findings(db: Session | None = None) -> list[EvidenceFindingSchema]:
    """Return structured findings emitted by the Import Intelligence agent."""
    if db is not None:
        return load_findings_from_db(db, agent_id=AGENT_ID)
    return list(_EMITTED_FINDINGS.values())
