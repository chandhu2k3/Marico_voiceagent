from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any
from uuid import UUID

import structlog
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.errors import APIError
from app.modules.sales import service as sales_service
from app.modules.sales.models import Retailer

logger = structlog.get_logger(__name__)

TOOL_SCHEMAS: list[dict[str, Any]] = [
    {
        "type": "function",
        "function": {
            "name": "verify_identity",
            "description": (
                "Record the retailer's answer to the identity question. Call this before "
                "disclosing purchase history. Pass what the person said their name is."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "spoken_name": {"type": "string", "description": "Name the person said"},
                    "confirmed": {
                        "type": "boolean",
                        "description": "True when the person confirmed they are the retailer",
                    },
                },
                "required": ["spoken_name", "confirmed"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_retailer_profile",
            "description": (
                "Get the retailer profile, mapped distributor and preferences. Does not "
                "return purchase history."
            ),
            "parameters": {"type": "object", "properties": {}},
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_purchase_history",
            "description": (
                "Get the retailer's historical purchases to personalise the conversation. "
                "Only allowed after identity is verified."
            ),
            "parameters": {"type": "object", "properties": {}},
        },
    },
    {
        "type": "function",
        "function": {
            "name": "search_products",
            "description": "Search the verified Marico catalogue by brand, product or SKU.",
            "parameters": {
                "type": "object",
                "properties": {
                    "query": {"type": "string", "description": "Brand or product words"}
                },
                "required": ["query"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_inventory",
            "description": (
                "Check the mapped distributor's stock for a SKU. Returns packs available "
                "from a dated snapshot, never live availability."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "sku_code": {"type": "string"},
                    "product_query": {"type": "string"},
                    "pack_size": {"type": "string"},
                },
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "set_order_item",
            "description": (
                "Set the absolute quantity of sellable packs for one SKU on the current "
                "draft order. Creates the draft order if needed. Call this immediately "
                "when the retailer states a quantity they want. Quantity is pack count, "
                "never a converted base unit. Use 0 to remove the line."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "sku_code": {"type": "string"},
                    "product_query": {"type": "string"},
                    "pack_size": {"type": "string"},
                    "quantity_packs": {"type": "integer", "minimum": 0},
                },
                "required": ["quantity_packs"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "remove_order_item",
            "description": (
                "Remove one line from the current draft order. Pass sku_code when known, "
                "or product_query with the product name the retailer used (for example "
                "'Saffola Gold 1 litre'). Use this whenever the retailer says remove, "
                "hatao, nikal do, delete or cancel a draft line. Do not escalate a routine "
                "draft-line removal to a human."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "sku_code": {"type": "string"},
                    "product_query": {"type": "string"},
                    "pack_size": {"type": "string"},
                },
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_order_summary",
            "description": (
                "Read the current draft or confirmed order with items, pack counts, prices "
                "and the unresolved tax status."
            ),
            "parameters": {"type": "object", "properties": {}},
        },
    },
    {
        "type": "function",
        "function": {
            "name": "confirm_order",
            "description": (
                "Confirm the order after the retailer explicitly agreed to the complete "
                "read-back. Pass the retailer's confirmation words. Requires verified identity."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "confirmation_text": {
                        "type": "string",
                        "description": "What the retailer said to confirm",
                    }
                },
                "required": ["confirmation_text"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "record_callback",
            "description": "Record a callback request when the retailer is busy or asks later.",
            "parameters": {
                "type": "object",
                "properties": {
                    "reason": {"type": "string"},
                    "requested_for": {"type": "string"},
                },
                "required": ["reason"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "record_complaint",
            "description": "Record a complaint and flag it for human follow-up.",
            "parameters": {
                "type": "object",
                "properties": {"summary": {"type": "string"}},
                "required": ["summary"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "mark_do_not_call",
            "description": (
                "Suppress the retailer when they ask not to be called. This is audited; "
                "removal needs a separate authorised process."
            ),
            "parameters": {
                "type": "object",
                "properties": {"reason": {"type": "string"}},
                "required": ["reason"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "escalate_to_human",
            "description": (
                "Escalate an unsupported question, sensitive issue or policy exception to a "
                "human. Do not use this for routine draft-order edits, which the order tools "
                "can perform."
            ),
            "parameters": {
                "type": "object",
                "properties": {"reason": {"type": "string"}},
                "required": ["reason"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "end_call",
            "description": "End the conversation and record the disposition.",
            "parameters": {
                "type": "object",
                "properties": {
                    "outcome": {
                        "type": "string",
                        "enum": [
                            "order_captured",
                            "no_order",
                            "callback",
                            "complaint",
                            "wrong_retailer",
                            "refused",
                            "dnc",
                            "escalated",
                        ],
                    }
                },
                "required": ["outcome"],
            },
        },
    },
]


@dataclass
class TurnContext:
    organization_id: UUID
    retailer_id: UUID
    call_session_id: UUID
    user_id: UUID | None
    retailer_name: str
    language_code: str
    identity_verified: bool = False
    language_confirmed: bool = False
    order_id: UUID | None = None
    last_user_text: str = ""
    last_order: dict[str, Any] | None = None
    last_inventory: dict[str, Any] | None = None
    preloaded: dict[str, Any] | None = None
    outcome: str | None = None
    end_requested: bool = False
    presented_summary_hash: str | None = None
    summary_stale: bool = False
    tool_events: list[dict[str, Any]] = field(default_factory=list)


def _name_matches(spoken: str, stored: str) -> bool:
    spoken_words = {word for word in spoken.lower().split() if len(word) >= 3}
    stored_words = {word for word in stored.lower().split() if len(word) >= 3}
    return bool(spoken_words & stored_words)


def _store_name_conflicts(spoken: str, stored: str) -> bool:
    """Return True when the retailer named a different store.

    Generic words such as "store" or "shop" are not enough; we only reject when
    a distinct proper-noun-like token appears alongside a store marker.
    """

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
    spoken_tokens = {token for token in re.split(r"\W+", spoken.lower()) if token}
    stored_tokens = {token for token in re.split(r"\W+", stored.lower()) if token}
    mentions_store = bool(spoken_tokens & store_markers)
    foreign = {
        token for token in spoken_tokens if len(token) >= 4 and token not in generic | stored_tokens
    }
    return mentions_store and bool(foreign)


BOX_PATTERN = re.compile(
    r"\b(box|boxes|carton|cartons|case|cases|dabba|dibba|dibbe|baksa|bakse|डिब्बा|डिब्बे|बॉक्स)\b",
    re.IGNORECASE,
)
PACK_PATTERN = re.compile(
    r"\b(pack|packs|packet|packets|piece|pieces|bottle|bottles|pouch|pouches|"
    r"पैक|पैकेट|पीस|बोतल)\b",
    re.IGNORECASE,
)


def _is_box_quantity_without_packs(text: str) -> bool:
    return bool(BOX_PATTERN.search(text)) and not bool(PACK_PATTERN.search(text))


async def _retailer(session: AsyncSession, ctx: TurnContext) -> Retailer:
    return await sales_service.get_retailer(
        session,
        organization_id=ctx.organization_id,
        retailer_id=ctx.retailer_id,
    )


async def execute_tool(
    name: str,
    args: dict[str, Any],
    ctx: TurnContext,
    session_factory: async_sessionmaker[AsyncSession],
) -> dict[str, Any]:
    try:
        logger.info("voice_tool_call", tool=name, arg_keys=sorted(args.keys()))
        async with session_factory() as session:
            result = await _execute(name, args, ctx, session)
            await session.commit()
            if isinstance(result.get("order"), dict):
                ctx.last_order = result["order"]
            if "available_packs" in result:
                ctx.last_inventory = result
            logger.info(
                "voice_tool_result", tool=name, ok=result.get("ok"), error=result.get("error")
            )
            return result
    except APIError as exc:
        return {
            "ok": False,
            "error": exc.code,
            "message": exc.message,
            "details": exc.details,
            "instruction": (
                "Use only this result. Do not invent products, pack sizes, prices or stock. "
                "If a product or pack is unclear, ask the retailer to clarify."
            ),
        }
    except Exception as exc:
        return {"ok": False, "error": "tool_failure", "message": str(exc)}


async def _execute(
    name: str,
    args: dict[str, Any],
    ctx: TurnContext,
    session: AsyncSession,
) -> dict[str, Any]:
    if name == "verify_identity":
        retailer = await _retailer(session, ctx)
        spoken = str(args.get("spoken_name", ""))
        confirmed = bool(args.get("confirmed", False))
        matches = _name_matches(spoken, retailer.name)
        # The greeting already asked whether this is the mapped retailer. A clear
        # confirmation is the verification; the name match is supporting evidence.
        # Never let a later, weaker tool call un-verify an identity the runner
        # already confirmed.
        if not ctx.identity_verified:
            if confirmed and _store_name_conflicts(spoken, retailer.name):
                ctx.identity_verified = False
            else:
                ctx.identity_verified = confirmed
        return {
            "ok": True,
            "verified": ctx.identity_verified,
            "name_match": matches,
            "retailer_name": retailer.name,
            "instruction": (
                "Identity verified. You may now discuss purchase history."
                if ctx.identity_verified
                else "Not verified. Do not disclose purchase history. Ask again or offer a callback."
            ),
        }

    if name == "get_retailer_profile":
        context = await sales_service.retailer_context(
            session,
            organization_id=ctx.organization_id,
            retailer_id=ctx.retailer_id,
        )
        return {
            "ok": True,
            "retailer": context["retailer"],
            "distributor": context["distributor"],
            "preference": context["preference"],
            "suppression": context["suppression"],
            "identity_verified": ctx.identity_verified,
        }

    if name == "get_purchase_history":
        if not ctx.identity_verified:
            return {
                "ok": False,
                "error": "identity_not_verified",
                "message": "Verify the retailer before disclosing purchase history.",
            }
        context = await sales_service.retailer_context(
            session,
            organization_id=ctx.organization_id,
            retailer_id=ctx.retailer_id,
        )
        return {
            "ok": True,
            "purchase_history": context["purchase_history"][:12],
            "recommended": context["recommended"],
            "note": "History is not current shelf stock.",
        }

    if name == "search_products":
        query = str(args.get("query", "")).strip()
        items = await sales_service.list_products(
            session, organization_id=ctx.organization_id, query=query
        )
        return {"ok": True, "products": items[:8], "count": len(items)}

    if name == "get_inventory":
        retailer = await _retailer(session, ctx)
        sku_arg = args.get("sku_code")
        if (
            sku_arg
            and ctx.last_user_text
            and str(sku_arg).lower() not in ctx.last_user_text.lower()
        ):
            sku_arg = None
        pack = await sales_service.resolve_pack(
            session,
            organization_id=ctx.organization_id,
            sku_code=sku_arg,
            product_query=args.get("product_query") or ctx.last_user_text,
            pack_size=args.get("pack_size"),
        )
        assert retailer.distributor_id is not None
        available, snapshot = await sales_service.available_packs(
            session,
            organization_id=ctx.organization_id,
            distributor_id=retailer.distributor_id,
            product_pack_id=pack.id,
        )
        return {
            "ok": True,
            "sku_code": pack.sku_code,
            "product": pack.product.name if pack.product else None,
            "pack_size": pack.pack_size_label,
            "available_packs": available,
            "snapshot_date": snapshot.snapshot_date.isoformat() if snapshot else None,
            "inventory_is_live": False,
            "note": "Dated distributor snapshot, not live availability.",
        }

    if name in {"set_order_item", "remove_order_item"}:
        if not ctx.identity_verified:
            return {
                "ok": False,
                "error": "identity_not_verified",
                "message": (
                    "Confirm the retailer's identity before creating or changing an order. "
                    "Do not add products yet."
                ),
                "instruction": "Ask the retailer to confirm the store identity first.",
            }
        if name == "set_order_item" and _is_box_quantity_without_packs(ctx.last_user_text):
            return {
                "ok": False,
                "error": "box_conversion_required",
                "message": (
                    "The retailer said box/carton/case, not sellable packs. Ask how many "
                    "packs are in one box. Do not convert or add a line."
                ),
                "instruction": (
                    "Do not guess a box-to-piece conversion. Ask the retailer for the number "
                    "of sellable packs they want."
                ),
            }
        sku_arg = args.get("sku_code")
        if (
            sku_arg
            and ctx.last_user_text
            and str(sku_arg).lower() not in ctx.last_user_text.lower()
        ):
            sku_arg = None
        query_arg = args.get("product_query")
        if not query_arg and name in {"set_order_item", "remove_order_item"}:
            query_arg = ctx.last_user_text or None
        if ctx.order_id is None and name == "set_order_item":
            order = await sales_service.create_draft_order(
                session,
                organization_id=ctx.organization_id,
                retailer_id=ctx.retailer_id,
                user_id=ctx.user_id,
                call_session_id=ctx.call_session_id,
            )
            await session.commit()
            ctx.order_id = order.id
        if ctx.order_id is None:
            return {"ok": False, "error": "no_order", "message": "No draft order exists."}
        if name == "remove_order_item":
            if ctx.presented_summary_hash is not None:
                ctx.summary_stale = True
            ctx.presented_summary_hash = None
            pack = await sales_service.resolve_pack(
                session,
                organization_id=ctx.organization_id,
                sku_code=sku_arg,
                product_query=query_arg,
                pack_size=args.get("pack_size"),
            )
            summary = await sales_service.remove_order_item(
                session,
                organization_id=ctx.organization_id,
                order_id=ctx.order_id,
                pack_id=pack.id,
            )
        else:
            summary = await sales_service.set_order_item(
                session,
                organization_id=ctx.organization_id,
                order_id=ctx.order_id,
                sku_code=sku_arg,
                product_query=query_arg,
                pack_size=args.get("pack_size"),
                quantity_packs=int(args.get("quantity_packs", 0)),
            )
        if name == "set_order_item":
            if ctx.presented_summary_hash is not None:
                ctx.summary_stale = True
            ctx.presented_summary_hash = None
            retailer = await _retailer(session, ctx)
            stock_pack = await sales_service.resolve_pack(
                session,
                organization_id=ctx.organization_id,
                sku_code=sku_arg,
                product_query=query_arg,
                pack_size=args.get("pack_size"),
            )
            if retailer.distributor_id is not None:
                available, snapshot = await sales_service.available_packs(
                    session,
                    organization_id=ctx.organization_id,
                    distributor_id=retailer.distributor_id,
                    product_pack_id=stock_pack.id,
                )
                return {
                    "ok": True,
                    "order": summary,
                    "stock": {
                        "sku_code": stock_pack.sku_code,
                        "product": stock_pack.product.name if stock_pack.product else None,
                        "pack_size": stock_pack.pack_size_label,
                        "available_packs": available,
                        "snapshot_date": snapshot.snapshot_date.isoformat() if snapshot else None,
                        "inventory_is_live": False,
                    },
                    "instruction": (
                        "Stock for this line is included above. Do not call get_inventory "
                        "for this item in this turn."
                    ),
                }
        return {"ok": True, "order": summary}

    if name == "get_order_summary":
        if ctx.order_id is None:
            return {"ok": False, "error": "no_order", "message": "No draft order exists yet."}
        summary = await sales_service.order_summary(
            session,
            organization_id=ctx.organization_id,
            order_id=ctx.order_id,
        )
        ctx.presented_summary_hash = str(summary.get("summary_hash") or "") or None
        ctx.summary_stale = False
        return {"ok": True, "order": summary}

    if name == "confirm_order":
        if not ctx.identity_verified:
            return {
                "ok": False,
                "error": "identity_not_verified",
                "message": "Verify the retailer before confirming an order.",
            }
        if ctx.order_id is None:
            return {"ok": False, "error": "no_order", "message": "There is no draft order."}
        if ctx.summary_stale:
            return {
                "ok": False,
                "error": "readback_required",
                "message": (
                    "The order changed after the last read-back. Read the current order "
                    "again before confirming."
                ),
                "instruction": (
                    "Call get_order_summary and read the current lines back to the retailer. "
                    "Ask for a fresh confirmation before calling confirm_order."
                ),
            }
        expected_hash = args.get("expected_summary_hash") or ctx.presented_summary_hash
        try:
            summary = await sales_service.confirm_order(
                session,
                organization_id=ctx.organization_id,
                order_id=ctx.order_id,
                confirmation_text=str(args.get("confirmation_text", "")),
                user_id=ctx.user_id,
                expected_summary_hash=(str(expected_hash) if expected_hash else None),
            )
        except APIError as exc:
            if exc.code == "order_changed_requires_readback":
                ctx.presented_summary_hash = None
                ctx.summary_stale = True
                return {
                    "ok": False,
                    "error": exc.code,
                    "message": exc.message,
                    "instruction": (
                        "The order changed after the read-back. Call get_order_summary, "
                        "read the current lines again, and ask the retailer to confirm the "
                        "new summary before calling confirm_order."
                    ),
                }
            raise
        ctx.presented_summary_hash = None
        ctx.summary_stale = False
        ctx.outcome = "order_captured"
        return {"ok": True, "order": summary}

    if name == "record_callback":
        await sales_service.record_callback(
            session,
            organization_id=ctx.organization_id,
            retailer_id=ctx.retailer_id,
            call_session_id=ctx.call_session_id,
            reason=str(args.get("reason", "Retailer asked for a callback")),
            requested_for=args.get("requested_for"),
            user_id=ctx.user_id,
        )
        ctx.outcome = "callback"
        return {"ok": True, "message": "Callback recorded."}

    if name == "record_complaint":
        await sales_service.record_complaint(
            session,
            organization_id=ctx.organization_id,
            retailer_id=ctx.retailer_id,
            call_session_id=ctx.call_session_id,
            summary=str(args.get("summary", "Complaint")),
            user_id=ctx.user_id,
        )
        ctx.outcome = "complaint"
        return {"ok": True, "message": "Complaint recorded for human follow-up."}

    if name == "mark_do_not_call":
        await sales_service.add_suppression(
            session,
            organization_id=ctx.organization_id,
            retailer_id=ctx.retailer_id,
            reason="retailer_request",
            source="voice_agent",
            user_id=ctx.user_id,
        )
        ctx.outcome = "dnc"
        return {"ok": True, "message": "Retailer suppressed. Do not call again."}

    if name == "escalate_to_human":
        await sales_service.record_callback(
            session,
            organization_id=ctx.organization_id,
            retailer_id=ctx.retailer_id,
            call_session_id=ctx.call_session_id,
            reason="human_escalation: " + str(args.get("reason", "unsupported request")),
            requested_for=None,
            user_id=ctx.user_id,
        )
        ctx.outcome = "escalated"
        return {"ok": True, "message": "Escalated to a human representative."}

    if name == "end_call":
        ctx.outcome = str(args.get("outcome", "no_order"))
        ctx.end_requested = True
        return {"ok": True, "message": "Call ended."}

    return {"ok": False, "error": "unknown_tool", "message": f"Unknown tool {name}"}
