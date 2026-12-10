from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_db_session, require_permissions
from app.modules.audit.schemas import AuditEventRead
from app.modules.audit.service import list_events
from app.modules.identity.constants import AUDIT_READ
from app.modules.identity.schemas import Principal

router = APIRouter(prefix="/audit", tags=["audit"])

_AUDIT_READ = Depends(require_permissions(AUDIT_READ))


@router.get(
    "/events",
    response_model=list[AuditEventRead],
    summary="List audit events in the current organisation",
)
async def list_audit_events(
    principal: Annotated[Principal, _AUDIT_READ],
    session: Annotated[AsyncSession, Depends(get_db_session)],
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
    action: str | None = None,
    entity_type: str | None = None,
) -> list[AuditEventRead]:
    events = await list_events(
        session,
        organization_id=principal.organization_id,
        limit=limit,
        offset=offset,
        action=action,
        entity_type=entity_type,
    )
    return [AuditEventRead.model_validate(event, from_attributes=True) for event in events]
