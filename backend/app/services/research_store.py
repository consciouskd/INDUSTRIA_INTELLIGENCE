"""Transactional PostgreSQL/SQLAlchemy persistence for the core research workspace.

Replaces module-level in-memory stores for anchor/promoted opportunities,
research notes, pinned evidence, compare selections, and Ask Industria Q&A history.
"""

from __future__ import annotations

import re
from datetime import UTC, datetime
from uuid import uuid4

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.fixtures.anchor_data import ANCHOR_OPPORTUNITIES, seed_anchor_fixtures
from app.models.entities import (
    AuditEventORM,
    CompareSelectionORM,
    EvidenceFindingORM,
    FinancialScenarioORM,
    OpportunityORM,
    OpportunityScoreORM,
    PinnedEvidenceORM,
    ProcessRouteORM,
    ResearchHistoryORM,
    ResearchNoteORM,
    SourceRecordORM,
    TradeObservationORM,
)
from app.schemas.domain import (
    AuditEventSchema,
    Cadence,
    CitationRefSchema,
    ClaimType,
    CompareSelectionResponse,
    DimensionScoreSchema,
    EvidenceFindingSchema,
    FinancialLayerMetrics,
    FinancialScenarioSchema,
    FindingConflictSchema,
    FindingStatus,
    OpportunityDetailSchema,
    OpportunityScoreSchema,
    OpportunitySummarySchema,
    PinCreateRequest,
    PinnedEvidenceSchema,
    ProcessRouteSchema,
    ProcessStageSchema,
    PromoteCandidateRequest,
    PromoteCandidateResponse,
    ResearchAskResponse,
    ResearchHistoryItemSchema,
    ResearchNoteCreate,
    ResearchNoteSchema,
    ScaleTier,
    SourceRecordSchema,
    TradeObservationSchema,
)
from app.services.scoring import DimensionInput, evaluate_opportunity_score
from app.services.validation import compute_freshness_state

DEFAULT_WORKSPACE_OWNER = "default_workspace"
_OWNER_PATTERN = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:-]{0,119}$")


def _ensure_utc(dt: datetime) -> datetime:
    if dt.tzinfo is None:
        return dt.replace(tzinfo=UTC)
    return dt.astimezone(UTC)


def resolve_workspace_owner(owner_header: str | None) -> str:
    """Resolve and sanitize the workspace/session boundary identifier."""
    if not owner_header:
        return DEFAULT_WORKSPACE_OWNER
    cleaned = owner_header.strip()
    if not cleaned or not _OWNER_PATTERN.match(cleaned):
        return DEFAULT_WORKSPACE_OWNER
    return cleaned


def ensure_anchor_workspace_seeded(db: Session) -> None:
    """Idempotently ensure anchor opportunities and canonical evidence exist in DB."""
    anchor_ids = [opp.opportunity_id for opp in ANCHOR_OPPORTUNITIES]
    if not anchor_ids:
        return
    existing_count = (
        db.query(OpportunityORM).filter(OpportunityORM.opportunity_id.in_(anchor_ids)).count()
    )
    if existing_count < len(anchor_ids):
        seed_anchor_fixtures(db)


def _hydrate_finding(
    row: EvidenceFindingORM, src: SourceRecordORM, now: datetime
) -> EvidenceFindingSchema:
    parsed_val: float | str | None = row.value_text
    if row.value_text is not None:
        try:
            parsed_val = float(row.value_text)
        except ValueError:
            parsed_val = row.value_text

    cadence: Cadence = src.cadence  # type: ignore[assignment]
    claim_type: ClaimType = row.claim_type  # type: ignore[assignment]
    status: FindingStatus = row.status  # type: ignore[assignment]
    retrieved_utc = _ensure_utc(src.retrieved_at)

    return EvidenceFindingSchema(
        finding_id=row.finding_id,
        agent_id=row.agent_id,
        run_id=row.run_id,
        title=row.title,
        summary=row.summary,
        category=row.category,
        geography=row.geography,
        entity_ids=list(row.entity_ids),
        claim_type=claim_type,
        claim=row.claim,
        value=parsed_val,
        unit=row.unit,
        period=row.period,
        event_date=row.event_date,
        source_id=row.source_id,
        source_url=src.canonical_url,
        source_title=src.title,
        publisher=src.publisher,
        publication_date=src.publication_date,
        retrieved_at=retrieved_utc,
        evidence_excerpt_or_location=row.evidence_excerpt_or_location,
        source_quality=row.source_quality,
        confidence_score=row.confidence_score,
        confidence_rationale=row.confidence_rationale,
        limitations=row.limitations,
        conflicts=[FindingConflictSchema.model_validate(c) for c in row.conflicts_json],
        next_validation_step=row.next_validation_step,
        status=status,
        freshness=compute_freshness_state(retrieved_utc, cadence, now=now),
        is_illustrative=row.is_illustrative,
    )


