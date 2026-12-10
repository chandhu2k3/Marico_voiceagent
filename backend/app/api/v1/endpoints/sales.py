from __future__ import annotations

from datetime import UTC, datetime
from typing import Annotated, Any
from uuid import UUID

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_db_session, require_permissions
from app.modules.identity.schemas import Principal
from app.modules.platform import notifications
from app.modules.sales import service
from app.modules.sales.schemas import (
    CallbackRequest,
    CallbackRescheduleRequest,
    CampaignCreateRequest,
    CampaignStatusRequest,
    ComplaintRequest,
    ConfirmOrderRequest,
    DncRequest,
    DraftOrderRequest,
    InboundResolveRequest,
    OrderItemRequest,
    RetailerCreateRequest,
    RetailerUpdateRequest,
)

router = APIRouter(prefix="/sales", tags=["sales"])

SalesReader = Annotated[Principal, Depends(require_permissions("sales.read"))]
SalesWriter = Annotated[Principal, Depends(require_permissions("orders.write"))]
RetailerEditor = Annotated[Principal, Depends(require_permissions("sales.write"))]
OrderConfirmer = Annotated[Principal, Depends(require_permissions("orders.confirm"))]
SuppressionRemover = Annotated[Principal, Depends(require_permissions("suppression.remove"))]


