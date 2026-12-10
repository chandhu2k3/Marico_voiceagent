from __future__ import annotations

import asyncio
import audioop
import base64
import contextlib
import json
import time
from io import BytesIO
from typing import Any
from wave import open as wave_open

from fastapi import WebSocket
from starlette.websockets import WebSocketDisconnect

from app.modules.voice.runner import SAMPLE_RATE

ULAW_FRAME_BYTES = 160
ULAW_FRAME_SECONDS = 0.02


class TwilioMediaAdapter:
    """Adapts Twilio Media Streams to the browser runner protocol.

    Inbound: Twilio sends base64 μ-law 8 kHz. The adapter decodes it and
    upsamples to PCM16 16 kHz for the existing VAD/STT pipeline.
    Outbound: the runner emits WAV or PCM16 16 kHz. The adapter downsamples to
    8 kHz, encodes μ-law, and a dedicated sender paces 160-byte frames at
    Twilio's 20 ms cadence. Pacing runs outside the runner's send lock so a
    barge-in `clear` is never stuck behind a long read-back.
    """

    def __init__(self, websocket: WebSocket) -> None:
        self.websocket = websocket
        self.stream_sid: str | None = None
        self.pending: list[dict[str, Any]] = []
        self.up_state: Any = None
        self.down_state: Any = None
        self._frames: asyncio.Queue[bytes | None] = asyncio.Queue()
        self._sender_task: asyncio.Task[None] | None = None
        self._next_frame_at = time.monotonic()
        self._epoch = 0

    async def accept(self) -> None:
        await self.websocket.accept()
        while self.stream_sid is None:
            raw = await self.websocket.receive_text()
            message = json.loads(raw)
            event = message.get("event")
            if event == "start":
                self.stream_sid = str((message.get("start") or {}).get("streamSid") or "")
            elif event == "media":
                self.pending.append(message)
            elif event == "stop":
                raise WebSocketDisconnect()
        self._sender_task = asyncio.create_task(self._sender_loop())

    async def receive(self) -> dict[str, Any]:
        while True:
            if self.pending:
                message = self.pending.pop(0)
            else:
                raw = await self.websocket.receive_text()
                message = json.loads(raw)
            event = message.get("event")
            if event == "media":
                media = message.get("media") or {}
                if media.get("track") == "outbound":
                    continue
                payload = str(media.get("payload") or "")
                if payload:
                    pcm = self._to_pcm16(payload)
                    if pcm:
                        return {"type": "websocket.receive", "bytes": pcm}
            elif event == "stop":
                return {"type": "websocket.disconnect"}
            elif event == "mark":
                continue

    async def send_json(self, payload: dict[str, Any]) -> None:
        if self.stream_sid is None:
            return
        kind = payload.get("type")
        if kind in {"audio", "audio_pcm"}:
            if kind == "audio":
                pcm = self._wav_to_pcm(str(payload.get("data") or ""))
            else:
                pcm = base64.b64decode(str(payload.get("data") or ""))
            if not pcm:
                return
            ulaw = self._to_ulaw(pcm)
            for start in range(0, len(ulaw), ULAW_FRAME_BYTES):
                frame = ulaw[start : start + ULAW_FRAME_BYTES]
                if frame:
                    self._frames.put_nowait(frame)
        elif kind == "control" and payload.get("action") == "stop_audio":
            self._epoch += 1
            self._drain_frames()
            self._next_frame_at = time.monotonic()
            await self.websocket.send_json({"event": "clear", "streamSid": self.stream_sid})

    async def _sender_loop(self) -> None:
        while True:
            frame = await self._frames.get()
            if frame is None:
                return
            epoch = self._epoch
            now = time.monotonic()
            if self._next_frame_at < now:
                self._next_frame_at = now
            delay = self._next_frame_at - now
            if delay > 0:
                await asyncio.sleep(delay)
            self._next_frame_at += ULAW_FRAME_SECONDS
            if epoch != self._epoch:
                # A barge-in cleared playback while this frame was waiting.
                continue
            try:
                await self.websocket.send_json(
                    {
                        "event": "media",
                        "streamSid": self.stream_sid,
                        "media": {"payload": base64.b64encode(frame).decode("ascii")},
                    }
                )
            except Exception:
                return

    def _drain_frames(self) -> None:
        while True:
            try:
                self._frames.get_nowait()
            except asyncio.QueueEmpty:
                return

    async def close(self) -> None:
        if self._sender_task is not None:
            self._sender_task.cancel()
            with contextlib.suppress(asyncio.CancelledError, Exception):
                await self._sender_task
            self._sender_task = None
        with contextlib.suppress(Exception):
            await self.websocket.close()

    def _to_pcm16(self, payload: str) -> bytes:
        ulaw = base64.b64decode(payload)
        pcm8 = audioop.ulaw2lin(ulaw, 2)
        pcm16, self.up_state = audioop.ratecv(pcm8, 2, 1, 8000, SAMPLE_RATE, self.up_state)
        return pcm16

    def _to_ulaw(self, pcm16: bytes) -> bytes:
        pcm8, self.down_state = audioop.ratecv(pcm16, 2, 1, SAMPLE_RATE, 8000, self.down_state)
        return audioop.lin2ulaw(pcm8, 2)

    @staticmethod
    def _wav_to_pcm(payload: str) -> bytes:
        raw = base64.b64decode(payload)
        with wave_open(BytesIO(raw), "rb") as wav:
            frames = wav.readframes(wav.getnframes())
            channels = wav.getnchannels()
            width = wav.getsampwidth()
            rate = wav.getframerate()
        if channels != 1 or width != 2:
            return b""
        if rate != SAMPLE_RATE:
            frames, _ = audioop.ratecv(frames, 2, 1, rate, SAMPLE_RATE, None)
        return frames
