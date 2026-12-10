from __future__ import annotations

from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class DraftOrderRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    retailer_id: UUID
    call_session_id: UUID | None = None


class OrderItemRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    sku_code: str | None = Field(default=None, max_length=40)
    product_query: str | None = Field(default=None, max_length=200)
    pack_size: str | None = Field(default=None, max_length=60)
    quantity_packs: int = Field(ge=0, le=10_000)


class ConfirmOrderRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    confirmation_text: str = Field(min_length=3, max_length=2000)
    expected_summary_hash: str | None = Field(default=None, max_length=64)


class CallbackRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    reason: str = Field(min_length=2, max_length=1000)
    requested_for: str | None = Field(default=None, max_length=120)
    priority: int = Field(default=0, ge=0, le=10)
    call_session_id: UUID | None = None


class ComplaintRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    summary: str = Field(min_length=2, max_length=2000)
    call_session_id: UUID | None = None


class DncRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    reason: str = Field(default="retailer_request", min_length=2, max_length=200)
    call_session_id: UUID | None = None


class RetailerCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str = Field(min_length=2, max_length=200)
    city: str = Field(min_length=2, max_length=100)
    state: str = Field(min_length=2, max_length=100)
    language_code: str = Field(default="hi-IN", max_length=20)
    outlet_type: str = Field(default="Kirana", max_length=80)
    segment: str = Field(default="Unverified", max_length=80)
    distributor_code: str | None = Field(default=None, max_length=40)
    phone_e164: str | None = Field(default=None, max_length=24)
    estimated_monthly_sales_inr: float = Field(default=0, ge=0)


class RetailerUpdateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str | None = Field(default=None, min_length=2, max_length=200)
    city: str | None = Field(default=None, min_length=2, max_length=100)
    state: str | None = Field(default=None, min_length=2, max_length=100)
    language_code: str | None = Field(default=None, max_length=20)
    outlet_type: str | None = Field(default=None, max_length=80)
    segment: str | None = Field(default=None, max_length=80)
    distributor_code: str | None = Field(default=None, max_length=40)
    phone_e164: str | None = Field(default=None, max_length=24)
    is_active: bool | None = None
    verification_status: str | None = Field(default=None, max_length=30)
    estimated_monthly_sales_inr: float | None = Field(default=None, ge=0)


class InboundResolveRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    phone_e164: str = Field(min_length=6, max_length=24)
    spoken_name: str | None = Field(default=None, max_length=200)
    city: str | None = Field(default=None, max_length=100)
    state: str | None = Field(default=None, max_length=100)
    language_code: str | None = Field(default=None, max_length=20)
    create_if_missing: bool = False
    force_create: bool = False


class VoiceSessionRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    retailer_id: UUID
    campaign_id: UUID | None = None
    campaign_member_id: UUID | None = None
    callback_id: UUID | None = None


class OutboundCallRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    retailer_id: UUID
    phone_e164: str = Field(min_length=8, max_length=20)
    source: str = Field(default="operator_attested", max_length=40)
    evidence: str | None = Field(default=None, max_length=1000)
    consent_confirmed: bool = False
    callback_id: UUID | None = None
    campaign_member_id: UUID | None = None
    test_call: bool = False
    agent_id: UUID | None = None


class CallbackRescheduleRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    requested_for: str = Field(min_length=1, max_length=120)


class CampaignCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str = Field(min_length=2, max_length=120)
    retailer_ids: list[UUID] | None = None
    notes: str | None = Field(default=None, max_length=2000)


class CampaignStatusRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    status: str = Field(min_length=4, max_length=20)


class TelephonyNumberCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    provider: str = Field(default="twilio", max_length=30)
    phone_e164: str = Field(min_length=6, max_length=24)
    label: str = Field(default="Inbound sales line", max_length=120)
    agent_name: str = Field(default="Riya", max_length=120)
    agent_id: UUID | None = None
    language_code: str = Field(default="hi-IN", max_length=20)
    provider_number_sid: str | None = Field(default=None, max_length=64)
    notes: str | None = Field(default=None, max_length=2000)


class TelephonyNumberUpdateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    label: str | None = Field(default=None, max_length=120)
    agent_name: str | None = Field(default=None, max_length=120)
    agent_id: UUID | None = None
    language_code: str | None = Field(default=None, max_length=20)
    status: str | None = Field(default=None, max_length=20)
    inbound_enabled: bool | None = None
    provider_number_sid: str | None = Field(default=None, max_length=64)
    notes: str | None = Field(default=None, max_length=2000)


class AgentCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    code: str = Field(min_length=2, max_length=40)
    name: str = Field(min_length=2, max_length=120)
    language_codes: str = Field(default="hi-IN,en-IN", max_length=200)
    max_concurrent_calls: int = Field(default=10, ge=1, le=1000)


class AgentUpdateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str | None = Field(default=None, min_length=2, max_length=120)
    language_codes: str | None = Field(default=None, max_length=200)
    max_concurrent_calls: int | None = Field(default=None, ge=1, le=1000)
    status: str | None = Field(default=None, max_length=20)
