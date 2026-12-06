"""Runtime Agent 1: Import Intelligence (India-China & total HS trade flow analysis)."""

import hashlib
import json
import time
from dataclasses import dataclass
from datetime import UTC, date, datetime
from uuid import uuid4

import httpx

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
        license_notes="Illustrative development snapshot; connect UN Comtrade key for live pull.",
        quality_tier="primary_official",
        limitations="Illustrative baseline figures; verify against live DGCI&S / Comtrade portal.",
    )
]

# Illustrative curated snapshot separating China from Rest of World per HS code & period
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

_INGESTED_OBSERVATIONS: dict[tuple[str, str, str], TradeObservationSchema] = {}
_EMITTED_FINDINGS: dict[str, EvidenceFindingSchema] = {}
_AGENT_RUNS: list[AgentRunRecordSchema] = []
_AGENT_AUDIT_EVENTS: list[AuditEventSchema] = []


def reset_import_agent_state() -> None:
    """Reset runtime agent ingestion store (used in tests)."""
    _INGESTED_OBSERVATIONS.clear()
    _EMITTED_FINDINGS.clear()
    _AGENT_RUNS.clear()
    _AGENT_AUDIT_EVENTS.clear()


def _build_snapshot_observations(
    periods: list[str] | None = None,
    hs_codes: list[str] | None = None,
) -> list[TradeObservationSchema]:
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


def _fetch_un_comtrade_observations(
    subscription_key: str,
    hs_codes: list[str],
) -> tuple[list[TradeObservationSchema], str | None]:
    """Query UN Comtrade API with bounded timeout and strict schema validation."""
    url = "https://comtradeapi.un.org/data/v1/get/C/A/HS"
    params = {
        "reporterCode": "356",  # India
        "cmdCode": ",".join(code[:6] for code in hs_codes),
        "partnerCode": "0,156",  # World and China
        "flowCode": "M",  # Imports
        "period": "2024",
    }
    headers = {"Ocp-Apim-Subscription-Key": subscription_key}

    try:
        with httpx.Client(timeout=get_settings().ai_request_timeout_seconds) as client:
            resp = client.get(url, params=params, headers=headers)
            resp.raise_for_status()
            payload = resp.json()
    except Exception as exc:
        return [], f"Live UN Comtrade fetch failed ({type(exc).__name__}); using curated snapshot."

    raw_data = payload.get("data", []) if isinstance(payload, dict) else []
    if not raw_data:
        return [], "UN Comtrade returned 0 records for query; using curated snapshot."

    content_hash = hashlib.sha256(json.dumps(raw_data, sort_keys=True).encode()).hexdigest()
    now = datetime.now(UTC)
    parsed: list[TradeObservationSchema] = []
    for item in raw_data:
        cmd = str(item.get("cmdCode", "")).ljust(8, "0")
        if cmd not in HS_CORRIDOR_MAP:
            continue
        partner = int(item.get("partnerCode", -1))
        if partner not in (0, 156):
            continue
        val_usd = float(item.get("primaryValue", 0.0) or 0.0)
        spec = HS_CORRIDOR_MAP[cmd]
        parsed.append(
            TradeObservationSchema(
                observation_id=f"trd-live-{cmd}-{item.get('period', '2024')}-{partner}",
                hs_code=cmd,
                hs_revision="HS 2022",
                commodity_name=spec.product_label,
                period=str(item.get("period", "2024")),
                origin_country="China" if partner == 156 else "World (Total)",
                is_china=(partner == 156),
                import_value_usd=val_usd,
                import_value_inr_crore=None,
                quantity=item.get("netWgt"),
                quantity_unit="kg" if item.get("netWgt") is not None else "unknown",
                china_share_pct=None,
                yoy_growth_pct=None,
                policy_levers=list(spec.policy_levers),
                source_id=f"src-comtrade-{content_hash[:8]}",
                publication_date=now.date(),
                retrieved_at=now,
                is_illustrative=False,
            )
        )
    if not parsed:
        return [], "No mapped HS codes matched live Comtrade response; using curated snapshot."
    return parsed, None