def _hydrate_source(src: SourceRecordORM, now: datetime) -> SourceRecordSchema:
    cadence: Cadence = src.cadence  # type: ignore[assignment]
    retrieved_utc = _ensure_utc(src.retrieved_at)
    return SourceRecordSchema(
        source_id=src.source_id,
        canonical_url=src.canonical_url,
        title=src.title,
        publisher=src.publisher,
        source_type=src.source_type,
        cadence=cadence,
        publication_date=src.publication_date,
        retrieved_at=retrieved_utc,
        content_hash=src.content_hash,
        license_notes=src.license_notes,
        quality_tier=src.quality_tier,  # type: ignore[arg-type]
        limitations=src.limitations,
        freshness=compute_freshness_state(retrieved_utc, cadence, now=now),
    )


def _hydrate_opportunity_score(score_row: OpportunityScoreORM) -> OpportunityScoreSchema:
    status_val = (
        "scored" if score_row.status == "scored" else "insufficient_evidence"
    )
    return OpportunityScoreSchema(
        score_model_version=score_row.score_model_version,
        calculated_at=_ensure_utc(score_row.calculated_at),
        status=status_val,  # type: ignore[arg-type]
        attractiveness_score=score_row.attractiveness_score,
        confidence_score=score_row.confidence_score,
        missing_core_dimensions=score_row.missing_core_dimensions,
        missing_total_dimensions=score_row.missing_total_dimensions,
        blocking_risk_flags=list(score_row.blocking_risk_flags_json),
        dimensions=[DimensionScoreSchema.model_validate(d) for d in score_row.dimensions_json],
    )


def _to_summary(
    opp: OpportunityORM, score: OpportunityScoreORM | None
) -> OpportunitySummarySchema:
    trl_scale: ScaleTier = opp.trl_scale  # type: ignore[assignment]
    if score is None:
        score_status: str = "insufficient_evidence"
        attractiveness = None
        confidence = 0.0
        flags: list[str] = ["missing_score_record"]
    else:
        score_status = "scored" if score.status == "scored" else "insufficient_evidence"
        attractiveness = score.attractiveness_score
        confidence = score.confidence_score
        flags = list(score.blocking_risk_flags_json)

    return OpportunitySummarySchema(
        opportunity_id=opp.opportunity_id,
        title=opp.title,
        sector=opp.sector,
        corridor=opp.corridor,
        summary=opp.summary,
        primary_hs_codes=list(opp.primary_hs_codes_json),
        trl_scale=trl_scale,
        score_status=score_status,  # type: ignore[arg-type]
        attractiveness_score=attractiveness,
        confidence_score=confidence,
        blocking_risk_flags=flags,
        needs_human_review=opp.needs_human_review,
        is_illustrative=opp.is_illustrative,
    )


