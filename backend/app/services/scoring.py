"""Versioned 9-dimension opportunity scoring model with evidence and risk gates."""

from dataclasses import dataclass
from datetime import UTC, datetime

from app.schemas.domain import (
    DimensionScoreSchema,
    OpportunityDimensionKey,
    OpportunityScoreSchema,
    ScaleTier,
)

SCORE_MODEL_VERSION = "v1.0-baseline"


@dataclass(frozen=True)
class DimensionSpec:
    """Baseline dimension definition."""

    key: OpportunityDimensionKey
    label: str
    default_weight: float
    is_core: bool


BASELINE_DIMENSION_SPECS: tuple[DimensionSpec, ...] = (
    DimensionSpec("market_demand_growth", "Market demand & growth", 0.15, False),
    DimensionSpec("profitability_potential", "Profitability potential", 0.20, True),
    DimensionSpec("technology_advantage", "Technology advantage", 0.15, True),
    DimensionSpec("import_substitution_potential", "Import substitution potential", 0.15, True),
    DimensionSpec("environmental_impact", "Environmental impact", 0.10, False),
    DimensionSpec("manufacturing_feasibility", "Manufacturing feasibility", 0.10, False),
    DimensionSpec("export_potential", "Export potential", 0.05, False),
    DimensionSpec("capital_efficiency", "Capital efficiency", 0.05, False),
    DimensionSpec("government_support", "Government support", 0.05, False),
)


@dataclass(frozen=True)
class DimensionInput:
    """Input evidence and score for a single dimension prior to gating."""

    dimension: OpportunityDimensionKey
    score: float | None
    evidence_ids: list[str]
    rationale: str


def evaluate_opportunity_score(
    dimension_inputs: list[DimensionInput],
    finding_confidences: list[float],
    trl_scale: ScaleTier,
    benchmark_gross_margin_pct: float | None = None,
    has_pilot_validation: bool = False,
    restricted_feedstock: bool = False,
    weight_overrides: dict[OpportunityDimensionKey, float] | None = None,
    calculated_at: datetime | None = None,
) -> OpportunityScoreSchema:
    """Compute a versioned 9-dimension score without mutating evidence or inflating gaps."""
    input_map = {item.dimension: item for item in dimension_inputs}

    weights: dict[OpportunityDimensionKey, float] = {
        spec.key: (
            weight_overrides[spec.key]
            if weight_overrides and spec.key in weight_overrides
            else spec.default_weight
        )
        for spec in BASELINE_DIMENSION_SPECS
    }
    weight_sum = sum(weights.values())
    if abs(weight_sum - 1.0) > 1e-3:
        raise ValueError(f"Opportunity scoring weights must sum to 1.0, got {weight_sum:.4f}.")

    dimensions: list[DimensionScoreSchema] = []
    missing_core = 0
    missing_total = 0

    for spec in BASELINE_DIMENSION_SPECS:
        item = input_map.get(spec.key)
        has_evidence = bool(item and item.score is not None and len(item.evidence_ids) > 0)
        if not has_evidence:
            missing_total += 1
            if spec.is_core:
                missing_core += 1

        dimensions.append(
            DimensionScoreSchema(
                dimension=spec.key,
                label=spec.label,
                weight=weights[spec.key],
                is_core=spec.is_core,
                score=item.score if has_evidence and item else None,
                evidence_ids=list(item.evidence_ids) if item else [],
                rationale=(
                    item.rationale if item else "No sourced evidence linked for this dimension yet."
                ),
                has_evidence=has_evidence,
            )
        )

    blocking_risk_flags: list[str] = []
    if benchmark_gross_margin_pct is not None and benchmark_gross_margin_pct < 0:
        blocking_risk_flags.append("negative_benchmark_gross_margin")
    if trl_scale == "laboratory" and not has_pilot_validation:
        blocking_risk_flags.append("lab_only_trl_without_pilot")
    if restricted_feedstock:
        blocking_risk_flags.append("restricted_feedstock")

    # Enforce v1.1 insufficient_evidence gate (>=2 core or >=3 total missing dimensions)
    if missing_core >= 2 or missing_total >= 3:
        status = "insufficient_evidence"
        attractiveness_score = None
    else:
        status = "scored"
        covered_weight = sum(dim.weight for dim in dimensions if dim.score is not None)
        weighted_sum = sum(
            (dim.score or 0.0) * dim.weight for dim in dimensions if dim.score is not None
        )
        attractiveness_score = (
            round(weighted_sum / covered_weight, 1) if covered_weight > 0 else None
        )

    coverage_ratio = (len(BASELINE_DIMENSION_SPECS) - missing_total) / len(BASELINE_DIMENSION_SPECS)
    avg_finding_confidence = (
        sum(finding_confidences) / len(finding_confidences) if finding_confidences else 0.0
    )
    confidence_score = round(min(1.0, max(0.0, coverage_ratio * avg_finding_confidence)), 2)

    return OpportunityScoreSchema(
        score_model_version=SCORE_MODEL_VERSION,
        calculated_at=calculated_at or datetime.now(UTC),
        status=status,
        attractiveness_score=attractiveness_score,
        confidence_score=confidence_score,
        missing_core_dimensions=missing_core,
        missing_total_dimensions=missing_total,
        blocking_risk_flags=blocking_risk_flags,
        dimensions=dimensions,
    )