@router.get("/dashboard", summary="Operational summary from persisted data")
async def get_dashboard(
    principal: SalesReader,
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> dict[str, Any]:
    return await service.dashboard(session, organization_id=principal.organization_id)


@router.get("/retailers", summary="List or search retailers")
async def get_retailers(
    principal: SalesReader,
    session: Annotated[AsyncSession, Depends(get_db_session)],
    query: Annotated[str | None, Query(max_length=100)] = None,
    limit: Annotated[int, Query(ge=1, le=500)] = 200,
) -> dict[str, Any]:
    retailers = await service.list_retailers(
        session,
        organization_id=principal.organization_id,
        query=query,
        limit=limit,
    )
    suppressed_ids = await service.active_suppression_ids(
        session,
        organization_id=principal.organization_id,
        retailer_ids=[retailer.id for retailer in retailers],
    )
    suppression_details = await service.active_suppression_details(
        session,
        organization_id=principal.organization_id,
        retailer_ids=[retailer.id for retailer in retailers],
    )
    return {
        "items": [
            {
                "id": str(retailer.id),
                "code": retailer.code,
                "name": retailer.name,
                "city": retailer.city,
                "state": retailer.state,
                "language_label": retailer.language_label,
                "language_code": retailer.language_code,
                "segment": retailer.segment,
                "verification_status": retailer.verification_status,
                "distributor_code": retailer.distributor.code if retailer.distributor else None,
                "suppressed": retailer.id in suppressed_ids
                or bool(retailer.preference is not None and retailer.preference.do_not_call_flag),
                "suppression_reason": suppression_details.get(retailer.id, {}).get("reason"),
                "suppression_source": suppression_details.get(retailer.id, {}).get("source"),
            }
            for retailer in retailers
        ],
        "count": len(retailers),
    }


@router.post(
    "/retailers",
    status_code=status.HTTP_201_CREATED,
    summary="Create a retailer record",
)
async def create_retailer(
    payload: RetailerCreateRequest,
    principal: RetailerEditor,
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> dict[str, Any]:
    retailer = await service.create_retailer(
        session,
        organization_id=principal.organization_id,
        name=payload.name,
        city=payload.city,
        state=payload.state,
        language_code=payload.language_code,
        outlet_type=payload.outlet_type,
        segment=payload.segment,
        distributor_code=payload.distributor_code,
        phone_e164=payload.phone_e164,
        estimated_monthly_sales_inr=payload.estimated_monthly_sales_inr,
        verification_status="verified",
        actor_user_id=principal.user_id,
    )
    await session.commit()
    return service.retailer_admin_summary(retailer)


@router.patch(
    "/retailers/{retailer_id}",
    summary="Edit a retailer record with an audit trail",
)
async def update_retailer(
    retailer_id: UUID,
    payload: RetailerUpdateRequest,
    principal: RetailerEditor,
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> dict[str, Any]:
    retailer = await service.update_retailer(
        session,
        organization_id=principal.organization_id,
        retailer_id=retailer_id,
        changes=payload.model_dump(exclude_unset=True),
        actor_user_id=principal.user_id,
    )
    await session.commit()
    return service.retailer_admin_summary(retailer)


@router.post(
    "/inbound/resolve",
    summary="Match or provision a retailer from an inbound caller number",
)
async def resolve_inbound_caller(
    payload: InboundResolveRequest,
    principal: RetailerEditor,
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> dict[str, Any]:
    result = await service.resolve_inbound_caller(
        session,
        organization_id=principal.organization_id,
        phone_e164=payload.phone_e164,
        spoken_name=payload.spoken_name,
        city=payload.city,
        state=payload.state,
        language_code=payload.language_code,
        create_if_missing=payload.create_if_missing,
        force_create=payload.force_create,
        actor_user_id=principal.user_id,
    )
    await session.commit()
    return result


@router.get(
    "/retailers/{retailer_id}",
    summary="Retailer record for administration",
)
async def get_retailer_record(
    retailer_id: UUID,
    principal: SalesReader,
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> dict[str, Any]:
    retailer = await service.get_retailer(
        session, organization_id=principal.organization_id, retailer_id=retailer_id
    )
    summary = service.retailer_admin_summary(retailer)
    suppression = await service.active_suppression(
        session, organization_id=principal.organization_id, retailer_id=retailer_id
    )
    summary["suppressed"] = suppression is not None
    return summary


@router.get("/retailers/{retailer_id}/context", summary="Full retailer context")
async def get_retailer_context(
    retailer_id: UUID,
    principal: SalesReader,
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> dict[str, Any]:
    return await service.retailer_context(
        session,
        organization_id=principal.organization_id,
        retailer_id=retailer_id,
    )


@router.get("/products", summary="Catalogue with sellable packs")
async def get_products(
    principal: SalesReader,
    session: Annotated[AsyncSession, Depends(get_db_session)],
    query: Annotated[str | None, Query(max_length=100)] = None,
) -> dict[str, Any]:
    items = await service.list_products(
        session, organization_id=principal.organization_id, query=query
    )
    return {"items": items, "count": len(items)}


@router.get("/orders", summary="List recent orders")
async def get_orders(
    principal: SalesReader,
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> dict[str, Any]:
    items = await service.list_orders(session, organization_id=principal.organization_id)
    return {"items": items, "count": len(items)}


@router.get("/callbacks", summary="List callback requests")
async def get_callbacks(
    principal: SalesReader,
    session: Annotated[AsyncSession, Depends(get_db_session)],
    status_filter: Annotated[str | None, Query(alias="status", max_length=30)] = None,
) -> dict[str, Any]:
    items = await service.list_callbacks(
        session,
        organization_id=principal.organization_id,
        status_filter=status_filter,
    )
    due_items = [
        item
        for item in items
        if item["status"] in {"open", "due"}
        and item["due_at"] is not None
        and datetime.fromisoformat(item["due_at"]) <= datetime.now(UTC)
    ]
    return {
        "items": items,
        "count": len(items),
        "due_count": len(due_items),
    }


@router.post("/callbacks/{callback_id}/claim", summary="Claim and route a callback")
async def claim_callback(
    callback_id: UUID,
    principal: SalesWriter,
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> dict[str, Any]:
    result = await service.claim_callback(
        session,
        organization_id=principal.organization_id,
        callback_id=callback_id,
        user_id=principal.user_id,
    )
    await session.commit()
    return result


@router.post("/callbacks/{callback_id}/complete", summary="Mark a callback completed")
async def complete_callback(
    callback_id: UUID,
    principal: SalesWriter,
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> dict[str, Any]:
    result = await service.complete_callback(
        session,
        organization_id=principal.organization_id,
        callback_id=callback_id,
        user_id=principal.user_id,
    )
    await session.commit()
    return result


@router.post("/callbacks/{callback_id}/reschedule", summary="Reschedule a callback")
async def reschedule_callback(
    callback_id: UUID,
    payload: CallbackRescheduleRequest,
    principal: SalesWriter,
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> dict[str, Any]:
    result = await service.reschedule_callback(
        session,
        organization_id=principal.organization_id,
        callback_id=callback_id,
        requested_for=payload.requested_for,
        user_id=principal.user_id,
    )
    await session.commit()
    return result


@router.get("/callbacks/{callback_id}/attempts", summary="List outbound attempts for a callback")
async def get_callback_attempts(
    callback_id: UUID,
    principal: SalesReader,
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> dict[str, Any]:
    items = await service.list_callback_attempts(
        session,
        organization_id=principal.organization_id,
        callback_id=callback_id,
    )
    return {"items": items, "count": len(items)}


@router.get("/notifications", summary="List in-app notifications from the outbox consumer")
async def get_notifications(
    principal: SalesReader,
    session: Annotated[AsyncSession, Depends(get_db_session)],
    unread_only: bool = False,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
) -> dict[str, Any]:
    items = await notifications.list_notifications(
        session,
        organization_id=principal.organization_id,
        unread_only=unread_only,
        limit=limit,
    )
    unread = await notifications.unread_count(session, organization_id=principal.organization_id)
    return {"items": items, "count": len(items), "unread": unread}


@router.post("/notifications/read-all", summary="Mark every notification as read")
async def read_all_notifications(
    principal: SalesReader,
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> dict[str, int]:
    marked = await notifications.mark_all_read(session, organization_id=principal.organization_id)
    await session.commit()
    return {"marked_read": marked}


@router.post(
    "/campaigns",
    status_code=status.HTTP_201_CREATED,
    summary="Create a browser-dialer campaign from callable retailers",
)
async def create_campaign(
    payload: CampaignCreateRequest,
    principal: RetailerEditor,
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> dict[str, Any]:
    campaign = await service.create_campaign(
        session,
        organization_id=principal.organization_id,
        name=payload.name,
        retailer_ids=payload.retailer_ids,
        notes=payload.notes,
        user_id=principal.user_id,
    )
    await session.commit()
    return campaign


@router.get("/campaigns", summary="List browser-dialer campaigns")
async def get_campaigns(
    principal: SalesReader,
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> dict[str, Any]:
    items = await service.list_campaigns(session, organization_id=principal.organization_id)
    return {"items": items, "count": len(items)}


@router.get("/campaigns/{campaign_id}", summary="Campaign detail with member queue")
async def get_campaign(
    campaign_id: UUID,
    principal: SalesReader,
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> dict[str, Any]:
    return await service.campaign_detail(
        session,
        organization_id=principal.organization_id,
        campaign_id=campaign_id,
    )


@router.post(
    "/campaigns/{campaign_id}/status",
    summary="Start, pause or complete a campaign",
)
async def update_campaign_status(
    campaign_id: UUID,
    payload: CampaignStatusRequest,
    principal: RetailerEditor,
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> dict[str, Any]:
    campaign = await service.set_campaign_status(
        session,
        organization_id=principal.organization_id,
        campaign_id=campaign_id,
        status=payload.status,
        user_id=principal.user_id,
    )
    await session.commit()
    return campaign


@router.get(
    "/campaigns/{campaign_id}/next",
    summary="Get the next queued retailer in a campaign",
)
async def get_next_campaign_member(
    campaign_id: UUID,
    principal: SalesWriter,
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> dict[str, Any]:
    result = await service.next_campaign_member(
        session,
        organization_id=principal.organization_id,
        campaign_id=campaign_id,
    )
    await session.commit()
    return result


@router.post(
    "/orders/draft",
    status_code=status.HTTP_201_CREATED,
    summary="Create a draft order for a retailer",
)
async def create_draft_order(
    payload: DraftOrderRequest,
    principal: SalesWriter,
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> dict[str, Any]:
    order = await service.create_draft_order(
        session,
        organization_id=principal.organization_id,
        retailer_id=payload.retailer_id,
        user_id=principal.user_id,
        call_session_id=payload.call_session_id,
    )
    await session.commit()
    return await service.order_summary(
        session, organization_id=principal.organization_id, order_id=order.id
    )


@router.get("/orders/{order_id}", summary="Order summary")
async def get_order(
    order_id: UUID,
    principal: SalesReader,
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> dict[str, Any]:
    return await service.order_summary(
        session, organization_id=principal.organization_id, order_id=order_id
    )


@router.post("/orders/{order_id}/items", summary="Set a pack quantity on a draft order")
async def set_order_item(
    order_id: UUID,
    payload: OrderItemRequest,
    principal: SalesWriter,
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> dict[str, Any]:
    summary = await service.set_order_item(
        session,
        organization_id=principal.organization_id,
        order_id=order_id,
        sku_code=payload.sku_code,
        product_query=payload.product_query,
        pack_size=payload.pack_size,
        quantity_packs=payload.quantity_packs,
    )
    await session.commit()
    return summary


@router.delete(
    "/orders/{order_id}/items/{pack_id}",
    summary="Remove a pack from a draft order",
)
async def delete_order_item(
    order_id: UUID,
    pack_id: UUID,
    principal: SalesWriter,
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> dict[str, Any]:
    summary = await service.remove_order_item(
        session,
        organization_id=principal.organization_id,
        order_id=order_id,
        pack_id=pack_id,
    )
    await session.commit()
    return summary


@router.post("/orders/{order_id}/confirm", summary="Confirm the latest order summary")
async def confirm_order(
    order_id: UUID,
    payload: ConfirmOrderRequest,
    principal: OrderConfirmer,
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> dict[str, Any]:
    summary = await service.confirm_order(
        session,
        organization_id=principal.organization_id,
        order_id=order_id,
        confirmation_text=payload.confirmation_text,
        user_id=principal.user_id,
        expected_summary_hash=payload.expected_summary_hash,
    )
    await session.commit()
    return summary


@router.post(
    "/retailers/{retailer_id}/callback",
    status_code=status.HTTP_201_CREATED,
    summary="Record a callback request",
)
async def create_callback(
    retailer_id: UUID,
    payload: CallbackRequest,
    principal: SalesWriter,
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> dict[str, Any]:
    callback = await service.record_callback(
        session,
        organization_id=principal.organization_id,
        retailer_id=retailer_id,
        call_session_id=payload.call_session_id,
        reason=payload.reason,
        requested_for=payload.requested_for,
        user_id=principal.user_id,
        priority=payload.priority,
    )
    await session.commit()
    return {"id": str(callback.id), "status": callback.status}


@router.post(
    "/retailers/{retailer_id}/complaint",
    status_code=status.HTTP_201_CREATED,
    summary="Record a complaint for human follow-up",
)
async def create_complaint(
    retailer_id: UUID,
    payload: ComplaintRequest,
    principal: SalesWriter,
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> dict[str, Any]:
    complaint = await service.record_complaint(
        session,
        organization_id=principal.organization_id,
        retailer_id=retailer_id,
        call_session_id=payload.call_session_id,
        summary=payload.summary,
        user_id=principal.user_id,
    )
    await session.commit()
    return {"id": str(complaint.id), "status": complaint.status}


@router.post(
    "/retailers/{retailer_id}/dnc",
    status_code=status.HTTP_201_CREATED,
    summary="Suppress a retailer",
)
async def create_dnc(
    retailer_id: UUID,
    payload: DncRequest,
    principal: SalesWriter,
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> dict[str, Any]:
    entry = await service.add_suppression(
        session,
        organization_id=principal.organization_id,
        retailer_id=retailer_id,
        reason=payload.reason,
        source="operator",
        user_id=principal.user_id,
    )
    await session.commit()
    return {"id": str(entry.id), "is_active": entry.is_active, "reason": entry.reason}


@router.post(
    "/retailers/{retailer_id}/dnc/remove",
    summary="Remove DNC suppression with audit evidence (authorised)",
)
async def remove_dnc(
    retailer_id: UUID,
    payload: DncRequest,
    principal: SuppressionRemover,
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> dict[str, Any]:
    entry = await service.remove_suppression(
        session,
        organization_id=principal.organization_id,
        retailer_id=retailer_id,
        reason=payload.reason,
        user_id=principal.user_id,
    )
    await session.commit()
    return {"id": str(entry.id), "is_active": entry.is_active}
