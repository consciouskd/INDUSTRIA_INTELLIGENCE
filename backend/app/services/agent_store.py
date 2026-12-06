"""Transactional persistence for Agents 2 & 3 canonical entities, process routes, and links."""

from datetime import UTC, datetime

from sqlalchemy.orm import Session

from app.models.entities import (
    AgentRunRecordORM,
    AuditEventORM,
    CanonicalEntityORM,
    EntityAliasORM,
    FinancialScenarioORM,
    MaterialMarketLinkORM,
    OpportunityORM,
    OpportunityScoreORM,
    ProcessRouteORM,
    SourceRecordORM,
)
from app.schemas.domain import (
    AgentRunRecordSchema,
    AuditEventSchema,
    Cadence,
    CanonicalEntitySchema,
    EvidenceFindingSchema,
    MaterialMarketLinkSchema,
    OpportunityDetailSchema,
    ProcessRouteSchema,
    ProcessStageSchema,
    SourceRecordSchema,
)
from app.services.trade_store import _ensure_utc, _upsert_finding, _upsert_source
from app.services.validation import compute_freshness_state


def _upsert_canonical_entity(db: Session, entity: CanonicalEntitySchema) -> None:
    existing = db.get(CanonicalEntityORM, entity.entity_id)
    if existing is None:
        db.add(
            CanonicalEntityORM(
                entity_id=entity.entity_id,
                entity_type=entity.entity_type,
                canonical_name=entity.canonical_name,
                canonical_code=entity.canonical_code,
                metadata_json={},
            )
        )
    else:
        existing.entity_type = entity.entity_type
        existing.canonical_name = entity.canonical_name
        existing.canonical_code = entity.canonical_code

    db.flush()
    for alias in entity.aliases:
        clean_alias = alias.strip()
        if not clean_alias:
            continue
        existing_alias = db.query(EntityAliasORM).filter_by(alias_text=clean_alias).first()
        if existing_alias is None:
            db.add(EntityAliasORM(entity_id=entity.entity_id, alias_text=clean_alias))


def _upsert_process_route(db: Session, route: ProcessRouteSchema) -> None:
    valid_opp_id = (
        route.opportunity_id
        if route.opportunity_id and db.get(OpportunityORM, route.opportunity_id) is not None
        else None
    )
    stages_payload = [stage.model_dump(mode="json") for stage in route.stages]
    existing = db.get(ProcessRouteORM, route.route_id)
    if existing is None:
        db.add(
            ProcessRouteORM(
                route_id=route.route_id,
                opportunity_id=valid_opp_id,
                agent_id=route.agent_id,
                run_id=route.run_id,
                route_category=route.route_category,
                material_name=route.material_name,
                route_name=route.route_name,
                trl_scale=route.trl_scale,
                trl_level=route.trl_level,
                feedstock_basis=route.feedstock_basis,
                recovery_definition=route.recovery_definition,
                stages_json=stages_payload,
                entity_ids_json=list(route.entity_ids),
                reagents_json=list(route.reagents),
                machinery_json=list(route.machinery),
                emissions_effluent_notes=route.emissions_effluent_notes,
                capex_basis_json=dict(route.capex_basis),
                opex_basis_json=dict(route.opex_basis),
                boundary_notes=route.boundary_notes,
                last_verified_at=route.last_verified_at,
                source_id=route.source_id,
                is_illustrative=route.is_illustrative,
            )
        )
    else:
        if valid_opp_id is not None:
            existing.opportunity_id = valid_opp_id
        existing.agent_id = route.agent_id
        existing.run_id = route.run_id
        existing.route_category = route.route_category
        existing.material_name = route.material_name
        existing.route_name = route.route_name
        existing.trl_scale = route.trl_scale
        existing.trl_level = route.trl_level
        existing.feedstock_basis = route.feedstock_basis
        existing.recovery_definition = route.recovery_definition
        existing.stages_json = stages_payload
        existing.entity_ids_json = list(route.entity_ids)
        existing.reagents_json = list(route.reagents)
        existing.machinery_json = list(route.machinery)
        existing.emissions_effluent_notes = route.emissions_effluent_notes
        existing.capex_basis_json = dict(route.capex_basis)
        existing.opex_basis_json = dict(route.opex_basis)
        existing.boundary_notes = route.boundary_notes
        existing.last_verified_at = route.last_verified_at
        existing.source_id = route.source_id
        existing.is_illustrative = route.is_illustrative


