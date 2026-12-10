from __future__ import annotations

import contextlib
from typing import Annotated, Any
from uuid import UUID

from fastapi import APIRouter, Depends, Query, WebSocket, WebSocketDisconnect, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_app_settings, get_db_session, require_permissions
from app.core.config import Settings
from app.core.errors import APIError
from app.modules.identity.schemas import Principal
from app.modules.identity.service import load_principal
from app.modules.sales import service as sales_service
from app.modules.sales.schemas import VoiceSessionRequest
from app.modules.voice.agent import generate_greeting
from app.modules.voice.client import SarvamClient, VoiceProviderError
from app.modules.voice.runner import VoiceSessionRunner
from app.modules.voice.tickets import (
    InvalidVoiceTicketError,
    create_voice_ticket,
    decode_voice_ticket,
)

router = APIRouter(prefix="/voice", tags=["voice"])

VoiceCaller = Annotated[Principal, Depends(require_permissions("voice.call"))]


@router.post(
    "/sessions",
    status_code=status.HTTP_201_CREATED,
    summary="Start a live browser voice session",
)
async def create_voice_session(
    payload: VoiceSessionRequest,
    principal: VoiceCaller,
    session: Annotated[AsyncSession, Depends(get_db_session)],
    settings: Annotated[Settings, Depends(get_app_settings)],
) -> dict[str, Any]:
    call_session = await sales_service.create_call_session(
        session,
        organization_id=principal.organization_id,
        retailer_id=payload.retailer_id,
        user_id=principal.user_id,
        max_concurrent_calls=settings.voice_max_concurrent_calls,
    )
    if payload.campaign_id is not None or payload.campaign_member_id is not None:
        if payload.campaign_id is None or payload.campaign_member_id is None:
            raise APIError(
                status_code=422,
                code="campaign_context_incomplete",
                message="campaign_id and campaign_member_id must be supplied together.",
            )
        await sales_service.mark_campaign_member_calling(
            session,
            organization_id=principal.organization_id,
            campaign_id=payload.campaign_id,
            member_id=payload.campaign_member_id,
            call_session_id=call_session.id,
            retailer_id=payload.retailer_id,
        )
    if payload.callback_id is not None:
        await sales_service.attach_callback_to_call(
            session,
            organization_id=principal.organization_id,
            callback_id=payload.callback_id,
            call_session_id=call_session.id,
            retailer_id=payload.retailer_id,
        )
    context = await sales_service.retailer_context(
        session,
        organization_id=principal.organization_id,
        retailer_id=payload.retailer_id,
    )
    retailer = context["retailer"]
    distributor = context["distributor"]
    snapshot = context["inventory_snapshot"]
    try:
        client = SarvamClient(settings)
    except VoiceProviderError as exc:
        await session.rollback()
        raise APIError(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            code="voice_provider_not_configured",
            message=str(exc),
        ) from exc
    greeting = await generate_greeting(
        client,
        retailer_name=retailer["name"],
        language_code=retailer["language_code"],
        language_label=retailer["language_label"],
    )
    call_session.greeting_text = greeting
    await session.flush()
    await session.commit()
    return {
        "session_id": str(call_session.id),
        "status": call_session.status,
        "channel": "browser_voice",
        "disclaimer": "Live browser audio session. This is not a PSTN telephone call.",
        "greeting": greeting,
        "retailer": {
            **retailer,
            "distributor_code": distributor["code"],
            "distributor_name_status": distributor["name_status"],
            "snapshot_date": snapshot["snapshot_date"] if snapshot else None,
        },
        "language_code": retailer["language_code"],
    }


@router.post("/sessions/{session_id}/ticket", summary="Mint a short-lived realtime ticket")
async def create_voice_session_ticket(
    session_id: UUID,
    principal: VoiceCaller,
    session: Annotated[AsyncSession, Depends(get_db_session)],
    settings: Annotated[Settings, Depends(get_app_settings)],
) -> dict[str, Any]:
    call_session = await sales_service.get_call_session(
        session,
        organization_id=principal.organization_id,
        session_id=session_id,
    )
    if call_session.status != "active":
        raise APIError(
            status_code=409,
            code="call_session_not_active",
            message="The voice session is no longer active.",
        )
    ticket, expires_at = create_voice_ticket(
        settings,
        session_id=call_session.id,
        user_id=principal.user_id,
        organization_id=principal.organization_id,
    )
    return {
        "ticket": ticket,
        "expires_at": expires_at.isoformat(),
        "expires_in": settings.voice_realtime_ticket_ttl_seconds,
    }


