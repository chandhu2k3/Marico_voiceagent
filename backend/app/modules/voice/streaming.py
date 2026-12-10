from __future__ import annotations

import asyncio
import base64
import contextlib
import json
from collections.abc import AsyncIterator

import websockets

from app.core.config import Settings


class StreamingTTSError(RuntimeError):
    """The streaming TTS socket failed; the caller may fall back to REST."""


class SarvamTTSStream:
    """Persistent Sarvam Bulbul WebSocket for low-latency speech.

    The connection is reused across turns. A barge-in closes it so the
    provider stops generating; the next turn opens a fresh connection.
    Audio is returned as raw PCM16 little-endian mono at 16 kHz.
    """

    def __init__(self, settings: Settings) -> None:
        if settings.sarvam_api_key is None or not settings.sarvam_api_key.get_secret_value():
            raise StreamingTTSError("SARVAM_API_KEY is not configured")
        key = settings.sarvam_api_key.get_secret_value()
        base = settings.sarvam_base_url.rstrip("/")
        ws_base = base.replace("https://", "wss://").replace("http://", "ws://")
        self._url = (
            f"{ws_base}/text-to-speech/ws"
            f"?model={settings.sarvam_tts_model}&send_completion_event=true"
        )
        self._headers = {"api-subscription-key": key}
        self._model = settings.sarvam_tts_model
        self._speaker = settings.sarvam_tts_speaker
        self._sample_rate = settings.sarvam_tts_sample_rate
        self._ws: websockets.ClientConnection | None = None
        self._lock = asyncio.Lock()

    async def _ensure(self) -> websockets.ClientConnection:
        if self._ws is not None:
            return self._ws
        self._ws = await websockets.connect(
            self._url,
            additional_headers=self._headers,
            max_size=None,
            open_timeout=10,
        )
        return self._ws

    async def stream(self, text: str, language_code: str) -> AsyncIterator[bytes]:
        async with self._lock:
            ws = await self._ensure()
            config = {
                "type": "config",
                "data": {
                    "language_code": language_code,
                    "speaker": self._speaker,
                    "speech_sample_rate": self._sample_rate,
                    "output_audio_codec": "linear16",
                    "enable_preprocessing": True,
                    "min_buffer_size": 30,
                    "max_chunk_length": 120,
                },
            }
            await ws.send(json.dumps(config))
            for start in range(0, len(text), 900):
                await ws.send(
                    json.dumps(
                        {
                            "type": "text",
                            "data": {"text": text[start : start + 900]},
                        }
                    )
                )
            await ws.send(json.dumps({"type": "flush"}))
            while True:
                raw = await ws.recv()
                message = json.loads(raw)
                kind = message.get("type")
                if kind == "audio":
                    data = message.get("data") or {}
                    audio = data.get("audio")
                    if audio:
                        yield base64.b64decode(audio)
                elif kind == "event":
                    event = (message.get("data") or {}).get("event_type")
                    if event == "final":
                        return
                elif kind == "error":
                    detail = (message.get("data") or {}).get("message", "streaming TTS error")
                    raise StreamingTTSError(str(detail))

    async def close(self) -> None:
        ws = self._ws
        self._ws = None
        if ws is not None:
            with contextlib.suppress(Exception):
                await ws.close()
