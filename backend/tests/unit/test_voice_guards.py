from __future__ import annotations

import asyncio
import time
from typing import Any
from uuid import uuid4

from app.modules.voice.agent import (
    detect_language_name,
    detect_language_request,
    detect_script_language,
    language_enforcement_note,
    looks_like_confirmation,
    looks_like_dnc_request,
    looks_like_order_intent,
    looks_like_removal_intent,
    order_hints,
    removal_product_query,
    reply_matches_language,
    split_for_speech,
    system_prompt,
)
from app.modules.voice.runner import VoiceSessionRunner, resolve_language_choice
from app.modules.voice.tools import TurnContext, _execute


class FakeWebSocket:
    def __init__(self) -> None:
        self.sent: list[dict[str, Any]] = []

    async def send_json(self, payload: dict[str, Any]) -> None:
        self.sent.append(payload)


def _runner(ws: FakeWebSocket) -> VoiceSessionRunner:
    return VoiceSessionRunner(
        websocket=ws,  # type: ignore[arg-type]
        client=None,  # type: ignore[arg-type]
        session_factory=None,  # type: ignore[arg-type]
        organization_id=uuid4(),
        retailer_id=uuid4(),
        call_session_id=uuid4(),
        user_id=uuid4(),
        retailer={
            "name": "Modern Kirana Store",
            "code": "R002",
            "city": "Lucknow",
            "state": "Uttar Pradesh",
            "language_code": "hi-IN",
        },
        greeting="नमस्ते",
    )


def test_box_without_packs_is_not_an_order_intent() -> None:
    assert looks_like_order_intent("10 box bhej do") is False
    assert looks_like_order_intent("10 carton bhej do") is False
    assert looks_like_order_intent("10 pack bhej do") is True
    assert looks_like_order_intent("Parachute 500 ml ke 12 pack chahiye") is True


def test_order_hints_prefer_explicit_pack_count_and_pack_size() -> None:
    hints = order_hints("Parachute Coconut Oil 500 ml ke 12 pack bhej do")
    assert hints["pack_size"].lower() == "500 ml"
    assert hints["quantity_packs"] == 12


def test_first_speech_chunk_is_short_and_rejoins() -> None:
    text = "Parachute Coconut Oil 500 ml ke 12 packs order mein daal diye hain."
    chunks = split_for_speech(text, first_chars=30)
    assert chunks
    assert len(chunks[0]) <= 30
    assert " ".join(chunks) == text


def test_language_request_switches_to_a_supported_voice_language() -> None:
    assert detect_language_name("Can you speak in Telugu please?") == "te-IN"
    assert detect_language_name("Hindi mein bolo") == "hi-IN"
    assert detect_language_name("I need 10 packs") is None
    assert detect_language_request("దయచేసి తెలుగులో మాట్లాడండి") == "te-IN"
    assert detect_language_request("தமிழில் பேசுங்கள்") == "ta-IN"
    # The last named language wins: “still in Gujarati, speak English”.
    assert detect_language_name("It is still in Gujarati. We need English.") == "en-IN"
    assert detect_language_name("English nahi, Gujarati mein bolo") == "gu-IN"


def test_language_choice_is_stable_after_confirmation() -> None:
    assert resolve_language_choice("Haan, Hindi", "hi-IN", confirmed=False) == "hi-IN"
    assert resolve_language_choice("Telugu please", "hi-IN", confirmed=False) == "te-IN"
    # A code-switching turn must not silently flip the TTS voice after confirmation.
    assert resolve_language_choice("Haan bolo", "te-IN", confirmed=True) is None
    # An explicit request still switches.
    assert resolve_language_choice("English mein bolo", "hi-IN", confirmed=True) == "en-IN"


def test_reply_language_guard_detects_a_telugu_reply_after_english_switch() -> None:
    assert reply_matches_language("Yes, your order is confirmed.", "en-IN") is True
    assert reply_matches_language("అవును, మీ ఆర్డర్ కన్ఫర్మ్ అయింది.", "en-IN") is False
    assert reply_matches_language("అవును, మీ ఆర్డర్", "te-IN") is True
    assert reply_matches_language("हाँ जी, ऑर्डर", "te-IN") is False


def test_danda_punctuation_does_not_turn_bengali_or_gujarati_into_hindi() -> None:
    # Bengali and Gujarati normally use the Devanagari danda as a full stop.
    assert detect_script_language("ঠিক আছে। আপনার stock ভালো আছে।") == "bn-IN"
    assert detect_script_language("ઠીક છે। તમારો stock સારો છે।") == "gu-IN"
    assert detect_script_language("हाँ ठीक है। ऑर्डर दे दीजिए।") == "hi-IN"
    assert detect_script_language("సరే। ఆర్డర్ ఇవ్వండి।") == "te-IN"
    assert reply_matches_language("ঠিক আছে।", "hi-IN") is False
    assert reply_matches_language("ઠીક છે।", "gu-IN") is True


