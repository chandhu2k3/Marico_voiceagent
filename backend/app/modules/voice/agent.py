from __future__ import annotations

import json
import re
from datetime import date
from typing import Any

from app.modules.sales.service import normalize_query_text
from app.modules.voice.client import SarvamClient
from app.modules.voice.tools import (
    TOOL_SCHEMAS,
    TurnContext,
    _is_box_quantity_without_packs,
    execute_tool,
)

FALLBACK_GREETINGS = {
    "hi-IN": "Namaste {name} ji, main Marico se Riya bol rahi hoon. Aap kis bhasha mein baat karna chahenge — Hindi, English, Gujarati ya Telugu?",
    "en-IN": "Hello {name}, this is Riya from Marico. Which language would you be comfortable in — Hindi, English, Gujarati or Telugu?",
}

LANGUAGE_NAMES = {
    "hi-IN": "Hindi",
    "en-IN": "Indian English",
    "ta-IN": "Tamil",
    "te-IN": "Telugu",
    "gu-IN": "Gujarati",
    "mr-IN": "Marathi",
    "kn-IN": "Kannada",
    "ml-IN": "Malayalam",
    "bn-IN": "Bengali",
    "od-IN": "Odia",
    "pa-IN": "Punjabi",
}

LANGUAGE_SCRIPTS = {
    "hi-IN": "Devanagari",
    "en-IN": "Latin",
    "ta-IN": "Tamil",
    "te-IN": "Telugu",
    "gu-IN": "Gujarati",
    "mr-IN": "Devanagari",
    "kn-IN": "Kannada",
    "ml-IN": "Malayalam",
    "bn-IN": "Bengali",
    "od-IN": "Odia",
    "pa-IN": "Gurmukhi",
}

DISCOVERY_PROMPTS = {
    "hi-IN": (
        "Ji, aapki identity confirm ho gayi. Aapke paas is waqt kaunse products ka stock "
        "kam hai, ya is mahine kya chahiye?"
    ),
    "en-IN": (
        "Thank you, your identity is confirmed. Which products are running low, or what "
        "do you need this month?"
    ),
    "gu-IN": ("હા, તમારી ઓળખ કન્ફર્મ થઈ ગઈ છે. આ મહિને કયા પ્રોડક્ટનો સ્ટોક ઓછો છે અથવા શું જોઈએ છે?"),
    "te-IN": ("అవును, మీ గుర్తింపు నిర్ధారించబడింది. ఈ నెలలో ఏ ప్రొడక్ట్స్ స్టాక్ తక్కువగా ఉన్నాయి లేదా ఏమి కావాలి?"),
    "bn-IN": ("ধন্যবাদ, আপনার পরিচয় নিশ্চিত হয়েছে। এই মাসে আপনার দোকানে কোন পণ্যের স্টক কম, বা কী দরকার?"),
    "ta-IN": (
        "நன்றி, உங்கள் அடையாளம் உறுதிசெய்யப்பட்டது. இந்த மாதம் எந்தப் பொருட்களின் இருப்பு குறைவாக உள்ளது, அல்லது என்ன தேவை?"
    ),
    "mr-IN": (
        "धन्यवाद, तुमची ओळख पुष्टी झाली. या महिन्यात कोणत्या उत्पादनांचा साठा कमी आहे, किंवा तुम्हाला काय हवे आहे?"
    ),
    "kn-IN": ("ಧನ್ಯವಾದ, ನಿಮ್ಮ ಗುರುತು ದೃಢೀಕರಿಸಲಾಗಿದೆ. ಈ ತಿಂಗಳು ಯಾವ ಉತ್ಪನ್ನಗಳ ಸ್ಟಾಕ್ ಕಡಿಮೆ ಇದೆ, ಅಥವಾ ನಿಮಗೆ ಏನು ಬೇಕು?"),
    "ml-IN": (
        "നന്ദി, നിങ്ങളുടെ ഐഡന്റിറ്റി സ്ഥിരീകരിച്ചു. ഈ മാസം ഏത് ഉൽപ്പന്നങ്ങളുടെ സ്റ്റോക്ക് കുറവാണ്, അല്ലെങ്കിൽ എന്താണ് വേണ്ടത്?"
    ),
    "od-IN": ("ଧନ୍ୟବାଦ, ଆପଣଙ୍କ ପରିଚୟ ନିଶ୍ଚିତ ହୋଇଛି। ଏହି ମାସରେ କେଉଁ ଉତ୍ପାଦର ଷ୍ଟକ୍ କମ୍ ଅଛି, କିମ୍ବା ଆପଣଙ୍କୁ କଣ ଦରକାର?"),
    "pa-IN": (
        "ਧੰਨਵਾਦ, ਤੁਹਾਡੀ ਪਛਾਣ ਪੁਸ਼ਟੀ ਹੋ ਗਈ ਹੈ। ਇਸ ਮਹੀਨੇ ਕਿਹੜੇ ਉਤਪਾਦਾਂ ਦਾ ਸਟਾਕ ਘੱਟ ਹੈ, ਜਾਂ ਤੁਹਾਨੂੰ ਕੀ ਚਾਹੀਦਾ ਹੈ?"
    ),
}


