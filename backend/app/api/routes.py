"""Versioned API routes for system status, opportunities, findings, and Research Canvas."""

import math
from datetime import UTC, datetime
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Header, HTTPException, Query
from sqlalchemy.orm import Session

from app.agents.advanced_recycling import (
    get_recycling_comparison_view,
    run_advanced_recycling_agent,
)
from app.agents.critical_minerals import (
    build_critical_minerals_matrix,
    build_ibm_minerals_status,
    ingest_gsi_ngdr_mert,
    ingest_ibm_mineral_document,
    ingest_ncmm_auction_block,
    sync_usgs_mineral_intelligence,
)
from app.agents.import_intelligence import (
    SNAPSHOT_SOURCES,
    get_emitted_trade_findings,
    run_import_intelligence_agent,
)
from app.agents.manufacturing_opportunity import (
    evaluate_manufacturing_corridor,
    run_manufacturing_opportunity_agent,
)
from app.agents.orchestrator import run_shared_intelligence_pipeline
from app.connectors.patent_and_filings import ingest_manual_patent_or_filing
from app.core.config import get_settings
from app.db.session import get_db
from app.fixtures.anchor_data import (
    ANCHOR_FINDINGS,
    ANCHOR_SOURCES,
    ANCHOR_TRADE_OBSERVATIONS,
)
from app.providers.base import get_model_provider
from app.schemas.domain import (
    AdvancedRecyclingRunRequest,
    AgentRunRecordSchema,
    AgentRunsPageResponse,
    AuctionBlockImportRequest,
    AuctionBlockImportResponse,
    CommandCentreResponse,
    CompareSelectionRequest,
    CompareSelectionResponse,
    DeduplicationReportSchema,
    EvidenceFindingSchema,
    ExternalSourceRegistrySchema,
    ExternalSyncRunSchema,
    FeasibilityComputeRequest,
    FeasibilityContextResponse,
    FeasibilityScenarioDetailSchema,
    FilingImportRequest,
    FilingImportResponse,
    FindingReviewRequest,
    FindingReviewResponse,
    FindingsPageResponse,
    FindingsSummaryCounts,
    GsiNgdrMertImportRequest,
    GsiNgdrMertImportResponse,
    HsConcordanceItemSchema,
    HsConcordanceResolutionSchema,
    IbmIngestRequest,
    IbmIngestResponse,
    IbmMineralsStatusResponse,
    ImportFlowResponse,
    ImportIntelligenceRunRequest,
    ManufacturingEvaluationResponse,
    ManufacturingRunRequest,
    MaterialToMarketChainResponse,
    MineralSupplyMatrixResponse,
    OpportunityApprovalRequest,
    OpportunityApprovalResponse,
    OpportunityDetailSchema,
    OpportunitySummarySchema,
    PinCreateRequest,
    PinnedEvidenceSchema,
    PolicyParseRequest,
    PolicyParseResponse,
    PolicyRegulationSchema,
    PolicyReviewRequest,
    PromoteCandidateRequest,
    PromoteCandidateResponse,
    RecyclingRouteComparisonResponse,
    ResearchAskRequest,
    ResearchAskResponse,
    ResearchHistoryItemSchema,
    ResearchNoteCreate,
    ResearchNoteSchema,
    ResearchSyncRequest,
    ResearchSyncResponse,
    ReviewQueueItemSchema,
    ScoreScenarioRequest,
    ScoreScenarioResponse,
    SharedPipelineRunRequest,
    SharedPipelineRunResponse,
    SourceRecordSchema,
    TradeAnalyticsResponse,
    TradeCsvImportRequest,
    TradeCsvImportResponse,
    TradeObservationSchema,
    UsgsSyncRequest,
    UsgsSyncResponse,
)
from app.schemas.health import SystemStatusResponse
from app.services.deduplication import detect_workspace_duplicates
from app.services.feasibility import (
    delete_feasibility_scenario,
    evaluate_and_save_feasibility,
    get_feasibility_context,
    get_feasibility_scenario,
    list_feasibility_scenarios,
)
from app.services.governance import (
    ApprovalGateBlockedError,
    review_finding_in_db,
    review_opportunity_in_db,
    simulate_opportunity_weight_scenario,
)
from app.services.hs_catalog import resolve_hs_concordance
from app.services.import_flows import build_import_flows
from app.services.policy_ingestion import (
    list_policy_regulations,
    parse_and_ingest_policy_document,
    review_policy_regulation,
)
from app.services.research_canvas import answer_research_question
from app.services.research_ingestion import sync_research_and_patents
from app.services.research_store import (
    create_note_in_db,
    ensure_anchor_workspace_seeded,
    get_opportunity_detail_from_db,
    list_compare_selection_from_db,
    list_notes_from_db,
    list_opportunities_from_db,
    list_pinned_findings_from_db,
    list_research_history_from_db,
    pin_finding_in_db,
    promote_finding_to_candidate_in_db,
    replace_compare_selection_in_db,
    resolve_workspace_owner,
    save_research_history_in_db,
    unpin_finding_in_db,
)
from app.services.shared_engine import build_material_to_market_chain
from app.services.source_registry import (
    list_external_source_registry,
    list_external_sync_runs,
    list_hs_catalog_from_db,
)
from app.services.trade_analytics import (
    compute_canonical_hs_import_summary,
    compute_corridor_analytics,
)
from app.services.trade_csv_import import import_official_trade_csv
from app.services.trade_store import (
    load_agent_runs_from_db,
    load_findings_from_db,
    load_sources_from_db,
    load_trade_observations_from_db,
)
from app.services.validation import compute_freshness_state

