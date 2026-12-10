from __future__ import annotations

from fastapi.testclient import TestClient


def test_metrics_endpoint_exposes_request_counters(client: TestClient) -> None:
    live = client.get("/api/v1/health/live")
    assert live.status_code == 200
    response = client.get("/metrics")
    assert response.status_code == 200
    assert "marico_http_requests_total" in response.text
