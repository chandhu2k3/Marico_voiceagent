from __future__ import annotations

import asyncio
import base64
import contextlib
import json
import math
import re
import struct
import time
import wave
from datetime import UTC, datetime
from io import BytesIO
from typing import Any
from uuid import UUID

import structlog
from fastapi import WebSocket
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.modules.sales import service as sales_service
from app.modules.voice.agent import (
    LANGUAGE_NAMES,
    SUPPORTED_TTS_LANGUAGES,
    detect_language_name,
    detect_script_language,
    detect_tts_language,
    discovery_prompt,
    run_agent_turn,
    split_for_speech,
)
from app.modules.voice.client import SarvamClient, VoiceProviderError
from app.modules.voice.streaming import SarvamTTSStream
from app.modules.voice.tools import TurnContext

SAMPLE_RATE = 16000
SAMPLE_WIDTH = 2
CHANNEL_COUNT = 1
VAD_THRESHOLD = 0.022
MIN_SPEECH_MS = 450
MAX_UTTERANCE_MS = 20_000
NO_INPUT_PROMPTS = {
    "hi-IN": "Kya aap abhi bhi line par hain? Agar aap busy hain to main baad mein call kar sakta hoon.",
    "en-IN": "Are you still there? If now is not a good time, I can call back later.",
}
NO_INPUT_FAREWELL = "I will end the call for now. Thank you."

logger = structlog.get_logger(__name__)


def pcm_to_wav(pcm: bytes) -> bytes:
    buffer = BytesIO()
    with wave.open(buffer, "wb") as wav:
        wav.setnchannels(CHANNEL_COUNT)
        wav.setsampwidth(SAMPLE_WIDTH)
        wav.setframerate(SAMPLE_RATE)
        wav.writeframes(pcm)
    return buffer.getvalue()


def chunk_rms(chunk: bytes) -> float:
    sample_count = len(chunk) // 2
    if sample_count == 0:
        return 0.0
    total = 0
    for (sample,) in struct.iter_unpack("<h", chunk[: sample_count * 2]):
        total += sample * sample
    return math.sqrt(total / sample_count) / 32768.0


def resolve_language_choice(
    text: str,
    detected_language: str | None,
    *,
    confirmed: bool,
) -> str | None:
    """Pick a language switch without letting STT noise flip the voice.

    An explicit language name always wins. Before the first confirmation, the
    detected language or script can establish the preference. After that, only
    an explicit request switches the language again.
    """

    named = detect_language_name(text)
    if named is not None:
        return named
    if confirmed:
        return None
    if detected_language in SUPPORTED_TTS_LANGUAGES:
        return str(detected_language)
    return detect_script_language(text)


