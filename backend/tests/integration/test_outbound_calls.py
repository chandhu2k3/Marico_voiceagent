from __future__ import annotations

from uuid import UUID

from fastapi.testclient import TestClient
from pydantic import SecretStr
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.identity.models import Organization, User
from app.modules.sales import service
from app.modules.sales.models import Callback, CallConsent, CallSession, OutboundAttempt
from tests.integration.conftest import login


async def _retailer(db_session: AsyncSession, organization: Organization, user: User):
    return await service.create_retailer(
        db_session,
        organization_id=organization.id,
        name="Outbound Test Kirana",
        city="Indore",
        state="Madhya Pradesh",
        language_code="hi-IN",
        outlet_type="Kirana",
        segment="Medium",
        distributor_code=None,
        phone_e164=None,
        estimated_monthly_sales_inr=25000,
        verification_status="verified",
        actor_user_id=user.id,
    )


async def _number(db_session: AsyncSession, organization: Organization, user: User):
    return await service.create_telephony_number(
        db_session,
        organization_id=organization.id,
        provider="twilio",
        phone_e164="+919900001234",
        label="Outbound test line",
        agent_name="Riya",
        language_code="hi-IN",
        provider_number_sid="PN123",
        notes=None,
        user_id=user.id,
    )


async def test_prepare_outbound_call_sets_direction_and_consent(
    seeded_admin: tuple[Organization, User],
    db_session: AsyncSession,
) -> None:
    organization, user = seeded_admin
    retailer = await _retailer(db_session, organization, user)
    await _number(db_session, organization, user)
    call_session, attempt, _ = await service.prepare_outbound_call(
        db_session,
        organization_id=organization.id,
        retailer_id=retailer.id,
        phone_e164="+919900000777",
        source="operator_attested",
        evidence="operator confirmed the callback",
        user_id=user.id,
    )
    await db_session.commit()

    assert call_session.direction == "outbound"
    assert call_session.consent_id is not None
    assert attempt.status == "queued"
    consent = await db_session.get(CallConsent, call_session.consent_id)
    assert consent is not None
    assert consent.status == "granted"


async def test_outbound_call_is_blocked_by_dnc(
    seeded_admin: tuple[Organization, User],
    db_session: AsyncSession,
) -> None:
    organization, user = seeded_admin
    retailer = await _retailer(db_session, organization, user)
    await _number(db_session, organization, user)
    await service.add_suppression(
        db_session,
        organization_id=organization.id,
        retailer_id=retailer.id,
        reason="retailer_request",
        source="call",
        user_id=user.id,
    )
    try:
        await service.prepare_outbound_call(
            db_session,
            organization_id=organization.id,
            retailer_id=retailer.id,
            phone_e164="+919900000777",
            source="operator_attested",
            evidence="should not dial",
            user_id=user.id,
        )
    except Exception as exc:
        assert getattr(exc, "code", None) == "retailer_suppressed"
    else:
        raise AssertionError("A DNC retailer must not be dialled")


async def test_test_outbound_endpoint_requires_allowlist(
    client: TestClient,
    seeded_admin: tuple[Organization, User],
    db_session: AsyncSession,
    monkeypatch,
) -> None:
    organization, user = seeded_admin
    retailer = await _retailer(db_session, organization, user)
    await _number(db_session, organization, user)
    await db_session.commit()

    async def fake_place_call(**kwargs: object) -> str:
        assert kwargs["to_number"] == "+919900000777"
        return "CA_OUTBOUND_1"

    monkeypatch.setattr(
        "app.api.v1.endpoints.telephony.place_call",
        fake_place_call,
    )
    settings = client.app.state.settings
    settings.telephony_outbound_enabled = True
    settings.telephony_outbound_test_allowlist = "+919900000777"
    settings.twilio_account_sid = SecretStr("ACtest")
    settings.twilio_auth_token = SecretStr("test-token")
    settings.telephony_public_outbound_url = "https://example.test/api/v1/telephony/twilio/outbound"
    settings.telephony_public_status_url = "https://example.test/api/v1/telephony/twilio/status"

    response = client.post(
        "/api/v1/telephony/outbound/calls",
        json={
            "retailer_id": str(retailer.id),
            "phone_e164": "+919900000777",
            "test_call": True,
        },
        headers=login(client),
    )
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["provider_call_sid"] == "CA_OUTBOUND_1"

    db_session.expire_all()
    call_session = await db_session.get(CallSession, UUID(body["call_session_id"]))
    assert call_session is not None
    assert call_session.direction == "outbound"
    assert call_session.provider_call_sid == "CA_OUTBOUND_1"
    attempt = await db_session.scalar(
        select(OutboundAttempt).where(OutboundAttempt.call_session_id == call_session.id)
    )
    assert attempt is not None
    assert attempt.status == "dialing"


async def test_outbound_endpoint_requires_consent(
    client: TestClient,
    seeded_admin: tuple[Organization, User],
    db_session: AsyncSession,
) -> None:
    organization, user = seeded_admin
    retailer = await _retailer(db_session, organization, user)
    await _number(db_session, organization, user)
    await db_session.commit()
    settings = client.app.state.settings
    settings.telephony_outbound_enabled = True

    response = client.post(
        "/api/v1/telephony/outbound/calls",
        json={
            "retailer_id": str(retailer.id),
            "phone_e164": "+919900000777",
            "consent_confirmed": False,
        },
        headers=login(client),
    )
    assert response.status_code == 409
    assert response.json()["error"]["code"] == "consent_required"


async def test_busy_outbound_call_schedules_a_callback_retry(
    client: TestClient,
    seeded_admin: tuple[Organization, User],
    db_session: AsyncSession,
) -> None:
    organization, user = seeded_admin
    retailer = await _retailer(db_session, organization, user)
    await _number(db_session, organization, user)
    callback = await service.record_callback(
        db_session,
        organization_id=organization.id,
        retailer_id=retailer.id,
        call_session_id=None,
        reason="retailer_busy",
        requested_for="in 2 minutes",
        user_id=user.id,
    )
    call_session, attempt, _ = await service.prepare_outbound_call(
        db_session,
        organization_id=organization.id,
        retailer_id=retailer.id,
        phone_e164="+919900000777",
        source="retailer_callback_request",
        evidence="retailer requested a callback",
        user_id=user.id,
        callback_id=callback.id,
    )
    await service.record_outbound_dial(
        db_session,
        attempt=attempt,
        provider_call_sid="CA_BUSY_1",
    )
    await db_session.commit()
    session_id = call_session.id
    callback_id = callback.id
    settings = client.app.state.settings
    settings.twilio_validate_signature = False

    response = client.post(
        "/api/v1/telephony/twilio/status",
        data={"CallSid": "CA_BUSY_1", "CallStatus": "busy"},
    )
    assert response.status_code == 200, response.text

    db_session.expire_all()
    refreshed = await db_session.get(CallSession, session_id)
    assert refreshed is not None
    assert refreshed.status == "completed"
    assert refreshed.outcome == "busy"
    refreshed_callback = await db_session.get(Callback, callback_id)
    assert refreshed_callback is not None
    assert refreshed_callback.status == "open"
    assert refreshed_callback.due_at is not None
