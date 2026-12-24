from __future__ import annotations

from typing import Annotated, Any
from urllib.parse import quote
from uuid import UUID
from xml.sax.saxutils import escape, quoteattr

from fastapi import APIRouter, Depends, Query, Request, Response, WebSocket, status
from fastapi.responses import JSONResponse
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from starlette.websockets import WebSocketDisconnect

from app.api.deps import get_db_session, require_permissions
from app.core.config import Settings
from app.core.errors import APIError
from app.modules.identity.schemas import Principal
from app.modules.sales import service
from app.modules.sales.schemas import (
    AgentCreateRequest,
    AgentUpdateRequest,
    OutboundCallRequest,
    TelephonyNumberCreateRequest,
    TelephonyNumberUpdateRequest,
)
from app.modules.telephony.media import TwilioMediaAdapter
from app.modules.telephony.outbound import TwilioCallError, place_call
from app.modules.telephony.security import (
    InvalidTelephonyTokenError,
    create_media_token,
    create_outbound_answer_token,
    decode_media_token,
    decode_outbound_answer_token,
    twilio_signature_is_valid,
)
from app.modules.voice.agent import generate_greeting
from app.modules.voice.client import SarvamClient, VoiceProviderError
from app.modules.voice.runner import VoiceSessionRunner

router = APIRouter(prefix="/telephony", tags=["telephony"])

TelephonyReader = Annotated[Principal, Depends(require_permissions("sales.read"))]
TelephonyEditor = Annotated[Principal, Depends(require_permissions("sales.write"))]


def _twiml(body: str) -> Response:
    content = f'<?xml version="1.0" encoding="UTF-8"?><Response>{body}</Response>'
    return Response(content=content, media_type="application/xml")


def _say(message: str) -> Response:
    return _twiml(f'<Say voice="alice" language="en-IN">{escape(message)}</Say>')


def _stream_twiml(settings: Settings, *, session_id: UUID, organization_id: UUID) -> Response:
    if not settings.telephony_public_wss_url:
        return _say("The telephony media bridge is not configured. Set TELEPHONY_PUBLIC_WSS_URL.")
    token = create_media_token(
        settings,
        session_id=session_id,
        organization_id=organization_id,
    )
    stream_url = (
        settings.telephony_public_wss_url.rstrip("/")
        + "/api/v1/telephony/twilio/stream?token="
        + quote(token)
    )
    return _twiml("<Connect><Stream url=" + quoteattr(stream_url) + " /></Connect>")


async def _busy_callback_response(session: AsyncSession, number: Any, from_number: str) -> Response:
    try:
        callback = await service.schedule_busy_callback(
            session, number=number, caller_phone=from_number
        )
        await session.commit()
    except Exception:
        await session.rollback()
        callback = None
    if callback is None:
        return _say("All agents are busy. Please try again shortly.")
    return _say(
        "All agents are busy right now. We have scheduled a callback for you in about two minutes."
    )


