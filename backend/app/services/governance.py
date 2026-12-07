"""Transactional Phase 3 governance workflows: finding review, approval gates & score scenarios."""

from datetime import UTC, datetime
from uuid import uuid4

from sqlalchemy.orm import Session

from app.models.entities import (
    AuditEventORM,
    EvidenceFindingORM,
    OpportunityORM,
    OpportunityScoreORM,
    SourceRecordORM,
)
from app.schemas.domain import (
    AuditEventSchema,
    FindingReviewRequest,
    FindingReviewResponse,
    OpportunityApprovalRequest,
    OpportunityApprovalResponse,
    ScoreScenarioRequest,
    ScoreScenarioResponse,
)
from app.services.research_store import (
    DEFAULT_WORKSPACE_OWNER,
    _ensure_utc,
    _hydrate_finding,
    _to_summary,
    ensure_anchor_workspace_seeded,
    get_opportunity_detail_from_db,
)
from app.services.scoring import DimensionInput, evaluate_opportunity_score


class ApprovalGateBlockedError(Exception):
    """Raised when an approval transition violates evidence or blocking-risk gates."""

    def __init__(self, blockers: list[str], message: str) -> None:
        self.blockers = blockers
        super().__init__(message)


def review_finding_in_db(
    db: Session,
    finding_id: str,
    payload: FindingReviewRequest,
) -> FindingReviewResponse:
    """Update finding review status without altering historical claims, writing an audit event."""
    ensure_anchor_workspace_seeded(db)
    pair = (
        db.query(EvidenceFindingORM, SourceRecordORM)
        .join(SourceRecordORM, EvidenceFindingORM.source_id == SourceRecordORM.source_id)
        .filter(EvidenceFindingORM.finding_id == finding_id)
        .first()
    )
    if pair is None:
        raise LookupError(f"Finding '{finding_id}' was not found.")
    finding_row, src_row = pair

    if payload.status == "superseded":
        if not payload.superseded_by_finding_id:
            raise ValueError(
                "superseded_by_finding_id is required when marking a finding superseded."
            )
        if payload.superseded_by_finding_id == finding_id:
            raise ValueError("A finding cannot supersede itself.")
        if db.get(EvidenceFindingORM, payload.superseded_by_finding_id) is None:
            raise ValueError(
                f"Replacement finding '{payload.superseded_by_finding_id}' was not found."
            )

    prev_status = finding_row.status
    now = datetime.now(UTC)
    finding_row.status = payload.status

    detail_parts = [
        f"Status changed {prev_status} -> {payload.status}",
        f"Rationale: {payload.rationale.strip()}",
    ]
    if payload.superseded_by_finding_id:
        detail_parts.append(f"Superseded by: {payload.superseded_by_finding_id}")

    audit_orm = AuditEventORM(
        event_id=f"aud-frev-{uuid4().hex[:8]}",
        entity_type="finding",
        entity_id=finding_id,
        action=f"finding_marked_{payload.status}",
        actor=payload.reviewer.strip(),
        detail=" | ".join(detail_parts),
        created_at=now,
    )

    try:
        db.add(audit_orm)
        db.commit()
    except Exception:
        db.rollback()
        raise

    return FindingReviewResponse(
        finding=_hydrate_finding(finding_row, src_row, now),
        audit_event=AuditEventSchema(
            event_id=audit_orm.event_id,
            entity_type=audit_orm.entity_type,
            entity_id=audit_orm.entity_id,
            action=audit_orm.action,
            actor=audit_orm.actor,
            detail=audit_orm.detail,
            created_at=_ensure_utc(audit_orm.created_at),
        ),
    )


