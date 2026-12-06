"""Runtime Agent 1: Import Intelligence (India-China & total HS trade flow analysis)."""

import hashlib
import json
import time
from dataclasses import dataclass
from datetime import UTC, date, datetime
from typing import Any
from uuid import uuid4

import httpx
from sqlalchemy.orm import Session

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
INDIA_COMTRADE_REPORTER_CODE = "699"  # UN Comtrade code for India (1975-present); 356 expired 1974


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
    "85076000": HSCorridorSpec(
        hs_code="85076000",
        hs_revision="HS 2022",
        hs_chapter_label="Ch. 85 — Electrical & Battery Cells",
        product_label="HS 85076000 · Lithium-ion Accumulators",
        application_label="App: EV & BESS Cell Assembly",
        buyer_sector_label="Sector: Indian EV OEMs & Grid Storage",
        concordance_note="HS 2022 8507.60 aligned directly with HS 2017 8507.60.",
        policy_levers=("PLI ACC", "Battery Waste Management Rules (EPR)", "BCD 20% (cells/packs)"),
        opportunity_id="opp-li-blackmass-hydromet",
    ),
    "28369100": HSCorridorSpec(
        hs_code="28369100",
        hs_revision="HS 2022",
        hs_chapter_label="Ch. 28 — Inorganic Battery Chemicals",
        product_label="HS 28369100 · Lithium Carbonates",
        application_label="App: Cathode Precursor & Li Salt Refining",
        buyer_sector_label="Sector: Indian Cathode & Cell Manufacturers",
        concordance_note="HS 2022 2836.91 stable across HS 2017/2022.",
        policy_levers=("Critical Minerals Mission", "PLI ACC Domestic Value Addition"),
        opportunity_id="opp-li-blackmass-hydromet",
    ),
    "28252000": HSCorridorSpec(
        hs_code="28252000",
        hs_revision="HS 2022",
        hs_chapter_label="Ch. 28 — Inorganic Battery Chemicals",
        product_label="HS 28252000 · Lithium Oxide & Hydroxide",
        application_label="App: High-Nickel & LFP Cathode Synthesis",
        buyer_sector_label="Sector: Indian Cathode & Cell Manufacturers",
        concordance_note="HS 2022 2825.20 stable across HS 2017/2022.",
        policy_levers=("Critical Minerals Duty Exemption Review", "PLI ACC"),
        opportunity_id="opp-lfp-direct-cathode",
    ),
    "85414300": HSCorridorSpec(
        hs_code="85414300",
        hs_revision="HS 2022",
        hs_chapter_label="Ch. 85 — Electrical & Battery Cells",
        product_label="HS 85414300 · Solar PV Modules/Panels",
        application_label="App: Utility-Scale Solar EPC",
        buyer_sector_label="Sector: Indian Solar Developers & Integrators",
        concordance_note=(
            "Concordance: HS 2022 8541.43 split from HS 2017 8541.40; "
            "compare pre-2022 series via WCO concordance."
        ),
        policy_levers=("ALMM Mandate", "PLI High-Efficiency Solar PV", "BCD 40% (modules)"),
        opportunity_id="opp-solar-pv-recovery",
    ),
    "70071900": HSCorridorSpec(
        hs_code="70071900",
        hs_revision="HS 2022",
        hs_chapter_label="Ch. 70 — Glass & Encapsulation",
        product_label="HS 70071900 · Tempered Low-Iron Solar Glass",
        application_label="App: PV Module Encapsulation & Cullet Reuse",
        buyer_sector_label="Sector: Indian Solar Module Manufacturers",
        concordance_note="HS 2022 7007.19 requires partner mirror check for solar vs auto glass.",
        policy_levers=("Anti-Dumping Duty (ADD) Review", "E-Waste Solar PV Rules"),
        opportunity_id="opp-solar-pv-recovery",
    ),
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
_INGESTED_OBSERVATIONS: dict[tuple[str, str, str, bool], TradeObservationSchema] = {}
_EMITTED_FINDINGS: dict[str, EvidenceFindingSchema] = {}
_AGENT_RUNS: list[AgentRunRecordSchema] = []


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


