from __future__ import annotations

from pathlib import Path

from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.shapes import MSO_CONNECTOR, MSO_SHAPE
from pptx.enum.text import MSO_ANCHOR, PP_ALIGN
from pptx.util import Inches, Pt

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "docs" / "presentation"
OUT.mkdir(parents=True, exist_ok=True)

INK = RGBColor(0x0B, 0x0B, 0x0C)
PAPER = RGBColor(0xF7, 0xF6, 0xF3)
CARD = RGBColor(0xFF, 0xFF, 0xFF)
MUTED = RGBColor(0x5F, 0x5F, 0x5F)
LINE = RGBColor(0xD8, 0xD4, 0xCC)
AMBER = RGBColor(0xB4, 0x53, 0x09)
GREEN = RGBColor(0x04, 0x78, 0x57)
SOFT = RGBColor(0xEE, 0xEC, 0xE6)

FONT = "Arial"


def text(
    slide,
    x,
    y,
    w,
    h,
    value,
    *,
    size=14,
    bold=False,
    color=INK,
    align=PP_ALIGN.LEFT,
    valign=MSO_ANCHOR.TOP,
    margin=0,
):
    box = slide.shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(h))
    frame = box.text_frame
    frame.word_wrap = True
    frame.vertical_anchor = valign
    frame.margin_left = Inches(margin)
    frame.margin_right = Inches(margin)
    frame.margin_top = Inches(margin)
    frame.margin_bottom = Inches(margin)
    paragraph = frame.paragraphs[0]
    for index, line in enumerate(value.split("\n")):
        if index == 0:
            paragraph = frame.paragraphs[0]
        else:
            paragraph = frame.add_paragraph()
        if not line:
            paragraph.text = " "
            continue
        paragraph.text = line
        paragraph.alignment = align
        run = paragraph.runs[0]
        run.font.name = FONT
        run.font.size = Pt(size)
        run.font.bold = bold
        run.font.color.rgb = color
    return box


def bullets(slide, x, y, w, h, items, *, size=12, color=INK, space=6):
    box = slide.shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(h))
    frame = box.text_frame
    frame.word_wrap = True
    frame.margin_left = 0
    frame.margin_right = 0
    frame.margin_top = 0
    frame.margin_bottom = 0
    for index, item in enumerate(items):
        paragraph = frame.paragraphs[0] if index == 0 else frame.add_paragraph()
        paragraph.text = item
        paragraph.space_after = Pt(space)
        paragraph.level = 0
        run = paragraph.runs[0]
        run.font.name = FONT
        run.font.size = Pt(size)
        run.font.color.rgb = color
        paragraph.line_spacing = 1.05
    return box


def rule(slide, x, y, w, color=LINE, height=0.012):
    slide.shapes.add_connector(
        MSO_CONNECTOR.STRAIGHT,
        Inches(x),
        Inches(y),
        Inches(x + w),
        Inches(y + height),
    ).line.color.rgb = color


def card(slide, x, y, w, h, fill=CARD, border=LINE):
    shape = slide.shapes.add_shape(
        MSO_SHAPE.ROUNDED_RECTANGLE, Inches(x), Inches(y), Inches(w), Inches(h)
    )
    shape.fill.solid()
    shape.fill.fore_color.rgb = fill
    shape.line.color.rgb = border
    shape.line.width = Pt(0.8)
    shape.adjustments[0] = 0.06
    return shape


def slide_base(prs, *, dark=False):
    slide = prs.slides.add_slide(prs.slide_layouts[6])
    background = slide.background.fill
    background.solid()
    background.fore_color.rgb = INK if dark else PAPER
    return slide


def footer(slide, number: int, *, dark=False):
    color = RGBColor(0xB5, 0xB5, 0xB5) if dark else MUTED
    text(
        slide,
        0.62,
        7.12,
        9.5,
        0.22,
        "MARICO · Intelligent Sales OS · synthetic data · prototype",
        size=8,
        color=color,
    )
    text(slide, 12.1, 7.12, 0.6, 0.22, f"{number:02d}", size=8, color=color, align=PP_ALIGN.RIGHT)


