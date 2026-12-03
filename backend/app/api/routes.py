"""Versioned API routes for system status and Phase 0 anchor opportunities."""

from datetime import UTC, datetime

from fastapi import APIRouter, HTTPException, Query

from app.core.config import get_settings
from app.fixtures.anchor_data import (
    ANCHOR_FINDINGS,
    ANCHOR_OPPORTUNITIES,
    to_opportunity_summary,
)
from app.providers.base import get_model_provider
from app.schemas.domain import (
    EvidenceFindingSchema,
    OpportunityDetailSchema,
    OpportunitySummarySchema,
)
from app.schemas.health import SystemStatusResponse

router = APIRouter()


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
    sector: str | None = Query(default=None, description="Optional case-insensitive sector filter"),
) -> list[OpportunitySummarySchema]:
    """List illustrative Phase 0 opportunities with separated score and confidence."""
    items = ANCHOR_OPPORTUNITIES
    if sector:
        needle = sector.strip().casefold()
        items = [opp for opp in items if needle in opp.sector.casefold()]
    return [to_opportunity_summary(opp) for opp in items]


@router.get(
    "/api/v1/opportunities/{opportunity_id}",
    response_model=OpportunityDetailSchema,
    tags=["opportunities"],
)
def get_opportunity_detail(opportunity_id: str) -> OpportunityDetailSchema:
    """Return full evidence, trade observations, process routes, and unknowns for an opportunity."""
    for opp in ANCHOR_OPPORTUNITIES:
        if opp.opportunity_id == opportunity_id:
            return opp
    raise HTTPException(status_code=404, detail=f"Opportunity '{opportunity_id}' not found.")


@router.get(
    "/api/v1/findings",
    response_model=list[EvidenceFindingSchema],
    tags=["findings"],
)
def list_findings(
    category: str | None = Query(default=None, description="Optional category filter"),
) -> list[EvidenceFindingSchema]:
    """List structured evidence findings with provenance, freshness, and conflicts."""
    if not category:
        return ANCHOR_FINDINGS
    needle = category.strip().casefold()
    return [item for item in ANCHOR_FINDINGS if item.category.casefold() == needle]
