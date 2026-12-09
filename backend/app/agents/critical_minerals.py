"""Agent 6 — Critical Minerals & Materials Intelligence (USGS MCS Vertical Slice).

Reuses canonical entities, source registry, evidence findings, and audit history.
Keeps reserves, production, and estimates strictly separate; never converts W/XX/NA to zero.
"""

from __future__ import annotations

import re
import time
from collections import defaultdict
from datetime import UTC, date, datetime
from uuid import uuid4

from sqlalchemy.orm import Session

from app.connectors.usgs_mcs import (
    USGS_MCS_2025_ITEM_ID,
    UsgsParsedRow,
    fetch_and_parse_usgs_mcs,
)
from app.models.entities import (
    AgentRunRecordORM,
    AuditEventORM,
    EvidenceFindingORM,
    SourceRecordORM,
)
from app.schemas.domain import (
    CanonicalEntitySchema,
    EvidenceFindingSchema,
    MineralSupplyMatrixItemSchema,
    MineralSupplyMatrixResponse,
    SourceRecordSchema,
    UsgsSyncRequest,
    UsgsSyncResponse,
)
from app.services.agent_store import _upsert_canonical_entity
from app.services.source_registry import (
    ensure_registry_and_catalog_seeded,
    record_external_sync_run,
)
from app.services.trade_store import (
    _upsert_finding,
    _upsert_source,
    load_trade_observations_from_db,
)

AGENT_ID = "critical_minerals"

_WITHHELD_FLAGS = {"withheld_W", "not_applicable_XX", "not_available_NA", "zero_dash"}

MINERAL_TO_HS_CODES: dict[str, list[str]] = {
    "lithium": ["28369100", "28252000"],
    "cobalt": ["28220010"],
    "nickel": ["28254000", "75012000"],
    "natural_graphite": ["25041090", "38011000"],
    "rare_earths": ["28053000", "28469090", "85051190"],
    "copper": ["74031100", "74040012"],
    "silicon": ["28046100"],
    "aluminium": ["76011010", "76020010"],
    "silver": ["71069100"],
}


