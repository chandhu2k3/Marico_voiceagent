from __future__ import annotations

from typing import Any

import httpx2

TWILIO_API_BASE = "https://api.twilio.com/2010-04-01"


class TwilioCallError(RuntimeError):
    def __init__(self, *, status_code: int, code: str, message: str) -> None:
        super().__init__(message)
        self.status_code = status_code
        self.code = code
        self.message = message


async def place_call(
    *,
    account_sid: str,
    auth_token: str,
    from_number: str,
    to_number: str,
    answer_url: str,
    status_callback: str,
) -> str:
    url = f"{TWILIO_API_BASE}/Accounts/{account_sid}/Calls.json"
    payload = {
        "From": from_number,
        "To": to_number,
        "Url": answer_url,
        "Method": "POST",
        "StatusCallback": status_callback,
        "StatusCallbackMethod": "POST",
        "StatusCallbackEvent": ["initiated", "ringing", "answered", "completed"],
        "Record": "false",
    }
    try:
        async with httpx2.AsyncClient(timeout=20.0) as client:
            response = await client.post(
                url,
                data=payload,
                auth=(account_sid, auth_token),
            )
    except httpx2.HTTPError as exc:
        raise TwilioCallError(
            status_code=503,
            code="twilio_unreachable",
            message=f"Twilio could not be reached: {exc}",
        ) from exc

    if response.status_code >= 400:
        body: dict[str, Any]
        try:
            body = response.json()
        except ValueError:
            body = {}
        raise TwilioCallError(
            status_code=response.status_code,
            code=str(body.get("code") or "twilio_error"),
            message=str(body.get("message") or "Twilio rejected the call request."),
        )
    body = response.json()
    sid = str(body.get("sid") or "")
    if not sid:
        raise TwilioCallError(
            status_code=502,
            code="twilio_missing_sid",
            message="Twilio returned no call SID.",
        )
    return sid
