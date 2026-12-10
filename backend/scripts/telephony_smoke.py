"""Local smoke test for the Twilio inbound bridge.

This does not place a PSTN call. It exercises the real webhook -> TwiML ->
media WebSocket -> μ-law -> greeting TTS path against a running backend.

Usage (from the repository root):

    backend\\.venv\\Scripts\\python.exe backend\\scripts\\telephony_smoke.py

For a real number, pass the DID and the public webhook URL. The script can
sign the webhook when the backend has signature validation enabled.
"""

from __future__ import annotations

import argparse
import asyncio
import base64
import hashlib
import hmac
import html
import json
import os
import re
import time
import urllib.parse
import urllib.request
from typing import Any
from uuid import uuid4

import websockets

DEFAULT_BASE = "http://127.0.0.1:8000"
DEFAULT_DID = "+919900001234"
DEFAULT_CALLER = "+919900000777"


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


def post_form(
    url: str,
    params: dict[str, str],
    *,
    auth_token: str | None = None,
) -> str:
    body = urllib.parse.urlencode(params).encode()
    headers = {"Content-Type": "application/x-www-form-urlencoded"}
    if auth_token:
        payload = url + "".join(f"{key}{params[key]}" for key in sorted(params))
        digest = hmac.new(auth_token.encode(), payload.encode(), hashlib.sha1).digest()
        headers["X-Twilio-Signature"] = base64.b64encode(digest).decode()
    request = urllib.request.Request(url, data=body, headers=headers, method="POST")
    with urllib.request.urlopen(request, timeout=30) as response:
        return response.read().decode()


def session_id_from_token(url: str) -> str | None:
    query = urllib.parse.parse_qs(urllib.parse.urlsplit(url).query)
    token = (query.get("token") or [None])[0]
    if not token:
        return None
    payload = token.split(".")[1]
    payload += "=" * (-len(payload) % 4)
    return str(json.loads(base64.urlsafe_b64decode(payload)).get("sub") or "") or None


