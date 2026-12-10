from __future__ import annotations

from datetime import datetime
from typing import Any
from uuid import UUID

from pydantic import BaseModel


class OutboxEventRead(BaseModel):
    id: UUID
    event_id: UUID
    organization_id: UUID
    event_type: str
    aggregate_type: str
    aggregate_id: str | None
    payload: dict[str, Any]
    status: str
    attempts: int
    available_at: datetime
    last_error: str | None
    created_at: datetime
    processed_at: datetime | None