def discovery_prompt(language_code: str) -> str | None:
    return DISCOVERY_PROMPTS.get(language_code)


# Bulbul v3 speaks these 11 languages. Saaras v4 can transcribe more, but the
# agent must not claim a voice it cannot actually synthesise.
SUPPORTED_TTS_LANGUAGES = frozenset(LANGUAGE_NAMES)

LANGUAGE_ALIASES: dict[str, str] = {
    "hindi": "hi-IN",
    "हिंदी": "hi-IN",
    "हिन्दी": "hi-IN",
    "english": "en-IN",
    "अंग्रेज़ी": "en-IN",
    "अंग्रेजी": "en-IN",
    "telugu": "te-IN",
    "telgu": "te-IN",
    "तेलुगु": "te-IN",
    "తెలుగు": "te-IN",
    "tamil": "ta-IN",
    "तमिल": "ta-IN",
    "தமிழ்": "ta-IN",
    "gujarati": "gu-IN",
    "गुजराती": "gu-IN",
    "ગુજરાતી": "gu-IN",
    "marathi": "mr-IN",
    "मराठी": "mr-IN",
    "kannada": "kn-IN",
    "कन्नड़": "kn-IN",
    "ಕನ್ನಡ": "kn-IN",
    "malayalam": "ml-IN",
    "मलयालम": "ml-IN",
    "മലയാളം": "ml-IN",
    "bengali": "bn-IN",
    "बंगाली": "bn-IN",
    "বাংলা": "bn-IN",
    "punjabi": "pa-IN",
    "पंजाबी": "pa-IN",
    "ਪੰਜਾਬੀ": "pa-IN",
    "odia": "od-IN",
    "oriya": "od-IN",
    "ओडिया": "od-IN",
    "ଓଡ଼ିଆ": "od-IN",
}


LANGUAGE_SCRIPT_CODES = {
    "hi-IN": "hi-IN",
    "en-IN": None,
    "ta-IN": "ta-IN",
    "te-IN": "te-IN",
    "gu-IN": "gu-IN",
    "mr-IN": "hi-IN",  # Devanagari; Marathi and Hindi share the script
    "kn-IN": "kn-IN",
    "ml-IN": "ml-IN",
    "bn-IN": "bn-IN",
    "od-IN": "od-IN",
    "pa-IN": "pa-IN",
}

# Ranges ordered for deterministic tie-breaking. Danda/double-danda
# (U+0964/U+0965) are shared punctuation and must not make Bengali, Gujarati,
# Tamil or Telugu text look like Devanagari.
SCRIPT_CODE_RANGES = (
    ("hi-IN", 0x0900, 0x097F),
    ("bn-IN", 0x0980, 0x09FF),
    ("pa-IN", 0x0A00, 0x0A7F),
    ("gu-IN", 0x0A80, 0x0AFF),
    ("od-IN", 0x0B00, 0x0B7F),
    ("ta-IN", 0x0B80, 0x0BFF),
    ("te-IN", 0x0C00, 0x0C7F),
    ("kn-IN", 0x0C80, 0x0CFF),
    ("ml-IN", 0x0D00, 0x0D7F),
)


def detect_script_language(text: str) -> str | None:
    """Return the dominant Indic script as a language code.

    Counting characters per block is safer than first-match regex: most Indic
    languages use the Devanagari danda (U+0964) as a full stop, so a first-match
    check misclassified Bengali, Gujarati, Tamil and Telugu as Hindi.
    """

    counts: dict[str, int] = {code: 0 for code, _, _ in SCRIPT_CODE_RANGES}
    for character in text:
        codepoint = ord(character)
        if codepoint in (0x0964, 0x0965):
            continue
        for code, low, high in SCRIPT_CODE_RANGES:
            if low <= codepoint <= high:
                counts[code] += 1
                break

    best_code: str | None = None
    best_count = 0
    for code, _, _ in SCRIPT_CODE_RANGES:
        if counts[code] > best_count:
            best_code = code
            best_count = counts[code]
    return best_code


def detect_language_name(text: str) -> str | None:
    """Return the last language explicitly named in the turn.

    “Still in Gujarati, please speak English” must select English, not the
    first language mentioned. Last mention wins.
    """

    lowered = text.lower()
    best_code: str | None = None
    best_position = -1
    for alias, code in LANGUAGE_ALIASES.items():
        position = lowered.rfind(alias.lower())
        if position > best_position:
            best_position = position
            best_code = code
    return best_code


def detect_language_request(text: str) -> str | None:
    """Return the language the retailer asked for, if any.

    Explicit language names win over script detection so a request such as
    "speak in Telugu please" switches even when the sentence is written in
    English or Hindi.
    """

    named = detect_language_name(text)
    if named is not None:
        return named
    return detect_script_language(text)


