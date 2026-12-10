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
RED = RGBColor(0xB9, 0x1C, 0x1C)
SOFT = RGBColor(0xEE, 0xEC, 0xE6)
DARK_CARD = RGBColor(0x17, 0x17, 0x19)
DARK_LINE = RGBColor(0x33, 0x33, 0x36)
WHITE = RGBColor(0xFF, 0xFF, 0xFF)
DIM = RGBColor(0xB5, 0xB5, 0xB5)
BODY_DARK = RGBColor(0xDD, 0xDB, 0xD5)

FONT = "Arial"


# ---------------------------------------------------------------------------
# primitives
# ---------------------------------------------------------------------------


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
    spacing=1.0,
):
    box = slide.shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(h))
    frame = box.text_frame
    frame.word_wrap = True
    frame.vertical_anchor = valign
    frame.margin_left = Inches(margin)
    frame.margin_right = Inches(margin)
    frame.margin_top = Inches(margin)
    frame.margin_bottom = Inches(margin)
    for index, line in enumerate(str(value).split("\n")):
        paragraph = frame.paragraphs[0] if index == 0 else frame.add_paragraph()
        paragraph.alignment = align
        paragraph.line_spacing = spacing
        if not line:
            paragraph.text = " "
            continue
        paragraph.text = line
        run = paragraph.runs[0]
        run.font.name = FONT
        run.font.size = Pt(size)
        run.font.bold = bold
        run.font.color.rgb = color
    return box


def bullets(slide, x, y, w, h, items, *, size=11, color=INK, space=5, leading=1.05):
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
        paragraph.line_spacing = leading
        run = paragraph.runs[0]
        run.font.name = FONT
        run.font.size = Pt(size)
        run.font.color.rgb = color
    return box


def rule(slide, x, y, w, color=LINE, height=0.012):
    slide.shapes.add_connector(
        MSO_CONNECTOR.STRAIGHT,
        Inches(x),
        Inches(y),
        Inches(x + w),
        Inches(y + height),
    ).line.color.rgb = color


def card(slide, x, y, w, h, fill=CARD, border=LINE, radius=0.06):
    shape = slide.shapes.add_shape(
        MSO_SHAPE.ROUNDED_RECTANGLE, Inches(x), Inches(y), Inches(w), Inches(h)
    )
    shape.fill.solid()
    shape.fill.fore_color.rgb = fill
    shape.line.color.rgb = border
    shape.line.width = Pt(0.75)
    shape.adjustments[0] = radius
    return shape


def arrow(slide, x, y, w=0.26, h=0.16, color=LINE):
    shape = slide.shapes.add_shape(MSO_SHAPE.RIGHT_ARROW, Inches(x), Inches(y), Inches(w), Inches(h))
    shape.fill.solid()
    shape.fill.fore_color.rgb = color
    shape.line.fill.background()


def down_arrow(slide, x, y, w=0.16, h=0.2, color=LINE):
    shape = slide.shapes.add_shape(MSO_SHAPE.DOWN_ARROW, Inches(x), Inches(y), Inches(w), Inches(h))
    shape.fill.solid()
    shape.fill.fore_color.rgb = color
    shape.line.fill.background()


def badge(slide, x, y, w, h, label, *, fill=SOFT, color=MUTED, size=7):
    card(slide, x, y, w, h, fill=fill, border=fill, radius=0.3)
    text(slide, x, y + 0.03, w, h - 0.04, label, size=size, bold=True, color=color, align=PP_ALIGN.CENTER)


def slide_base(prs, *, dark=False):
    slide = prs.slides.add_slide(prs.slide_layouts[6])
    background = slide.background.fill
    background.solid()
    background.fore_color.rgb = INK if dark else PAPER
    return slide


def footer(slide, number: int, *, dark=False):
    color = DIM if dark else MUTED
    text(
        slide,
        0.62,
        7.1,
        10.4,
        0.22,
        "MARICO · Intelligent Sales OS · synthetic data · browser voice prototype",
        size=8,
        color=color,
    )
    text(slide, 12.0, 7.1, 0.7, 0.22, f"{number:02d}", size=8, color=color, align=PP_ALIGN.RIGHT)


def header(slide, kicker: str, title: str, *, dark=False):
    color = DIM if dark else MUTED
    text(slide, 0.62, 0.4, 12.0, 0.22, kicker.upper(), size=8, bold=True, color=color)
    text(
        slide,
        0.62,
        0.64,
        12.1,
        0.5,
        title,
        size=23,
        bold=True,
        color=WHITE if dark else INK,
    )
    rule(slide, 0.62, 1.2, 12.1, color=DARK_LINE if dark else LINE)


def notes(slide, value: str):
    slide.notes_slide.notes_text_frame.text = value


# ---------------------------------------------------------------------------
# tables
# ---------------------------------------------------------------------------


def cell_text(cell, value, *, size=8, bold=False, color=INK, align=PP_ALIGN.LEFT):
    frame = cell.text_frame
    frame.word_wrap = True
    frame.margin_left = Inches(0.06)
    frame.margin_right = Inches(0.06)
    frame.margin_top = Inches(0.03)
    frame.margin_bottom = Inches(0.03)
    frame.vertical_anchor = MSO_ANCHOR.MIDDLE
    lines = str(value).split("\n")
    for index, line in enumerate(lines):
        paragraph = frame.paragraphs[0] if index == 0 else frame.add_paragraph()
        paragraph.alignment = align
        paragraph.line_spacing = 1.0
        if not line:
            paragraph.text = " "
            continue
        paragraph.text = line
        run = paragraph.runs[0]
        run.font.name = FONT
        run.font.size = Pt(size)
        run.font.bold = bold
        run.font.color.rgb = color


def table_block(
    slide,
    x,
    y,
    widths,
    row_heights,
    header_row,
    rows,
    *,
    size=8,
    header_size=8,
    first_col_bold=True,
    header_fill=INK,
    header_color=WHITE,
    body_fill=CARD,
    border=LINE,
):
    shape = slide.shapes.add_table(
        len(rows) + 1, len(widths), Inches(x), Inches(y), Inches(sum(widths)), Inches(sum(row_heights))
    )
    table = shape.table
    table.first_row = False
    table.horz_banding = False
    for index, width in enumerate(widths):
        table.columns[index].width = Inches(width)
    for index, height in enumerate(row_heights):
        table.rows[index].height = Inches(height)
    for column, value in enumerate(header_row):
        cell = table.cell(0, column)
        cell.fill.solid()
        cell.fill.fore_color.rgb = header_fill
        cell_text(cell, value, size=header_size, bold=True, color=header_color)
    for row_index, row in enumerate(rows, start=1):
        for column, value in enumerate(row):
            cell = table.cell(row_index, column)
            cell.fill.solid()
            cell.fill.fore_color.rgb = body_fill
            cell_text(
                cell,
                value,
                size=size,
                bold=first_col_bold and column == 0,
                color=INK,
            )
    return table


# ---------------------------------------------------------------------------
# solution deck — exactly 5 slides
# ---------------------------------------------------------------------------


