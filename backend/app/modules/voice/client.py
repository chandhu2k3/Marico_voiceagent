from __future__ import annotations

import base64
from typing import TYPE_CHECKING, Any, cast

import httpx2

from app.core.config import Settings

if TYPE_CHECKING:
    from app.modules.voice.streaming import SarvamTTSStream


class VoiceProviderError(RuntimeError):
    """A provider call failed in a way the agent must not hide."""


class SarvamClient:
    def __init__(self, settings: Settings) -> None:
        if settings.sarvam_api_key is None or not settings.sarvam_api_key.get_secret_value():
            raise VoiceProviderError("SARVAM_API_KEY is not configured. Live voice is unavailable.")
        self._key = settings.sarvam_api_key.get_secret_value()
        self._base_url = settings.sarvam_base_url.rstrip("/")
        self._settings = settings
        self._chat_model = settings.sarvam_chat_model
        self._stt_model = settings.sarvam_stt_model
        self._tts_model = settings.sarvam_tts_model
        self._tts_speaker = settings.sarvam_tts_speaker
        self._tts_sample_rate = settings.sarvam_tts_sample_rate

    @property
    def headers(self) -> dict[str, str]:
        return {"api-subscription-key": self._key}

    async def chat(
        self,
        messages: list[dict[str, Any]],
        tools: list[dict[str, Any]] | None = None,
        *,
        max_tokens: int = 320,
        temperature: float = 0.35,
        tool_choice: str | dict[str, Any] = "auto",
    ) -> dict[str, Any]:
        payload: dict[str, Any] = {
            "model": self._chat_model,
            "messages": messages,
            "temperature": temperature,
            "max_tokens": max_tokens,
        }
        if tools:
            payload["tools"] = tools
            payload["tool_choice"] = tool_choice
        try:
            async with httpx2.AsyncClient(timeout=45.0) as client:
                response = await client.post(
                    f"{self._base_url}/v2/chat/completions",
                    headers=self.headers,
                    json=payload,
                )
                response.raise_for_status()
                return cast(dict[str, Any], response.json())
        except httpx2.HTTPError as exc:
            raise VoiceProviderError(f"Chat provider error: {exc}") from exc

    async def transcribe(self, wav_bytes: bytes, language_code: str) -> dict[str, Any]:
        try:
            async with httpx2.AsyncClient(timeout=60.0) as client:
                response = await client.post(
                    f"{self._base_url}/speech-to-text",
                    headers=self.headers,
                    data={
                        "model": self._stt_model,
                        "language_code": language_code,
                        "mode": "transcribe",
                    },
                    files={"file": ("utterance.wav", wav_bytes, "audio/wav")},
                )
                response.raise_for_status()
                return cast(dict[str, Any], response.json())
        except httpx2.HTTPError as exc:
            raise VoiceProviderError(f"Speech-to-text provider error: {exc}") from exc

    async def synthesize(self, text: str, language_code: str) -> bytes:
        try:
            async with httpx2.AsyncClient(timeout=60.0) as client:
                response = await client.post(
                    f"{self._base_url}/text-to-speech",
                    headers=self.headers,
                    json={
                        "text": text,
                        "language_code": language_code,
                        "speaker": self._tts_speaker,
                        "model": self._tts_model,
                        "speech_sample_rate": self._tts_sample_rate,
                        "output_audio_codec": "wav",
                        "enable_preprocessing": True,
                    },
                )
                response.raise_for_status()
                payload = response.json()
        except httpx2.HTTPError as exc:
            raise VoiceProviderError(f"Text-to-speech provider error: {exc}") from exc
        audios = payload.get("audios") or []
        if not audios:
            raise VoiceProviderError("Text-to-speech returned no audio")
        return base64.b64decode(audios[0])

    def create_tts_stream(self) -> SarvamTTSStream:
        from app.modules.voice.streaming import SarvamTTSStream

        return SarvamTTSStream(self._settings)
