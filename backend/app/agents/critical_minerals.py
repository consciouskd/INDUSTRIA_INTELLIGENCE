"""Agent 6 — Critical Minerals & Materials Intelligence (USGS MCS Vertical Slice).

Reuses canonical entities, source registry, evidence findings, and audit history.
Keeps CY2023 production, CY2024 estimated production, reserves, and capacity separate;
groups calculations strictly by (mineral, TYPE) and preserves W/XX/NA/em-dash as NULL.
"""

from __future__ import annotations

import base64
import hashlib
import json
import re
import time
from collections import defaultdict
from datetime import UTC, date, datetime
from uuid import uuid4

from sqlalchemy.orm import Session

from app.connectors.ibm_minerals import (
    IbmExtractionBundle,
    IbmNormalizedRecord,
    extract_ibm_pdf_bytes,
    normalize_ibm_row,
    parse_ibm_csv_text,
    parse_ibm_numeric_and_unit,
    parse_ibm_xlsx_bytes,
    resolve_ibm_mineral,
)
from app.connectors.usgs_mcs import (
    USGS_MCS_2025_ITEM_ID,
    UsgsParsedRow,
    UsgsTokenResult,
    fetch_and_parse_usgs_mcs,
)
from app.models.entities import (
    AgentRunRecordORM,
    AuditEventORM,
    EvidenceFindingORM,
    ExternalSourceRegistryORM,
    ExternalSyncRunORM,
    PolicyRegulationORM,
    SourceRecordORM,
)
from app.schemas.domain import (
    AuctionBlockImportRequest,
    AuctionBlockImportResponse,
    CanonicalEntitySchema,
    EvidenceFindingSchema,
    GsiNgdrMertImportRequest,
    GsiNgdrMertImportResponse,
    IbmFindingSummaryItem,
    IbmIngestRequest,
    IbmIngestResponse,
    IbmMineralsStatusResponse,
    IbmSourceStatusItem,
    IndiaVsUsgsDossierItem,
    MaterialMarketLinkSchema,
    MineralSupplyMatrixItemSchema,
    MineralSupplyMatrixResponse,
    SourceRecordSchema,
    UsgsSyncRequest,
    UsgsSyncResponse,
)
from app.services.agent_store import _upsert_canonical_entity, _upsert_material_link
from app.services.hs_catalog import lookup_catalog_spec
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


def _series_tag(series_type: str) -> str:
    clean = _slugify(series_type)[:10].strip("-") or "series"
    digest = hashlib.sha1(series_type.strip().encode("utf-8")).hexdigest()[:6]
    return f"{clean}-{digest}"


def _is_world_row(country: str) -> bool:
    low = country.strip().casefold()
    return low.startswith("world total") or low == "world"


def _emit_usgs_metric_finding(
    *,
    row: UsgsParsedRow,
    tok: UsgsTokenResult,
    val_tonnes: float | None,
    metric_key: str,
    col_label: str,
    category: str,
    period: str,
    event_date: date,
    notes: str,
    run_id: str,
    source_id: str,
    source_url: str,
    pub_date: date,
    retrieved_at: datetime,
    entity_id: str,
    title_label: str,
    force_estimate: bool = False,
) -> EvidenceFindingSchema | None:
    """Build one idempotent EvidenceFindingSchema preserving series_type and NULL tokens."""
    if tok.token_flag == "missing":
        return None
    is_withheld = tok.token_flag in _WITHHELD_FLAGS
    final_val = None if is_withheld else val_tonnes
    is_est = force_estimate or tok.is_estimated
    claim_type = "estimate" if is_est else "official_statistic"
    val_desc = (
        f"token '{tok.raw_repr}' ({tok.token_flag})"
        if is_withheld
        else f"{final_val:,.1f} t (raw: {tok.value} {row.raw_unit})"
        if final_val is not None
        else f"{tok.value} {row.raw_unit}"
    )
    country_slug = _slugify(row.country)
    s_tag = _series_tag(row.series_type)

    return EvidenceFindingSchema(
        finding_id=f"find-min-usgs-{row.mineral_slug}-{country_slug}-{s_tag}-{metric_key}",
        agent_id=AGENT_ID,
        run_id=run_id,
        title=f"USGS {row.commodity} {title_label} — {row.country}",
        summary=f"{row.commodity} ({row.series_type}) {title_label} in {row.country}: {val_desc}.",
        category=category,
        geography=row.country,
        entity_ids=[entity_id],
        claim_type=claim_type,
        claim=(
            f"USGS MCS 2025 reports {row.commodity} ({row.series_type}) {title_label} "
            f"for {row.country} as {val_desc}."
        ),
        value=final_val,
        unit="tonnes" if final_val is not None else (row.raw_unit or "unknown"),
        period=period,
        event_date=event_date,
        source_id=source_id,
        source_url=source_url,
        source_title="USGS Mineral Commodity Summaries 2025 — World Data",
        publisher="U.S. Geological Survey",
        publication_date=pub_date,
        retrieved_at=retrieved_at,
        evidence_excerpt_or_location=(
            f"{row.source_edition} | {row.commodity} | {row.series_type} | "
            f"{row.country} | {col_label}={tok.raw_repr}"
        ),
        source_quality="Primary official USGS NMIC annual statistical release",
        confidence_score=(0.45 if is_withheld else (0.65 if is_est else 0.72)),
        confidence_rationale=(
            "Official USGS table; withheld/NA values kept NULL and estimates flagged."
        ),
        limitations=f"Notes: {notes or 'None'} | Token: {tok.token_flag} | Type: {row.series_type}",
        conflicts=[],
        next_validation_step="Verify country metric & footnotes against USGS MCS 2025 PDF.",
        status="needs_validation",
        freshness="fresh",
        is_illustrative=False,
    )