def _upsert_material_link(db: Session, link: MaterialMarketLinkSchema) -> None:
    valid_opp_id = (
        link.opportunity_id
        if link.opportunity_id and db.get(OpportunityORM, link.opportunity_id) is not None
        else None
    )
    valid_route_id = (
        link.route_id
        if link.route_id and db.get(ProcessRouteORM, link.route_id) is not None
        else None
    )
    existing = (
        db.query(MaterialMarketLinkORM)
        .filter_by(
            corridor_id=link.corridor_id,
            from_entity_id=link.from_entity_id,
            to_entity_id=link.to_entity_id,
            relationship_type=link.relationship_type,
            is_illustrative=link.is_illustrative,
        )
        .first()
    )
    if existing is None:
        existing = db.get(MaterialMarketLinkORM, link.link_id)

    if existing is None:
        db.add(
            MaterialMarketLinkORM(
                link_id=link.link_id,
                corridor_id=link.corridor_id,
                from_entity_id=link.from_entity_id,
                to_entity_id=link.to_entity_id,
                relationship_type=link.relationship_type,
                stage_order=link.stage_order,
                stage_label=link.stage_label,
                agent_id=link.agent_id,
                run_id=link.run_id,
                route_id=valid_route_id,
                opportunity_id=valid_opp_id,
                source_id=link.source_id,
                finding_ids_json=list(link.finding_ids),
                claim_type=link.claim_type,
                confidence_score=link.confidence_score,
                assumptions_json=list(link.assumptions),
                last_verified_at=link.last_verified_at,
                is_illustrative=link.is_illustrative,
            )
        )
    else:
        existing.stage_order = link.stage_order
        existing.stage_label = link.stage_label
        existing.agent_id = link.agent_id
        existing.run_id = link.run_id
        existing.route_id = valid_route_id
        existing.opportunity_id = valid_opp_id
        existing.source_id = link.source_id
        existing.finding_ids_json = list(link.finding_ids)
        existing.claim_type = link.claim_type
        existing.confidence_score = link.confidence_score
        existing.assumptions_json = list(link.assumptions)
        existing.last_verified_at = link.last_verified_at


def _upsert_opportunity_bundle(db: Session, opp: OpportunityDetailSchema) -> None:
    now = datetime.now(UTC)
    existing = db.get(OpportunityORM, opp.opportunity_id)
    if existing is None:
        db.add(
            OpportunityORM(
                opportunity_id=opp.opportunity_id,
                title=opp.title,
                sector=opp.sector,
                corridor=opp.corridor,
                problem_statement=opp.problem_statement,
                summary=opp.summary,
                primary_hs_codes_json=list(opp.primary_hs_codes),
                trl_scale=opp.trl_scale,
                needs_human_review=opp.needs_human_review,
                unknowns_json=list(opp.unknowns),
                validation_checklist_json=list(opp.validation_checklist),
                is_illustrative=opp.is_illustrative,
                owner_id="default_workspace",
                created_at=now,
                updated_at=now,
            )
        )
    else:
        existing.title = opp.title
        existing.sector = opp.sector
        existing.corridor = opp.corridor
        existing.problem_statement = opp.problem_statement
        existing.summary = opp.summary
        existing.primary_hs_codes_json = list(opp.primary_hs_codes)
        existing.trl_scale = opp.trl_scale
        existing.needs_human_review = opp.needs_human_review
        existing.unknowns_json = list(opp.unknowns)
        existing.validation_checklist_json = list(opp.validation_checklist)
        existing.is_illustrative = opp.is_illustrative
        existing.updated_at = now

    db.flush()

    score_id = f"score-{opp.opportunity_id}"
    dims_payload = [d.model_dump(mode="json") for d in opp.score.dimensions]
    existing_score = db.get(OpportunityScoreORM, score_id)
    if existing_score is None:
        db.add(
            OpportunityScoreORM(
                score_id=score_id,
                opportunity_id=opp.opportunity_id,
                score_model_version=opp.score.score_model_version,
                calculated_at=opp.score.calculated_at,
                status=opp.score.status,
                attractiveness_score=opp.score.attractiveness_score,
                confidence_score=opp.score.confidence_score,
                missing_core_dimensions=opp.score.missing_core_dimensions,
                missing_total_dimensions=opp.score.missing_total_dimensions,
                blocking_risk_flags_json=list(opp.score.blocking_risk_flags),
                dimensions_json=dims_payload,
            )
        )
    else:
        existing_score.score_model_version = opp.score.score_model_version
        existing_score.calculated_at = opp.score.calculated_at
        existing_score.status = opp.score.status
        existing_score.attractiveness_score = opp.score.attractiveness_score
        existing_score.confidence_score = opp.score.confidence_score
        existing_score.missing_core_dimensions = opp.score.missing_core_dimensions
        existing_score.missing_total_dimensions = opp.score.missing_total_dimensions
        existing_score.blocking_risk_flags_json = list(opp.score.blocking_risk_flags)
        existing_score.dimensions_json = dims_payload

    for fin in opp.financial_scenarios:
        existing_fin = db.get(FinancialScenarioORM, fin.scenario_id)
        if existing_fin is None:
            db.add(
                FinancialScenarioORM(
                    scenario_id=fin.scenario_id,
                    opportunity_id=opp.opportunity_id,
                    scenario_name=fin.scenario_name,
                    currency_basis=fin.currency_basis,
                    horizon_years=fin.horizon_years,
                    sourced_benchmarks_json=fin.sourced_benchmarks.model_dump(mode="json"),
                    user_inputs_json=fin.user_inputs.model_dump(mode="json"),
                    deterministic_outputs_json=fin.deterministic_outputs.model_dump(mode="json"),
                    required_measurements_json=list(fin.required_measurements),
                    is_illustrative=fin.is_illustrative,
                )
            )


