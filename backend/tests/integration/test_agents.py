from __future__ import annotations

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import APIError
from app.modules.identity.models import Organization, User
from app.modules.sales import service


async def _retailer(db_session: AsyncSession, organization: Organization, user: User):
    return await service.create_retailer(
        db_session,
        organization_id=organization.id,
        name="Agent Test Kirana",
        city="Pune",
        state="Maharashtra",
        language_code="hi-IN",
        outlet_type="Kirana",
        segment="Medium",
        distributor_code=None,
        phone_e164=None,
        estimated_monthly_sales_inr=30000,
        verification_status="verified",
        actor_user_id=user.id,
    )


async def test_agent_capacity_and_least_loaded_routing(
    seeded_admin: tuple[Organization, User],
    db_session: AsyncSession,
) -> None:
    organization, user = seeded_admin
    retailer = await _retailer(db_session, organization, user)
    second_retailer = await _retailer(db_session, organization, user)
    await service.create_agent(
        db_session,
        organization_id=organization.id,
        code="A1",
        name="Agent One",
        language_codes="hi-IN,en-IN",
        max_concurrent_calls=1,
        user_id=user.id,
    )
    second = await service.create_agent(
        db_session,
        organization_id=organization.id,
        code="A2",
        name="Agent Two",
        language_codes="hi-IN,en-IN",
        max_concurrent_calls=1,
        user_id=user.id,
    )
    await service.create_telephony_number(
        db_session,
        organization_id=organization.id,
        provider="twilio",
        phone_e164="+919900009999",
        label="Routing test",
        agent_name="Riya",
        language_code="hi-IN",
        provider_number_sid=None,
        notes=None,
        user_id=user.id,
        agent_id=None,
    )
    stored_number = await service.find_telephony_number(
        db_session, provider="twilio", phone_e164="+919900009999"
    )
    assert stored_number is not None

    routed = await service.resolve_agent_for_number(db_session, number=stored_number)
    assert routed is not None
    assert routed.code in {"A1", "A2"}

    call_one = await service.create_call_session(
        db_session,
        organization_id=organization.id,
        retailer_id=retailer.id,
        user_id=user.id,
        agent_id=routed.id,
    )
    assert call_one.agent_id == routed.id

    # The same agent is now full; the next call must go to the other pool member.
    other = await service.resolve_agent_for_number(db_session, number=stored_number)
    assert other is not None
    assert other.id != routed.id

    with pytest.raises(APIError) as failure:
        await service.create_call_session(
            db_session,
            organization_id=organization.id,
            retailer_id=second_retailer.id,
            user_id=user.id,
            agent_id=routed.id,
        )
    assert failure.value.code == "agent_capacity_reached"
    assert second["code"] == "A2"
