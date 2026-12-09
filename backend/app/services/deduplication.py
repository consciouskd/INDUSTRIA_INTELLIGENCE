"""Non-destructive candidate deduplication across evidence findings and opportunities."""

import re
from datetime import UTC, datetime

from sqlalchemy.orm import Session

from app.models.entities import (
    EntityAliasORM,
    EvidenceFindingORM,
    OpportunityORM,
    OpportunityScoreORM,
    SourceRecordORM,
)
from app.schemas.domain import (
    DeduplicationReportSchema,
    DuplicateClusterSchema,
    DuplicateRecordItemSchema,
)
from app.services.research_store import DEFAULT_WORKSPACE_OWNER, ensure_anchor_workspace_seeded

_STOPWORDS = {
    "india",
    "indian",
    "demo",
    "benchmark",
    "curated",
    "agent",
    "priority",
    "for",
    "and",
    "the",
    "with",
    "from",
    "into",
}


def _tokens(text: str) -> set[str]:
    words = set(re.findall(r"[a-z0-9]{3,}", text.casefold()))
    return {w for w in words if w not in _STOPWORDS}


def _jaccard(a: set[str], b: set[str]) -> float:
    if not a or not b:
        return 0.0
    return len(a & b) / len(a | b)


def detect_workspace_duplicates(
    db: Session,
    owner_id: str = DEFAULT_WORKSPACE_OWNER,
) -> DeduplicationReportSchema:
    """Detect candidate duplicates transparently without mutating or deleting source records."""
    ensure_anchor_workspace_seeded(db)
    now = datetime.now(UTC)
    alias_count = db.query(EntityAliasORM).count()

    finding_rows = (
        db.query(EvidenceFindingORM, SourceRecordORM)
        .join(SourceRecordORM, EvidenceFindingORM.source_id == SourceRecordORM.source_id)
        .order_by(EvidenceFindingORM.finding_id.asc())
        .all()
    )

    finding_clusters: list[DuplicateClusterSchema] = []
    seen_finding_pairs: set[tuple[str, str]] = set()

    for i, (f1, s1) in enumerate(finding_rows):
        t1 = _tokens(f"{f1.title}")
        e1 = set(f1.entity_ids)
        g1 = (f1.geography or "").strip().casefold()
        for f2, s2 in finding_rows[i + 1 :]:
            pair_key = (f1.finding_id, f2.finding_id)
            if pair_key in seen_finding_pairs:
                continue

            # Distinct conflicting numerical measurements (e.g. 88% vs 74%) must stay side-by-side
            has_conflict_link = any(
                c.get("conflicting_finding_id") == f2.finding_id for c in f1.conflicts_json
            )

            # Findings explicitly pinned to disjoint canonical entities are distinct corridors
            e2 = set(f2.entity_ids)
            if not has_conflict_link and e1 and e2 and e1.isdisjoint(e2):
                continue

            # Findings with disjoint geographies (e.g. Chile vs China) or periods are distinct
            g2 = (f2.geography or "").strip().casefold()
            if not has_conflict_link and g1 and g2 and g1 != g2:
                continue
            if not has_conflict_link and f1.period and f2.period and f1.period != f2.period:
                continue
            # Structured datasets (e.g. USGS CSV) emit distinct series/categories per row
            if (
                not has_conflict_link
                and f1.source_id == f2.source_id
                and (
                    f1.category != f2.category
                    or f1.claim_type != f2.claim_type
                    or (
                        f1.evidence_excerpt_or_location
                        and f2.evidence_excerpt_or_location
                        and f1.evidence_excerpt_or_location != f2.evidence_excerpt_or_location
                    )
                )
            ):
                continue

            reasons: list[str] = []
            shared_entities = sorted(e1 & e2)
            sim = _jaccard(t1, _tokens(f"{f2.title}"))

            same_source = s1.canonical_url == s2.canonical_url or (
                s1.content_hash and s1.content_hash == s2.content_hash
            )
            if same_source and (shared_entities or sim >= 0.45):
                reasons.append("shared_source_provenance")
            if shared_entities and f1.category == f2.category:
                reasons.append(
                    f"shared_entity_and_category ({', '.join(shared_entities)} · {f1.category})"
                )
            if sim >= 0.50:
                reasons.append(f"high_claim_token_overlap ({sim:.2f})")

            if not reasons and not has_conflict_link:
                continue

            seen_finding_pairs.add(pair_key)
            if has_conflict_link:
                reasons.append("conflicting_numerical_claim_preserved")
                recommended = "preserve_side_by_side_conflict"
            else:
                recommended = "review_and_supersede_if_redundant"

            base_floor = 0.72 if "shared_source_provenance" in reasons else 0.58
            score = round(min(1.0, max(sim, base_floor)), 2)
            finding_clusters.append(
                DuplicateClusterSchema(
                    cluster_id=f"dup-find-{f1.finding_id}-{f2.finding_id}",
                    record_type="finding",
                    similarity_score=score,
                    match_reasons=reasons,
                    recommended_action=recommended,  # type: ignore[arg-type]
                    items=[
                        DuplicateRecordItemSchema(
                            record_type="finding",
                            record_id=f1.finding_id,
                            title=f1.title,
                            agent_or_sector=f1.agent_id,
                            source_id=f1.source_id,
                            status=f1.status,
                            is_illustrative=f1.is_illustrative,
                        ),
                        DuplicateRecordItemSchema(
                            record_type="finding",
                            record_id=f2.finding_id,
                            title=f2.title,
                            agent_or_sector=f2.agent_id,
                            source_id=f2.source_id,
                            status=f2.status,
                            is_illustrative=f2.is_illustrative,
                        ),
                    ],
                )
            )

    opp_query = db.query(OpportunityORM)
    if owner_id == DEFAULT_WORKSPACE_OWNER:
        opp_query = opp_query.filter(OpportunityORM.owner_id == DEFAULT_WORKSPACE_OWNER)
    else:
        opp_query = opp_query.filter(
            OpportunityORM.owner_id.in_([DEFAULT_WORKSPACE_OWNER, owner_id])
        )
    opp_rows = opp_query.order_by(OpportunityORM.opportunity_id.asc()).all()
    score_map = {
        s.opportunity_id: s.status
        for s in db.query(OpportunityScoreORM).all()
    }

    opp_clusters: list[DuplicateClusterSchema] = []
    for i, o1 in enumerate(opp_rows):
        t1 = _tokens(f"{o1.title} {o1.summary}")
        hs1 = set(o1.primary_hs_codes_json)
        for o2 in opp_rows[i + 1 :]:
            reasons = []
            hs_overlap = sorted(hs1 & set(o2.primary_hs_codes_json))
            sim = _jaccard(t1, _tokens(f"{o2.title} {o2.summary}"))

            if hs_overlap:
                reasons.append(f"shared_hs_codes ({', '.join(hs_overlap)})")
            if sim >= 0.35:
                reasons.append(f"high_opportunity_text_overlap ({sim:.2f})")

            if not reasons:
                continue

            recommended_opp = (
                "review_and_supersede_if_redundant"
                if sim >= 0.45
                else "link_as_related_corridor"
            )
            opp_clusters.append(
                DuplicateClusterSchema(
                    cluster_id=f"dup-opp-{o1.opportunity_id}-{o2.opportunity_id}",
                    record_type="opportunity",
                    similarity_score=round(min(1.0, max(sim, 0.55 if hs_overlap else sim)), 2),
                    match_reasons=reasons,
                    recommended_action=recommended_opp,  # type: ignore[arg-type]
                    items=[
                        DuplicateRecordItemSchema(
                            record_type="opportunity",
                            record_id=o1.opportunity_id,
                            title=o1.title,
                            agent_or_sector=o1.sector,
                            source_id=None,
                            status=score_map.get(o1.opportunity_id, "unknown"),
                            is_illustrative=o1.is_illustrative,
                        ),
                        DuplicateRecordItemSchema(
                            record_type="opportunity",
                            record_id=o2.opportunity_id,
                            title=o2.title,
                            agent_or_sector=o2.sector,
                            source_id=None,
                            status=score_map.get(o2.opportunity_id, "unknown"),
                            is_illustrative=o2.is_illustrative,
                        ),
                    ],
                )
            )

    return DeduplicationReportSchema(
        generated_at=now,
        finding_clusters=finding_clusters,
        opportunity_clusters=opp_clusters,
        canonical_aliases_checked=alias_count,
        auto_merged_count=0,
    )