def list_opportunities_from_db(
    db: Session,
    sector: str | None = None,
    corridor: str | None = None,
    hs_code: str | None = None,
    owner_id: str = DEFAULT_WORKSPACE_OWNER,
) -> list[OpportunitySummarySchema]:
    """List seeded anchor + owner-scoped opportunities from PostgreSQL/SQLAlchemy."""
    ensure_anchor_workspace_seeded(db)

    query = db.query(OpportunityORM)
    if owner_id == DEFAULT_WORKSPACE_OWNER:
        query = query.filter(OpportunityORM.owner_id == DEFAULT_WORKSPACE_OWNER)
    else:
        query = query.filter(OpportunityORM.owner_id.in_([DEFAULT_WORKSPACE_OWNER, owner_id]))

    rows = query.order_by(
        OpportunityORM.created_at.asc(),
        OpportunityORM.opportunity_id.asc(),
    ).all()
    if not rows:
        return []

    opp_ids = [row.opportunity_id for row in rows]
    scores = (
        db.query(OpportunityScoreORM)
        .filter(OpportunityScoreORM.opportunity_id.in_(opp_ids))
        .all()
    )
    score_map = {score.opportunity_id: score for score in scores}

    results: list[OpportunitySummarySchema] = []
    for opp in rows:
        if sector and sector.lower() not in opp.sector.lower():
            continue
        if corridor and corridor.lower() not in opp.corridor.lower():
            continue
        if hs_code and hs_code not in opp.primary_hs_codes_json:
            continue
        results.append(_to_summary(opp, score_map.get(opp.opportunity_id)))

    anchor_order = {opp.opportunity_id: idx for idx, opp in enumerate(ANCHOR_OPPORTUNITIES)}
    mfg_order = {
        "opp-mfg-li-refining-polishing": 100,
        "opp-mfg-lfp-pcam-precursor": 101,
        "opp-mfg-lfp-cam-powder": 102,
        "opp-mfg-lfp-cell-acc": 103,
    }
    results.sort(
        key=lambda item: (
            anchor_order.get(item.opportunity_id, mfg_order.get(item.opportunity_id, 10_000)),
            item.opportunity_id,
        )
    )
    return results


