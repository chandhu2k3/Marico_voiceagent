from __future__ import annotations

import json
from pathlib import Path

from app.main import app


def test_openapi_contains_health_contract() -> None:
    spec = app.openapi()

    assert spec["info"]["title"] == "MARICO Sales OS"
    assert spec["info"]["version"] == "0.1.0"
    assert "/api/v1/health/live" in spec["paths"]
    assert "/api/v1/health/ready" in spec["paths"]
    assert "get" in spec["paths"]["/api/v1/health/live"]


def test_committed_contract_matches_application() -> None:
    contract_path = Path(__file__).resolve().parents[2] / "contracts" / "openapi.json"

    assert contract_path.exists(), "Run `python scripts/export_openapi.py` from backend."
    committed = json.loads(contract_path.read_text(encoding="utf-8"))
    assert committed == app.openapi()
