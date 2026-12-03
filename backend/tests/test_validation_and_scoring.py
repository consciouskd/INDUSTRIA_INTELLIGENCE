"""Unit tests for validation, staleness SLAs, aliasing, conflict tracking, and scoring."""

from datetime import UTC, datetime, timedelta

import pytest

from app.fixtures.anchor_data import ANCHOR_ENTITIES, ANCHOR_FINDINGS
from app.services.scoring import (
    BASELINE_DIMENSION_SPECS,
    DimensionInput,
    evaluate_opportunity_score,
)
from app.services.validation import (
    compute_freshness_state,
    detect_claim_conflicts,
    resolve_entity_alias,
)


def test_freshness_sla_thresholds() -> None:
    now = datetime(2026, 12, 4, 12, 0, tzinfo=UTC)
    assert compute_freshness_state(now - timedelta(hours=40), "daily", now=now) == "fresh"
    assert compute_freshness_state(now - timedelta(hours=49), "daily", now=now) == "stale_data"
    assert compute_freshness_state(now - timedelta(days=11), "weekly", now=now) == "stale_data"
    assert compute_freshness_state(now - timedelta(days=46), "monthly", now=now) == "stale_data"
    assert compute_freshness_state(None, "monthly", now=now) == "unknown"


def test_canonical_entity_alias_resolution() -> None:
    lfp = resolve_entity_alias("LiFePO4", ANCHOR_ENTITIES)
    assert lfp is not None
    assert lfp.entity_id == "ent-mat-lfp"

    hs = resolve_entity_alias("8507.60", ANCHOR_ENTITIES)
    assert hs is not None
    assert hs.entity_id == "ent-hs-85076000"

    assert resolve_entity_alias("unknown-material", ANCHOR_ENTITIES) is None


def test_conflict_detection_preserves_both_claims() -> None:
    conflicts = detect_claim_conflicts(ANCHOR_FINDINGS)
    assert "find-demo-004" in conflicts
    assert "find-demo-005" in conflicts
    assert conflicts["find-demo-004"][0].conflicting_finding_id == "find-demo-005"
    assert conflicts["find-demo-005"][0].conflicting_finding_id == "find-demo-004"


def test_baseline_weights_sum_to_one() -> None:
    total = sum(spec.default_weight for spec in BASELINE_DIMENSION_SPECS)
    assert pytest.approx(1.0) == total


def test_scoring_insufficient_evidence_gate_on_missing_core_dimensions() -> None:
    result = evaluate_opportunity_score(
        dimension_inputs=[
            DimensionInput("market_demand_growth", 80.0, ["f1"], "Sourced"),
            DimensionInput("environmental_impact", 85.0, ["f2"], "Sourced"),
            DimensionInput("government_support", 75.0, ["f3"], "Sourced"),
        ],
        finding_confidences=[0.9],
        trl_scale="laboratory",
        has_pilot_validation=False,
        benchmark_gross_margin_pct=-4.5,
    )
    assert result.status == "insufficient_evidence"
    assert result.attractiveness_score is None
    assert result.missing_core_dimensions == 3
    assert "negative_benchmark_gross_margin" in result.blocking_risk_flags
    assert "lab_only_trl_without_pilot" in result.blocking_risk_flags


def test_scenario_weight_override_rejects_invalid_sum() -> None:
    with pytest.raises(ValueError, match="sum to 1.0"):
        evaluate_opportunity_score(
            dimension_inputs=[],
            finding_confidences=[],
            trl_scale="pilot",
            weight_overrides={"profitability_potential": 0.90},
        )
