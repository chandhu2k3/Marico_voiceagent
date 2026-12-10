from __future__ import annotations

from fastapi.testclient import TestClient
from pydantic import SecretStr
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.identity.models import Organization, User
from app.modules.sales import service
from app.modules.sales.models import CallSession
from tests.integration.conftest import login

WEBHOOK_URL = "https://example.test/api/v1/telephony/twilio/voice"
STATUS_URL = "https://example.test/api/v1/telephony/twilio/status"


async def _retailer(db_session: AsyncSession, organization: Organization, user: User):
    return await service.create_retailer(
        db_session,
        organization_id=organization.id,
        name="Telephony Test Kirana",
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


async def test_voice_webhook_returns_media_stream_and_records_call_sid(
    client: TestClient,
    seeded_admin: tuple[Organization, User],
    db_session: AsyncSession,
) -> None:
    organization, user = seeded_admin
    await service.create_telephony_number(
        db_session,
        organization_id=organization.id,
        provider="twilio",
        phone_e164="+919900001234",
        label="Twilio test line",
        agent_name="Riya",
        language_code="hi-IN",
        provider_number_sid="PN123",
        notes=None,
        user_id=user.id,
    )
    await db_session.commit()

    client.app.state.settings.telephony_public_wss_url = "wss://example.test"
    response = client.post(
        "/api/v1/telephony/twilio/voice",
        data={"To": "+919900001234", "From": "+919900000001", "CallSid": "CA_WEBHOOK_1"},
    )
    assert response.status_code == 200, response.text
    assert "<Connect><Stream" in response.text
    assert "wss://example.test/api/v1/telephony/twilio/stream?token=" in response.text

    db_session.expire_all()
    session = await service.find_call_session_by_provider_sid(
        db_session, provider_call_sid="CA_WEBHOOK_1"
    )
    assert session is not None
    assert session.status == "active"
    assert session.channel == "telephony_twilio"

    retry = client.post(
        "/api/v1/telephony/twilio/voice",
        data={"To": "+919900001234", "From": "+919900000001", "CallSid": "CA_WEBHOOK_1"},
    )
    assert retry.status_code == 200, retry.text
    assert "<Connect><Stream" in retry.text

    db_session.expire_all()
    total = await db_session.scalar(
        select(func.count())
        .select_from(CallSession)
        .where(CallSession.provider_call_sid == "CA_WEBHOOK_1")
    )
    assert total == 1


async def test_status_callback_closes_the_active_call(
    client: TestClient,
    seeded_admin: tuple[Organization, User],
    db_session: AsyncSession,
) -> None:
    organization, user = seeded_admin
    retailer = await _retailer(db_session, organization, user)
    session = await service.create_call_session(
        db_session,
        organization_id=organization.id,
        retailer_id=retailer.id,
        user_id=None,
        channel="telephony_twilio",
        provider_call_sid="CA_STATUS_1",
    )
    await db_session.commit()
    session_id = session.id

    response = client.post(
        "/api/v1/telephony/twilio/status",
        data={"CallSid": "CA_STATUS_1", "CallStatus": "completed"},
    )
    assert response.status_code == 200, response.text

    db_session.expire_all()
    refreshed = await db_session.get(type(session), session_id)
    assert refreshed is not None
    await db_session.refresh(refreshed)
    assert refreshed.status == "completed"
    assert refreshed.outcome == "completed"
    assert refreshed.ended_at is not None


async def test_voice_webhook_rejects_an_invalid_signature(
    client: TestClient,
    seeded_admin: tuple[Organization, User],
    db_session: AsyncSession,
) -> None:
    organization, user = seeded_admin
    await service.create_telephony_number(
        db_session,
        organization_id=organization.id,
        provider="twilio",
        phone_e164="+919900001234",
        label="Twilio test line",
        agent_name="Riya",
        language_code="hi-IN",
        provider_number_sid="PN123",
        notes=None,
        user_id=user.id,
    )
    await db_session.commit()

    settings = client.app.state.settings
    settings.twilio_validate_signature = True
    settings.twilio_auth_token = SecretStr("test-auth-token")
    settings.telephony_public_webhook_url = WEBHOOK_URL
    settings.telephony_public_status_url = STATUS_URL

    response = client.post(
        "/api/v1/telephony/twilio/voice",
        data={"To": "+919900001234", "From": "+919900000001", "CallSid": "CA_WEBHOOK_2"},
        headers={"X-Twilio-Signature": "wrong"},
    )
    assert response.status_code == 403


async def test_readiness_reports_missing_live_configuration(
    client: TestClient,
    seeded_admin: tuple[Organization, User],
) -> None:
    del seeded_admin
    headers = login(client)
    response = client.get("/api/v1/telephony/readiness", headers=headers)
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["ready"] is False
    assert body["provider"] == "twilio"
    assert body["paths"]["voice_webhook"] == "/api/v1/telephony/twilio/voice"
    names = {check["name"] for check in body["checks"]}
    assert {"twilio_auth_token", "media_bridge", "active_number"} <= names
