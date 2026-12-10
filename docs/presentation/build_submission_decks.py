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

    # 1 — business problem and product ---------------------------------------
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
        ],
        size=9.5,
        color=RGBColor(0xE4, 0xE2, 0xDC),
        space=7,
    )
    text(
        slide,
        0.72,
        5.42,
        6.5,
        0.5,
        "Impact hypothesis: wider coverage, consistent execution and better replenishment — measured in a pilot, never asserted as a percentage.",
        size=8.2,
        color=RGBColor(0xF0, 0xB4, 0x7A),
        spacing=1.1,
    )

    card(slide, 7.72, 0.95, 4.95, 4.95, fill=DARK_CARD, border=DARK_LINE)
    text(slide, 7.98, 1.1, 4.4, 0.2, "THE PRODUCT", size=7.5, bold=True, color=AMBER)
    text(
        slide,
        7.98,
        1.38,
        4.42,
        1.0,
        "One conversation that ends in a structured order the distributor can act on — with evidence of exactly what the retailer approved.",
        size=11,
        color=WHITE,
        spacing=1.12,
    )
    rule(slide, 7.98, 2.45, 4.35, color=DARK_LINE)
    text(slide, 7.98, 2.56, 4.4, 0.2, "WHAT IT DOES", size=7.5, bold=True, color=DIM)
    bullets(
        slide,
        7.98,
        2.82,
        4.35,
        1.5,
        [
            "Runs language → identity → discovery → order → confirmation.",
            "Uses deterministic tools for price, pack, stock, totals, DNC.",
            "Handles interruption, callbacks, complaints and language switching.",
            "Leaves audit, summary hash and outbox evidence for every order.",
        ],
        size=8,
        color=BODY_DARK,
        space=4,
    )
    text(slide, 7.98, 4.36, 4.35, 0.2, "USERS", size=7.5, bold=True, color=DIM)
    text(slide, 7.98, 4.58, 4.35, 0.24, "Retailer · telecaller · distributor · sales manager", size=7.6, color=BODY_DARK)
    text(slide, 7.98, 4.96, 4.35, 0.2, "NOT CLAIMED", size=7.5, bold=True, color=AMBER)
    text(slide, 7.98, 5.18, 4.4, 0.55, "PSTN call · live inventory · GST · live OMS · production availability", size=7.8, color=RGBColor(0xF0, 0xB4, 0x7A), spacing=1.05)

    stats = [
        ("94", "backend tests pass"),
        ("6/6", "live LLM behaviour evals"),
        ("54", "golden cases (24 automated)"),
        ("11", "voices configured; 4 live-exercised"),
    ]
    x = 0.72
    for value, label in stats:
        card(slide, x, 6.05, 2.86, 0.82, fill=DARK_CARD, border=DARK_LINE)
        text(slide, x + 0.18, 6.12, 2.5, 0.32, value, size=16, bold=True, color=WHITE)
        text(slide, x + 0.18, 6.44, 2.55, 0.34, label, size=6.9, color=DIM, spacing=1.0)
        x += 2.98
    footer(slide, 1, dark=True)
    notes(
        slide,
        "Open with the business, not the stack. General Trade is a repeated conversation business: check stock, recommend, capture an order, confirm. Human capacity caps coverage; availability, language and caller discipline make execution inconsistent. The product is not an IVR and not a chatbot. It is an AI seller that can finish the job and leave evidence.\n\n"
        "Name the users: the retailer gets a conversation in their language at their convenience; the telecaller and sales manager get coverage and audit; the distributor gets a structured, stock-validated order. Cross-sell is consent-based, not a script.\n\n"
        "State the impact hypothesis carefully: wider coverage, consistent execution, better replenishment and lower cost per order are hypotheses, not results. The pilot is how we test them. Do not quote a percentage.\n\n"
        "Evidence today: 94 backend tests, 6/6 live behavioural evals, 54 golden cases (24 automated), 11 voices configured with 4 exercised live. Boundaries: browser voice, synthetic data, dated inventory, unresolved GST, no live OMS, no PSTN call claimed.",
    )

    # 2 — product journey and functional requirements ------------------------
    slide = slide_base(prs)
    header(slide, "Product capabilities and functional requirements", "One call, seven stages, no invented truth")

    card(slide, 0.62, 1.28, 5.0, 4.78)
    text(slide, 0.8, 1.36, 4.5, 0.2, "CUSTOMER JOURNEY", size=7, bold=True, color=AMBER)
    journey = [
        ("1", "Language choice", "Asked first; explicit switch stays stable."),
        ("2", "Identity", "Confirm the store before any history is disclosed."),
        ("3", "Discovery", "Purchase history plus a current shelf-stock question."),
        ("4", "Recommend", "One relevant cross-sell, only with consent."),
        ("5", "Order", "Pack identity, quantity, mapped snapshot stock."),
        ("6", "Confirm", "Read-back, explicit yes, canonical summary hash."),
        ("7", "Record", "Audit and outbox; OMS handoff is blocked."),
    ]
    y = 1.68
    for number, title, body in journey:
        text(slide, 0.8, y, 0.24, 0.2, number, size=8, bold=True, color=AMBER)
        text(slide, 1.12, y - 0.01, 4.2, 0.2, title, size=8.6, bold=True)
        text(slide, 1.12, y + 0.17, 4.25, 0.28, body, size=6.9, color=MUTED)
        y += 0.6
    text(slide, 0.8, 5.64, 4.6, 0.3, "Channel: browser demonstrated. PSTN adapters in code; no live DID.", size=6.6, color=MUTED)

    card(slide, 6.02, 1.28, 6.7, 1.85)
    text(slide, 6.2, 1.36, 3.0, 0.2, "P0 · TRUTH LOOP", size=7, bold=True, color=GREEN)
    badge(slide, 11.3, 1.34, 1.22, 0.2, "SHIPPED · TESTED", fill=GREEN, color=WHITE, size=6.2)
    text(
        slide,
        6.2,
        1.62,
        6.35,
        0.95,
        "Voice session · retailer identity · language choice and switch · history personalisation · pack discovery · snapshot stock · quantity clarification · draft order · explicit confirmation · structured order · DNC · callback · barge-in",
        size=8.4,
        color=INK,
        spacing=1.2,
    )
    text(slide, 6.2, 2.84, 6.3, 0.2, "Evidence: 94 backend tests · P0 golden set · live order run", size=6.5, color=MUTED)

    card(slide, 6.02, 3.25, 6.7, 1.45)
    text(slide, 6.2, 3.33, 3.0, 0.2, "P1 · PILOT OPERATIONS", size=7, bold=True, color=AMBER)
    badge(slide, 11.3, 3.31, 1.22, 0.2, "SHIPPED · TESTED", fill=GREEN, color=WHITE, size=6.2)
    text(
        slide,
        6.2,
        3.59,
        6.35,
        0.65,
        "Campaign queue · DID registry · agent routing and load balancing · consent-gated outbound · callback retry and reschedule · metrics · worker process · rate limits · WebSocket ticket",
        size=8.4,
        color=INK,
        spacing=1.18,
    )
    text(slide, 6.2, 4.42, 6.3, 0.2, "Evidence: integration tests for campaigns, telephony, callbacks and admission", size=6.5, color=MUTED)

    card(slide, 6.02, 4.82, 6.7, 1.15, fill=SOFT, border=SOFT)
    text(slide, 6.2, 4.9, 3.0, 0.2, "DEFERRED / BLOCKED", size=7, bold=True, color=RED)
    badge(slide, 11.3, 4.88, 1.22, 0.2, "NAMED, NOT FAKED", fill=RED, color=WHITE, size=6.2)
    text(
        slide,
        6.2,
        5.16,
        6.35,
        0.42,
        "Live OMS · GST · live inventory · distributor legal names · SIP warm transfer · unattended autodial · 100-call carrier test · multi-region",
        size=8.2,
        color=MUTED,
        spacing=1.14,
    )
    text(slide, 6.2, 5.68, 6.3, 0.2, "Each needs a contract, policy or carrier — not more code.", size=6.5, color=MUTED)

    card(slide, 0.62, 6.16, 12.1, 0.52, fill=INK, border=INK)
    text(
        slide,
        0.82,
        6.24,
        11.75,
        0.34,
        "Business rules enforced: sellable packs only · distributor billing price · no GST invention · DNC wins · consent before cross-sell · no OMS claim",
        size=7.6,
        color=WHITE,
    )
    footer(slide, 2)
    notes(
        slide,
        "This is the product on one slide. Walk the seven stages left to right, then map them to the FR cards on the right.\n\n"
        "Stage 1 language: the agent asks first and keeps the switch stable after confirmation. Stage 2 identity: a store name confirmation gates history; ANI alone is not identity. Stage 3 discovery: history plus a question about current shelf stock; history is never presented as shelf stock. Stage 4 recommendation: one relevant cross-sell with permission, not a catalogue dump. Stage 5 order: sellable packs, no box conversion, validation against the mapped distributor snapshot. Stage 6 confirmation: read-back from persisted state, explicit yes, summary hash; a stale read-back is rejected. Stage 7 record: audit and outbox in the same transaction; OMS handoff is blocked without a contract.\n\n"
        "Use the priority cards to show discipline. P0 is what makes the order loop truthful and safe. P1 is what an operator needs for a pilot. Deferred items are named because they need a carrier, a contract, a policy or authoritative data — not because they were forgotten. Cross-sell is deliberately P1/partial: one prompt-guided suggestion, not a learned ranking.\n\n"
        "Close on the business-rule bar. Those six rules are why a retailer can trust the agent with an order. They are enforced in the backend, not in the prompt.",
    )

    # 3 — HLD, stack, patterns and decisions --------------------------------
    slide = slide_base(prs)
    header(slide, "High-level design, patterns and architectural decisions", "Deterministic core, provider adapters, one transactional truth")

    # HLD
    card(slide, 0.62, 1.28, 3.55, 0.4, fill=SOFT)
    text(slide, 0.76, 1.34, 2.4, 0.2, "Browser mic + typed", size=7.4, bold=True)
    badge(slide, 3.2, 1.33, 0.82, 0.18, "DEMO", fill=GREEN, color=WHITE, size=6.2)
    card(slide, 4.3, 1.28, 4.0, 0.4, fill=SOFT)
    text(slide, 4.44, 1.34, 2.9, 0.2, "Twilio DID · inbound / outbound", size=7.4, bold=True)
    badge(slide, 7.22, 1.33, 0.92, 0.18, "CODE READY", fill=AMBER, color=WHITE, size=6.2)
    down_arrow(slide, 2.35, 1.72, 0.12, 0.1)
    down_arrow(slide, 6.2, 1.72, 0.12, 0.1)

    card(slide, 0.62, 1.86, 7.68, 0.34, fill=CARD)
    text(slide, 0.78, 1.92, 7.35, 0.22, "ACCESS — HTTPS/WSS · JWT + short-lived ticket · rate limit · tenant scope · stateless × N", size=6.7, color=INK)
    down_arrow(slide, 4.4, 2.22, 0.12, 0.1)

    card(slide, 0.62, 2.36, 5.1, 0.52, fill=CARD)
    text(slide, 0.78, 2.42, 4.8, 0.2, "REALTIME VOICE — 1 runner per call", size=6.6, bold=True, color=AMBER)
    text(slide, 0.78, 2.6, 4.8, 0.24, "VAD · barge-in · streaming TTS · isolated order context", size=6.7, color=INK)
    arrow(slide, 5.8, 2.57, 0.16, 0.1)
    card(slide, 6.0, 2.36, 2.3, 0.52, fill=CARD)
    text(slide, 6.14, 2.42, 2.05, 0.2, "PROVIDERS", size=6.6, bold=True, color=AMBER)
    text(slide, 6.14, 2.6, 2.05, 0.24, "Twilio · Sarvam · OMS stub", size=6.5, color=MUTED)
    down_arrow(slide, 4.4, 2.9, 0.12, 0.1)

    card(slide, 0.62, 3.04, 7.68, 0.48, fill=INK, border=INK)
    text(slide, 0.8, 3.1, 7.3, 0.2, "DOMAIN CORE — MODULAR MONOLITH · same rules for voice and REST", size=6.5, bold=True, color=WHITE)
    text(slide, 0.8, 3.28, 7.3, 0.2, "identity · retailer · catalogue · inventory · orders · suppression · campaigns · calls · platform · audit", size=6.5, color=BODY_DARK)
    down_arrow(slide, 4.4, 3.54, 0.12, 0.1)

    card(slide, 0.62, 3.68, 2.95, 0.44, fill=CARD)
    text(slide, 0.76, 3.73, 2.7, 0.2, "POSTGRESQL", size=6.4, bold=True, color=AMBER)
    text(slide, 0.76, 3.89, 2.7, 0.2, "orders + audit · ACID", size=6.5, color=INK)
    card(slide, 3.68, 3.68, 1.35, 0.44, fill=CARD)
    text(slide, 3.8, 3.73, 1.15, 0.2, "REDIS", size=6.4, bold=True, color=AMBER)
    text(slide, 3.8, 3.89, 1.15, 0.2, "limits", size=6.5, color=INK)
    card(slide, 5.13, 3.68, 3.17, 0.44, fill=CARD)
    text(slide, 5.27, 3.73, 2.95, 0.2, "WORKER + OUTBOX", size=6.4, bold=True, color=AMBER)
    text(slide, 5.27, 3.89, 2.95, 0.2, "SKIP LOCKED · retries · DLQ", size=6.5, color=INK)
    text(slide, 0.62, 4.2, 7.68, 0.2, "Order truth is strongly consistent; notifications and analytics are allowed to be eventual.", size=6.5, color=MUTED)

    # stack
    card(slide, 8.5, 1.28, 4.22, 3.12)
    text(slide, 8.66, 1.36, 3.9, 0.2, "TECHNOLOGY", size=6.6, bold=True, color=AMBER)
    stack = [
        ("VOICE & AI", "Sarvam Saaras STT · Sarvam-105B chat · Bulbul streaming TTS (REST fallback)"),
        ("APPLICATION", "FastAPI · SQLAlchemy 2 async · Pydantic v2 · Next.js 16 · React 19 · TypeScript"),
        ("DATA & RELIABILITY", "PostgreSQL 16 · Redis 7 · outbox · idempotency keys · audit · snapshots"),
        ("OPERATIONS", "Prometheus · rate limits · worker entrypoint · CI: Ruff · Mypy · 94 tests · build"),
    ]
    y = 1.62
    for title, body in stack:
        text(slide, 8.66, y, 3.9, 0.18, title, size=6.2, bold=True, color=MUTED)
        text(slide, 8.66, y + 0.17, 3.9, 0.4, body, size=6.8, color=INK, spacing=1.05)
        y += 0.67

    # patterns
    card(slide, 0.62, 4.5, 12.1, 0.44, fill=SOFT, border=SOFT)
    text(slide, 0.8, 4.56, 1.2, 0.2, "PATTERNS", size=6.2, bold=True, color=AMBER)
    text(
        slide,
        1.75,
        4.56,
        10.8,
        0.28,
        "Modular monolith · ports & adapters · repository/service layer · explicit state machine · transactional outbox · idempotency key · replay-safe confirmation",
        size=6.8,
        color=INK,
    )

    # decisions
    table_block(
        slide,
        0.62,
        5.05,
        [2.2, 4.1, 3.3, 2.5],
        [0.22] + [0.3] * 5,
        ["DECISION", "WHY WE MADE IT", "WHAT IT COSTS", "REVISIT WHEN"],
        [
            ("Modular monolith", "One transaction for order, audit and outbox; ship while the domain moves", "Less independent scaling and deploy", "Tier load or team ownership"),
            ("Ports & adapters", "Swap Twilio, Sarvam or OMS without rewriting business rules", "Interfaces and contract tests", "Second provider or live OMS"),
            ("Deterministic vs LLM", "LLM interprets; backend owns price, stock, totals, confirmation, DNC", "Extra validation and tool rounds", "Never for money or stock"),
            ("PostgreSQL + hash", "ACID orders; stale read-back rejected; replay returns the same order", "Single DB; no revision ledger yet", "OMS revision policy or multi-region"),
            ("Outbox + idempotency", "No lost or duplicate side effects; webhook dedupe by CallSid", "Retry states; idempotent consumers", "Broker at higher volume"),
        ],
        size=6.4,
        header_size=6.2,
    )
    footer(slide, 3)
    notes(
        slide,
        "This is the HLD plus the decisions that make it defensible. Walk the tiers: channel, stateless access, one voice runner per call, the deterministic domain core, the data tier and the provider edge. The LLM is not the system of record. Price, pack identity, stock, totals, confirmation and DNC are backend functions. That is why the agent cannot invent an order.\n\n"
        "Patterns are real, not decoration. Modular monolith: one codebase, explicit modules, one database. Ports and adapters: Twilio media/outbound and Sarvam voice are isolated modules; OMS is a configured stub, not an adapter. Repository/service layer: modules own their models and services. Explicit state machine: call session and order statuses. Transactional outbox: business mutation and event commit together. Idempotency key: organisation/scope/fingerprint with replay, conflict and in-progress states. Replay-safe confirmation: canonical summary hash and no duplicate outbox event.\n\n"
        "Read the decision table as trade-offs, not slogans. Monolith: correctness and speed now, less independent scaling. Adapters: less lock-in, more interface maintenance. Deterministic core: correctness, extra tool latency. PostgreSQL: ACID, single failure domain. Hash confirmation: strong evidence, no immutable revision ledger yet. Outbox: no lost effects, more retry states. If asked 'why not microservices', the answer is distributed transactions around orders before the boundaries are proven.\n\n"
        "Evidence: 94 tests; the 6/6 evals are behavioural, not unit tests. The OMS edge is blocked, not faked.",
    )

    # 4 — LLD, NFRs, challenges ---------------------------------------------
    slide = slide_base(prs)
    header(slide, "Low-level design, NFRs and trade-offs", "Strong order truth, honest failure, measured latency")

    card(slide, 0.62, 1.28, 5.95, 2.9)
    text(slide, 0.8, 1.36, 5.5, 0.2, "WRITE PATH · WHAT HAPPENS ON A TURN", size=7, bold=True, color=AMBER)
    text(
        slide,
        0.8,
        1.64,
        5.6,
        2.4,
        "Admission: dedupe by CallSid → global DID → DNC/consent → advisory lock (one active call per retailer, org cap) → session + signed token.\n\nTurn: VAD → STT → LLM/tools → validation → TTS; speech cancels TTS and the new utterance becomes the next turn.\n\nCommit: order + items + audit + outbox in one transaction.\n\nConfirm: canonical summary hash; stale read-back → 409; replay returns the same order.\n\nAsync: outbox SKIP LOCKED → retries → DLQ; notifications eventual.",
        size=6.9,
        color=INK,
        spacing=1.12,
    )
    text(slide, 0.8, 3.86, 5.55, 0.24, "Same rules for voice and REST. No tool bypasses validation.", size=6.5, color=MUTED)

    nfr_rows = [
        ("Latency", "0.56–0.97 s simple turn; 1.7–3.0 s order/confirm", "Local, not SLA; STT is REST"),
        ("Consistency", "Strong orders; hash-bound confirmation", "No revision ledger yet"),
        ("Availability", "TTS→REST, mic→typed, provider error→callback, DNC fails closed", "Single DB; no multi-region"),
        ("Security", "Argon2id · JWT · RBAC · tenant scope · audit · synthetic lock", "No SSO/KMS; signatures optional"),
        ("Observability", "Prometheus; per-turn latency; structured logs", "No traces, p95 SLOs, budgets"),
        ("Scale", "Atomic org admission 100; one active call/retailer", "Not load-tested; provider limits unknown"),
    ]
    table_block(
        slide,
        6.75,
        1.28,
        [1.0, 3.35, 2.15],
        [0.22] + [0.42] * 6,
        ["NFR", "ACHIEVED TODAY", "HONEST LIMIT"],
        nfr_rows,
        size=6.3,
        header_size=6.2,
    )

    text(slide, 0.62, 4.28, 12.0, 0.2, "CHALLENGES WE HIT — AND THE RESPONSE", size=6.8, bold=True, color=AMBER)
    challenges = [
        ("Latency vs correctness", "Streaming TTS + preloaded brief; order turns stay honest at 1.7–3.0 s."),
        ("Multilingual accents", "Language-first flow; 11 voices, 4 live-exercised; human fallback."),
        ("Interruption", "Server barge-in: stop_audio, flush playback, answer the new turn only."),
        ("Stock, GST, OMS gaps", "Snapshot stock, unresolved tax, blocked OMS; no invented facts."),
        ("Scale unknowns", "Atomic admission and outbox now; load test and provider contracts next."),
    ]
    x = 0.62
    for title, body in challenges:
        card(slide, x, 4.52, 2.32, 1.12)
        text(slide, x + 0.14, 4.6, 2.05, 0.36, title, size=7.2, bold=True)
        text(slide, x + 0.14, 4.98, 2.05, 0.6, body, size=6.3, color=MUTED, spacing=1.05)
        x += 2.44

    text(slide, 0.62, 5.78, 12.0, 0.2, "TRADE-OFFS WE MADE EXPLICIT", size=6.8, bold=True, color=AMBER)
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
        card(slide, x, 6.02, 1.93, 0.4, fill=CARD)
        text(slide, x + 0.05, 6.1, 1.83, 0.24, chip, size=6.7, bold=True, color=INK, align=PP_ALIGN.CENTER)
        x += 2.0
    text(slide, 0.62, 6.55, 12.0, 0.24, "No fabricated success: every failure returns an honest error, a callback or an escalation.", size=7.2, color=MUTED)

    footer(slide, 4)
    notes(
        slide,
        "This slide is the bridge between design and evidence. Left: the write path. Right: what we actually achieve, with the limit next to it.\n\n"
        "Admission is where scale and safety meet: webhook signature and CallSid dedupe, global DID resolution, DNC/consent, then one atomic advisory lock covering stale cleanup, capacity count and insert. One retailer can have one active call; different retailers run in parallel; the organisation cap returns 429 before overload. The turn loop is VAD → STT → LLM/tools → validation → TTS. Speech during playback triggers barge-in: cancel TTS, stop_audio, flush, and handle the new utterance as the next turn. Commit is one transaction for order, items, audit and outbox. Confirmation binds to a summary hash; a stale read-back returns 409; replay returns the same order without a second event. Async is outbox with SKIP LOCKED, bounded retries and stale reclaim.\n\n"
        "Latency: 0.56–0.97 s simple, 1.7–3.0 s order/confirmation, TTS first chunk 0.24–0.26 s. Say local measurement, not SLA. Consistency: strong for orders, eventual for notifications. Availability: list the fallbacks, then the single-DB limit. Security: Argon2id, JWT, RBAC, server tenant scope, audit, synthetic lock, short-lived ticket; no SSO/KMS yet. Observability: Prometheus and per-turn metrics, no traces or p95 SLOs. Scale: 100-call admission, per-agent 10, no load test.\n\n"
        "Challenges are the senior part. Latency versus correctness: we optimised first audio without letting the model answer an order. Multilingual: we ask language first and only claim four live-exercised voices. Interruption: handled server-side. Data gaps: we refused to invent stock, GST, OMS or distributor names. Scale: we guard admission and outbox now, and say plainly that the provider load test is next.\n\n"
        "Trade-offs: correctness over fluency; browser now with PSTN adapters ready; monolith now with extraction later; snapshot not live stock; consent before conversion; explicit failure over fake success.",
    )

    # 5 — impact, pilot, roadmap --------------------------------------------
    slide = slide_base(prs)
    header(slide, "Business impact, pilot and production roadmap", "What changes, how we prove it, and what comes next")

    funnel = ["Eligible", "Attempted", "Connected", "Engaged", "Draft", "Confirmed", "Repeat"]
    x = 0.62
    for index, label in enumerate(funnel):
        width = 1.58
        card(slide, x, 1.28, width, 0.46, fill=INK if index in {4, 5} else CARD)
        text(slide, x + 0.05, 1.38, width - 0.1, 0.22, label, size=7.8, bold=True, color=WHITE if index in {4, 5} else INK, align=PP_ALIGN.CENTER)
        if index < len(funnel) - 1:
            arrow(slide, x + width + 0.02, 1.45, 0.12, 0.12)
        x += 1.72

    card(slide, 0.62, 1.9, 5.95, 2.45)
    text(slide, 0.8, 1.98, 5.5, 0.2, "IMPACT HYPOTHESES", size=7, bold=True, color=AMBER)
    hypotheses = [
        ("Coverage", "Parallel calls and no human queue for every retailer."),
        ("Consistency", "Same rules, language quality and evidence on every call."),
        ("Replenishment", "History-led suggestions and a faster reorder loop."),
        ("Visibility", "Managers see callbacks, complaints, DNC and confirmed orders."),
        ("Cost", "Measured per confirmed order — one gate, not a promise."),
    ]
    y = 2.28
    for label, body in hypotheses:
        text(slide, 0.8, y, 1.25, 0.2, label, size=7.3, bold=True, color=INK)
        text(slide, 2.02, y, 4.3, 0.3, body, size=7.4, color=MUTED)
        y += 0.36
    text(slide, 0.8, 4.02, 5.5, 0.24, "Hypothesis only — the pilot measures it. No percentage is claimed.", size=6.8, color=AMBER)

    card(slide, 6.75, 1.9, 5.96, 2.45, fill=INK, border=INK)
    text(slide, 6.95, 1.98, 5.4, 0.2, "4-WEEK PILOT · PRE-REGISTERED GATES", size=7, bold=True, color=DIM)
    text(
        slide,
        6.95,
        2.26,
        2.6,
        1.0,
        "1 distributor\n2 languages\n5,000 retailers\nA/B vs human calling",
        size=7.6,
        color=WHITE,
        spacing=1.2,
    )
    text(
        slide,
        9.55,
        2.26,
        2.95,
        1.55,
        "Connect rate\nConfirmation rate\nAOV · assortment\nCost per confirmed order\nComplaints · DNC\nEscalation rate",
        size=7.3,
        color=BODY_DARK,
        spacing=1.2,
    )
    text(slide, 6.95, 3.62, 5.4, 0.24, "Baseline: existing human calling, same window and cohort.", size=6.6, color=BODY_DARK)
    text(slide, 6.95, 3.92, 5.4, 0.3, "No scale on an unmet gate.", size=6.8, color=RGBColor(0xF0, 0xB4, 0x7A))

    card(slide, 0.62, 4.5, 12.09, 1.28)
    text(slide, 0.8, 4.58, 2.0, 0.2, "PRODUCTION ROADMAP", size=7, bold=True, color=AMBER)
    roadmap = [
        ("NOW", "browser voice · order loop\nops shell · 94 tests · 6/6 evals"),
        ("NEXT 90 DAYS", "live DID + consent · streaming STT\nOMS contract · GST / inventory decisions"),
        ("BEFORE PRODUCTION", "multi-AZ · provider failover · load test\nSSO/KMS · recording + retention policy"),
    ]
    x = 0.8
    for label, body in roadmap:
        text(slide, x, 4.82, 1.35, 0.2, label, size=6.6, bold=True, color=MUTED)
        text(slide, x + 1.3, 4.8, 2.55, 0.62, body, size=7.8, color=INK, spacing=1.12)
        x += 3.9
    text(slide, 0.8, 5.42, 11.6, 0.24, "Sequencing rule: prove the loop, then the operations, then add capacity.", size=7, color=MUTED)

    text(slide, 0.62, 5.95, 12.0, 0.2, "RISKS: carrier quality · ASR accents · hallucination · inventory freshness · consent/TRAI · OMS contract. Each has an owner and a gate.", size=6.6, color=MUTED)
    text(slide, 0.62, 6.22, 12.0, 0.24, "Ask: a telephony sandbox and the data contracts — not a national rollout on day one.", size=8, color=AMBER)
    text(slide, 0.62, 6.52, 12.0, 0.2, "Synthetic data · dated inventory · browser is the demonstrated channel · no live OMS or GST claim.", size=6.4, color=MUTED)

    footer(slide, 5)
    notes(
        slide,
        "This slide closes the business case without inventing numbers. The funnel is the measurement model: eligible, attempted, connected, engaged, draft, confirmed, repeat. The prototype already emits the events for it. The five hypotheses — coverage, consistency, replenishment, visibility, cost — are hypotheses until the pilot.\n\n"
        "Pilot: one distributor, two languages, 5,000 retailers, four weeks, A/B against the existing human calling baseline in the same window and cohort shape. Gates are pre-registered with sales operations and finance: connect, confirmation, AOV, assortment, cost per confirmed order, complaints, DNC and escalation. No scale-up on an unmet gate.\n\n"
        "Roadmap now: browser voice, full order loop, operations shell, 94 tests, 6/6 evals. Next 90 days: live DID with consent and quiet hours, streaming STT, an OMS contract, and decisions on GST and inventory freshness. Before production: multi-AZ, provider failover, a real load test, SSO/KMS, recording and retention policy.\n\n"
        "Name the risks and say each has an owner and a gate. Close with the ask: a telephony sandbox and the data contracts, not a national rollout. Say the boundaries one last time: synthetic data, dated inventory, browser channel, no live OMS or GST.",
    )

    path = OUT / "MARICO_Solution_Presentation.pptx"
    prs.save(path)
    return path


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