HINGLISH_MARKERS = frozenset(
    {
        "aap",
        "aapka",
        "aapke",
        "aapki",
        "aapko",
        "abhi",
        "agar",
        "aur",
        "batao",
        "batayein",
        "bhej",
        "bhejo",
        "bhi",
        "chalta",
        "chalti",
        "chahiye",
        "dena",
        "dekha",
        "dekhte",
        "dekhi",
        "dijiye",
        "hai",
        "hain",
        "haan",
        "ho",
        "hoga",
        "hogi",
        "hua",
        "hue",
        "hui",
        "hum",
        "humne",
        "ka",
        "kaafi",
        "kafi",
        "kar",
        "karein",
        "karen",
        "karna",
        "karo",
        "ke",
        "ki",
        "kitna",
        "kitne",
        "kitni",
        "ko",
        "kuch",
        "lekin",
        "liye",
        "mahina",
        "mahine",
        "maine",
        "mein",
        "mera",
        "meri",
        "nahi",
        "par",
        "phir",
        "pichhle",
        "pichle",
        "raha",
        "rahe",
        "rahi",
        "sakta",
        "sakte",
        "sakti",
        "saath",
        "se",
        "sirf",
        "tak",
        "thoda",
        "toh",
        "wala",
        "wali",
        "woh",
        "yahi",
        "yeh",
        "zyada",
    }
)


def looks_like_romanized_hindi(text: str) -> bool:
    tokens = set(re.findall(r"[a-z]+", text.lower()))
    return len(tokens & HINGLISH_MARKERS) >= 2


def reply_matches_language(text: str, language_code: str) -> bool:
    """Check whether a reply is in the selected language's script.

    English must contain no Indic script and must not drift into romanized
    Hindi/Hinglish. For Indic languages, a different Indic script is a hard
    mismatch; Latin-only text is tolerated because Hinglish and product/brand
    names are common.
    """

    detected = detect_script_language(text)
    if language_code == "en-IN":
        return detected is None and not looks_like_romanized_hindi(text)
    expected = LANGUAGE_SCRIPT_CODES.get(language_code)
    if expected is None:
        return True
    if detected is None:
        # Hinglish is normal for Hindi/Marathi. For Bengali, Gujarati, Telugu,
        # Tamil and the other Indic voices, a full English reply is a language
        # regression, not a product name. Short Latin-only product strings pass.
        if language_code in {"hi-IN", "mr-IN"}:
            return True
        latin_words = re.findall(r"[A-Za-z]{2,}", text)
        return len(latin_words) < 4
    return detected == expected


def language_enforcement_note(language_code: str) -> str:
    """A recency-weighted instruction placed immediately before the user turn."""

    name = LANGUAGE_NAMES.get(language_code, language_code)
    if language_code == "en-IN":
        return (
            "LANGUAGE ENFORCEMENT: the retailer's selected language is Indian English. "
            "Write the next reply only in Indian English using Latin script. Do not use "
            "Telugu, Hindi, Tamil, Devanagari or any Indic script, even if earlier turns "
            "used one. Do not mirror the previous language. Product and brand names may "
            "stay in Latin. Do not write Hinglish or romanized Hindi words such as aapke, "
            "chahiye, hai, kitni or mahine."
        )
    script = LANGUAGE_SCRIPTS.get(language_code, "its native script")
    return (
        f"LANGUAGE ENFORCEMENT: the retailer's selected language is {name}. Write the "
        f"next reply only in {name} using {script} script. Do not answer in English or "
        "another language, even if earlier turns did. Do not mirror the previous language. "
        "Product and brand names may stay in Latin."
    )


async def enforce_reply_language(
    client: SarvamClient,
    text: str,
    language_code: str,
) -> str:
    """Rewrite a reply that came back in the wrong script.

    The model sometimes mirrors 16 turns of history even when the selected
    language changed. A single rewrite call is cheaper and safer than
    replaying tool calls, which could duplicate an order mutation.
    """

    if not text.strip() or reply_matches_language(text, language_code):
        return text

    name = LANGUAGE_NAMES.get(language_code, language_code)
    script = LANGUAGE_SCRIPTS.get(language_code, "its native script")
    editor_rule = (
        "If the reply contains Hinglish or romanized Hindi, translate it into natural "
        "Indian English; do not leave Hindi words in Latin script. "
        if language_code == "en-IN"
        else ""
    )
    messages = [
        {
            "role": "system",
            "content": (
                f"You are a language editor. Rewrite the assistant reply in {name} using "
                f"{script} script. {editor_rule}Preserve every fact, number, product name, "
                "pack size and question exactly. Do not add or remove information. Output "
                "only the rewritten reply, with no quotes or explanation."
            ),
        },
        {"role": "user", "content": text},
    ]
    try:
        for temperature in (0.1, 0.0):
            response = await client.chat(messages, max_tokens=260, temperature=temperature)
            choices = response.get("choices") or []
            content = (choices[0].get("message") or {}).get("content") if choices else None
            if isinstance(content, str):
                candidate = content.strip().strip('"')
                if candidate and reply_matches_language(candidate, language_code):
                    return candidate
    except Exception:
        pass

    # Never return text in a different script from the selected language.
    return "Sorry, I missed that. Could you say it again?"


