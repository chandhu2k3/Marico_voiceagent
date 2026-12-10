from __future__ import annotations

from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.identity.models import Organization, User
from app.modules.sales import service
from app.modules.sales.models import Retailer


async def _retailer(
    db_session: AsyncSession,
    organization: Organization,
    user: User,
    name: str,
) -> Retailer:
    retailer = await service.create_retailer(
        db_session,
        organization_id=organization.id,
        name=name,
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


async def test_campaign_excludes_dnc_and_advances_members(
    seeded_admin: tuple[Organization, User],
    db_session: AsyncSession,
) -> None:
    organization, user = seeded_admin
    first = await _retailer(db_session, organization, user, "First Kirana")
    second = await _retailer(db_session, organization, user, "Second Kirana")
    suppressed = await _retailer(db_session, organization, user, "Suppressed Kirana")
    await service.add_suppression(
        db_session,
        organization_id=organization.id,
        retailer_id=suppressed.id,
        reason="retailer_request",
        source="campaign_test",
        user_id=user.id,
    )
    await db_session.commit()

    campaign = await service.create_campaign(
        db_session,
        organization_id=organization.id,
        name="Queue run",
        retailer_ids=None,
        user_id=user.id,
    )
    assert campaign["counts"]["total"] == 2
    assert campaign["status"] == "draft"
    codes = {member["retailer_code"] for member in campaign["members"]}
    assert codes == {first.code, second.code}

    started = await service.set_campaign_status(
        db_session,
        organization_id=organization.id,
        campaign_id=campaign["id"],
        status="running",
        user_id=user.id,
    )
    assert started["status"] == "running"

    next_member = await service.next_campaign_member(
        db_session,
        organization_id=organization.id,
        campaign_id=campaign["id"],
    )
    assert next_member["member"] is not None
    member = next_member["member"]

    call = await service.create_call_session(
        db_session,
        organization_id=organization.id,
        retailer_id=member["retailer_id"],
        user_id=user.id,
    )
    attached = await service.mark_campaign_member_calling(
        db_session,
        organization_id=organization.id,
        campaign_id=campaign["id"],
        member_id=member["id"],
        call_session_id=call.id,
        retailer_id=UUID(member["retailer_id"]),
    )
    assert attached.status == "calling"

    await service.finish_call_session(
        db_session,
        organization_id=organization.id,
        session_id=call.id,
        outcome="no_order",
        transcript=[],
        metrics={},
    )
    await db_session.commit()

    detail = await service.campaign_detail(
        db_session,
        organization_id=organization.id,
        campaign_id=campaign["id"],
    )
    called = next(item for item in detail["members"] if item["id"] == member["id"])
    assert called["status"] == "called"
    assert called["outcome"] == "no_order"
    assert detail["counts"]["called"] == 1
    assert detail["counts"]["queued"] == 1


async def test_campaign_rejects_an_empty_callable_audience(
    seeded_admin: tuple[Organization, User],
    db_session: AsyncSession,
) -> None:
    organization, user = seeded_admin
    retailer = await _retailer(db_session, organization, user, "Only Kirana")
    await service.add_suppression(
        db_session,
        organization_id=organization.id,
        retailer_id=retailer.id,
        reason="retailer_request",
        source="campaign_test",
        user_id=user.id,
    )
    await db_session.commit()

    try:
        await service.create_campaign(
            db_session,
            organization_id=organization.id,
            name="Empty run",
            retailer_ids=None,
            user_id=user.id,
        )
    except Exception as exc:
        assert getattr(exc, "code", None) == "no_callable_retailers"
    else:
        raise AssertionError("A fully suppressed audience must be rejected")
