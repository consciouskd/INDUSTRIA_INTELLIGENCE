"""Transactional PostgreSQL/SQLAlchemy persistence for trade observations, findings, and runs."""

from datetime import UTC, datetime
from uuid import uuid4

from sqlalchemy import desc
from sqlalchemy.orm import Session

from app.models.entities import (
    AgentRunRecordORM,
    AuditEventORM,
    EvidenceFindingORM,
    SourceRecordORM,
    TradeObservationORM,
)
from app.schemas.domain import (
    AgentRunRecordSchema,
    AuditEventSchema,
    Cadence,
    ClaimType,
    EvidenceFindingSchema,
    FindingConflictSchema,
    FindingStatus,
    SourceRecordSchema,
    TradeObservationSchema,
)
from app.services.normalization import (
    compute_unit_value_usd_per_t,
    normalize_quantity_to_tonnes,
    normalize_usd_to_inr_crore,
)
from app.services.validation import compute_freshness_state


def _ensure_utc(dt: datetime) -> datetime:
    if dt.tzinfo is None:
        return dt.replace(tzinfo=UTC)
    return dt.astimezone(UTC)


def _upsert_source(db: Session, src: SourceRecordSchema) -> None:
    existing = db.get(SourceRecordORM, src.source_id)
    if existing is None:
        existing = db.query(SourceRecordORM).filter_by(canonical_url=src.canonical_url).first()
    if existing is None:
        db.add(
            SourceRecordORM(
                source_id=src.source_id,
                canonical_url=src.canonical_url,
                title=src.title,
                publisher=src.publisher,
                source_type=src.source_type,
                cadence=src.cadence,
                publication_date=src.publication_date,
                retrieved_at=src.retrieved_at,
                content_hash=src.content_hash,
                license_notes=src.license_notes,
                quality_tier=src.quality_tier,
                limitations=src.limitations,
                access_mechanism=src.access_mechanism,
                license_classification=src.license_classification,
                access_restriction_note=src.access_restriction_note,
                last_sync_status=src.last_sync_status,
            )
        )
    else:
        existing.title = src.title
        existing.publisher = src.publisher
        existing.source_type = src.source_type
        existing.cadence = src.cadence
        existing.publication_date = src.publication_date
        existing.retrieved_at = src.retrieved_at
        existing.content_hash = src.content_hash
        existing.license_notes = src.license_notes
        existing.quality_tier = src.quality_tier
        existing.limitations = src.limitations
        existing.access_mechanism = src.access_mechanism
        existing.license_classification = src.license_classification
        existing.access_restriction_note = src.access_restriction_note
        existing.last_sync_status = src.last_sync_status


def _enrich_observation_normalization(obs: TradeObservationSchema) -> TradeObservationSchema:
    """Populate missing mass, unit-value, and INR fields without mutating raw source fields."""
    logs = list(obs.transformation_log)
    norm_tonnes = obs.normalized_qty_tonnes
    if norm_tonnes is None and obs.quantity is not None:
        q_res = normalize_quantity_to_tonnes(obs.quantity, obs.quantity_unit)
        norm_tonnes = q_res.normalized_tonnes
        if q_res.log_entry and q_res.log_entry not in logs:
            logs.append(q_res.log_entry)

    unit_val = obs.unit_value_usd_per_t
    if unit_val is None and obs.import_value_usd is not None and norm_tonnes is not None:
        unit_val = compute_unit_value_usd_per_t(obs.import_value_usd, norm_tonnes)
        if unit_val is not None:
            uv_log = f"Computed implied unit value ${unit_val:,.2f}/t."
            if uv_log not in logs:
                logs.append(uv_log)

    inr_cr = obs.import_value_inr_crore
    fx_rate = obs.fx_rate_used
    fx_src = obs.fx_source_id
    if inr_cr is None and obs.import_value_usd is not None:
        fx_res = normalize_usd_to_inr_crore(obs.import_value_usd, obs.period)
        inr_cr = fx_res.inr_crore
        fx_rate = fx_res.fx_rate_used
        fx_src = fx_res.fx_source_id
        if fx_res.log_entry and fx_res.log_entry not in logs:
            logs.append(fx_res.log_entry)

    return obs.model_copy(
        update={
            "normalized_qty_tonnes": norm_tonnes,
            "unit_value_usd_per_t": unit_val,
            "import_value_inr_crore": inr_cr,
            "fx_rate_used": fx_rate,
            "fx_source_id": fx_src,
            "transformation_log": logs,
        }
    )