def make_solution_deck() -> Path:
    prs = Presentation()
    prs.slide_width = Inches(13.333)
    prs.slide_height = Inches(7.5)

    # 1 — problem and proposition -------------------------------------------
    slide = slide_base(prs, dark=True)
    text(slide, 0.72, 0.52, 11.8, 0.24, "MARICO · AI SALES TRANSFORMATION TASKFORCE · SOLUTION", size=8.5, bold=True, color=DIM)
    text(slide, 0.72, 0.92, 7.0, 1.4, "General Trade needs\na salesperson, not an IVR.", size=38, bold=True, color=WHITE, spacing=0.95)
    text(
        slide,
        0.72,
        2.5,
        6.75,
        0.95,
        "A telecaller reaches a fraction of the outlet base, in one language, with personalisation that depends on who happened to call. We built an AI seller that runs the whole order loop.",
        size=12,
        color=BODY_DARK,
        spacing=1.15,
    )
    bullets(
        slide,
        0.72,
        3.22,
        6.6,
        2.1,
        [
            "Coverage is capped by talk-time, not by demand.",
            "Retailers are unavailable or unwilling at the moment of the call.",
            "Language and regional preference break standard scripts.",
            "Replenishment, stock and order context live in different places.",
            "Cross-sell and assortment depend on individual caller discipline.",
            "Every commercial rule is enforced by the backend, not the model.",
        ],
        size=9.5,
        color=RGBColor(0xE4, 0xE2, 0xDC),
        space=7,
    )

    card(slide, 7.72, 0.95, 4.95, 4.72, fill=DARK_CARD, border=DARK_LINE)
    text(slide, 7.98, 1.12, 4.4, 0.2, "THE PROPOSITION", size=7.5, bold=True, color=AMBER)
    text(
        slide,
        7.98,
        1.42,
        4.42,
        1.05,
        "One conversation that ends in a structured order the distributor can act on — and evidence of exactly what the retailer approved.",
        size=11.5,
        color=WHITE,
        spacing=1.12,
    )
    rule(slide, 7.98, 2.55, 4.35, color=DARK_LINE)
    text(slide, 7.98, 2.67, 4.4, 0.2, "WORKING TODAY", size=7.5, bold=True, color=DIM)
    bullets(
        slide,
        7.98,
        2.94,
        4.35,
        1.55,
        [
            "Browser voice: Sarvam STT → LLM tools → streaming TTS.",
            "Full loop: identity → discovery → pack + stock → read-back → confirmation.",
            "Operations shell: queue, campaigns, callbacks, DNC, orders, audit.",
            "Inbound bridge: Twilio webhook → μ-law media → session (local smoke).",
        ],
        size=8.3,
        color=BODY_DARK,
        space=4,
    )
    text(slide, 7.98, 4.28, 4.35, 0.2, "NOT CLAIMED", size=7.5, bold=True, color=AMBER)
    text(slide, 7.98, 4.52, 4.35, 0.4, "PSTN call · live inventory · GST · live OMS · production availability", size=8.3, color=RGBColor(0xF0, 0xB4, 0x7A), spacing=1.05)
    text(slide, 7.98, 5.0, 4.35, 0.45, "No business uplift is claimed. The pilot design and measurement gates are on slide 5.", size=7.4, color=DIM, spacing=1.1)

    stats = [
        ("94", "backend tests pass"),
        ("6/6", "live LLM behaviour evals"),
        ("54", "golden cases (24 automated)"),
        ("11", "voices configured; 4 live-exercised"),
    ]
    x = 0.72
    for value, label in stats:
        card(slide, x, 5.92, 2.86, 0.92, fill=DARK_CARD, border=DARK_LINE)
        text(slide, x + 0.18, 6.02, 2.5, 0.36, value, size=17, bold=True, color=WHITE)
        text(slide, x + 0.18, 6.4, 2.55, 0.34, label, size=7.3, color=DIM, spacing=1.0)
        x += 2.98
    text(
        slide,
        0.72,
        6.95,
        11.9,
        0.2,
        "Synthetic data · inventory is a 2026-11-20 snapshot, not live stock · browser is the demonstrated channel",
        size=7.5,
        color=DIM,
    )
    footer(slide, 1, dark=True)
    notes(
        slide,
        "Open with the business problem, not the stack. General Trade runs on repeated conversations, and human capacity caps coverage, language range and personalisation consistency. "
        "The proposition is deliberately narrow: one call that ends in a structured, confirmed order with evidence.\n\n"
        "Evidence discipline: 94 backend tests pass on this machine (run 2026-12-10); 6/6 live LLM behaviour evals; the 54-case golden set is 24 automated, 4 partial and 26 manual live-voice cases — do not call all 54 live LLM evals. "
        "Eleven Bulbul voices are configured; Hindi, English (mixed turns), Telugu (switch) and Gujarati (greeting/identity) were exercised live. Seven voices remain unverified with a microphone.\n\n"
        "Say the boundary out loud: no PSTN call was made, inventory is the supplied 2026-11-20 snapshot, GST is unresolved, and there is no live OMS connection. That honesty is part of the submission.",
    )

    # 2 — architecture and order flow ---------------------------------------
    slide = slide_base(prs)
    header(slide, "Solution architecture and order flow", "Deterministic core, provider adapters at the edge")

    # channels
    card(slide, 0.62, 1.4, 3.5, 0.58, fill=SOFT)
    text(slide, 0.76, 1.47, 2.3, 0.2, "Browser mic + typed fallback", size=8.3, bold=True)
    badge(slide, 3.08, 1.46, 0.95, 0.2, "DEMO", fill=GREEN, color=WHITE)
    text(slide, 0.76, 1.68, 3.2, 0.2, "WebSocket · 16 kHz PCM16", size=7, color=MUTED)

    card(slide, 4.3, 1.4, 4.55, 0.58, fill=SOFT)
    text(slide, 4.44, 1.47, 3.0, 0.2, "Twilio DID · inbound + outbound", size=8.3, bold=True)
    badge(slide, 7.53, 1.46, 1.2, 0.2, "CODE READY · NO DID", fill=AMBER, color=WHITE)
    text(slide, 4.44, 1.68, 4.2, 0.2, "Media Streams · μ-law ↔ PCM16 · webhook + signature", size=7, color=MUTED)

    down_arrow(slide, 2.45, 2.02, 0.16, 0.16)
    down_arrow(slide, 6.55, 2.02, 0.16, 0.16)

    # gateway + runtime
    card(slide, 1.05, 2.22, 7.62, 0.62, fill=CARD)
    text(slide, 1.22, 2.29, 2.0, 0.2, "VOICE GATEWAY", size=7, bold=True, color=AMBER)
    text(
        slide,
        1.22,
        2.47,
        7.3,
        0.3,
        "persistent WebSocket · VAD + pre-roll · barge-in · session tickets · μ-law ↔ PCM16 · paced media frames",
        size=7.8,
        color=INK,
    )

    down_arrow(slide, 4.85, 2.88, 0.16, 0.16)

    card(slide, 1.05, 3.08, 7.62, 0.62, fill=CARD)
    text(slide, 1.22, 3.15, 2.2, 0.2, "AGENT RUNTIME", size=7, bold=True, color=AMBER)
    text(
        slide,
        1.22,
        3.33,
        7.3,
        0.3,
        "Saaras STT (REST, auto-detect) · Sarvam LLM + typed tools · Bulbul streaming TTS (REST fallback)",
        size=7.8,
        color=INK,
    )

    down_arrow(slide, 4.85, 3.74, 0.16, 0.16)

    # core
    card(slide, 0.62, 3.94, 8.2, 1.56, fill=INK, border=INK)
    text(slide, 0.86, 4.04, 7.6, 0.22, "DETERMINISTIC SALES DOMAIN — THE SYSTEM OF RECORD", size=8, bold=True, color=WHITE)
    text(
        slide,
        0.86,
        4.3,
        7.65,
        0.3,
        "retailer + tenant scope · catalogue + pack identity · inventory snapshot · draft order · confirmation hash · DNC · callbacks · audit · outbox",
        size=8.2,
        color=BODY_DARK,
        spacing=1.08,
    )
    text(
        slide,
        0.86,
        4.62,
        7.65,
        0.3,
        "tools: verify_identity · get_purchase_history · get_inventory · set_order_item · confirm_order · record_callback · mark_do_not_call",
        size=7.2,
        color=DIM,
        spacing=1.08,
    )
    text(slide, 0.86, 4.94, 7.6, 0.2, "PostgreSQL 16 · ACID, tenant-scoped · Redis 7 rate-limit counters · separate worker process", size=7.2, color=DIM)
    text(slide, 0.86, 5.2, 7.6, 0.24, "Order truth is never eventually consistent. Notifications and analytics may be.", size=8.2, color=WHITE)

    # order flow
    card(slide, 9.0, 1.4, 3.72, 5.55, fill=CARD)
    text(slide, 9.18, 1.52, 3.3, 0.2, "ORDER FLOW", size=7.5, bold=True, color=AMBER)
    steps = [
        ("1", "Language choice", "asked first; switch stays stable"),
        ("2", "Identity", "store confirmed before history"),
        ("3", "Discovery", "history + shelf-stock question"),
        ("4", "Pack + stock", "sellable packs vs snapshot"),
        ("5", "Draft", "absolute lines, billing price"),
        ("6", "Read-back", "canonical summary + hash"),
        ("7", "Confirmation", "explicit yes binds to hash"),
    ]
    y = 1.82
    for number, title, body in steps:
        text(slide, 9.18, y, 0.24, 0.2, number, size=8, bold=True, color=AMBER)
        text(slide, 9.42, y - 0.01, 3.1, 0.2, title, size=8.4, bold=True)
        text(slide, 9.42, y + 0.17, 3.1, 0.2, body, size=7.2, color=MUTED)
        y += 0.55
    rule(slide, 9.18, 5.72, 3.3, color=LINE)
    text(slide, 9.18, 5.8, 0.24, 0.2, "8", size=8, bold=True, color=AMBER)
    text(slide, 9.42, 5.79, 3.1, 0.2, "Record + handoff", size=8.4, bold=True)
    text(slide, 9.42, 5.97, 3.1, 0.35, "audit + outbox; OMS submission blocked (no contract)", size=7.2, color=MUTED)
    badge(slide, 9.42, 6.32, 0.92, 0.2, "BLOCKED", fill=RED, color=WHITE)
    badge(slide, 10.44, 6.32, 1.5, 0.2, "PILOT DEPENDENCY", fill=SOFT, color=MUTED)

    # integration + decision strip
    card(slide, 0.62, 5.62, 8.2, 0.46, fill=CARD)
    text(slide, 0.8, 5.71, 7.9, 0.3, "Adapters: Twilio Media Streams · Sarvam · OMS (stub, no contract) · distributor inventory snapshot", size=7.4, color=MUTED)
    card(slide, 0.62, 6.2, 8.2, 0.66, fill=INK, border=INK)
    text(
        slide,
        0.82,
        6.3,
        7.85,
        0.48,
        "The LLM interprets speech and selects tools. It cannot set price, pack, stock, totals, confirmation or suppression.",
        size=8.6,
        color=WHITE,
    )
    footer(slide, 2)
    notes(
        slide,
        "Walk left to right, then down the right column. Channels are browser today and Twilio adapters in code; the gateway normalises audio and handles VAD and barge-in; the runtime calls Sarvam; the black core owns the business rules.\n\n"
        "The critical sentence: the LLM interprets and selects tools, but it cannot set price, pack identity, stock, totals, confirmation or DNC. Those are deterministic services with the same validation as the REST API. That is why the prototype cannot invent a confirmed order.\n\n"
        "Order flow, step by step: language is asked first; identity must be confirmed before history is disclosed; discovery asks about current shelf stock rather than presenting history as stock; pack identity and quantity are resolved as sellable packs; stock is checked against the mapped distributor snapshot; read-back is generated from persisted state; confirmation must be an explicit yes and is rejected if the summary hash changed (stale read-back). Audit and outbox are written in the same transaction.\n\n"
        "Trade-off: a modular monolith keeps order truth transactional and shippable now. The cost is less independent scaling; the voice runner is a separate process boundary and can be extracted when load justifies it. OMS handoff is a stub: there is no request/ack contract, so we mark it blocked rather than simulate success.",
    )

    # 3 — stack and decisions ------------------------------------------------
    slide = slide_base(prs)
    header(slide, "Technology stack and architectural decisions", "Few moving parts, explicit contracts, reversible choices")

    stack = [
        ("VOICE & AI", "Sarvam Saaras v4 STT (REST, auto-detect)\nSarvam-105B chat + typed tools\nBulbul v3 streaming TTS; REST fallback"),
        ("APPLICATION", "FastAPI · SQLAlchemy 2 async · Pydantic v2\nNext.js 16 · React 19 · TypeScript\none typed client, generated schema"),
        ("DATA & RELIABILITY", "PostgreSQL 16 · Redis 7\noutbox · idempotency keys · audit\nimmutable inventory snapshots"),
        ("OPERATIONS", "Prometheus metrics · rate limits · worker\nCI: Ruff · Mypy · 94 tests · Alembic · OpenAPI\nfrontend lint · typecheck · build"),
    ]
    x = 0.62
    for title, body in stack:
        card(slide, x, 1.36, 2.92, 1.02)
        text(slide, x + 0.16, 1.45, 2.6, 0.2, title, size=7, bold=True, color=AMBER)
        text(slide, x + 0.16, 1.65, 2.65, 0.68, body, size=7.2, color=INK, spacing=1.08)
        x += 3.04

    header_row = ["Decision", "Why we chose it", "What it costs", "Revisit when"]
    rows = [
        ("Modular monolith", "Order truth in one transaction; one deploy; ship while the domain is still moving", "Less independent scaling and deployment", "Voice or queue load demands separate scaling"),
        ("Ports & adapters", "Swap Twilio, Sarvam or OMS without rewriting business rules", "Interface upkeep and contract tests", "A second provider or a live OMS contract"),
        ("Deterministic vs LLM", "LLM interprets; backend owns price, stock, totals, confirmation, DNC", "Extra validation and tool round-trips", "Never for money, stock or suppression"),
        ("PostgreSQL source of truth", "ACID orders, tenant scoping, audit, replay-safe side effects", "Single database is a failure domain today", "Multi-region or data-residency requirement"),
        ("Hash-bound confirmation", "Stale read-back is rejected; replay returns the same confirmed order", "State complexity; no immutable revision ledger yet", "OMS revision and credit-note policy"),
        ("Outbox + idempotency", "No lost or duplicate side effects; retries are safe", "Retry states; consumers must be idempotent", "Queue split or higher volume"),
    ]
    table_block(
        slide,
        0.62,
        2.56,
        [2.25, 4.05, 3.15, 2.6],
        [0.3] + [0.47] * 6,
        header_row,
        rows,
        size=7.6,
        header_size=7.6,
    )

    card(slide, 0.62, 5.72, 12.09, 0.56, fill=CARD)
    text(slide, 0.8, 5.8, 11.7, 0.2, "KEY INTEGRATIONS", size=7, bold=True, color=AMBER)
    text(slide, 0.8, 5.99, 11.75, 0.24, "retailer master · pack catalogue · 1,000 purchase rows · 200 snapshot stock lines · orders · DNC · callbacks · DID registry", size=7.8, color=INK)

    card(slide, 0.62, 6.4, 12.09, 0.52, fill=SOFT, border=SOFT)
    text(slide, 0.8, 6.47, 11.75, 0.4, "Deliberately not invented: GST rate · live distributor stock · distributor legal names · dialable numbers · OMS contract.", size=7.8, color=MUTED)
    footer(slide, 3)
    notes(
        slide,
        "This is the decision slide, not a logo wall. For each row, state the context, the alternative we rejected, and the cost we accepted.\n\n"
        "Modular monolith: rejected microservices because distributed transactions around orders, confirmations, inventory and audit would slow delivery and risk correctness. Cost: independent deployment and scaling come later. Revisit when realtime voice or queue load makes separate scaling necessary.\n\n"
        "Ports and adapters: rejected direct provider calls in domain code. Cost: interfaces and contract tests. Revisit when a second telephony/voice provider or a live OMS arrives.\n\n"
        "Deterministic core vs LLM autonomy: the LLM never writes to the database. It requests typed tools; the domain validates. Cost: additional round-trips on order turns. This trade is not negotiable for price, stock or confirmation.\n\n"
        "PostgreSQL: orders are strongly consistent; analytics and notifications may be asynchronous. The prototype is a single database deployment — not production HA. Revisit for multi-region.\n\n"
        "Confirmation: the prototype computes a canonical summary hash and rejects a confirmation whose hash no longer matches. It returns the existing confirmed order on replay. Be precise: immutable order revisions and a transcript-turn foreign key are the accepted production design (ADR 0003), not yet in the schema. Do not claim they are implemented.\n\n"
        "Outbox and idempotency: business mutation and event commit together; workers claim with SKIP LOCKED and retry with backoff. The generic Idempotency-Key primitive is currently applied to user creation; order confirmation has its own replay-safe path. Describe the difference accurately if asked.",
    )

    # 4 — FR / NFR / reliability --------------------------------------------
    slide = slide_base(prs)
    header(slide, "Prioritised requirements, NFRs and trade-offs", "P0 truth loop. P1 pilot operations. The rest is a contract.")

    # left: FR priority
    card(slide, 0.62, 1.38, 5.2, 1.62)
    text(slide, 0.78, 1.46, 3.2, 0.2, "P0 · DEMO TRUTH", size=7, bold=True, color=GREEN)
    badge(slide, 4.42, 1.44, 1.2, 0.2, "SHIPPED · TESTED", fill=GREEN, color=WHITE)
    text(slide, 0.78, 1.72, 4.9, 0.95, "voice session · retailer identity · language choice and switch · history personalisation · pack discovery · snapshot stock · quantity clarification · draft order · explicit confirmation · structured record · DNC · callback · barge-in", size=8.2, color=INK, spacing=1.14)
    text(slide, 0.78, 2.72, 4.9, 0.22, "Channel: browser demonstrated. Twilio adapters in code; no live DID.", size=6.8, color=MUTED)

    card(slide, 0.62, 3.1, 5.2, 0.95)
    text(slide, 0.78, 3.18, 3.2, 0.2, "P1 · PILOT OPERATIONS", size=7, bold=True, color=AMBER)
    badge(slide, 4.42, 3.16, 1.2, 0.2, "SHIPPED · TESTED", fill=GREEN, color=WHITE)
    text(slide, 0.78, 3.44, 4.9, 0.55, "campaign queue · DID registry · agent routing · consent-gated outbound · callback retry and reschedule · metrics · worker process · rate limits · WebSocket ticket", size=8.2, color=INK, spacing=1.14)

    card(slide, 0.62, 4.15, 5.2, 0.95, fill=SOFT, border=SOFT)
    text(slide, 0.78, 4.23, 3.2, 0.2, "DEFERRED / BLOCKED", size=7, bold=True, color=RED)
    badge(slide, 4.42, 4.21, 1.2, 0.2, "NAMED, NOT FAKED", fill=RED, color=WHITE)
    text(slide, 0.78, 4.49, 4.9, 0.55, "live OMS · GST · live inventory · distributor legal names · SIP warm transfer · unattended autodial · 100-call carrier test · multi-region", size=8.2, color=MUTED, spacing=1.14)

    card(slide, 0.62, 5.2, 5.2, 0.52, fill=INK, border=INK)
    text(slide, 0.8, 5.3, 4.85, 0.34, "No fabricated success: failure returns an honest error, a callback or an escalation.", size=7.6, color=WHITE)

    # right: NFR matrix
    nfr_rows = [
        ("Latency", "0.56–0.97 s simple turn; 1.7–3.0 s order/confirmation; TTS first chunk 0.24–0.26 s", "Local observations, not SLAs; streaming STT is next"),
        ("Consistency", "Strong for order mutations; outbox + replay-safe confirmation", "Notifications/analytics async; no revision ledger yet"),
        ("Resilience", "TTS→REST, mic→typed, provider error→callback, DNC fails closed", "Single DB; no multi-region, provider failover or SLA"),
        ("Security", "Argon2id · JWT · RBAC · server tenant scope · audit · synthetic lock", "No SSO/KMS; webhook signatures configurable, not mandatory"),
        ("Observability", "Prometheus HTTP/provider/tool metrics; per-turn latency; audit", "No traces, error budgets, p95 SLOs or cost dashboards"),
        ("Scale", "Atomic org admission (100 default); one active call per retailer", "Not load-tested; provider limits unknown"),
    ]
    table_block(
        slide,
        6.0,
        1.38,
        [1.12, 3.3, 2.32],
        [0.28] + [0.68] * 6,
        ["NFR", "Today", "Proven limit / next"],
        nfr_rows,
        size=7.3,
        header_size=7,
    )

    # bottom trade-offs
    text(slide, 0.62, 6.05, 12.0, 0.2, "TRADE-OFFS WE MADE EXPLICIT", size=7, bold=True, color=AMBER)
    chips = [
        "Correctness > fluency",
        "Browser now · PSTN adapter ready",
        "Monolith now · extract runners",
        "Snapshot ≠ live stock",
        "Consent before conversion",
        "Explicit failure > fake success",
    ]
    x = 0.62
    for chip in chips:
        card(slide, x, 6.28, 1.93, 0.46, fill=CARD)
        text(slide, x + 0.06, 6.39, 1.82, 0.26, chip, size=7.2, bold=True, color=INK, align=PP_ALIGN.CENTER)
        x += 2.0
    footer(slide, 4)
    notes(
        slide,
        "Priority logic: P0 is the truth loop that makes the demo credible; P1 is what an operator needs to run a pilot; everything else needs a contract, a policy or a carrier.\n\n"
        "Latency evidence: simple end-of-speech to first audio 0.56–0.97 s with streaming TTS; order-line turns 1.9–2.6 s; confirmation 1.7–3.0 s; Sarvam TTS first chunk 0.24–0.26 s. These are local observations on 2026-12-09/10, not production SLAs. Streaming STT is the next optimisation; we do not sacrifice order correctness for speed.\n\n"
        "Consistency: order mutations are strongly consistent in PostgreSQL; latest summary hash gates confirmation; replay returns the existing order. Outbox events and notifications are eventually consistent by design. The immutable revision ledger described in ADR 0003 is accepted design, not current schema.\n\n"
        "Availability and fallbacks that exist: streaming TTS falls back to REST; denied microphone falls back to typed input; STT empty result returns to listening; provider error produces an honest error plus callback/escalation; DNC fails closed; stale sessions are rejected; outbox retries and reclaims.\n\n"
        "Availability limits: no multi-region, no tested alternate-provider failover, no production SLA, single database, no 100-call carrier load test. Proposed production direction is multi-AZ managed PostgreSQL, Redis HA, stateless replicas, durable queue + DLQ, circuit breakers, regional failover, and an RTO/RPO agreed with the business — none of it claimed as built.\n\n"
        "Security evidence: Argon2id, JWT with short access tokens, RBAC permission codes, server-derived tenant scope, short-lived realtime ticket, server-side secrets, audit, synthetic-data lock, calling disabled by default, recording disabled, DNC suppression. Production direction: SSO, KMS, encryption, mandatory webhook signatures, PII retention/deletion, consent evidence, security testing.",
    )

    # 5 — benefits, pilot and roadmap ---------------------------------------
    slide = slide_base(prs)
    header(slide, "Why this is better, pilot and production roadmap", "Many calls at once — and it stops the moment the retailer speaks")

    funnel = ["Eligible", "Attempted", "Connected", "Engaged", "Draft", "Confirmed", "Repeat"]
    x = 0.62
    for index, label in enumerate(funnel):
        width = 1.58
        card(slide, x, 1.36, width, 0.5, fill=INK if index in {4, 5} else CARD)
        text(slide, x + 0.05, 1.47, width - 0.1, 0.24, label, size=8, bold=True, color=WHITE if index in {4, 5} else INK, align=PP_ALIGN.CENTER)
        if index < len(funnel) - 1:
            arrow(slide, x + width + 0.02, 1.55, 0.12, 0.13)
        x += 1.72

    card(slide, 0.62, 2.04, 5.95, 2.3)
    text(slide, 0.8, 2.13, 5.5, 0.2, "WHY THIS IS BETTER", size=7, bold=True, color=AMBER)
    benefits = [
        ("Concurrency", "Calls run in parallel; one active call per retailer, different retailers independent."),
        ("Load balancing", "Least-loaded active agent, per-agent ceiling; a full pool returns busy, not a silent drop."),
        ("Interruption", "Speech stops audio immediately, flushes the queue, then answers only the new turn."),
        ("Order truth", "Price, pack, stock, totals, confirmation and DNC are backend decisions."),
        ("Language + evidence", "Asks language first and switches; summary hash, audit and outbox on every order."),
    ]
    y = 2.42
    for label, body in benefits:
        text(slide, 0.8, y, 1.45, 0.2, label, size=7.6, bold=True, color=INK)
        text(slide, 2.28, y, 4.15, 0.3, body, size=7.7, color=MUTED, spacing=1.02)
        y += 0.36

    card(slide, 6.75, 2.04, 5.96, 2.3, fill=INK, border=INK)
    text(slide, 6.95, 2.13, 5.4, 0.2, "WHAT IS PROVEN TODAY", size=7, bold=True, color=DIM)
    stats = [
        ("94", "backend tests pass", 6.95, 2.42),
        ("6/6", "live LLM behaviour evals", 9.55, 2.42),
        ("54", "golden cases", 6.95, 2.98),
        ("11", "voices; 4 live-exercised", 9.55, 2.98),
    ]
    for value, label, sx, sy in stats:
        text(slide, sx, sy, 2.2, 0.3, value, size=15, bold=True, color=WHITE)
        text(slide, sx, sy + 0.3, 2.2, 0.2, label, size=6.8, color=DIM)
    rule(slide, 6.95, 3.52, 5.4, color=DARK_LINE)
    text(slide, 6.95, 3.62, 5.45, 0.2, "25 focused tests cover barge-in, agent routing, admission and telephony.", size=7.3, color=BODY_DARK)
    text(slide, 6.95, 3.9, 5.45, 0.2, "No invented price, stock, GST or business uplift.", size=7.6, color=RGBColor(0xF0, 0xB4, 0x7A))

    card(slide, 0.62, 4.46, 5.95, 1.1)
    text(slide, 0.8, 4.54, 5.5, 0.2, "4-WEEK PILOT · THEN A GATE", size=7, bold=True, color=AMBER)
    text(slide, 0.8, 4.76, 5.6, 0.72, "1 distributor · 2 languages · 5,000 retailers\nA/B against the existing human calling baseline, same window.\nGates pre-registered with sales ops and finance.", size=8.6, color=INK, spacing=1.18)

    card(slide, 6.75, 4.46, 5.96, 1.1)
    text(slide, 6.95, 4.54, 5.5, 0.2, "GO / NO-GO GATES", size=7, bold=True, color=AMBER)
    text(slide, 6.95, 4.76, 5.55, 0.72, "connect · confirmation · AOV · assortment\ncost/confirmed order · complaints · DNC compliance\nNo scale on an unmet gate.", size=8.6, color=INK, spacing=1.18)

    card(slide, 0.62, 5.68, 12.09, 1.22)
    text(slide, 0.8, 5.76, 2.0, 0.2, "PRODUCTION ROADMAP", size=7, bold=True, color=AMBER)
    roadmap = [
        ("NOW", "browser voice · full order loop\nops shell · 94 tests · 6/6 evals"),
        ("NEXT 90 DAYS", "live DID + consent · streaming STT\nOMS contract · GST / inventory decisions"),
        ("BEFORE PRODUCTION", "multi-AZ · provider failover · load test\nSSO/KMS · recording + retention policy"),
    ]
    x = 0.8
    for label, body in roadmap:
        text(slide, x, 5.98, 1.35, 0.2, label, size=6.8, bold=True, color=MUTED)
        text(slide, x + 1.3, 5.96, 2.55, 0.62, body, size=8, color=INK, spacing=1.12)
        x += 3.9

    text(slide, 0.8, 6.55, 11.7, 0.24, "Ask: a telephony sandbox and the data contracts — not a national rollout on day one.", size=8.4, color=AMBER)

    footer(slide, 5)
    notes(
        slide,
        "Lead with the benefits, not a cost model. Four things make this different from a scripted dialer or an IVR.\n\n"
        "Concurrency: calls are independent sessions, not a single demo line. One retailer can have only one active call, but different retailers run in parallel. Admission is atomic per organisation (100-call default) and rejects with 429 rather than silently overloading.\n\n"
        "Load balancing: an inbound DID routes to the least-loaded active agent, with a per-agent concurrency ceiling (default 10). When the pool is full, the caller gets a busy message and a priority callback instead of a dropped call. This is database-backed application-level routing, not an external L7 balancer — say that distinction if asked. Provider concurrency is still the binding constraint at scale.\n\n"
        "Interruption: when retailer speech is detected while the agent is speaking, the runner cancels TTS, sends stop_audio, closes the TTS stream, flushes browser playback and discards late audio. The new utterance is then handled as the next turn. Typed input during playback does the same. Evidence: `test_barge_in_stops_playback_and_marks_listening`, `test_typed_message_while_speaking_stops_playback`, and 25 focused routing/admission/telephony tests pass.\n\n"
        "Order truth and evidence: price, pack, stock, totals, confirmation and DNC are backend decisions; a confirmed order carries a summary hash, audit event and outbox event.\n\n"
        "Then the funnel and pilot: we still measure eligible → attempted → connected → engaged → draft → confirmed → repeat, and pre-register connect, confirmation, AOV, assortment, cost per confirmed order, complaints and DNC as gates. We do not put a cost formula on the slide and we do not claim an uplift before the pilot.",
    )

    path = OUT / "MARICO_Solution_Presentation.pptx"
    prs.save(path)
    return path