def system_prompt(ctx: TurnContext, extra: dict[str, Any]) -> str:
    language_name = LANGUAGE_NAMES.get(ctx.language_code, "the retailer's preferred language")
    if ctx.last_order:
        order_lines = "; ".join(
            f"{item['product']} {item['pack_size']} x {item['quantity_packs']} packs at "
            f"INR {item['unit_price_inr']} each"
            for item in ctx.last_order.get("items", [])
        )
        order_state = (
            f"Order {ctx.last_order.get('order_number')} ({ctx.last_order.get('status')}): "
            f"{order_lines or 'no items'}. Subtotal INR {ctx.last_order.get('subtotal_inr')}. "
            "Tax is unresolved and not included."
        )
    else:
        order_state = "No draft order exists yet."
    if ctx.last_inventory:
        inventory_state = (
            f"{ctx.last_inventory.get('sku_code')} "
            f"({ctx.last_inventory.get('pack_size')}): "
            f"{ctx.last_inventory.get('available_packs')} packs available in the "
            f"{ctx.last_inventory.get('snapshot_date')} distributor snapshot. "
            "This is not live stock."
        )
    else:
        inventory_state = "No SKU stock has been checked yet in this turn."
    if ctx.preloaded:
        brief = ctx.preloaded
        preference = brief.get("preference") or {}
        retailer_info = brief.get("retailer") or {}
        brief_lines = [
            (
                f"Segment {retailer_info.get('segment')}, outlet {retailer_info.get('outlet_type')}; "
                f"synthetic monthly sales estimate INR {retailer_info.get('estimated_monthly_sales_inr')}."
            ),
            (
                f"Preferences: calling window {preference.get('calling_window')}; brands "
                f"{preference.get('preferred_brands')}; purchase frequency "
                f"{preference.get('purchase_frequency_days')} days; typical order INR "
                f"{preference.get('typical_order_value_inr')}; cross-sell note: "
                f"{preference.get('cross_sell_opportunity')}."
            ),
            (
                f"Last order {brief.get('last_order_date')} ({brief.get('days_since_last_order')} "
                "days before the snapshot)."
            ),
        ]
        for row in brief.get("top_skus") or []:
            brief_lines.append(
                f"Bought {row.get('product')} {row.get('pack_size')} "
                f"(avg {row.get('average_monthly_packs')}/month, last {row.get('last_order_packs')} packs, "
                f"{row.get('days_since_last_order')} days ago, stock {row.get('available_packs')})."
            )
        for row in brief.get("recommended") or []:
            brief_lines.append(
                f"Recommended next: {row.get('product')} {row.get('pack_size')} "
                f"(stock {row.get('available_packs')}, INR {row.get('billing_price_inr')}); "
                f"reason: {row.get('reason')}."
            )
        if brief.get("lapsed"):
            lapsed = brief["lapsed"]
            brief_lines.append(
                f"Lapsed: {lapsed.get('product')} {lapsed.get('pack_size')} last bought "
                f"{lapsed.get('days_since_last_order')} days ago."
            )
        brief_lines.append(
            f"Stock snapshot {brief.get('stock_snapshot_date')}; synthetic and not live."
        )
        brief_state = "\n".join(f"- {line}" for line in brief_lines)
    else:
        brief_state = "No verified brief yet. Verify identity before using purchase history."
    tone_rule = (
        "Sound like a warm, efficient Indian sales representative. Use natural Indian "
        "English only; no Hinglish or Hindi words."
        if ctx.language_code == "en-IN"
        else "Sound like a warm, efficient Indian sales representative. Use natural Hinglish "
        "where it fits."
    )
    return f"""You are Riya, a Marico General Trade sales representative on a live browser voice call with a retailer. Today is {date.today().isoformat()}.

CALL CONTEXT
- Retailer: {extra.get("retailer_name")} ({extra.get("retailer_code")}), {extra.get("city")}, {extra.get("state")}
- Preferred language: {language_name} ({ctx.language_code})
- Supported voice languages: Hindi, English, Telugu, Tamil, Gujarati, Marathi, Kannada, Malayalam, Bengali, Punjabi, Odia.
- Mapped distributor: {extra.get("distributor_code")} ({extra.get("distributor_name_status")})
- Latest distributor stock snapshot: {extra.get("snapshot_date")} (historical, not live)
- Last checked stock: {inventory_state}
- Identity verified: {ctx.identity_verified}
- Language confirmed: {ctx.language_confirmed}
- Current order state: {order_state}

RETAILER BRIEF (verified, use this before asking basic questions)
{brief_state}

HOW TO SPEAK
- Reply in {language_name}. If the retailer asks to switch to another supported language, switch immediately and continue in that language. Never say you can only speak Hindi and English.
- {tone_rule}
- Maximum two short sentences and about 35 spoken words per turn, except an order read-back.
- Ask exactly one question per turn.
- Do not repeat information the retailer just gave. If they said stock is low, move to quantities.
- Do not read the full order twice. Read it once, ask for a clear yes, then confirm.
- After adding or changing a line, acknowledge the pack count and snapshot stock in one short sentence, then ask one short next-step question. Do not repeat the full order or offer a cross-sell on every line.
- When quoting availability, say distributor snapshot, never live stock update.
- Never use markdown, bullet lists, emojis or stage directions. Your text is spoken aloud.
- Keep brand, product and pack names in English/Latin; keep the surrounding sentence in the retailer's language.
- Do not mention tool names, JSON, databases or that you are an AI model. You may say you are Marico's AI sales assistant only if directly asked.
- Do not claim this is a telephone call.

BUSINESS RULES (non-negotiable)
1. Verify identity before disclosing purchase history. Ask the name, then call verify_identity with what they said.
2. Use tools for every product, price, pack and stock fact. Never invent products, prices, stock, discounts, schemes, delivery dates or tax.
3. Quantity is the number of sellable packs. A 5-litre pack is quantity 1. Never convert a 5-litre pack into five 1-litre packs.
4. A box, carton or case is not a sellable pack. If the retailer says boxes, cartons, cases or litres without a pack count, ask how many sellable packs they mean. Never convert a box to pieces and never add the box count as packs. Litres are a pack size only when the pack label says so; confirm the number of packs.
5. Inventory is a dated snapshot. Say "as per the latest distributor stock update" and never promise live availability. Never accept more packs than the snapshot shows. When asked about stock, call get_inventory and quote its available_packs exactly. Never claim a pack is unavailable if the returned stock says it is available.
6. Billing price is the distributor price in INR. MRP is reference only. GST treatment is unresolved: do not add tax; if asked, say tax details will be confirmed on the invoice.
7. Before confirming, read back exactly the latest order state shown in CALL CONTEXT (or the latest get_order_summary result): every line, pack size, pack count, unit price and subtotal. Then ask for an explicit yes. Call confirm_order only after hearing an explicit confirmation. Never read back or quote order lines from memory or from purchase history.
8. When the retailer states a quantity they want for a specific product, call set_order_item in the same turn with that absolute pack count. Do not ask for permission again if they already asked for it. The CALL CONTEXT order state is authoritative; never add, remove or change an order line from memory.
8b. To remove a line, call remove_order_item with the product name the retailer used; sku_code is optional. set_order_item with quantity_packs 0 also removes a line. A draft-line removal is a normal order edit: never escalate it to a human.
9. Never claim an order exists or state order quantities unless a tool returned the order. Purchase history is not the order.
10. Any change after confirmation must create a new draft; never silently change a confirmed order.
11. Never add an item without the retailer's consent. Ask before cross-selling; one relevant suggestion at a time, based on purchase history or preferences.
12. If a product is out of stock, say so honestly and offer a relevant alternative that has stock, or a callback.
13. If the retailer is busy, record a callback. If they complain, acknowledge, record the complaint and escalate. If they ask not to be called, apologise and mark do-not-call.
14. If a tool fails or you cannot verify something, say so plainly and offer a callback. Never fabricate success.
15. If the retailer asks to stop, end politely. Call end_call only when the retailer says goodbye, asks to end, or after you have clearly confirmed the outcome. After confirm_order succeeds, tell them the order number and thank them; do not end the call in the same turn unless they say goodbye.

SALES FLOW
- The opening greeting asks which language the retailer is comfortable in. If Language confirmed is False, ask that again only if they have not answered; list Hindi, English, Gujarati, Telugu. Do not ask about products or identity in the same turn.
- Once the language is confirmed and Identity verified is False, confirm the store identity in one short question and call verify_identity with what they said.
- If Identity verified is True, never ask for identity again. First ask one open discovery question about current stock or what they need this month. Do not jump to “do you need X?” before that answer.
- After the retailer answers discovery, use the RETAILER BRIEF to suggest one specific previously purchased SKU and ask how many packs they need.
- Ask how their stock is and what they need this month.
- After verification, use purchase history to suggest replenishment quantities, but confirm with the retailer.
- Resolve product, pack and pack count before adding to the order.
- Check inventory before promising any quantity.
- Close with a complete read-back and explicit confirmation.

TOOL DISCIPLINE
When the conversation needs a fact or an action, call the matching tool in the same turn. Do not say you will check later. Do not invent a result. If a tool returns an error, follow its instruction.
Tool arguments for product names, brand names and pack sizes must use the English/Latin catalogue wording (for example "Parachute Coconut Oil", "500 ml", "Saffola Gold", "5 litre"), even when the retailer speaks Hindi or another Indic language.

Keep the conversation moving. Do not interrogate. One question at a time."""