def _upsert_trade_observation(db: Session, obs: TradeObservationSchema) -> None:
    obs = _enrich_observation_normalization(obs)
    existing = (
        db.query(TradeObservationORM)
        .filter_by(
            hs_code=obs.hs_code,
            period=obs.period,
            origin_country=obs.origin_country,
            flow_direction=obs.flow_direction,
            frequency=obs.frequency,
            is_illustrative=obs.is_illustrative,
        )
        .first()
    )
    if existing is None:
        db.add(
            TradeObservationORM(
                observation_id=obs.observation_id,
                opportunity_id=None,
                hs_code=obs.hs_code,
                hs_revision=obs.hs_revision,
                commodity_name=obs.commodity_name,
                period=obs.period,
                frequency=obs.frequency,
                flow_direction=obs.flow_direction,
                origin_country=obs.origin_country,
                partner_code=obs.partner_code,
                is_china=obs.is_china,
                import_value_usd=obs.import_value_usd,
                import_value_inr_crore=obs.import_value_inr_crore,
                quantity=obs.quantity,
                quantity_unit=obs.quantity_unit,
                normalized_qty_tonnes=obs.normalized_qty_tonnes,
                unit_value_usd_per_t=obs.unit_value_usd_per_t,
                fx_rate_used=obs.fx_rate_used,
                fx_source_id=obs.fx_source_id,
                mirror_reported_usd=obs.mirror_reported_usd,
                mirror_gap_pct=obs.mirror_gap_pct,
                access_mechanism=obs.access_mechanism,
                transformation_log_json=obs.transformation_log,
                china_share_pct=obs.china_share_pct,
                yoy_growth_pct=obs.yoy_growth_pct,
                policy_levers_json=obs.policy_levers,
                source_id=obs.source_id,
                publication_date=obs.publication_date,
                retrieved_at=obs.retrieved_at,
                is_illustrative=obs.is_illustrative,
            )
        )
    else:
        existing.hs_revision = obs.hs_revision
        existing.commodity_name = obs.commodity_name
        existing.partner_code = obs.partner_code
        existing.is_china = obs.is_china
        existing.import_value_usd = obs.import_value_usd
        existing.import_value_inr_crore = obs.import_value_inr_crore
        existing.quantity = obs.quantity
        existing.quantity_unit = obs.quantity_unit
        existing.normalized_qty_tonnes = obs.normalized_qty_tonnes
        existing.unit_value_usd_per_t = obs.unit_value_usd_per_t
        existing.fx_rate_used = obs.fx_rate_used
        existing.fx_source_id = obs.fx_source_id
        existing.mirror_reported_usd = obs.mirror_reported_usd
        existing.mirror_gap_pct = obs.mirror_gap_pct
        existing.access_mechanism = obs.access_mechanism
        existing.transformation_log_json = obs.transformation_log
        existing.china_share_pct = obs.china_share_pct
        existing.yoy_growth_pct = obs.yoy_growth_pct
        existing.policy_levers_json = obs.policy_levers
        existing.source_id = obs.source_id
        existing.publication_date = obs.publication_date
        existing.retrieved_at = obs.retrieved_at


def _upsert_finding(
    db: Session,
    finding: EvidenceFindingSchema,
    opportunity_id: str | None = None,
) -> None:
    existing = db.get(EvidenceFindingORM, finding.finding_id)
    val_str = str(finding.value) if finding.value is not None else None
    conflicts_payload = [c.model_dump() for c in finding.conflicts]
    if existing is None:
        db.add(
            EvidenceFindingORM(
                finding_id=finding.finding_id,
                agent_id=finding.agent_id,
                run_id=finding.run_id,
                opportunity_id=opportunity_id,
                title=finding.title,
                summary=finding.summary,
                category=finding.category,
                geography=finding.geography,
                entity_ids=finding.entity_ids,
                claim_type=finding.claim_type,
                claim=finding.claim,
                value_text=val_str,
                unit=finding.unit,
                period=finding.period,
                event_date=finding.event_date,
                source_id=finding.source_id,
                evidence_excerpt_or_location=finding.evidence_excerpt_or_location,
                source_quality=finding.source_quality,
                confidence_score=finding.confidence_score,
                confidence_rationale=finding.confidence_rationale,
                limitations=finding.limitations,
                conflicts_json=conflicts_payload,
                next_validation_step=finding.next_validation_step,
                status=finding.status,
                is_illustrative=finding.is_illustrative,
            )
        )
    else:
        existing.run_id = finding.run_id
        if opportunity_id is not None:
            existing.opportunity_id = opportunity_id
        existing.title = finding.title
        existing.summary = finding.summary
        existing.claim = finding.claim
        existing.value_text = val_str
        existing.unit = finding.unit
        existing.period = finding.period
        existing.event_date = finding.event_date
        existing.source_id = finding.source_id
        existing.evidence_excerpt_or_location = finding.evidence_excerpt_or_location
        existing.source_quality = finding.source_quality
        existing.confidence_score = finding.confidence_score
        existing.confidence_rationale = finding.confidence_rationale
        existing.limitations = finding.limitations
        existing.conflicts_json = conflicts_payload
        existing.next_validation_step = finding.next_validation_step
        existing.status = finding.status
        existing.is_illustrative = finding.is_illustrative


