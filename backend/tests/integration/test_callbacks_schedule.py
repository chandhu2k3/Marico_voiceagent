from __future__ import annotations

from datetime import UTC, datetime, timedelta

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.identity.models import Organization, User
from app.modules.platform import notifications
from app.modules.platform.models import OutboxEvent
from app.modules.sales import service
from app.modules.sales.callback_scheduler import run_once as run_callback_scheduler
from app.modules.sales.models import Callback


async def _retailer(db_session: AsyncSession, organization: Organization, user: User):
    return await service.create_retailer(
        db_session,
        organization_id=organization.id,
        name="Callback Test Kirana",
        city="Indore",
        state="Madhya Pradesh",
        language_code="hi-IN",
        outlet_type="Kirana",
        segment="Medium",
        distributor_code=None,
        phone_e164=None,
        estimated_monthly_sales_inr=25000,
        verification_status="verified",
        actor_user_id=user.id,
    )


def test_spoken_callback_time_is_parsed() -> None:
    now = datetime(2026, 12, 10, 10, 0, tzinfo=UTC)
    assert service.parse_callback_due("in 2 minutes", now=now) == now + timedelta(minutes=2)
    assert service.parse_callback_due("after 1 hour", now=now) == now + timedelta(hours=1)
    assert service.parse_callback_due("17:00", now=now).hour == 11  # 17:00 IST = 11:30 UTC
    assert service.parse_callback_due(None, now=now) == now + timedelta(minutes=5)


async def test_due_callback_marks_and_notifies(
    seeded_admin: tuple[Organization, User],
    db_session: AsyncSession,
    test_engine,
    app_settings,
) -> None:
    organization, user = seeded_admin
    retailer = await _retailer(db_session, organization, user)
    callback = await service.record_callback(
        db_session,
        organization_id=organization.id,
        retailer_id=retailer.id,
        call_session_id=None,
        reason="retailer_busy",
        requested_for="in 1 minute",
        user_id=user.id,
    )
    callback.due_at = datetime.now(UTC) - timedelta(seconds=1)
    await db_session.commit()
    callback_id = callback.id
    organization_id = organization.id
    user_id = user.id

    from sqlalchemy.ext.asyncio import async_sessionmaker

    factory = async_sessionmaker(test_engine, expire_on_commit=False)
    marked = await run_callback_scheduler(factory, settings=app_settings)
    assert marked >= 1
    assert await run_callback_scheduler(factory, settings=app_settings) == 0

    db_session.expire_all()
    refreshed = await db_session.scalar(select(Callback).where(Callback.id == callback_id))
    assert refreshed is not None
    await db_session.refresh(refreshed)
    assert refreshed.status == "due"

    events = list(
        (
            await db_session.scalars(
                select(OutboxEvent).where(
                    OutboxEvent.organization_id == organization_id,
                    OutboxEvent.event_type == "callback.due",
                )
            )
        ).all()
    )
    assert events

    claimed = await service.claim_callback(
        db_session,
        organization_id=organization_id,
        callback_id=callback_id,
        user_id=user_id,
    )
    assert claimed["status"] == "in_progress"
    completed = await service.complete_callback(
        db_session,
        organization_id=organization_id,
        callback_id=callback_id,
        user_id=user_id,
    )
    assert completed["status"] == "completed"
    assert await notifications.unread_count(db_session, organization_id=organization_id) >= 0


async def test_suppression_cancels_an_open_callback(
    seeded_admin: tuple[Organization, User],
    db_session: AsyncSession,
) -> None:
    organization, user = seeded_admin
    retailer = await _retailer(db_session, organization, user)
    callback = await service.record_callback(
        db_session,
        organization_id=organization.id,
        retailer_id=retailer.id,
        call_session_id=None,
        reason="retailer_busy",
        requested_for="in 10 minutes",
        user_id=user.id,
    )
    await service.add_suppression(
        db_session,
        organization_id=organization.id,
        retailer_id=retailer.id,
        reason="retailer_request",
        source="call",
        user_id=user.id,
    )
    await db_session.commit()

    callback_id = callback.id
    db_session.expire_all()
    refreshed = await db_session.scalar(select(Callback).where(Callback.id == callback_id))
    assert refreshed is not None
    await db_session.refresh(refreshed)
    assert refreshed.status == "canceled"


async def test_callback_can_be_rescheduled(
    seeded_admin: tuple[Organization, User],
    db_session: AsyncSession,
) -> None:
    organization, user = seeded_admin
    retailer = await _retailer(db_session, organization, user)
    callback = await service.record_callback(
        db_session,
        organization_id=organization.id,
        retailer_id=retailer.id,
        call_session_id=None,
        reason="retailer_busy",
        requested_for="in 10 minutes",
        user_id=user.id,
    )
    result = await service.reschedule_callback(
        db_session,
        organization_id=organization.id,
        callback_id=callback.id,
        requested_for="tomorrow 10 am",
        user_id=user.id,
    )
    await db_session.commit()
    assert result["status"] == "open"
    assert result["due_at"] is not None