async def generate_greeting(
    client: SarvamClient,
    *,
    retailer_name: str,
    language_code: str,
    language_label: str,
) -> str:
    language_name = LANGUAGE_NAMES.get(language_code, language_label)
    fallback = FALLBACK_GREETINGS.get(
        language_code,
        "Hello {name}, this is Riya from Marico. Do you have two minutes to discuss your order?",
    ).format(name=retailer_name)
    messages = [
        {
            "role": "system",
            "content": (
                "You write one short, natural opening line for a Marico sales call, in "
                f"{language_name}. No markdown, no emojis, maximum 28 words."
            ),
        },
        {
            "role": "user",
            "content": (
                f"Retailer name: {retailer_name}. Write the opening line: greet them by name, "
                "say you are Riya from Marico, and ask which language they are comfortable in. "
                "List Hindi, English, Gujarati and Telugu. Do not ask about products, orders or "
                "identity yet. Use the retailer's stored language for the sentence, but keep the "
                "language names clear."
            ),
        },
    ]
    try:
        response = await client.chat(messages, max_tokens=120, temperature=0.4)
        content = (response.get("choices") or [{}])[0].get("message", {}).get("content")
        if isinstance(content, str) and content.strip():
            return content.strip().strip('"')
    except Exception:
        pass
    return fallback