def _request_comtrade_with_retry(
    url: str,
    params: dict[str, str],
    headers: dict[str, str],
    timeout_seconds: int,
    max_retries: int = 2,
    client: httpx.Client | None = None,
) -> tuple[dict[str, Any] | None, str | None]:
    """Execute bounded GET against UN Comtrade with retry/backoff on 429/5xx/timeouts."""
    last_error = "unknown error"
    owns_client = client is None
    active_client = client or httpx.Client(timeout=timeout_seconds)

    try:
        for attempt in range(max_retries + 1):
            try:
                resp = active_client.get(url, params=params, headers=headers)
                if resp.status_code == 429 or resp.status_code >= 500:
                    last_error = f"HTTP {resp.status_code}"
                    if attempt < max_retries:
                        time.sleep(0.5 * (attempt + 1))
                        continue
                    return None, f"UN Comtrade returned {last_error} after retries."
                resp.raise_for_status()
                payload = resp.json()
                if not isinstance(payload, dict):
                    return None, "Unexpected non-object JSON payload from UN Comtrade."
                if payload.get("error"):
                    return None, f"UN Comtrade API error: {payload['error']}"
                return payload, None
            except (httpx.TimeoutException, httpx.TransportError, ValueError) as exc:
                last_error = f"{type(exc).__name__}: {exc}"
                if attempt < max_retries:
                    time.sleep(0.5 * (attempt + 1))
                    continue
                return None, f"UN Comtrade request failed ({last_error})."
            except httpx.HTTPStatusError as exc:
                return None, f"UN Comtrade HTTP {exc.response.status_code}."
    finally:
        if owns_client:
            active_client.close()

    return None, last_error


