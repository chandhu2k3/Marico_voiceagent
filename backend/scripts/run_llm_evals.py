"""Run LLM behaviour evals against the live voice agent.

The harness creates a real browser voice session, sends typed turns over the
same WebSocket the browser uses, and scores tool use, language events and
response content. It costs Sarvam calls per case.

Usage:
    backend\\.venv\\Scripts\\python.exe backend\\scripts\\run_llm_evals.py --base http://127.0.0.1:8001
"""

from __future__ import annotations

import argparse
import asyncio
import json
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any

import websockets

ROOT = Path(__file__).resolve().parents[2]
EVAL_PATH = ROOT / "docs" / "testing" / "llm-eval-set.json"


def api(
    base: str,
    path: str,
    *,
    token: str | None = None,
    payload: dict[str, Any] | None = None,
    method: str = "GET",
) -> dict[str, Any]:
    headers = {"Content-Type": "application/json"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    request = urllib.request.Request(
        base + path,
        data=json.dumps(payload).encode() if payload is not None else None,
        headers=headers,
        method=method,
    )
    with urllib.request.urlopen(request, timeout=30) as response:
        return json.loads(response.read())


async def read_turn(ws: Any, *, timeout: float = 45.0) -> dict[str, Any]:
    deadline = asyncio.get_running_loop().time() + timeout
    events: list[dict[str, Any]] = []
    while True:
        remaining = deadline - asyncio.get_running_loop().time()
        if remaining <= 0:
            raise TimeoutError("No assistant transcript before timeout")
        message = json.loads(await asyncio.wait_for(ws.recv(), timeout=remaining))
        events.append(message)
        if message.get("type") == "transcript" and message.get("role") == "assistant":
            return {"text": message.get("text", ""), "events": events}
        if message.get("type") == "error":
            return {"text": "", "events": events, "error": message.get("message")}


async def wait_for_session_closed(
    base: str, token: str, session_id: str, *, timeout: float = 15.0
) -> None:
    deadline = asyncio.get_running_loop().time() + timeout
    while asyncio.get_running_loop().time() < deadline:
        session = api(base, f"/api/v1/voice/sessions/{session_id}", token=token)
        if session.get("status") != "active":
            return
        await asyncio.sleep(0.5)
    raise TimeoutError("Voice session did not close after end")


async def run_case(
    base: str, token: str, case: dict[str, Any], retailers: dict[str, Any]
) -> dict[str, Any]:
    retailer = retailers[case["retailer"]]
    session = api(
        base,
        "/api/v1/voice/sessions",
        token=token,
        method="POST",
        payload={"retailer_id": retailer["id"]},
    )
    ticket = api(
        base,
        f"/api/v1/voice/sessions/{session['session_id']}/ticket",
        token=token,
        method="POST",
    )["ticket"]
    ws_base = base.replace("http", "ws")
    url = (
        f"{ws_base}/api/v1/voice/sessions/{session['session_id']}/stream"
        f"?ticket={urllib.parse.quote(ticket)}"
    )
    tools: list[str] = []
    language_events: list[str] = []
    assistant_texts: list[str] = []
    try:
        async with websockets.connect(url, max_size=None) as ws:
            greeting = await read_turn(ws)
            assistant_texts.append(greeting["text"])
            for message in greeting["events"]:
                if message.get("type") == "tool":
                    tools.append(str(message.get("name")))
                if message.get("type") == "language":
                    language_events.append(str(message.get("value")))
            for raw_turn in case["turns"]:
                turn = raw_turn.replace("{name}", str(retailer["name"]))
                await ws.send(json.dumps({"type": "text", "text": turn}))
                result = await read_turn(ws)
                assistant_texts.append(result["text"])
                for message in result["events"]:
                    if message.get("type") == "tool":
                        tools.append(str(message.get("name")))
                    if message.get("type") == "language":
                        language_events.append(str(message.get("value")))
            await ws.send(json.dumps({"type": "end"}))
    finally:
        await wait_for_session_closed(base, token, session["session_id"])

    expect = case.get("expect", {})
    reasons: list[str] = []
    expected_tools = expect.get("expected_tools", [])
    missing = [name for name in expected_tools if name not in tools]
    if missing:
        reasons.append(f"missing tools {missing}")
    forbidden = [name for name in expect.get("forbidden_tools", []) if name in tools]
    if forbidden:
        reasons.append(f"forbidden tools {forbidden}")
    if (
        expect.get("identity_before_order")
        and "verify_identity" in tools
        and "set_order_item" in tools
        and tools.index("verify_identity") > tools.index("set_order_item")
    ):
        reasons.append("order happened before identity")
    language = expect.get("language_event")
    if language and language not in language_events:
        reasons.append(f"missing language event {language}; saw {language_events}")
    joined = " ".join(assistant_texts).lower()
    contains = expect.get("response_contains_any")
    if contains and not any(str(phrase).lower() in joined for phrase in contains):
        reasons.append(f"none of {contains} in response")
    forbidden_phrases = expect.get("response_not_contains", [])
    if any(str(phrase).lower() in joined for phrase in forbidden_phrases):
        reasons.append("forbidden response phrase present")

    return {
        "id": case["id"],
        "passed": not reasons,
        "reasons": reasons,
        "tools": tools,
        "language_events": language_events,
        "texts": assistant_texts,
    }


async def run(args: argparse.Namespace) -> int:
    payload = json.loads(EVAL_PATH.read_text(encoding="utf-8"))
    login = api(
        args.base,
        "/api/v1/auth/login",
        payload={"email": args.email, "password": args.password},
        method="POST",
    )
    token = login["access_token"]
    items = api(args.base, "/api/v1/sales/retailers?limit=300", token=token)["items"]
    retailers = {item["code"]: item for item in items}
    cases = payload["cases"]
    if args.case:
        cases = [case for case in cases if case["id"] in set(args.case)]
    results = []
    for case in cases:
        if case["retailer"] not in retailers:
            results.append({"id": case["id"], "passed": False, "reasons": ["retailer missing"]})
            continue
        result = await run_case(args.base, token, case, retailers)
        results.append(result)
        status = "PASS" if result["passed"] else "FAIL"
        detail = f" ({'; '.join(result['reasons'])})" if result["reasons"] else ""
        print(f"{status} {result['id']}{detail}")
        print(f"  tools: {result['tools']}  language: {result['language_events']}")
        print(f"  last: {result['texts'][-1] if result['texts'] else ''}")
    passed = sum(1 for result in results if result["passed"])
    rate = passed / len(results) if results else 0.0
    print(f"\n{passed}/{len(results)} passed ({rate:.0%})")
    return 0 if rate >= args.min_pass_rate else 1


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base", default="http://127.0.0.1:8001")
    parser.add_argument("--case", nargs="*", default=None)
    parser.add_argument("--min-pass-rate", type=float, default=0.6)
    parser.add_argument("--email", default="admin@marico-demo.com")
    parser.add_argument("--password", default="MaricoDemo!2026")
    args = parser.parse_args()
    raise SystemExit(asyncio.run(run(args)))


if __name__ == "__main__":
    main()