def run_import_intelligence_agent(
    provider: ModelProvider,
    request: ImportIntelligenceRunRequest | None = None,
) -> AgentRunRecordSchema:
    """Execute Import Intelligence ingestion, validation, and finding emission idempotently."""
    started = datetime.now(UTC)
    t0 = time.perf_counter()
    req = request or ImportIntelligenceRunRequest()
    settings = get_settings()
    warnings: list[str] = []
    source_mode: str = "curated_snapshot"

    observations: list[TradeObservationSchema] = []
    if req.use_live_comtrade:
        key = settings.un_comtrade_subscription_key
        if key is None or not key.get_secret_value().strip():
            warnings.append(
                "UN_COMTRADE_SUBSCRIPTION_KEY not set; falling back to curated snapshot."
            )
        else:
            live_obs, warn = _fetch_un_comtrade_observations(
                key.get_secret_value(),
                req.hs_codes or list(HS_CORRIDOR_MAP.keys()),
            )
            if warn:
                warnings.append(warn)
            if live_obs:
                observations = live_obs
                source_mode = "un_comtrade_live"

    if not observations:
        observations = _build_snapshot_observations(
            periods=req.periods,
            hs_codes=req.hs_codes,
        )

    for obs in observations:
        key = (obs.hs_code, obs.period, obs.origin_country)
        _INGESTED_OBSERVATIONS[key] = obs

    run_id = f"run-imp-{uuid4().hex[:8]}"
    emitted_count = 0
    for obs in observations:
        if not obs.is_china or obs.china_share_pct is None or obs.china_share_pct < 50.0:
            continue
        finding_id = f"find-imp-{obs.hs_code}-{obs.period.lower()}"
        spec = HS_CORRIDOR_MAP[obs.hs_code]
        claim_text = (
            f"China accounted for {obs.china_share_pct:.1f}% of India's {obs.hs_code} "
            f"({spec.product_label}) imports in {obs.period}."
        )
        summary_text = provider.summarise_evidence(claim_text, max_words=40)
        finding = EvidenceFindingSchema(
            finding_id=finding_id,
            agent_id=AGENT_ID,
            run_id=run_id,
            title=f"[DEMO] {obs.china_share_pct:.0f}% China import share in HS {obs.hs_code}",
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
            source_url="https://comtradeplus.un.org/TradeFlow",
            source_title=SNAPSHOT_SOURCES[0].title,
            publisher=SNAPSHOT_SOURCES[0].publisher,
            publication_date=obs.publication_date,
            retrieved_at=obs.retrieved_at,
            evidence_excerpt_or_location=f"HS {obs.hs_code} ({obs.hs_revision}), {obs.period}",
            source_quality="Illustrative curated snapshot (awaiting live DGCI&S/Comtrade key)",
            confidence_score=0.84,
            confidence_rationale="Derived deterministically from China vs. total HS import split.",
            limitations=spec.concordance_note,
            next_validation_step="Verify against live DGCI&S 8-digit monthly release.",
            status="needs_validation",
            freshness=compute_freshness_state(obs.retrieved_at, CADENCE, now=started),
            is_illustrative=obs.is_illustrative,
        )
        _EMITTED_FINDINGS[finding_id] = finding
        emitted_count += 1

    finished = datetime.now(UTC)
    duration_ms = max(1, int((time.perf_counter() - t0) * 1000))
    audit_id = f"aud-{uuid4().hex[:8]}"
    _AGENT_AUDIT_EVENTS.append(
        AuditEventSchema(
            event_id=audit_id,
            entity_type="agent_run",
            entity_id=run_id,
            action="import_intelligence_completed",
            actor=AGENT_ID,
            detail=(
                f"Ingested {len(observations)} observations ({source_mode}), "
                f"emitted {emitted_count} dependency findings."
            ),
            created_at=finished,
        )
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
        findings_emitted=emitted_count,
        warnings=warnings,
        audit_event_id=audit_id,
        is_illustrative=(source_mode != "un_comtrade_live"),
    )
    _AGENT_RUNS.append(run_record)
    return run_record


def get_trade_observations() -> list[TradeObservationSchema]:
    """Return ingested trade observations, seeding baseline snapshot if empty."""
    if not _INGESTED_OBSERVATIONS:
        for obs in _build_snapshot_observations():
            _INGESTED_OBSERVATIONS[(obs.hs_code, obs.period, obs.origin_country)] = obs
    return list(_INGESTED_OBSERVATIONS.values())


def get_agent_runs() -> list[AgentRunRecordSchema]:
    """Return recorded agent runs newest first."""
    return list(reversed(_AGENT_RUNS))


def get_emitted_trade_findings() -> list[EvidenceFindingSchema]:
    """Return structured findings emitted by the Import Intelligence agent."""
    return list(_EMITTED_FINDINGS.values())
