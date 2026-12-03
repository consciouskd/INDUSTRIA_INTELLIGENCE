"""Typed health and system-status API contracts."""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel


class ProviderHealth(BaseModel):
    """Health report for the configured AI model provider."""

    provider: str
    status: Literal["ok", "degraded", "unavailable"]
    paid_api_required: bool
    detail: str


class SystemStatusResponse(BaseModel):
    """Platform foundation status payload."""

    app_name: str
    app_env: str
    spec_version: str
    status: Literal["ok"]
    data_mode: Literal["illustrative_fixture", "live_db"]
    ai_provider: ProviderHealth
    timestamp_utc: datetime