def parse_un_comtrade_payload(
    raw_data: list[dict[str, Any]],
    source_id: str,
    retrieved_at: datetime,
) -> list[TradeObservationSchema]:
    """Normalize UN Comtrade rows into China + Rest-of-World without double-counting."""
    grouped: dict[tuple[str, str], dict[int, dict[str, Any]]] = {}

    for item in raw_data:
        if not isinstance(item, dict):
            continue
        if item.get("partner2Code", 0) != 0:
            continue
        if str(item.get("customsCode", "C00")) != "C00":
            continue
        if int(item.get("motCode", 0) or 0) != 0:
            continue

        cmd_raw = str(item.get("cmdCode", "")).strip()
        cmd8 = cmd_raw.ljust(8, "0") if len(cmd_raw) == 6 else cmd_raw
        if cmd8 not in HS_CORRIDOR_MAP:
            continue

        partner = int(item.get("partnerCode", -1))
        if partner not in (0, 156):
            continue

        raw_period = str(item.get("period", "")).strip()
        if not raw_period:
            continue
        period_label = raw_period if raw_period.startswith(("CY", "FY")) else f"CY{raw_period}"
        grouped.setdefault((cmd8, period_label), {})[partner] = item

    observations: list[TradeObservationSchema] = []
    for (hs8, period_label), partners in sorted(grouped.items()):
        world_row = partners.get(0)
        china_row = partners.get(156)
        if world_row is None or china_row is None:
            continue

        world_usd_raw = world_row.get("primaryValue")
        china_usd_raw = china_row.get("primaryValue")
        if world_usd_raw is None or china_usd_raw is None:
            continue

        world_usd = float(world_usd_raw)
        china_usd = float(china_usd_raw)
        if world_usd <= 0:
            continue

        rest_usd = max(0.0, round(world_usd - china_usd, 2))
        china_share = min(100.0, max(0.0, round((china_usd / world_usd) * 100.0, 1)))
        spec = HS_CORRIDOR_MAP[hs8]

        # Extract consistent physical net weight (kg); treat missing/zero or -1 unit codes as None
        def _extract_net_kg(row: dict[str, Any]) -> float | None:
            wgt = row.get("netWgt")
            if wgt is None:
                return None
            val = float(wgt)
            return round(val, 2) if val > 0 else None

        china_kg = _extract_net_kg(china_row)
        world_kg = _extract_net_kg(world_row)
        rest_kg = (
            round(max(0.0, world_kg - china_kg), 2)
            if (world_kg is not None and china_kg is not None)
            else None
        )

        # Preserve UN Comtrade classification code (H6 = HS 2022)
        cls_code = str(world_row.get("classificationCode", "H6"))
        hs_rev = "HS 2022" if cls_code == "H6" else f"HS ({cls_code})"

        base_name = spec.product_label.split("·", 1)[-1].strip()
        observations.append(
            TradeObservationSchema(
                observation_id=f"trd-live-{hs8}-{period_label.lower()}-chn",
                hs_code=hs8,
                hs_revision=hs_rev,
                commodity_name=base_name,
                period=period_label,
                origin_country="China",
                is_china=True,
                import_value_usd=round(china_usd, 2),
                import_value_inr_crore=None,
                quantity=china_kg,
                quantity_unit="kg" if china_kg is not None else "unknown",
                china_share_pct=china_share,
                yoy_growth_pct=None,
                policy_levers=list(spec.policy_levers),
                source_id=source_id,
                publication_date=retrieved_at.date(),
                retrieved_at=retrieved_at,
                is_illustrative=False,
            )
        )
        observations.append(
            TradeObservationSchema(
                observation_id=f"trd-live-{hs8}-{period_label.lower()}-row",
                hs_code=hs8,
                hs_revision=hs_rev,
                commodity_name=base_name,
                period=period_label,
                origin_country="Rest of World",
                is_china=False,
                import_value_usd=rest_usd,
                import_value_inr_crore=None,
                quantity=rest_kg,
                quantity_unit="kg" if rest_kg is not None else "unknown",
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
    client: httpx.Client | None = None,
) -> tuple[list[TradeObservationSchema], list[SourceRecordSchema], str, str | None]:
    """Fetch live UN Comtrade annual HS imports for India (reporter 699)."""
    cmd_param = ",".join(code[:6] for code in hs_codes)
    params = {
        "reporterCode": INDIA_COMTRADE_REPORTER_CODE,
        "cmdCode": cmd_param,
        "partnerCode": "0,156",
        "partner2Code": "0",
        "customsCode": "C00",
        "motCode": "0",
        "flowCode": "M",
        "period": period.replace("CY", ""),
    }

    if subscription_key and subscription_key.strip():
        url = "https://comtradeapi.un.org/data/v1/get/C/A/HS"
        headers = {"Ocp-Apim-Subscription-Key": subscription_key.strip()}
        mode = "un_comtrade_live"
        source_id = f"src-comtrade-live-cy{params['period']}"
    else:
        url = "https://comtradeapi.un.org/public/v1/preview/C/A/HS"
        headers = {}
        mode = "un_comtrade_public_preview"
        source_id = f"src-comtrade-preview-cy{params['period']}"

    payload, err = _request_comtrade_with_retry(
        url=url,
        params=params,
        headers=headers,
        timeout_seconds=get_settings().ai_request_timeout_seconds,
        client=client,
    )
    if err or payload is None:
        return [], [], "curated_snapshot", err

    raw_data = payload.get("data", [])
    if not isinstance(raw_data, list) or not raw_data:
        return [], [], "curated_snapshot", "UN Comtrade returned 0 records."

    now = datetime.now(UTC)
    content_hash = hashlib.sha256(
        json.dumps(raw_data, sort_keys=True, default=str).encode("utf-8")
    ).hexdigest()

    observations = parse_un_comtrade_payload(raw_data, source_id=source_id, retrieved_at=now)
    if not observations:
        return (
            [],
            [],
            "curated_snapshot",
            "No valid World/China pairs mapped from UN Comtrade response.",
        )

    source_record = SourceRecordSchema(
        source_id=source_id,
        canonical_url=(
            f"{url}?reporterCode={INDIA_COMTRADE_REPORTER_CODE}"
            f"&period={params['period']}&flowCode=M"
        ),
        title=f"UN Comtrade Official Annual HS Imports — India (CY{params['period']})",
        publisher="United Nations Statistics Division (UN Comtrade)",
        source_type="un_comtrade_api",
        cadence="annual",
        publication_date=now.date(),
        retrieved_at=now,
        content_hash=f"sha256:{content_hash}",
        license_notes="UN Comtrade API v1 public/developer feed; Calendar Year annual totals.",
        quality_tier="primary_official",
        limitations=(
            "Annual Calendar Year (CY) CIF USD values; INR conversion omitted until "
            "RBI reference rate is linked. Rest-of-World derived as World minus China."
        ),
    )
    return observations, [source_record], mode, None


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

    if req.use_live_comtrade:
        key_secret = settings.un_comtrade_subscription_key
        key_val = key_secret.get_secret_value() if key_secret else None
        if not key_val:
            warnings.append(
                "UN_COMTRADE_SUBSCRIPTION_KEY not set; queried unauthenticated "
                "UN Comtrade public preview API (500-row limit)."
            )
        target_period = (
            req.periods[0].replace("CY", "")
            if req.periods and req.periods[0].startswith(("20", "CY20"))
            else "2024"
        )
        live_obs, live_sources, live_mode, warn = fetch_un_comtrade_observations(
            hs_codes=req.hs_codes or list(HS_CORRIDOR_MAP.keys()),
            subscription_key=key_val,
            period=target_period,
        )
        if warn:
            warnings.append(warn)
        if live_obs:
            observations = live_obs
            used_sources = live_sources
            source_mode = live_mode

    if not observations:
        observations = build_snapshot_observations(
            periods=req.periods,
            hs_codes=req.hs_codes,
        )
        used_sources = list(SNAPSHOT_SOURCES)

    run_id = f"run-imp-{uuid4().hex[:8]}"
    emitted_findings: list[EvidenceFindingSchema] = []
    primary_source = used_sources[0]

    for obs in observations:
        if not obs.is_china or obs.china_share_pct is None or obs.china_share_pct < 50.0:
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
            key = (obs.hs_code, obs.period, obs.origin_country, obs.is_illustrative)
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
            key = (obs.hs_code, obs.period, obs.origin_country, obs.is_illustrative)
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
