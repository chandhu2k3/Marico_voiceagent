from __future__ import annotations

from decimal import Decimal

import pytest
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import APIError
from app.modules.identity.models import Organization, User
from app.modules.platform.models import OutboxEvent
from app.modules.sales import service
from app.modules.sales.models import (
    Brand,
    Distributor,
    Order,
    OrderItem,
    Product,
    ProductPack,
)


async def _order_fixture(
    db_session: AsyncSession,
    organization: Organization,
    user: User,
) -> tuple[Order, OrderItem]:
    distributor = Distributor(
        organization_id=organization.id,
        code="D001",
        name=None,
        name_status="pending_authoritative_source",
    )
    brand = Brand(organization_id=organization.id, name="Parachute")
    db_session.add_all([distributor, brand])
    await db_session.flush()

    product = Product(
        organization_id=organization.id,
        brand_id=brand.id,
        name="Parachute Coconut Oil",
        category_name="Hair Oil",
    )
    db_session.add(product)
    await db_session.flush()

    pack = ProductPack(
        organization_id=organization.id,
        product_id=product.id,
        sku_code="P001",
        pack_size_label="500 ml",
        selling_unit_label="Bottle",
        moq_packs=1,
        mrp_inr=Decimal("200.00"),
        distributor_billing_price_inr=Decimal("176.00"),
    )
    db_session.add(pack)
    await db_session.flush()

    retailer = await service.create_retailer(
        db_session,
        organization_id=organization.id,
        name="Modern Kirana Store",
        city="Lucknow",
        state="Uttar Pradesh",
        language_code="hi-IN",
        outlet_type="Kirana",
        segment="Medium",
        distributor_code="D001",
        phone_e164=None,
        estimated_monthly_sales_inr=50000,
        verification_status="verified",
        actor_user_id=user.id,
    )
    order = Order(
        organization_id=organization.id,
        order_number="MRO-TEST-REVISION",
        retailer_id=retailer.id,
        distributor_id=distributor.id,
        status="draft",
        currency="INR",
        subtotal_inr=Decimal("1760.00"),
        tax_status="unresolved",
        total_inr=Decimal("1760.00"),
        source="test",
        created_by_user_id=user.id,
    )
    db_session.add(order)
    await db_session.flush()
    item = OrderItem(
        organization_id=organization.id,
        order_id=order.id,
        product_pack_id=pack.id,
        quantity_packs=10,
        unit_price_inr=Decimal("176.00"),
        line_total_inr=Decimal("1760.00"),
    )
    db_session.add(item)
    await db_session.flush()
    await db_session.commit()
    return order, item


async def test_stale_readback_cannot_confirm_a_changed_order(
    seeded_admin: tuple[Organization, User],
    db_session: AsyncSession,
) -> None:
    organization, user = seeded_admin
    order, item = await _order_fixture(db_session, organization, user)

    readback = await service.order_summary(
        db_session, organization_id=organization.id, order_id=order.id
    )
    stale_hash = readback["summary_hash"]
    assert stale_hash

    item.quantity_packs = 12
    item.line_total_inr = Decimal("2112.00")
    await db_session.flush()

    with pytest.raises(APIError) as failure:
        await service.confirm_order(
            db_session,
            organization_id=organization.id,
            order_id=order.id,
            confirmation_text="Haan, confirm kar do",
            user_id=user.id,
            expected_summary_hash=stale_hash,
        )
    assert failure.value.status_code == 409
    assert failure.value.code == "order_changed_requires_readback"

    fresh = await service.order_summary(
        db_session, organization_id=organization.id, order_id=order.id
    )
    confirmed = await service.confirm_order(
        db_session,
        organization_id=organization.id,
        order_id=order.id,
        confirmation_text="Haan, confirm kar do",
        user_id=user.id,
        expected_summary_hash=fresh["summary_hash"],
    )
    assert confirmed["status"] == "confirmed"
    assert confirmed["total_packs"] == 12
    assert confirmed["tax_status"] == "unresolved"


async def test_confirmation_replay_does_not_duplicate_the_outbox_event(
    seeded_admin: tuple[Organization, User],
    db_session: AsyncSession,
) -> None:
    organization, user = seeded_admin
    order, _ = await _order_fixture(db_session, organization, user)

    summary = await service.order_summary(
        db_session, organization_id=organization.id, order_id=order.id
    )
    first = await service.confirm_order(
        db_session,
        organization_id=organization.id,
        order_id=order.id,
        confirmation_text="Haan, order confirm kar dijiye",
        user_id=user.id,
        expected_summary_hash=summary["summary_hash"],
    )
    second = await service.confirm_order(
        db_session,
        organization_id=organization.id,
        order_id=order.id,
        confirmation_text="Haan, order confirm kar dijiye",
        user_id=user.id,
        expected_summary_hash=summary["summary_hash"],
    )
    assert first["order_number"] == second["order_number"]
    assert second["status"] == "confirmed"

    event_count = await db_session.scalar(
        select(func.count(OutboxEvent.id)).where(
            OutboxEvent.organization_id == organization.id,
            OutboxEvent.event_type == "order.confirmed",
        )
    )
    assert event_count == 1