def _build_usgs_findings_for_row(
    row: UsgsParsedRow,
    *,
    run_id: str,
    source_id: str,
    source_url: str,
    pub_date: date,
    retrieved_at: datetime,
    entity_id: str,
) -> list[EvidenceFindingSchema]:
    """Emit separate findings for 2023 prod, 2024 est prod, 2024 reserves, and capacity."""
    specs = [
        (
            row.prod_2023,
            row.prod_2023_tonnes,
            "prod2023",
            "PROD_2023",
            "critical_mineral_production",
            "CY2023",
            date(2023, 12, 31),
            row.prod_notes,
            "2023 Production",
            False,
        ),
        (
            row.prod_2024_est,
            row.prod_2024_est_tonnes,
            "prod2024est",
            "PROD_EST_2024",
            "critical_mineral_production",
            "CY2024",
            date(2024, 12, 31),
            row.prod_notes,
            "2024 Estimated Production",
            True,
        ),
        (
            row.reserves_2024,
            row.reserves_2024_tonnes,
            "res2024",
            "RESERVES_2024",
            "critical_mineral_reserves",
            "CY2024",
            date(2024, 12, 31),
            row.reserve_notes,
            "2024 Reserves",
            False,
        ),
        (
            row.cap_2023,
            row.cap_2023_tonnes,
            "cap2023",
            "CAP_2023",
            "critical_mineral_capacity",
            "CY2023",
            date(2023, 12, 31),
            row.cap_notes,
            "2023 Capacity",
            False,
        ),
        (
            row.cap_2024_est,
            row.cap_2024_est_tonnes,
            "cap2024est",
            "CAP_EST_2024",
            "critical_mineral_capacity",
            "CY2024",
            date(2024, 12, 31),
            row.cap_notes,
            "2024 Estimated Capacity",
            True,
        ),
    ]
    out: list[EvidenceFindingSchema] = []
    for (
        tok,
        val_t,
        mkey,
        col_lbl,
        cat,
        per,
        ev_dt,
        notes,
        title_lbl,
        force_est,
    ) in specs:
        item = _emit_usgs_metric_finding(
            row=row,
            tok=tok,
            val_tonnes=val_t,
            metric_key=mkey,
            col_label=col_lbl,
            category=cat,
            period=per,
            event_date=ev_dt,
            notes=notes,
            run_id=run_id,
            source_id=source_id,
            source_url=source_url,
            pub_date=pub_date,
            retrieved_at=retrieved_at,
            entity_id=entity_id,
            title_label=title_lbl,
            force_estimate=force_est,
        )
        if item is not None:
            out.append(item)
    return out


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

        for tok in (
            row.prod_2023,
            row.prod_2024_est,
            row.reserves_2024,
            row.cap_2023,
            row.cap_2024_est,
        ):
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

    # Connect Agent 6 canonical USGS mineral nodes to Agent 1 canonical HS nodes
    findings_by_entity: dict[str, list[str]] = defaultdict(list)
    for f in upserted_findings:
        for eid in f.entity_ids:
            findings_by_entity[eid].append(f.finding_id)
    for from_eid in sorted(seen_entities):
        slug = from_eid.removeprefix("ent-mat-usgs-")
        hs_list = MINERAL_TO_HS_CODES.get(slug, [])
        mat_fids = findings_by_entity.get(from_eid, [])[:5]
        if not hs_list or not mat_fids:
            continue
        for hs_idx, hs_code in enumerate(hs_list, start=1):
            to_eid = f"ent-hs-{hs_code}"
            spec = lookup_catalog_spec(hs_code)
            _upsert_canonical_entity(
                db,
                CanonicalEntitySchema(
                    entity_id=to_eid,
                    entity_type="hs_code",
                    canonical_name=spec.commodity_label if spec else f"HS {hs_code}",
                    canonical_code=hs_code,
                    hs_revision="HS2022",
                    aliases=[f"HS {hs_code}", hs_code],
                ),
            )
            _upsert_material_link(
                db,
                MaterialMarketLinkSchema(
                    link_id=f"link-min-{slug}-{hs_code}",
                    corridor_id="corridor-critical-minerals",
                    from_entity_id=from_eid,
                    to_entity_id=to_eid,
                    relationship_type="imported_as",
                    stage_order=hs_idx,
                    stage_label=f"{slug} linked to Indian HS {hs_code}",
                    agent_id=AGENT_ID,
                    run_id=run_id,
                    source_id=source_id,
                    finding_ids=mat_fids,
                    claim_type="official_statistic",
                    confidence_score=0.82,
                    assumptions=[
                        "HS 8-digit correspondence mapped from curated critical mineral catalog."
                    ],
                    last_verified_at=fetch_res.retrieved_at,
                    is_illustrative=False,
                ),
            )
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
            charter_summary="Ingest USGS MCS 2025 production, estimates, capacity & reserves.",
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


def _extract_series_type(finding: EvidenceFindingORM) -> str:
    """Extract USGS TYPE cleanly from evidence_excerpt_or_location or limitations."""
    loc = finding.evidence_excerpt_or_location or ""
    parts = [p.strip() for p in loc.split("|")]
    if len(parts) >= 5:
        return parts[2]
    lim = finding.limitations or ""
    m = re.search(r"Type:\s*(.+)$", lim)
    return m.group(1).strip() if m else "Unknown series type"