# ---------------------------------------------------------------------------
# scalability deck — exactly 3 slides
# ---------------------------------------------------------------------------


def make_scalability_deck() -> Path:
    prs = Presentation()
    prs.slide_width = Inches(13.333)
    prs.slide_height = Inches(7.5)

    # 1 — scalability NFR + HLD ---------------------------------------------
    slide = slide_base(prs)
    header(slide, "Scalability · NFR and HLD · 1 of 3", "500k calls/day at 5k peak: stateless tiers, one transactional core")

    metrics = [
        ("500,000", "calls / day"),
        ("10 h", "calling window"),
        ("3 min", "average call"),
        ("2,500", "average concurrent"),
        ("5,000", "peak at 2×"),
        ("13.9", "starts / second"),
    ]
    x = 0.62
    for value, label in metrics:
        card(slide, x, 1.28, 1.9, 0.66)
        text(slide, x + 0.12, 1.34, 1.66, 0.3, value, size=14, bold=True, color=INK)
        text(slide, x + 0.12, 1.63, 1.66, 0.2, label, size=6.4, color=MUTED)
        x += 2.0
    text(slide, 0.62, 2.0, 8.1, 0.2, "Little's Law: 13.9 starts/s × 180 s ≈ 2,500 concurrent. Planning model, not measured throughput.", size=6.8, color=MUTED)

    # HLD diagram
    # channels
    card(slide, 0.62, 2.28, 3.95, 0.44, fill=SOFT)
    text(slide, 0.76, 2.35, 2.5, 0.24, "Browser mic + typed fallback", size=7.4, bold=True)
    badge(slide, 3.62, 2.36, 0.82, 0.18, "DEMO", fill=GREEN, color=WHITE, size=6.2)
    card(slide, 4.7, 2.28, 4.15, 0.44, fill=SOFT)
    text(slide, 4.84, 2.35, 2.9, 0.24, "PSTN DID · inbound / outbound", size=7.4, bold=True)
    badge(slide, 7.86, 2.36, 0.88, 0.18, "CODE READY", fill=AMBER, color=WHITE, size=6.2)
    down_arrow(slide, 2.45, 2.75, 0.14, 0.12)
    down_arrow(slide, 6.55, 2.75, 0.14, 0.12)

    # access
    card(slide, 0.62, 2.9, 8.23, 0.4, fill=CARD)
    text(slide, 0.78, 2.97, 7.9, 0.24, "ACCESS TIER — HTTPS / WSS · JWT + short-lived ticket · rate limit · server-derived tenant · stateless × N", size=6.9, color=INK)
    down_arrow(slide, 4.62, 3.33, 0.14, 0.12)

    # voice + providers
    card(slide, 0.62, 3.48, 5.25, 0.56, fill=CARD)
    text(slide, 0.78, 3.54, 4.9, 0.2, "REALTIME VOICE TIER", size=6.4, bold=True, color=AMBER)
    text(slide, 0.78, 3.72, 4.9, 0.28, "1 runner per call · VAD + barge-in · TTS queue · no shared turn state", size=6.8, color=INK)
    arrow(slide, 5.9, 3.69, 0.18, 0.12)
    card(slide, 6.12, 3.48, 2.73, 0.56, fill=CARD)
    text(slide, 6.26, 3.54, 2.45, 0.2, "PROVIDER POOLS", size=6.4, bold=True, color=AMBER)
    text(slide, 6.26, 3.72, 2.45, 0.28, "Twilio media · Sarvam voice · OMS stub", size=6.6, color=MUTED)
    down_arrow(slide, 4.62, 4.07, 0.14, 0.12)

    # domain core
    card(slide, 0.62, 4.22, 8.23, 0.58, fill=INK, border=INK)
    text(slide, 0.82, 4.28, 7.9, 0.2, "DOMAIN CORE — MODULAR MONOLITH (same rules for voice and REST)", size=6.4, bold=True, color=WHITE)
    text(slide, 0.82, 4.47, 7.9, 0.26, "identity · retailer · catalogue/pack · inventory · orders · suppression · campaigns · calls · platform/outbox · audit", size=6.7, color=BODY_DARK)
    down_arrow(slide, 4.62, 4.83, 0.14, 0.12)

    # data tier
    card(slide, 0.62, 4.98, 3.25, 0.5, fill=CARD)
    text(slide, 0.76, 5.03, 3.0, 0.2, "POSTGRESQL", size=6.3, bold=True, color=AMBER)
    text(slide, 0.76, 5.19, 3.0, 0.26, "orders + audit · primary → replicas · partitions", size=6.5, color=INK)
    card(slide, 3.97, 4.98, 1.52, 0.5, fill=CARD)
    text(slide, 4.1, 5.03, 1.32, 0.2, "REDIS", size=6.3, bold=True, color=AMBER)
    text(slide, 4.1, 5.19, 1.32, 0.26, "limits · tickets", size=6.5, color=INK)
    card(slide, 5.59, 4.98, 3.26, 0.5, fill=CARD)
    text(slide, 5.73, 5.03, 3.0, 0.2, "WORKER + OUTBOX", size=6.3, bold=True, color=AMBER)
    text(slide, 5.73, 5.19, 3.0, 0.26, "SKIP LOCKED · retries · DLQ", size=6.5, color=INK)

    # observability
    card(slide, 0.62, 5.6, 8.23, 0.34, fill=SOFT, border=SOFT)
    text(slide, 0.78, 5.66, 7.9, 0.22, "OBSERVABILITY — metrics · per-turn latency · logs · audit → traces + p95 SLOs (proposed)", size=6.6, color=MUTED)

    # scale units
    table_block(
        slide,
        8.95,
        2.28,
        [1.22, 2.55],
        [0.24] + [0.4] * 6,
        ["TIER", "SCALE UNIT"],
        [
            ("Access / API", "stateless replicas, any N"),
            ("Voice runner", "1 per call; horizontal"),
            ("Worker", "per job; horizontal"),
            ("PostgreSQL", "primary → replicas → partitions"),
            ("Redis", "HA; session registry at scale"),
            ("Providers", "concurrency contracts"),
        ],
        size=6.6,
        header_size=6.4,
        header_fill=INK,
        body_fill=CARD,
    )
    card(slide, 8.95, 5.08, 3.77, 0.86, fill=INK, border=INK)
    text(slide, 9.1, 5.14, 3.45, 0.2, "TODAY → TARGET", size=6.2, bold=True, color=DIM)
    text(slide, 9.1, 5.32, 3.5, 0.56, "Today: 1 process · 1 DB · 100-call cap\nTarget: N runners · partitioned DB · provider pools", size=6.4, color=WHITE, spacing=1.1)

    # NFR bar
    card(slide, 0.62, 6.08, 12.1, 0.42, fill=SOFT, border=SOFT)
    text(slide, 0.78, 6.14, 2.0, 0.2, "NFR TO HOLD", size=6.2, bold=True, color=AMBER)
    text(slide, 2.0, 6.14, 10.55, 0.28, "500k/day · 5k peak · p95 simple ≤1 s · strong order consistency · tenant isolation · fail visible, never fake success", size=6.9, color=INK)
    text(slide, 0.62, 6.55, 12.0, 0.2, "Current evidence: 100-call admission cap, per-agent ceiling 10, one active call per retailer. No carrier load test yet.", size=6.5, color=MUTED)
    footer(slide, 1)
    notes(
        slide,
        "This slide is the HLD, and the NFR is the brief: 500,000 retailer calls in a day. Do the arithmetic out loud. 500,000 × 3 minutes = 1.5 million call-minutes. Over a 10-hour window that is 2,500 concurrent calls on average, 5,000 at 2× peak, and 500,000 ÷ 36,000 seconds = 13.9 call starts per second. Little's Law gives the same concurrency. Say clearly that this is a planning model, not measured throughput.\n\n"
        "The HLD separates four scaling concerns. Access and API are stateless and replicate horizontally. The realtime voice tier is one runner per call, so it scales with calls, not with users. The domain core is a modular monolith because order truth, confirmation, inventory and audit must stay in one transaction. The data tier is the only place that needs vertical capacity, replicas and partitions. Providers are a contract boundary: telephony, STT/LLM/TTS and OMS each have their own concurrency and quotas.\n\n"
        "The right-hand table is the scale unit per tier. If asked what scales independently: API replicas, voice runners and workers. If asked what does not: PostgreSQL primary and provider accounts. That is exactly why the plan invests in provider contracts and partitioning before it invests in a bigger application tier.\n\n"
        "Boundaries to state: today one process and one database; the 100-call organisation cap is an admission guard, not a load-tested guarantee; Redis currently carries rate-limit counters, while session ownership in Redis is the target for multi-worker/multi-region voice; the OMS edge is a stub, not an integration.",
    )

    # 2 — LLD: mechanisms that make it scale ---------------------------------
    slide = slide_base(prs)
    header(slide, "Scalability · LLD · 2 of 3", "The scaling mechanisms: admission, stateless sessions, replay-safe writes")

    # column A: admission
    card(slide, 0.62, 1.28, 3.95, 4.34)
    text(slide, 0.78, 1.36, 3.5, 0.2, "CALL ADMISSION · SYNC PATH", size=6.8, bold=True, color=AMBER)
    text(
        slide,
        0.78,
        1.62,
        3.6,
        3.2,
        "1  Verify signature + dedupe by CallSid\n\n2  Resolve DID globally: (provider, phone)\n\n3  DNC → consent → quiet hours\n\n4  Atomic admission: advisory lock, one active call per retailer, organisation cap\n\n5  Insert session + signed media token\n\n6  Return TwiML / accept WebSocket",
        size=7.2,
        color=INK,
        spacing=1.18,
    )
    text(slide, 0.78, 5.0, 3.55, 0.4, "Reject before side effects: 409 / 429. No half-created session.", size=6.5, color=MUTED)

    # column B: session + turn loop
    card(slide, 4.72, 1.28, 3.95, 4.34)
    text(slide, 4.88, 1.36, 3.5, 0.2, "SESSION · TURN LOOP", size=6.8, bold=True, color=AMBER)
    states = [("listening", 1.62), ("thinking", 2.08), ("speaking", 2.54), ("listening", 3.0)]
    for label, sy in states:
        card(slide, 4.88, sy, 3.6, 0.32, fill=SOFT, border=LINE)
        text(slide, 4.88, sy + 0.06, 3.6, 0.2, label, size=7, bold=True, color=INK, align=PP_ALIGN.CENTER)
        if sy < 3.0:
            down_arrow(slide, 6.6, sy + 0.34, 0.12, 0.08)
    text(
        slide,
        4.88,
        3.48,
        3.6,
        1.75,
        "speech during speaking → cancel TTS → stop_audio → flush → answer the new turn\n\ntools: identity → pack/stock → draft → confirm\n\ntakeover: state=human; retailer turns ignored",
        size=7.1,
        color=INK,
        spacing=1.15,
    )
    text(slide, 4.88, 4.35, 3.6, 0.24, "STT is REST today; streaming STT is the next latency lever.", size=6.4, color=MUTED)
    text(slide, 4.88, 5.0, 3.6, 0.4, "One runner per call; transcript, order context and TTS queue are isolated.", size=6.3, color=MUTED)

    # column C: write path
    card(slide, 8.82, 1.28, 3.95, 4.34)
    text(slide, 8.98, 1.36, 3.5, 0.2, "WRITE PATH · REPLAY-SAFE", size=6.8, bold=True, color=AMBER)
    bullets(
        slide,
        8.98,
        1.64,
        3.6,
        3.2,
        [
            "orders + items + audit + outbox in one transaction.",
            "unique: provider_call_sid · (provider, phone) · (order_id, pack_id).",
            "outbox: FOR UPDATE SKIP LOCKED · attempts · backoff · stale reclaim.",
            "confirmation: canonical hash; stale read-back → 409; replay → same order.",
            "idempotency key: org + scope + fingerprint; confirmation replay is state + hash.",
            "partition: calls (org, started_at) · transcripts (session) · outbox (status, available_at).",
            "indexes: calls (org, status, started_at) · callbacks (org, status, due_at).",
        ],
        size=7.3,
        space=8,
        leading=1.18,
    )
    text(slide, 8.98, 5.0, 3.6, 0.4, "Eventual consistency only for notifications and analytics.", size=6.3, color=MUTED)

    # bottom: bottlenecks under load
    text(slide, 0.62, 5.72, 12.0, 0.2, "WHERE IT BREAKS UNDER LOAD — AND THE DESIGN ANSWER", size=6.8, bold=True, color=AMBER)
    limits = [
        ("DB admission lock", "distributed admission service"),
        ("Single Postgres primary", "read replicas + partitions"),
        ("Provider concurrency", "pools + quotas + backpressure"),
        ("Queue starvation", "sharded fair queue"),
        ("Session ownership", "Redis registry per session"),
        ("Long read-backs", "streaming STT + shorter turns"),
    ]
    for index, (today, answer) in enumerate(limits):
        col = index % 3
        row = index // 3
        x = 0.62 + col * 4.1
        y = 5.96 + row * 0.44
        card(slide, x, y, 3.9, 0.38, fill=CARD)
        text(slide, x + 0.12, y + 0.04, 3.66, 0.3, f"{today} → {answer}", size=6.5, color=INK)

    footer(slide, 2)
    notes(
        slide,
        "This is the LLD: the mechanisms that make the HLD actually scale. Walk the three columns as three paths.\n\n"
        "Admission is synchronous and must be cheap and atomic. The webhook is deduplicated by provider CallSid; the DID is resolved globally so two tenants cannot own the same number; DNC, consent and quiet hours are checked before anything is created; then a PostgreSQL advisory lock keyed by organisation serialises stale cleanup, capacity count and insert. That gives one active call per retailer and an organisation cap without a distributed lock service. When it fails, it returns 409 or 429 before side effects. The schema has the uniqueness constraints to back this up.\n\n"
        "The session is the unit of isolation. Each call gets its own runner, transcript, order context and TTS queue; one DID is a route, not a session. The turn loop is listening → thinking → speaking → listening. The important scaling property is cancellation: speech during playback sets cancel_speaking, sends stop_audio, closes the TTS socket and drops late chunks, so a long answer never blocks the next turn. Tools are typed and validated server-side; the model cannot mutate price, stock or confirmation.\n\n"
        "Writes are replay-safe. Order, items, audit and outbox commit in one transaction. Outbox workers claim with SKIP LOCKED, so N workers do not double-deliver; retries are bounded and stale claims are reclaimed. Confirmation is bound to a canonical summary hash, so a stale read-back is rejected. Idempotency keys are organisation- and scope-scoped with a request fingerprint. Partition candidates are calls, transcripts and outbox.\n\n"
        "Then the honest bottleneck list. Each one has a design answer and a trigger: the database advisory lock becomes a distributed admission service at multi-region; the single primary gets replicas and partitions when read or write saturation appears; provider concurrency is managed with pools and quotas; queue starvation needs a sharded fair queue; session ownership moves to Redis when runners are multi-worker; long read-backs are shortened with streaming STT. None of the target answers is claimed as built.",
    )

    # 3 — decisions, evolution, NFR convergence -----------------------------
    slide = slide_base(prs)
    header(slide, "Scalability · decisions and evolution · 3 of 3", "Every decision has a scaling trigger; the NFR decides when to pull it")

    table_block(
        slide,
        0.62,
        1.28,
        [1.85, 1.85, 2.25, 1.65],
        [0.24] + [0.47] * 7,
        ["DECISION", "WHY IT SCALES NOW", "AT 5 LAKH / DAY", "TRIGGER"],
        [
            ("Modular monolith", "one transaction, ship while domain moves", "extract voice + worker tiers", "tier load or team ownership"),
            ("Outbox + retries", "no lost or duplicate side effects", "queue-per-domain / broker", "backlog or >1k events/s"),
            ("DB admission lock", "atomic without Redis", "distributed admission", "multi-region"),
            ("Least-loaded routing", "simple pool, no L7", "provider-aware pool + queue", "5k concurrent calls"),
            ("Single Postgres", "ACID order truth", "replicas + partitions", "read/write saturation"),
            ("Snapshot inventory", "honest, no fake stock", "live feed + reservation", "data contract"),
            ("Single region", "speed and simplicity", "multi-AZ → multi-region", "residency or latency"),
        ],
        size=6.5,
        header_size=6.4,
        body_fill=CARD,
    )

    # NFR convergence
    card(slide, 8.45, 1.28, 4.27, 3.52, fill=INK, border=INK)
    text(slide, 8.62, 1.34, 3.9, 0.2, "NFR CONVERGENCE", size=6.8, bold=True, color=DIM)
    text(slide, 9.86, 1.58, 1.5, 0.18, "TARGET", size=5.6, bold=True, color=AMBER)
    text(slide, 11.4, 1.58, 1.2, 0.18, "TODAY", size=5.6, bold=True, color=AMBER)
    nfr_items = [
        ("Throughput", "500k/day · 13.9/s", "100-call cap, no load test"),
        ("Concurrency", "5,000 peak", "2,500 avg modelled; not measured"),
        ("Latency", "p95 simple ≤1 s", "0.56–0.97 s local; no p95"),
        ("Consistency", "strong for orders", "single tx + summary hash"),
        ("Availability", "fail visible, no loss", "fallbacks; single DB"),
        ("Tenancy", "hard organisation scope", "server-derived, tested"),
    ]
    y = 1.82
    for label, target, today in nfr_items:
        text(slide, 8.62, y, 1.25, 0.2, label, size=6.3, bold=True, color=WHITE)
        text(slide, 9.86, y, 1.5, 0.2, target, size=6.1, color=BODY_DARK)
        text(slide, 11.4, y, 1.22, 0.2, today, size=5.8, color=DIM)
        y += 0.45
    text(slide, 8.62, 4.44, 3.95, 0.22, "Gap = the roadmap, not a hidden claim.", size=6.4, color=RGBColor(0xF0, 0xB4, 0x7A))

    # rollout
    phases = [
        ("PILOT", "5,000 retailers\n1 distributor · 2 languages\n4 weeks · 100-call test"),
        ("CLUSTER", "50,000 retailers\n10 distributors · 4 languages\nregional queues + provider mix"),
        ("NATIONAL", "500k calls/day\nmulti-region · 11 languages\ncarrier + OMS contracts"),
    ]
    x = 0.62
    for index, (title, body) in enumerate(phases):
        card(slide, x, 5.02, 3.9, 0.86, fill=INK if index == 2 else CARD, border=INK if index == 2 else LINE)
        text(slide, x + 0.16, 5.08, 3.55, 0.2, title, size=6.4, bold=True, color=AMBER if index < 2 else DIM)
        text(slide, x + 0.16, 5.27, 3.6, 0.58, body, size=6.5, color=INK if index < 2 else WHITE, spacing=1.05)
        x += 4.1

    text(slide, 0.62, 5.98, 12.0, 0.2, "GATE EACH PHASE ON THE NFR: provider error budget · queue wait p95 · connect p95 · tool success · cost per confirmed order · DNC / complaints.", size=6.8, color=INK)
    text(slide, 0.62, 6.28, 12.0, 0.2, "CONSIDER BEFORE NATIONAL: provider concurrency contracts · data residency · retention · consent evidence · DLQ operations · agreed RTO/RPO.", size=6.6, color=MUTED)
    text(slide, 0.62, 6.58, 12.0, 0.24, "Ask: a telephony sandbox and provider rate/concurrency contracts to run the 100-call test.", size=7.4, color=AMBER)

    footer(slide, 3)
    notes(
        slide,
        "This slide closes the loop between design decisions and the scalability NFR. Each row is a decision that is correct today and has a named trigger for change. Do not present the right-hand column as built; it is the evolution path.\n\n"
        "Modular monolith: one transaction is the reason the order loop is trustworthy. At scale, extract the voice runner and worker tiers first because they are already separate processes; leave order truth in one service until team ownership or load forces otherwise.\n\n"
        "Outbox and retries: the outbox is the correct first queue because it removes the dual-write window without adding a broker. When event volume or lag makes database polling the constraint, split a queue per domain or move to a broker. PostgreSQL admission: the advisory lock is free and atomic in one database; multi-region requires a shared admission service. Least-loaded routing: a database count is enough for a pilot; at 5,000 concurrent calls, move to provider-aware pools and a queue. Single Postgres: replicas for context reads, partitions for calls/transcripts, then regional sharding only on evidence. Snapshot inventory: the honest boundary becomes a live feed with reservation once a contract exists. Single region: multi-AZ first, multi-region only for residency or latency.\n\n"
        "The NFR table is the convergence point: throughput, concurrency, latency, consistency, availability and tenancy. The third column is today's evidence, including the gaps — no load test, no p95, single database. The gap is the roadmap, not a hidden claim.\n\n"
        "Rollout: a 5,000-retailer pilot with a 100-call carrier test; 50,000 with regional queues and a provider mix; 500,000 with multi-region and carrier/OMS contracts. Gate each phase on provider error budget, queue-wait p95, connect p95, tool success, cost per confirmed order and DNC/complaint rate. Before national, settle provider concurrency contracts, data residency, retention, consent evidence, DLQ operations and RTO/RPO. The ask is a telephony sandbox and provider contracts to run the load test — not a national commitment.",
    )

    path = OUT / "MARICO_Scalability_Approach.pptx"
    prs.save(path)
    return path


if __name__ == "__main__":
    print(make_solution_deck())
    print(make_scalability_deck())