def get_opportunity_detail_from_db(
    db: Session,
    opportunity_id: str,
    owner_id: str = DEFAULT_WORKSPACE_OWNER,
) -> OpportunityDetailSchema | None:
    """Load full evidence-backed opportunity detail from database."""
    ensure_anchor_workspace_seeded(db)
    now = datetime.now(UTC)

    opp = db.get(OpportunityORM, opportunity_id)
    if opp is None:
        return None
    if opp.owner_id not in {DEFAULT_WORKSPACE_OWNER, owner_id}:
        return None

    score_row = (
        db.query(OpportunityScoreORM)
        .filter(OpportunityScoreORM.opportunity_id == opportunity_id)
        .first()
    )
    score = (
        _hydrate_opportunity_score(score_row)
        if score_row is not None
        else evaluate_opportunity_score(
            dimension_inputs=[],
            finding_confidences=[0.0],
            trl_scale="unknown",
        )
    )

    referenced_finding_ids = {
        fid
        for dim in score.dimensions
        for fid in dim.evidence_ids
    }

    finding_query = db.query(EvidenceFindingORM, SourceRecordORM).join(
        SourceRecordORM, EvidenceFindingORM.source_id == SourceRecordORM.source_id
    )
    if referenced_finding_ids:
        finding_rows = finding_query.filter(
            (EvidenceFindingORM.opportunity_id == opportunity_id)
            | (EvidenceFindingORM.finding_id.in_(referenced_finding_ids))
        ).all()
    else:
        finding_rows = finding_query.filter(
            EvidenceFindingORM.opportunity_id == opportunity_id
        ).all()
    findings = [_hydrate_finding(row, src, now) for row, src in finding_rows]

    trade_rows = (
        db.query(TradeObservationORM, SourceRecordORM)
        .join(SourceRecordORM, TradeObservationORM.source_id == SourceRecordORM.source_id)
        .filter(TradeObservationORM.opportunity_id == opportunity_id)
        .all()
    )
    trades = [
        TradeObservationSchema(
            observation_id=obs.observation_id,
            hs_code=obs.hs_code,
            hs_revision=obs.hs_revision,
            commodity_name=obs.commodity_name,
            period=obs.period,
            origin_country=obs.origin_country,
            is_china=obs.is_china,
            import_value_usd=obs.import_value_usd,
            import_value_inr_crore=obs.import_value_inr_crore,
            quantity=obs.quantity,
            quantity_unit=obs.quantity_unit,
            china_share_pct=obs.china_share_pct,
            yoy_growth_pct=obs.yoy_growth_pct,
            policy_levers=list(obs.policy_levers_json),
            source_id=obs.source_id,
            publication_date=obs.publication_date or src.publication_date,
            retrieved_at=_ensure_utc(obs.retrieved_at or src.retrieved_at),
            is_illustrative=obs.is_illustrative,
        )
        for obs, src in trade_rows
    ]

    if "85076000" in (opp.primary_hs_codes_json or []):
        from app.services.trade_analytics import compute_canonical_hs_import_summary
        from app.services.trade_store import load_trade_observations_from_db

        live_summary = compute_canonical_hs_import_summary(
            [t for t in load_trade_observations_from_db(db) if not t.is_illustrative],
            "85076000",
            prefer_live=True,
        )
        if live_summary is not None and live_summary.total_import_usd > 0:
            rep = live_summary.imports_latest[0]
            trades.insert(
                0,
                TradeObservationSchema(
                    observation_id=f"live-detail-8507-{live_summary.latest_period}",
                    hs_code="85076000",
                    hs_revision="HS2022",
                    commodity_name=live_summary.commodity_name,
                    period=live_summary.latest_period,
                    frequency="annual",
                    flow_direction="import",
                    origin_country="China (of All Direct Partners)",
                    is_china=True,
                    import_value_usd=live_summary.china_import_usd,
                    import_value_inr_crore=None,
                    quantity=round(live_summary.normalized_import_tonnes or 0.0, 2)
                    if live_summary.normalized_import_tonnes is not None
                    else None,
                    quantity_unit="tonnes"
                    if live_summary.normalized_import_tonnes is not None
                    else None,
                    normalized_qty_tonnes=live_summary.normalized_import_tonnes,
                    china_share_pct=live_summary.china_share_pct,
                    policy_levers=rep.policy_levers,
                    source_id=live_summary.source_id,
                    publication_date=rep.publication_date,
                    retrieved_at=rep.retrieved_at,
                    is_illustrative=False,
                ),
            )
            for dim in score.dimensions:
                if (
                    dim.dimension == "import_substitution_potential"
                    and "76%" in dim.rationale
                    and live_summary.china_share_pct is not None
                ):
                    dim.rationale = (
                        f"[DEMO FY26-H1 baseline: 76.0% China]; reconciled LIVE UN Comtrade "
                        f"{live_summary.latest_period} is {live_summary.china_share_pct}% China "
                        f"(${live_summary.total_import_usd / 1_000_000:,.2f}M total)."
                    )

    route_rows = (
        db.query(ProcessRouteORM, SourceRecordORM)
        .join(SourceRecordORM, ProcessRouteORM.source_id == SourceRecordORM.source_id)
        .filter(ProcessRouteORM.opportunity_id == opportunity_id)
        .all()
    )
    routes = [
        ProcessRouteSchema(
            route_id=route.route_id,
            opportunity_id=route.opportunity_id,
            agent_id=route.agent_id,
            run_id=route.run_id,
            route_category=(
                "manufacturing" if route.route_category == "manufacturing" else "recycling"
            ),
            material_name=route.material_name,
            route_name=route.route_name,
            trl_scale=route.trl_scale,  # type: ignore[arg-type]
            trl_level=route.trl_level,
            feedstock_basis=route.feedstock_basis,
            recovery_definition=route.recovery_definition,
            stages=[ProcessStageSchema.model_validate(s) for s in route.stages_json],
            entity_ids=list(route.entity_ids_json),
            reagents=list(route.reagents_json),
            machinery=list(route.machinery_json),
            emissions_effluent_notes=route.emissions_effluent_notes,
            capex_basis=dict(route.capex_basis_json),
            opex_basis=dict(route.opex_basis_json),
            boundary_notes=route.boundary_notes,
            last_verified_at=(
                _ensure_utc(route.last_verified_at) if route.last_verified_at else None
            ),
            source_id=route.source_id,
            source_title=src.title,
            source_url=src.canonical_url,
            publication_date=src.publication_date,
            freshness=compute_freshness_state(_ensure_utc(src.retrieved_at), src.cadence, now=now),  # type: ignore[arg-type]
            is_illustrative=route.is_illustrative,
        )
        for route, src in route_rows
    ]

    fin_rows = (
        db.query(FinancialScenarioORM)
        .filter(FinancialScenarioORM.opportunity_id == opportunity_id)
        .all()
    )
    financial_scenarios = [
        FinancialScenarioSchema(
            scenario_id=fin.scenario_id,
            scenario_name=fin.scenario_name,
            currency_basis=fin.currency_basis,
            horizon_years=fin.horizon_years,
            sourced_benchmarks=FinancialLayerMetrics.model_validate(fin.sourced_benchmarks_json),
            user_inputs=FinancialLayerMetrics.model_validate(fin.user_inputs_json),
            deterministic_outputs=FinancialLayerMetrics.model_validate(
                fin.deterministic_outputs_json
            ),
            required_measurements=list(fin.required_measurements_json),
            is_illustrative=fin.is_illustrative,
        )
        for fin in fin_rows
    ]

    audit_rows = (
        db.query(AuditEventORM)
        .filter(AuditEventORM.entity_id == opportunity_id)
        .order_by(AuditEventORM.created_at.desc())
        .all()
    )
    audit_events = [
        AuditEventSchema(
            event_id=evt.event_id,
            entity_type=evt.entity_type,
            entity_id=evt.entity_id,
            action=evt.action,
            actor=evt.actor,
            detail=evt.detail,
            created_at=_ensure_utc(evt.created_at),
        )
        for evt in audit_rows
    ]

    source_ids = (
        {f.source_id for f in findings}
        | {t.source_id for t in trades}
        | {r.source_id for r in routes}
    )
    sources = (
        [
            _hydrate_source(src, now)
            for src in db.query(SourceRecordORM)
            .filter(SourceRecordORM.source_id.in_(source_ids))
            .all()
        ]
        if source_ids
        else []
    )

    trl_scale: ScaleTier = opp.trl_scale  # type: ignore[assignment]
    return OpportunityDetailSchema(
        opportunity_id=opp.opportunity_id,
        title=opp.title,
        sector=opp.sector,
        corridor=opp.corridor,
        problem_statement=opp.problem_statement,
        summary=opp.summary,
        primary_hs_codes=list(opp.primary_hs_codes_json),
        trl_scale=trl_scale,
        needs_human_review=opp.needs_human_review,
        unknowns=list(opp.unknowns_json),
        validation_checklist=list(opp.validation_checklist_json),
        score=score,
        sources=sources,
        findings=findings,
        trade_observations=trades,
        process_routes=routes,
        financial_scenarios=financial_scenarios,
        audit_events=audit_events,
        is_illustrative=opp.is_illustrative,
    )


