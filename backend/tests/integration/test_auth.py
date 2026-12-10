from __future__ import annotations

from datetime import UTC, datetime, timedelta

from fastapi.testclient import TestClient
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.modules.identity.models import Organization, User
from app.modules.identity.security import TokenService
from tests.integration.conftest import ADMIN_EMAIL, TEST_PASSWORD


async def test_login_and_me(
    client: TestClient,
    seeded_admin: tuple[Organization, User],
    db_session: AsyncSession,
) -> None:
    organization, user = seeded_admin

    response = client.post(
        "/api/v1/auth/login",
        json={"email": ADMIN_EMAIL, "password": TEST_PASSWORD},
    )
    assert response.status_code == 200
    body = response.json()
    assert body["token_type"] == "bearer"
    assert body["expires_in"] == 15 * 60
    assert body["refresh_expires_in"] == 7 * 24 * 60 * 60
    assert body["access_token"]
    assert body["refresh_token"]

    me = client.get(
        "/api/v1/auth/me",
        headers={"Authorization": f"Bearer {body['access_token']}"},
    )
    assert me.status_code == 200
    principal = me.json()
    assert principal["user_id"] == str(user.id)
    assert principal["organization_id"] == str(organization.id)
    assert principal["email"] == ADMIN_EMAIL
    assert principal["roles"] == ["admin"]
    assert "users.create" in principal["permissions"]

    assert user.password_hash.startswith("$argon2id$")
    assert TEST_PASSWORD not in user.password_hash


async def test_invalid_credentials_are_generic(
    client: TestClient,
    seeded_admin: tuple[Organization, User],
) -> None:
    response = client.post(
        "/api/v1/auth/login",
        json={"email": ADMIN_EMAIL, "password": "wrong-password"},
    )

    assert response.status_code == 401
    assert response.json()["error"]["code"] == "invalid_credentials"


async def test_refresh_rotation_rejects_old_token(
    client: TestClient,
    seeded_admin: tuple[Organization, User],
) -> None:
    login_response = client.post(
        "/api/v1/auth/login",
        json={"email": ADMIN_EMAIL, "password": TEST_PASSWORD},
    )
    assert login_response.status_code == 200
    old_refresh = login_response.json()["refresh_token"]

    refresh_response = client.post(
        "/api/v1/auth/refresh",
        json={"refresh_token": old_refresh},
    )
    assert refresh_response.status_code == 200
    new_tokens = refresh_response.json()
    assert new_tokens["refresh_token"] != old_refresh

    reused = client.post(
        "/api/v1/auth/refresh",
        json={"refresh_token": old_refresh},
    )
    assert reused.status_code == 401
    assert reused.json()["error"]["code"] == "invalid_refresh_token"

    me = client.get(
        "/api/v1/auth/me",
        headers={"Authorization": f"Bearer {new_tokens['access_token']}"},
    )
    assert me.status_code == 200


async def test_logout_revokes_refresh_token(
    client: TestClient,
    seeded_admin: tuple[Organization, User],
) -> None:
    login_response = client.post(
        "/api/v1/auth/login",
        json={"email": ADMIN_EMAIL, "password": TEST_PASSWORD},
    )
    refresh_token = login_response.json()["refresh_token"]

    logout = client.post(
        "/api/v1/auth/logout",
        json={"refresh_token": refresh_token},
    )
    assert logout.status_code == 200
    assert logout.json()["status"] == "ok"

    refresh = client.post(
        "/api/v1/auth/refresh",
        json={"refresh_token": refresh_token},
    )
    assert refresh.status_code == 401


async def test_expired_access_token_is_rejected(
    client: TestClient,
    app_settings: Settings,
    seeded_admin: tuple[Organization, User],
) -> None:
    organization, user = seeded_admin
    token_service = TokenService(app_settings)
    expired_token, _ = token_service.create_access_token(
        user_id=user.id,
        organization_id=organization.id,
        now=datetime.now(UTC) - timedelta(minutes=30),
    )

    response = client.get(
        "/api/v1/auth/me",
        headers={"Authorization": f"Bearer {expired_token}"},
    )

    assert response.status_code == 401
    assert response.json()["error"]["code"] == "invalid_access_token"


async def test_authenticated_endpoint_requires_bearer_token(
    client: TestClient,
    seeded_admin: tuple[Organization, User],
) -> None:
    response = client.get("/api/v1/auth/me")
    assert response.status_code == 401
    assert response.json()["error"]["code"] == "authentication_required"
