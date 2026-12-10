from __future__ import annotations

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import APIError
from app.modules.identity.bootstrap import bootstrap_organization
from app.modules.identity.models import Organization, User
from app.modules.sales import service
from tests.integration.conftest import login


def _payload(**overrides: object) -> dict[str, object]:
    payload: dict[str, object] = {
        "provider": "twilio",
        "phone_e164": "+919900001234",
        "label": "Inbound sales line",
        "agent_name": "Riya",
        "language_code": "hi-IN",
        "provider_number_sid": "PN123",
        "notes": "Twilio sandbox DID",
    }
    payload.update(overrides)
    return payload


async def test_register_and_disable_a_did(
    client: TestClient,
    seeded_admin: tuple[Organization, User],
    db_session: AsyncSession,
) -> None:
    del db_session
    headers = login(client)

    created = client.post("/api/v1/telephony/numbers", json=_payload(), headers=headers)
    assert created.status_code == 201, created.text
    number = created.json()
    assert number["phone_e164"] == "+919900001234"
    assert number["status"] == "active"
    assert number["inbound_enabled"] is True

    duplicate = client.post("/api/v1/telephony/numbers", json=_payload(), headers=headers)
    assert duplicate.status_code == 409
    assert duplicate.json()["error"]["code"] == "telephony_number_exists"

    updated = client.patch(
        f"/api/v1/telephony/numbers/{number['id']}",
        json={"inbound_enabled": False, "agent_name": "Riya Telephony"},
        headers=headers,
    )
    assert updated.status_code == 200, updated.text
    assert updated.json()["inbound_enabled"] is False
    assert updated.json()["agent_name"] == "Riya Telephony"

    listing = client.get("/api/v1/telephony/numbers", headers=headers)
    assert listing.status_code == 200
    assert listing.json()["count"] == 1

    events = client.get("/api/v1/audit/events?limit=20", headers=headers)
    actions = {event["action"] for event in events.json()}
    assert {"telephony.number_linked", "telephony.number_updated"} <= actions


def test_twilio_webhook_rejects_an_unknown_number(client: TestClient) -> None:
    response = client.post(
        "/api/v1/telephony/twilio/voice",
        data={"To": "+919999999999", "From": "+919900000001", "CallSid": "CA123"},
    )
    assert response.status_code == 200
    assert "not configured" in response.text


async def test_a_did_cannot_be_claimed_by_two_organisations(
    seeded_admin: tuple[Organization, User],
    db_session: AsyncSession,
) -> None:
    organization, user = seeded_admin
    await service.create_telephony_number(
        db_session,
        organization_id=organization.id,
        provider="twilio",
        phone_e164="+919900001234",
        label="Org one line",
        agent_name="Riya",
        language_code="hi-IN",
        provider_number_sid="PN123",
        notes=None,
        user_id=user.id,
    )
    other_org, other_user = await bootstrap_organization(
        db_session,
        organization_name="Other Org",
        organization_slug="other-org",
        admin_email="other-admin@marico-demo.com",
        admin_password="CorrectHorseBatteryStaple9!",
        admin_full_name="Other Admin",
    )
    with pytest.raises(APIError) as caught:
        await service.create_telephony_number(
            db_session,
            organization_id=other_org.id,
            provider="twilio",
            phone_e164="+919900001234",
            label="Org two line",
            agent_name="Riya",
            language_code="hi-IN",
            provider_number_sid=None,
            notes=None,
            user_id=other_user.id,
        )
    assert caught.value.code == "telephony_number_exists"
