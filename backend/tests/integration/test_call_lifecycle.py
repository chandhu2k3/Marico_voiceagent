from __future__ import annotations

import asyncio
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker

from app.core.errors import APIError
from app.modules.identity.models import Organization, User
from app.modules.sales import service


async def _retailer(db_session: AsyncSession, organization: Organization, user: User):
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
    await db_session.commit()
    return retailer


async def test_one_active_call_per_retailer(
    seeded_admin: tuple[Organization, User],
    db_session: AsyncSession,
) -> None:
    organization, user = seeded_admin
    retailer = await _retailer(db_session, organization, user)

    first = await service.create_call_session(
        db_session,
        organization_id=organization.id,
        retailer_id=retailer.id,
        user_id=user.id,
    )
    assert first.status == "active"

    with pytest.raises(APIError) as failure:
        await service.create_call_session(
            db_session,
            organization_id=organization.id,
            retailer_id=retailer.id,
            user_id=user.id,
        )
    assert failure.value.status_code == 409
    assert failure.value.code == "call_in_progress"

    await service.finish_call_session(
        db_session,
        organization_id=organization.id,
        session_id=first.id,
        outcome="no_order",
        transcript=[],
        metrics={},
    )
    await db_session.commit()

    second = await service.create_call_session(
        db_session,
        organization_id=organization.id,
        retailer_id=retailer.id,
        user_id=user.id,
    )
    assert second.id != first.id
    assert second.status == "active"


async def test_stale_active_call_does_not_block_forever(
    seeded_admin: tuple[Organization, User],
    db_session: AsyncSession,
) -> None:
    organization, user = seeded_admin
    retailer = await _retailer(db_session, organization, user)

    first = await service.create_call_session(
        db_session,
        organization_id=organization.id,
        retailer_id=retailer.id,
        user_id=user.id,
    )
    first.started_at = datetime.now(UTC) - timedelta(minutes=31)
    await db_session.commit()

    second = await service.create_call_session(
        db_session,
        organization_id=organization.id,
        retailer_id=retailer.id,
        user_id=user.id,
    )
    assert second.id != first.id


async def test_dnc_blocks_a_new_call(
    seeded_admin: tuple[Organization, User],
    db_session: AsyncSession,
) -> None:
    organization, user = seeded_admin
    retailer = await _retailer(db_session, organization, user)
    await service.add_suppression(
        db_session,
        organization_id=organization.id,
        retailer_id=retailer.id,
        reason="retailer_request",
        source="golden_test",
        user_id=user.id,
    )
    await db_session.commit()

    with pytest.raises(APIError) as failure:
        await service.create_call_session(
            db_session,
            organization_id=organization.id,
            retailer_id=retailer.id,
            user_id=user.id,
        )
    assert failure.value.status_code == 409
    assert failure.value.code == "retailer_suppressed"


async def test_organisation_concurrency_cap(
    seeded_admin: tuple[Organization, User],
    db_session: AsyncSession,
) -> None:
    organization, user = seeded_admin
    first_retailer = await _retailer(db_session, organization, user)
    second_retailer = await _retailer(db_session, organization, user)

    await service.create_call_session(
        db_session,
        organization_id=organization.id,
        retailer_id=first_retailer.id,
        user_id=user.id,
        max_concurrent_calls=1,
    )

    with pytest.raises(APIError) as failure:
        await service.create_call_session(
            db_session,
            organization_id=organization.id,
            retailer_id=second_retailer.id,
            user_id=user.id,
            max_concurrent_calls=1,
        )
    assert failure.value.status_code == 429
    assert failure.value.code == "call_capacity_reached"


async def test_concurrent_admission_is_atomic(
    seeded_admin: tuple[Organization, User],
    db_session: AsyncSession,
    test_engine: AsyncEngine,
) -> None:
    organization, user = seeded_admin
    first_retailer = await _retailer(db_session, organization, user)
    second_retailer = await _retailer(db_session, organization, user)
    await db_session.commit()

    factory = async_sessionmaker(test_engine, expire_on_commit=False)

    async def attempt(retailer_id) -> str:
        async with factory() as session:
            try:
                await service.create_call_session(
                    session,
                    organization_id=organization.id,
                    retailer_id=retailer_id,
                    user_id=user.id,
                    max_concurrent_calls=1,
                )
                await session.commit()
                return "created"
            except APIError as exc:
                await session.rollback()
                return exc.code

    results = await asyncio.gather(
        attempt(first_retailer.id),
        attempt(second_retailer.id),
    )

    assert sorted(results) == ["call_capacity_reached", "created"]


async def test_callbacks_are_listed_with_retailer_context(
    seeded_admin: tuple[Organization, User],
    db_session: AsyncSession,
) -> None:
    organization, user = seeded_admin
    retailer = await _retailer(db_session, organization, user)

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

    rows = await service.list_callbacks(db_session, organization_id=organization.id)
    assert len(rows) == 1
    assert rows[0]["retailer_code"] == retailer.code
    assert rows[0]["status"] == "open"
    assert rows[0]["requested_for"] == "17:00"