def review_opportunity_in_db(
    db: Session,
    opportunity_id: str,
    payload: OpportunityApprovalRequest,
    owner_id: str = DEFAULT_WORKSPACE_OWNER,
) -> OpportunityApprovalResponse:
    """Apply an audited approval workflow action enforcing v1.1 evidence and risk gates."""
    ensure_anchor_workspace_seeded(db)
    opp = db.get(OpportunityORM, opportunity_id)
    if opp is None or opp.owner_id not in {DEFAULT_WORKSPACE_OWNER, owner_id}:
        raise LookupError(f"Opportunity '{opportunity_id}' not found.")

    score_row = (
        db.query(OpportunityScoreORM)
        .filter(OpportunityScoreORM.opportunity_id == opportunity_id)
        .first()
    )

    blockers: list[str] = []
    if score_row is None:
        blockers.append("missing_score_record")
    else:
        if score_row.status == "insufficient_evidence":
            blockers.append("insufficient_evidence_gate")
        blockers.extend(score_row.blocking_risk_flags_json)

    requires_gate_check = payload.action in ("approve_for_feasibility", "clear_review_gate")
    gate_overridden = False

    if requires_gate_check and blockers:
        justification = (payload.override_justification or "").strip()
        if not payload.override_gate or len(justification) < 15:
            raise ApprovalGateBlockedError(
                blockers=blockers,
                message=(
                    f"Approval blocked by active gates ({', '.join(blockers)}). "
                    "Supply override_gate=true with written override_justification (>=15 chars) "
                    "or resolve missing evidence first."
                ),
            )
        gate_overridden = True

    now = datetime.now(UTC)
    if payload.action in ("approve_for_feasibility", "clear_review_gate"):
        opp.needs_human_review = False
    else:
        opp.needs_human_review = True
    opp.updated_at = now

    action_label = (
        f"{payload.action}_with_override" if gate_overridden else payload.action
    )
    detail_parts = [
        f"Decision={payload.action}",
        f"Rationale: {payload.rationale.strip()}",
    ]
    if blockers:
        detail_parts.append(f"Active gates: {', '.join(blockers)}")
    if gate_overridden:
        detail_parts.append(
            f"Gate override justification: {(payload.override_justification or '').strip()}"
        )

    audit_orm = AuditEventORM(
        event_id=f"aud-opp-{uuid4().hex[:8]}",
        entity_type="opportunity",
        entity_id=opportunity_id,
        action=action_label,
        actor=payload.reviewer.strip(),
        detail=" | ".join(detail_parts),
        created_at=now,
    )

    try:
        db.add(audit_orm)
        db.commit()
    except Exception:
        db.rollback()
        raise

    return OpportunityApprovalResponse(
        opportunity=_to_summary(opp, score_row),
        gate_overridden=gate_overridden,
        active_blockers=blockers,
        audit_event=AuditEventSchema(
            event_id=audit_orm.event_id,
            entity_type=audit_orm.entity_type,
            entity_id=audit_orm.entity_id,
            action=audit_orm.action,
            actor=audit_orm.actor,
            detail=audit_orm.detail,
            created_at=_ensure_utc(audit_orm.created_at),
        ),
    )


def simulate_opportunity_weight_scenario(
    db: Session,
    opportunity_id: str,
    payload: ScoreScenarioRequest,
    owner_id: str = DEFAULT_WORKSPACE_OWNER,
) -> ScoreScenarioResponse:
    """Compute a temporary 9-dimension weight scenario without mutating baseline DB scores."""
    detail = get_opportunity_detail_from_db(db=db, opportunity_id=opportunity_id, owner_id=owner_id)
    if detail is None:
        raise LookupError(f"Opportunity '{opportunity_id}' not found.")

    baseline = detail.score
    dim_inputs = [
        DimensionInput(
            dimension=d.dimension,
            score=d.score,
            evidence_ids=list(d.evidence_ids),
            rationale=d.rationale,
        )
        for d in baseline.dimensions
    ]
    finding_confidences = (
        [f.confidence_score for f in detail.findings] or [baseline.confidence_score]
    )
    has_pilot = any(
        r.trl_scale in ("pilot", "demonstration", "commercial") for r in detail.process_routes
    )
    restricted = "restricted_feedstock" in baseline.blocking_risk_flags
    neg_margin = -1.0 if "negative_benchmark_gross_margin" in baseline.blocking_risk_flags else None

    simulated = evaluate_opportunity_score(
        dimension_inputs=dim_inputs,
        finding_confidences=finding_confidences,
        trl_scale=detail.trl_scale,
        benchmark_gross_margin_pct=neg_margin,
        has_pilot_validation=has_pilot,
        restricted_feedstock=restricted,
        weight_overrides=payload.weight_overrides,
        calculated_at=datetime.now(UTC),
    )

    delta: float | None = None
    if baseline.attractiveness_score is not None and simulated.attractiveness_score is not None:
        delta = round(simulated.attractiveness_score - baseline.attractiveness_score, 1)

    return ScoreScenarioResponse(
        opportunity_id=opportunity_id,
        scenario_name=payload.scenario_name.strip(),
        baseline_score=baseline,
        simulated_score=simulated,
        delta_attractiveness=delta,
        baseline_mutated=False,
    )
