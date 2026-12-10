from __future__ import annotations

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker

from app.core.config import Settings
from app.modules.identity.models import Organization, User
from app.modules.platform import notifications
from app.modules.platform.models import Notification, OutboxEvent
from app.modules.platform.outbox_consumer import run_once
from app.modules.sales import service


async def test_outbox_consumer_projects_a_callback_once(
    seeded_admin: tuple[Organization, User],
    db_session: AsyncSession,
    test_engine: AsyncEngine,
    app_settings: Settings,
) -> None:
    organization, user = seeded_admin
    retailer = await service.create_retailer(
        db_session,
        organization_id=organization.id,
        name="Modern Kirana Store",
        city="Lucknow",
        state="Uttar Pradesh",
        language_code="hi-IN",
        outlet_type="Kirana",
        segment="Medium",
        distributor_code=None,
        phone_e164=None,
        estimated_monthly_sales_inr=50000,
        verification_status="verified",
        actor_user_id=user.id,
    )
    await service.record_callback(
        db_session,
        organization_id=organization.id,
        retailer_id=retailer.id,
        call_session_id=None,
        reason="Retailer asked for a callback after 5 pm",
        requested_for="17:00",
        user_id=user.id,
    )
    await db_session.commit()

    factory = async_sessionmaker(test_engine, expire_on_commit=False)
    claimed = await run_once(factory, settings=app_settings, worker_id="test-consumer")
    assert claimed >= 1

    rows = await notifications.list_notifications(db_session, organization_id=organization.id)
    callback_rows = [row for row in rows if row["event_type"] == "callback.created"]
    assert len(callback_rows) == 1
    assert "Modern Kirana Store" in callback_rows[0]["body"]
    assert "17:00" in callback_rows[0]["body"]
    assert callback_rows[0]["severity"] == "warning"

    unread = await notifications.unread_count(db_session, organization_id=organization.id)
    assert unread >= 1

    # A replay must not create a second notification for the same event.
    event = await db_session.scalar(
        select(OutboxEvent).where(
            OutboxEvent.organization_id == organization.id,
            OutboxEvent.event_type == "callback.created",
        )
    )
    assert event is not None
    event_id = event.event_id

    await run_once(factory, settings=app_settings, worker_id="test-consumer")
    count = await db_session.scalar(
        select(func.count(Notification.id)).where(
            Notification.organization_id == organization.id,
            Notification.outbox_event_id == event_id,
        )
    )
    assert count == 1

    marked = await notifications.mark_all_read(db_session, organization_id=organization.id)
    assert marked >= 1
    assert await notifications.unread_count(db_session, organization_id=organization.id) == 0
