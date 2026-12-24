from __future__ import annotations

from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient

from app.core.readiness import (
    CheckResult,
    ReadinessChecker,
    ReadinessReport,
    get_readiness_checker,
)
from app.main import app


class FakeReadinessChecker:
    def __init__(self, report: ReadinessReport) -> None:
        self._report = report

    async def check(self) -> ReadinessReport:
        return self._report


@pytest.fixture
def client() -> Iterator[TestClient]:
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()


def ready_report() -> ReadinessReport:
    return ReadinessReport(
        status="ready",
        checks={
            "database": CheckResult(status="ok", latency_ms=1.2),
            "redis": CheckResult(status="ok", latency_ms=0.4),
        },
    )


def test_liveness_reports_safe_defaults(client: TestClient) -> None:
    response = client.get("/api/v1/health/live")

    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ok"
    assert body["service"] == "MARICO Sales OS"
    assert body["environment"] == "development"
    assert body["mode"]["allow_real_calls"] is False
    assert body["mode"]["synthetic_dataset_lock"] is True
    assert body["mode"]["call_recording_enabled"] is False
    assert body["mode"]["telephony_adapter"] == "mock"
    assert body["mode"]["oms_adapter"] == "simulated"
    assert response.headers["x-request-id"]


def test_request_id_is_preserved(client: TestClient) -> None:
    response = client.get(
        "/api/v1/health/live",
        headers={"X-Request-ID": "test-request-123"},
    )

    assert response.status_code == 200
    assert response.headers["x-request-id"] == "test-request-123"


def test_readiness_ok(client: TestClient) -> None:
    app.dependency_overrides[get_readiness_checker] = lambda: FakeReadinessChecker(ready_report())

    response = client.get("/api/v1/health/ready")

    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ready"
    assert body["checks"]["database"]["status"] == "ok"
    assert body["checks"]["redis"]["status"] == "ok"
    assert body["checked_at"]


def test_readiness_reports_dependency_failure(client: TestClient) -> None:
    report = ReadinessReport(
        status="not_ready",
        checks={
            "database": CheckResult(status="ok", latency_ms=1.0),
            "redis": CheckResult(
                status="error",
                latency_ms=0.2,
                detail="ConnectionError",
            ),
        },
    )
    app.dependency_overrides[get_readiness_checker] = lambda: FakeReadinessChecker(report)

    response = client.get("/api/v1/health/ready")

    assert response.status_code == 503
    body = response.json()
    assert body["status"] == "not_ready"
    assert body["checks"]["redis"]["status"] == "error"
    assert body["checks"]["redis"]["detail"] == "ConnectionError"


async def test_disabled_redis_is_reported_ready_and_explicit() -> None:
    checker = ReadinessChecker(engine=None, redis=None)  # type: ignore[arg-type]

    result = await checker._check_redis()

    assert result.status == "ok"
    assert result.detail == "disabled"


def test_cors_preflight_allows_frontend_origin(client: TestClient) -> None:
    response = client.options(
        "/api/v1/health/live",
        headers={
            "Origin": "http://localhost:3000",
            "Access-Control-Request-Method": "GET",
        },
    )

    assert response.status_code == 200
    assert response.headers["access-control-allow-origin"] == "http://localhost:3000"


def test_unknown_route_uses_error_envelope(client: TestClient) -> None:
    response = client.get("/api/v1/does-not-exist")

    assert response.status_code == 404
    body = response.json()
    assert body["error"]["code"] == "http_404"
    assert body["error"]["request_id"]


def test_root_reports_service_metadata(client: TestClient) -> None:
    response = client.get("/")

    assert response.status_code == 200
    body = response.json()
    assert body["service"] == "MARICO Sales OS"
    assert body["docs_url"] == "/docs"
    assert body["health_live_url"] == "/api/v1/health/live"
