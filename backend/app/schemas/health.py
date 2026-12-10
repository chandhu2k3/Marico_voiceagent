from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field


class RuntimeMode(BaseModel):
    """Non-secret runtime configuration relevant to operator trust."""

    synthetic_dataset_lock: bool
    allow_real_calls: bool
    call_recording_enabled: bool
    telephony_adapter: str
    voice_adapter: str
    llm_adapter: str
    oms_adapter: str
    storage_adapter: str


class HealthLive(BaseModel):
    status: Literal["ok"]
    service: str
    version: str
    environment: str
    timezone: str
    mode: RuntimeMode


class DependencyCheck(BaseModel):
    status: Literal["ok", "error"]
    latency_ms: float = Field(ge=0)
    detail: str | None = None


class HealthReady(BaseModel):
    status: Literal["ready", "not_ready"]
    checked_at: datetime
    checks: dict[str, DependencyCheck]


class ServiceInfo(BaseModel):
    service: str
    version: str
    environment: str
    docs_url: str
    openapi_url: str
    health_live_url: str
    health_ready_url: str
