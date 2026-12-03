"""Evidence validation, entity alias resolution, freshness SLA, and conflict detection."""

from collections import defaultdict
from datetime import UTC, datetime, timedelta

from app.schemas.domain import (
    Cadence,
    CanonicalEntitySchema,
    EvidenceFindingSchema,
    FindingConflictSchema,
    FreshnessState,
)

STALENESS_WINDOWS: dict[Cadence, timedelta] = {
    "daily": timedelta(hours=48),
    "weekly": timedelta(days=10),
    "monthly": timedelta(days=45),
    "annual": timedelta(days=426),
}


def compute_freshness_state(
    retrieved_at: datetime | None,
    cadence: Cadence,
    now: datetime | None = None,
) -> FreshnessState:
    """Evaluate freshness per Specification v1.1 cadence SLAs."""
    if retrieved_at is None:
        return "unknown"
    if cadence == "ad_hoc":
        return "fresh"

    current = now or datetime.now(UTC)
    retrieved_utc = (
        retrieved_at.replace(tzinfo=UTC)
        if retrieved_at.tzinfo is None
        else retrieved_at.astimezone(UTC)
    )
    window = STALENESS_WINDOWS[cadence]
    return "stale_data" if (current - retrieved_utc) > window else "fresh"


def resolve_entity_alias(
    query: str,
    entities: list[CanonicalEntitySchema],
) -> CanonicalEntitySchema | None:
    """Match an alias, code, or canonical name case-insensitively to one canonical entity."""
    normalized = query.strip().casefold()
    if not normalized:
        return None

    for entity in entities:
        if entity.canonical_name.strip().casefold() == normalized:
            return entity
        if entity.canonical_code and entity.canonical_code.strip().casefold() == normalized:
            return entity
        if any(alias.strip().casefold() == normalized for alias in entity.aliases):
            return entity
    return None


def detect_claim_conflicts(
    findings: list[EvidenceFindingSchema],
) -> dict[str, list[FindingConflictSchema]]:
    """Identify findings with differing values on the same category/entity/unit tuple."""
    groups: dict[tuple[str, tuple[str, ...], str], list[EvidenceFindingSchema]] = defaultdict(list)
    for finding in findings:
        if finding.value is None:
            continue
        key = (
            finding.category.strip().casefold(),
            tuple(sorted(finding.entity_ids)),
            (finding.unit or "").strip().casefold(),
        )
        groups[key].append(finding)

    conflicts_by_id: dict[str, list[FindingConflictSchema]] = {}
    for group in groups.values():
        distinct_values = {str(item.value).strip() for item in group}
        if len(distinct_values) <= 1:
            continue
        for item in group:
            others = [
                FindingConflictSchema(
                    conflicting_finding_id=other.finding_id,
                    summary=f"Conflicting {other.unit or 'claim'} value vs. {item.value}",
                    source_title=other.source_title,
                    claim_value=f"{other.value} {other.unit or ''}".strip(),
                )
                for other in group
                if other.finding_id != item.finding_id and str(other.value) != str(item.value)
            ]
            if others:
                conflicts_by_id[item.finding_id] = others
    return conflicts_by_id
