"""Evidence-grounded Q&A, research notes, and candidate promotion for Research Canvas."""

import re
from datetime import UTC, datetime
from uuid import uuid4

from sqlalchemy.orm import Session

from app.fixtures.anchor_data import (
    ANCHOR_ENTITIES,
    ANCHOR_FINDINGS,
    ANCHOR_OPPORTUNITIES,
    ANCHOR_SOURCES,
)
from app.models.entities import EvidenceFindingORM
from app.providers.base import ModelProvider
from app.schemas.domain import (
    AuditEventSchema,
    CitationRefSchema,
    EvidenceFindingSchema,
    OpportunityDetailSchema,
    PromoteCandidateRequest,
    PromoteCandidateResponse,
    ResearchAskResponse,
    ResearchNoteCreate,
    ResearchNoteSchema,
)
from app.services.research_store import ensure_anchor_workspace_seeded
from app.services.scoring import evaluate_opportunity_score
from app.services.trade_store import load_findings_from_db
from app.services.validation import resolve_entity_alias

STOPWORDS = {
    "what",
    "which",
    "when",
    "where",
    "does",
    "have",
    "with",
    "from",
    "that",
    "this",
    "about",
    "india",
    "indian",
    "there",
    "their",
    "could",
    "would",
    "should",
    "compare",
    "show",
    "tell",
    "into",
    "for",
    "and",
    "the",
    "are",
    "exists",
    "exist",
    "evidence",
    "yield",
    "data",
    "status",
    "claims",
    "claim",
}

ECONOMICS_TERMS = {"capex", "opex", "irr", "payback", "ebitda", "margin", "npv", "cost"}

_RESEARCH_NOTES: list[ResearchNoteSchema] = []
_PROMOTED_OPPORTUNITIES: list[OpportunityDetailSchema] = []


def reset_canvas_state() -> None:
    """Clear in-memory Phase 1 Research Canvas notes and promoted candidates (used in tests)."""
    _RESEARCH_NOTES.clear()
    _PROMOTED_OPPORTUNITIES.clear()


def get_all_opportunities() -> list[OpportunityDetailSchema]:
    """Return baseline anchor opportunities plus any user-promoted candidates."""
    return [*ANCHOR_OPPORTUNITIES, *_PROMOTED_OPPORTUNITIES]


def list_research_notes() -> list[ResearchNoteSchema]:
    """Return saved research notes ordered newest first."""
    return list(reversed(_RESEARCH_NOTES))


def create_research_note(payload: ResearchNoteCreate) -> ResearchNoteSchema:
    """Persist a research note referencing existing findings."""
    valid_ids = {f.finding_id for f in ANCHOR_FINDINGS}
    unknown_refs = [fid for fid in payload.pinned_finding_ids if fid not in valid_ids]
    if unknown_refs:
        raise ValueError(f"Unknown finding IDs referenced: {', '.join(unknown_refs)}")

    note = ResearchNoteSchema(
        note_id=f"note-{uuid4().hex[:8]}",
        title=payload.title.strip(),
        body=payload.body.strip(),
        pinned_finding_ids=payload.pinned_finding_ids,
        opportunity_id=payload.opportunity_id,
        created_at=datetime.now(UTC),
        is_illustrative=True,
    )
    _RESEARCH_NOTES.append(note)
    return note


def promote_finding_to_candidate(payload: PromoteCandidateRequest) -> PromoteCandidateResponse:
    """Promote a finding into a gated opportunity candidate without auto-scoring."""
    finding = next((f for f in ANCHOR_FINDINGS if f.finding_id == payload.finding_id), None)
    if finding is None:
        raise ValueError(f"Finding '{payload.finding_id}' not found.")

    now = datetime.now(UTC)
    candidate_id = f"opp-cand-{uuid4().hex[:8]}"
    source = next((s for s in ANCHOR_SOURCES if s.source_id == finding.source_id), None)

    score = evaluate_opportunity_score(
        dimension_inputs=[],
        finding_confidences=[finding.confidence_score],
        trl_scale="unknown",
        has_pilot_validation=False,
        calculated_at=now,
    )

    detail = OpportunityDetailSchema(
        opportunity_id=candidate_id,
        title=payload.title.strip(),
        sector=payload.sector.strip(),
        corridor="User-Promoted Candidate Corridor",
        problem_statement=payload.rationale.strip(),
        summary=(
            f"Candidate promoted from finding {finding.finding_id}. "
            "Awaiting 9-dimension evidence collection and human review."
        ),
        primary_hs_codes=[],
        trl_scale="unknown",
        needs_human_review=True,
        unknowns=[
            "Complete 9-dimension evidence mapping required",
            "Indian CAPEX, OPEX, yield, and market sizing currently unknown",
        ],
        validation_checklist=[
            f"Verify source provenance for {finding.finding_id}",
            "Link HS trade flows, process route TRL, and financial benchmarks",
        ],
        score=score,
        sources=[source] if source else [],
        findings=[finding],
        trade_observations=[],
        process_routes=[],
        financial_scenarios=[],
        audit_events=[
            AuditEventSchema(
                event_id=f"aud-{uuid4().hex[:8]}",
                entity_type="opportunity",
                entity_id=candidate_id,
                action="candidate_promoted_from_canvas",
                actor="research_canvas_user",
                detail=f"Promoted from {finding.finding_id}: {payload.rationale.strip()}",
                created_at=now,
            )
        ],
        is_illustrative=True,
    )
    _PROMOTED_OPPORTUNITIES.append(detail)

    from app.fixtures.anchor_data import to_opportunity_summary

    return PromoteCandidateResponse(
        candidate=to_opportunity_summary(detail),
        audit_event=detail.audit_events[0],
    )


