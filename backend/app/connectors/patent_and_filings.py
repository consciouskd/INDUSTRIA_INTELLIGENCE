"""Patent (EPO OPS, USPTO PatentsView) & manual corporate/IPO filing ingestion adapters.

Strict non-bypass compliance:
- Never scrapes CAPTCHA-gated portals (Indian Patent Office inPASS or MCA21).
- Never fabricates TRL readiness or plant recovery yields from patent/company titles.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from datetime import UTC, date, datetime
from uuid import uuid4

import httpx
from sqlalchemy.orm import Session

from app.models.entities import AuditEventORM
from app.schemas.domain import (
    EvidenceFindingSchema,
    FilingImportRequest,
    FilingImportResponse,
    SourceRecordSchema,
)
from app.services.source_registry import record_external_sync_run
from app.services.trade_store import _upsert_finding, _upsert_source

EPO_AUTH_URL = "https://ops.epo.org/3.2/auth/accesstoken"
EPO_SEARCH_URL = "https://ops.epo.org/3.2/rest-services/published-data/search/biblio"
PATENTSVIEW_URL = "https://search.patentsview.org/api/v1/patent/"


@dataclass(frozen=True)
class PatentScoutResult:
    """Normalized bibliographic patent records paired with provenance hash & warnings."""

    sources: list[SourceRecordSchema]
    findings: list[EvidenceFindingSchema]
    warnings: list[str]
    content_hash: str
    error: str | None = None


def scout_epo_ops_patents(
    cql_query: str,
    consumer_key: str | None,
    consumer_secret: str | None,
    run_id: str,
    entity_ids: list[str],
    max_results: int = 5,
    timeout_seconds: int = 15,
    client: httpx.Client | None = None,
) -> PatentScoutResult:
    """Query EPO OPS REST API when free OAuth2 credentials exist; skip gracefully otherwise."""
    if not consumer_key or not consumer_secret:
        return PatentScoutResult(
            sources=[],
            findings=[],
            warnings=[
                "EPO_OPS_KEY / EPO_OPS_SECRET not configured; skipped EPO OPS live patent search."
            ],
            content_hash="",
            error=None,
        )

    retrieved_at = datetime.now(UTC)
    owns_client = client is None
    active_client = client or httpx.Client(timeout=timeout_seconds)

    try:
        token_resp = active_client.post(
            EPO_AUTH_URL,
            data={"grant_type": "client_credentials"},
            auth=(consumer_key.strip(), consumer_secret.strip()),
            headers={"Accept": "application/json"},
        )
        token_resp.raise_for_status()
        access_token = str(token_resp.json().get("access_token") or "")
        if not access_token:
            return PatentScoutResult(
                [], [], ["EPO OPS returned empty OAuth token."], "", "No token"
            )

        search_resp = active_client.get(
            EPO_SEARCH_URL,
            params={"q": cql_query, "Range": f"1-{max(1, min(max_results, 20))}"},
            headers={
                "Authorization": f"Bearer {access_token}",
                "Accept": "application/json",
            },
        )
        search_resp.raise_for_status()
        payload = search_resp.json()
    except (httpx.HTTPError, ValueError) as exc:
        msg = f"EPO OPS request failed ({type(exc).__name__})."
        msg = msg.replace(consumer_key.strip(), "[REDACTED]").replace(
            consumer_secret.strip(), "[REDACTED]"
        )
        return PatentScoutResult([], [], [msg], "", msg)
    finally:
        if owns_client:
            active_client.close()

    content_hash = (
        f"sha256:{hashlib.sha256(json.dumps(payload, sort_keys=True).encode('utf-8')).hexdigest()}"
    )
    docs_raw = (
        payload.get("ops:world-patent-data", {})
        .get("ops:biblio-search", {})
        .get("ops:search-result", {})
        .get("exchange-documents", [])
    )
    if isinstance(docs_raw, dict):
        docs_raw = [docs_raw]

    sources: list[SourceRecordSchema] = []
    findings: list[EvidenceFindingSchema] = []
    for entry in docs_raw:
        if not isinstance(entry, dict):
            continue
        ex_doc = entry.get("exchange-document") if "exchange-document" in entry else entry
        if not isinstance(ex_doc, dict):
            continue

        doc_num = str(
            ex_doc.get("@doc-number")
            or ex_doc.get("doc-number")
            or uuid4().hex[:8]
        )
        country = str(ex_doc.get("@country") or "EP")
        kind = str(ex_doc.get("@kind") or "A1")
        patent_code = f"{country}{doc_num}{kind}"

        biblio = ex_doc.get("bibliographic-data", {})
        titles = biblio.get("invention-title", [])
        if isinstance(titles, dict):
            titles = [titles]
        title_text = next(
            (str(t.get("$", "")).strip() for t in titles if isinstance(t, dict) and t.get("$")),
            f"EPO Patent {patent_code}",
        )
        pub_raw = str(ex_doc.get("@date-publ") or "")
        pub_date: date | None = None
        if len(pub_raw) == 8 and pub_raw.isdigit():
            try:
                pub_date = date(int(pub_raw[:4]), int(pub_raw[4:6]), int(pub_raw[6:8]))
            except ValueError:
                pub_date = None

        src_id = f"src-epo-{patent_code.lower()}"
        url = f"https://worldwide.espacenet.com/patent/search?q={patent_code}"
        src = SourceRecordSchema(
            source_id=src_id,
            canonical_url=url,
            title=f"Patent {patent_code}: {title_text[:400]}",
            publisher="European Patent Office (OPS)",
            source_type="patent_registry_api",
            cadence="weekly",
            publication_date=pub_date,
            retrieved_at=retrieved_at,
            content_hash=content_hash,
            license_notes="EPO Open Patent Services (fair-use bibliographic API).",
            quality_tier="primary_official",
            limitations=(
                "Patent claim disclosure only; not commercial scale or verified plant yield."
            ),
            access_mechanism="official_api",
            license_classification="free_key_required",
            last_sync_status="completed",
        )
        sources.append(src)
        findings.append(
            EvidenceFindingSchema(
                finding_id=f"find-pat-epo-{patent_code.lower()}",
                agent_id="global_tech_scout",
                run_id=run_id,
                title=f"Patent filing {patent_code}: {title_text[:160]}",
                summary=f"Patent {patent_code} indexed via EPO OPS CQL search ({cql_query}).",
                category="patent_intelligence",
                geography="Global Patent",
                entity_ids=list(entity_ids),
                claim_type="research_result",
                claim=(
                    f"Patent {patent_code} ('{title_text[:120]}') discloses technical claims; "
                    "commercial scale and OPEX remain unverified."
                ),
                value=patent_code,
                unit="patent_id",
                period=str(pub_date.year) if pub_date else None,
                event_date=pub_date,
                source_id=src_id,
                source_url=url,
                source_title=src.title,
                publisher=src.publisher,
                publication_date=pub_date,
                retrieved_at=retrieved_at,
                evidence_excerpt_or_location=f"EPO Bibliographic Record {patent_code}",
                source_quality="Official patent registry bibliographic feed",
                confidence_score=0.72,
                confidence_rationale="Verified patent publication number from EPO OPS.",
                limitations="Filing existence does not imply freedom-to-operate or TRL 8+ scale.",
                next_validation_step="Inspect patent claims & assignee licensing status.",
                status="needs_validation",
                is_illustrative=False,
            )
        )

    return PatentScoutResult(
        sources=sources, findings=findings, warnings=[], content_hash=content_hash
    )


def scout_patentsview_patents(
    query_text: str,
    api_key: str | None,
    run_id: str,
    entity_ids: list[str],
    max_results: int = 5,
    timeout_seconds: int = 15,
    client: httpx.Client | None = None,
) -> PatentScoutResult:
    """Query USPTO PatentsView API when key exists; degrades cleanly otherwise."""
    if not api_key or not api_key.strip():
        return PatentScoutResult(
            sources=[],
            findings=[],
            warnings=["PATENTSVIEW_API_KEY not configured; skipped USPTO PatentsView sync."],
            content_hash="",
        )

    retrieved_at = datetime.now(UTC)
    owns_client = client is None
    active_client = client or httpx.Client(timeout=timeout_seconds)
    headers = {"X-Api-Key": api_key.strip(), "Accept": "application/json"}
    params = {
        "q": json.dumps({"_text_any": {"patent_title": query_text}}),
        "o": json.dumps({"size": max(1, min(max_results, 20))}),
    }
    try:
        resp = active_client.get(PATENTSVIEW_URL, params=params, headers=headers)
        resp.raise_for_status()
        payload = resp.json()
    except (httpx.HTTPError, ValueError) as exc:
        msg = f"PatentsView request failed ({type(exc).__name__}).".replace(
            api_key.strip(), "[REDACTED]"
        )
        return PatentScoutResult([], [], [msg], "", msg)
    finally:
        if owns_client:
            active_client.close()

    content_hash = (
        f"sha256:{hashlib.sha256(json.dumps(payload, sort_keys=True).encode('utf-8')).hexdigest()}"
    )
    patents = payload.get("patents") if isinstance(payload, dict) else []
    if not isinstance(patents, list):
        return PatentScoutResult([], [], ["Unexpected PatentsView payload shape."], content_hash)

    sources: list[SourceRecordSchema] = []
    findings: list[EvidenceFindingSchema] = []
    for p in patents:
        if not isinstance(p, dict):
            continue
        pat_id = str(p.get("patent_id") or "").strip()
        if not pat_id:
            continue
        title_text = str(p.get("patent_title") or f"US Patent {pat_id}").strip()
        pub_raw = str(p.get("patent_date") or "").strip()[:10]
        pub_date: date | None = None
        if len(pub_raw) == 10:
            try:
                pub_date = date.fromisoformat(pub_raw)
            except ValueError:
                pub_date = None

        src_id = f"src-uspto-{pat_id.lower()}"
        url = f"https://patents.google.com/patent/US{pat_id}"
        src = SourceRecordSchema(
            source_id=src_id,
            canonical_url=url,
            title=f"US Patent {pat_id}: {title_text[:400]}",
            publisher="USPTO PatentsView",
            source_type="patent_registry_api",
            cadence="weekly",
            publication_date=pub_date,
            retrieved_at=retrieved_at,
            content_hash=content_hash,
            license_notes="USPTO PatentsView Open Data metadata.",
            quality_tier="primary_official",
            limitations="Patent metadata only; industrial performance awaits verification.",
            access_mechanism="official_api",
            license_classification="free_key_required",
            last_sync_status="completed",
        )
        sources.append(src)
        findings.append(
            EvidenceFindingSchema(
                finding_id=f"find-pat-uspto-{pat_id.lower()}",
                agent_id="global_tech_scout",
                run_id=run_id,
                title=f"USPTO Patent {pat_id}: {title_text[:160]}",
                summary=f"Granted USPTO patent {pat_id} retrieved via PatentsView.",
                category="patent_intelligence",
                geography="United States / Global",
                entity_ids=list(entity_ids),
                claim_type="research_result",
                claim=(
                    f"US Patent {pat_id} ('{title_text[:120]}') indexed cleanly; "
                    "India deployment feasibility unverified."
                ),
                value=f"US{pat_id}",
                unit="patent_id",
                period=str(pub_date.year) if pub_date else None,
                event_date=pub_date,
                source_id=src_id,
                source_url=url,
                source_title=src.title,
                publisher=src.publisher,
                publication_date=pub_date,
                retrieved_at=retrieved_at,
                evidence_excerpt_or_location=f"USPTO Patent US{pat_id}",
                source_quality="Official USPTO PatentsView API record",
                confidence_score=0.72,
                confidence_rationale="Verified grant identifier from USPTO.",
                limitations="Requires full claim review before assuming commercial yield.",
                next_validation_step="Assess claim coverage vs. Indian freedom-to-operate.",
                status="needs_validation",
                is_illustrative=False,
            )
        )

    return PatentScoutResult(
        sources=sources, findings=findings, warnings=[], content_hash=content_hash
    )


def ingest_manual_patent_or_filing(
    db: Session,
    payload: FilingImportRequest,
) -> FilingImportResponse:
    """Persist BSE/NSE corporate disclosure or IPO India patent record with audit trail."""
    now = datetime.now(UTC)
    digest = hashlib.sha256(
        f"{payload.document_url}|{payload.reference_code}|{payload.excerpt}".encode()
    ).hexdigest()
    content_hash = f"sha256:{digest}"

    is_ipo = payload.filing_authority == "ipo_india"
    is_kabil = payload.filing_authority == "kabil_disclosure"
    if is_ipo:
        source_key = "src-reg-epo-ops"
    elif is_kabil:
        source_key = "src-reg-kabil"
    else:
        source_key = "src-reg-bse-nse"
    publisher_map = {
        "bse_nse": "BSE / NSE Public Corporate Disclosure",
        "ipo_india": "Indian Patent Office (Manual Disclosure)",
        "company_disclosure": f"{payload.entity_name} Public Filing",
        "kabil_disclosure": "KABIL (Khanij Bidesh India Ltd.) Official Disclosure",
    }
    source_id = f"src-fil-{payload.filing_authority}-{digest[:10]}"
    finding_id = f"find-fil-{payload.filing_authority}-{digest[:10]}"

    source_record = SourceRecordSchema(
        source_id=source_id,
        canonical_url=f"{payload.document_url}#ref={payload.reference_code}",
        title=f"{payload.entity_name} ({payload.reference_code}): {payload.title[:220]}",
        publisher=publisher_map[payload.filing_authority],
        source_type="manual_patent_entry" if is_ipo else "corporate_filing_manual",
        cadence="monthly",
        publication_date=payload.publication_date,
        retrieved_at=now,
        content_hash=content_hash,
        license_notes=(
            f"Submitted via manual/document workflow ({payload.access_mechanism}); "
            "NOT labeled API-verified."
        ),
        quality_tier="primary_official" if is_ipo else "industry_filing",
        limitations="Requires human cross-check against original PDF filing before promotion.",
        access_mechanism=payload.access_mechanism,
        license_classification="open_public" if not is_ipo else "restricted_portal",
        last_sync_status="completed",
    )

    category = "corporate_capacity_filing"
    if is_ipo:
        category = "patent_intelligence"
    elif is_kabil:
        category = "kabil_overseas_mineral_disclosure"

    agent_id = (
        "critical_minerals"
        if is_kabil
        else ("global_tech_scout" if is_ipo else "market_and_company_intel")
    )
    finding = EvidenceFindingSchema(
        finding_id=finding_id,
        agent_id=agent_id,
        run_id=f"run-fil-{uuid4().hex[:8]}",
        title=payload.title,
        summary=payload.excerpt[:400],
        category=category,
        geography="Overseas / India Supply" if is_kabil else "India",
        entity_ids=list(payload.entity_ids),
        claim_type="research_result" if is_ipo else "company_claim",
        claim=payload.excerpt,
        value=payload.numeric_value,
        unit=payload.unit,
        period=str(payload.publication_date.year) if payload.publication_date else None,
        event_date=payload.publication_date,
        source_id=source_id,
        source_url=source_record.canonical_url,
        source_title=source_record.title,
        publisher=source_record.publisher,
        publication_date=payload.publication_date,
        retrieved_at=now,
        evidence_excerpt_or_location=f"{payload.reference_code} — {payload.entity_name}",
        source_quality=(
            "Public company filing (self-reported claim)"
            if not is_ipo
            else "Manual Indian Patent Office filing record"
        ),
        confidence_score=0.68 if not is_ipo else 0.72,
        confidence_rationale="Traceable document reference & SHA-256 hash recorded.",
        limitations="Self-reported capacities or patent claims must be audited before scoring.",
        next_validation_step="Verify filing PDF figures in Observatory review queue.",
        status="needs_validation",
        is_illustrative=False,
    )

    try:
        _upsert_source(db, source_record)
        db.flush()
        _upsert_finding(db, finding, opportunity_id=payload.opportunity_id)
        db.add(
            AuditEventORM(
                event_id=f"aud-fil-{uuid4().hex[:8]}",
                entity_type="finding",
                entity_id=finding_id,
                action="manual_filing_ingested",
                actor="human_analyst",
                detail=(
                    f"Ingested {payload.filing_authority} filing {payload.reference_code} "
                    f"({payload.access_mechanism}, hash={content_hash[:18]})."
                ),
                created_at=now,
            )
        )
        db.commit()
    except Exception:
        db.rollback()
        raise

    sync_run = record_external_sync_run(
        db,
        source_key=source_key,
        endpoint_or_file=payload.document_url,
        access_mechanism=payload.access_mechanism,
        query_params={"reference_code": payload.reference_code, "entity": payload.entity_name},
        content_hash=content_hash,
        records_fetched=1,
        records_upserted=1,
        warnings=[],
        status="completed",
        started_at=now,
        finished_at=datetime.now(UTC),
    )

    return FilingImportResponse(
        sync_run_id=sync_run.sync_run_id,
        source=source_record,
        finding=finding,
        content_hash=content_hash,
    )