@router.get("/sessions/{session_id}", summary="Get a call session and transcript")
async def get_voice_session(
    session_id: UUID,
    principal: VoiceCaller,
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> dict[str, Any]:
    call_session = await sales_service.get_call_session(
        session,
        organization_id=principal.organization_id,
        session_id=session_id,
    )
    return {
        "id": str(call_session.id),
        "status": call_session.status,
        "channel": call_session.channel,
        "language_code": call_session.language_code,
        "outcome": call_session.outcome,
        "started_at": call_session.started_at.isoformat(),
        "ended_at": call_session.ended_at.isoformat() if call_session.ended_at else None,
        "transcript": call_session.transcript,
        "metrics": call_session.metrics,
    }


@router.websocket("/sessions/{session_id}/stream")
async def voice_stream(
    websocket: WebSocket,
    session_id: UUID,
    ticket: Annotated[str, Query(min_length=10)],
) -> None:
    settings = websocket.app.state.settings
    session_factory = websocket.app.state.session_factory
    assert isinstance(settings, Settings)

    try:
        claims = decode_voice_ticket(settings, ticket)
    except InvalidVoiceTicketError:
        await websocket.accept()
        await websocket.send_json({"type": "error", "message": "Invalid voice ticket"})
        await websocket.close(code=4401)
        return
    if claims.session_id != session_id:
        await websocket.accept()
        await websocket.send_json({"type": "error", "message": "Ticket does not match session"})
        await websocket.close(code=4401)
        return

    async with session_factory() as session:
        principal = await load_principal(
            session,
            user_id=claims.user_id,
            organization_id=claims.organization_id,
        )
        if principal is None:
            await websocket.accept()
            await websocket.send_json({"type": "error", "message": "Invalid principal"})
            await websocket.close(code=4401)
            return
        call_session = await sales_service.get_call_session(
            session,
            organization_id=principal.organization_id,
            session_id=session_id,
        )
        if call_session.status != "active":
            await websocket.accept()
            await websocket.send_json({"type": "error", "message": "Session is not active"})
            await websocket.close(code=4409)
            return
        context = await sales_service.retailer_context(
            session,
            organization_id=principal.organization_id,
            retailer_id=call_session.retailer_id,
        )
        retailer = context["retailer"]
        distributor = context["distributor"]
        snapshot = context["inventory_snapshot"]
        retailer_payload = {
            **retailer,
            "distributor_code": distributor["code"],
            "distributor_name_status": distributor["name_status"],
            "snapshot_date": snapshot["snapshot_date"] if snapshot else None,
            "suppression": context["suppression"],
        }
        organization_id = principal.organization_id
        user_id = principal.user_id
        retailer_id = call_session.retailer_id
        call_session_id = call_session.id
        greeting = call_session.greeting_text or ""

    try:
        client = SarvamClient(settings)
    except VoiceProviderError as exc:
        await websocket.accept()
        await websocket.send_json({"type": "error", "message": str(exc)})
        await websocket.close(code=1011)
        return

    if not greeting:
        greeting = await generate_greeting(
            client,
            retailer_name=str(retailer["name"]),
            language_code=str(retailer["language_code"]),
            language_label=str(retailer["language_label"]),
        )

    runner = VoiceSessionRunner(
        websocket=websocket,
        client=client,
        session_factory=session_factory,
        organization_id=organization_id,
        retailer_id=retailer_id,
        call_session_id=call_session_id,
        user_id=user_id,
        retailer=retailer_payload,
        greeting=greeting,
        vad_silence_ms=settings.voice_vad_silence_ms,
        vad_threshold=settings.voice_vad_threshold,
        no_input_seconds=settings.voice_no_input_seconds,
        max_call_seconds=settings.voice_max_call_seconds,
        auto_language=settings.voice_stt_auto_language,
        streaming_tts=settings.voice_streaming_tts,
    )
    try:
        await runner.run()
    except WebSocketDisconnect:
        pass
    except Exception as exc:
        with contextlib.suppress(Exception):
            await websocket.send_json({"type": "error", "message": f"Session failed: {exc}"})
