"""Central orchestrator coordinating Agent 1 (Imports) -> Agent 2 (Recycling) -> Agent 3 (Mfg)."""

from datetime import UTC, datetime
from uuid import uuid4

from sqlalchemy.orm import Session

from app.agents.advanced_recycling import (
    AGENT_ID as RECYCLING_AGENT_ID,
)
from app.agents.advanced_recycling import (
    CORRIDOR_LI_ION_LFP,
    run_advanced_recycling_agent,
)
from app.agents.import_intelligence import run_import_intelligence_agent
from app.agents.manufacturing_opportunity import run_manufacturing_opportunity_agent
from app.models.entities import AuditEventORM
from app.providers.base import ModelProvider
from app.schemas.domain import (
    AdvancedRecyclingRunRequest,
    ImportIntelligenceRunRequest,
    ManufacturingRunRequest,
    SharedPipelineRunRequest,
    SharedPipelineRunResponse,
)
from app.services.agent_store import load_material_links_from_db, load_process_routes_from_db
from app.services.research_store import ensure_anchor_workspace_seeded
from app.services.trade_store import load_trade_observations_from_db


def run_shared_intelligence_pipeline(
    db: Session,
    provider: ModelProvider,
    request: SharedPipelineRunRequest | None = None,
) -> SharedPipelineRunResponse:
    """Execute Agents 1, 2, and 3 sequentially on the shared canonical PostgreSQL graph."""
    req = request or SharedPipelineRunRequest()
    pipeline_run_id = f"pipe-{uuid4().hex[:8]}"
    ensure_anchor_workspace_seeded(db)

    run1 = run_import_intelligence_agent(
        provider=provider,
        request=ImportIntelligenceRunRequest(
            periods=req.periods,
            use_live_comtrade=req.use_live_comtrade,
        ),
        db=db,
    )
    run2 = run_advanced_recycling_agent(
        provider=provider,
        request=AdvancedRecyclingRunRequest(
            verticals=["li_ion_lfp"],
            use_live_literature=req.use_live_literature,
        ),
        db=db,
    )
    run3 = run_manufacturing_opportunity_agent(
        provider=provider,
        request=ManufacturingRunRequest(
            corridors=["li_ion_cathode_battery"],
            refresh_upstream=False,
        ),
        db=db,
    )

    trade_obs = load_trade_observations_from_db(db)
    recycling_routes = load_process_routes_from_db(
        db, agent_id=RECYCLING_AGENT_ID, route_category="recycling"
    )
    links = load_material_links_from_db(db, corridor_id=CORRIDOR_LI_ION_LFP)
    finished = datetime.now(UTC)

    audit_row = AuditEventORM(
        event_id=f"aud-pipe-{uuid4().hex[:8]}",
        entity_type="pipeline_run",
        entity_id=pipeline_run_id,
        action="shared_intelligence_pipeline_completed",
        actor="shared_intelligence_orchestrator",
        detail=(
            f"Executed Import ({run1.run_id}) -> Recycling ({run2.run_id}) -> "
            f"Manufacturing ({run3.run_id}) over {CORRIDOR_LI_ION_LFP}."
        ),
        created_at=finished,
    )
    try:
        db.add(audit_row)
        db.commit()
    except Exception:
        db.rollback()
        raise

    warnings = [*run1.warnings, *run2.warnings, *run3.warnings]
    has_live = any(not o.is_illustrative for o in trade_obs)

    return SharedPipelineRunResponse(
        pipeline_run_id=pipeline_run_id,
        corridor_id=CORRIDOR_LI_ION_LFP,
        executed_at=finished,
        agent_runs=[run1, run2, run3],
        import_observations_count=len(trade_obs),
        recycling_routes_count=len(recycling_routes),
        manufacturing_candidates_count=run3.observations_ingested,
        material_links_count=len(links),
        has_live_trade_data=has_live,
        warnings=warnings,
    )