async def run(args: argparse.Namespace) -> int:
    login = api(
        args.base,
        "/api/v1/auth/login",
        payload={"email": args.email, "password": args.password},
        method="POST",
    )
    token = login["access_token"]

    numbers = api(args.base, "/api/v1/telephony/numbers", token=token)["items"]
    number = next((item for item in numbers if item["phone_e164"] == args.did), None)
    created_number = number is None
    restore_number = False
    if number is None:
        number = api(
            args.base,
            "/api/v1/telephony/numbers",
            token=token,
            method="POST",
            payload={
                "provider": "twilio",
                "phone_e164": args.did,
                "label": "Telephony smoke line",
                "agent_name": "Smoke",
                "language_code": "hi-IN",
            },
        )
        print(f"registered {number['phone_e164']}")
    elif not number["inbound_enabled"] or number["status"] != "active":
        number = api(
            args.base,
            f"/api/v1/telephony/numbers/{number['id']}",
            token=token,
            method="PATCH",
            payload={"inbound_enabled": True, "status": "active"},
        )
        restore_number = True
        print(f"enabled {number['phone_e164']} for the smoke test")

    call_sid = "CA" + uuid4().hex[:24]
    webhook_url = args.webhook_url or f"{args.base}/api/v1/telephony/twilio/voice"
    twiml = post_form(
        webhook_url,
        {"To": args.did, "From": args.caller, "CallSid": call_sid},
        auth_token=args.twilio_auth_token,
    )
    if "<Stream" not in twiml:
        print(f"FAIL: webhook did not return a stream TwiML:\n{twiml}")
        return 2

    match = re.search(r'<Stream url="([^"]+)"', twiml)
    if match is None:
        print(f"FAIL: no stream URL in TwiML:\n{twiml}")
        return 2
    stream_url = html.unescape(match.group(1))
    print(f"twiml stream: {stream_url.split('?')[0]}")

    ws_url = stream_url
    if args.ws_base:
        parts = urllib.parse.urlsplit(stream_url)
        ws_url = urllib.parse.urlunsplit(
            (
                urllib.parse.urlsplit(args.ws_base).scheme,
                urllib.parse.urlsplit(args.ws_base).netloc,
                parts.path,
                parts.query,
                "",
            )
        )
        print(f"rewritten for local backend: {ws_url.split('?')[0]}")

    session_id = session_id_from_token(stream_url)
    stream_sid = "MZ" + uuid4().hex
    frames = 0
    audio_bytes = 0
    started = time.monotonic()
    try:
        async with websockets.connect(ws_url, max_size=None, open_timeout=15) as ws:
            await ws.send(
                json.dumps(
                    {
                        "event": "start",
                        "streamSid": stream_sid,
                        "start": {
                            "streamSid": stream_sid,
                            "callSid": call_sid,
                            "tracks": ["inbound"],
                            "mediaFormat": {
                                "encoding": "audio/x-mulaw",
                                "sampleRate": 8000,
                                "channels": 1,
                            },
                        },
                    }
                )
            )
            deadline = time.monotonic() + args.timeout
            while time.monotonic() < deadline and frames < args.frames:
                remaining = max(0.1, deadline - time.monotonic())
                raw = await asyncio.wait_for(ws.recv(), timeout=remaining)
                message = json.loads(raw)
                if message.get("event") == "media":
                    payload = str((message.get("media") or {}).get("payload") or "")
                    if payload:
                        frames += 1
                        audio_bytes += len(base64.b64decode(payload))
                elif message.get("event") == "clear":
                    print("received clear")
            await ws.send(json.dumps({"event": "stop", "streamSid": stream_sid}))
    except Exception as exc:
        print(f"FAIL: media websocket error: {exc}")
        return 3

    elapsed = time.monotonic() - started
    if frames == 0:
        print("FAIL: no μ-law media frames returned by the agent")
        return 4

    print(f"media received: {frames} frames, {audio_bytes} μ-law bytes, {elapsed:.1f}s wall clock")

    if session_id:
        await asyncio.sleep(2)
        try:
            session = api(args.base, f"/api/v1/voice/sessions/{session_id}", token=token)
            print(
                "session: "
                f"{session['status']} / {session.get('outcome')} / "
                f"channel={session['channel']}"
            )
            if session["status"] != "completed":
                print("FAIL: session did not close after the stream stopped")
                return 5
        except Exception as exc:
            print(f"WARN: could not read the call session: {exc}")

    print("PASS: webhook, signed media token, WebSocket, μ-law bridge and TTS output work")
    if (created_number or restore_number) and not args.keep_number:
        api(
            args.base,
            f"/api/v1/telephony/numbers/{number['id']}",
            token=token,
            method="PATCH",
            payload={"inbound_enabled": False, "status": "disabled"},
        )
        print(f"disabled the smoke DID {args.did}; use --keep-number to leave it active")
    return 0


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base", default=DEFAULT_BASE, help="Backend base URL")
    parser.add_argument("--did", default=DEFAULT_DID, help="Registered Twilio DID")
    parser.add_argument("--caller", default=DEFAULT_CALLER, help="Synthetic caller number")
    parser.add_argument("--webhook-url", default=None, help="Public voice webhook URL")
    parser.add_argument(
        "--twilio-auth-token",
        default=os.environ.get("TWILIO_AUTH_TOKEN"),
        help="Sign the webhook when signature validation is enabled (defaults to TWILIO_AUTH_TOKEN)",
    )
    parser.add_argument(
        "--ws-base",
        default=None,
        help="Rewrite the stream host, e.g. ws://127.0.0.1:8000 for a local-only test",
    )
    parser.add_argument("--frames", type=int, default=50, help="Frames to collect")
    parser.add_argument("--timeout", type=float, default=30.0, help="Seconds to wait")
    parser.add_argument(
        "--keep-number",
        action="store_true",
        help="Leave a DID created by this script active",
    )
    parser.add_argument("--email", default="admin@marico-demo.com")
    parser.add_argument("--password", default="MaricoDemo!2026")
    args = parser.parse_args()
    raise SystemExit(asyncio.run(run(args)))


if __name__ == "__main__":
    main()