def list_notes_from_db(
    db: Session,
    owner_id: str = DEFAULT_WORKSPACE_OWNER,
) -> list[ResearchNoteSchema]:
    """List workspace-scoped research notes ordered newest first."""
    rows = (
        db.query(ResearchNoteORM)
        .filter(ResearchNoteORM.owner_id == owner_id)
        .order_by(ResearchNoteORM.created_at.desc())
        .all()
    )
    return [
        ResearchNoteSchema(
            note_id=row.note_id,
            owner_id=row.owner_id,
            title=row.title,
            body=row.body,
            pinned_finding_ids=list(row.pinned_finding_ids_json),
            opportunity_id=row.opportunity_id,
            created_at=_ensure_utc(row.created_at),
            updated_at=_ensure_utc(row.updated_at),
            is_illustrative=row.is_illustrative,
        )
        for row in rows
    ]


def create_note_in_db(
    db: Session,
    payload: ResearchNoteCreate,
    owner_id: str = DEFAULT_WORKSPACE_OWNER,
) -> ResearchNoteSchema:
    """Validate linked finding/opportunity references and persist a research note."""
    ensure_anchor_workspace_seeded(db)

    if payload.pinned_finding_ids:
        existing_findings = {
            row[0]
            for row in db.query(EvidenceFindingORM.finding_id)
            .filter(EvidenceFindingORM.finding_id.in_(payload.pinned_finding_ids))
            .all()
        }
        missing = [fid for fid in payload.pinned_finding_ids if fid not in existing_findings]
        if missing:
            raise ValueError(f"Unknown finding_id references: {', '.join(missing)}")

    if payload.opportunity_id is not None:
        opp = db.get(OpportunityORM, payload.opportunity_id)
        if opp is None or opp.owner_id not in {DEFAULT_WORKSPACE_OWNER, owner_id}:
            raise ValueError(f"Unknown opportunity_id: {payload.opportunity_id}")

    now = datetime.now(UTC)
    note_id = f"note-{uuid4().hex[:8]}"
    row = ResearchNoteORM(
        note_id=note_id,
        owner_id=owner_id,
        title=payload.title.strip(),
        body=payload.body.strip(),
        pinned_finding_ids_json=list(dict.fromkeys(payload.pinned_finding_ids)),
        opportunity_id=payload.opportunity_id,
        is_illustrative=True,
        created_at=now,
        updated_at=now,
    )
    try:
        db.add(row)
        db.commit()
    except Exception:
        db.rollback()
        raise

    return ResearchNoteSchema(
        note_id=row.note_id,
        owner_id=row.owner_id,
        title=row.title,
        body=row.body,
        pinned_finding_ids=list(row.pinned_finding_ids_json),
        opportunity_id=row.opportunity_id,
        created_at=_ensure_utc(row.created_at),
        updated_at=_ensure_utc(row.updated_at),
        is_illustrative=row.is_illustrative,
    )