def _extract_tokens(text: str) -> set[str]:
    raw_tokens = re.findall(r"[a-z0-9]{3,}", text.lower())
    return {tok for tok in raw_tokens if tok not in STOPWORDS}


def _finding_to_opportunity_map(db: Session | None = None) -> dict[str, str]:
    mapping: dict[str, str] = {}
    if db is not None:
        rows = (
            db.query(EvidenceFindingORM.finding_id, EvidenceFindingORM.opportunity_id)
            .filter(EvidenceFindingORM.opportunity_id.is_not(None))
            .all()
        )
        for fid, oid in rows:
            if oid:
                mapping.setdefault(fid, oid)
        return mapping

    for opp in get_all_opportunities():
        for finding in opp.findings:
            mapping.setdefault(finding.finding_id, opp.opportunity_id)
    return mapping


def answer_research_question(
    question: str,
    provider: ModelProvider,
    opportunity_id: str | None = None,
    db: Session | None = None,
) -> ResearchAskResponse:
    """Answer strictly from stored findings, surfacing conflicts and insufficient evidence."""
    tokens = _extract_tokens(question)
    resolved_entity_ids: set[str] = set()
    for token in tokens:
        matched_ent = resolve_entity_alias(token, ANCHOR_ENTITIES)
        if matched_ent:
            resolved_entity_ids.add(matched_ent.entity_id)

    for phrase in ("black mass", "li-ion", "lifepo4", "solar", "8507.60", "lfp"):
        if phrase in question.lower():
            matched_ent = resolve_entity_alias(phrase, ANCHOR_ENTITIES)
            if matched_ent:
                resolved_entity_ids.add(matched_ent.entity_id)

    if db is not None:
        ensure_anchor_workspace_seeded(db)
        finding_opp_map = _finding_to_opportunity_map(db=db)
        all_findings = load_findings_from_db(db)
    else:
        finding_opp_map = _finding_to_opportunity_map()
        all_findings = list(ANCHOR_FINDINGS)

    candidate_findings = all_findings
    if opportunity_id:
        candidate_findings = [
            f for f in all_findings if finding_opp_map.get(f.finding_id) == opportunity_id
        ]

    scored_matches: list[tuple[int, EvidenceFindingSchema]] = []
    for finding in candidate_findings:
        haystack_tokens = set(
            re.findall(
                r"[a-z0-9]{3,}",
                " ".join(
                    [
                        finding.title,
                        finding.summary,
                        finding.claim,
                        finding.category,
                        finding.limitations,
                    ]
                ).lower(),
            )
        )
        overlap = len(tokens & haystack_tokens)
        entity_hits = sum(2 for eid in finding.entity_ids if eid in resolved_entity_ids)
        score = overlap + entity_hits
        if score > 0:
            scored_matches.append((score, finding))

    scored_matches.sort(key=lambda pair: pair[0], reverse=True)
    matched = [item for _, item in scored_matches[:4]]

    asks_economics = bool(tokens & ECONOMICS_TERMS)
    unknowns_noted: list[str] = []
    if asks_economics:
        unknowns_noted.append(
            "Commercial Indian CAPEX, OPEX, payback, and IRR are currently marked unknown "
            "pending verified EPC quotes and plant benchmarks."
        )

    provider_health = provider.health_check()

    if not matched:
        return ResearchAskResponse(
            question=question,
            evidence_status="insufficient_evidence",
            answer=(
                "Insufficient evidence in the platform database to answer this question reliably. "
                "No stored findings or trade records matched your query terms. Connect relevant "
                "sources in Phase 2/5 or refine your query to tracked corridors (Li-ion / LFP "
                "recycling, HS 8507.60 imports, or Solar PV module recovery)."
            ),
            citations=[],
            conflicting_claims_detected=False,
            unknowns_noted=unknowns_noted
            or ["No matching verified or illustrative records exist in the evidence database."],
            provider_used=provider_health.provider,
            is_illustrative=True,
        )

    conflicting = any(len(item.conflicts) > 0 for item in matched)
    citations = [
        CitationRefSchema(
            finding_id=item.finding_id,
            title=item.title,
            claim_type=item.claim_type,
            claim=item.claim,
            value=item.value,
            unit=item.unit,
            source_id=item.source_id,
            source_title=item.source_title,
            publisher=item.publisher,
            publication_date=item.publication_date,
            retrieved_at=item.retrieved_at,
            opportunity_id=finding_opp_map.get(item.finding_id),
            has_conflict=len(item.conflicts) > 0,
            is_illustrative=item.is_illustrative,
        )
        for item in matched
    ]

    for item in matched:
        if item.limitations:
            unknowns_noted.append(f"{item.finding_id}: {item.limitations}")

    summary_lines = [
        provider.summarise_evidence(f"[{item.claim_type}] {item.claim}", max_words=35)
        for item in matched
    ]
    combined_answer = " ".join(summary_lines)
    if conflicting:
        combined_answer += (
            " Note: Conflicting evidence was found across sources and is preserved side-by-side "
            "below rather than choosing a single figure."
        )
    if asks_economics:
        combined_answer += (
            " Economic parameters (CAPEX, OPEX, IRR, payback) are missing and explicitly marked "
            "unknown; no financial metrics were fabricated."
        )

    status = "insufficient_evidence" if (asks_economics and len(matched) <= 1) else "grounded"
    return ResearchAskResponse(
        question=question,
        evidence_status=status,
        answer=combined_answer,
        citations=citations,
        conflicting_claims_detected=conflicting,
        unknowns_noted=unknowns_noted,
        provider_used=provider_health.provider,
        is_illustrative=any(item.is_illustrative for item in matched),
    )