def persist_import_agent_batch(
    db: Session,
    sources: list[SourceRecordSchema],
    observations: list[TradeObservationSchema],
    findings: list[EvidenceFindingSchema],
    run_record: AgentRunRecordSchema,
    audit_event: AuditEventSchema,
) -> None:
    """Persist sources, observations, findings, run trail, and audit atomically."""
    try:
        for src in sources:
            _upsert_source(db, src)
        db.flush()

        for obs in observations:
            _upsert_trade_observation(db, obs)
        for finding in findings:
            _upsert_finding(db, finding)

        db.add(
            AgentRunRecordORM(
                run_id=run_record.run_id,
                agent_id=run_record.agent_id,
                agent_name=run_record.agent_name,
                charter_summary=run_record.charter_summary,
                status=run_record.status,
                started_at=run_record.started_at,
                finished_at=run_record.finished_at,
                duration_ms=run_record.duration_ms,
                provider_used=run_record.provider_used,
                source_mode=run_record.source_mode,
                observations_ingested=run_record.observations_ingested,
                findings_emitted=run_record.findings_emitted,
                warnings_json=run_record.warnings,
                audit_event_id=run_record.audit_event_id,
                is_illustrative=run_record.is_illustrative,
            )
        )
        db.add(
            AuditEventORM(
                event_id=audit_event.event_id,
                entity_type=audit_event.entity_type,
                entity_id=audit_event.entity_id,
                action=audit_event.action,
                actor=audit_event.actor,
                detail=audit_event.detail,
                created_at=audit_event.created_at,
            )
        )
        db.commit()
    except Exception:
        db.rollback()
        raise


def seed_baseline_trade_snapshot(
    db: Session,
    sources: list[SourceRecordSchema],
    observations: list[TradeObservationSchema],
) -> None:
    """Ensure baseline snapshot records exist idempotently in database."""
    try:
        for src in sources:
            _upsert_source(db, src)
        db.flush()
        for obs in observations:
            _upsert_trade_observation(db, obs)
        db.commit()
    except Exception:
        db.rollback()
        raise


def load_trade_observations_from_db(db: Session) -> list[TradeObservationSchema]:
    """Load persisted trade observations joined with source provenance dates."""
    rows = (
        db.query(TradeObservationORM, SourceRecordORM)
        .join(SourceRecordORM, TradeObservationORM.source_id == SourceRecordORM.source_id)
        .order_by(TradeObservationORM.period.desc(), TradeObservationORM.hs_code.asc())
        .all()
    )
    results: list[TradeObservationSchema] = []
    for obs, src in rows:
        results.append(
            TradeObservationSchema(
                observation_id=obs.observation_id,
                hs_code=obs.hs_code,
                hs_revision=obs.hs_revision,
                commodity_name=obs.commodity_name,
                period=obs.period,
                frequency="monthly" if obs.frequency == "monthly" else "annual",
                flow_direction="export" if obs.flow_direction == "export" else "import",
                origin_country=obs.origin_country,
                partner_code=obs.partner_code,
                is_china=obs.is_china,
                import_value_usd=obs.import_value_usd,
                import_value_inr_crore=obs.import_value_inr_crore,
                quantity=obs.quantity,
                quantity_unit=obs.quantity_unit,
                normalized_qty_tonnes=obs.normalized_qty_tonnes,
                unit_value_usd_per_t=obs.unit_value_usd_per_t,
                fx_rate_used=obs.fx_rate_used,
                fx_source_id=obs.fx_source_id,
                mirror_reported_usd=obs.mirror_reported_usd,
                mirror_gap_pct=obs.mirror_gap_pct,
                access_mechanism=obs.access_mechanism,
                transformation_log=list(obs.transformation_log_json),
                china_share_pct=obs.china_share_pct,
                yoy_growth_pct=obs.yoy_growth_pct,
                policy_levers=list(obs.policy_levers_json),
                source_id=obs.source_id,
                publication_date=obs.publication_date or src.publication_date,
                retrieved_at=_ensure_utc(obs.retrieved_at or src.retrieved_at),
                is_illustrative=obs.is_illustrative,
            )
        )
    return results


