"""Orchestrated incremental Research (OpenAlex) and Patent (EPO/USPTO) sync service."""

from __future__ import annotations

from datetime import UTC, datetime
from uuid import uuid4

import httpx
from sqlalchemy.orm import Session

from app.connectors.literature_scout import normalize_doi_url, scout_openalex_works
from app.connectors.patent_and_filings import (
    scout_epo_ops_patents,
    scout_patentsview_patents,
)
from app.core.config import get_settings
from app.models.entities import (
    AuditEventORM,
    ExternalSourceRegistryORM,
    SourceRecordORM,
)
from app.schemas.domain import ResearchSyncRequest, ResearchSyncResponse
from app.services.source_registry import (
    ensure_registry_and_catalog_seeded,
    record_external_sync_run,
)
from app.services.trade_store import _upsert_finding, _upsert_source


def sync_research_and_patents(
    db: Session,
    payload: ResearchSyncRequest,
    client: httpx.Client | None = None,
) -> ResearchSyncResponse:
    """Run incremental OpenAlex literature sync + optional Patent API checks cleanly."""
    ensure_registry_and_catalog_seeded(db)
    started = datetime.now(UTC)
    run_id = f"run-res-sync-{uuid4().hex[:8]}"
    settings = get_settings()

    oa_reg = db.get(ExternalSourceRegistryORM, "src-reg-openalex")
    saved_watermark = (
        str((oa_reg.cursor_state_json or {}).get("last_updated_date") or "") or None
        if oa_reg is not None
        else None
    )
    from_updated = payload.from_updated_date or saved_watermark

    existing_urls = [row[0] for row in db.query(SourceRecordORM.canonical_url).all()]
    existing_dois = {normalize_doi_url(u) for u in existing_urls if "doi.org" in u.lower()}

    oa_key = (
        settings.openalex_api_key.get_secret_value()
        if settings.openalex_api_key
        else None
    )
    oa_res = scout_openalex_works(
        query=payload.query,
        agent_id="global_tech_scout",
        run_id=run_id,
        entity_ids=list(payload.entity_ids),
        category=payload.category,
        per_page=payload.per_page,
        timeout_seconds=min(settings.ai_request_timeout_seconds, 20),
        api_key=oa_key,
        from_updated_date=from_updated,
        max_pages=payload.max_pages,
        existing_dois=existing_dois,
        client=client,
    )

    warnings = list(oa_res.warnings)
    all_sources = list(oa_res.sources)
    all_findings = list(oa_res.findings)

    if payload.include_epo_ops:
        epo_res = scout_epo_ops_patents(
            cql_query=payload.epo_cql_query or f'txt="{payload.query}"',
            consumer_key=(
                settings.epo_ops_key.get_secret_value() if settings.epo_ops_key else None
            ),
            consumer_secret=(
                settings.epo_ops_secret.get_secret_value() if settings.epo_ops_secret else None
            ),
            run_id=run_id,
            entity_ids=list(payload.entity_ids),
            max_results=payload.per_page,
            client=client,
        )
        warnings.extend(epo_res.warnings)
        all_sources.extend(epo_res.sources)
        all_findings.extend(epo_res.findings)

    if payload.include_patentsview:
        pv_res = scout_patentsview_patents(
            query_text=payload.query,
            api_key=(
                settings.patentsview_api_key.get_secret_value()
                if settings.patentsview_api_key
                else None
            ),
            run_id=run_id,
            entity_ids=list(payload.entity_ids),
            max_results=payload.per_page,
            client=client,
        )
        warnings.extend(pv_res.warnings)
        all_sources.extend(pv_res.sources)
        all_findings.extend(pv_res.findings)

    now = datetime.now(UTC)
    if all_sources or all_findings:
        try:
            for src in all_sources:
                _upsert_source(db, src)
            db.flush()
            for f in all_findings:
                _upsert_finding(db, f, opportunity_id=payload.opportunity_id)
            db.add(
                AuditEventORM(
                    event_id=f"aud-rsy-{uuid4().hex[:8]}",
                    entity_type="research_sync",
                    entity_id=run_id,
                    action="research_sources_synced",
                    actor="global_tech_scout",
                    detail=(
                        f"Synced {len(all_sources)} sources & {len(all_findings)} findings "
                        f"(pages={oa_res.pages_fetched}, dupes={oa_res.duplicates_skipped})."
                    ),
                    created_at=now,
                )
            )
            db.commit()
        except Exception:
            db.rollback()
            raise

    cursor_updates: dict[str, str] = {}
    if oa_res.latest_updated_date:
        cursor_updates["last_updated_date"] = oa_res.latest_updated_date
    if oa_res.next_cursor:
        cursor_updates["last_cursor"] = oa_res.next_cursor

    sync_run = record_external_sync_run(
        db,
        source_key="src-reg-openalex",
        endpoint_or_file="https://api.openalex.org/works",
        access_mechanism="official_api",
        query_params={
            "query": payload.query,
            "from_updated_date": from_updated or "",
            "pages": str(oa_res.pages_fetched),
        },
        content_hash=oa_res.content_hash,
        records_fetched=len(all_findings) + oa_res.duplicates_skipped,
        records_upserted=len(all_findings),
        warnings=warnings,
        status="completed" if not oa_res.error else "failed",
        error_message=oa_res.error,
        cursor_updates=cursor_updates or None,
        started_at=started,
        finished_at=now,
    )

    return ResearchSyncResponse(
        sync_run_id=sync_run.sync_run_id,
        pages_fetched=oa_res.pages_fetched,
        sources_ingested=len(all_sources),
        findings_ingested=len(all_findings),
        duplicates_skipped=oa_res.duplicates_skipped,
        latest_updated_date=oa_res.latest_updated_date,
        warnings=warnings,
        findings=all_findings,
    )
