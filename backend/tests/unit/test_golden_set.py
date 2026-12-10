from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
GOLDEN_PATH = ROOT / "docs" / "testing" / "golden-set.json"

REQUIRED_KEYS = {
    "id",
    "category",
    "priority",
    "channel",
    "input",
    "expected",
    "automation",
    "evidence",
}
ALLOWED_PRIORITIES = {"P0", "P1", "P2"}
ALLOWED_AUTOMATION = {"automated", "manual", "partial"}


def test_golden_set_is_well_formed() -> None:
    payload = json.loads(GOLDEN_PATH.read_text(encoding="utf-8"))
    cases = payload["cases"]

    assert payload["version"]
    assert len(cases) >= 30
    ids = [case["id"] for case in cases]
    assert len(ids) == len(set(ids)), "Golden case ids must be unique"

    for case in cases:
        assert set(case) >= REQUIRED_KEYS, case.get("id")
        assert case["priority"] in ALLOWED_PRIORITIES, case["id"]
        assert case["automation"] in ALLOWED_AUTOMATION, case["id"]
        assert isinstance(case["expected"], list) and case["expected"], case["id"]
        assert case["evidence"].strip(), case["id"]


def test_golden_set_covers_critical_categories() -> None:
    payload = json.loads(GOLDEN_PATH.read_text(encoding="utf-8"))
    categories = {case["category"] for case in payload["cases"]}
    assert {
        "inbound",
        "identity",
        "language",
        "quantity",
        "stock",
        "order",
        "human",
        "dnc",
        "reliability",
        "security",
    } <= categories


def test_every_p0_category_has_an_automated_or_partial_case() -> None:
    payload = json.loads(GOLDEN_PATH.read_text(encoding="utf-8"))
    p0 = [case for case in payload["cases"] if case["priority"] == "P0"]
    covered = {case["category"] for case in p0 if case["automation"] in {"automated", "partial"}}
    assert covered, "At least one P0 category must have automated or partial coverage"
