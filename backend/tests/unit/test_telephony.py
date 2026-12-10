from __future__ import annotations

import base64
import math
import struct
from uuid import uuid4

from app.core.config import Settings
from app.modules.telephony.media import TwilioMediaAdapter
from app.modules.telephony.security import (
    InvalidTelephonyTokenError,
    create_media_token,
    decode_media_token,
    twilio_signature_is_valid,
)


def _pcm_tone(sample_rate: int, milliseconds: int = 20) -> bytes:
    count = int(sample_rate * milliseconds / 1000)
    return b"".join(
        struct.pack("<h", int(12000 * math.sin(2 * math.pi * 440 * index / sample_rate)))
        for index in range(count)
    )


def test_twilio_ulaw_round_trip_produces_16k_pcm() -> None:
    adapter = TwilioMediaAdapter(None)  # type: ignore[arg-type]
    pcm8 = _pcm_tone(16000)
    ulaw = adapter._to_ulaw(pcm8)
    assert ulaw
    payload = base64.b64encode(ulaw).decode("ascii")
    pcm16 = adapter._to_pcm16(payload)
    assert len(pcm16) >= len(pcm8) - 8


def test_media_token_is_scoped_and_rejects_tampering() -> None:
    settings = Settings(_env_file=None, secret_key="test-secret-key-that-is-long-enough-123456")
    token = create_media_token(
        settings,
        session_id=uuid4(),
        organization_id=uuid4(),
    )
    claims = decode_media_token(settings, token)
    assert claims["type"] == "telephony_media"
    try:
        decode_media_token(settings, token + "x")
    except InvalidTelephonyTokenError:
        pass
    else:
        raise AssertionError("Tampered token must be rejected")


def test_twilio_signature_matches_sorted_form_parameters() -> None:
    assert twilio_signature_is_valid(
        url="https://example.test/api/v1/telephony/twilio/voice",
        params={"To": "+919900001234", "From": "+919900000001", "CallSid": "CA123"},
        signature="fmczS0GOYg0uoSEdGKxvfrDryuo=",
        auth_token="test-auth-token",
    )
    assert not twilio_signature_is_valid(
        url="https://example.test/api/v1/telephony/twilio/voice",
        params={"To": "+919900001234", "From": "+919900000001", "CallSid": "CA124"},
        signature="fmczS0GOYg0uoSEdGKxvfrDryuo=",
        auth_token="test-auth-token",
    )


class _FakeWebSocket:
    def __init__(self) -> None:
        self.sent: list[dict[str, object]] = []

    async def send_json(self, payload: dict[str, object]) -> None:
        self.sent.append(payload)


async def test_stop_audio_drops_queued_frames_before_clear() -> None:
    fake = _FakeWebSocket()
    adapter = TwilioMediaAdapter(fake)  # type: ignore[arg-type]
    adapter.stream_sid = "MZ123"
    pcm = _pcm_tone(16000, milliseconds=40)
    await adapter.send_json({"type": "audio_pcm", "data": base64.b64encode(pcm).decode("ascii")})
    assert adapter._frames.qsize() == 2
    await adapter.send_json({"type": "control", "action": "stop_audio"})
    assert adapter._frames.qsize() == 0
    assert fake.sent[-1] == {"event": "clear", "streamSid": "MZ123"}