router = APIRouter()
DbSession = Annotated[Session, Depends(get_db)]


def _workspace_owner(
    x_workspace_id: str | None = Header(default=None, alias="X-Workspace-Id"),
) -> str:
    return resolve_workspace_owner(x_workspace_id)


WorkspaceOwner = Annotated[str, Depends(_workspace_owner)]


@router.get("/health", response_model=SystemStatusResponse, tags=["system"])
@router.get("/api/v1/system/status", response_model=SystemStatusResponse, tags=["system"])
def get_system_status() -> SystemStatusResponse:
    """Return platform health, canonical spec version, and provider readiness."""
    settings = get_settings()
    provider = get_model_provider(settings.ai_provider)
    return SystemStatusResponse(
        app_name=settings.app_name,
        app_env=settings.app_env,
        spec_version=settings.spec_version,
        status="ok",
        data_mode="illustrative_fixture",
        ai_provider=provider.health_check(),
        timestamp_utc=datetime.now(UTC),
    )


@router.get(
    "/api/v1/opportunities",
    response_model=list[OpportunitySummarySchema],
    tags=["opportunities"],
)
def list_opportunities(
    db: DbSession,
    owner_id: WorkspaceOwner,
    sector: str | None = Query(default=None, description="Optional case-insensitive sector filter"),
) -> list[OpportunitySummarySchema]:
    """List persisted anchor and promoted opportunities with separated score and confidence."""
    return list_opportunities_from_db(db=db, sector=sector, owner_id=owner_id)


@router.get(
    "/api/v1/opportunities/{opportunity_id}",
    response_model=OpportunityDetailSchema,
    tags=["opportunities"],
)
def get_opportunity_detail(
    opportunity_id: str,
    db: DbSession,
    owner_id: WorkspaceOwner,
) -> OpportunityDetailSchema:
    """Return full evidence, trade observations, process routes, and unknowns for an opportunity."""
    detail = get_opportunity_detail_from_db(
        db=db,
        opportunity_id=opportunity_id,
        owner_id=owner_id,
    )
    if detail is None:
        raise HTTPException(status_code=404, detail=f"Opportunity '{opportunity_id}' not found.")
    return detail


def _collect_all_findings(db: Session) -> list[EvidenceFindingSchema]:
    """Assemble and deterministically sort all canonical + emitted evidence findings."""
    ensure_anchor_workspace_seeded(db)
    by_id: dict[str, EvidenceFindingSchema] = {f.finding_id: f for f in ANCHOR_FINDINGS}
    for f in load_findings_from_db(db):
        by_id[f.finding_id] = f
    for f in get_emitted_trade_findings(db=db):
        by_id[f.finding_id] = f
    return sorted(by_id.values(), key=lambda f: f.finding_id)


@router.get(
    "/api/v1/findings",
    response_model=FindingsPageResponse,
    tags=["findings"],
)
def list_findings(
    db: DbSession,
    page: int = Query(default=1, ge=1, description="1-indexed page number"),
    page_size: int = Query(default=25, ge=1, le=100, description="Items per page (max 100)"),
    category: str | None = Query(default=None, description="Optional category filter"),
    agent_id: str | None = Query(default=None, description="Optional agent filter"),
    status: str | None = Query(default=None, description="Optional validation status filter"),
    conflicts_only: bool = Query(default=False, description="Only return findings with conflicts"),
    stale_only: bool = Query(default=False, description="Only return stale findings"),
    search: str | None = Query(default=None, description="Optional substring search"),
    finding_ids: str | None = Query(
        default=None, description="Optional comma-separated finding IDs to hydrate"
    ),
    sort_by: Literal["finding_id", "retrieved_at", "confidence_score", "status"] = Query(
        default="finding_id"
    ),
    sort_dir: Literal["asc", "desc"] = Query(default="asc"),
) -> FindingsPageResponse:
    """List paginated evidence findings with server-side filtering, sorting, and totals."""
    combined = _collect_all_findings(db)

    summary_counts = FindingsSummaryCounts(
        total_all=len(combined),
        validated=sum(1 for f in combined if f.status == "validated"),
        needs_validation=sum(1 for f in combined if f.status == "needs_validation"),
        rejected=sum(1 for f in combined if f.status == "rejected"),
        superseded=sum(1 for f in combined if f.status == "superseded"),
        conflicts=sum(1 for f in combined if bool(f.conflicts)),
        stale=sum(1 for f in combined if f.freshness == "stale_data"),
        live=sum(1 for f in combined if not f.is_illustrative),
        illustrative=sum(1 for f in combined if f.is_illustrative),
        agent_ids=sorted({f.agent_id for f in combined}),
    )

    filtered = combined
    if category and category.strip().casefold() != "all":
        needle = category.strip().casefold()
        filtered = [f for f in filtered if f.category.casefold() == needle]
    if agent_id and agent_id.strip().casefold() != "all":
        needle = agent_id.strip().casefold()
        filtered = [f for f in filtered if f.agent_id.casefold() == needle]
    if status and status.strip().casefold() != "all":
        needle = status.strip().casefold()
        filtered = [f for f in filtered if f.status.casefold() == needle]
    if conflicts_only:
        filtered = [f for f in filtered if bool(f.conflicts)]
    if stale_only:
        filtered = [f for f in filtered if f.freshness == "stale_data"]
    if finding_ids:
        id_set = {tok.strip() for tok in finding_ids.split(",") if tok.strip()}
        filtered = [f for f in filtered if f.finding_id in id_set]
    if search and search.strip():
        q = search.strip().casefold()
        filtered = [
            f
            for f in filtered
            if q in f.title.casefold()
            or q in f.claim.casefold()
            or q in f.finding_id.casefold()
            or q in f.geography.casefold()
        ]

    reverse = sort_dir == "desc"
    if sort_by == "retrieved_at":
        filtered.sort(key=lambda f: (f.retrieved_at, f.finding_id), reverse=reverse)
    elif sort_by == "confidence_score":
        filtered.sort(key=lambda f: (f.confidence_score, f.finding_id), reverse=reverse)
    elif sort_by == "status":
        filtered.sort(key=lambda f: (f.status, f.finding_id), reverse=reverse)
    else:
        filtered.sort(key=lambda f: f.finding_id, reverse=reverse)

    total = len(filtered)
    total_pages = max(1, math.ceil(total / page_size)) if total > 0 else 1
    offset = (page - 1) * page_size
    page_items = filtered[offset : offset + page_size]

    return FindingsPageResponse(
        items=page_items,
        total=total,
        page=page,
        page_size=page_size,
        total_pages=total_pages,
        has_next=page < total_pages,
        has_prev=page > 1,
        summary_counts=summary_counts,
    )