class VoiceSessionRunner:
    def __init__(
        self,
        *,
        websocket: WebSocket,
        client: SarvamClient,
        session_factory: async_sessionmaker[AsyncSession],
        organization_id: UUID,
        retailer_id: UUID,
        call_session_id: UUID,
        user_id: UUID | None,
        retailer: dict[str, Any],
        greeting: str,
        vad_silence_ms: int = 550,
        vad_threshold: float = VAD_THRESHOLD,
        no_input_seconds: int = 15,
        max_call_seconds: int = 600,
        auto_language: bool = True,
        streaming_tts: bool = False,
        channel: str = "browser_voice",
    ) -> None:
        self.ws = websocket
        self.client = client
        self.channel = channel
        self.session_factory = session_factory
        self.vad_silence_ms = vad_silence_ms
        self.vad_threshold = vad_threshold
        self.no_input_seconds = no_input_seconds
        self.max_call_seconds = max_call_seconds
        self.auto_language = auto_language
        self.tts_stream: SarvamTTSStream | None = (
            client.create_tts_stream() if streaming_tts else None
        )
        self.ctx = TurnContext(
            organization_id=organization_id,
            retailer_id=retailer_id,
            call_session_id=call_session_id,
            user_id=user_id,
            retailer_name=str(retailer["name"]),
            language_code=str(retailer["language_code"]),
        )
        self.retailer = retailer
        self.greeting = greeting
        self.history: list[dict[str, Any]] = []
        self.transcript: list[dict[str, object]] = []
        self.turn_metrics: list[dict[str, Any]] = []
        self.turn_id = 0
        self.queue: asyncio.Queue[tuple[str, Any, float]] = asyncio.Queue()
        self.closed = False
        self.speaking = False
        self.cancel_speaking = False
        self.barge_in_sent = False
        self.human_takeover = False
        self.barge_task: asyncio.Task[None] | None = None
        self.send_lock = asyncio.Lock()
        self.preroll: list[bytes] = []
        self.utterance = bytearray()
        self.speech_ms = 0
        self.silence_ms = 0
        self.active = False
        self.last_speech_at: float | None = None
        self.user_turns = 0
        self.started_at = time.perf_counter()
        self.last_activity_at = time.perf_counter()
        self.no_input_prompts = 0
        self.idle_task: asyncio.Task[None] | None = None

    async def send(self, payload: dict[str, Any]) -> None:
        if self.closed:
            logger.info("voice_send_skipped", payload_type=payload.get("type"))
            return
        try:
            async with self.send_lock:
                await self.ws.send_json(payload)
        except Exception as exc:
            logger.warning("voice_send_failed", error=str(exc), payload_type=payload.get("type"))
            self.closed = True

    def begin_barge_in(self) -> None:
        """Stop agent playback immediately when the retailer starts speaking."""

        self.cancel_speaking = True
        if self.barge_in_sent:
            return
        self.barge_in_sent = True
        self.speaking = False
        self.barge_task = asyncio.create_task(self._flush_playback())

    async def _flush_playback(self) -> None:
        await self.send({"type": "control", "action": "stop_audio", "turn_id": self.turn_id})
        if self.tts_stream is not None:
            await self.tts_stream.close()
        if self.human_takeover:
            await self.send({"type": "state", "value": "human"})
        else:
            await self.send({"type": "state", "value": "listening"})

    async def run(self) -> None:
        await self.ws.accept()
        await self.send(
            {
                "type": "ready",
                "session_id": str(self.ctx.call_session_id),
                "retailer": self.retailer,
                "language_code": self.ctx.language_code,
                "supported_languages": {
                    code: LANGUAGE_NAMES[code] for code in sorted(SUPPORTED_TTS_LANGUAGES)
                },
                "channel": self.channel,
                "disclaimer": "Live browser audio session. This is not a PSTN telephone call.",
                "capabilities": ["barge_in", "takeover", "language_switch"],
            }
        )
        self.history.append({"role": "assistant", "content": self.greeting})
        self.transcript.append(
            {"role": "assistant", "text": self.greeting, "at": datetime.now(UTC).isoformat()}
        )
        await self.send({"type": "transcript", "role": "assistant", "text": self.greeting})
        await self.queue.put(("greeting", self.greeting, time.perf_counter()))

        processor = asyncio.create_task(self.processor_loop())
        self.idle_task = asyncio.create_task(self._watchdog())
        try:
            await self.reader_loop()
        finally:
            self.closed = True
            processor.cancel()
            if self.idle_task is not None:
                self.idle_task.cancel()
            with contextlib.suppress(asyncio.CancelledError, Exception):
                await processor
            if self.idle_task is not None:
                with contextlib.suppress(asyncio.CancelledError, Exception):
                    await self.idle_task
            await self.finish()

    async def _watchdog(self) -> None:
        while not self.closed:
            await asyncio.sleep(1)
            if self.closed:
                return
            if self.speaking or self.active or self.human_takeover or not self.queue.empty():
                continue
            now = time.perf_counter()
            if self.max_call_seconds > 0 and now - self.started_at >= self.max_call_seconds:
                await self.queue.put(("timeout", None, now))
                return
            if self.no_input_seconds <= 0:
                continue
            if now - self.last_activity_at < self.no_input_seconds:
                continue
            if self.no_input_prompts == 0:
                self.no_input_prompts = 1
                self.last_activity_at = now
                await self.queue.put(("no_input", None, now))
            else:
                await self.queue.put(("timeout", None, now))
                return

    async def reader_loop(self) -> None:
        while not self.closed:
            try:
                message = await self.ws.receive()
            except Exception:
                break
            if message.get("type") == "websocket.disconnect":
                break
            if message.get("bytes") is not None:
                self.handle_audio(message["bytes"])
                continue
            text = message.get("text")
            if not text:
                continue
            try:
                payload = json.loads(text)
            except json.JSONDecodeError:
                continue
            kind = payload.get("type")
            if kind == "text":
                content = str(payload.get("text", "")).strip()
                if content:
                    if self.speaking:
                        self.begin_barge_in()
                    self.last_activity_at = time.perf_counter()
                    self.no_input_prompts = 0
                    await self.queue.put(("text", content, time.perf_counter()))
            elif kind == "barge_in":
                self.begin_barge_in()
            elif kind == "takeover":
                self.human_takeover = bool(payload.get("active"))
                if self.human_takeover:
                    self.begin_barge_in()
                    await self.send({"type": "state", "value": "human"})
                else:
                    await self.send({"type": "state", "value": "listening"})
            elif kind == "end":
                self.ctx.end_requested = True
                break

    def handle_audio(self, chunk: bytes) -> None:
        chunk_ms = int(len(chunk) / (SAMPLE_RATE * SAMPLE_WIDTH) * 1000)
        rms = chunk_rms(chunk)
        if rms >= self.vad_threshold:
            self.last_activity_at = time.perf_counter()
            self.no_input_prompts = 0
            if not self.active:
                self.active = True
                self.utterance = bytearray(b"".join(self.preroll))
                self.speech_ms = len(self.preroll) * chunk_ms
                self.silence_ms = 0
            self.utterance.extend(chunk)
            self.speech_ms += chunk_ms
            self.silence_ms = 0
            self.last_speech_at = time.perf_counter()
            if self.speaking and not self.cancel_speaking:
                self.begin_barge_in()
        else:
            if self.active:
                self.utterance.extend(chunk)
                self.silence_ms += chunk_ms
                if self.silence_ms >= self.vad_silence_ms:
                    self.finalize_utterance()
            else:
                self.preroll.append(chunk)
                if len(self.preroll) > 3:
                    self.preroll.pop(0)
        if self.active and self.speech_ms >= MAX_UTTERANCE_MS:
            self.finalize_utterance()

    def finalize_utterance(self) -> None:
        if self.speech_ms >= MIN_SPEECH_MS:
            pcm = bytes(self.utterance)
            self.queue.put_nowait(("audio", pcm, self.last_speech_at or time.perf_counter()))
        self.utterance = bytearray()
        self.speech_ms = 0
        self.silence_ms = 0
        self.active = False
        self.last_speech_at = None
        self.preroll = []

    async def processor_loop(self) -> None:
        while not self.closed:
            kind, payload, enqueued_at = await self.queue.get()
            started_at = time.perf_counter()
            try:
                if kind == "greeting":
                    await self.speak(str(payload))
                    await self.send({"type": "state", "value": "listening"})
                elif kind == "text":
                    if self.speaking:
                        self.begin_barge_in()
                    await self.process_user_text(str(payload), started_at, stt_ms=0)
                elif kind == "audio":
                    await self.process_audio(payload, enqueued_at)
                elif kind == "no_input":
                    prompt = NO_INPUT_PROMPTS.get(self.ctx.language_code, NO_INPUT_PROMPTS["en-IN"])
                    await self.speak(prompt)
                    await self.send({"type": "state", "value": "listening"})
                elif kind == "timeout":
                    await self.speak(NO_INPUT_FAREWELL)
                    await self.send({"type": "state", "value": "ended"})
                    self.closed = True
                    with contextlib.suppress(Exception):
                        await self.ws.close()
            except VoiceProviderError as exc:
                await self.send({"type": "error", "message": str(exc)})
                await self.send(
                    {
                        "type": "transcript",
                        "role": "assistant",
                        "text": "Sorry, the voice service is temporarily unavailable.",
                    }
                )
            except Exception as exc:
                await self.send({"type": "error", "message": f"Turn failed: {exc}"})
            finally:
                self.last_activity_at = time.perf_counter()
                self.queue.task_done()

    async def process_audio(self, pcm: bytes, enqueued_at: float) -> None:
        if self.human_takeover:
            return
        await self.send({"type": "state", "value": "thinking"})
        t0 = time.perf_counter()
        stt_language = "unknown" if self.auto_language else self.ctx.language_code
        stt = await self.client.transcribe(pcm_to_wav(pcm), stt_language)
        stt_ms = int((time.perf_counter() - t0) * 1000)
        text = str(stt.get("transcript", "")).strip()
        if len(text) < 2:
            await self.send({"type": "state", "value": "listening"})
            return
        detected_language = stt.get("language_code")
        await self.send(
            {
                "type": "transcript",
                "role": "user",
                "text": text,
                "language_code": detected_language,
                "stt_ms": stt_ms,
            }
        )
        await self.process_user_text(
            text, enqueued_at, stt_ms=stt_ms, language_code=detected_language
        )

    async def _set_language(self, language_code: str) -> bool:
        if language_code not in SUPPORTED_TTS_LANGUAGES or language_code == self.ctx.language_code:
            return False
        self.ctx.language_code = language_code
        await self.send(
            {
                "type": "language",
                "value": language_code,
                "label": LANGUAGE_NAMES.get(language_code, language_code),
            }
        )
        return True

    async def process_user_text(
        self,
        text: str,
        enqueued_at: float,
        stt_ms: int,
        language_code: str | None = None,
    ) -> None:
        if self.human_takeover:
            return
        if self.barge_task is not None:
            # Flush the stop_audio/state messages before the next turn can
            # speak, otherwise a new reply can be queued behind old audio.
            with contextlib.suppress(Exception):
                await self.barge_task
            self.barge_task = None
        self.user_turns += 1
        self.turn_id += 1
        self.ctx.last_user_text = text

        was_confirmed = self.ctx.language_confirmed
        identity_was_verified = self.ctx.identity_verified
        requested = resolve_language_choice(
            text,
            language_code,
            confirmed=was_confirmed,
        )
        if requested is not None:
            self.ctx.language_confirmed = True
        language_switched = await self._set_language(requested) if requested else False
        first_language_choice = requested is not None and not was_confirmed

        verified_now = False
        if not self.ctx.identity_verified and self._looks_like_identity_confirmation(text):
            self.ctx.identity_verified = True
            verified_now = True
            await self._preload_brief()
            await self.send(
                {
                    "type": "tool",
                    "name": "verify_identity",
                    "ok": True,
                    "summary": "Identity confirmed by the retailer",
                }
            )
        notes: list[str] = []
        if verified_now:
            notes.append(
                "System note: identity is now verified from the retailer's confirmation. "
                "Do not ask for a name or identity again. First ask one open question about "
                "their current stock or what they need this month. Do not jump to a specific "
                "product until they answer. Keep the reply to two short sentences."
            )
        if first_language_choice:
            language_name = LANGUAGE_NAMES.get(self.ctx.language_code, self.ctx.language_code)
            if self.ctx.identity_verified:
                notes.append(
                    f"System note: the retailer chose {language_name}. Confirm the language in one "
                    f"short sentence and continue in {language_name}. Do not re-ask identity."
                )
            else:
                notes.append(
                    f"System note: the retailer chose {language_name}. Confirm the language in one "
                    f"short sentence, then ask them to confirm the store identity. Do not ask about "
                    "products yet."
                )
        elif language_switched:
            language_name = LANGUAGE_NAMES.get(self.ctx.language_code, self.ctx.language_code)
            notes.append(
                f"System note: the retailer asked to switch language. Reply in {language_name} "
                f"now and continue the conversation in {language_name}. Never say you can only "
                "speak Hindi and English; the supported voice languages are Hindi, English, "
                "Telugu, Tamil, Gujarati, Marathi, Kannada, Malayalam, Bengali, Punjabi and Odia."
            )
        system_note = " ".join(notes) or None
        self.transcript.append({"role": "user", "text": text, "at": datetime.now(UTC).isoformat()})
        await self.send({"type": "state", "value": "thinking"})
        extra = {
            "retailer_name": self.retailer["name"],
            "retailer_code": self.retailer["code"],
            "city": self.retailer["city"],
            "state": self.retailer["state"],
            "distributor_code": self.retailer.get("distributor_code"),
            "distributor_name_status": self.retailer.get("distributor_name_status"),
            "snapshot_date": self.retailer.get("snapshot_date"),
        }
        llm_start = time.perf_counter()

        async def on_tool(name: str, result: dict[str, Any]) -> None:
            event = {
                "type": "tool",
                "name": name,
                "ok": bool(result.get("ok")),
                "summary": result.get("message") or result.get("error") or "done",
            }
            await self.send(event)
            if isinstance(result.get("order"), dict):
                await self.send({"type": "order", "order": result["order"]})

        reply, used = await run_agent_turn(
            self.client,
            ctx=self.ctx,
            session_factory=self.session_factory,
            history=self.history,
            user_text=text,
            extra=extra,
            system_note=system_note,
            on_tool=on_tool,
        )
        llm_ms = int((time.perf_counter() - llm_start) * 1000)
        if not identity_was_verified and self.ctx.identity_verified:
            # This covers both the fast pre-check and verify_identity being
            # called by the model during the turn.
            prompt = discovery_prompt(self.ctx.language_code)
            if prompt:
                reply = prompt
                for message in reversed(used):
                    if message.get("role") == "assistant":
                        message["content"] = reply
                        break
        self.history.extend(used)
        if len(self.history) > 24:
            self.history = self.history[-24:]

        if self.ctx.identity_verified and self._reply_asks_identity(reply):
            reply = self._identity_fallback_reply()

        if not reply:
            if self.ctx.end_requested:
                reply = "Thank you for your time. Goodbye."
            else:
                reply = "Sorry, I missed that. Could you say it again?"
        await self.send({"type": "transcript", "role": "assistant", "text": reply})
        self.transcript.append(
            {"role": "assistant", "text": reply, "at": datetime.now(UTC).isoformat()}
        )
        tts_first, first_audio_at = await self.speak(reply)

        total_ms = int((first_audio_at - enqueued_at) * 1000) if first_audio_at else 0
        metrics = {
            "stt_ms": stt_ms,
            "llm_ms": llm_ms,
            "tts_first_chunk_ms": tts_first,
            "speech_end_to_first_audio_ms": total_ms,
            "language_code": language_code or self.ctx.language_code,
        }
        self.turn_metrics.append(metrics)
        await self.send({"type": "metrics", "turn": metrics})
        if not self.human_takeover:
            await self.send({"type": "state", "value": "listening"})
        if self.ctx.identity_verified and self.ctx.preloaded is None:
            await self._preload_brief()
        if self.ctx.end_requested:
            self.closed = True
            await self.ws.close()

    def _last_assistant_text(self) -> str:
        for message in reversed(self.history):
            if message.get("role") == "assistant" and message.get("content"):
                return str(message["content"]).lower()
        return ""

    def _reply_asks_identity(self, reply: str) -> bool:
        lowered = reply.lower()
        if "?" not in reply:
            return False
        # A statement confirming the identity (for example the discovery
        # handoff) is not a new identity question, even if the sentence also
        # asks what the retailer needs this month.
        for confirmation in (
            "your identity is verified",
            "your identity is confirmed",
            "your identity has been verified",
            "identity is verified",
            "identity is confirmed",
            "identity verified",
            "identity confirmed",
        ):
            lowered = lowered.replace(confirmation, "")
        return any(
            marker in lowered
            for marker in ("naam", "नाम", "identity", "पहचान", "verify", "confirm your name")
        )

    def _identity_fallback_reply(self) -> str:
        top = (self.ctx.preloaded or {}).get("top_skus") or []
        if top:
            row = top[0]
            if self.ctx.language_code.startswith("hi"):
                return (
                    f"जी, आपकी पहचान verified है। पिछली बार {row.get('product')} "
                    f"{row.get('pack_size')} लिया था; इस महीने कितने packs चाहिए?"
                )
            return (
                f"Your identity is verified. Last time you bought {row.get('product')} "
                f"{row.get('pack_size')}; how many packs do you need this month?"
            )
        if self.ctx.language_code.startswith("hi"):
            return "जी, आपकी पहचान verified है। इस महीने क्या order चाहिए?"
        return "Your identity is verified. What would you like to order this month?"

    async def _preload_brief(self) -> None:
        if self.ctx.preloaded is not None:
            return
        try:
            async with self.session_factory() as session:
                self.ctx.preloaded = await sales_service.retailer_brief(
                    session,
                    organization_id=self.ctx.organization_id,
                    retailer_id=self.ctx.retailer_id,
                )
        except Exception:
            self.ctx.preloaded = None

    def _looks_like_identity_confirmation(self, text: str) -> bool:
        lowered = text.lower()
        name_tokens = {
            word for word in re.split(r"\W+", self.ctx.retailer_name.lower()) if len(word) >= 4
        }
        name_match = any(word in lowered for word in name_tokens)
        store_markers = {
            "store",
            "shop",
            "kirana",
            "provisions",
            "traders",
            "dukaan",
            "स्टोर",
            "दुकान",
            "किराना",
        }
        generic = store_markers | {
            "haan",
            "han",
            "yes",
            "ji",
            "theek",
            "okay",
            "ok",
            "bilkul",
            "speaking",
            "confirm",
            "हाँ",
            "हां",
            "जी",
            "ठीक",
        }
        tokens = {word for word in re.split(r"\W+", lowered) if word}
        mentions_store = bool(tokens & store_markers)
        foreign_tokens = {
            token for token in tokens if len(token) >= 4 and token not in generic | name_tokens
        }
        if mentions_store and foreign_tokens:
            # A different store name must not confirm the mapped retailer.
            return False
        affirmative = any(
            marker in lowered
            for marker in (
                "haan",
                "han ",
                "ha ",
                "yes",
                "ji",
                "bilkul",
                "bol raha",
                "bol rahi",
                "speaking",
                "confirm",
                "theek hai",
                "हाँ",
                "हां",
                "जी",
                "बिल्कुल",
                "बोल रहा",
                "बोल रही",
                "ठीक है",
            )
        )
        if not affirmative:
            return False
        last_assistant = self._last_assistant_text()
        asked_identity = any(
            marker in last_assistant
            for marker in (
                "kya meri baat",
                "क्या मेरी बात",
                "is this",
                "speaking with",
                "aap hi",
                "confirm",
                "पहचान",
                "identity",
                "se baat kar",
                "store se",
                "dukaan",
                "दुकान",
                "स्टोर",
                "naam",
                "नाम",
                "kaun",
                "कौन",
            )
        )
        return name_match or asked_identity

    async def speak(self, text: str) -> tuple[int, float | None]:
        if self.human_takeover:
            return 0, None
        if self.tts_stream is not None:
            try:
                return await self._speak_streaming(text)
            except Exception as exc:
                logger.warning("voice_streaming_tts_failed", error=str(exc))
                await self.tts_stream.close()
                self.tts_stream = None
        return await self._speak_rest(text)

    async def _speak_streaming(self, text: str) -> tuple[int, float | None]:
        if not text.strip():
            return 0, None
        self.speaking = True
        self.cancel_speaking = False
        self.barge_in_sent = False
        await self.send({"type": "state", "value": "speaking", "turn_id": self.turn_id})
        first_ms = 0
        first_audio_at: float | None = None
        index = 0
        started_at = time.perf_counter()
        try:
            async for audio in self.tts_stream.stream(text, self.ctx.language_code):  # type: ignore[union-attr]
                if self.cancel_speaking or self.closed:
                    break
                if not audio:
                    continue
                if first_ms == 0:
                    first_ms = int((time.perf_counter() - started_at) * 1000)
                if first_audio_at is None:
                    first_audio_at = time.perf_counter()
                await self.send(
                    {
                        "type": "audio_pcm",
                        "mime": "audio/pcm",
                        "sample_rate": SAMPLE_RATE,
                        "chunk_index": index,
                        "turn_id": self.turn_id,
                        "data": base64.b64encode(audio).decode("ascii"),
                    }
                )
                index += 1
        except Exception:
            if self.cancel_speaking or self.closed:
                return first_ms, first_audio_at
            raise
        finally:
            self.speaking = False
        return first_ms, first_audio_at

    async def _speak_rest(self, text: str) -> tuple[int, float | None]:
        chunks = split_for_speech(text, first_chars=30)
        if not chunks:
            return 0, None
        self.speaking = True
        self.cancel_speaking = False
        self.barge_in_sent = False
        first_ms = 0
        first_audio_at: float | None = None
        await self.send({"type": "state", "value": "speaking", "turn_id": self.turn_id})
        semaphore = asyncio.Semaphore(3)

        async def synthesize(index: int, chunk: str) -> tuple[int, bytes, float]:
            async with semaphore:
                language_code = (
                    self.ctx.language_code
                    if self.ctx.language_code in SUPPORTED_TTS_LANGUAGES
                    else detect_tts_language(chunk, self.ctx.language_code)
                )
                t0 = time.perf_counter()
                audio = await self.client.synthesize(chunk, language_code)
                return index, audio, time.perf_counter() - t0

        tasks = [
            asyncio.create_task(synthesize(index, chunk)) for index, chunk in enumerate(chunks)
        ]
        try:
            for task in tasks:
                if self.cancel_speaking or self.closed:
                    break
                index, audio, duration = await task
                logger.info(
                    "voice_tts_ready",
                    chars=len(chunks[index]),
                    bytes=len(audio),
                    elapsed_ms=int(duration * 1000),
                )
                if first_ms == 0:
                    first_ms = int(duration * 1000)
                if self.cancel_speaking or self.closed:
                    break
                await self.send(
                    {
                        "type": "audio",
                        "mime": "audio/wav",
                        "chunk_index": index,
                        "turn_id": self.turn_id,
                        "data": base64.b64encode(audio).decode("ascii"),
                    }
                )
                if first_audio_at is None:
                    first_audio_at = time.perf_counter()
                logger.info("voice_audio_sent", chunk_index=index, bytes=len(audio))
        finally:
            for task in tasks:
                if not task.done():
                    task.cancel()
            await asyncio.gather(*tasks, return_exceptions=True)
        self.speaking = False
        return first_ms, first_audio_at

    async def finish(self) -> None:
        if self.tts_stream is not None:
            await self.tts_stream.close()
        outcome = self.ctx.outcome
        if self.human_takeover and outcome is None:
            outcome = "transferred"
        if outcome is None:
            outcome = "no_order"
            if self.ctx.order_id is not None:
                outcome = "draft_unconfirmed"
        try:
            async with self.session_factory() as session:
                await sales_service.finish_call_session(
                    session,
                    organization_id=self.ctx.organization_id,
                    session_id=self.ctx.call_session_id,
                    outcome=outcome,
                    transcript=self.transcript,
                    metrics={
                        "turns": self.turn_metrics,
                        "call_duration_ms": int((time.perf_counter() - self.started_at) * 1000),
                        "channel": self.channel,
                    },
                )
                await session.commit()
        except Exception:
            pass
        # The call loop sets closed=True before finish(); allow the terminal
        # event through once so clients can show the final outcome.
        self.closed = False
        try:
            await self.send({"type": "ended", "outcome": outcome, "metrics": self.turn_metrics})
        finally:
            self.closed = True
