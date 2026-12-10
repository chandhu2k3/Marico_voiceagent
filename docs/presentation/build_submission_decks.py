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

    # 1 — capacity maths and reference architecture -------------------------
    slide = slide_base(prs)
    header(slide, "Scalability approach · 1 of 3", "5 lakh calls/day is a queueing and provider-capacity problem")

    math_cards = [
        ("500,000", "calls / day"),
        ("10 h", "calling window"),
        ("3 min", "average call"),
        ("2,500", "average concurrent"),
        ("5,000", "peak at 2×"),
        ("13.9", "call starts / second"),
    ]
    x = 0.62
    for value, label in math_cards:
        card(slide, x, 1.34, 1.9, 0.82)
        text(slide, x + 0.12, 1.42, 1.66, 0.34, value, size=15, bold=True, color=INK)
        text(slide, x + 0.12, 1.77, 1.66, 0.2, label, size=6.8, color=MUTED)
        x += 2.0
    text(slide, 0.62, 2.2, 12.0, 0.2, "500,000 × 3 min ÷ 600 min = 2,500 concurrent. Arithmetic, not measured throughput.", size=7.4, color=MUTED)

    flow = [
        ("Campaign scheduler", "quotas · windows · consent"),
        ("Sharded queue", "region · distributor · language"),
        ("Stateless runners", "Redis session ownership"),
        ("Provider pools", "telephony · STT · LLM · TTS"),
        ("Domain APIs", "Postgres · Redis · outbox"),
    ]
    x = 0.62
    for index, (title, body) in enumerate(flow):
        highlighted = index == 2
        card(slide, x, 2.56, 2.22, 0.85, fill=INK if highlighted else CARD, border=INK if highlighted else LINE)
        text(slide, x + 0.14, 2.65, 1.95, 0.34, title, size=8.2, bold=True, color=WHITE if highlighted else INK)
        text(slide, x + 0.14, 2.99, 1.95, 0.34, body, size=6.8, color=DIM if highlighted else MUTED)
        if index < len(flow) - 1:
            arrow(slide, x + 2.24, 2.92, 0.1, 0.13)
        x += 2.37

    card(slide, 0.62, 3.62, 5.95, 1.95)
    text(slide, 0.8, 3.7, 5.5, 0.2, "CONTROLS THAT KEEP IT STABLE", size=7, bold=True, color=AMBER)
    bullets(
        slide,
        0.8,
        3.96,
        5.55,
        1.55,
        [
            "Per-tenant, per-agent and per-provider quotas; 429 before overload.",
            "Backpressure, circuit breakers and health-based provider routing.",
            "Retries with jitter/backoff, dead-letter queues, idempotent attempts.",
            "Queue wait, p95 connect and tool success as SLOs.",
            "Cost per confirmed order tracked per tenant and provider.",
            "Stuck sessions reclaimed; queue backlog alerted.",
        ],
        size=7.8,
        space=3,
    )

    card(slide, 6.75, 3.62, 5.96, 1.95, fill=INK, border=INK)
    text(slide, 6.95, 3.7, 5.5, 0.2, "TRADE-OFF", size=7, bold=True, color=DIM)
    text(
        slide,
        6.95,
        3.98,
        5.45,
        1.0,
        "An async queue and stateless runners buy burst tolerance and independent scaling, but add eventual consistency, orchestration and DLQ operations. Start single-region with partitioned tables; split regions only when latency, residency or provider coverage demands it.",
        size=9,
        color=WHITE,
        spacing=1.25,
    )
    text(
        slide,
        6.95,
        5.0,
        5.45,
        0.4,
        "The queue is also where consent, quiet hours and frequency caps are enforced.",
        size=8,
        color=DIM,
    )

    card(slide, 0.62, 5.75, 12.09, 0.66, fill=SOFT, border=SOFT)
    text(slide, 0.8, 5.84, 11.7, 0.22, "Binding constraints", size=7, bold=True, color=AMBER)
    text(slide, 0.8, 6.04, 11.7, 0.26, "Provider concurrency and ₹/minute — not the database alone. Today: one database, a 100-call admission cap and no load test.", size=8.2, color=INK)
    footer(slide, 1)
    notes(
        slide,
        "Do the arithmetic in the room: 500,000 calls at 3 minutes is 1.5 million call-minutes; over a 10-hour window that is 2,500 concurrent calls on average, 5,000 at 2× peak, and 13.9 call starts per second. Label it capacity planning, not measured throughput — no load test has been run.\n\n"
        "The queue is the shock absorber. The scheduler enforces quotas and calling windows; the queue is sharded by region, distributor and language so one noisy tenant or language cannot starve the rest; runners are stateless with Redis session ownership; provider pools cap concurrency per vendor; domain APIs keep the business rules shared.\n\n"
        "The binding constraint at this volume is telephony and voice-provider concurrency and cost per minute, not PostgreSQL. That is why the scaling plan invests in provider pools, backpressure and cost controls before it invests in database sharding.\n\n"
        "Trade-off: an async pipeline adds eventual consistency and operational surface (DLQ, replay, orchestration). We start single-region, partition the large tables, and split regions only when latency, residency or provider coverage justifies it.\n\n"
        "Current reality: modular monolith, one database, an atomic 100-call organisation admission cap, one active call per retailer, and per-agent ceilings. No load test, no fair queue, no external admission service.",
    )

    # 2 — regions, languages, distributors, provider failure -----------------
    slide = slide_base(prs)
    header(slide, "Scalability approach · 2 of 3", "Scale the edges; keep one conversation core")

    columns = [
        ("REGIONS & DATA", [
            "Regional call routing; data residency per market.",
            "Partition calls and transcripts; read replicas for context.",
            "Regional runners own sessions; one domain contract.",
            "RTO/RPO agreed with the business before launch.",
        ]),
        ("LANGUAGES", [
            "11 voices configured; 4 live-exercised.",
            "Per-language prompt, pronunciation and QA packs.",
            "Measure ASR accuracy per accent; do not promise unverified voices.",
            "Human fallback for unsupported or low-confidence turns.",
        ]),
        ("DISTRIBUTORS", [
            "One adapter per distributor: stock, price, order ack.",
            "Snapshot freshness contract and explicit timestamp.",
            "Idempotent order IDs; replay-safe acknowledgement.",
            "Regional catalogue and pack differences behind one domain API.",
        ]),
        ("PROVIDER FAILURE", [
            "Multi-provider pools for telephony and TTS.",
            "Circuit breakers and health-based routing.",
            "Failover to REST TTS; alternative STT path.",
            "DLQ plus callback recovery; never fake success.",
        ]),
    ]
    x = 0.62
    for title, items in columns:
        card(slide, x, 1.34, 2.92, 2.1)
        text(slide, x + 0.16, 1.43, 2.6, 0.2, title, size=7, bold=True, color=AMBER)
        bullets(slide, x + 0.16, 1.7, 2.62, 1.68, items, size=8.6, space=5, leading=1.1)
        x += 3.04

    # current vs target
    card(slide, 0.62, 3.54, 4.95, 0.9)
    text(slide, 0.8, 3.61, 4.5, 0.2, "TODAY", size=7, bold=True, color=MUTED)
    text(slide, 0.8, 3.82, 4.6, 0.55, "1 region · 1 PostgreSQL · 1 provider path\nbrowser channel demonstrated · no load test", size=8.8, color=INK, spacing=1.2)
    arrow(slide, 5.68, 3.9, 0.28, 0.16)
    card(slide, 6.1, 3.54, 6.61, 0.9, fill=INK, border=INK)
    text(slide, 6.3, 3.61, 6.1, 0.2, "TARGET — PROPOSED, NOT IMPLEMENTED", size=7, bold=True, color=AMBER)
    text(slide, 6.3, 3.82, 6.2, 0.55, "multi-AZ managed PostgreSQL · regional runners · provider pools\nDLQ · agreed RTO/RPO · partitioned calls and transcripts", size=8.8, color=WHITE, spacing=1.2)

    # failure drills
    text(slide, 0.62, 4.55, 12.0, 0.2, "FAILURE DRILLS BEFORE NATIONAL — PROPOSED", size=7, bold=True, color=AMBER)
    drills = [
        ("Provider outage", "circuit breaker → alternate provider → DLQ replay"),
        ("Region loss", "regional runners · data residency · agreed RTO/RPO"),
        ("Language regression", "per-language eval set · human fallback"),
    ]
    x = 0.62
    for title, body in drills:
        card(slide, x, 4.77, 3.9, 0.82)
        text(slide, x + 0.16, 4.85, 3.6, 0.22, title, size=8.4, bold=True)
        text(slide, x + 0.16, 5.1, 3.6, 0.4, body, size=7.6, color=MUTED, spacing=1.1)
        x += 4.1

    card(slide, 0.62, 5.72, 12.09, 0.55, fill=SOFT, border=SOFT)
    text(slide, 0.8, 5.78, 3.0, 0.2, "THE PRINCIPLE", size=7, bold=True, color=AMBER)
    text(slide, 0.8, 5.96, 11.7, 0.26, "Fork the data and compliance edges — never the order rules. One conversation core, many local adapters.", size=8.6, bold=True, color=INK)
    text(slide, 0.62, 6.4, 12.0, 0.24, "None of the target controls above is implemented today: single region, single database, no provider failover, no load test.", size=7.6, color=MUTED)
    footer(slide, 2)
    notes(
        slide,
        "The core stays one product. Regions, languages, distributors and providers are edges with their own tests and owners. If every market forks the agent logic, quality and auditability collapse.\n\n"
        "Regions: route calls to the nearest runner, keep data resident where required, partition call and transcript tables, and use read replicas for context reads. Revisit when latency or residency forces a split — not before.\n\n"
        "Languages: 11 Bulbul voices are configured. Hindi, English in mixed turns, Telugu (switch) and Gujarati (greeting/identity) were exercised live; the other seven are configured but not live-verified. Each language needs its own prompt, pronunciation and QA pack, and we measure ASR accuracy per accent instead of promising coverage.\n\n"
        "Distributors: each distributor adapter translates stock, price and order acknowledgement into one domain contract. Snapshot freshness is explicit; dated stock is never called live. Order IDs are idempotent so a retry cannot duplicate an order.\n\n"
        "Provider failure: multi-provider pools, circuit breakers, health-based routing, REST TTS fallback, DLQ and callback recovery. Today only the REST TTS fallback and honest-error paths exist; alternate-provider failover is proposed.\n\n"
        "Say plainly: everything on the target side is proposed. The prototype is single-region with one database.",
    )

    # 3 — rollout, gates, economics, risks ----------------------------------
    slide = slide_base(prs)
    header(slide, "Scalability approach · 3 of 3", "Prove the loop, prove the operations, then add capacity")

    phases = [
        ("PILOT", "5,000 retailers · 1 distributor\n2 languages · 4 weeks\nhuman A/B baseline"),
        ("CLUSTER", "50,000 retailers · 10 distributors\n4 languages · regional queues\nprovider mix and quotas"),
        ("NATIONAL", "5 lakh calls/day · multi-region\n11 languages · carrier + OMS contracts\nfull observability and DLQ"),
    ]
    x = 0.62
    for index, (title, body) in enumerate(phases):
        card(slide, x, 1.34, 3.95, 1.0, fill=INK if index == 2 else CARD, border=INK if index == 2 else LINE)
        text(slide, x + 0.2, 1.41, 3.5, 0.2, title, size=7, bold=True, color=AMBER if index < 2 else DIM)
        text(slide, x + 0.2, 1.62, 3.55, 0.68, body, size=8.2, color=INK if index < 2 else WHITE, spacing=1.12)
        x += 4.07

    card(slide, 0.62, 2.5, 5.95, 1.6)
    text(slide, 0.8, 2.58, 5.5, 0.2, "GATES BETWEEN PHASES", size=7, bold=True, color=AMBER)
    bullets(
        slide,
        0.8,
        2.83,
        5.55,
        1.2,
        [
            "Connect, confirmation and AOV versus the human baseline.",
            "Cost per confirmed order, escalation and complaint rate.",
            "p95 latency, tool success, queue wait and DNC compliance.",
            "Owner: sales ops and finance; reviewed weekly.",
            "Scale the next phase only when the gate is met.",
        ],
        size=8.4,
        space=4,
    )

    card(slide, 6.75, 2.5, 5.96, 1.6, fill=INK, border=INK)
    text(slide, 6.95, 2.58, 5.5, 0.2, "CONCURRENCY AND LOAD BALANCING", size=7, bold=True, color=DIM)
    bullets(
        slide,
        6.95,
        2.83,
        5.45,
        1.2,
        [
            "One DID carries many legs; each call gets its own runner and order context.",
            "Least-loaded active agent + per-agent ceiling (default 10).",
            "Atomic org admission cap (100 today); 429 before overload.",
            "Target: provider-aware pools and queue; external L7 only when justified.",
        ],
        size=7.8,
        color=WHITE,
        space=3,
        leading=1.05,
    )

    risk_rows = [
        ("Carrier quality / caller ID", "Multi-provider sandbox before scale"),
        ("ASR accuracy by accent", "Per-language QA; human fallback"),
        ("Hallucination", "Deterministic tools + audit + hash"),
        ("Inventory freshness", "Snapshot contract with an SLA"),
        ("Consent / TRAI compliance", "Gate at dial + evidence + DNC"),
        ("No OMS contract", "Adapter + idempotent submission"),
    ]
    table_block(
        slide,
        0.62,
        4.26,
        [3.6, 8.49],
        [0.26] + [0.31] * 6,
        ["RISK", "MITIGATION"],
        risk_rows,
        size=7.6,
        header_size=7,
    )

    text(slide, 0.62, 6.55, 12.0, 0.24, "Ask: a telephony sandbox, distributor data contracts, and decisions on GST, live inventory and distributor identity.", size=8.6, color=AMBER)
    footer(slide, 3)
    notes(
        slide,
        "Close with sequencing, not ambition. Phase 1 is a four-week pilot with one distributor, two languages and 5,000 retailers, A/B against the existing human calling baseline. Phase 2 is a cluster: 50,000 retailers, ten distributors, four languages, regional queues and a provider mix. Phase 3 is national: 500,000 calls a day, multi-region, eleven languages, carrier and OMS contracts.\n\n"
        "Gates are pre-registered: connect, confirmation and AOV versus the human baseline; escalation and complaint rate; p95 latency, tool success, queue wait and DNC compliance. Cost per confirmed order is one gate metric, not the pitch. If a gate fails, fix the loop instead of adding capacity.\n\n"
        "Concurrency and load balancing: one DID is not one call. Each leg gets its own runner, transcript and order context. The agent pool routes to the least-loaded active agent with a per-agent ceiling (default 10); organisation admission is atomic with a 429 when full. Today this is database-backed routing, not an external L7 balancer. At national scale it becomes provider-aware pools plus a durable queue; add an L7 only when evidence demands it.\n\n"
        "Risks: carrier quality and caller ID; ASR accuracy across accents; hallucination; inventory freshness; consent/TRAI compliance; and the missing OMS contract. Each has an owner and a mitigation, and none is presented as solved.\n\n"
        "The ask is concrete: a telephony sandbox, distributor data contracts, and business decisions on GST, live inventory and distributor identity. Not a national rollout commitment.",
    )

    path = OUT / "MARICO_Scalability_Approach.pptx"
    prs.save(path)
    return path


if __name__ == "__main__":
    print(make_solution_deck())
    print(make_scalability_deck())