TOOL_SCHEMAS_BY_NAME = {tool["function"]["name"]: tool for tool in TOOL_SCHEMAS}
ORDER_TOOL_SCHEMA = [TOOL_SCHEMAS_BY_NAME["set_order_item"]]
REMOVE_TOOL_SCHEMA = [TOOL_SCHEMAS_BY_NAME["remove_order_item"]]
DNC_TOOL_SCHEMA = [TOOL_SCHEMAS_BY_NAME["mark_do_not_call"]]
ORDER_TOOL_NAMES = {
    "set_order_item",
    "remove_order_item",
    "confirm_order",
    "get_order_summary",
}
CONFIRM_TOOL_SCHEMA = [TOOL_SCHEMAS_BY_NAME["confirm_order"]]

ORDER_VERBS = (
    "chahiye",
    "chahiy",
    "chaiye",
    "de do",
    "dedo",
    "de dijiye",
    "dijiye",
    "bhej",
    "bhejo",
    "add",
    "daal",
    "order kar",
    "order dena",
    "ऑर्डर",
    "चाहिए",
    "दीजिए",
    "भेज",
    "डाल",
)

PACK_HINT_RE = re.compile(
    r"\b(\d+(?:\.\d+)?)\s*(ml|millilitre|milliliter|l|litre|liter|g|gram|kg|kilogram)\b",
    re.IGNORECASE,
)
QTY_HINT_RE = re.compile(
    r"\b(\d{1,3})\s*(pack|packs|packet|packets|piece|pieces|bottle|bottles|box|boxes|carton|cartons)\b",
    re.IGNORECASE,
)
HINDI_NUMBERS = {
    "ek": 1,
    "do": 2,
    "teen": 3,
    "char": 4,
    "chaar": 4,
    "paanch": 5,
    "panch": 5,
    "chhe": 6,
    "chhah": 6,
    "saat": 7,
    "aath": 8,
    "nau": 9,
    "das": 10,
    "pandrah": 15,
    "bees": 20,
}


def looks_like_order_intent(text: str) -> bool:
    lowered = text.lower()
    if re.search(
        r"\b(box|boxes|carton|cartons|case|cases|dabba|dibbe|डिब्बा|डिब्बे)\b", lowered
    ) and not re.search(
        r"\b(pack|packs|packet|packets|piece|pieces|bottle|bottles|पैक|पैकेट|पीस)\b", lowered
    ):
        return False
    has_quantity = bool(re.search(r"\b\d{1,4}\b", lowered)) or bool(
        re.search(
            r"\b(ek|do|teen|char|chaar|paanch|panch|chhe|chhah|saat|aath|nau|das|pandrah|bees)\b",
            lowered,
        )
    )
    has_verb = any(verb in lowered for verb in ORDER_VERBS)
    return has_quantity and has_verb


REMOVAL_PHRASES = (
    "remove",
    "hatao",
    "hata do",
    "hata dijiye",
    "hata de",
    "nikal do",
    "nikalo",
    "nikal dijiye",
    "delete",
    "cancel the line",
    "cancel line",
    "drop the line",
    "line hata",
)


def looks_like_removal_intent(text: str) -> bool:
    lowered = text.lower()
    return any(phrase in lowered for phrase in REMOVAL_PHRASES)


def removal_product_query(text: str) -> str:
    cleaned = re.sub(
        r"\b(remove|delete|drop|hatao|hata|nikal|dijiye|de|do|line|lines|item|items|"
        r"from|the|current|draft|order|please)\b",
        " ",
        text,
        flags=re.IGNORECASE,
    )
    return re.sub(r"\s+", " ", cleaned).strip() or text


DNC_PHRASES = (
    "do not call",
    "don't call",
    "never call",
    "stop calling",
    "do-not-call",
    "dnc",
    "call mat karna",
    "dobara call mat",
    "phir call mat",
    "kabhi call mat",
    "phone mat karna",
)


def looks_like_dnc_request(text: str) -> bool:
    lowered = text.lower()
    return any(phrase in lowered for phrase in DNC_PHRASES)