def _slugify(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", text.casefold()).strip("-")


def _is_world_row(country: str) -> bool:
    low = country.strip().casefold()
    return low.startswith("world total") or low == "world"


def _build_usgs_findings_for_row(
    row: UsgsParsedRow,
    *,
    run_id: str,
    source_id: str,
    source_url: str,
    pub_date,
    retrieved_at: datetime,
    entity_id: str,
) -> list[EvidenceFindingSchema]:
    """Emit separate idempotent findings for reserves vs production (preserving W/XX/NA)."""
    country_slug = _slugify(row.country)
    series_tag = _slugify(row.series_type)[:12].strip("-") or "series"
    findings: list[EvidenceFindingSchema] = []

    # 1. Production 2023 (official statistic or withheld/NA)
    p23 = row.prod_2023
    if p23.token_flag != "missing":
        is_withheld = p23.token_flag in _WITHHELD_FLAGS
        val_tonnes = None if is_withheld else row.prod_2023_tonnes
        claim_type = "estimate" if p23.is_estimated else "official_statistic"
        val_desc = (
            f"token '{p23.raw_repr}' ({p23.token_flag})"
            if is_withheld
            else f"{val_tonnes:,.1f} t (raw: {p23.value} {row.raw_unit})"
        )
        findings.append(
            EvidenceFindingSchema(
                finding_id=(
                    f"find-min-usgs-{row.mineral_slug}-{country_slug}-{series_tag}-prod2023"
                ),
                agent_id=AGENT_ID,
                run_id=run_id,
                title=f"USGS {row.commodity} 2023 Production — {row.country}",
                summary=(
                    f"{row.commodity} ({row.series_type}) 2023 production in "
                    f"{row.country}: {val_desc}."
                ),
                category="critical_mineral_production",
                geography=row.country,
                entity_ids=[entity_id],
                claim_type=claim_type,
                claim=(
                    f"USGS MCS 2025 reports {row.commodity} ({row.series_type}) 2023 output "
                    f"for {row.country} as {val_desc}."
                ),
                value=val_tonnes,
                unit="tonnes" if val_tonnes is not None else row.raw_unit,
                period="CY2023",
                event_date=date(2023, 12, 31),
                source_id=source_id,
                source_url=source_url,
                source_title="USGS Mineral Commodity Summaries 2025 — World Data",
                publisher="U.S. Geological Survey",
                publication_date=pub_date,
                retrieved_at=retrieved_at,
                evidence_excerpt_or_location=(
                    f"{row.source_edition} | {row.commodity} | {row.country} | "
                    f"PROD_2023={p23.raw_repr}"
                ),
                source_quality="Primary official USGS NMIC annual statistical release",
                confidence_score=0.7 if not is_withheld else 0.45,
                confidence_rationale=(
                    "Official USGS table; withheld/NA values kept NULL until cross-checked."
                ),
                limitations=f"Notes: {row.prod_notes or 'None'} | Token: {p23.token_flag}",
                conflicts=[],
                next_validation_step=(
                    "Verify country production & footnotes against USGS MCS 2025 PDF."
                ),
                status="needs_validation",
                freshness="fresh",
                is_illustrative=False,
            )
        )

    # 2. Reserves 2024 (kept strictly separate from production & geological resources)
    r24 = row.reserves_2024
    if r24.token_flag != "missing":
        is_withheld = r24.token_flag in {
            "withheld_W",
            "not_applicable_XX",
            "not_available_NA",
            "zero_dash",
        }
        val_tonnes = None if is_withheld else row.reserves_2024_tonnes
        val_desc = (
            f"token '{r24.raw_repr}' ({r24.token_flag})"
            if is_withheld
            else f"{val_tonnes:,.1f} t (raw: {r24.value} {row.raw_unit})"
        )
        findings.append(
            EvidenceFindingSchema(
                finding_id=(
                    f"find-min-usgs-{row.mineral_slug}-{country_slug}-{series_tag}-res2024"
                ),
                agent_id=AGENT_ID,
                run_id=run_id,
                title=f"USGS {row.commodity} 2024 Reserves — {row.country}",
                summary=(
                    f"{row.commodity} 2024 reserves (USGS Appendix C) in "
                    f"{row.country}: {val_desc}."
                ),
                category="critical_mineral_reserves",
                geography=row.country,
                entity_ids=[entity_id],
                claim_type="estimate" if r24.is_estimated else "official_statistic",
                claim=(
                    f"USGS MCS 2025 reports {row.commodity} 2024 reserves for {row.country} "
                    f"as {val_desc} (USGS Appendix C criteria; distinct from UNFC G3/G4)."
                ),
                value=val_tonnes,
                unit="tonnes" if val_tonnes is not None else row.raw_unit,
                period="CY2024",
                event_date=date(2024, 12, 31),
                source_id=source_id,
                source_url=source_url,
                source_title="USGS Mineral Commodity Summaries 2025 — World Data",
                publisher="U.S. Geological Survey",
                publication_date=pub_date,
                retrieved_at=retrieved_at,
                evidence_excerpt_or_location=(
                    f"{row.source_edition} | {row.commodity} | {row.country} | "
                    f"RESERVES_2024={r24.raw_repr}"
                ),
                source_quality="Primary official USGS NMIC reserve estimate (Appendix C criteria)",
                confidence_score=0.65 if not is_withheld else 0.4,
                confidence_rationale=(
                    "Reserves alone do not establish Indian feasibility or commercial supply."
                ),
                limitations=f"Notes: {row.reserve_notes or 'None'} | Token: {r24.token_flag}",
                conflicts=[],
                next_validation_step=(
                    "Review reserve basis (JORC/UNFC/USGS) before any downstream sizing."
                ),
                status="needs_validation",
                freshness="fresh",
                is_illustrative=False,
            )
        )

    return findings


def sync_usgs_mineral_intelligence(
    db: Session,
    *,
    payload: UsgsSyncRequest | None = None,
) -> UsgsSyncResponse:
    """Download/parse USGS MCS World Data CSV and persist idempotently to PostgreSQL."""
    t0 = time.perf_counter()
    started = datetime.now(UTC)
    req = payload or UsgsSyncRequest()
    ensure_registry_and_catalog_seeded(db)

    fetch_res = fetch_and_parse_usgs_mcs(
        item_id=req.item_id or USGS_MCS_2025_ITEM_ID,
        csv_text=req.csv_text,
        strategic_only=req.strategic_only,
    )

    run_id = f"run-min-usgs-{uuid4().hex[:8]}"
    warnings: list[str] = []
    if fetch_res.error:
        warnings.append(fetch_res.error)
        sync_rec = record_external_sync_run(
            db,
            source_key="src-reg-usgs-mcs",
            endpoint_or_file=fetch_res.source_url,
            access_mechanism="official_download",
            query_params={"item_id": req.item_id, "strategic_only": str(req.strategic_only)},
            content_hash="",
            records_fetched=0,
            records_upserted=0,
            warnings=warnings,
            status="failed",
            error_message=fetch_res.error,
            started_at=started,
            finished_at=datetime.now(UTC),
        )
        db.commit()
        return UsgsSyncResponse(
            sync_run_id=sync_rec.sync_run_id,
            agent_run_id=run_id,
            source_url=fetch_res.source_url,
            content_hash="",
            rows_parsed=0,
            findings_upserted=0,
            withheld_count=0,
            warnings=warnings,
            error=fetch_res.error,
        )

    source_id = "src-usgs-mcs-2025-world"
    src_schema = SourceRecordSchema(
        source_id=source_id,
        canonical_url=fetch_res.source_url,
        title="USGS Mineral Commodity Summaries 2025 — World Production, Capacity & Reserves",
        publisher="U.S. Geological Survey (National Minerals Information Center)",
        source_type="usgs_mcs_csv",
        cadence="annual",
        publication_date=fetch_res.publication_date,
        retrieved_at=fetch_res.retrieved_at,
        content_hash=fetch_res.content_hash,
        license_notes="U.S. Federal public domain data release (ScienceBase); non-illustrative.",
        quality_tier="primary_official",
        limitations=(
            "Contains W (withheld proprietary), XX (not applicable), NA, and e (estimated) tokens; "
            "USGS reserves reflect Appendix C criteria and do not equal UNFC G3/G4 resources."
        ),
        access_mechanism="official_download",
        license_classification="open_public",
        last_sync_status="completed",
    )
    _upsert_source(db, src_schema)
    db.flush()

    seen_entities: set[str] = set()
    upserted_map: dict[str, EvidenceFindingSchema] = {}
    withheld_count = 0

    for row in fetch_res.rows:
        ent_id = f"ent-mat-usgs-{row.mineral_slug}"
        if ent_id not in seen_entities:
            seen_entities.add(ent_id)
            _upsert_canonical_entity(
                db,
                CanonicalEntitySchema(
                    entity_id=ent_id,
                    entity_type="material",
                    canonical_name=row.commodity,
                    canonical_code=row.mineral_slug,
                    aliases=[f"USGS {row.commodity}", row.commodity],
                ),
            )
            db.flush()

        for tok in (row.prod_2023, row.prod_2024_est, row.reserves_2024):
            if tok.token_flag in {"withheld_W", "not_applicable_XX", "not_available_NA"}:
                withheld_count += 1

        row_findings = _build_usgs_findings_for_row(
            row,
            run_id=run_id,
            source_id=source_id,
            source_url=fetch_res.source_url,
            pub_date=fetch_res.publication_date,
            retrieved_at=fetch_res.retrieved_at,
            entity_id=ent_id,
        )
        for f in row_findings:
            upserted_map[f.finding_id] = f

    upserted_findings = list(upserted_map.values())
    for f in upserted_findings:
        _upsert_finding(db, f)
    db.flush()

    sync_rec = record_external_sync_run(
        db,
        source_key="src-reg-usgs-mcs",
        endpoint_or_file=fetch_res.source_url,
        access_mechanism="official_download",
        query_params={"item_id": req.item_id, "strategic_only": str(req.strategic_only)},
        content_hash=fetch_res.content_hash,
        records_fetched=len(fetch_res.rows),
        records_upserted=len(upserted_findings),
        warnings=warnings,
        status="completed",
        cursor_updates={"edition": "MCS2025", "total_csv_rows": fetch_res.total_csv_rows},
        started_at=started,
        finished_at=datetime.now(UTC),
    )

    duration_ms = max(1, int((time.perf_counter() - t0) * 1000))
    finished_at = datetime.now(UTC)
    audit_id = f"aud-usgs-{uuid4().hex[:12]}"
    db.add(
        AgentRunRecordORM(
            run_id=run_id,
            agent_id=AGENT_ID,
            agent_name="Agent 6: Critical Minerals & Materials Intelligence",
            charter_summary="Ingest USGS MCS 2025 global production & reserves safely.",
            status="completed",
            started_at=started,
            finished_at=finished_at,
            duration_ms=duration_ms,
            provider_used="deterministic",
            source_mode="usgs_mcs_live",
            observations_ingested=len(fetch_res.rows),
            findings_emitted=len(upserted_findings),
            warnings_json=warnings,
            audit_event_id=audit_id,
            is_illustrative=False,
        )
    )
    db.add(
        AuditEventORM(
            event_id=audit_id,
            entity_type="agent_run",
            entity_id=run_id,
            action="usgs_mcs_ingestion",
            actor="agent_6_critical_minerals",
            detail=(
                f"Ingested {len(fetch_res.rows)} USGS MCS rows into {len(upserted_findings)} "
                f"idempotent findings ({withheld_count} withheld/NA cells kept NULL); "
                f"hash={fetch_res.content_hash[:24]}."
            ),
        )
    )
    db.commit()

    return UsgsSyncResponse(
        sync_run_id=sync_rec.sync_run_id,
        agent_run_id=run_id,
        source_url=fetch_res.source_url,
        content_hash=fetch_res.content_hash,
        rows_parsed=len(fetch_res.rows),
        findings_upserted=len(upserted_findings),
        withheld_count=withheld_count,
        warnings=warnings,
        error=None,
    )


def build_critical_minerals_matrix(db: Session) -> MineralSupplyMatrixResponse:
    """Assemble per-mineral USGS production/reserves + Agent 1 HS exposure from PostgreSQL."""
    ensure_registry_and_catalog_seeded(db)
    usgs_rows = (
        db.query(EvidenceFindingORM, SourceRecordORM)
        .join(SourceRecordORM, EvidenceFindingORM.source_id == SourceRecordORM.source_id)
        .filter(EvidenceFindingORM.agent_id == AGENT_ID)
        .all()
    )
    trade_obs = load_trade_observations_from_db(db)
    live_cy24 = [
        o
        for o in trade_obs
        if not o.is_illustrative and o.period == "CY2024" and o.flow_direction == "import"
    ]

    by_slug: dict[str, list[EvidenceFindingORM]] = defaultdict(list)
    for finding, _ in usgs_rows:
        # finding_id pattern: find-min-usgs-{slug}-{country}-{metric}
        parts = finding.finding_id.split("-")
        if len(parts) >= 5 and finding.finding_id.startswith("find-min-usgs-"):
            # entity_id is ent-mat-usgs-{slug}
            slug = (
                finding.entity_ids[0].replace("ent-mat-usgs-", "")
                if finding.entity_ids
                else parts[3]
            )
            by_slug[slug].append(finding)

    items: list[MineralSupplyMatrixItemSchema] = []
    for slug in sorted(by_slug.keys()):
        rows = by_slug[slug]
        commodity_label = rows[0].title.replace("USGS ", "").split(" 202")[0].strip()

        prod_rows = [r for r in rows if r.category == "critical_mineral_production"]
        res_rows = [r for r in rows if r.category == "critical_mineral_reserves"]

        world_prod = next(
            (
                float(r.value_text)
                for r in prod_rows
                if _is_world_row(r.geography) and r.value_text is not None
            ),
            None,
        )
        world_res = next(
            (
                float(r.value_text)
                for r in res_rows
                if _is_world_row(r.geography) and r.value_text is not None
            ),
            None,
        )

        # Top producing country (excluding World & Other countries)
        country_prods: list[tuple[str, float]] = []
        for r in prod_rows:
            if _is_world_row(r.geography) or "other countries" in r.geography.casefold():
                continue
            if r.value_text is not None:
                try:
                    country_prods.append((r.geography, float(r.value_text)))
                except ValueError:
                    continue
        country_prods.sort(key=lambda x: -x[1])
        top_country = country_prods[0][0] if country_prods else None
        top_val = country_prods[0][1] if country_prods else None
        top_share = (
            round((top_val / world_prod) * 100.0, 1)
            if (top_val is not None and world_prod and world_prod > 0)
            else None
        )

        india_prod = next(
            (
                float(r.value_text)
                for r in prod_rows
                if r.geography.casefold() == "india" and r.value_text is not None
            ),
            None,
        )
        india_res = next(
            (
                float(r.value_text)
                for r in res_rows
                if r.geography.casefold() == "india" and r.value_text is not None
            ),
            None,
        )
        withheld_cnt = sum(
            1
            for r in rows
            if r.value_text is None and ("withheld_W" in r.limitations or "not_" in r.limitations)
        )
        needs_val_cnt = sum(1 for r in rows if r.status == "needs_validation")

        linked_hs = MINERAL_TO_HS_CODES.get(slug, [])
        hs_imp_usd = sum(
            (o.import_value_usd or 0.0)
            for o in live_cy24
            if o.hs_code in linked_hs and not o.origin_country.casefold().startswith("world")
        )

        items.append(
            MineralSupplyMatrixItemSchema(
                mineral_slug=slug,
                commodity_name=commodity_label,
                world_production_2023_t=world_prod,
                world_reserves_2024_t=world_res,
                top_producer_country=top_country,
                top_producer_share_pct=top_share,
                india_production_2023_t=india_prod,
                india_reserves_2024_t=india_res,
                withheld_or_na_count=withheld_cnt,
                total_findings_count=len(rows),
                needs_validation_count=needs_val_cnt,
                linked_hs_codes=linked_hs,
                india_cy2024_import_usd_m=round(hs_imp_usd / 1e6, 2) if hs_imp_usd > 0 else None,
                is_illustrative=False,
            )
        )

    return MineralSupplyMatrixResponse(
        generated_at=datetime.now(UTC),
        mineral_count=len(items),
        total_findings=sum(it.total_findings_count for it in items),
        items=items,
        methodology_notes=[
            "Production (CY2023) and Reserves (CY2024, USGS Appendix C) are stored separately.",
            "Withheld (W), XX, and NA tokens remain NULL — never zero.",
            "All imported USGS findings enter as needs_validation for human review.",
        ],
    )
