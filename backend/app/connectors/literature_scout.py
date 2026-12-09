"""Open-access literature connector (OpenAlex) with incremental cursor & SHA-256 provenance."""

from __future__ import annotations

import hashlib
import json
import time
from dataclasses import dataclass, field
from datetime import UTC, date, datetime
from typing import Any

import httpx

from app.schemas.domain import EvidenceFindingSchema, SourceRecordSchema

OPENALEX_WORKS_URL = "https://api.openalex.org/works"


def normalize_doi_url(raw_doi: str | None) -> str:
    """Normalize DOI variants (https://doi.org/..., doi:...) for clean deduplication."""
    if not raw_doi:
        return ""
    cleaned = raw_doi.strip().casefold()
    for prefix in ("https://doi.org/", "http://doi.org/", "doi:"):
        if cleaned.startswith(prefix):
            cleaned = cleaned[len(prefix) :]
    return cleaned.strip("/")


@dataclass(frozen=True)
class LiteratureScoutResult:
    """Structured OpenAlex search output with content hash, cursor, and warnings."""

    sources: list[SourceRecordSchema]
    findings: list[EvidenceFindingSchema]
    warnings: list[str]
    error: str | None = None
    next_cursor: str | None = None
    pages_fetched: int = 1
    latest_updated_date: str | None = None
    content_hash: str = ""
    duplicates_skipped: int = 0
    seen_dois: list[str] = field(default_factory=list)


