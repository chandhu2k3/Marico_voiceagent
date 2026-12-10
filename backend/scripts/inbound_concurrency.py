"""Exercise inbound admission and concurrency without a carrier call.

Each synthetic call posts a real Twilio voice webhook with a unique CallSid and
caller. The webhook creates a call session and returns TwiML; the script does
not open the media stream, so no TTS or STT is spent. Use a test database for a
100-call run.

Usage:
    backend\\.venv\\Scripts\\python.exe backend\\scripts\\inbound_concurrency.py --calls 10
    backend\\.venv\\Scripts\\python.exe backend\\scripts\\inbound_concurrency.py --calls 100 --cleanup
"""

from __future__ import annotations

import argparse
import asyncio
import json
import sys
import urllib.parse
import urllib.request
from uuid import uuid4

sys.path.insert(0, "backend")

from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import async_sessionmaker

from app.core.config import get_settings
from app.core.db import create_engine
from app.modules.sales.models import CallSession

DEFAULT_BASE = "http://127.0.0.1:8000"
DEFAULT_DID = "+919900001234"


def api(
    base: str,
    path: str,
    *,
    token: str | None = None,
    payload: dict | None = None,
    method: str = "GET",
) -> dict:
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


def post_webhook(base: str, *, did: str, caller: str, call_sid: str) -> str:
    params = urllib.parse.urlencode({"To": did, "From": caller, "CallSid": call_sid})
    request = urllib.request.Request(
        base + "/api/v1/telephony/twilio/voice",
        data=params.encode(),
        headers={"Content-Type": "application/x-www-form-urlencoded"},
        method="POST",
    )
    with urllib.request.urlopen(request, timeout=30) as response:
        return response.read().decode()


async def summary() -> dict[str, int]:
    settings = get_settings()
    engine = create_engine(settings)
    factory = async_sessionmaker(engine, expire_on_commit=False)
    try:
        async with factory() as session:
            active = await session.scalar(
                select(func.count(CallSession.id)).where(CallSession.status == "active")
            )
            outbound = await session.scalar(
                select(func.count(CallSession.id)).where(
                    CallSession.status == "active",
                    CallSession.direction == "outbound",
                )
            )
            unassigned = await session.scalar(
                select(func.count(CallSession.id)).where(
                    CallSession.status == "active",
                    CallSession.agent_id.is_(None),
                )
            )
            return {
                "active": int(active or 0),
                "outbound": int(outbound or 0),
                "inbound": int((active or 0) - (outbound or 0)),
                "unassigned": int(unassigned or 0),
            }
    finally:
        await engine.dispose()


async def cleanup(prefix: str) -> int:
    settings = get_settings()
    engine = create_engine(settings)
    factory = async_sessionmaker(engine, expire_on_commit=False)
    try:
        async with factory() as session:
            result = await session.execute(
                update(CallSession)
                .where(CallSession.provider_call_sid.like(f"{prefix}%"))
                .where(CallSession.status == "active")
                .values(status="completed", outcome="load_test_cleanup")
            )
            await session.commit()
            return int(result.rowcount or 0)
    finally:
        await engine.dispose()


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
    if number is None:
        number = api(
            args.base,
            "/api/v1/telephony/numbers",
            token=token,
            method="POST",
            payload={
                "provider": "twilio",
                "phone_e164": args.did,
                "label": "Concurrency test line",
                "agent_name": "Riya",
                "language_code": "hi-IN",
            },
        )
    elif not number["inbound_enabled"] or number["status"] != "active":
        api(
            args.base,
            f"/api/v1/telephony/numbers/{number['id']}",
            token=token,
            method="PATCH",
            payload={"inbound_enabled": True, "status": "active"},
        )

    prefix = f"CA_LOAD_{uuid4().hex[:10]}_"
    accepted = 0
    rejected = 0
    for index in range(args.calls):
        caller = f"+919900{index:06d}"
        twiml = post_webhook(
            args.base,
            did=args.did,
            caller=caller,
            call_sid=f"{prefix}{index}",
        )
        if "<Connect><Stream" in twiml:
            accepted += 1
        else:
            rejected += 1

    counts = await summary()
    print(f"calls={args.calls} accepted={accepted} rejected={rejected}")
    print(
        f"active={counts['active']} inbound={counts['inbound']} outbound={counts['outbound']} unassigned={counts['unassigned']}"
    )
    if rejected:
        print("Rejected calls show the busy/capacity path instead of opening a runner.")
    if args.cleanup:
        cleaned = await cleanup(prefix)
        print(f"cleaned={cleaned} test sessions")
    else:
        print(f"left active sessions with CallSid prefix {prefix}")
    return 0


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base", default=DEFAULT_BASE)
    parser.add_argument("--did", default=DEFAULT_DID)
    parser.add_argument("--calls", type=int, default=10)
    parser.add_argument("--cleanup", action="store_true")
    parser.add_argument("--email", default="admin@marico-demo.com")
    parser.add_argument("--password", default="MaricoDemo!2026")
    args = parser.parse_args()
    raise SystemExit(asyncio.run(run(args)))


if __name__ == "__main__":
    main()