def test_indic_voices_do_not_accept_a_full_english_reply() -> None:
    english = "Your identity is verified. How many packs do you need this month?"
    assert reply_matches_language(english, "bn-IN") is False
    assert reply_matches_language(english, "gu-IN") is False
    assert reply_matches_language(english, "te-IN") is False
    # Hinglish is legitimate for Hindi and Marathi.
    assert reply_matches_language("Haan, 12 pack chahiye", "hi-IN") is True
    # A short Latin-only product string is not treated as an English reply.
    assert reply_matches_language("Parachute Hair Cream 100 g", "bn-IN") is True


def test_language_enforcement_note_forbids_mirroring_the_old_script() -> None:
    note = language_enforcement_note("en-IN")
    assert "Indian English" in note
    assert "Telugu" in note
    assert "Do not mirror" in note
    assert "Hinglish" in note


def test_english_reply_guard_rejects_hinglish_drift() -> None:
    drifted = (
        "Aapke pichle orders dekhte hue, Parachute Coconut Oil 200 ml kaafi chalta hai. "
        "Is mahine aapko iski kitni sellable packs chahiye?"
    )
    assert reply_matches_language(drifted, "en-IN") is False
    clean = "Thank you, your identity is confirmed. Which products are running low this month?"
    assert reply_matches_language(clean, "en-IN") is True


def test_english_system_prompt_does_not_encourage_hinglish() -> None:
    ctx = TurnContext(
        organization_id=uuid4(),
        retailer_id=uuid4(),
        call_session_id=uuid4(),
        user_id=uuid4(),
        retailer_name="Modern Kirana Store",
        language_code="en-IN",
    )
    prompt = system_prompt(ctx, {"retailer_name": "Modern Kirana Store"})
    assert "no Hinglish" in prompt
    assert "Use natural Hinglish where it fits" not in prompt


def test_identity_confirmation_handoff_is_not_mistaken_for_an_identity_question() -> None:
    runner = _runner(FakeWebSocket())
    handoff = (
        "Thank you, your identity is confirmed. Which products are running low, "
        "or what do you need this month?"
    )
    assert runner._reply_asks_identity(handoff) is False
    assert (
        runner._reply_asks_identity("Your identity is verified. Could you confirm your name?")
        is True
    )
    assert runner._reply_asks_identity("Which products are running low this month?") is False


def test_first_affirmative_does_not_verify_identity_before_the_question() -> None:
    ws = FakeWebSocket()
    runner = _runner(ws)
    runner.history = [
        {
            "role": "assistant",
            "content": "Namaste. Aap kis bhasha mein baat karna chahenge?",
        }
    ]
    assert runner._looks_like_identity_confirmation("Haan, Hindi") is False
    runner.history = [
        {
            "role": "assistant",
            "content": "Kya main Modern Kirana Store se baat kar rahi hoon?",
        }
    ]
    assert runner._looks_like_identity_confirmation("Haan, Modern Kirana Store") is True
    assert runner._looks_like_identity_confirmation("Haan, Patel Provisions") is False


def test_system_prompt_puts_language_and_identity_before_products() -> None:
    ctx = TurnContext(
        organization_id=uuid4(),
        retailer_id=uuid4(),
        call_session_id=uuid4(),
        user_id=uuid4(),
        retailer_name="Modern Kirana Store",
        language_code="hi-IN",
    )
    prompt = system_prompt(ctx, {"retailer_name": "Modern Kirana Store"})
    assert "Language confirmed: False" in prompt
    assert "which language" in prompt
    assert "First ask one open discovery question" in prompt


async def test_verify_identity_cannot_be_undone_by_a_later_tool_call(monkeypatch) -> None:
    class Retailer:
        name = "Modern Kirana Store"

    async def fake_retailer(*_args: object, **_kwargs: object) -> Retailer:
        return Retailer()

    monkeypatch.setattr("app.modules.voice.tools._retailer", fake_retailer)
    ctx = TurnContext(
        organization_id=uuid4(),
        retailer_id=uuid4(),
        call_session_id=uuid4(),
        user_id=uuid4(),
        retailer_name="Modern Kirana Store",
        language_code="hi-IN",
        identity_verified=True,
    )
    result = await _execute(
        "verify_identity",
        {"spoken_name": "wrong name", "confirmed": False},
        ctx,
        None,  # type: ignore[arg-type]
    )
    assert result["verified"] is True
    assert ctx.identity_verified is True