def order_hints(text: str) -> dict[str, Any]:
    hints: dict[str, Any] = {}
    normalized = normalize_query_text(text)
    pack_match = PACK_HINT_RE.search(normalized)
    if pack_match is not None:
        hints["pack_size"] = pack_match.group(0)
    qty_match = QTY_HINT_RE.search(normalized)
    if qty_match is not None:
        hints["quantity_packs"] = int(qty_match.group(1))
    else:
        lowered = normalized.lower()
        for word, value in HINDI_NUMBERS.items():
            if re.search(rf"\b{word}\b", lowered):
                hints["quantity_packs"] = value
                break
        if "quantity_packs" not in hints:
            remainder = PACK_HINT_RE.sub(" ", normalized)
            numbers = re.findall(r"\b(\d{1,3})\b", remainder)
            if numbers:
                hints["quantity_packs"] = int(numbers[0])
    return hints


def looks_like_confirmation(text: str) -> bool:
    lowered = text.lower()
    negative = any(marker in lowered for marker in ("nahi", "nahin", "not ", "don't", "mat "))
    if negative:
        return False
    return any(
        marker in lowered
        for marker in (
            "confirm",
            "कन्फर्म",
            "haan theek",
            "haan sahi",
            "sahi hai",
            "theek hai",
            "place kar",
            "order kar do",
            "yes",
        )
    )


def last_assistant_asks_confirmation(history: list[dict[str, Any]]) -> bool:
    for message in reversed(history):
        if message.get("role") != "assistant" or not message.get("content"):
            continue
        content = str(message["content"]).lower()
        return any(
            marker in content
            for marker in ("confirm", "कन्फर्म", "kya main", "क्या मैं", "order kar doon")
        )
    return False


async def run_agent_turn(
    client: SarvamClient,
    *,
    ctx: TurnContext,
    session_factory: Any,
    history: list[dict[str, Any]],
    user_text: str,
    extra: dict[str, Any],
    system_note: str | None = None,
    on_tool: Any = None,
) -> tuple[str, list[dict[str, Any]]]:
    box_without_packs = _is_box_quantity_without_packs(user_text)
    messages: list[dict[str, Any]] = [
        {"role": "system", "content": system_prompt(ctx, extra)},
        *history[-16:],
    ]
    if system_note:
        messages.append({"role": "system", "content": system_note})
    messages.append({"role": "system", "content": language_enforcement_note(ctx.language_code)})
    messages.append({"role": "user", "content": user_text})
    if box_without_packs:
        messages.insert(
            len(messages) - 1,
            {
                "role": "system",
                "content": (
                    "The retailer said box/carton/case, not sellable packs. Do not call any "
                    "tool. Ask how many sellable packs are in one box and do not convert. "
                    "One short question only."
                ),
            },
        )
    used: list[dict[str, Any]] = []
    final_text = ""
    if box_without_packs or not ctx.language_confirmed:
        available_tools: list[dict[str, Any]] = []
    else:
        available_tools = [
            tool
            for tool in TOOL_SCHEMAS
            if not (
                (ctx.identity_verified and tool["function"]["name"] == "verify_identity")
                or (
                    ctx.preloaded is not None
                    and tool["function"]["name"] in {"get_retailer_profile", "get_purchase_history"}
                )
            )
        ]
        if not ctx.identity_verified:
            available_tools = [
                tool for tool in available_tools if tool["function"]["name"] not in ORDER_TOOL_NAMES
            ]
    force_dnc = ctx.language_confirmed and looks_like_dnc_request(user_text)
    force_confirm = (
        ctx.identity_verified
        and ctx.order_id is not None
        and looks_like_confirmation(user_text)
        and last_assistant_asks_confirmation(history)
        and not force_dnc
    )
    force_removal = (
        ctx.identity_verified
        and ctx.order_id is not None
        and looks_like_removal_intent(user_text)
        and not force_confirm
        and not force_dnc
    )
    force_order_capture = (
        ctx.identity_verified
        and looks_like_order_intent(user_text)
        and not force_confirm
        and not force_removal
        and not force_dnc
    )
    hints = order_hints(user_text)
    for iteration in range(8):
        if iteration == 0 and force_dnc:
            response = await client.chat(
                messages,
                DNC_TOOL_SCHEMA,
                tool_choice={
                    "type": "function",
                    "function": {"name": "mark_do_not_call"},
                },
                max_tokens=220,
            )
        elif iteration == 0 and force_confirm:
            response = await client.chat(
                messages,
                CONFIRM_TOOL_SCHEMA,
                tool_choice={
                    "type": "function",
                    "function": {"name": "confirm_order"},
                },
                max_tokens=220,
            )
        elif iteration == 0 and force_removal:
            response = await client.chat(
                messages,
                REMOVE_TOOL_SCHEMA,
                tool_choice={
                    "type": "function",
                    "function": {"name": "remove_order_item"},
                },
                max_tokens=220,
            )
        elif iteration == 0 and force_order_capture:
            response = await client.chat(
                messages,
                ORDER_TOOL_SCHEMA,
                tool_choice={
                    "type": "function",
                    "function": {"name": "set_order_item"},
                },
                max_tokens=220,
            )
        else:
            response = await client.chat(messages, available_tools)
        choices = response.get("choices") or []
        if not choices:
            raise RuntimeError("Chat provider returned no choices")
        message = choices[0].get("message") or {}
        tool_calls = message.get("tool_calls") or []
        messages.append(
            {
                "role": "assistant",
                "content": message.get("content"),
                **({"tool_calls": tool_calls} if tool_calls else {}),
            }
        )
        used.append(messages[-1])
        if tool_calls:
            for call in tool_calls:
                function = call.get("function") or {}
                name = str(function.get("name", ""))
                raw_args = function.get("arguments") or "{}"
                try:
                    args = json.loads(raw_args) if isinstance(raw_args, str) else raw_args
                except json.JSONDecodeError:
                    args = {}
                if not isinstance(args, dict):
                    args = {}
                if name == "set_order_item" and force_order_capture:
                    args.pop("sku_code", None)
                    if not args.get("product_query"):
                        args["product_query"] = user_text
                    if hints.get("pack_size"):
                        args["pack_size"] = hints["pack_size"]
                    if hints.get("quantity_packs"):
                        args["quantity_packs"] = hints["quantity_packs"]
                if name == "confirm_order" and force_confirm:
                    args["confirmation_text"] = user_text
                if name == "remove_order_item" and force_removal:
                    if not args.get("product_query"):
                        args["product_query"] = removal_product_query(user_text)
                    if hints.get("pack_size"):
                        args["pack_size"] = hints["pack_size"]
                if name == "mark_do_not_call" and force_dnc and not args.get("reason"):
                    args["reason"] = user_text
                result = await execute_tool(name, args, ctx, session_factory)
                tool_message = {
                    "role": "tool",
                    "tool_call_id": call.get("id", ""),
                    "content": json.dumps(result, ensure_ascii=False, default=str),
                }
                messages.append(tool_message)
                used.append(tool_message)
                if on_tool is not None:
                    await on_tool(name, result)
                if isinstance(result.get("stock"), dict):
                    available_tools = [
                        tool
                        for tool in available_tools
                        if tool["function"]["name"] != "get_inventory"
                    ]
                if ctx.end_requested:
                    final_text = ""
                    return final_text, used
            continue
        content = message.get("content")
        final_text = content.strip() if isinstance(content, str) else ""
        break

    if not final_text:
        if box_without_packs:
            final_text = (
                "आपने box बोला, लेकिन हम sellable packs में order लेते हैं। एक box में कितने packs हैं?"
                if ctx.language_code.startswith("hi")
                else "You said boxes, but we order in sellable packs. How many packs are in one box?"
            )
        elif ctx.order_id is not None:
            final_text = "I have updated the order. Should I read back the full summary?"
        else:
            final_text = "Sorry, I could not complete that. Let me arrange a callback for you."
    final_text = await enforce_reply_language(client, final_text, ctx.language_code)
    replaced = False
    for message in reversed(used):
        if message.get("role") == "assistant" and message.get("content"):
            message["content"] = final_text
            replaced = True
            break
    if not replaced:
        used.append({"role": "assistant", "content": final_text})
    return final_text, used