def header(slide, kicker: str, title: str, *, dark=False):
    color = RGBColor(0xB5, 0xB5, 0xB5) if dark else MUTED
    text(slide, 0.62, 0.42, 12.0, 0.24, kicker.upper(), size=8, bold=True, color=color)
    text(slide, 0.62, 0.68, 12.0, 0.55, title, size=25, bold=True, color=RGBColor(0xFF, 0xFF, 0xFF) if dark else INK)
    rule(slide, 0.62, 1.28, 12.1, color=RGBColor(0x3A, 0x3A, 0x3A) if dark else LINE)


def notes(slide, value: str):
    slide.notes_slide.notes_text_frame.text = value


def make_solution_deck() -> Path:
    prs = Presentation()
    prs.slide_width = Inches(13.333)
    prs.slide_height = Inches(7.5)

    # 1 — title / thesis
    slide = slide_base(prs, dark=True)
    text(slide, 0.72, 0.66, 11.8, 0.25, "MARICO · AI SALES TRANSFORMATION TASKFORCE", size=9, bold=True, color=RGBColor(0xB5, 0xB5, 0xB5))
    text(slide, 0.72, 1.35, 11.5, 2.0, "An AI telecaller that can\nclose an order.", size=44, bold=True, color=RGBColor(0xFF, 0xFF, 0xFF))
    text(
        slide,
        0.72,
        3.45,
        10.8,
        1.0,
        "Language choice → identity → discovery → stocked, pack-level order → explicit confirmation.",
        size=17,
        color=RGBColor(0xE4, 0xE2, 0xDC),
    )
    stats = [
        ("94", "backend tests pass"),
        ("6/6", "LLM behaviour evals"),
        ("11", "voice languages"),
        ("4", "live-verified"),
    ]
    x = 0.72
    for value, label in stats:
        card(slide, x, 4.9, 2.76, 1.05, fill=RGBColor(0x17, 0x17, 0x19), border=RGBColor(0x33, 0x33, 0x36))
        text(slide, x + 0.2, 5.06, 2.3, 0.45, value, size=20, bold=True, color=RGBColor(0xFF, 0xFF, 0xFF))
        text(slide, x + 0.2, 5.5, 2.3, 0.25, label, size=8, color=RGBColor(0xB5, 0xB5, 0xB5))
        x += 2.95
    text(
        slide,
        0.72,
        6.45,
        11.8,
        0.35,
        "Browser voice today; Twilio inbound/outbound adapter and local media-bridge smoke in the repo. No live PSTN call is claimed.",
        size=9,
        color=RGBColor(0xB5, 0xB5, 0xB5),
    )
    footer(slide, 1, dark=True)
    notes(
        slide,
        "Open with the thesis: this is not an IVR or a chat wrapper. The agent must identify the retailer, speak their language, use their history, check distributor stock, capture sellable packs, read back and confirm an order. The hard part is deterministic business truth, not the demo.",
    )

    # 2 — architecture
    slide = slide_base(prs)
    header(slide, "Solution architecture", "Deterministic core, provider adapters at the edges")
    # channel boxes
    card(slide, 0.62, 1.55, 2.0, 0.72, fill=SOFT)
    text(slide, 0.78, 1.72, 1.7, 0.3, "Browser mic / Twilio DID", size=9, bold=True, color=INK)
    arrow = slide.shapes.add_shape(MSO_SHAPE.RIGHT_ARROW, Inches(2.72), Inches(1.8), Inches(0.35), Inches(0.2))
    arrow.fill.solid(); arrow.fill.fore_color.rgb = LINE; arrow.line.fill.background()
    card(slide, 3.15, 1.55, 2.55, 0.72, fill=SOFT)
    text(slide, 3.3, 1.63, 2.3, 0.55, "Voice gateway\nWebSocket · VAD · barge-in · μ-law", size=8.5, color=INK)
    arrow = slide.shapes.add_shape(MSO_SHAPE.RIGHT_ARROW, Inches(5.8), Inches(1.8), Inches(0.35), Inches(0.2))
    arrow.fill.solid(); arrow.fill.fore_color.rgb = LINE; arrow.line.fill.background()
    card(slide, 6.23, 1.55, 2.65, 0.72, fill=SOFT)
    text(slide, 6.38, 1.63, 2.4, 0.55, "Agent runtime\nSarvam STT · LLM + tools · streaming TTS", size=8.5, color=INK)
    # core
    core = card(slide, 0.62, 2.62, 8.25, 2.25, fill=INK, border=INK)
    text(slide, 0.85, 2.8, 7.8, 0.3, "Deterministic sales domain", size=13, bold=True, color=RGBColor(0xFF, 0xFF, 0xFF))
    text(
        slide,
        0.85,
        3.18,
        7.7,
        0.55,
        "retailer · catalogue · pack identity · inventory snapshot · draft order · confirmation hash · DNC · callbacks · campaigns",
        size=9.5,
        color=RGBColor(0xDD, 0xDB, 0xD5),
    )
    text(slide, 0.85, 3.85, 3.6, 0.25, "PostgreSQL · Redis · outbox · audit · idempotency", size=8.5, color=RGBColor(0xB5, 0xB5, 0xB5))
    text(slide, 0.85, 4.25, 7.4, 0.3, "The LLM interprets language and chooses tools. It cannot set price, stock, pack identity, totals, confirmation or suppression.", size=9, color=RGBColor(0xFF, 0xFF, 0xFF))
    # integration strip
    card(slide, 0.62, 5.1, 8.25, 0.6, fill=CARD)
    text(slide, 0.82, 5.24, 7.9, 0.25, "Adapters:  Twilio Media Streams  ·  Sarvam  ·  OMS (simulated)  ·  distributor inventory / price", size=9, color=MUTED)
    # decision card
    card(slide, 9.2, 1.55, 3.55, 4.15, fill=CARD)
    text(slide, 9.42, 1.72, 3.1, 0.25, "DECISIONS", size=8, bold=True, color=AMBER)
    bullets(
        slide,
        9.42,
        2.05,
        3.1,
        3.4,
        [
            "Modular monolith for transactional order truth; voice runners can scale out.",
            "Ports & adapters isolate Twilio, Sarvam and OMS; REST TTS is the fallback.",
            "Outbox + idempotency make side effects replay-safe.",
            "Least-loaded DB routing and per-agent ceilings before any external LB.",
            "No live PSTN claim: the bridge is local-smoke tested, carrier pending.",
        ],
        size=8.8,
        space=8,
    )
    text(
        slide,
        0.62,
        5.95,
        12.1,
        0.75,
        "Tradeoff: consistency and delivery speed now; service extraction, multi-region routing and live inventory are deferred until the pilot proves the loop.",
        size=9.5,
        color=AMBER,
    )
    footer(slide, 2)
    notes(
        slide,
        "Walk the diagram left to right. The LLM is not the system of record. Price, pack, stock, confirmation and DNC are backend functions. That is why the agent cannot invent an order. Ports and adapters let us swap Twilio or Sarvam without rewriting the domain. The tradeoff is a modular monolith now for transactional consistency; we extract voice runners when concurrency demands it.",
    )

    # 3 — stack
    slide = slide_base(prs)
    header(slide, "Technology stack and integrations", "Small surface area, explicit contracts")
    cards = [
        ("VOICE & AI", "Sarvam Saaras v4 STT · sarvam-105b · Bulbul v3\nstreaming PCM · REST fallback · barge-in · language choice"),
        ("APPLICATION", "FastAPI · SQLAlchemy 2 async · Alembic · Pydantic v2\nNext.js 16 · React 19 · TypeScript · Tailwind"),
        ("DATA & RELIABILITY", "PostgreSQL 16 · Redis 7 · outbox · idempotency\nimmutable inventory snapshots · audit · tenant isolation"),
        ("OPERATIONS", "Prometheus metrics · rate limiting · worker process\nCI: Ruff · Mypy · 94 tests · OpenAPI diff · frontend build"),
    ]
    positions = [(0.62, 1.55), (6.65, 1.55), (0.62, 3.05), (6.65, 3.05)]
    for (x, y), (title, body) in zip(positions, cards):
        card(slide, x, y, 5.85, 1.3)
        text(slide, x + 0.2, y + 0.17, 5.4, 0.22, title, size=8.5, bold=True, color=AMBER)
        text(slide, x + 0.2, y + 0.45, 5.45, 0.7, body, size=9.5, color=INK)
    # integrations
    card(slide, 0.62, 4.6, 12.1, 1.25, fill=INK, border=INK)
    text(slide, 0.85, 4.78, 11.6, 0.22, "KEY INTEGRATIONS", size=8, bold=True, color=RGBColor(0xB5, 0xB5, 0xB5))
    text(
        slide,
        0.85,
        5.08,
        11.6,
        0.6,
        "Retailer master  ·  product / sellable pack master  ·  1,000 purchase rows  ·  distributor stock snapshot  ·  draft / confirmed order  ·  OMS (simulated)  ·  DNC  ·  callbacks  ·  DID registry  ·  agent pool",
        size=10,
        color=RGBColor(0xFF, 0xFF, 0xFF),
    )
    text(
        slide,
        0.62,
        6.0,
        12.1,
        0.6,
        "Deliberately not invented: GST rate, live distributor stock, distributor legal names, dialable retailer phone numbers. These require an authoritative source or a business decision.",
        size=9.5,
        color=MUTED,
    )
    footer(slide, 3)
    notes(
        slide,
        "The stack is deliberately boring where trust matters: Postgres, typed services, migrations, audit. The AI is concentrated in the voice and language layer. Integrations are explicit: master data, pack catalogue, history, snapshot stock, order and OMS. We do not invent GST, live stock, distributor names or phone numbers; the brief and the data do not provide them.",
    )

    # 4 — FR / NFR / tradeoffs
    slide = slide_base(prs)
    header(slide, "Prioritized requirements", "What we built first — and what we refused to fake")
    table_shape = slide.shapes.add_table(2, 3, Inches(0.62), Inches(1.55), Inches(12.05), Inches(1.55))
    table = table_shape.table
    table.rows[0].height = Inches(0.4)
    table.rows[1].height = Inches(1.1)
    widths = [3.0, 4.6, 4.45]
    for index, width in enumerate(widths):
        table.columns[index].width = Inches(width)
    headings = ["P0 — demo truth", "P1 — operate a pilot", "Deferred — needs data / contract"]
    rows = [
        (
            "Voice · identity · language\nhistory · stock · pack capture\nread-back · confirmation\nstructured order · DNC · callbacks",
            "Campaigns · DID registry · agent routing\noutbound consent · callback retry\nreschedule / attempts · metrics · worker\nrate limits · WebSocket ticket",
            "Live inventory · GST · distributor names\nreal OMS · SIP warm transfer\nunattended auto-dial · 100-call carrier test\nmulti-region · recording policy",
        ),
    ]
    for column, heading in enumerate(headings):
        cell = table.cell(0, column)
        cell.text = heading
        cell.fill.solid(); cell.fill.fore_color.rgb = INK
        cell.text_frame.paragraphs[0].runs[0].font.color.rgb = RGBColor(0xFF, 0xFF, 0xFF)
        cell.text_frame.paragraphs[0].runs[0].font.size = Pt(9)
        cell.text_frame.paragraphs[0].runs[0].font.bold = True
        cell.text_frame.paragraphs[0].runs[0].font.name = FONT
    for column, body in enumerate(rows[0]):
        cell = table.cell(1, column)
        cell.text = body
        cell.fill.solid(); cell.fill.fore_color.rgb = CARD
        for paragraph in cell.text_frame.paragraphs:
            for run in paragraph.runs:
                run.font.name = FONT
                run.font.size = Pt(9)
                run.font.color.rgb = INK
    # tradeoff cards
    text(slide, 0.62, 3.5, 12.0, 0.22, "TRADEOFFS WE MADE EXPLICIT", size=8, bold=True, color=AMBER)
    tradeoffs = [
        ("Deterministic rules vs LLM autonomy", "Correctness and audit over fluent improvisation."),
        ("Streaming TTS vs REST", "Latency over complexity; REST fallback remains."),
        ("Browser vs PSTN", "Cheap, safe demo now; carrier adapter ready, no claim."),
        ("Snapshot vs live stock", "No false promise; freshness needs a contract."),
        ("Monolith vs services", "Consistency and speed now; extract runners later."),
        ("Consent / quiet hours vs conversion", "Compliance before short-term dials."),
    ]
    x = 0.62
    for index, (title, body) in enumerate(tradeoffs):
        card(slide, x, 3.8, 1.92, 1.95)
        text(slide, x + 0.13, 3.93, 1.66, 0.55, title, size=8.3, bold=True, color=INK)
        text(slide, x + 0.13, 4.55, 1.66, 0.85, body, size=7.8, color=MUTED)
        x += 2.0
    text(slide, 0.62, 6.05, 12.0, 0.25, "The LLM interprets; the backend decides. Every critical action is audited and replay-safe.", size=9, color=MUTED)
    footer(slide, 4)
    notes(
        slide,
        "This is the priority argument. P0 is the truth loop; P1 is what an operator needs at pilot; deferred is what cannot be done honestly without carrier, OMS, GST or live inventory data. The tradeoffs are the senior part: we chose correctness, audit and safety over a flashier demo. The LLM is deliberately not the system of record.",
    )

    # 5 — business impact
    slide = slide_base(prs)
    header(slide, "Business impact and pilot", "Measure the funnel, not the demo")
    funnel = ["Coverage", "Connect", "Conversation", "Draft", "Confirmed", "Repeat"]
    x = 0.62
    for index, label in enumerate(funnel):
        width = 1.92
        card(slide, x, 1.55, width, 0.62, fill=INK if index in {3, 4} else CARD)
        text(slide, x + 0.1, 1.72, width - 0.2, 0.25, label, size=9.5, bold=True, color=RGBColor(0xFF, 0xFF, 0xFF) if index in {3, 4} else INK, align=PP_ALIGN.CENTER)
        if index < len(funnel) - 1:
            arrow = slide.shapes.add_shape(MSO_SHAPE.RIGHT_ARROW, Inches(x + width + 0.02), Inches(1.76), Inches(0.12), Inches(0.18))
            arrow.fill.solid(); arrow.fill.fore_color.rgb = LINE; arrow.line.fill.background()
        x += width + 0.16
    # levers
    card(slide, 0.62, 2.45, 6.0, 2.45)
    text(slide, 0.82, 2.62, 5.6, 0.22, "IMPACT LEVERS", size=8, bold=True, color=AMBER)
    bullets(
        slide,
        0.82,
        2.95,
        5.55,
        1.75,
        [
            "Coverage: parallel calls, 24x7, no human queue for every retailer.",
            "Conversion: identity, language and stock truth reduce failed conversations.",
            "AOV / assortment: one consent-based cross-sell from history, measured.",
            "Cost per order: telephony + STT + LLM + TTS + infra vs human cost.",
            "Recovery: busy/no-answer becomes a due callback, not a lost lead.",
        ],
        size=9.5,
        space=5,
    )
    # economics
    card(slide, 6.85, 2.45, 5.87, 2.45, fill=INK, border=INK)
    text(slide, 7.05, 2.62, 5.5, 0.22, "UNIT ECONOMICS — A MODEL, NOT A CLAIM", size=8, bold=True, color=RGBColor(0xB5, 0xB5, 0xB5))
    text(
        slide,
        7.05,
        2.95,
        5.45,
        1.65,
        "Cost per confirmed order =\n(telephony min × rate) + (STT min × rate)\n+ LLM tokens + TTS characters + infra\n+ human exception / escalation\n\nRun the pilot before quoting a number.",
        size=9.5,
        color=RGBColor(0xFF, 0xFF, 0xFF),
    )
    # pilot
    card(slide, 0.62, 5.15, 12.1, 1.35)
    text(slide, 0.82, 5.3, 11.7, 0.22, "PILOT DESIGN — 4 WEEKS, THEN GATE", size=8, bold=True, color=AMBER)
    text(
        slide,
        0.82,
        5.62,
        3.9,
        0.7,
        "1 distributor · 2 languages · 5,000 retailers\nA/B against human calling; same window.",
        size=9,
        color=INK,
    )
    text(
        slide,
        4.95,
        5.62,
        3.7,
        0.7,
        "Gates: connect rate · confirmation rate\nAOV · assortment · cost/order · complaints.",
        size=9,
        color=INK,
    )
    text(
        slide,
        8.85,
        5.62,
        3.6,
        0.7,
        "Only claim results measured in the pilot.\nNo invented improvement percentages.",
        size=9,
        color=AMBER,
    )
    text(
        slide,
        0.62,
        6.65,
        12.0,
        0.25,
        "Next 90 days: live DID and carrier test · consent-gated outbound · streaming STT · OMS contract · inventory and GST decisions.",
        size=8.5,
        color=MUTED,
    )
    footer(slide, 5)
    notes(
        slide,
        "Do not quote a conversion lift or cost saving we have not measured. Present the funnel and the measurement plan. The prototype already produces the events: call sessions, drafts, confirmations, stock-outs, callbacks and tool failures. The pilot compares those against a human baseline. The unit economics is a formula with vendor and human inputs, not a made-up number.",
    )

    path = OUT / "MARICO_Solution_Presentation.pptx"
    prs.save(path)
    return path