def _hydrated_sources(
    now: datetime | None = None, db: Session | None = None
) -> list[SourceRecordSchema]:
    current = now or datetime.now(UTC)
    by_id: dict[str, SourceRecordSchema] = {}
    for src in [*ANCHOR_SOURCES, *SNAPSHOT_SOURCES]:
        by_id[src.source_id] = src.model_copy(
            update={
                "freshness": compute_freshness_state(src.retrieved_at, src.cadence, now=current)
            }
        )
    if db is not None:
        for src in load_sources_from_db(db):
            by_id[src.source_id] = src
    return list(by_id.values())


@router.get(
    "/api/v1/sources",
    response_model=list[SourceRecordSchema],
    tags=["sources"],
)
def list_sources(db: DbSession) -> list[SourceRecordSchema]:
    """List canonical source records with live cadence-based freshness status."""
    return _hydrated_sources(db=db)


@router.get(
    "/api/v1/command-centre",
    response_model=CommandCentreResponse,
    tags=["command-centre"],
)
def get_command_centre(db: DbSession, owner_id: WorkspaceOwner) -> CommandCentreResponse:
    """Return Phase 1 Command Centre overview derived from canonical records."""
    ensure_anchor_workspace_seeded(db)
    now = datetime.now(UTC)
    sources = _hydrated_sources(now=now, db=db)
    stale_sources = [src for src in sources if src.freshness == "stale_data"]
    summaries = list_opportunities_from_db(db=db, owner_id=owner_id)
    all_findings = _collect_all_findings(db)
    conflicting_findings = [f for f in all_findings if f.conflicts]
    needs_review_findings = [f for f in all_findings if f.status == "needs_validation"]
    all_db_trades = load_trade_observations_from_db(db)
    live_8507 = compute_canonical_hs_import_summary(
        [t for t in all_db_trades if not t.is_illustrative],
        "85076000",
        prefer_live=True,
    )
    if live_8507 is not None and live_8507.total_import_usd > 0:
        china_rows = [o for o in live_8507.imports_latest if o.is_china]
        rep = china_rows[0] if china_rows else live_8507.imports_latest[0]
        china_tonnes = sum(o.normalized_qty_tonnes or 0.0 for o in china_rows)
        has_china_t = any(o.normalized_qty_tonnes is not None for o in china_rows)
        china_inr = (
            round(sum(o.import_value_inr_crore or 0.0 for o in china_rows), 2)
            if any(o.import_value_inr_crore is not None for o in china_rows)
            else None
        )
        total_inr = (
            round(sum(o.import_value_inr_crore or 0.0 for o in live_8507.imports_latest), 2)
            if any(o.import_value_inr_crore is not None for o in live_8507.imports_latest)
            else None
        )
        top_import_signals = [
            TradeObservationSchema(
                observation_id=f"live-cc-8507-china-{live_8507.latest_period}",
                hs_code="85076000",
                hs_revision="HS2022",
                commodity_name=live_8507.commodity_name,
                period=live_8507.latest_period,
                frequency="annual",
                flow_direction="import",
                origin_country="China",
                is_china=True,
                import_value_usd=live_8507.china_import_usd,
                import_value_inr_crore=china_inr,
                quantity=round(china_tonnes, 2) if has_china_t else None,
                quantity_unit="tonnes" if has_china_t else None,
                normalized_qty_tonnes=round(china_tonnes, 4) if has_china_t else None,
                china_share_pct=live_8507.china_share_pct,
                policy_levers=rep.policy_levers or ["PLI ACC Cell", "BIS QCO", "CPCB BWMR"],
                source_id=live_8507.source_id,
                publication_date=rep.publication_date,
                retrieved_at=rep.retrieved_at,
                is_illustrative=False,
            ),
            TradeObservationSchema(
                observation_id=f"live-cc-8507-world-{live_8507.latest_period}",
                hs_code="85076000",
                hs_revision="HS2022",
                commodity_name=live_8507.commodity_name,
                period=live_8507.latest_period,
                frequency="annual",
                flow_direction="import",
                origin_country="All Partners (Direct Imports)",
                is_china=False,
                import_value_usd=live_8507.total_import_usd,
                import_value_inr_crore=total_inr,
                quantity=(
                    round(live_8507.normalized_import_tonnes, 2)
                    if live_8507.normalized_import_tonnes is not None
                    else None
                ),
                quantity_unit="tonnes" if live_8507.normalized_import_tonnes is not None else None,
                normalized_qty_tonnes=live_8507.normalized_import_tonnes,
                china_share_pct=live_8507.china_share_pct,
                policy_levers=rep.policy_levers or ["PLI ACC Cell", "BIS QCO", "CPCB BWMR"],
                source_id=live_8507.source_id,
                publication_date=rep.publication_date,
                retrieved_at=rep.retrieved_at,
                is_illustrative=False,
            ),
        ]
    else:
        db_trades = [t for t in all_db_trades if t.observation_id.startswith("trade-demo-")]
        top_import_signals = db_trades or ANCHOR_TRADE_OBSERVATIONS

    review_queue: list[ReviewQueueItemSchema] = []
    for opp in summaries:
        if opp.score_status == "insufficient_evidence":
            flags = ", ".join(opp.blocking_risk_flags or ["missing_core_dimensions"])
            review_queue.append(
                ReviewQueueItemSchema(
                    item_id=f"rq-gate-{opp.opportunity_id}",
                    kind="evidence_gate",
                    title=opp.title,
                    reason=f"Locked to insufficient_evidence; blocking flags: {flags}",
                    target_href=f"/opportunities/{opp.opportunity_id}",
                    severity="high",
                )
            )
    if conflicting_findings:
        review_queue.append(
            ReviewQueueItemSchema(
                item_id="rq-conflict-lfp",
                kind="conflict",
                title="Conflicting Direct LFP lithium recovery claims (88% vs 74%)",
                reason=(
                    "Preserve both lab findings side-by-side until pilot mass balance resolves gap."
                ),
                target_href="/observatory",
                severity="high",
            )
        )
    for src in stale_sources:
        review_queue.append(
            ReviewQueueItemSchema(
                item_id=f"rq-stale-{src.source_id}",
                kind="stale_source",
                title=src.title,
                reason=(
                    f"Exceeded {src.cadence} freshness SLA (retrieved {src.retrieved_at.date()})."
                ),
                target_href="/observatory",
                severity="medium",
            )
        )

    return CommandCentreResponse(
        is_illustrative=True,
        generated_at_utc=now,
        total_opportunities=len(summaries),
        scored_opportunities=sum(1 for s in summaries if s.score_status == "scored"),
        insufficient_evidence_opportunities=sum(
            1 for s in summaries if s.score_status == "insufficient_evidence"
        ),
        findings_needing_review=len(needs_review_findings),
        conflicting_claims_count=len(conflicting_findings),
        stale_sources_count=len(stale_sources),
        review_queue=review_queue,
        top_import_signals=top_import_signals,
        opportunities=summaries,
    )