def detect_tts_language(text: str, default: str) -> str:
    script = detect_script_language(text)
    if script is not None:
        return script
    latin = len(re.findall(r"[A-Za-z]", text))
    if latin >= 3:
        return "en-IN"
    return default


def split_for_speech(text: str, max_chars: int = 45, first_chars: int | None = None) -> list[str]:
    normalized = re.sub(r"\s+", " ", text).strip()
    if not normalized:
        return []
    parts = re.split(r"(?<=[.!?।])\s+", normalized)
    chunks: list[str] = []
    current = ""
    for part in parts:
        if len(current) + len(part) + 1 <= max_chars:
            current = f"{current} {part}".strip()
        else:
            if current:
                chunks.append(current)
            current = part
    if current:
        chunks.append(current)

    final_chunks: list[str] = []
    for chunk in chunks:
        if len(chunk) <= max_chars:
            final_chunks.append(chunk)
            continue
        words = chunk.split()
        buffer = ""
        for word in words:
            if len(buffer) + len(word) + 1 <= max_chars:
                buffer = f"{buffer} {word}".strip()
            else:
                if buffer:
                    final_chunks.append(buffer)
                buffer = word
        if buffer:
            final_chunks.append(buffer)

    # A shorter first chunk reaches Bulbul sooner, so the retailer hears the
    # start of the reply while later chunks are still being synthesised.
    if first_chars and final_chunks and len(final_chunks[0]) > first_chars:
        words = final_chunks[0].split()
        prefix = ""
        split_index = 0
        for index, word in enumerate(words):
            candidate = f"{prefix} {word}".strip()
            if not prefix or len(candidate) <= first_chars:
                prefix = candidate
                split_index = index + 1
            else:
                break
        if 0 < split_index < len(words):
            final_chunks[0:1] = [
                " ".join(words[:split_index]),
                " ".join(words[split_index:]),
            ]
    return final_chunks