def make_scalability_deck() -> Path:
    prs = Presentation()
    prs.slide_width = Inches(13.333)
    prs.slide_height = Inches(7.5)

    # 1 — scale math
    slide = slide_base(prs)
    header(slide, "Scalability approach · 1 of 3", "5 lakh calls/day is a queueing and provider-capacity problem")
    # math cards
    math_cards = [
        ("500,000", "calls / day"),
        ("10 h", "calling window"),
        ("3 min", "average call"),
        ("2,500", "concurrent average"),
        ("5,000", "peak at 2×"),
        ("13.9", "calls / second"),
    ]
    x = 0.62
    for value, label in math_cards:
        card(slide, x, 1.55, 1.92, 0.95)
        text(slide, x + 0.12, 1.65, 1.7, 0.4, value, size=17, bold=True, color=INK)
        text(slide, x + 0.12, 2.08, 1.7, 0.22, label, size=8, color=MUTED)
        x += 2.0
    # flow
    flow = [
        ("Campaign scheduler", "quotas · windows · consent"),
        ("Sharded queue", "region · distributor · language"),
        ("Stateless runners", "Redis session ownership"),
        ("Provider pools", "Twilio / Sarvam / LLM"),
        ("Partitioned data", "Postgres + read replicas"),
    ]
    x = 0.62
    for index, (title, body) in enumerate(flow):
        card(slide, x, 2.9, 2.25, 1.15, fill=INK if index == 2 else CARD, border=INK if index == 2 else LINE)
        text(slide, x + 0.14, 3.05, 1.95, 0.35, title, size=9.5, bold=True, color=RGBColor(0xFF, 0xFF, 0xFF) if index == 2 else INK)
        text(slide, x + 0.14, 3.42, 1.95, 0.4, body, size=8, color=RGBColor(0xDD, 0xDB, 0xD5) if index == 2 else MUTED)
        if index < len(flow) - 1:
            arrow = slide.shapes.add_shape(MSO_SHAPE.RIGHT_ARROW, Inches(x + 2.28), Inches(3.35), Inches(0.12), Inches(0.2))
            arrow.fill.solid(); arrow.fill.fore_color.rgb = LINE; arrow.line.fill.background()
        x += 2.4
    # controls
    card(slide, 0.62, 4.4, 6.0, 1.9)
    text(slide, 0.82, 4.55, 5.5, 0.22, "CONTROLS THAT KEEP IT STABLE", size=8, bold=True, color=AMBER)
    bullets(
        slide,
        0.82,
        4.85,
        5.5,
        1.25,
        [
            "Per-tenant, per-agent and provider quotas; 429 / busy before overload.",
            "Backpressure, circuit breakers, dead-letter queues, replay-safe attempts.",
            "p95 connect, queue wait, tool success and cost/order as SLOs.",
        ],
        size=9.2,
        space=6,
    )
    card(slide, 6.85, 4.4, 5.87, 1.9, fill=INK, border=INK)
    text(slide, 7.05, 4.55, 5.5, 0.22, "TRADEOFF", size=8, bold=True, color=RGBColor(0xB5, 0xB5, 0xB5))
    text(
        slide,
        7.05,
        4.9,
        5.45,
        1.2,
        "Async queue + stateless runners buy burst tolerance and independent scaling; they add eventual consistency and orchestration cost. Start single-region with partitioned tables, split regions when latency or residency demands it.",
        size=9.5,
        color=RGBColor(0xFF, 0xFF, 0xFF),
    )
    text(slide, 0.62, 6.55, 12.0, 0.25, "At 5 lakh calls/day the binding constraints are provider concurrency and cost/minute — not the database alone.", size=9, color=MUTED)
    footer(slide, 1)
    notes(
        slide,
        "Do the arithmetic in the room: 500k calls over a 10-hour window with a 3-minute average is about 2,500 concurrent calls on average and 5,000 at peak. That is a queueing and provider-contract problem. The architecture separates scheduling, runners, providers and data so each scales on its own constraint.",
    )

    # 2 — language / distributor edge
    slide = slide_base(prs)
    header(slide, "Scalability approach · 2 of 3", "Scale the language and distributor edge — keep one core")
    cols = [
        ("LANGUAGE", [
            "11 Bulbul voices; 4 live-verified; language choice at answer.",
            "Explicit switch + stable after confirmation; script detection.",
            "Per-language prompt, pronunciation and QA packs; human fallback.",
            "Measure ASR accuracy per accent; do not promise unverified voices.",
        ]),
        ("DISTRIBUTOR", [
            "Adapter per distributor: inventory, price, order acknowledgement.",
            "Snapshot freshness contract; never call dated stock live.",
            "Idempotent order IDs; replay-safe OMS acknowledgement.",
            "Regional catalogue and pack differences behind the same domain API.",
        ]),
        ("COMPLIANCE & OPS", [
            "DNC and consent rechecked at dial; quiet hours per region.",
            "Audit, retention, data residency and recording policy.",
            "SIP / human handoff and escalation ownership per market.",
            "Runbooks, on-call and provider failover.",
        ]),
    ]
    x = 0.62
    for title, items in cols:
        card(slide, x, 1.55, 3.95, 2.55)
        text(slide, x + 0.22, 1.7, 3.5, 0.25, title, size=8.5, bold=True, color=AMBER)
        bullets(slide, x + 0.22, 2.0, 3.5, 1.9, items, size=9.0, space=7)
        x += 4.1
    card(slide, 0.62, 4.35, 5.95, 1.65)
    text(slide, 0.82, 4.5, 5.5, 0.22, "STANDARDIZE", size=8, bold=True, color=AMBER)
    text(
        slide,
        0.82,
        4.82,
        5.45,
        0.95,
        "Domain truth · confirmation · DNC · audit · tool contracts · order schema · language-choice state machine",
        size=9.2,
        color=INK,
    )
    card(slide, 6.85, 4.35, 5.87, 1.65, fill=INK, border=INK)
    text(slide, 7.05, 4.5, 5.5, 0.22, "LOCALIZE", size=8, bold=True, color=RGBColor(0xB5, 0xB5, 0xB5))
    text(
        slide,
        7.05,
        4.82,
        5.45,
        0.95,
        "Language pack · distributor adapter · catalogue / pack differences · compliance window · regional ops runbook",
        size=9.2,
        color=RGBColor(0xFF, 0xFF, 0xFF),
    )
    text(
        slide,
        0.62,
        6.35,
        12.1,
        0.45,
        "Standard conversation core + local adapters. Do not fork the agent logic per state, language or distributor; fork the data and compliance edges.",
        size=9.5,
        color=INK,
    )
    footer(slide, 2)
    notes(
        slide,
        "The core stays one product. Language, distributor and compliance are edges with tests and ownership. That is how you go from two languages and one distributor to many without a separate codebase per market.",
    )

    # 3 — rollout / economics
    slide = slide_base(prs)
    header(slide, "Scalability approach · 3 of 3", "Roll out in gates; prove economics before adding capacity")
    phases = [
        ("PILOT", "5,000 retailers\n1 distributor · 2 languages\n4 weeks · human A/B"),
        ("CLUSTER", "50,000 retailers\n10 distributors · 4 languages\nregional queues · provider mix"),
        ("NATIONAL", "5 lakh retailers/day\nmulti-region · 11 languages\ncarrier + OMS contracts"),
    ]
    x = 0.62
    for index, (title, body) in enumerate(phases):
        card(slide, x, 1.55, 3.95, 1.55, fill=INK if index == 2 else CARD, border=INK if index == 2 else LINE)
        text(slide, x + 0.22, 1.72, 3.5, 0.22, title, size=8.5, bold=True, color=RGBColor(0xB5, 0xB5, 0xB5) if index == 2 else AMBER)
        text(slide, x + 0.22, 2.02, 3.5, 0.9, body, size=9, color=RGBColor(0xFF, 0xFF, 0xFF) if index == 2 else INK)
        x += 4.1
    # gates and economics
    card(slide, 0.62, 3.45, 6.0, 2.35)
    text(slide, 0.82, 3.6, 5.5, 0.22, "GATES BETWEEN PHASES", size=8, bold=True, color=AMBER)
    bullets(
        slide,
        0.82,
        3.92,
        5.5,
        1.6,
        [
            "Connect, confirmation and AOV vs the human baseline.",
            "Cost per confirmed order; escalation and complaint rate.",
            "p95 latency, tool success, queue wait, DNC compliance.",
            "Only scale the next phase when the gate is met.",
        ],
        size=9.2,
        space=6,
    )
    card(slide, 6.85, 3.45, 5.87, 2.35, fill=INK, border=INK)
    text(slide, 7.05, 3.6, 5.5, 0.22, "COST LEVERS", size=8, bold=True, color=RGBColor(0xB5, 0xB5, 0xB5))
    text(
        slide,
        7.05,
        3.95,
        5.45,
        1.55,
        "Telephony minutes · STT minutes · LLM tokens · TTS characters · infra\n\nShort turns, streaming, caching, model routing, barge-in, provider mix and human-exception design are the levers. Measure cost per confirmed order, not cost per call.",
        size=9.2,
        color=RGBColor(0xFF, 0xFF, 0xFF),
    )
    text(slide, 0.62, 5.98, 12.1, 0.75, "Risks: carrier quality and caller ID · ASR accents · hallucination · inventory freshness · consent / TRAI · OMS contract. Mitigations: multi-provider, language QA, deterministic tools + audit, freshness contract, gates, adapter contract.", size=9, color=MUTED)
    text(slide, 0.62, 6.65, 12.1, 0.25, "Ask: a telephony sandbox, distributor data contracts, and decisions on GST, live inventory and distributor identity.", size=9, color=AMBER)
    footer(slide, 3)
    notes(
        slide,
        "Close with the ask. We are not asking to go national on day one. We are asking for a telephony sandbox and data contracts so the pilot can measure the gates. Scale capacity only when the gate is met.",
    )

    path = OUT / "MARICO_Scalability_Approach.pptx"
    prs.save(path)
    return path


if __name__ == "__main__":
    print(make_solution_deck())
    print(make_scalability_deck())
