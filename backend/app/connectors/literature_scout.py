"""Open-access literature connector (OpenAlex) with rate limits and SHA-256 provenance."""

import hashlib
import json
import time
from dataclasses import dataclass
from datetime import UTC, date, datetime
from typing import Any
from uuid import uuid4

import httpx

from app.schemas.domain import EvidenceFindingSchema, SourceRecordSchema

OPENALEX_WORKS_URL = "https://api.openalex.org/works"


@dataclass(frozen=True)
class LiteratureScoutResult:
    """Structured OpenAlex search output with content hash and fallback warnings."""

    sources: list[SourceRecordSchema]
    findings: list[EvidenceFindingSchema]
    warnings: list[str]
    error: str | None = None


def scout_openalex_works(
    query: str,
    agent_id: str,
    run_id: str,
    entity_ids: list[str],
    category: str = "recycling_literature",
    per_page: int = 3,
    timeout_seconds: int = 15,
    client: httpx.Client | None = None,
) -> LiteratureScoutResult:
    """Query OpenAlex open-access metadata without paid API keys; never fabricates yields."""
    retrieved_at = datetime.now(UTC)
    params = {
        "search": query,
        "filter": "is_oa:true,from_publication_date:2022-01-01",
        "sort": "cited_by_count:desc",
        "per-page": str(max(1, min(per_page, 10))),
    }
    headers = {"User-Agent": "IndustriaIntelligence/1.1 (mailto:research-local@example.invalid)"}

    owns_client = client is None
    active_client = client or httpx.Client(timeout=timeout_seconds)
    payload: dict[str, Any] | None = None
    last_err: str | None = None

    try:
        for attempt in range(2):
            try:
                resp = active_client.get(OPENALEX_WORKS_URL, params=params, headers=headers)
                if resp.status_code in (429, 500, 502, 503, 504):
                    last_err = f"OpenAlex HTTP {resp.status_code}"
                    if attempt == 0:
                        time.sleep(0.5)
                        continue
                    return LiteratureScoutResult([], [], [last_err], last_err)
                resp.raise_for_status()
                parsed = resp.json()
                if isinstance(parsed, dict):
                    payload = parsed
                    break
                last_err = "Unexpected non-object OpenAlex response."
                return LiteratureScoutResult([], [], [last_err], last_err)
            except (
                httpx.TimeoutException,
                httpx.TransportError,
                httpx.HTTPStatusError,
                ValueError,
            ) as exc:
                last_err = f"OpenAlex request failed ({type(exc).__name__})."
                if attempt == 0:
                    time.sleep(0.5)
                    continue
                return LiteratureScoutResult([], [], [last_err], last_err)
    finally:
        if owns_client:
            active_client.close()

    if not payload or not isinstance(payload.get("results"), list):
        return LiteratureScoutResult([], [], ["OpenAlex returned empty results."], "Empty OpenAlex")

    content_hash = hashlib.sha256(
        json.dumps(payload.get("results", []), sort_keys=True, default=str).encode("utf-8")
    ).hexdigest()

    sources: list[SourceRecordSchema] = []
    findings: list[EvidenceFindingSchema] = []

    for work in payload["results"][:per_page]:
        if not isinstance(work, dict):
            continue
        work_id = str(work.get("id") or "").rsplit("/", 1)[-1]
        if not work_id:
            continue
        title = str(work.get("title") or "Untitled open-access recycling study").strip()
        doi_url = str(work.get("doi") or work.get("id") or OPENALEX_WORKS_URL).strip()
        pub_date_raw = str(work.get("publication_date") or "").strip()
        pub_date: date | None = None
        if len(pub_date_raw) >= 10:
            try:
                pub_date = date.fromisoformat(pub_date_raw[:10])
            except ValueError:
                pub_date = None

        primary_loc = (
            work.get("primary_location") if isinstance(work.get("primary_location"), dict) else {}
        )
        source_meta = (
            primary_loc.get("source") if isinstance(primary_loc.get("source"), dict) else {}
        )
        publisher = str(source_meta.get("display_name") or "OpenAlex Open-Access Index")
        cited_by = work.get("cited_by_count")
        cited_int = int(cited_by) if isinstance(cited_by, int) else None

        src_id = f"src-oa-{work_id.lower()}"
        src_record = SourceRecordSchema(
            source_id=src_id,
            canonical_url=doi_url,
            title=title[:490],
            publisher=publisher[:240],
            source_type="openalex_peer_reviewed",
            cadence="annual",
            publication_date=pub_date,
            retrieved_at=retrieved_at,
            content_hash=f"sha256:{content_hash}",
            license_notes=(
                "OpenAlex bibliographic metadata (CC0); performance claims require PDF review."
            ),
            quality_tier="peer_reviewed",
            limitations=(
                "Metadata index only; mass balance & recovery yields not extracted automatically."
            ),
        )
        sources.append(src_record)

        findings.append(
            EvidenceFindingSchema(
                finding_id=f"find-rec-oa-{work_id.lower()}-{uuid4().hex[:4]}",
                agent_id=agent_id,
                run_id=run_id,
                title=f"Open-access study: {title[:180]}",
                summary=(
                    f"Peer-reviewed open-access publication indexed via OpenAlex "
                    f"(citations={cited_int if cited_int is not None else 'unknown'})."
                ),
                category=category,
                geography="Global Research",
                entity_ids=list(entity_ids),
                claim_type="research_result",
                claim=(
                    f"Open-access study '{title[:140]}' indexed for recycling process validation; "
                    "yield, purity, and commercial applicability await manual full-text extraction."
                ),
                value=float(cited_int) if cited_int is not None else None,
                unit="citations" if cited_int is not None else None,
                period=str(work.get("publication_year") or ""),
                event_date=pub_date,
                source_id=src_id,
                source_url=doi_url,
                source_title=src_record.title,
                publisher=src_record.publisher,
                publication_date=pub_date,
                retrieved_at=retrieved_at,
                evidence_excerpt_or_location=f"OpenAlex Work {work_id}",
                source_quality=(
                    "Peer-reviewed metadata index (TRL unverified until full-text audit)"
                ),
                confidence_score=0.65,
                confidence_rationale=(
                    "Primary DOI indexed cleanly; lab-vs-pilot scale unverified from metadata."
                ),
                limitations=(
                    "Abstract/metadata only; do not cite citation count as industrial readiness."
                ),
                next_validation_step=(
                    "Extract feedstock basis, recovery definition, and TRL from full text."
                ),
                status="needs_validation",
                is_illustrative=False,
            )
        )

    return LiteratureScoutResult(sources=sources, findings=findings, warnings=[], error=None)