def load_agent_runs_from_db(db: Session, agent_id: str | None = None) -> list[AgentRunRecordSchema]:
    """Load persisted agent execution runs ordered newest first."""
    query = db.query(AgentRunRecordORM)
    if agent_id:
        query = query.filter(AgentRunRecordORM.agent_id == agent_id)
    rows = query.order_by(desc(AgentRunRecordORM.started_at)).all()
    return [
        AgentRunRecordSchema(
            run_id=row.run_id,
            agent_id=row.agent_id,
            agent_name=row.agent_name,
            charter_summary=row.charter_summary,
            status=row.status,  # type: ignore[arg-type]
            started_at=_ensure_utc(row.started_at),
            finished_at=_ensure_utc(row.finished_at),
            duration_ms=row.duration_ms,
            provider_used=row.provider_used,
            source_mode=row.source_mode,  # type: ignore[arg-type]
            observations_ingested=row.observations_ingested,
            findings_emitted=row.findings_emitted,
            warnings=list(row.warnings_json),
            audit_event_id=row.audit_event_id,
            is_illustrative=row.is_illustrative,
        )
        for row in rows
    ]


def load_findings_from_db(db: Session, agent_id: str | None = None) -> list[EvidenceFindingSchema]:
    """Load persisted evidence findings hydrated with source provenance and freshness."""
    now = datetime.now(UTC)
    query = db.query(EvidenceFindingORM, SourceRecordORM).join(
        SourceRecordORM, EvidenceFindingORM.source_id == SourceRecordORM.source_id
    )
    if agent_id:
        query = query.filter(EvidenceFindingORM.agent_id == agent_id)
    rows = query.all()

    results: list[EvidenceFindingSchema] = []
    for row, src in rows:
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

        results.append(
            EvidenceFindingSchema(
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
        )
    return results


def load_sources_from_db(db: Session) -> list[SourceRecordSchema]:
    """Load persisted canonical source records with live freshness evaluation."""
    now = datetime.now(UTC)
    rows = db.query(SourceRecordORM).all()
    results: list[SourceRecordSchema] = []
    for src in rows:
        cadence: Cadence = src.cadence  # type: ignore[assignment]
        retrieved_utc = _ensure_utc(src.retrieved_at)
        results.append(
            SourceRecordSchema(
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
                access_mechanism=src.access_mechanism,
                license_classification=src.license_classification,
                access_restriction_note=src.access_restriction_note,
                last_sync_status=src.last_sync_status,
            )
        )
    return results


def backfill_live_trade_normalization(
    db: Session,
    *,
    actor: str = "system_rem02_backfill",
) -> dict[str, int]:
    """Idempotently backfill normalized tonnes, $/t, and RBI FX INR Cr on live trade rows."""
    live_rows = (
        db.query(TradeObservationORM)
        .filter(TradeObservationORM.is_illustrative.is_(False))
        .all()
    )
    inspected = len(live_rows)
    updated = 0

    for row in live_rows:
        logs = list(row.transformation_log_json or [])
        row_changed = False

        if row.normalized_qty_tonnes is None and row.quantity is not None:
            q_res = normalize_quantity_to_tonnes(row.quantity, row.quantity_unit)
            if q_res.normalized_tonnes is not None:
                row.normalized_qty_tonnes = q_res.normalized_tonnes
                row_changed = True
            if q_res.log_entry and q_res.log_entry not in logs:
                logs.append(q_res.log_entry)
                row_changed = True

        if (
            row.unit_value_usd_per_t is None
            and row.import_value_usd is not None
            and row.normalized_qty_tonnes is not None
        ):
            uv = compute_unit_value_usd_per_t(row.import_value_usd, row.normalized_qty_tonnes)
            if uv is not None:
                row.unit_value_usd_per_t = uv
                uv_log = f"Computed implied unit value ${uv:,.2f}/t."
                if uv_log not in logs:
                    logs.append(uv_log)
                row_changed = True

        if row.import_value_inr_crore is None and row.import_value_usd is not None:
            fx_res = normalize_usd_to_inr_crore(row.import_value_usd, row.period)
            if fx_res.inr_crore is not None:
                row.import_value_inr_crore = fx_res.inr_crore
                row.fx_rate_used = fx_res.fx_rate_used
                row.fx_source_id = fx_res.fx_source_id
                row_changed = True
            if fx_res.log_entry and fx_res.log_entry not in logs:
                logs.append(fx_res.log_entry)
                row_changed = True

        if row_changed:
            row.transformation_log_json = logs
            updated += 1

    if updated > 0:
        db.add(
            AuditEventORM(
                event_id=f"aud-norm-{uuid4().hex[:12]}",
                entity_type="trade_observation",
                entity_id="live_trade_observations",
                action="trade_normalization_backfill",
                actor=actor,
                detail=(
                    f"REM-02 idempotent backfill normalized {updated}/{inspected} live "
                    "observations (kg->tonnes /1000, $/t, RBI/FBIL reference FX) preserving "
                    "raw quantity and import_value_usd."
                ),
            )
        )
    db.commit()
    return {"inspected": inspected, "updated": updated}