def list_pinned_findings_from_db(
    db: Session,
    owner_id: str = DEFAULT_WORKSPACE_OWNER,
) -> list[PinnedEvidenceSchema]:
    """List workspace-scoped pinned evidence findings hydrated with source details."""
    ensure_anchor_workspace_seeded(db)
    now = datetime.now(UTC)
    rows = (
        db.query(PinnedEvidenceORM, EvidenceFindingORM, SourceRecordORM)
        .join(EvidenceFindingORM, PinnedEvidenceORM.finding_id == EvidenceFindingORM.finding_id)
        .join(SourceRecordORM, EvidenceFindingORM.source_id == SourceRecordORM.source_id)
        .filter(PinnedEvidenceORM.owner_id == owner_id)
        .order_by(PinnedEvidenceORM.created_at.desc())
        .all()
    )
    return [
        PinnedEvidenceSchema(
            pin_id=pin.pin_id,
            owner_id=pin.owner_id,
            finding_id=pin.finding_id,
            note=pin.note,
            created_at=_ensure_utc(pin.created_at),
            finding=_hydrate_finding(finding, src, now),
        )
        for pin, finding, src in rows
    ]


def pin_finding_in_db(
    db: Session,
    finding_id: str,
    payload: PinCreateRequest | None = None,
    owner_id: str = DEFAULT_WORKSPACE_OWNER,
) -> PinnedEvidenceSchema:
    """Idempotently pin an evidence finding inside the user's workspace."""
    ensure_anchor_workspace_seeded(db)
    now = datetime.now(UTC)

    finding_pair = (
        db.query(EvidenceFindingORM, SourceRecordORM)
        .join(SourceRecordORM, EvidenceFindingORM.source_id == SourceRecordORM.source_id)
        .filter(EvidenceFindingORM.finding_id == finding_id)
        .first()
    )
    if finding_pair is None:
        raise ValueError(f"Finding '{finding_id}' was not found.")
    finding_row, src_row = finding_pair

    existing = (
        db.query(PinnedEvidenceORM)
        .filter(
            PinnedEvidenceORM.owner_id == owner_id,
            PinnedEvidenceORM.finding_id == finding_id,
        )
        .first()
    )
    if existing is not None:
        if payload and payload.note is not None:
            existing.note = payload.note
            try:
                db.commit()
            except Exception:
                db.rollback()
                raise
        return PinnedEvidenceSchema(
            pin_id=existing.pin_id,
            owner_id=existing.owner_id,
            finding_id=existing.finding_id,
            note=existing.note,
            created_at=_ensure_utc(existing.created_at),
            finding=_hydrate_finding(finding_row, src_row, now),
        )

    pin_row = PinnedEvidenceORM(
        pin_id=f"pin-{uuid4().hex[:8]}",
        owner_id=owner_id,
        finding_id=finding_id,
        note=payload.note if payload else None,
        created_at=now,
    )
    try:
        db.add(pin_row)
        db.commit()
    except IntegrityError:
        db.rollback()
        existing = (
            db.query(PinnedEvidenceORM)
            .filter(
                PinnedEvidenceORM.owner_id == owner_id,
                PinnedEvidenceORM.finding_id == finding_id,
            )
            .first()
        )
        if existing is None:
            raise
        pin_row = existing
    except Exception:
        db.rollback()
        raise

    return PinnedEvidenceSchema(
        pin_id=pin_row.pin_id,
        owner_id=pin_row.owner_id,
        finding_id=pin_row.finding_id,
        note=pin_row.note,
        created_at=_ensure_utc(pin_row.created_at),
        finding=_hydrate_finding(finding_row, src_row, now),
    )


def unpin_finding_in_db(
    db: Session,
    finding_id: str,
    owner_id: str = DEFAULT_WORKSPACE_OWNER,
) -> bool:
    """Remove a pinned evidence item for the given workspace owner."""
    deleted = (
        db.query(PinnedEvidenceORM)
        .filter(
            PinnedEvidenceORM.owner_id == owner_id,
            PinnedEvidenceORM.finding_id == finding_id,
        )
        .delete(synchronize_session=False)
    )
    try:
        db.commit()
    except Exception:
        db.rollback()
        raise
    return deleted > 0