def persist_graph_agent_batch(
    db: Session,
    sources: list[SourceRecordSchema],
    entities: list[CanonicalEntitySchema],
    routes: list[ProcessRouteSchema],
    links: list[MaterialMarketLinkSchema],
    findings: list[EvidenceFindingSchema],
    run_record: AgentRunRecordSchema,
    audit_event: AuditEventSchema,
    finding_opportunity_map: dict[str, str] | None = None,
    opportunities: list[OpportunityDetailSchema] | None = None,
) -> None:
    """Persist sources, entities, routes, links, findings, run & audit atomically."""
    opp_map = finding_opportunity_map or {}
    try:
        for src in sources:
            _upsert_source(db, src)
        db.flush()

        for ent in entities:
            _upsert_canonical_entity(db, ent)
        db.flush()

        if opportunities:
            for opp in opportunities:
                _upsert_opportunity_bundle(db, opp)
            db.flush()

        for route in routes:
            _upsert_process_route(db, route)
        db.flush()

        for link in links:
            _upsert_material_link(db, link)
        for finding in findings:
            raw_opp_id = opp_map.get(finding.finding_id)
            valid_opp_id = (
                raw_opp_id
                if raw_opp_id and db.get(OpportunityORM, raw_opp_id) is not None
                else None
            )
            _upsert_finding(db, finding, opportunity_id=valid_opp_id)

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


def load_process_routes_from_db(
    db: Session,
    agent_id: str | None = None,
    route_category: str | None = None,
    material_needle: str | None = None,
) -> list[ProcessRouteSchema]:
    """Load persisted process routes hydrated with source provenance and freshness."""
    now = datetime.now(UTC)
    query = db.query(ProcessRouteORM, SourceRecordORM).join(
        SourceRecordORM, ProcessRouteORM.source_id == SourceRecordORM.source_id
    )
    if agent_id:
        query = query.filter(ProcessRouteORM.agent_id == agent_id)
    if route_category:
        query = query.filter(ProcessRouteORM.route_category == route_category)

    rows = query.order_by(ProcessRouteORM.route_id.asc()).all()
    results: list[ProcessRouteSchema] = []
    for route, src in rows:
        if material_needle and material_needle.casefold() not in route.material_name.casefold():
            continue
        cadence: Cadence = src.cadence  # type: ignore[assignment]
        retrieved_utc = _ensure_utc(src.retrieved_at)
        results.append(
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
                freshness=compute_freshness_state(retrieved_utc, cadence, now=now),
                is_illustrative=route.is_illustrative,
            )
        )
    return results


def load_material_links_from_db(
    db: Session,
    corridor_id: str | None = None,
    agent_id: str | None = None,
) -> list[MaterialMarketLinkSchema]:
    """Load persisted Material-to-Market graph links ordered by journey stage."""
    query = db.query(MaterialMarketLinkORM)
    if corridor_id:
        query = query.filter(MaterialMarketLinkORM.corridor_id == corridor_id)
    if agent_id:
        query = query.filter(MaterialMarketLinkORM.agent_id == agent_id)
    rows = query.order_by(
        MaterialMarketLinkORM.stage_order.asc(),
        MaterialMarketLinkORM.link_id.asc(),
    ).all()

    return [
        MaterialMarketLinkSchema(
            link_id=row.link_id,
            corridor_id=row.corridor_id,
            from_entity_id=row.from_entity_id,
            to_entity_id=row.to_entity_id,
            relationship_type=row.relationship_type,  # type: ignore[arg-type]
            stage_order=row.stage_order,
            stage_label=row.stage_label,
            agent_id=row.agent_id,
            run_id=row.run_id,
            route_id=row.route_id,
            opportunity_id=row.opportunity_id,
            source_id=row.source_id,
            finding_ids=list(row.finding_ids_json),
            claim_type=row.claim_type,  # type: ignore[arg-type]
            confidence_score=row.confidence_score,
            assumptions=list(row.assumptions_json),
            last_verified_at=_ensure_utc(row.last_verified_at),
            is_illustrative=row.is_illustrative,
        )
        for row in rows
    ]


def load_entities_from_db(
    db: Session, entity_ids: set[str] | None = None
) -> list[CanonicalEntitySchema]:
    """Load canonical entities alongside their alias lists."""
    query = db.query(CanonicalEntityORM)
    if entity_ids:
        query = query.filter(CanonicalEntityORM.entity_id.in_(entity_ids))
    rows = query.order_by(CanonicalEntityORM.entity_id.asc()).all()
    if not rows:
        return []

    ids = [row.entity_id for row in rows]
    aliases = db.query(EntityAliasORM).filter(EntityAliasORM.entity_id.in_(ids)).all()
    alias_map: dict[str, list[str]] = {}
    for al in aliases:
        alias_map.setdefault(al.entity_id, []).append(al.alias_text)

    return [
        CanonicalEntitySchema(
            entity_id=row.entity_id,
            entity_type=row.entity_type,  # type: ignore[arg-type]
            canonical_name=row.canonical_name,
            canonical_code=row.canonical_code,
            aliases=alias_map.get(row.entity_id, []),
        )
        for row in rows
    ]