def build_critical_minerals_matrix(db: Session) -> MineralSupplyMatrixResponse:
    """Group USGS metrics strictly by (mineral_slug, series_type) without mixing TYPEs."""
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

    grouped: dict[tuple[str, str], list[EvidenceFindingORM]] = defaultdict(list)
    for finding, _ in usgs_rows:
        if not finding.finding_id.startswith("find-min-usgs-"):
            continue
        slug = (
            finding.entity_ids[0].replace("ent-mat-usgs-", "")
            if finding.entity_ids
            else finding.finding_id.split("-")[3]
        )
        series_type = _extract_series_type(finding)
        grouped[(slug, series_type)].append(finding)

    items: list[MineralSupplyMatrixItemSchema] = []
    for slug, series_type in sorted(grouped.keys()):
        rows = grouped[(slug, series_type)]
        commodity_label = rows[0].title.replace("USGS ", "").split(" 202")[0].strip()

        prod23_rows = [
            r for r in rows if r.category == "critical_mineral_production" and r.period == "CY2023"
        ]
        prod24_rows = [
            r for r in rows if r.category == "critical_mineral_production" and r.period == "CY2024"
        ]
        res_rows = [r for r in rows if r.category == "critical_mineral_reserves"]
        cap23_rows = [
            r for r in rows if r.category == "critical_mineral_capacity" and r.period == "CY2023"
        ]
        cap24_rows = [
            r for r in rows if r.category == "critical_mineral_capacity" and r.period == "CY2024"
        ]

        world_prod23 = next(
            (
                float(r.value_text)
                for r in prod23_rows
                if _is_world_row(r.geography) and r.value_text is not None
            ),
            None,
        )
        world_prod24 = next(
            (
                float(r.value_text)
                for r in prod24_rows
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
        world_cap23 = next(
            (
                float(r.value_text)
                for r in cap23_rows
                if _is_world_row(r.geography) and r.value_text is not None
            ),
            None,
        )
        world_cap24 = next(
            (
                float(r.value_text)
                for r in cap24_rows
                if _is_world_row(r.geography) and r.value_text is not None
            ),
            None,
        )

        # Top producer strictly within this same (mineral, series_type)
        country_prods: list[tuple[str, float]] = []
        for r in prod23_rows:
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
            round((top_val / world_prod23) * 100.0, 1)
            if (top_val is not None and world_prod23 and world_prod23 > 0)
            else None
        )

        india_prod23 = next(
            (
                float(r.value_text)
                for r in prod23_rows
                if r.geography.casefold() == "india" and r.value_text is not None
            ),
            None,
        )
        india_prod24 = next(
            (
                float(r.value_text)
                for r in prod24_rows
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
            if r.value_text is None
            and ("withheld_W" in r.limitations or "not_" in r.limitations)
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
                series_type=series_type,
                world_production_2023_t=world_prod23,
                world_production_2024_est_t=world_prod24,
                world_reserves_2024_t=world_res,
                world_capacity_2023_t=world_cap23,
                world_capacity_2024_est_t=world_cap24,
                top_producer_country=top_country,
                top_producer_share_pct=top_share,
                india_production_2023_t=india_prod23,
                india_production_2024_est_t=india_prod24,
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
            (
                "Grouped strictly by (commodity, series_type); never mixes mine, "
                "refinery, or plant series."
            ),
            (
                "CY2023 production, CY2024 estimated production, CY2024 reserves, "
                "and capacity stay separate."
            ),
            "Withheld (W), XX, NA, and em-dash tokens remain NULL — never zero.",
        ],
    )


def _ibm_bundle_from_request(payload: IbmIngestRequest) -> IbmExtractionBundle:
    if payload.csv_text is not None:
        return parse_ibm_csv_text(
            csv_text=payload.csv_text,
            source_key=payload.source_key,
            document_title=payload.document_title,
            source_url=payload.source_url,
            publication_year=payload.publication_year,
        )
    if payload.xlsx_base64 is not None:
        raw_bytes = base64.b64decode(payload.xlsx_base64)
        return parse_ibm_xlsx_bytes(
            xlsx_bytes=raw_bytes,
            source_key=payload.source_key,
            document_title=payload.document_title,
            source_url=payload.source_url,
            publication_year=payload.publication_year,
        )
    if payload.pdf_base64 is not None:
        raw_bytes = base64.b64decode(payload.pdf_base64)
        return extract_ibm_pdf_bytes(
            pdf_bytes=raw_bytes,
            source_key=payload.source_key,
            document_title=payload.document_title,
            source_url=payload.source_url,
            publication_year=payload.publication_year,
        )
    raw_json = json.dumps([r.model_dump() for r in payload.rows], sort_keys=True)
    content_hash = f"sha256:{hashlib.sha256(raw_json.encode('utf-8')).hexdigest()}"
    records: list[IbmNormalizedRecord] = []
    rejected: list[dict[str, object]] = []
    warnings: list[str] = []
    for idx, row_in in enumerate(payload.rows, start=1):
        norm, err = normalize_ibm_row(
            row_in.model_dump(),
            default_source_key=payload.source_key,
            extraction_method="structured_json",
        )
        if err is not None:
            rejected.append(err)
            warnings.append(f"Row {idx} rejected: {err['reason']}")
        elif norm is not None:
            records.append(norm)
            warnings.extend(norm.warnings)

    status = "completed"
    if not records and rejected:
        status = "failed"
    elif rejected or any(r.manual_review_required for r in records):
        status = "partial"

    return IbmExtractionBundle(
        source_key=payload.source_key,
        document_title=payload.document_title,
        source_url=payload.source_url,
        publication_year=payload.publication_year,
        extraction_method="structured_json",
        content_hash=content_hash,
        records=records,
        warnings=list(dict.fromkeys(warnings)),
        rejected_rows=rejected,
        extraction_status=status,
    )


def ingest_ibm_mineral_document(
    db: Session,
    payload: IbmIngestRequest,
) -> IbmIngestResponse:
    """Ingest IBM IMYB or NMI records idempotently with UNFC & basis safeguards."""
    started = datetime.now(UTC)
    t0 = time.perf_counter()
    ensure_registry_and_catalog_seeded(db)

    bundle = _ibm_bundle_from_request(payload)
    reg = db.get(ExternalSourceRegistryORM, payload.source_key)
    prev_hash = (reg.cursor_state_json or {}).get("last_content_hash") if reg else None
    doc_changed = bool(prev_hash and prev_hash != bundle.content_hash)

    warnings = list(bundle.warnings)
    if doc_changed:
        warnings.append(
            f"changed_document_detected: previous={prev_hash[:18]} new={bundle.content_hash[:18]}"
        )

    short_key = "myb" if payload.source_key == "src-reg-ibm-myb" else "nmi"
    hash_frag = bundle.content_hash.replace("sha256:", "")[:12]
    source_id = f"src-ibm-{short_key}-{hash_frag}"

    pub_date = date(payload.publication_year or 2024, 12, 31)
    if payload.publication_date:
        try:
            pub_date = date.fromisoformat(payload.publication_date)
        except ValueError:
            warnings.append(
                f"Invalid publication_date '{payload.publication_date}'; used fallback {pub_date}."
            )

    if db.get(SourceRecordORM, source_id) is None:
        _upsert_source(
            db,
            SourceRecordSchema(
                source_id=source_id,
                title=f"{payload.document_title} [{payload.source_key}]",
                publisher="Indian Bureau of Mines (Ministry of Mines, Govt. of India)",
                source_type="official_report",
                source_url=payload.source_url,
                canonical_url=f"{payload.source_url}#sha256={hash_frag}",
                publication_date=pub_date,
                retrieved_at=started,
                language="en",
                content_hash=bundle.content_hash,
                license_note=(
                    "Official IBM public publication (IMPORT_BASED document_parse). "
                    "Attribution & bounded excerpt metadata preserved."
                ),
                reliability_score=0.90,
                freshness_status="fresh",
                is_illustrative=False,
            ),
        )

    findings_upserted = 0
    manual_review_count = 0
    for rec in bundle.records:
        if rec.manual_review_required:
            manual_review_count += 1
        _upsert_canonical_entity(
            db,
            CanonicalEntitySchema(
                entity_id=rec.entity_id,
                entity_type="material",
                canonical_name=rec.mineral_label,
                aliases=[rec.mineral_slug, rec.mineral_label],
                metadata={
                    "corridor": "corridor_critical_minerals",
                    "indian_ibm_tracked": True,
                },
            ),
        )

        geo_slug = _slugify(rec.geography)[:16] or "india"
        period_slug = _slugify(rec.period)[:18] or "unknown"
        unfc_slug = _slugify(rec.unfc_code or "nounfc")
        basis_slug = _slugify(rec.material_basis)[:12]
        finding_id = (
            f"find-ibm-{short_key}-{rec.mineral_slug}-{_slugify(rec.stage)[:14]}-"
            f"{geo_slug}-{period_slug}-{unfc_slug}-{basis_slug}"
        )[:118]

        val_text = (
            str(rec.normalized_value_tonnes)
            if rec.normalized_value_tonnes is not None
            else (rec.raw_value_text if rec.raw_value_text and not rec.warnings else None)
        )
        # Ensure suppressed/missing never masquerade as "0"
        if rec.normalized_value_tonnes is None and rec.raw_value_text.casefold() in {
            "",
            "w",
            "withheld",
            "xx",
            "na",
            "n.a.",
            "n/a",
            "suppressed",
            "-",
            "--",
            "—",
        }:
            val_text = None

        unfc_label = rec.unfc_code or "/".join(
            x for x in (rec.unfc_e, rec.unfc_f, rec.unfc_g) if x
        )
        loc_parts = [
            f"doc='{payload.document_title}'",
            f"pub_year={payload.publication_year}",
            f"page={rec.page_number if rec.page_number is not None else 'n/a'}",
            f"table='{rec.table_identifier or 'n/a'}'",
            f"method={rec.extraction_method}",
            f"raw_period='{rec.raw_period}'",
            f"basis={rec.material_basis}",
            f"raw_value='{rec.raw_value_text}'",
            f"raw_unit='{rec.raw_unit or 'n/a'}'",
        ]
        if unfc_label:
            loc_parts.append(f"unfc='{unfc_label}'")

        lim_parts = [
            f"stage={rec.stage}",
            f"period_type={rec.period_type}",
            f"basis={rec.material_basis}",
            "Keep Indian FY separate from USGS CY; keep ore_tonnes separate from contained_metal.",
        ]
        if rec.warnings:
            lim_parts.extend(rec.warnings)

        conf = 0.55 if rec.manual_review_required else 0.85
        source_title = f"{payload.document_title} [{payload.source_key}]"
        publisher = "Indian Bureau of Mines (Ministry of Mines, Govt. of India)"
        _upsert_finding(
            db,
            EvidenceFindingSchema(
                finding_id=finding_id,
                agent_id=AGENT_ID,
                run_id=f"ibm-{hash_frag}",
                opportunity_id=None,
                title=(
                    f"IBM {short_key.upper()}: {rec.mineral_label} {rec.stage} "
                    f"({rec.geography}, {rec.period})"
                ),
                summary=(
                    f"Indian {rec.stage.replace('_', ' ')} for {rec.mineral_label} in "
                    f"{rec.geography} ({rec.period}, basis={rec.material_basis})."
                ),
                category=rec.category,
                geography=rec.geography,
                entity_ids=[rec.entity_id],
                claim_type=rec.claim_type,  # type: ignore[arg-type]
                claim=(
                    f"{rec.mineral_label} {rec.stage} in {rec.geography} ({rec.period}): "
                    f"raw='{rec.raw_value_text or 'NULL'}' {rec.raw_unit or ''}"
                ).strip(),
                value_text=val_text,
                unit=rec.normalized_unit or rec.raw_unit,
                period=rec.period,
                event_date=rec.as_on_date,
                source_id=source_id,
                source_url=payload.source_url,
                source_title=source_title,
                publisher=publisher,
                retrieved_at=started,
                evidence_excerpt_or_location="; ".join(loc_parts),
                source_quality="Official IBM publication (IMPORT_BASED; human validation required)",
                confidence_score=conf,
                confidence_rationale=(
                    "Flagged for manual review due to extraction/UNFC/period warning."
                    if rec.manual_review_required
                    else "Extracted from IBM document with UNFC & basis metadata; awaits review."
                ),
                limitations=" | ".join(lim_parts),
                conflicts=[],
                next_validation_step=(
                    "Verify UNFC code, raw table value, and basis against original IBM PDF page "
                    "via /api/v1/findings/{finding_id}/review."
                ),
                status="needs_validation",
                is_illustrative=False,
            ),
        )
        findings_upserted += 1

    sync_status = "completed"
    if bundle.extraction_status in {"failed", "manual_review_required"} and findings_upserted == 0:
        sync_status = "failed"
    elif bundle.extraction_status == "partial" or bundle.rejected_rows or manual_review_count > 0:
        sync_status = "partial"

    sync_run = record_external_sync_run(
        db,
        source_key=payload.source_key,
        endpoint_or_file=payload.document_title,
        access_mechanism="document_parse",
        query_params={
            "source_key": payload.source_key,
            "extraction_method": bundle.extraction_method,
            "publication_year": str(payload.publication_year or ""),
        },
        content_hash=bundle.content_hash,
        records_fetched=len(bundle.records) + len(bundle.rejected_rows),
        records_upserted=findings_upserted,
        warnings=warnings,
        status=sync_status,
        error_message=(
            "; ".join(r.get("reason", "extraction_failed") for r in bundle.rejected_rows[:3])
            if sync_status == "failed"
            else None
        ),
        cursor_updates={
            "last_content_hash": bundle.content_hash,
            "last_document_title": payload.document_title,
        },
        started_at=started,
        finished_at=datetime.now(UTC),
    )

    agent_run_id = f"run-ibm-{uuid4().hex[:8]}"
    audit_id = f"audit-ibm-{uuid4().hex[:8]}"
    finished = datetime.now(UTC)
    db.add(
        AgentRunRecordORM(
            run_id=agent_run_id,
            agent_id=AGENT_ID,
            agent_name="Agent 6: Critical Minerals & Materials Intelligence (IBM 6.2A)",
            charter_summary="Controlled IBM IMYB/NMI ingestion with UNFC & basis safeguards.",
            status="completed" if findings_upserted > 0 else "failed",
            started_at=started,
            finished_at=finished,
            duration_ms=max(1, int((time.perf_counter() - t0) * 1000)),
            provider_used="deterministic_ibm_parser",
            source_mode="ibm_document_import",
            observations_ingested=len(bundle.records),
            findings_emitted=findings_upserted,
            warnings_json=warnings,
            audit_event_id=audit_id,
            is_illustrative=False,
        )
    )
    db.add(
        AuditEventORM(
            event_id=audit_id,
            entity_type="agent_run",
            entity_id=agent_run_id,
            action="ibm_mineral_ingestion",
            actor="agent_6_ibm_importer",
            detail=(
                f"IBM {short_key.upper()} import ({bundle.extraction_method}): "
                f"source_id={source_id}, upserted={findings_upserted}, "
                f"rejected={len(bundle.rejected_rows)}, manual_review={manual_review_count}, "
                f"doc_changed={doc_changed}"
            ),
            created_at=finished,
        )
    )
    db.commit()

    return IbmIngestResponse(
        sync_run_id=sync_run.sync_run_id,
        agent_run_id=agent_run_id,
        source_key=payload.source_key,
        source_id=source_id,
        extraction_method=bundle.extraction_method,
        extraction_status=bundle.extraction_status,  # type: ignore[arg-type]
        content_hash=bundle.content_hash,
        document_changed=doc_changed,
        rows_extracted=len(bundle.records),
        rows_rejected=len(bundle.rejected_rows),
        findings_upserted=findings_upserted,
        manual_review_count=manual_review_count,
        warnings=warnings,
        rejected_reasons=[str(r.get("reason", "")) for r in bundle.rejected_rows],
        is_illustrative=False,
    )


def build_ibm_minerals_status(db: Session) -> IbmMineralsStatusResponse:
    """Return Agent 6.2A IBM IMYB & NMI source status, validation counts, and Indian findings."""
    ensure_registry_and_catalog_seeded(db)
    ibm_keys = ["src-reg-ibm-myb", "src-reg-ibm-nmi"]
    regs = (
        db.query(ExternalSourceRegistryORM)
        .filter(ExternalSourceRegistryORM.source_key.in_(ibm_keys))
        .all()
    )
    runs = (
        db.query(ExternalSyncRunORM)
        .filter(ExternalSyncRunORM.source_key.in_(ibm_keys))
        .order_by(ExternalSyncRunORM.started_at.desc())
        .all()
    )
    ibm_findings = (
        db.query(EvidenceFindingORM)
        .filter(EvidenceFindingORM.finding_id.like("find-ibm-%"))
        .order_by(EvidenceFindingORM.finding_id.asc())
        .all()
    )

    source_items: list[IbmSourceStatusItem] = []
    for reg in sorted(regs, key=lambda r: r.source_key):
        short_prefix = "find-ibm-myb-" if reg.source_key == "src-reg-ibm-myb" else "find-ibm-nmi-"
        scoped = [f for f in ibm_findings if f.finding_id.startswith(short_prefix)]
        periods = sorted({f.period for f in scoped if f.period})
        key_runs = [r for r in runs if r.source_key == reg.source_key]
        latest_warnings = key_runs[0].warnings_json if key_runs else []

        # IMPORT_BASED unless explicitly elevated; document_parse never auto-claims LIVE_VERIFIED
        src_status = "FAILED" if reg.last_sync_status == "failed" else "IMPORT_BASED"
        source_items.append(
            IbmSourceStatusItem(
                source_key=reg.source_key,
                display_name=reg.display_name,
                source_status=src_status,  # type: ignore[arg-type]
                last_sync_at=reg.last_sync_at,
                last_sync_status=reg.last_sync_status,
                reporting_periods=periods,
                imported_records_count=len(scoped),
                needs_validation_count=sum(1 for f in scoped if f.status == "needs_validation"),
                validated_count=sum(1 for f in scoped if f.status == "validated"),
                extraction_warnings=list(latest_warnings or []),
            )
        )

    finding_items = [
        IbmFindingSummaryItem(
            finding_id=f.finding_id,
            source_key=(
                "src-reg-ibm-myb"
                if f.finding_id.startswith("find-ibm-myb-")
                else "src-reg-ibm-nmi"
            ),
            mineral_slug=(
                f.entity_ids[0].replace("ent-mat-usgs-", "") if f.entity_ids else "unknown"
            ),
            mineral_label=(
                f.title.split(":")[1].strip().split(" ")[0] if ":" in f.title else f.title
            ),
            stage_category=f.category,
            claim_type=f.claim_type,
            geography=f.geography,
            period=f.period or "unknown",
            value_text=f.value_text,
            unit=f.unit,
            status=f.status,
            evidence_excerpt_or_location=f.evidence_excerpt_or_location,
            limitations=f.limitations,
            is_illustrative=f.is_illustrative,
        )
        for f in ibm_findings
    ]

    ncmm_policies_count = (
        db.query(PolicyRegulationORM)
        .filter(PolicyRegulationORM.authority == "MINISTRY_OF_MINES")
        .count()
    )
    auction_blocks_count = (
        db.query(EvidenceFindingORM)
        .filter(EvidenceFindingORM.finding_id.like("find-ncmm-auction-%"))
        .count()
    )
    kabil_disclosures_count = (
        db.query(EvidenceFindingORM)
        .filter(EvidenceFindingORM.category == "kabil_overseas_mineral_disclosure")
        .count()
    )
    gsi_ngdr_reports_count = (
        db.query(EvidenceFindingORM)
        .filter(EvidenceFindingORM.finding_id.like("find-gsi-ngdr-%"))
        .count()
    )

    usgs_matrix = build_critical_minerals_matrix(db)
    usgs_by_slug: dict[str, list[MineralSupplyMatrixItemSchema]] = defaultdict(list)
    for m_item in usgs_matrix.items:
        usgs_by_slug[m_item.mineral_slug].append(m_item)

    all_indian_findings = (
        db.query(EvidenceFindingORM)
        .filter(
            (EvidenceFindingORM.finding_id.like("find-ibm-%"))
            | (EvidenceFindingORM.finding_id.like("find-ncmm-auction-%"))
            | (EvidenceFindingORM.finding_id.like("find-gsi-ngdr-%"))
            | (EvidenceFindingORM.category == "kabil_overseas_mineral_disclosure")
        )
        .all()
    )
    strategic_minerals: tuple[tuple[str, str], ...] = (
        ("lithium", "Lithium"),
        ("cobalt", "Cobalt"),
        ("nickel", "Nickel"),
        ("natural-graphite", "Natural Graphite"),
        ("rare-earths", "Rare Earths"),
        ("copper", "Copper"),
        ("aluminum", "Aluminum / Bauxite"),
        ("silicon", "Silicon / Quartz"),
        ("silver", "Silver"),
        ("tungsten", "Tungsten"),
        ("vanadium", "Vanadium"),
        ("manganese", "Manganese"),
    )
    dossier_items: list[IndiaVsUsgsDossierItem] = []
    for slug, label in strategic_minerals:
        ent_id = f"ent-mat-usgs-{slug}"
        usgs_rows = usgs_by_slug.get(slug, [])
        # Keep primary Mine/Smelter production without summing distinct TYPE series
        primary_usgs = next(
            (r for r in usgs_rows if "mine" in r.series_type.casefold()),
            usgs_rows[0] if usgs_rows else None,
        )
        scoped_ind = [f for f in all_indian_findings if ent_id in (f.entity_ids or [])]
        reserves_cnt = sum(1 for f in scoped_ind if f.category == "indian_mineral_reserve")
        resources_cnt = sum(1 for f in scoped_ind if f.category == "indian_mineral_resource")
        prod_cnt = sum(1 for f in scoped_ind if f.category == "indian_mine_production")
        gov_cnt = sum(
            1
            for f in scoped_ind
            if f.finding_id.startswith("find-ncmm-auction-")
            or f.category == "kabil_overseas_mineral_disclosure"
        )
        dossier_items.append(
            IndiaVsUsgsDossierItem(
                mineral_slug=slug,
                mineral_label=label,
                usgs_series_count=len(usgs_rows),
                usgs_india_prod_2023_t=(
                    primary_usgs.india_production_2023_t if primary_usgs else None
                ),
                usgs_india_reserves_2024_t=(
                    primary_usgs.india_reserves_2024_t if primary_usgs else None
                ),
                indian_reserve_findings_count=reserves_cnt,
                indian_resource_findings_count=resources_cnt,
                indian_production_findings_count=prod_cnt,
                auction_and_kabil_count=gov_cnt,
                basis_note=(
                    "USGS CY contained-metal vs. Indian FY/UNFC ore_tonnes; never summed."
                ),
            )
        )

    return IbmMineralsStatusResponse(
        generated_at=datetime.now(UTC),
        sources=source_items,
        total_ibm_findings=len(ibm_findings),
        needs_validation_count=sum(1 for f in ibm_findings if f.status == "needs_validation"),
        validated_count=sum(1 for f in ibm_findings if f.status == "validated"),
        findings=finding_items,
        ncmm_policies_count=ncmm_policies_count,
        auction_blocks_count=auction_blocks_count,
        kabil_disclosures_count=kabil_disclosures_count,
        gsi_ngdr_reports_count=gsi_ngdr_reports_count,
        india_vs_usgs_dossier=dossier_items,
        methodology_notes=[
            "IBM IMYB & NMI remain IMPORT_BASED (document_parse); never conflated with LIVE APIs.",
            "Indian FY (Apr-Mar) and NMI as-on dates stay separate from USGS CY series.",
            "UNFC 111/121/122 Reserves stay separate from 211-334 Remaining Resources.",
            (
                "ore_tonnes and contained_metal_tonnes never combine without "
                "validated grade conversion."
            ),
            "Composite Licence (CL) & GSI/NGDR MERT blocks stay gated as resources only.",
        ],
    )


def ingest_ncmm_auction_block(
    db: Session,
    payload: AuctionBlockImportRequest,
) -> AuctionBlockImportResponse:
    """Ingest critical mineral auction block status (CL vs ML, G2-G4) at needs_validation."""
    started = datetime.now(UTC)
    ensure_registry_and_catalog_seeded(db)

    resolved = resolve_ibm_mineral(payload.mineral)
    if resolved is None:
        raise ValueError(
            f"ambiguous_mineral_mapping: '{payload.mineral}' is not a mapped strategic mineral."
        )
    mineral_slug, mineral_label, entity_id = resolved

    _upsert_canonical_entity(
        db,
        CanonicalEntitySchema(
            entity_id=entity_id,
            entity_type="material",
            canonical_name=mineral_label,
            aliases=[mineral_slug, mineral_label],
            metadata={"corridor": "corridor_critical_minerals", "auction_tracked": True},
        ),
    )

    warnings: list[str] = []
    if payload.licence_type == "CL":
        stage_cat = "indian_mineral_resource"
        warnings.append(
            f"Composite Licence (CL, {payload.exploration_stage}) is exploration-stage only; "
            "never treat as Mining Lease (ML) reserve or operating production."
        )
    else:
        stage_cat = (
            "indian_mineral_resource"
            if payload.exploration_stage in {"G3", "G4"}
            else "indian_mineral_auction_block"
        )
        if payload.exploration_stage in {"G3", "G4"}:
            warnings.append(
                f"Mining Lease notice carries {payload.exploration_stage} stage; requires UNFC "
                "E1+F1 verification before reserve classification."
            )

    raw_sig = (
        f"{payload.mineral}|{payload.block_name}|{payload.state}|"
        f"{payload.tranche}|{payload.licence_type}|{payload.exploration_stage}|"
        f"{payload.auction_status}"
    )
    digest = hashlib.sha256(raw_sig.encode("utf-8")).hexdigest()
    content_hash = f"sha256:{digest}"
    source_id = f"src-ncmm-auction-{digest[:12]}"
    finding_id = (
        f"find-ncmm-auction-{mineral_slug}-{_slugify(payload.block_name)[:20]}-"
        f"{_slugify(payload.tranche)[:10]}"
    )[:118]
    pub_date = payload.publication_date or started.date()

    if db.get(SourceRecordORM, source_id) is None:
        _upsert_source(
            db,
            SourceRecordSchema(
                source_id=source_id,
                title=f"Ministry of Mines Auction ({payload.tranche}): {payload.block_name}",
                publisher="Ministry of Mines, Govt. of India (NCMM / e-Auction)",
                source_type="official_report",
                source_url=payload.source_url,
                canonical_url=f"{payload.source_url}#auction={digest[:12]}",
                publication_date=pub_date,
                retrieved_at=started,
                language="en",
                content_hash=content_hash,
                license_note=(
                    "Official Ministry of Mines auction notice (IMPORT_BASED document_parse)."
                ),
                reliability_score=0.88,
                freshness_status="fresh",
                is_illustrative=False,
            ),
        )

    bidder_note = (
        f"; preferred_bidder='{payload.preferred_bidder}'"
        if payload.preferred_bidder
        else ""
    )
    _upsert_finding(
        db,
        EvidenceFindingSchema(
            finding_id=finding_id,
            agent_id=AGENT_ID,
            run_id=f"run-ncmm-{digest[:8]}",
            opportunity_id=None,
            title=(
                f"Mines Auction ({payload.tranche}): {payload.block_name} "
                f"[{payload.licence_type} · {payload.exploration_stage}]"
            ),
            summary=(
                f"{mineral_label} block '{payload.block_name}' in {payload.state}: "
                f"licence={payload.licence_type}, stage={payload.exploration_stage}, "
                f"status={payload.auction_status}{bidder_note}."
            ),
            category=stage_cat,
            geography=f"India - {payload.state}",
            entity_ids=[entity_id],
            claim_type="official_statistic",
            claim=(
                f"{payload.tranche} {payload.licence_type} ({payload.exploration_stage}) "
                f"auction status={payload.auction_status} for {mineral_label}"
            ),
            value_text=None,
            unit=f"{payload.licence_type}_{payload.exploration_stage}",
            period=payload.tranche,
            event_date=pub_date,
            source_id=source_id,
            source_url=payload.source_url,
            source_title=f"Ministry of Mines Auction ({payload.tranche}): {payload.block_name}",
            publisher="Ministry of Mines, Govt. of India",
            retrieved_at=started,
            evidence_excerpt_or_location=(
                f"tranche='{payload.tranche}'; block='{payload.block_name}'; "
                f"licence={payload.licence_type}; stage={payload.exploration_stage}; "
                f"status={payload.auction_status}{bidder_note}"
            ),
            source_quality="Official Ministry of Mines auction record (awaiting validation)",
            confidence_score=0.75 if payload.licence_type == "CL" else 0.82,
            confidence_rationale=(
                "Traceable Ministry of Mines tranche record; CL blocks gated as exploration-only."
            ),
            limitations=" | ".join(
                warnings
                or [
                    "Auction award/notification does not equal active mine production or "
                    "commissioned refining capacity."
                ]
            ),
            conflicts=[],
            next_validation_step=(
                "Confirm block licence grant, EC/FC clearances & UNFC dossier via finding review."
            ),
            status="needs_validation",
            is_illustrative=False,
        ),
    )

    sync_run = record_external_sync_run(
        db,
        source_key="src-reg-minmines-ncmm",
        endpoint_or_file=payload.source_url,
        access_mechanism="document_parse",
        query_params={
            "tranche": payload.tranche,
            "licence_type": payload.licence_type,
            "exploration_stage": payload.exploration_stage,
        },
        content_hash=content_hash,
        records_fetched=1,
        records_upserted=1,
        warnings=warnings,
        status="completed",
        started_at=started,
        finished_at=datetime.now(UTC),
    )

    db.add(
        AuditEventORM(
            event_id=f"aud-ncmm-{uuid4().hex[:8]}",
            entity_type="finding",
            entity_id=finding_id,
            action="ncmm_auction_block_ingested",
            actor="agent_6_ncmm_governance",
            detail=(
                f"Ingested {payload.tranche} block '{payload.block_name}' "
                f"({payload.licence_type}/{payload.exploration_stage}, "
                f"status={payload.auction_status})."
            ),
            created_at=datetime.now(UTC),
        )
    )
    db.commit()

    return AuctionBlockImportResponse(
        sync_run_id=sync_run.sync_run_id,
        source_id=source_id,
        finding_id=finding_id,
        mineral_slug=mineral_slug,
        licence_type=payload.licence_type,
        exploration_stage=payload.exploration_stage,
        stage_category=stage_cat,
        status="needs_validation",
        content_hash=content_hash,
        warnings=warnings,
        is_illustrative=False,
    )


def ingest_gsi_ngdr_mert(
    db: Session,
    payload: GsiNgdrMertImportRequest,
) -> GsiNgdrMertImportResponse:
    """Manual import of user-downloaded GSI/NGDR MERT exploration summary (no auth bypass)."""
    started = datetime.now(UTC)
    ensure_registry_and_catalog_seeded(db)

    resolved = resolve_ibm_mineral(payload.mineral)
    if resolved is None:
        raise ValueError(
            f"ambiguous_mineral_mapping: '{payload.mineral}' is not a mapped strategic mineral."
        )
    mineral_slug, mineral_label, entity_id = resolved

    _upsert_canonical_entity(
        db,
        CanonicalEntitySchema(
            entity_id=entity_id,
            entity_type="material",
            canonical_name=mineral_label,
            aliases=[mineral_slug, mineral_label],
            metadata={"corridor": "corridor_critical_minerals", "gsi_ngdr_tracked": True},
        ),
    )

    cluster_entity_id: str | None = None
    if payload.district or (payload.latitude is not None and payload.longitude is not None):
        cluster_entity_id = (
            f"ent-cluster-ind-{_slugify(payload.state)[:12]}-"
            f"{_slugify(payload.block_or_deposit_name)[:20]}"
        )
        _upsert_canonical_entity(
            db,
            CanonicalEntitySchema(
                entity_id=cluster_entity_id,
                entity_type="facility_cluster",
                canonical_name=f"{payload.block_or_deposit_name} ({payload.state})",
                aliases=[payload.block_or_deposit_name],
                metadata={
                    "state": payload.state,
                    "district": payload.district,
                    "latitude": payload.latitude,
                    "longitude": payload.longitude,
                    "exploration_stage": payload.exploration_stage,
                },
            ),
        )

    warnings: list[str] = [
        f"GSI/NGDR MERT {payload.exploration_stage} exploration resource is NOT an "
        "economically recoverable Reserve (requires UNFC E1+F1 feasibility & Mining Lease)."
    ]
    if payload.unfc_code and payload.unfc_code.strip() in {"111", "121", "122"}:
        warnings.append(
            f"UNFC code '{payload.unfc_code}' is a Reserve code but NGDR MERT import stays "
            "gated as indian_mineral_resource until IBM/NMI verification."
        )

    parsed_tonnage = parse_ibm_numeric_and_unit(
        raw_value=payload.tonnage_value,
        raw_unit=payload.tonnage_unit,
        material_basis=payload.material_basis,
    )
    if parsed_tonnage.warning:
        warnings.append(parsed_tonnage.warning)

    raw_sig = (
        f"{payload.mineral}|{payload.block_or_deposit_name}|{payload.state}|"
        f"{payload.exploration_stage}|{payload.report_reference}"
    )
    digest = hashlib.sha256(raw_sig.encode("utf-8")).hexdigest()
    content_hash = f"sha256:{digest}"
    source_id = f"src-gsi-ngdr-{digest[:12]}"
    finding_id = (
        f"find-gsi-ngdr-{mineral_slug}-{_slugify(payload.block_or_deposit_name)[:20]}-"
        f"{payload.exploration_stage.lower()}"
    )[:118]
    pub_date = payload.publication_date or started.date()

    if db.get(SourceRecordORM, source_id) is None:
        _upsert_source(
            db,
            SourceRecordSchema(
                source_id=source_id,
                title=(
                    f"GSI/NGDR MERT ({payload.report_reference}): "
                    f"{payload.block_or_deposit_name}"
                ),
                publisher="Geological Survey of India (NGDR / MERT)",
                source_type="official_report",
                source_url=payload.source_url,
                canonical_url=f"{payload.source_url}#mert={digest[:12]}",
                publication_date=pub_date,
                retrieved_at=started,
                language="en",
                content_hash=content_hash,
                license_note=(
                    "User-downloaded GSI NGDR MERT report (manual_import; no portal scraping)."
                ),
                reliability_score=0.84,
                freshness_status="fresh",
                is_illustrative=False,
            ),
        )

    entity_ids = [entity_id] + ([cluster_entity_id] if cluster_entity_id else [])
    val_text = (
        str(parsed_tonnage.normalized_value_tonnes)
        if parsed_tonnage.normalized_value_tonnes is not None
        else None
    )
    grade_note = f"; assay='{payload.assay_grade_text}'" if payload.assay_grade_text else ""
    _upsert_finding(
        db,
        EvidenceFindingSchema(
            finding_id=finding_id,
            agent_id=AGENT_ID,
            run_id=f"run-ngdr-{digest[:8]}",
            opportunity_id=None,
            title=(
                f"GSI NGDR ({payload.exploration_stage}): {payload.block_or_deposit_name} "
                f"[{mineral_label}]"
            ),
            summary=(
                f"MERT report '{payload.report_reference}' in {payload.state}"
                f"{f' ({payload.district})' if payload.district else ''}: "
                f"stage={payload.exploration_stage}, basis={payload.material_basis}{grade_note}."
            ),
            category="indian_mineral_resource",
            geography=f"India - {payload.state}",
            entity_ids=entity_ids,
            claim_type="official_statistic",
            claim=(
                f"GSI NGDR {payload.exploration_stage} resource at "
                f"{payload.block_or_deposit_name}: raw='{parsed_tonnage.raw_value_text or 'NULL'}' "
                f"{payload.tonnage_unit or ''}{grade_note}"
            ).strip(),
            value_text=val_text,
            unit=parsed_tonnage.normalized_unit or payload.tonnage_unit,
            period=str(pub_date),
            event_date=pub_date,
            source_id=source_id,
            source_url=payload.source_url,
            source_title=(
                f"GSI/NGDR MERT ({payload.report_reference}): {payload.block_or_deposit_name}"
            ),
            publisher="Geological Survey of India (NGDR / MERT)",
            retrieved_at=started,
            evidence_excerpt_or_location=(
                f"report='{payload.report_reference}'; stage={payload.exploration_stage}; "
                f"unfc='{payload.unfc_code or 'n/a'}'; basis={payload.material_basis}{grade_note}"
            ),
            source_quality="Official GSI/NGDR MERT exploration report (manual_import)",
            confidence_score=0.78,
            confidence_rationale=(
                "Traceable GSI/NGDR MERT reference; strictly separated from Reserves."
            ),
            limitations=" | ".join(warnings),
            conflicts=[],
            next_validation_step=(
                "Verify MERT PDF assay tables & UNFC G-axis classification via finding review."
            ),
            status="needs_validation",
            is_illustrative=False,
        ),
    )

    sync_run = record_external_sync_run(
        db,
        source_key="src-reg-gsi-ngdr",
        endpoint_or_file=payload.report_reference,
        access_mechanism="manual_import",
        query_params={
            "exploration_stage": payload.exploration_stage,
            "state": payload.state,
            "mineral": mineral_slug,
        },
        content_hash=content_hash,
        records_fetched=1,
        records_upserted=1,
        warnings=warnings,
        status="completed",
        started_at=started,
        finished_at=datetime.now(UTC),
    )

    db.add(
        AuditEventORM(
            event_id=f"aud-ngdr-{uuid4().hex[:8]}",
            entity_type="finding",
            entity_id=finding_id,
            action="gsi_ngdr_mert_imported",
            actor="agent_6_ngdr_manual_import",
            detail=(
                f"Manual MERT import '{payload.report_reference}' for "
                f"{payload.block_or_deposit_name} ({payload.exploration_stage})."
            ),
            created_at=datetime.now(UTC),
        )
    )
    db.commit()

    return GsiNgdrMertImportResponse(
        sync_run_id=sync_run.sync_run_id,
        source_id=source_id,
        finding_id=finding_id,
        cluster_entity_id=cluster_entity_id,
        mineral_slug=mineral_slug,
        exploration_stage=payload.exploration_stage,
        stage_category="indian_mineral_resource",
        normalized_tonnes=parsed_tonnage.normalized_value_tonnes,
        normalized_unit=parsed_tonnage.normalized_unit,
        status="needs_validation",
        content_hash=content_hash,
        warnings=warnings,
        is_illustrative=False,
    )