def list_compare_selection_from_db(
    db: Session,
    owner_id: str = DEFAULT_WORKSPACE_OWNER,
) -> CompareSelectionResponse:
    """Fetch persisted Opportunity Explorer compare selection for this workspace."""
    ensure_anchor_workspace_seeded(db)
    rows = (
        db.query(CompareSelectionORM)
        .filter(CompareSelectionORM.owner_id == owner_id)
        .order_by(CompareSelectionORM.created_at.asc())
        .all()
    )
    updated_at = max((_ensure_utc(r.created_at) for r in rows), default=datetime.now(UTC))
    return CompareSelectionResponse(
        owner_id=owner_id,
        opportunity_ids=[r.opportunity_id for r in rows],
        updated_at=updated_at,
    )


def replace_compare_selection_in_db(
    db: Session,
    opportunity_ids: list[str],
    owner_id: str = DEFAULT_WORKSPACE_OWNER,
) -> CompareSelectionResponse:
    """Atomically replace up to 3 persisted compare opportunity selections."""
    ensure_anchor_workspace_seeded(db)
    unique_ids = list(dict.fromkeys(opportunity_ids))[:3]

    if unique_ids:
        valid_rows = (
            db.query(OpportunityORM.opportunity_id, OpportunityORM.owner_id)
            .filter(OpportunityORM.opportunity_id.in_(unique_ids))
            .all()
        )
        valid_ids = {
            row[0]
            for row in valid_rows
            if row[1] in {DEFAULT_WORKSPACE_OWNER, owner_id}
        }
        missing = [oid for oid in unique_ids if oid not in valid_ids]
        if missing:
            raise ValueError(f"Unknown opportunity_ids for compare selection: {', '.join(missing)}")

    now = datetime.now(UTC)
    try:
        db.query(CompareSelectionORM).filter(
            CompareSelectionORM.owner_id == owner_id
        ).delete(synchronize_session=False)
        for opp_id in unique_ids:
            db.add(
                CompareSelectionORM(
                    selection_id=f"cmp-{uuid4().hex[:8]}",
                    owner_id=owner_id,
                    opportunity_id=opp_id,
                    created_at=now,
                )
            )
        db.commit()
    except Exception:
        db.rollback()
        raise

    return CompareSelectionResponse(
        owner_id=owner_id,
        opportunity_ids=unique_ids,
        updated_at=now,
    )


def save_research_history_in_db(
    db: Session,
    question: str,
    opportunity_id: str | None,
    response: ResearchAskResponse,
    owner_id: str = DEFAULT_WORKSPACE_OWNER,
) -> ResearchHistoryItemSchema:
    """Persist an Ask Industria Q&A record alongside citations and evidence gate status."""
    now = datetime.now(UTC)
    valid_opp_id: str | None = None
    if opportunity_id:
        opp = db.get(OpportunityORM, opportunity_id)
        if opp is not None and opp.owner_id in {DEFAULT_WORKSPACE_OWNER, owner_id}:
            valid_opp_id = opportunity_id

    row = ResearchHistoryORM(
        query_id=f"rq-{uuid4().hex[:8]}",
        owner_id=owner_id,
        question=question.strip(),
        opportunity_id=valid_opp_id,
        evidence_status=response.evidence_status,
        answer=response.answer,
        citations_json=[c.model_dump(mode="json") for c in response.citations],
        conflicting_claims_detected=response.conflicting_claims_detected,
        unknowns_noted_json=list(response.unknowns_noted),
        provider_used=response.provider_used,
        is_illustrative=response.is_illustrative,
        created_at=now,
    )
    try:
        db.add(row)
        db.commit()
    except Exception:
        db.rollback()
        raise

    return ResearchHistoryItemSchema(
        query_id=row.query_id,
        owner_id=row.owner_id,
        question=row.question,
        opportunity_id=row.opportunity_id,
        evidence_status=response.evidence_status,
        answer=row.answer,
        citations=response.citations,
        conflicting_claims_detected=row.conflicting_claims_detected,
        unknowns_noted=list(row.unknowns_noted_json),
        provider_used=row.provider_used,
        is_illustrative=row.is_illustrative,
        created_at=_ensure_utc(row.created_at),
    )


