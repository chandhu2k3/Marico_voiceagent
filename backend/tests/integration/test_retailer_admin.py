from __future__ import annotations

from fastapi.testclient import TestClient
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.identity.models import Organization, User
from tests.integration.conftest import login


def _retailer_payload(**overrides: object) -> dict[str, object]:
    payload: dict[str, object] = {
        "name": "Sharma Traders",
        "city": "Jaipur",
        "state": "Rajasthan",
        "language_code": "hi-IN",
        "outlet_type": "Kirana",
        "segment": "Small",
        "distributor_code": None,
        "phone_e164": "+919900000001",
        "estimated_monthly_sales_inr": 45000,
    }
    payload.update(overrides)
    return payload


async def test_create_retailer_link_inbound_and_audit(
    client: TestClient,
    seeded_admin: tuple[Organization, User],
    db_session: AsyncSession,
) -> None:
    del db_session
    headers = login(client)

    created = client.post("/api/v1/sales/retailers", json=_retailer_payload(), headers=headers)
    assert created.status_code == 201, created.text
    retailer = created.json()
    assert retailer["code"] == "R001"
    assert retailer["verification_status"] == "verified"
    assert retailer["language_label"] == "Hindi"

    matched = client.post(
        "/api/v1/sales/inbound/resolve",
        json={"phone_e164": "+91 99000 00001", "spoken_name": "Sharma Traders"},
        headers=headers,
    )
    assert matched.status_code == 200, matched.text
    body = matched.json()
    assert body["matched"] is True
    assert body["created"] is False
    assert body["method"] == "ani_contact"
    assert body["retailer"]["id"] == retailer["id"]
    assert body["phone_masked"] == "+91****0001"

    updated = client.patch(
        f"/api/v1/sales/retailers/{retailer['id']}",
        json={"name": "Sharma Kirana", "language_code": "gu-IN", "segment": "Medium"},
        headers=headers,
    )
    assert updated.status_code == 200, updated.text
    assert updated.json()["name"] == "Sharma Kirana"
    assert updated.json()["language_label"] == "Gujarati"

    events = client.get("/api/v1/audit/events?limit=20", headers=headers)
    assert events.status_code == 200
    actions = {event["action"] for event in events.json()}
    assert {"retailer.created", "retailer.inbound_matched", "retailer.updated"} <= actions


async def test_unknown_inbound_requires_duplicate_review_then_creates_provisional(
    client: TestClient,
    seeded_admin: tuple[Organization, User],
    db_session: AsyncSession,
) -> None:
    del db_session
    headers = login(client)

    existing = client.post(
        "/api/v1/sales/retailers",
        json=_retailer_payload(name="Modern Kirana Store", phone_e164=None),
        headers=headers,
    )
    assert existing.status_code == 201, existing.text

    review = client.post(
        "/api/v1/sales/inbound/resolve",
        json={
            "phone_e164": "+919900000002",
            "spoken_name": "Modern Kirana",
            "city": "Lucknow",
            "state": "Uttar Pradesh",
            "language_code": "hi-IN",
            "create_if_missing": True,
        },
        headers=headers,
    )
    assert review.status_code == 200, review.text
    review_body = review.json()
    assert review_body["matched"] is False
    assert review_body["created"] is False
    assert review_body["needs_confirmation"] is True
    assert review_body["candidates"][0]["name"] == "Modern Kirana Store"

    forced = client.post(
        "/api/v1/sales/inbound/resolve",
        json={
            "phone_e164": "+919900000002",
            "spoken_name": "Modern Kirana Store",
            "city": "Lucknow",
            "state": "Uttar Pradesh",
            "language_code": "hi-IN",
            "create_if_missing": True,
            "force_create": True,
        },
        headers=headers,
    )
    assert forced.status_code == 200, forced.text
    forced_body = forced.json()
    assert forced_body["created"] is True
    assert forced_body["retailer"]["verification_status"] == "provisional"
    assert forced_body["retailer"]["segment"] == "Unverified"

    again = client.post(
        "/api/v1/sales/inbound/resolve",
        json={"phone_e164": "+919900000002"},
        headers=headers,
    )
    assert again.status_code == 200, again.text
    assert again.json()["matched"] is True
    assert again.json()["created"] is False


async def test_phone_cannot_be_linked_to_two_retailers(
    client: TestClient,
    seeded_admin: tuple[Organization, User],
    db_session: AsyncSession,
) -> None:
    del db_session
    headers = login(client)

    first = client.post("/api/v1/sales/retailers", json=_retailer_payload(), headers=headers)
    assert first.status_code == 201, first.text

    second = client.post(
        "/api/v1/sales/retailers",
        json=_retailer_payload(name="Second Store"),
        headers=headers,
    )
    assert second.status_code == 409, second.text
    assert second.json()["error"]["code"] == "phone_already_linked"
