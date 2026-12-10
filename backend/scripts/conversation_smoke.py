"""Text-driven conversation smoke test for the live voice agent.

It uses the same WebSocket, prompt, tools and LLM as the browser voice session,
but sends typed turns instead of audio. Useful when the microphone is noisy or
when validating the language/identity/product flow.

Usage:
    backend\\.venv\\Scripts\\python.exe backend\\scripts\\conversation_smoke.py
"""

from __future__ import annotations

import argparse
import asyncio
import json
import urllib.parse
import urllib.request
from typing import Any

import websockets

DEFAULT_BASE = "http://127.0.0.1:8000"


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


async def next_assistant(ws: Any, *, timeout: float = 45.0) -> dict[str, Any]:
    deadline = asyncio.get_running_loop().time() + timeout
    tools: list[str] = []
    while True:
        remaining = deadline - asyncio.get_running_loop().time()
        if remaining <= 0:
            raise TimeoutError("No assistant transcript before timeout")
        message = json.loads(await asyncio.wait_for(ws.recv(), timeout=remaining))
        if message.get("type") == "tool":
            tools.append(str(message.get("name")))
        if message.get("type") == "transcript" and message.get("role") == "assistant":
            message["tools"] = tools
            return message


async def run(args: argparse.Namespace) -> int:
    login = api(
        args.base,
        "/api/v1/auth/login",
        payload={"email": args.email, "password": args.password},
        method="POST",
    )
    token = login["access_token"]
    retailers = api(args.base, "/api/v1/sales/retailers?limit=300", token=token)["items"]
    retailer = next(item for item in retailers if item["code"] == args.retailer)
    session = api(
        args.base,
        "/api/v1/voice/sessions",
        token=token,
        method="POST",
        payload={"retailer_id": retailer["id"]},
    )
    ticket = api(
        args.base,
        f"/api/v1/voice/sessions/{session['session_id']}/ticket",
        token=token,
        method="POST",
    )["ticket"]
    ws_base = args.base.replace("http", "ws")
    url = (
        f"{ws_base}/api/v1/voice/sessions/{session['session_id']}/stream"
        f"?ticket={urllib.parse.quote(ticket)}"
    )
    async with websockets.connect(url, max_size=None) as ws:
        greeting = await next_assistant(ws)
        print("AGENT:", greeting["text"])
        turns = [
            "Hindi",
            f"Haan, {retailer['name']}",
            "Parachute 500 ml ke 12 pack chahiye",
        ]
        for turn in turns:
            await ws.send(json.dumps({"type": "text", "text": turn}))
            reply = await next_assistant(ws)
            tools = f" [tools: {', '.join(reply['tools'])}]" if reply["tools"] else ""
            print(f"USER:  {turn}")
            print(f"AGENT: {reply['text']}{tools}")
        await ws.send(json.dumps({"type": "end"}))
    return 0


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base", default=DEFAULT_BASE)
    parser.add_argument("--retailer", default="R002")
    parser.add_argument("--email", default="admin@marico-demo.com")
    parser.add_argument("--password", default="MaricoDemo!2026")
    args = parser.parse_args()
    raise SystemExit(asyncio.run(run(args)))


if __name__ == "__main__":
    main()