def scout_openalex_works(
    query: str,
    agent_id: str,
    run_id: str,
    entity_ids: list[str],
    category: str = "recycling_literature",
    per_page: int = 3,
    timeout_seconds: int = 15,
    api_key: str | None = None,
    from_updated_date: str | None = None,
    max_pages: int = 1,
    existing_dois: set[str] | None = None,
    client: httpx.Client | None = None,
) -> LiteratureScoutResult:
    """Query OpenAlex works incrementally without paid APIs; never fabricates yields."""
    retrieved_at = datetime.now(UTC)
    clean_key = api_key.strip() if api_key and api_key.strip() else None
    filter_parts = ["is_oa:true", "from_publication_date:2022-01-01"]
    if from_updated_date and from_updated_date.strip():
        filter_parts.append(f"from_updated_date:{from_updated_date.strip()[:10]}")

    base_params: dict[str, str] = {
        "search": query,
        "filter": ",".join(filter_parts),
        "sort": "cited_by_count:desc",
        "per-page": str(max(1, min(per_page, 25))),
    }
    if clean_key:
        base_params["api_key"] = clean_key

    headers = {
        "User-Agent": "IndustriaIntelligence/1.1 (mailto:research-local@example.invalid)"
    }
    warnings: list[str] = []
    use_cursor = bool(clean_key and max_pages > 1)
    if max_pages > 1 and not clean_key:
        warnings.append(
            "OPENALEX_API_KEY not set; using bounded basic paging instead of cursor=* deep paging."
        )

    owns_client = client is None
    active_client = client or httpx.Client(timeout=timeout_seconds)

    collected_works: list[dict[str, Any]] = []
    pages_fetched = 0
    next_cursor: str | None = "*" if use_cursor else None
    last_err: str | None = None

    try:
        for page_num in range(1, max(1, min(max_pages, 5)) + 1):
            page_params = dict(base_params)
            if use_cursor and next_cursor:
                page_params["cursor"] = next_cursor
            elif max_pages > 1:
                page_params["page"] = str(page_num)

            payload: dict[str, Any] | None = None
            for attempt in range(2):
                try:
                    resp = active_client.get(
                        OPENALEX_WORKS_URL, params=page_params, headers=headers
                    )
                    if resp.status_code in (429, 500, 502, 503, 504):
                        last_err = f"OpenAlex HTTP {resp.status_code}"
                        if attempt == 0:
                            time.sleep(0.5)
                            continue
                        return LiteratureScoutResult(
                            sources=[],
                            findings=[],
                            warnings=warnings + [last_err],
                            error=last_err,
                            pages_fetched=pages_fetched,
                        )
                    resp.raise_for_status()
                    parsed = resp.json()
                    if isinstance(parsed, dict):
                        payload = parsed
                        last_err = None
                        break
                    last_err = "Unexpected non-object OpenAlex response."
                    return LiteratureScoutResult(
                        sources=[],
                        findings=[],
                        warnings=warnings + [last_err],
                        error=last_err,
                        pages_fetched=pages_fetched,
                    )
                except (
                    httpx.TimeoutException,
                    httpx.TransportError,
                    httpx.HTTPStatusError,
                    ValueError,
                ) as exc:
                    err_msg = f"OpenAlex request failed ({type(exc).__name__})."
                    if clean_key:
                        err_msg = err_msg.replace(clean_key, "[REDACTED]")
                    last_err = err_msg
                    if attempt == 0:
                        time.sleep(0.5)
                        continue
                    return LiteratureScoutResult(
                        sources=[],
                        findings=[],
                        warnings=warnings + [last_err],
                        error=last_err,
                        pages_fetched=pages_fetched,
                    )

            if not payload or not isinstance(payload.get("results"), list):
                break

            pages_fetched += 1
            batch_rows = [w for w in payload["results"] if isinstance(w, dict)]
            collected_works.extend(batch_rows)

            meta = payload.get("meta") if isinstance(payload.get("meta"), dict) else {}
            if use_cursor:
                next_cursor = str(meta.get("next_cursor") or "") or None
                if not next_cursor or not batch_rows:
                    break
            elif len(batch_rows) < int(base_params["per-page"]):
                break
    finally:
        if owns_client:
            active_client.close()

    if not collected_works:
        return LiteratureScoutResult(
            sources=[],
            findings=[],
            warnings=warnings + ["OpenAlex returned empty results."],
            error=last_err or "Empty OpenAlex",
            pages_fetched=pages_fetched,
        )

    raw_hash = hashlib.sha256(
        json.dumps(collected_works, sort_keys=True, default=str).encode("utf-8")
    ).hexdigest()
    content_hash = f"sha256:{raw_hash}"

    seen_doi_set: set[str] = {normalize_doi_url(d) for d in (existing_dois or set()) if d}
    sources: list[SourceRecordSchema] = []
    findings: list[EvidenceFindingSchema] = []
    duplicates_skipped = 0
    latest_updated: str | None = None

    max_keep = max(1, min(per_page, 25)) * max(1, min(max_pages, 5))
    for work in collected_works[:max_keep]:
        work_id = str(work.get("id") or "").rsplit("/", 1)[-1]
        if not work_id:
            continue

        norm_doi = normalize_doi_url(str(work.get("doi") or ""))
        if norm_doi and norm_doi in seen_doi_set:
            duplicates_skipped += 1
            continue
        if norm_doi:
            seen_doi_set.add(norm_doi)

        upd_raw = str(work.get("updated_date") or "").strip()[:10]
        if upd_raw and (latest_updated is None or upd_raw > latest_updated):
            latest_updated = upd_raw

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
            work.get("primary_location")
            if isinstance(work.get("primary_location"), dict)
            else {}
        )
        source_meta = (
            primary_loc.get("source")
            if isinstance(primary_loc.get("source"), dict)
            else {}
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
            cadence="weekly" if from_updated_date else "annual",
            publication_date=pub_date,
            retrieved_at=retrieved_at,
            content_hash=content_hash,
            license_notes=(
                "OpenAlex bibliographic metadata (CC0); performance claims require PDF review."
            ),
            quality_tier="peer_reviewed",
            limitations=(
                "Metadata index only; mass balance & recovery yields not extracted automatically."
            ),
            access_mechanism="official_api",
            license_classification="open_public",
            last_sync_status="completed",
        )
        sources.append(src_record)

        findings.append(
            EvidenceFindingSchema(
                finding_id=f"find-rec-oa-{work_id.lower()}",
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
                    f"Open-access study '{title[:140]}' indexed for technical validation; "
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

    return LiteratureScoutResult(
        sources=sources,
        findings=findings,
        warnings=warnings,
        error=None,
        next_cursor=next_cursor,
        pages_fetched=pages_fetched,
        latest_updated_date=latest_updated,
        content_hash=content_hash,
        duplicates_skipped=duplicates_skipped,
        seen_dois=sorted(seen_doi_set),
    )