@router.post(
    "/api/v1/research/ask",
    response_model=ResearchAskResponse,
    tags=["research-canvas"],
)
def post_research_ask(
    payload: ResearchAskRequest,
    db: DbSession,
    owner_id: WorkspaceOwner,
) -> ResearchAskResponse:
    """Answer natural-language questions strictly from stored platform evidence and log history."""
    ensure_anchor_workspace_seeded(db)
    settings = get_settings()
    provider = get_model_provider(settings.ai_provider)
    response = answer_research_question(
        question=payload.question,
        provider=provider,
        opportunity_id=payload.opportunity_id,
        db=db,
    )
    save_research_history_in_db(
        db=db,
        question=payload.question,
        opportunity_id=payload.opportunity_id,
        response=response,
        owner_id=owner_id,
    )
    return response


@router.get(
    "/api/v1/research/history",
    response_model=list[ResearchHistoryItemSchema],
    tags=["research-canvas"],
)
def get_research_history(
    db: DbSession,
    owner_id: WorkspaceOwner,
    limit: int = Query(default=25, ge=1, le=100),
) -> list[ResearchHistoryItemSchema]:
    """List persisted Research Canvas Q&A history for the active workspace."""
    return list_research_history_from_db(db=db, owner_id=owner_id, limit=limit)


@router.get(
    "/api/v1/research/pins",
    response_model=list[PinnedEvidenceSchema],
    tags=["research-canvas"],
)
def get_research_pins(
    db: DbSession,
    owner_id: WorkspaceOwner,
) -> list[PinnedEvidenceSchema]:
    """List persisted pinned evidence findings for the active workspace."""
    return list_pinned_findings_from_db(db=db, owner_id=owner_id)


@router.post(
    "/api/v1/research/pins/{finding_id}",
    response_model=PinnedEvidenceSchema,
    status_code=201,
    tags=["research-canvas"],
)
def post_research_pin(
    finding_id: str,
    db: DbSession,
    owner_id: WorkspaceOwner,
    payload: PinCreateRequest | None = None,
) -> PinnedEvidenceSchema:
    """Pin a canonical evidence finding into PostgreSQL for this workspace."""
    try:
        return pin_finding_in_db(db=db, finding_id=finding_id, payload=payload, owner_id=owner_id)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.delete(
    "/api/v1/research/pins/{finding_id}",
    tags=["research-canvas"],
)
def delete_research_pin(
    finding_id: str,
    db: DbSession,
    owner_id: WorkspaceOwner,
) -> dict[str, bool]:
    """Unpin an evidence finding from the active workspace."""
    return {"unpinned": unpin_finding_in_db(db=db, finding_id=finding_id, owner_id=owner_id)}