@router.get("/numbers", summary="List numbers linked to an agent")
async def list_numbers(
    principal: TelephonyReader,
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> dict[str, Any]:
    items = await service.list_telephony_numbers(session, organization_id=principal.organization_id)
    return {"items": items, "count": len(items)}


@router.post(
    "/numbers",
    status_code=status.HTTP_201_CREATED,
    summary="Link an owned DID to the inbound agent",
)
async def create_number(
    payload: TelephonyNumberCreateRequest,
    principal: TelephonyEditor,
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> dict[str, Any]:
    number = await service.create_telephony_number(
        session,
        organization_id=principal.organization_id,
        provider=payload.provider,
        phone_e164=payload.phone_e164,
        label=payload.label,
        agent_name=payload.agent_name,
        language_code=payload.language_code,
        provider_number_sid=payload.provider_number_sid,
        notes=payload.notes,
        user_id=principal.user_id,
        agent_id=payload.agent_id,
    )
    await session.commit()
    return number


@router.patch("/numbers/{number_id}", summary="Update number status or agent profile")
async def update_number(
    number_id: UUID,
    payload: TelephonyNumberUpdateRequest,
    principal: TelephonyEditor,
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> dict[str, Any]:
    number = await service.update_telephony_number(
        session,
        organization_id=principal.organization_id,
        number_id=number_id,
        changes=payload.model_dump(exclude_unset=True),
        user_id=principal.user_id,
    )
    await session.commit()
    return number


@router.get("/agents", summary="List agents used for inbound routing")
async def list_agents(
    principal: TelephonyReader,
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> dict[str, Any]:
    items = await service.list_agents(session, organization_id=principal.organization_id)
    return {"items": items, "count": len(items)}


@router.post(
    "/agents",
    status_code=status.HTTP_201_CREATED,
    summary="Create an agent capacity pool member",
)
async def create_agent(
    payload: AgentCreateRequest,
    principal: TelephonyEditor,
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> dict[str, Any]:
    agent = await service.create_agent(
        session,
        organization_id=principal.organization_id,
        code=payload.code,
        name=payload.name,
        language_codes=payload.language_codes,
        max_concurrent_calls=payload.max_concurrent_calls,
        user_id=principal.user_id,
    )
    await session.commit()
    return agent


@router.patch("/agents/{agent_id}", summary="Update an agent's capacity or status")
async def update_agent(
    agent_id: UUID,
    payload: AgentUpdateRequest,
    principal: TelephonyEditor,
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> dict[str, Any]:
    agent = await service.update_agent(
        session,
        organization_id=principal.organization_id,
        agent_id=agent_id,
        changes=payload.model_dump(exclude_unset=True),
        user_id=principal.user_id,
    )
    await session.commit()
    return agent


@router.get("/readiness", summary="Check Twilio inbound wiring before a live call")
async def telephony_readiness(
    request: Request,
    principal: TelephonyReader,
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> dict[str, Any]:
    settings = request.app.state.settings
    numbers = await service.list_telephony_numbers(
        session, organization_id=principal.organization_id
    )
    agents = await service.list_agents(session, organization_id=principal.organization_id)
    active_numbers = [
        number for number in numbers if number["status"] == "active" and number["inbound_enabled"]
    ]
    outbound_numbers = [
        number for number in numbers if number["status"] == "active" and number["outbound_enabled"]
    ]
    active_agents = [agent for agent in agents if agent["status"] == "active"]

    checks: list[dict[str, Any]] = []

    def add(name: str, ok: bool, detail: str, *, required: bool = True) -> None:
        checks.append({"name": name, "ok": ok, "detail": detail, "required": required})

    webhook = settings.telephony_public_webhook_url
    status_url = settings.telephony_public_status_url
    wss = settings.telephony_public_wss_url

    add(
        "twilio_auth_token",
        settings.twilio_auth_token is not None,
        "TWILIO_AUTH_TOKEN is set."
        if settings.twilio_auth_token is not None
        else "TWILIO_AUTH_TOKEN is missing; signature validation cannot be enforced.",
    )
    add(
        "signature_validation",
        settings.twilio_validate_signature,
        "Twilio signatures are enforced."
        if settings.twilio_validate_signature
        else "TWILIO_VALIDATE_SIGNATURE is false. Acceptable only for a trusted local test.",
    )
    add(
        "voice_webhook",
        webhook.startswith("https://"),
        f"Voice webhook: {webhook}"
        if webhook.startswith("https://")
        else "Set TELEPHONY_PUBLIC_WEBHOOK_URL to the public https voice webhook.",
    )
    add(
        "status_webhook",
        status_url.startswith("https://"),
        f"Status callback: {status_url}"
        if status_url.startswith("https://")
        else "Set TELEPHONY_PUBLIC_STATUS_URL to the public https status callback.",
    )
    add(
        "media_bridge",
        wss.startswith("wss://"),
        f"Media bridge: {wss}"
        if wss.startswith("wss://")
        else "Set TELEPHONY_PUBLIC_WSS_URL to the public wss host.",
    )
    add(
        "active_number",
        bool(active_numbers),
        f"{len(active_numbers)} active inbound number(s) registered."
        if active_numbers
        else "Register the Twilio DID in the registry and enable it.",
    )
    add(
        "agent_pool",
        bool(active_agents),
        f"{len(active_agents)} active agent(s)."
        if active_agents
        else "No agent is active; calls run without an agent assignment.",
        required=False,
    )
    add(
        "outbound_calling",
        settings.telephony_outbound_enabled,
        "Outbound calling is enabled."
        if settings.telephony_outbound_enabled
        else "Outbound calling is disabled (TELEPHONY_OUTBOUND_ENABLED=false).",
        required=False,
    )
    add(
        "outbound_number",
        bool(outbound_numbers),
        f"{len(outbound_numbers)} outbound-capable number(s)."
        if outbound_numbers
        else "No active Twilio number has outbound calling enabled.",
        required=False,
    )
    add(
        "outbound_url",
        bool(settings.telephony_public_status_url and _public_outbound_url(settings)),
        "Outbound TwiML and status URLs are configured."
        if settings.telephony_public_status_url and _public_outbound_url(settings)
        else "Set the public outbound TwiML URL and status callback URL.",
        required=False,
    )

    required_ok = [check for check in checks if check["required"] and check["ok"]]
    required_total = [check for check in checks if check["required"]]
    warnings = [check["detail"] for check in checks if not check["ok"]]
    return {
        "ready": len(required_ok) == len(required_total),
        "provider": "twilio",
        "checks": checks,
        "warnings": warnings,
        "numbers": {"total": len(numbers), "active": len(active_numbers)},
        "outbound_numbers": len(outbound_numbers),
        "agents": {"total": len(agents), "active": len(active_agents)},
        "paths": {
            "voice_webhook": "/api/v1/telephony/twilio/voice",
            "status_callback": "/api/v1/telephony/twilio/status",
            "media_stream": "/api/v1/telephony/twilio/stream",
        },
        "runtime": {
            "signature_validation": settings.twilio_validate_signature,
            "streaming_tts": settings.voice_streaming_tts,
            "stt_auto_language": settings.voice_stt_auto_language,
            "max_concurrent_calls": settings.voice_max_concurrent_calls,
        },
    }


def _public_outbound_url(settings: Settings) -> str | None:
    if settings.telephony_public_outbound_url:
        return settings.telephony_public_outbound_url
    webhook = settings.telephony_public_webhook_url
    if webhook.endswith("/voice"):
        return webhook[: -len("/voice")] + "/outbound"
    return None


@router.post("/outbound/calls", summary="Place a consent-gated outbound call")
async def place_outbound_call(
    payload: OutboundCallRequest,
    principal: TelephonyEditor,
    request: Request,
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> dict[str, Any]:
    settings = request.app.state.settings
    if not settings.telephony_outbound_enabled:
        raise APIError(
            status_code=403,
            code="outbound_disabled",
            message="Outbound calling is disabled. Set TELEPHONY_OUTBOUND_ENABLED=true.",
        )
    phone = service.normalize_phone_e164(payload.phone_e164)
    source = "operator_self_test" if payload.test_call else payload.source
    if payload.test_call:
        allowlist = {
            service.normalize_phone_e164(item.strip())
            for item in settings.telephony_outbound_test_allowlist.split(",")
            if item.strip()
        }
        if phone not in allowlist:
            raise APIError(
                status_code=403,
                code="test_number_not_allowlisted",
                message="Self-test calls may only go to an allowlisted operator phone.",
            )
    else:
        if not payload.consent_confirmed:
            raise APIError(
                status_code=409,
                code="consent_required",
                message="Confirm that the retailer consented before placing the call.",
            )
        if not service.within_calling_window(
            start=settings.outbound_quiet_start,
            end=settings.outbound_quiet_end,
        ):
            raise APIError(
                status_code=409,
                code="outside_calling_window",
                message="The retailer is outside the configured calling window.",
            )

    if settings.twilio_account_sid is None or settings.twilio_auth_token is None:
        raise APIError(
            status_code=503,
            code="twilio_not_configured",
            message="Set TWILIO_ACCOUNT_SID and TWILIO_AUTH_TOKEN before outbound calls.",
        )

    answer_base = _public_outbound_url(settings)
    if not answer_base or not settings.telephony_public_status_url:
        raise APIError(
            status_code=503,
            code="outbound_urls_missing",
            message="Set the public outbound TwiML URL and status callback URL first.",
        )

    try:
        call_session, attempt, number = await service.prepare_outbound_call(
            session,
            organization_id=principal.organization_id,
            retailer_id=payload.retailer_id,
            phone_e164=phone,
            source=source,
            evidence=payload.evidence or ("operator self-test" if payload.test_call else None),
            user_id=principal.user_id,
            callback_id=payload.callback_id,
            campaign_member_id=payload.campaign_member_id,
            test_call=payload.test_call,
            agent_id=payload.agent_id,
            max_concurrent_calls=settings.voice_max_concurrent_calls,
        )
    except APIError:
        await session.rollback()
        raise

    answer_token = create_outbound_answer_token(
        settings,
        session_id=call_session.id,
        organization_id=principal.organization_id,
    )
    answer_url = answer_base + "?token=" + quote(answer_token)
    try:
        provider_call_sid = await place_call(
            account_sid=(
                settings.twilio_account_sid.get_secret_value()
                if settings.twilio_account_sid
                else ""
            ),
            auth_token=(
                settings.twilio_auth_token.get_secret_value() if settings.twilio_auth_token else ""
            ),
            from_number=number.phone_e164,
            to_number=phone,
            answer_url=answer_url,
            status_callback=settings.telephony_public_status_url,
        )
    except TwilioCallError as exc:
        await service.record_outbound_dial_failure(
            session,
            attempt=attempt,
            error_code=exc.code,
            error_message=exc.message,
        )
        await session.commit()
        raise APIError(
            status_code=502,
            code="outbound_dial_failed",
            message="Twilio rejected the outbound call.",
            details={"twilio_code": exc.code, "twilio_message": exc.message},
        ) from exc

    await service.record_outbound_dial(
        session,
        attempt=attempt,
        provider_call_sid=provider_call_sid,
    )
    await session.commit()
    return {
        "call_session_id": str(call_session.id),
        "attempt_id": str(attempt.id),
        "provider_call_sid": provider_call_sid,
        "direction": "outbound",
        "test_call": payload.test_call,
        "retailer_id": str(payload.retailer_id),
        "phone_masked": service.mask_phone_e164(phone),
        "status": "dialing",
    }


@router.post(
    "/twilio/outbound",
    summary="Outbound TwiML fetched when the retailer answers",
)
async def twilio_outbound(request: Request, token: str) -> Response:
    settings = request.app.state.settings
    try:
        claims = decode_outbound_answer_token(settings, token)
    except InvalidTelephonyTokenError:
        return Response(status_code=403)
    try:
        session_id = UUID(str(claims["sub"]))
        organization_id = UUID(str(claims["org"]))
    except (KeyError, ValueError):
        return Response(status_code=403)
    session_factory = request.app.state.session_factory
    async with session_factory() as session:
        call_session = await service.get_call_session(
            session,
            organization_id=organization_id,
            session_id=session_id,
        )
        if call_session.status != "active":
            return _say("This call is no longer active.")
        return _stream_twiml(
            settings,
            session_id=call_session.id,
            organization_id=organization_id,
        )


@router.post("/twilio/voice", summary="Twilio inbound voice webhook")
async def twilio_voice(request: Request) -> Response:
    settings = request.app.state.settings
    form = await request.form()
    params = {str(key): str(value) for key, value in form.multi_items()}
    signature = request.headers.get("X-Twilio-Signature", "")
    if settings.twilio_validate_signature:
        if settings.twilio_auth_token is None:
            return _say("Telephony signature validation is not configured.")
        webhook_url = settings.telephony_public_webhook_url or str(request.url)
        if not twilio_signature_is_valid(
            url=webhook_url,
            params=params,
            signature=signature,
            auth_token=settings.twilio_auth_token.get_secret_value(),
        ):
            return Response(status_code=403)

    to_number = params.get("To", "")
    from_number = params.get("From", "")
    call_sid = params.get("CallSid", "")
    session_factory = request.app.state.session_factory
    async with session_factory() as session:
        number = await service.find_telephony_number(
            session, provider="twilio", phone_e164=to_number
        )
        if number is None or not number.inbound_enabled or number.status != "active":
            return _say("This number is not configured for inbound calls.")

        # Twilio can retry a voice webhook. Never create a second call session
        # for the same carrier CallSid; reuse the live one and mint a fresh
        # media token instead.
        if call_sid:
            existing = await service.find_call_session_by_provider_sid(
                session, provider_call_sid=call_sid
            )
            if existing is not None:
                if existing.organization_id != number.organization_id:
                    return _say("This call could not be connected.")
                if existing.status == "active":
                    return _stream_twiml(
                        settings,
                        session_id=existing.id,
                        organization_id=existing.organization_id,
                    )
                return _say("This call has already ended.")

        try:
            agent = await service.resolve_agent_for_number(session, number=number)
        except APIError:
            return await _busy_callback_response(session, number, from_number)
        if number.agent_id is not None and agent is None:
            return await _busy_callback_response(session, number, from_number)
        try:
            call_session, _ = await service.prepare_inbound_telephony_call(
                session,
                number=number,
                caller_phone=from_number,
                provider_call_sid=call_sid,
                agent_id=agent.id if agent else None,
            )
        except IntegrityError:
            await session.rollback()
            existing = await service.find_call_session_by_provider_sid(
                session, provider_call_sid=call_sid
            )
            if (
                existing is not None
                and existing.organization_id == number.organization_id
                and existing.status == "active"
            ):
                return _stream_twiml(
                    settings,
                    session_id=existing.id,
                    organization_id=existing.organization_id,
                )
            return _say("The call could not be connected.")
        except APIError as exc:
            await session.rollback()
            if exc.code == "retailer_suppressed":
                return _say("This number is not available for calls.")
            if exc.code == "call_in_progress":
                return await _busy_callback_response(session, number, from_number)
            if exc.code in {"agent_capacity_reached", "call_capacity_reached"}:
                return await _busy_callback_response(session, number, from_number)
            return _say("The call could not be connected.")
        await session.commit()
        return _stream_twiml(
            settings,
            session_id=call_session.id,
            organization_id=number.organization_id,
        )


@router.post("/twilio/status", summary="Twilio call status callback")
async def twilio_status(request: Request) -> Response:
    settings = request.app.state.settings
    form = await request.form()
    params = {str(key): str(value) for key, value in form.multi_items()}
    if settings.twilio_validate_signature:
        if settings.twilio_auth_token is None or not settings.telephony_public_status_url:
            return Response(status_code=403)
        if not twilio_signature_is_valid(
            url=settings.telephony_public_status_url,
            params=params,
            signature=request.headers.get("X-Twilio-Signature", ""),
            auth_token=settings.twilio_auth_token.get_secret_value(),
        ):
            return Response(status_code=403)

    call_sid = params.get("CallSid", "")
    call_status = params.get("CallStatus", "").strip().lower()
    terminal = {"completed", "busy", "failed", "no-answer", "canceled"}
    if call_sid and (call_status in terminal or call_status in {"answered", "in-progress"}):
        session_factory = request.app.state.session_factory
        async with session_factory() as session:
            try:
                await service.apply_provider_status(
                    session,
                    provider_call_sid=call_sid,
                    provider_status=call_status,
                    max_attempts=settings.outbound_max_attempts,
                    retry_minutes=settings.outbound_retry_minutes,
                    error_code=params.get("ErrorCode"),
                )
                await session.commit()
            except Exception:
                await session.rollback()
    return JSONResponse({"ok": True})


@router.websocket("/twilio/stream")
async def twilio_stream(websocket: WebSocket, token: Annotated[str, Query(min_length=10)]) -> None:
    settings = websocket.app.state.settings
    try:
        claims = decode_media_token(settings, token)
    except InvalidTelephonyTokenError:
        await websocket.accept()
        await websocket.close(code=4401)
        return

    session_factory = websocket.app.state.session_factory
    try:
        session_id = UUID(str(claims["sub"]))
        organization_id = UUID(str(claims["org"]))
    except (KeyError, ValueError):
        await websocket.accept()
        await websocket.close(code=4401)
        return

    async with session_factory() as session:
        call_session = await service.get_call_session(
            session,
            organization_id=organization_id,
            session_id=session_id,
        )
        if call_session.status != "active":
            await websocket.accept()
            await websocket.close(code=4409)
            return
        context = await service.retailer_context(
            session,
            organization_id=organization_id,
            retailer_id=call_session.retailer_id,
        )
        retailer = context["retailer"]
        distributor = context["distributor"]
        snapshot = context["inventory_snapshot"]
        try:
            client = SarvamClient(settings)
        except VoiceProviderError:
            await websocket.accept()
            await websocket.close(code=4503)
            return
        greeting = await generate_greeting(
            client,
            retailer_name=retailer["name"],
            language_code=retailer["language_code"],
            language_label=retailer["language_label"],
        )
        call_session.greeting_text = greeting
        await session.commit()
        retailer_payload = {
            "name": retailer["name"],
            "code": retailer["code"],
            "city": retailer["city"],
            "state": retailer["state"],
            "language_code": retailer["language_code"],
            "distributor_code": distributor["code"] if distributor else None,
            "distributor_name_status": distributor["name_status"] if distributor else None,
            "snapshot_date": snapshot["snapshot_date"] if snapshot else None,
        }

    adapter = TwilioMediaAdapter(websocket)
    runner = VoiceSessionRunner(
        websocket=adapter,  # type: ignore[arg-type]
        client=client,
        session_factory=session_factory,
        organization_id=organization_id,
        retailer_id=call_session.retailer_id,
        call_session_id=call_session.id,
        user_id=None,
        retailer=retailer_payload,
        greeting=greeting,
        vad_silence_ms=settings.voice_vad_silence_ms,
        vad_threshold=settings.voice_vad_threshold,
        no_input_seconds=settings.voice_no_input_seconds,
        max_call_seconds=settings.voice_max_call_seconds,
        auto_language=settings.voice_stt_auto_language,
        streaming_tts=settings.voice_streaming_tts,
        channel=call_session.channel,
    )
    try:
        await runner.run()
    except WebSocketDisconnect:
        pass
    finally:
        await adapter.close()