async def test_verify_identity_rejects_a_different_store_name(monkeypatch) -> None:
    class Retailer:
        name = "Modern Kirana Store"

    async def fake_retailer(*_args: object, **_kwargs: object) -> Retailer:
        return Retailer()

    monkeypatch.setattr("app.modules.voice.tools._retailer", fake_retailer)
    ctx = TurnContext(
        organization_id=uuid4(),
        retailer_id=uuid4(),
        call_session_id=uuid4(),
        user_id=uuid4(),
        retailer_name="Modern Kirana Store",
        language_code="hi-IN",
    )
    result = await _execute(
        "verify_identity",
        {"spoken_name": "Patel Provisions", "confirmed": True},
        ctx,
        None,  # type: ignore[arg-type]
    )
    assert result["verified"] is False
    assert ctx.identity_verified is False


async def test_order_cannot_be_changed_before_identity() -> None:
    ctx = TurnContext(
        organization_id=uuid4(),
        retailer_id=uuid4(),
        call_session_id=uuid4(),
        user_id=uuid4(),
        retailer_name="Modern Kirana Store",
        language_code="hi-IN",
    )
    result = await _execute(
        "set_order_item",
        {"product_query": "Parachute Coconut Oil", "quantity_packs": 12},
        ctx,
        None,  # type: ignore[arg-type]
    )
    assert result["ok"] is False
    assert result["error"] == "identity_not_verified"


def test_confirmation_rejects_negative_answers() -> None:
    assert looks_like_confirmation("haan theek hai, confirm kar do") is True
    assert looks_like_confirmation("nahi, confirm mat karo") is False


def test_removal_intent_is_distinct_from_adding_an_item() -> None:
    assert looks_like_removal_intent("Remove the Saffola Gold line") is True
    assert looks_like_removal_intent("Saffola Gold hata do") is True
    assert looks_like_removal_intent("Saffola nikal do") is True
    assert looks_like_removal_intent("I don't think I need them") is False
    assert looks_like_removal_intent("Add 12 packs of Parachute") is False
    cleaned = removal_product_query("Parachute Coconut Oil 500 ml line hata do")
    assert cleaned == "Parachute Coconut Oil 500 ml"


def test_dnc_intent_is_explicit_and_does_not_capture_call_later() -> None:
    assert looks_like_dnc_request("Mujhe dobara call mat karna") is True
    assert looks_like_dnc_request("Do not call me again") is True
    assert looks_like_dnc_request("Stop calling me") is True
    assert looks_like_dnc_request("DNC laga do") is True
    assert looks_like_dnc_request("Abhi mat karo, baad mein call karna") is False
    assert looks_like_dnc_request("Call me later") is False


async def test_barge_in_stops_playback_and_marks_listening() -> None:
    ws = FakeWebSocket()
    runner = _runner(ws)
    runner.speaking = True

    runner.begin_barge_in()
    await asyncio.sleep(0)

    assert runner.cancel_speaking is True
    stop = next(
        message
        for message in ws.sent
        if message.get("type") == "control" and message.get("action") == "stop_audio"
    )
    assert stop["turn_id"] == runner.turn_id
    assert {"type": "state", "value": "listening"} in ws.sent


async def test_takeover_pauses_agent_processing() -> None:
    ws = FakeWebSocket()
    runner = _runner(ws)
    runner.human_takeover = True

    await runner.process_user_text("Do pack bhej do", time.perf_counter(), stt_ms=0)

    assert ws.sent == []
    assert runner.user_turns == 0


async def test_typed_message_while_speaking_stops_playback() -> None:
    class TextSocket(FakeWebSocket):
        def __init__(self) -> None:
            super().__init__()
            self.messages: list[dict[str, Any]] = [
                {
                    "type": "websocket.receive",
                    "text": '{"type":"text","text":"Ruko, Saffola Gold ka price batao."}',
                },
                {"type": "websocket.disconnect"},
            ]

        async def receive(self) -> dict[str, Any]:
            return self.messages.pop(0)

    ws = TextSocket()
    runner = _runner(ws)
    runner.speaking = True

    await runner.reader_loop()
    await asyncio.sleep(0)

    assert runner.cancel_speaking is True
    stop = next(
        message
        for message in ws.sent
        if message.get("type") == "control" and message.get("action") == "stop_audio"
    )
    assert stop["turn_id"] == runner.turn_id
    assert runner.queue.qsize() == 1
