from __future__ import annotations

from fastapi.testclient import TestClient
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.identity.bootstrap import bootstrap_organization
from app.modules.identity.models import Organization, User
from app.modules.sales import service as sales_service
from tests.integration.conftest import TEST_PASSWORD, login

USER_PASSWORD = "OperatorPassphrase!2026"


async def _create_operator(
    client: TestClient,
    headers: dict[str, str],
    email: str,
    key: str,
) -> dict[str, object]:
    response = client.post(
        "/api/v1/admin/users",
        json={
            "email": email,
            "full_name": "Sales Operator",
            "password": USER_PASSWORD,
            "role_codes": ["sales_operator"],
        },
        headers={**headers, "Idempotency-Key": key},
    )
    assert response.status_code == 201, response.text
    return response.json()


async def test_rbac_and_tenant_isolation(
    client: TestClient,
    db_session: AsyncSession,
    seeded_admin: tuple[Organization, User],
) -> None:
    org_a, admin_a = seeded_admin
    org_b, admin_b = await bootstrap_organization(
        db_session,
        organization_name="MARICO Test Org B",
        organization_slug="marico-test-b",
        admin_email="admin-b@marico-demo.com",
        admin_password=TEST_PASSWORD,
        admin_full_name="Admin B",
    )
    await db_session.commit()

    headers_a = login(client)
    created = await _create_operator(
        client,
        headers_a,
        "operator-a@marico-demo.com",
        "operator-a-create",
    )
    assert created["roles"] == ["sales_operator"]

    operator_headers = login(client, "operator-a@marico-demo.com", USER_PASSWORD)
    forbidden_users = client.get("/api/v1/admin/users", headers=operator_headers)
    assert forbidden_users.status_code == 403
    assert forbidden_users.json()["error"]["code"] == "permission_denied"

    forbidden_audit = client.get("/api/v1/audit/events", headers=operator_headers)
    assert forbidden_audit.status_code == 403

    users_a = client.get("/api/v1/admin/users", headers=headers_a)
    assert users_a.status_code == 200
    ids_a = {item["id"] for item in users_a.json()}
    assert str(admin_a.id) in ids_a
    assert str(admin_b.id) not in ids_a
    assert all(item["organization_id"] == str(org_a.id) for item in users_a.json())

    headers_b = login(client, "admin-b@marico-demo.com", TEST_PASSWORD)
    users_b = client.get("/api/v1/admin/users", headers=headers_b)
    assert users_b.status_code == 200
    ids_b = {item["id"] for item in users_b.json()}
    assert str(admin_b.id) in ids_b
    assert str(admin_a.id) not in ids_b
    assert all(item["organization_id"] == str(org_b.id) for item in users_b.json())

    cross_tenant = client.get(f"/api/v1/admin/users/{admin_b.id}", headers=headers_a)
    assert cross_tenant.status_code == 404
    assert cross_tenant.json()["error"]["code"] == "user_not_found"


async def test_idempotency_is_organization_scoped(
    client: TestClient,
    db_session: AsyncSession,
    seeded_admin: tuple[Organization, User],
) -> None:
    await bootstrap_organization(
        db_session,
        organization_name="MARICO Test Org B",
        organization_slug="marico-test-b",
        admin_email="admin-b@marico-demo.com",
        admin_password=TEST_PASSWORD,
        admin_full_name="Admin B",
    )
    await db_session.commit()

    headers_a = login(client)
    headers_b = login(client, "admin-b@marico-demo.com", TEST_PASSWORD)
    shared_key = "shared-idempotency-key"

    response_a = client.post(
        "/api/v1/admin/users",
        json={
            "email": "shared-a@marico-demo.com",
            "full_name": "Shared A",
            "password": USER_PASSWORD,
            "role_codes": ["sales_operator"],
        },
        headers={**headers_a, "Idempotency-Key": shared_key},
    )
    response_b = client.post(
        "/api/v1/admin/users",
        json={
            "email": "shared-b@marico-demo.com",
            "full_name": "Shared B",
            "password": USER_PASSWORD,
            "role_codes": ["sales_operator"],
        },
        headers={**headers_b, "Idempotency-Key": shared_key},
    )

    assert response_a.status_code == 201, response_a.text
    assert response_b.status_code == 201, response_b.text
    assert response_a.json()["organization_id"] != response_b.json()["organization_id"]


async def test_client_cannot_supply_organization_id(
    client: TestClient,
    seeded_admin: tuple[Organization, User],
) -> None:
    headers = login(client)
    response = client.post(
        "/api/v1/admin/users",
        json={
            "organization_id": "00000000-0000-0000-0000-000000000000",
            "email": "forbidden-org@marico-demo.com",
            "full_name": "Forbidden Org",
            "password": USER_PASSWORD,
            "role_codes": ["sales_operator"],
        },
        headers={**headers, "Idempotency-Key": "forbidden-org-key"},
    )

    assert response.status_code == 422


async def test_sales_records_are_tenant_scoped_and_write_requires_rbac(
    client: TestClient,
    db_session: AsyncSession,
    seeded_admin: tuple[Organization, User],
) -> None:
    org_a, _ = seeded_admin
    org_b, admin_b = await bootstrap_organization(
        db_session,
        organization_name="MARICO Test Org B",
        organization_slug="marico-test-b",
        admin_email="admin-b@marico-demo.com",
        admin_password=TEST_PASSWORD,
        admin_full_name="Admin B",
    )
    await db_session.commit()

    retailer_b = await sales_service.create_retailer(
        db_session,
        organization_id=org_b.id,
        name="Tenant B Kirana",
        city="Surat",
        state="Gujarat",
        language_code="gu-IN",
        outlet_type="Kirana",
        segment="Small",
        distributor_code=None,
        phone_e164=None,
        estimated_monthly_sales_inr=25000,
        verification_status="verified",
        actor_user_id=admin_b.id,
    )
    await db_session.commit()

    headers_a = login(client)
    cross_tenant = client.get(f"/api/v1/sales/retailers/{retailer_b.id}", headers=headers_a)
    assert cross_tenant.status_code == 404
    assert cross_tenant.json()["error"]["code"] == "retailer_not_found"

    headers_b = login(client, "admin-b@marico-demo.com", TEST_PASSWORD)
    own = client.get(f"/api/v1/sales/retailers/{retailer_b.id}", headers=headers_b)
    assert own.status_code == 200
    assert own.json()["id"] == str(retailer_b.id)

    await _create_operator(
        client,
        headers_a,
        "operator-tenant-a@marico-demo.com",
        "operator-tenant-a-create",
    )
    operator_headers = login(client, "operator-tenant-a@marico-demo.com", USER_PASSWORD)
    forbidden_write = client.post(
        "/api/v1/sales/retailers",
        json={
            "name": "Operator Created Store",
            "city": "Jaipur",
            "state": "Rajasthan",
            "language_code": "hi-IN",
            "outlet_type": "Kirana",
            "segment": "Small",
            "distributor_code": None,
            "phone_e164": None,
            "estimated_monthly_sales_inr": 20000,
        },
        headers=operator_headers,
    )
    assert forbidden_write.status_code == 403
    assert forbidden_write.json()["error"]["code"] == "permission_denied"
    assert str(org_a.id) != str(org_b.id)