@router.get(
    "/api/v1/research/compare",
    response_model=CompareSelectionResponse,
    tags=["opportunities"],
)
def get_research_compare(
    db: DbSession,
    owner_id: WorkspaceOwner,
) -> CompareSelectionResponse:
    """Get persisted Opportunity Explorer side-by-side compare selections."""
    return list_compare_selection_from_db(db=db, owner_id=owner_id)


@router.put(
    "/api/v1/research/compare",
    response_model=CompareSelectionResponse,
    tags=["opportunities"],
)
def put_research_compare(
    payload: CompareSelectionRequest,
    db: DbSession,
    owner_id: WorkspaceOwner,
) -> CompareSelectionResponse:
    """Persist up to 3 Opportunity Explorer compare selections."""
    try:
        return replace_compare_selection_in_db(
            db=db,
            opportunity_ids=payload.opportunity_ids,
            owner_id=owner_id,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get(
    "/api/v1/research/notes",
    response_model=list[ResearchNoteSchema],
    tags=["research-canvas"],
)
def get_research_notes(
    db: DbSession,
    owner_id: WorkspaceOwner,
) -> list[ResearchNoteSchema]:
    """List saved research notes attached to pinned findings."""
    return list_notes_from_db(db=db, owner_id=owner_id)


@router.post(
    "/api/v1/research/notes",
    response_model=ResearchNoteSchema,
    status_code=201,
    tags=["research-canvas"],
)
def post_research_note(
    payload: ResearchNoteCreate,
    db: DbSession,
    owner_id: WorkspaceOwner,
) -> ResearchNoteSchema:
    """Create a research note linked to valid finding IDs."""
    try:
        return create_note_in_db(db=db, payload=payload, owner_id=owner_id)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post(
    "/api/v1/research/promote-candidate",
    response_model=PromoteCandidateResponse,
    status_code=201,
    tags=["research-canvas"],
)
def post_promote_candidate(
    payload: PromoteCandidateRequest,
    db: DbSession,
    owner_id: WorkspaceOwner,
) -> PromoteCandidateResponse:
    """Promote an evidence finding into a gated, human-review-pending candidate."""
    try:
        return promote_finding_to_candidate_in_db(db=db, payload=payload, owner_id=owner_id)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.get(
    "/api/v1/trade/flows",
    response_model=ImportFlowResponse,
    tags=["trade-flows"],
)
def get_trade_flows(
    db: DbSession,
    period: str = Query(default="FY26-H1", description="Reporting period or 'all'"),
    hs_code: str | None = Query(default=None, description="Optional 8-digit HS code filter"),
    origin_filter: str = Query(
        default="all", description="Origin filter: 'all', 'china_only', or 'non_china'"
    ),
    min_china_share: float = Query(
        default=0.0, ge=0.0, le=100.0, description="Minimum China import share percentage"
    ),
) -> ImportFlowResponse:
    """Return filtered HS trade observations and 5-layer ECharts Sankey flow graph."""
    return build_import_flows(
        period=period,
        hs_code=hs_code,
        origin_filter=origin_filter,
        min_china_share=min_china_share,
        db=db,
    )


@router.post(
    "/api/v1/agents/import-intelligence/run",
    response_model=AgentRunRecordSchema,
    status_code=201,
    tags=["agents"],
)
def trigger_import_intelligence_run(
    db: DbSession,
    payload: ImportIntelligenceRunRequest | None = None,
) -> AgentRunRecordSchema:
    """Execute the Import Intelligence agent and persist run trail and findings."""
    settings = get_settings()
    provider = get_model_provider(settings.ai_provider)
    return run_import_intelligence_agent(provider=provider, request=payload, db=db)


@router.post(
    "/api/v1/agents/advanced-recycling/run",
    response_model=AgentRunRecordSchema,
    status_code=201,
    tags=["agents", "recycling"],
)
def trigger_advanced_recycling_run(
    db: DbSession,
    payload: AdvancedRecyclingRunRequest | None = None,
) -> AgentRunRecordSchema:
    """Execute Agent 2 (Advanced Recycling Intelligence) and persist routes, links & findings."""
    settings = get_settings()
    provider = get_model_provider(settings.ai_provider)
    return run_advanced_recycling_agent(provider=provider, request=payload, db=db)


@router.get(
    "/api/v1/recycling/routes",
    response_model=RecyclingRouteComparisonResponse,
    tags=["recycling"],
)
def get_recycling_routes(
    db: DbSession,
    vertical: str = Query(default="li_ion_lfp", description="Recycling vertical corridor"),
    material: str | None = Query(default=None, description="Optional material name filter"),
) -> RecyclingRouteComparisonResponse:
    """Return competing recycling process routes with TRL, boundary warnings & material links."""
    return get_recycling_comparison_view(db=db, vertical=vertical, material=material)


@router.post(
    "/api/v1/agents/manufacturing-opportunity/run",
    response_model=AgentRunRecordSchema,
    status_code=201,
    tags=["agents", "manufacturing"],
)
def trigger_manufacturing_opportunity_run(
    db: DbSession,
    payload: ManufacturingRunRequest | None = None,
) -> AgentRunRecordSchema:
    """Execute Agent 3 connected to Agent 1 imports and Agent 2 recovered outputs."""
    settings = get_settings()
    provider = get_model_provider(settings.ai_provider)
    return run_manufacturing_opportunity_agent(provider=provider, request=payload, db=db)


@router.get(
    "/api/v1/manufacturing/opportunities",
    response_model=ManufacturingEvaluationResponse,
    tags=["manufacturing"],
)
def get_manufacturing_opportunities(db: DbSession) -> ManufacturingEvaluationResponse:
    """Return prioritised battery manufacturing candidates with grade & supply caveats."""
    return evaluate_manufacturing_corridor(db=db)


@router.post(
    "/api/v1/intelligence/pipeline/run",
    response_model=SharedPipelineRunResponse,
    status_code=201,
    tags=["intelligence"],
)
def trigger_shared_intelligence_pipeline(
    db: DbSession,
    payload: SharedPipelineRunRequest | None = None,
) -> SharedPipelineRunResponse:
    """Run Agent 1 -> Agent 2 -> Agent 3 -> Shared Engine pipeline across battery corridor."""
    settings = get_settings()
    provider = get_model_provider(settings.ai_provider)
    return run_shared_intelligence_pipeline(db=db, provider=provider, request=payload)


@router.get(
    "/api/v1/intelligence/material-chain",
    response_model=MaterialToMarketChainResponse,
    tags=["intelligence"],
)
def get_material_to_market_chain(
    db: DbSession,
    corridor_id: str = Query(default="corridor-li-ion-lfp", description="Corridor identifier"),
) -> MaterialToMarketChainResponse:
    """Return end-to-end Material-to-Market lineage across Agents 1, 2, and 3."""
    return build_material_to_market_chain(db=db, corridor_id=corridor_id)


@router.get(
    "/api/v1/intelligence/duplicates",
    response_model=DeduplicationReportSchema,
    tags=["intelligence", "governance"],
)
def get_workspace_duplicates(
    db: DbSession,
    owner_id: WorkspaceOwner,
) -> DeduplicationReportSchema:
    """Detect candidate duplicates transparently without mutating or deleting source records."""
    return detect_workspace_duplicates(db=db, owner_id=owner_id)


@router.post(
    "/api/v1/findings/{finding_id}/review",
    response_model=FindingReviewResponse,
    tags=["findings", "governance"],
)
def post_review_finding(
    finding_id: str,
    payload: FindingReviewRequest,
    db: DbSession,
) -> FindingReviewResponse:
    """Audited status transition on an evidence finding preserving historical claim values."""
    try:
        return review_finding_in_db(db=db, finding_id=finding_id, payload=payload)
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post(
    "/api/v1/opportunities/{opportunity_id}/review",
    response_model=OpportunityApprovalResponse,
    tags=["opportunities", "governance"],
)
def post_review_opportunity(
    opportunity_id: str,
    payload: OpportunityApprovalRequest,
    db: DbSession,
    owner_id: WorkspaceOwner,
) -> OpportunityApprovalResponse:
    """Apply an audited approval workflow action enforcing v1.1 evidence and risk gates."""
    try:
        return review_opportunity_in_db(
            db=db,
            opportunity_id=opportunity_id,
            payload=payload,
            owner_id=owner_id,
        )
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ApprovalGateBlockedError as exc:
        raise HTTPException(
            status_code=409,
            detail={"message": str(exc), "blockers": exc.blockers},
        ) from exc


@router.post(
    "/api/v1/opportunities/{opportunity_id}/score-scenario",
    response_model=ScoreScenarioResponse,
    tags=["opportunities", "governance"],
)
def post_opportunity_score_scenario(
    opportunity_id: str,
    payload: ScoreScenarioRequest,
    db: DbSession,
    owner_id: WorkspaceOwner,
) -> ScoreScenarioResponse:
    """Evaluate custom 9-dimension score weights without mutating persisted baseline scores."""
    try:
        return simulate_opportunity_weight_scenario(
            db=db,
            opportunity_id=opportunity_id,
            payload=payload,
            owner_id=owner_id,
        )
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get(
    "/api/v1/agents/runs",
    response_model=AgentRunsPageResponse,
    tags=["agents"],
)
def list_agent_runs(
    db: DbSession,
    page: int = Query(default=1, ge=1, description="1-indexed page number"),
    page_size: int = Query(default=20, ge=1, le=100, description="Items per page (max 100)"),
    agent_id: str | None = Query(default=None, description="Optional runtime agent filter"),
    status: str | None = Query(default=None, description="Optional status filter"),
    sort_dir: Literal["asc", "desc"] = Query(default="desc"),
) -> AgentRunsPageResponse:
    """List paginated runtime agent executions for Agent Observatory."""
    normalized_agent = None if (not agent_id or agent_id == "all") else agent_id
    runs = load_agent_runs_from_db(db=db, agent_id=normalized_agent)
    if status and status.strip().casefold() != "all":
        st = status.strip().casefold()
        runs = [r for r in runs if r.status.casefold() == st]
    runs.sort(key=lambda r: (r.started_at, r.run_id), reverse=(sort_dir == "desc"))

    total = len(runs)
    total_pages = max(1, math.ceil(total / page_size)) if total > 0 else 1
    offset = (page - 1) * page_size
    page_items = runs[offset : offset + page_size]
    return AgentRunsPageResponse(
        items=page_items,
        total=total,
        page=page,
        page_size=page_size,
        total_pages=total_pages,
        has_next=page < total_pages,
        has_prev=page > 1,
    )


@router.get(
    "/api/v1/feasibility/context/{opportunity_id}",
    response_model=FeasibilityContextResponse,
    tags=["feasibility"],
)
def get_opportunity_feasibility_context(
    opportunity_id: str,
    db: DbSession,
    owner_id: WorkspaceOwner,
) -> FeasibilityContextResponse:
    """Return sourced Agent 1/2/3 benchmarks, cluster presets, and saved scenarios."""
    try:
        return get_feasibility_context(db=db, opportunity_id=opportunity_id, owner_id=owner_id)
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.post(
    "/api/v1/feasibility/evaluate",
    response_model=FeasibilityScenarioDetailSchema,
    tags=["feasibility"],
)
def post_evaluate_feasibility(
    payload: FeasibilityComputeRequest,
    db: DbSession,
    owner_id: WorkspaceOwner,
) -> FeasibilityScenarioDetailSchema:
    """Deterministically evaluate INR Feasibility Lab assumptions and optionally persist."""
    try:
        return evaluate_and_save_feasibility(db=db, payload=payload, owner_id=owner_id)
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.get(
    "/api/v1/feasibility/scenarios",
    response_model=list[FeasibilityScenarioDetailSchema],
    tags=["feasibility"],
)
def get_feasibility_scenarios(
    db: DbSession,
    owner_id: WorkspaceOwner,
    opportunity_id: str | None = Query(default=None, description="Optional opportunity filter"),
) -> list[FeasibilityScenarioDetailSchema]:
    """List saved Feasibility Lab scenarios for the workspace."""
    return list_feasibility_scenarios(
        db=db, opportunity_id=opportunity_id, owner_id=owner_id
    )


@router.get(
    "/api/v1/feasibility/scenarios/{scenario_id}",
    response_model=FeasibilityScenarioDetailSchema,
    tags=["feasibility"],
)
def get_single_feasibility_scenario(
    scenario_id: str,
    db: DbSession,
    owner_id: WorkspaceOwner,
) -> FeasibilityScenarioDetailSchema:
    """Retrieve a single persisted Feasibility Lab scenario by ID."""
    try:
        return get_feasibility_scenario(db=db, scenario_id=scenario_id, owner_id=owner_id)
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.delete(
    "/api/v1/feasibility/scenarios/{scenario_id}",
    tags=["feasibility"],
)
def remove_feasibility_scenario(
    scenario_id: str,
    db: DbSession,
    owner_id: WorkspaceOwner,
) -> dict[str, str | bool]:
    """Delete a user-created saved scenario (seeded baselines stay read-only)."""
    try:
        return delete_feasibility_scenario(db=db, scenario_id=scenario_id, owner_id=owner_id)
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get(
    "/api/v1/sources/registry",
    response_model=list[ExternalSourceRegistrySchema],
    tags=["sources", "external-data"],
)
def get_external_sources_registry(
    db: DbSession,
    domain: str | None = Query(
        default=None, description="Optional filter: trade, policy, research, patents, companies, fx"
    ),
) -> list[ExternalSourceRegistrySchema]:
    """Return External Source Registry with access mechanisms, licenses, and sync status."""
    return list_external_source_registry(db=db, domain=domain)


@router.get(
    "/api/v1/sources/sync-runs",
    response_model=list[ExternalSyncRunSchema],
    tags=["sources", "external-data"],
)
def get_external_sources_sync_runs(
    db: DbSession,
    source_key: str | None = Query(default=None, description="Optional registry source_key filter"),
    limit: int = Query(default=30, ge=1, le=100),
) -> list[ExternalSyncRunSchema]:
    """Return immutable retrieval telemetry history across external connectors."""
    return list_external_sync_runs(db=db, source_key=source_key, limit=limit)


@router.get(
    "/api/v1/trade/catalog",
    response_model=list[HsConcordanceItemSchema],
    tags=["trade", "external-data"],
)
def get_strategic_hs_catalog(
    db: DbSession,
    sector_vertical: str | None = Query(
        default=None, description="Optional vertical filter"
    ),
) -> list[HsConcordanceItemSchema]:
    """Return curated strategic HS 2022 corridor catalog with WCO concordance metadata."""
    return list_hs_catalog_from_db(db=db, sector_vertical=sector_vertical)


@router.get(
    "/api/v1/trade/concordance/{code}",
    response_model=HsConcordanceResolutionSchema,
    tags=["trade", "external-data"],
)
def get_hs_concordance_lookup(code: str) -> HsConcordanceResolutionSchema:
    """Resolve 6-digit or 8-digit HS codes across HS 2012/2017/2022 splits."""
    return resolve_hs_concordance(code)


@router.get(
    "/api/v1/trade/analytics",
    response_model=TradeAnalyticsResponse,
    tags=["trade", "external-data"],
)
def get_trade_corridor_analytics(
    db: DbSession,
    sector_vertical: str | None = Query(default=None, description="Optional vertical filter"),
    include_illustrative: bool = Query(
        default=True, description="Include illustrative snapshot rows alongside live data"
    ),
) -> TradeAnalyticsResponse:
    """Compute deterministic CAGR, HHI, trade balance, unit value & mirror checks."""
    ensure_anchor_workspace_seeded(db)
    observations = load_trade_observations_from_db(db)
    return compute_corridor_analytics(
        observations=observations,
        sector_vertical=sector_vertical,
        include_illustrative=include_illustrative,
    )


@router.post(
    "/api/v1/trade/import-csv",
    response_model=TradeCsvImportResponse,
    status_code=201,
    tags=["trade", "external-data"],
)
def post_import_official_trade_csv(
    payload: TradeCsvImportRequest,
    db: DbSession,
) -> TradeCsvImportResponse:
    """Validate and ingest manual India Tradestat or DGCI&S official CSV exports."""
    try:
        return import_official_trade_csv(db=db, payload=payload)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post(
    "/api/v1/ingestion/research/sync",
    response_model=ResearchSyncResponse,
    status_code=201,
    tags=["ingestion", "research", "external-data"],
)
def post_sync_research_and_patents(
    db: DbSession,
    payload: ResearchSyncRequest | None = None,
) -> ResearchSyncResponse:
    """Run incremental OpenAlex & optional Patent API ingestion with DOI deduplication."""
    return sync_research_and_patents(db=db, payload=payload or ResearchSyncRequest())


@router.post(
    "/api/v1/ingestion/filings/import",
    response_model=FilingImportResponse,
    status_code=201,
    tags=["ingestion", "companies", "patents", "external-data"],
)
def post_import_filing_or_patent(
    payload: FilingImportRequest,
    db: DbSession,
) -> FilingImportResponse:
    """Ingest verified BSE/NSE corporate disclosure or manual IPO patent filing."""
    return ingest_manual_patent_or_filing(db=db, payload=payload)


@router.get(
    "/api/v1/policy/regulations",
    response_model=list[PolicyRegulationSchema],
    tags=["policy", "external-data"],
)
def get_policy_regulations(
    db: DbSession,
    authority: str | None = Query(default=None, description="CPCB, MNRE, MHI, CBIC, BIS"),
    instrument_type: str | None = Query(
        default=None, description="epr, almm, pli, customs_tariff, qco"
    ),
) -> list[PolicyRegulationSchema]:
    """List structured CPCB, MNRE, MHI, CBIC, and BIS regulations."""
    return list_policy_regulations(
        db=db, authority=authority, instrument_type=instrument_type
    )


@router.post(
    "/api/v1/ingestion/policy/parse",
    response_model=PolicyParseResponse,
    status_code=201,
    tags=["ingestion", "policy", "external-data"],
)
def post_parse_policy_document(
    payload: PolicyParseRequest,
    db: DbSession,
) -> PolicyParseResponse:
    """Parse an official CPCB/MNRE/MHI/CBIC/BIS notification & queue for validation."""
    return parse_and_ingest_policy_document(db=db, payload=payload)


@router.post(
    "/api/v1/policy/regulations/{regulation_id}/review",
    response_model=PolicyRegulationSchema,
    tags=["policy", "governance"],
)
def post_review_policy_regulation(
    regulation_id: str,
    payload: PolicyReviewRequest,
    db: DbSession,
) -> PolicyRegulationSchema:
    """Record an audited human validation decision on a policy regulation."""
    try:
        return review_policy_regulation(
            db=db,
            regulation_id=regulation_id,
            review_status=payload.review_status,
            reviewer=payload.reviewer,
            rationale=payload.rationale,
        )
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.post(
    "/api/v1/ingestion/minerals/usgs-sync",
    response_model=UsgsSyncResponse,
    status_code=201,
    tags=["ingestion", "minerals", "external-data"],
)
def post_sync_usgs_minerals(
    db: DbSession,
    payload: UsgsSyncRequest | None = None,
) -> UsgsSyncResponse:
    """Download & ingest USGS MCS World Data CSV into PostgreSQL idempotently."""
    return sync_usgs_mineral_intelligence(db=db, payload=payload)


@router.get(
    "/api/v1/minerals/matrix",
    response_model=MineralSupplyMatrixResponse,
    tags=["minerals", "agent-6"],
)
def get_critical_minerals_matrix(db: DbSession) -> MineralSupplyMatrixResponse:
    """Return Agent 6 USGS production/reserves & linked Agent 1 HS import summary."""
    return build_critical_minerals_matrix(db=db)


@router.post(
    "/api/v1/ingestion/minerals/ibm-import",
    response_model=IbmIngestResponse,
    status_code=201,
    tags=["ingestion", "minerals", "agent-6"],
)
def post_import_ibm_minerals(
    payload: IbmIngestRequest,
    db: DbSession,
) -> IbmIngestResponse:
    """Controlled IBM IMYB/NMI ingestion (CSV, XLSX, PDF, or structured rows)."""
    return ingest_ibm_mineral_document(db=db, payload=payload)


@router.get(
    "/api/v1/minerals/india-status",
    response_model=IbmMineralsStatusResponse,
    tags=["minerals", "agent-6"],
)
def get_ibm_minerals_status(db: DbSession) -> IbmMineralsStatusResponse:
    """Return IBM IMYB & NMI source status, reporting periods, and Indian findings."""
    return build_ibm_minerals_status(db=db)


@router.post(
    "/api/v1/ingestion/minerals/auction-block",
    response_model=AuctionBlockImportResponse,
    status_code=201,
    tags=["ingestion", "minerals", "agent-6"],
)
def post_import_ncmm_auction_block(
    payload: AuctionBlockImportRequest,
    db: DbSession,
) -> AuctionBlockImportResponse:
    """Ingest critical mineral auction block status (CL vs ML, G2-G4) at needs_validation."""
    try:
        return ingest_ncmm_auction_block(db=db, payload=payload)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@router.post(
    "/api/v1/ingestion/minerals/gsi-ngdr-import",
    response_model=GsiNgdrMertImportResponse,
    status_code=201,
    tags=["ingestion", "minerals", "agent-6"],
)
def post_import_gsi_ngdr_mert(
    payload: GsiNgdrMertImportRequest,
    db: DbSession,
) -> GsiNgdrMertImportResponse:
    """Manual import of user-downloaded GSI/NGDR MERT exploration summary (no auth bypass)."""
    try:
        return ingest_gsi_ngdr_mert(db=db, payload=payload)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