def list_research_history_from_db(
    db: Session,
    owner_id: str = DEFAULT_WORKSPACE_OWNER,
    limit: int = 25,
) -> list[ResearchHistoryItemSchema]:
    """List workspace-scoped Ask Industria Q&A history ordered newest first."""
    rows = (
        db.query(ResearchHistoryORM)
        .filter(ResearchHistoryORM.owner_id == owner_id)
        .order_by(ResearchHistoryORM.created_at.desc())
        .limit(limit)
        .all()
    )
    return [
        ResearchHistoryItemSchema(
            query_id=row.query_id,
            owner_id=row.owner_id,
            question=row.question,
            opportunity_id=row.opportunity_id,
            evidence_status=(
                "grounded" if row.evidence_status == "grounded" else "insufficient_evidence"
            ),
            answer=row.answer,
            citations=[CitationRefSchema.model_validate(c) for c in row.citations_json],
            conflicting_claims_detected=row.conflicting_claims_detected,
            unknowns_noted=list(row.unknowns_noted_json),
            provider_used=row.provider_used,
            is_illustrative=row.is_illustrative,
            created_at=_ensure_utc(row.created_at),
        )
        for row in rows
    ]


def promote_finding_to_candidate_in_db(
    db: Session,
    payload: PromoteCandidateRequest,
    owner_id: str = DEFAULT_WORKSPACE_OWNER,
) -> PromoteCandidateResponse:
    """Promote a persisted evidence finding into a human-review-gated opportunity."""
    ensure_anchor_workspace_seeded(db)

    finding = db.get(EvidenceFindingORM, payload.finding_id)
    if finding is None:
        raise ValueError(f"Finding '{payload.finding_id}' was not found.")

    now = datetime.now(UTC)
    opp_id = f"opp-cand-{uuid4().hex[:8]}"
    score = evaluate_opportunity_score(
        dimension_inputs=[
            DimensionInput(
                dimension="market_demand_growth",
                score=55.0,
                evidence_ids=[finding.finding_id],
                rationale=payload.rationale.strip(),
            )
        ],
        finding_confidences=[finding.confidence_score],
        trl_scale="unknown",
        calculated_at=now,
    )

    opp_orm = OpportunityORM(
        opportunity_id=opp_id,
        title=payload.title.strip(),
        sector=payload.sector.strip(),
        corridor=finding.geography,
        problem_statement=finding.claim,
        summary=f"Promoted candidate from {finding.finding_id}: {payload.rationale.strip()}",
        primary_hs_codes_json=[],
        trl_scale="unknown",
        needs_human_review=True,
        unknowns_json=[
            "CAPEX/OPEX unit economics not yet modeled",
            "India industrial demand baseline & HS trade exposure verification pending",
            f"Source claim ({finding.finding_id}) requires full multi-agent validation",
        ],
        validation_checklist_json=[
            "Confirm source provenance and independence",
            "Verify HS trade dependency via Import Intelligence",
            "Complete Feasibility Lab deterministic CAPEX/OPEX review",
        ],
        is_illustrative=finding.is_illustrative,
        owner_id=owner_id,
        created_at=now,
        updated_at=now,
    )
    score_orm = OpportunityScoreORM(
        score_id=f"score-{opp_id}",
        opportunity_id=opp_id,
        score_model_version=score.score_model_version,
        calculated_at=score.calculated_at,
        status=score.status,
        attractiveness_score=score.attractiveness_score,
        confidence_score=score.confidence_score,
        missing_core_dimensions=score.missing_core_dimensions,
        missing_total_dimensions=score.missing_total_dimensions,
        blocking_risk_flags_json=list(score.blocking_risk_flags),
        dimensions_json=[d.model_dump() for d in score.dimensions],
    )
    audit_orm = AuditEventORM(
        event_id=f"audit-promote-{uuid4().hex[:8]}",
        entity_type="opportunity",
        entity_id=opp_id,
        action="candidate_promoted_from_canvas",
        actor="human_analyst",
        detail=(
            f"Promoted finding {finding.finding_id} ({finding.title}): "
            f"{payload.rationale.strip()}"
        ),
        created_at=now,
    )

    try:
        db.add(opp_orm)
        db.flush()
        db.add(score_orm)
        db.add(audit_orm)
        db.commit()
    except Exception:
        db.rollback()
        raise

    return PromoteCandidateResponse(
        candidate=_to_summary(opp_orm, score_orm),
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
