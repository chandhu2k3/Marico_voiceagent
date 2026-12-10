from __future__ import annotations

import hashlib
import json
import re
from datetime import UTC, date, datetime, time, timedelta, timezone
from decimal import Decimal
from typing import Any
from uuid import UUID, uuid4

from sqlalchemy import func, or_, select, update
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.errors import APIError
from app.modules.audit.service import record_event
from app.modules.platform.outbox import enqueue
from app.modules.sales.models import (
    Agent,
    Brand,
    Callback,
    CallConsent,
    CallSession,
    Campaign,
    CampaignMember,
    Complaint,
    Distributor,
    DistributorInventory,
    InventorySnapshot,
    Order,
    OrderItem,
    OutboundAttempt,
    Product,
    ProductPack,
    PurchaseHistory,
    Retailer,
    RetailerContact,
    RetailerPreference,
    SuppressionEntry,
    TelephonyNumber,
)

ZERO = Decimal("0")
CALLBACK_TIMEZONE = timezone(timedelta(hours=5, minutes=30), "IST")

LANGUAGE_LABELS: dict[str, str] = {
    "hi-IN": "Hindi",
    "gu-IN": "Gujarati",
    "mr-IN": "Marathi",
    "ta-IN": "Tamil",
    "te-IN": "Telugu",
    "kn-IN": "Kannada",
    "ml-IN": "Malayalam",
    "bn-IN": "Bengali",
    "or-IN": "Odia",
    "as-IN": "Assamese",
    "pa-IN": "Punjabi",
    "en-IN": "English",
}

VERIFICATION_STATUSES = {"verified", "provisional"}


PACK_TEXT_RE = re.compile(
    r"(\d+(?:\.\d+)?)\s*(ml|millilitre|milliliter|l|litre|liter|g|gram|kg|kilogram)\b",
    re.IGNORECASE,
)
PACK_QUERY_STOPWORDS = {
    "the",
    "and",
    "for",
    "with",
    "pack",
    "packs",
    "packet",
    "packets",
    "piece",
    "pieces",
    "bottle",
    "bottles",
    "box",
    "boxes",
    "carton",
    "cartons",
    "chahiye",
    "chaiye",
    "de",
    "do",
    "dijiye",
    "bhej",
    "bhejo",
    "add",
    "kar",
    "karo",
    "daal",
    "order",
    "mein",
    "ke",
    "ka",
    "ki",
    "bhi",
    "है",
    "का",
    "के",
    "की",
    "में",
    "पैक",
    "पैकेट",
    "चाहिए",
    "दीजिए",
    "भेज",
    "डाल",
    "ऑर्डर",
    "कर",
    "दो",
}

# Product words spoken in Indic scripts are normalised to the catalogue's Latin
# names. This is string normalisation only; it never converts pack quantities.
INDIC_QUERY_TERMS = {
    "पैराशूट": " parachute ",
    "पैरासूट": " parachute ",
    "कोकोनट": " coconut ",
    "नारियल": " coconut ",
    "ऑयल": " oil ",
    "तेल": " oil ",
    "शैम्पू": " shampoo ",
    "शैम्पो": " shampoo ",
    "सैफोला": " saffola ",
    "सैफ़ोला": " saffola ",
    "सैफोल": " saffola ",
    "गोल्ड": " gold ",
    "ओट्स": " oats ",
    "जैस्मिन": " jasmine ",
    "जैस्मीन": " jasmine ",
    "एलोवेरा": " aloe vera ",
    "हेयर": " hair ",
    "क्रीम": " cream ",
    "मिलीलीटर": " ml ",
    "एमएल": " ml ",
    "लीटर": " litre ",
    "लिटर": " litre ",
    "ग्राम": " g ",
    "किलो": " kg ",
}


def normalize_query_text(text: str) -> str:
    normalized = text
    for source, target in INDIC_QUERY_TERMS.items():
        normalized = normalized.replace(source, target)
    return re.sub(r"\s+", " ", normalized).strip()


def money(value: Decimal | int | float | None) -> Decimal:
    if value is None:
        return ZERO
    return Decimal(str(value)).quantize(Decimal("0.01"))


def iso(value: datetime | date | None) -> str | None:
    return value.isoformat() if value is not None else None


async def list_retailers(
    session: AsyncSession,
    *,
    organization_id: UUID,
    query: str | None = None,
    limit: int = 200,
) -> list[Retailer]:
    statement = (
        select(Retailer)
        .where(Retailer.organization_id == organization_id, Retailer.is_active.is_(True))
        .options(selectinload(Retailer.distributor), selectinload(Retailer.preference))
        .order_by(Retailer.code)
        .limit(limit)
    )
    if query:
        pattern = f"%{query.strip()}%"
        statement = statement.where(
            or_(
                Retailer.code.ilike(pattern),
                Retailer.name.ilike(pattern),
                Retailer.city.ilike(pattern),
            )
        )
    return list((await session.scalars(statement)).all())


async def get_retailer(
    session: AsyncSession, *, organization_id: UUID, retailer_id: UUID
) -> Retailer:
    retailer = await session.scalar(
        select(Retailer)
        .where(Retailer.organization_id == organization_id, Retailer.id == retailer_id)
        .options(selectinload(Retailer.distributor), selectinload(Retailer.preference))
    )
    if retailer is None:
        raise APIError(status_code=404, code="retailer_not_found", message="Retailer not found")
    return retailer


def normalize_phone_e164(value: str) -> str:
    """Normalise an Indian phone number to E.164 without inventing digits."""

    digits = re.sub(r"\D", "", value or "")
    if len(digits) == 11 and digits.startswith("0"):
        digits = digits[1:]
    if len(digits) == 10:
        digits = "91" + digits
    if len(digits) != 12 or not digits.startswith("91"):
        raise APIError(
            status_code=422,
            code="invalid_phone",
            message="Enter a valid Indian mobile number with 10 digits.",
        )
    return "+" + digits


def mask_phone_e164(value: str) -> str:
    return f"{value[:3]}****{value[-4:]}"


def retailer_admin_summary(retailer: Retailer) -> dict[str, Any]:
    return {
        "id": str(retailer.id),
        "code": retailer.code,
        "name": retailer.name,
        "city": retailer.city,
        "state": retailer.state,
        "language_label": retailer.language_label,
        "language_code": retailer.language_code,
        "outlet_type": retailer.outlet_type,
        "segment": retailer.segment,
        "verification_status": retailer.verification_status,
        "estimated_monthly_sales_inr": float(retailer.estimated_monthly_sales_inr),
        "distributor_code": retailer.distributor.code if retailer.distributor else None,
        "distributor_name": retailer.distributor.name if retailer.distributor else None,
        "is_active": retailer.is_active,
    }


async def _distributor_by_code(
    session: AsyncSession, *, organization_id: UUID, code: str | None
) -> Distributor | None:
    if not code:
        return None
    distributor = await session.scalar(
        select(Distributor).where(
            Distributor.organization_id == organization_id,
            Distributor.code == code,
        )
    )
    if distributor is None:
        raise APIError(
            status_code=422,
            code="distributor_not_found",
            message=f"Distributor {code} was not found in this organisation.",
        )
    return distributor


async def _next_retailer_code(session: AsyncSession, *, organization_id: UUID) -> str:
    codes = list(
        (
            await session.scalars(
                select(Retailer.code).where(
                    Retailer.organization_id == organization_id,
                    Retailer.code.like("R%"),
                )
            )
        ).all()
    )
    numbers = [int(code[1:]) for code in codes if code[1:].isdigit()]
    return f"R{max(numbers, default=0) + 1:03d}"


async def _link_phone(
    session: AsyncSession,
    *,
    organization_id: UUID,
    retailer: Retailer,
    phone: str,
) -> None:
    existing = await session.scalar(
        select(RetailerContact).where(
            RetailerContact.organization_id == organization_id,
            RetailerContact.phone_e164 == phone,
        )
    )
    if existing is not None and existing.retailer_id != retailer.id:
        raise APIError(
            status_code=409,
            code="phone_already_linked",
            message="This phone number is already linked to another retailer.",
        )
    if existing is not None:
        existing.is_primary = True
        existing.is_synthetic = False
        return
    contact = RetailerContact(
        organization_id=organization_id,
        retailer_id=retailer.id,
        synthetic_contact_id=f"inbound-{hashlib.sha256(phone.encode()).hexdigest()[:12]}",
        phone_e164=phone,
        is_primary=True,
        is_synthetic=False,
    )
    session.add(contact)
    await session.flush()


async def create_retailer(
    session: AsyncSession,
    *,
    organization_id: UUID,
    name: str,
    city: str,
    state: str,
    language_code: str,
    outlet_type: str,
    segment: str,
    distributor_code: str | None,
    phone_e164: str | None,
    estimated_monthly_sales_inr: float,
    verification_status: str,
    actor_user_id: UUID | None,
    action: str = "retailer.created",
) -> Retailer:
    language_code = (language_code or "hi-IN").strip()
    if language_code not in LANGUAGE_LABELS:
        raise APIError(
            status_code=422,
            code="unsupported_language",
            message=f"Unsupported language code: {language_code}",
        )
    if verification_status not in VERIFICATION_STATUSES:
        raise APIError(
            status_code=422,
            code="invalid_verification_status",
            message="Verification status must be verified or provisional.",
        )
    distributor = await _distributor_by_code(
        session, organization_id=organization_id, code=distributor_code
    )
    retailer = Retailer(
        organization_id=organization_id,
        code=await _next_retailer_code(session, organization_id=organization_id),
        name=name.strip(),
        city=city.strip(),
        state=state.strip(),
        language_label=LANGUAGE_LABELS[language_code],
        language_code=language_code,
        outlet_type=outlet_type.strip() or "Kirana",
        segment=segment.strip() or "Unverified",
        verification_status=verification_status,
        estimated_monthly_sales_inr=money(estimated_monthly_sales_inr),
        distributor_id=distributor.id if distributor else None,
    )
    session.add(retailer)
    await session.flush()

    session.add(
        RetailerPreference(
            organization_id=organization_id,
            retailer_id=retailer.id,
            calling_window_label="Any",
            calling_window_start=None,
            calling_window_end=None,
            preferred_brands_text="",
            purchase_frequency_days=30,
            typical_order_value_inr=money(0),
            cross_sell_opportunity="",
            do_not_call_flag=False,
        )
    )
    if phone_e164:
        await _link_phone(
            session,
            organization_id=organization_id,
            retailer=retailer,
            phone=normalize_phone_e164(phone_e164),
        )

    await session.refresh(retailer, attribute_names=["distributor"])
    summary = retailer_admin_summary(retailer)
    await record_event(
        session,
        organization_id=organization_id,
        actor_user_id=actor_user_id,
        action=action,
        entity_type="retailer",
        entity_id=str(retailer.id),
        after=summary,
    )
    return retailer


async def update_retailer(
    session: AsyncSession,
    *,
    organization_id: UUID,
    retailer_id: UUID,
    changes: dict[str, Any],
    actor_user_id: UUID | None,
) -> Retailer:
    retailer = await get_retailer(session, organization_id=organization_id, retailer_id=retailer_id)
    editable = {
        "name",
        "city",
        "state",
        "language_code",
        "outlet_type",
        "segment",
        "distributor_code",
        "phone_e164",
        "is_active",
        "verification_status",
        "estimated_monthly_sales_inr",
    }
    unknown = set(changes) - editable
    if unknown:
        raise APIError(
            status_code=422,
            code="field_not_editable",
            message=f"Fields cannot be edited here: {', '.join(sorted(unknown))}",
        )

    before: dict[str, Any] = {}
    after: dict[str, Any] = {}

    if "language_code" in changes:
        code = str(changes.pop("language_code") or "").strip()
        if code not in LANGUAGE_LABELS:
            raise APIError(
                status_code=422,
                code="unsupported_language",
                message=f"Unsupported language code: {code}",
            )
        if retailer.language_code != code:
            before["language_code"] = retailer.language_code
            after["language_code"] = code
            retailer.language_code = code
            retailer.language_label = LANGUAGE_LABELS[code]

    if "distributor_code" in changes:
        code = changes.pop("distributor_code")
        distributor = await _distributor_by_code(
            session, organization_id=organization_id, code=code
        )
        new_id = distributor.id if distributor else None
        if retailer.distributor_id != new_id:
            before["distributor_code"] = retailer.distributor.code if retailer.distributor else None
            after["distributor_code"] = code
            retailer.distributor_id = new_id

    if "phone_e164" in changes:
        raw_phone = changes.pop("phone_e164")
        if raw_phone:
            phone = normalize_phone_e164(str(raw_phone))
            await _link_phone(
                session,
                organization_id=organization_id,
                retailer=retailer,
                phone=phone,
            )
            before["phone"] = "changed"
            after["phone"] = mask_phone_e164(phone)

    if "verification_status" in changes:
        status = str(changes.pop("verification_status") or "").strip()
        if status not in VERIFICATION_STATUSES:
            raise APIError(
                status_code=422,
                code="invalid_verification_status",
                message="Verification status must be verified or provisional.",
            )
        if retailer.verification_status != status:
            before["verification_status"] = retailer.verification_status
            after["verification_status"] = status
            retailer.verification_status = status

    if "estimated_monthly_sales_inr" in changes:
        value = changes.pop("estimated_monthly_sales_inr")
        new_value = money(float(value or 0))
        if retailer.estimated_monthly_sales_inr != new_value:
            before["estimated_monthly_sales_inr"] = float(retailer.estimated_monthly_sales_inr)
            after["estimated_monthly_sales_inr"] = float(new_value)
            retailer.estimated_monthly_sales_inr = new_value

    for field in ("name", "city", "state", "outlet_type", "segment", "is_active"):
        if field not in changes:
            continue
        value = changes.pop(field)
        if value is None:
            raise APIError(
                status_code=422,
                code="invalid_value",
                message=f"{field} cannot be empty.",
            )
        current = getattr(retailer, field)
        if current != value:
            before[field] = current
            after[field] = value
            setattr(retailer, field, value)

    if after:
        await session.flush()
        await session.refresh(retailer, attribute_names=["distributor"])
        await record_event(
            session,
            organization_id=organization_id,
            actor_user_id=actor_user_id,
            action="retailer.updated",
            entity_type="retailer",
            entity_id=str(retailer.id),
            before=before,
            after=after,
        )
    return retailer


async def resolve_inbound_caller(
    session: AsyncSession,
    *,
    organization_id: UUID,
    phone_e164: str,
    spoken_name: str | None,
    city: str | None,
    state: str | None,
    language_code: str | None,
    create_if_missing: bool,
    force_create: bool,
    actor_user_id: UUID | None,
) -> dict[str, Any]:
    phone = normalize_phone_e164(phone_e164)
    contact = await session.scalar(
        select(RetailerContact).where(
            RetailerContact.organization_id == organization_id,
            RetailerContact.phone_e164 == phone,
        )
    )
    if contact is not None:
        retailer = await get_retailer(
            session, organization_id=organization_id, retailer_id=contact.retailer_id
        )
        await record_event(
            session,
            organization_id=organization_id,
            actor_user_id=actor_user_id,
            action="retailer.inbound_matched",
            entity_type="retailer",
            entity_id=str(retailer.id),
            after={
                "phone": mask_phone_e164(phone),
                "spoken_name": spoken_name,
                "language_code": language_code,
                "direction": "inbound",
            },
        )
        return {
            "matched": True,
            "created": False,
            "method": "ani_contact",
            "phone_masked": mask_phone_e164(phone),
            "language_mismatch": bool(
                language_code and retailer.language_code and language_code != retailer.language_code
            ),
            "retailer": retailer_admin_summary(retailer),
            "candidates": [],
        }

    candidates: list[dict[str, Any]] = []
    if spoken_name and spoken_name.strip():
        pattern = f"%{spoken_name.strip()}%"
        rows = list(
            (
                await session.scalars(
                    select(Retailer)
                    .where(
                        Retailer.organization_id == organization_id,
                        Retailer.is_active.is_(True),
                        Retailer.name.ilike(pattern),
                    )
                    .options(selectinload(Retailer.distributor), selectinload(Retailer.preference))
                    .limit(3)
                )
            ).all()
        )
        candidates = [retailer_admin_summary(row) for row in rows]

    if create_if_missing and candidates and not force_create:
        return {
            "matched": False,
            "created": False,
            "method": "candidate_review",
            "phone_masked": mask_phone_e164(phone),
            "needs_confirmation": True,
            "retailer": None,
            "candidates": candidates,
        }

    if create_if_missing:
        if not (spoken_name and city and state):
            raise APIError(
                status_code=422,
                code="missing_identity",
                message="Name, city and state are required to create a retailer.",
            )
        retailer = await create_retailer(
            session,
            organization_id=organization_id,
            name=spoken_name,
            city=city,
            state=state,
            language_code=language_code or "hi-IN",
            outlet_type="Kirana",
            segment="Unverified",
            distributor_code=None,
            phone_e164=phone,
            estimated_monthly_sales_inr=0,
            verification_status="provisional",
            actor_user_id=actor_user_id,
            action="retailer.created_inbound",
        )
        return {
            "matched": True,
            "created": True,
            "method": "created_provisional",
            "phone_masked": mask_phone_e164(phone),
            "needs_confirmation": False,
            "retailer": retailer_admin_summary(retailer),
            "candidates": candidates,
        }

    return {
        "matched": False,
        "created": False,
        "method": "no_match",
        "phone_masked": mask_phone_e164(phone),
        "needs_confirmation": bool(candidates),
        "retailer": None,
        "candidates": candidates,
    }


async def active_suppression(
    session: AsyncSession, *, organization_id: UUID, retailer_id: UUID
) -> SuppressionEntry | None:
    return await session.scalar(
        select(SuppressionEntry).where(
            SuppressionEntry.organization_id == organization_id,
            SuppressionEntry.is_active.is_(True),
            SuppressionEntry.retailer_id == retailer_id,
        )
    )


async def active_suppression_ids(
    session: AsyncSession, *, organization_id: UUID, retailer_ids: list[UUID]
) -> set[UUID]:
    if not retailer_ids:
        return set()
    rows = await session.scalars(
        select(SuppressionEntry.retailer_id).where(
            SuppressionEntry.organization_id == organization_id,
            SuppressionEntry.is_active.is_(True),
            SuppressionEntry.retailer_id.in_(retailer_ids),
        )
    )
    return {retailer_id for retailer_id in rows.all() if retailer_id is not None}


async def active_suppression_details(
    session: AsyncSession, *, organization_id: UUID, retailer_ids: list[UUID]
) -> dict[UUID, dict[str, str]]:
    """Reason and source for each actively suppressed retailer."""

    if not retailer_ids:
        return {}
    rows = (
        await session.execute(
            select(
                SuppressionEntry.retailer_id,
                SuppressionEntry.reason,
                SuppressionEntry.source,
            ).where(
                SuppressionEntry.organization_id == organization_id,
                SuppressionEntry.is_active.is_(True),
                SuppressionEntry.retailer_id.in_(retailer_ids),
            )
        )
    ).all()
    return {
        retailer_id: {"reason": reason, "source": source}
        for retailer_id, reason, source in rows
        if retailer_id is not None
    }


async def latest_snapshot(
    session: AsyncSession, *, organization_id: UUID
) -> InventorySnapshot | None:
    return await session.scalar(
        select(InventorySnapshot)
        .where(
            InventorySnapshot.organization_id == organization_id,
            InventorySnapshot.status == "completed",
        )
        .order_by(InventorySnapshot.snapshot_date.desc(), InventorySnapshot.observed_at.desc())
        .limit(1)
    )


async def retailer_context(
    session: AsyncSession, *, organization_id: UUID, retailer_id: UUID
) -> dict[str, Any]:
    retailer = await get_retailer(session, organization_id=organization_id, retailer_id=retailer_id)
    suppression = await active_suppression(
        session, organization_id=organization_id, retailer_id=retailer_id
    )
    contacts = list(
        (
            await session.scalars(
                select(RetailerContact).where(
                    RetailerContact.organization_id == organization_id,
                    RetailerContact.retailer_id == retailer_id,
                )
            )
        ).all()
    )
    preference = retailer.preference

    history_rows = list(
        (
            await session.execute(
                select(PurchaseHistory, ProductPack, Product, Brand)
                .join(ProductPack, PurchaseHistory.product_pack_id == ProductPack.id)
                .join(Product, ProductPack.product_id == Product.id)
                .join(Brand, Product.brand_id == Brand.id)
                .where(
                    PurchaseHistory.organization_id == organization_id,
                    PurchaseHistory.retailer_id == retailer_id,
                )
                .order_by(PurchaseHistory.order_date.desc())
            )
        ).all()
    )
    history = [
        {
            "transaction_code": purchase.transaction_code,
            "sku_code": pack.sku_code,
            "product": product.name,
            "brand": brand.name,
            "pack_size": pack.pack_size_label,
            "selling_unit": pack.selling_unit_label,
            "last_order_packs": purchase.last_order_packs,
            "previous_order_packs": purchase.previous_order_packs,
            "average_monthly_packs": float(purchase.average_monthly_packs),
            "order_date": iso(purchase.order_date),
            "days_since_last_order": purchase.reported_days_since_last_order,
        }
        for purchase, pack, product, brand in history_rows
    ]

    snapshot = await latest_snapshot(session, organization_id=organization_id)
    inventory: list[dict[str, Any]] = []
    inventory_meta: dict[str, Any] | None = None
    if snapshot is not None and retailer.distributor_id is not None:
        inventory_rows = list(
            (
                await session.execute(
                    select(DistributorInventory, ProductPack, Product, Brand)
                    .join(ProductPack, DistributorInventory.product_pack_id == ProductPack.id)
                    .join(Product, ProductPack.product_id == Product.id)
                    .join(Brand, Product.brand_id == Brand.id)
                    .where(
                        DistributorInventory.organization_id == organization_id,
                        DistributorInventory.snapshot_id == snapshot.id,
                        DistributorInventory.distributor_id == retailer.distributor_id,
                    )
                    .order_by(ProductPack.sku_code)
                )
            ).all()
        )
        inventory = [
            {
                "sku_code": pack.sku_code,
                "product": product.name,
                "brand": brand.name,
                "pack_size": pack.pack_size_label,
                "selling_unit": pack.selling_unit_label,
                "available_packs": line.available_packs,
                "stock_status": line.stock_status,
                "billing_price_inr": float(pack.distributor_billing_price_inr),
            }
            for line, pack, product, brand in inventory_rows
        ]
        inventory_meta = {
            "snapshot_id": str(snapshot.id),
            "snapshot_date": iso(snapshot.snapshot_date),
            "observed_at": iso(snapshot.observed_at),
            "source_kind": snapshot.source_kind,
            "source_system": snapshot.source_system,
            "is_live": False,
            "age_days": (date.today() - snapshot.snapshot_date).days,
            "note": "Historical snapshot. Never treat as live availability.",
        }

    seen: set[UUID] = set()
    recommended: list[dict[str, Any]] = []
    for row in history_rows:
        _, pack, product, brand = row
        if pack.id in seen:
            continue
        seen.add(pack.id)
        if len(recommended) >= 5:
            break
        recommended.append(
            {
                "sku_code": pack.sku_code,
                "product": product.name,
                "brand": brand.name,
                "pack_size": pack.pack_size_label,
                "selling_unit": pack.selling_unit_label,
                "billing_price_inr": float(pack.distributor_billing_price_inr),
                "mrp_inr": float(pack.mrp_inr),
            }
        )

    return {
        "retailer": {
            "id": str(retailer.id),
            "code": retailer.code,
            "name": retailer.name,
            "city": retailer.city,
            "state": retailer.state,
            "language_label": retailer.language_label,
            "language_code": retailer.language_code or "en-IN",
            "outlet_type": retailer.outlet_type,
            "segment": retailer.segment,
            "estimated_monthly_sales_inr": float(retailer.estimated_monthly_sales_inr),
        },
        "distributor": {
            "id": str(retailer.distributor.id) if retailer.distributor else None,
            "code": retailer.distributor.code if retailer.distributor else None,
            "name": retailer.distributor.name if retailer.distributor else None,
            "name_status": retailer.distributor.name_status if retailer.distributor else None,
        },
        "preference": (
            {
                "calling_window": preference.calling_window_label,
                "preferred_brands": preference.preferred_brands_text,
                "purchase_frequency_days": preference.purchase_frequency_days,
                "typical_order_value_inr": float(preference.typical_order_value_inr),
                "cross_sell_opportunity": preference.cross_sell_opportunity,
                "do_not_call_flag": preference.do_not_call_flag,
            }
            if preference is not None
            else None
        ),
        "contacts": [
            {
                "synthetic_contact_id": contact.synthetic_contact_id,
                "phone_available": contact.phone_e164 is not None,
                "is_synthetic": contact.is_synthetic,
            }
            for contact in contacts
        ],
        "suppression": {
            "is_suppressed": suppression is not None,
            "reason": suppression.reason if suppression else None,
            "source": suppression.source if suppression else None,
        },
        "purchase_history": history,
        "inventory_snapshot": inventory_meta,
        "inventory": inventory,
        "recommended": recommended,
    }


async def retailer_brief(
    session: AsyncSession, *, organization_id: UUID, retailer_id: UUID
) -> dict[str, Any]:
    """A compact, deterministic brief for the voice agent.

    Computed after identity verification. It keeps the LLM from making multiple
    context tool calls and gives it explicit, verified recommendation reasons.
    """

    context = await retailer_context(
        session, organization_id=organization_id, retailer_id=retailer_id
    )
    retailer = context["retailer"]
    distributor = context["distributor"]
    preference = context["preference"] or {}
    history = context["purchase_history"]
    inventory = {row["sku_code"]: row for row in context["inventory"]}

    by_sku: dict[str, dict[str, Any]] = {}
    for row in history:
        current = by_sku.get(row["sku_code"])
        if current is None or row["average_monthly_packs"] > current["average_monthly_packs"]:
            by_sku[row["sku_code"]] = row
    top = sorted(by_sku.values(), key=lambda row: row["average_monthly_packs"], reverse=True)[:3]
    top_skus = []
    for row in top:
        stock = inventory.get(row["sku_code"], {})
        top_skus.append(
            {
                "sku_code": row["sku_code"],
                "product": row["product"],
                "pack_size": row["pack_size"],
                "average_monthly_packs": row["average_monthly_packs"],
                "last_order_packs": row["last_order_packs"],
                "days_since_last_order": row["days_since_last_order"],
                "available_packs": stock.get("available_packs"),
                "billing_price_inr": stock.get("billing_price_inr"),
            }
        )

    last_order_date = max((row["order_date"] for row in history), default=None)
    days_since = min((row["days_since_last_order"] for row in history), default=None)
    preferred_brands = [
        brand.strip()
        for brand in str(preference.get("preferred_brands", "")).split(",")
        if brand.strip()
    ]

    top_codes = {row["sku_code"] for row in top}
    cross_sell: dict[str, Any] | None = None
    for candidate in context["inventory"]:
        if candidate["sku_code"] in top_codes:
            continue
        if candidate["available_packs"] <= 0:
            continue
        if preferred_brands and candidate["brand"] not in preferred_brands:
            continue
        cross_sell = candidate
        break
    if cross_sell is None:
        for candidate in context["inventory"]:
            if candidate["sku_code"] in top_codes or candidate["available_packs"] <= 0:
                continue
            cross_sell = candidate
            break

    recommended: list[dict[str, Any]] = []
    for row in top_skus:
        if (row["available_packs"] or 0) <= 0:
            continue
        recommended.append(
            {
                "sku_code": row["sku_code"],
                "product": row["product"],
                "pack_size": row["pack_size"],
                "available_packs": row["available_packs"],
                "billing_price_inr": row["billing_price_inr"],
                "reason": (
                    f"replenishment: average {row['average_monthly_packs']} packs/month, "
                    f"last order {row['last_order_packs']} packs"
                ),
                "kind": "replenishment",
            }
        )
        break
    if cross_sell is not None:
        recommended.append(
            {
                "sku_code": cross_sell["sku_code"],
                "product": cross_sell["product"],
                "pack_size": cross_sell["pack_size"],
                "available_packs": cross_sell["available_packs"],
                "billing_price_inr": cross_sell["billing_price_inr"],
                "reason": "cross-sell: preferred/adjacent brand with stock in the snapshot",
                "kind": "cross_sell",
            }
        )

    lapsed = None
    frequency = int(preference.get("purchase_frequency_days") or 0)
    for row in top_skus:
        if frequency and row["days_since_last_order"] > frequency:
            lapsed = {
                "sku_code": row["sku_code"],
                "product": row["product"],
                "pack_size": row["pack_size"],
                "days_since_last_order": row["days_since_last_order"],
                "purchase_frequency_days": frequency,
            }
            break

    return {
        "retailer": {
            **retailer,
            "estimated_monthly_sales_inr": retailer["estimated_monthly_sales_inr"],
        },
        "distributor": distributor,
        "preference": preference,
        "last_order_date": last_order_date,
        "days_since_last_order": days_since,
        "top_skus": top_skus,
        "recommended": recommended[:2],
        "lapsed": lapsed,
        "purchase_frequency_days": frequency,
        "stock_snapshot_date": (
            context["inventory_snapshot"]["snapshot_date"]
            if context["inventory_snapshot"]
            else None
        ),
        "note": "Synthetic estimates and a dated snapshot; not live availability.",
    }


async def list_products(
    session: AsyncSession, *, organization_id: UUID, query: str | None = None
) -> list[dict[str, Any]]:
    statement = (
        select(ProductPack, Product, Brand)
        .join(Product, ProductPack.product_id == Product.id)
        .join(Brand, Product.brand_id == Brand.id)
        .where(
            ProductPack.organization_id == organization_id,
            ProductPack.is_active.is_(True),
            Product.is_active.is_(True),
        )
        .order_by(Brand.name, Product.name, ProductPack.sku_code)
    )
    if query:
        pattern = f"%{query.strip()}%"
        statement = statement.where(
            or_(
                ProductPack.sku_code.ilike(pattern),
                Product.name.ilike(pattern),
                Brand.name.ilike(pattern),
                ProductPack.pack_size_label.ilike(pattern),
            )
        )
    rows = (await session.execute(statement)).all()
    return [
        {
            "id": str(pack.id),
            "sku_code": pack.sku_code,
            "brand": brand.name,
            "product": product.name,
            "category": product.category_name,
            "pack_size": pack.pack_size_label,
            "selling_unit": pack.selling_unit_label,
            "moq_packs": pack.moq_packs,
            "mrp_inr": float(pack.mrp_inr),
            "billing_price_inr": float(pack.distributor_billing_price_inr),
            "price_scope": pack.price_scope,
        }
        for pack, product, brand in rows
    ]


async def resolve_pack(
    session: AsyncSession,
    *,
    organization_id: UUID,
    sku_code: str | None = None,
    product_query: str | None = None,
    pack_size: str | None = None,
) -> ProductPack:
    if sku_code:
        pack = await session.scalar(
            select(ProductPack)
            .where(
                ProductPack.organization_id == organization_id,
                func.lower(ProductPack.sku_code) == sku_code.strip().lower(),
            )
            .options(selectinload(ProductPack.product))
        )
        if pack is None:
            raise APIError(status_code=404, code="sku_not_found", message="SKU not found")
        return pack

    if not product_query:
        raise APIError(
            status_code=400,
            code="product_query_required",
            message="Provide a sku_code or a product_query",
        )

    query_text = normalize_query_text(product_query.strip())
    inferred_pack = PACK_TEXT_RE.search(query_text)
    if pack_size is None and inferred_pack is not None:
        pack_size = inferred_pack.group(0)
    query_without_pack = PACK_TEXT_RE.sub(" ", query_text)
    tokens = [
        token
        for token in re.split(r"[^0-9A-Za-z\u0900-\u097F]+", query_without_pack.lower())
        if len(token) >= 3 and token not in PACK_QUERY_STOPWORDS and not token.isdigit()
    ]

    statement = (
        select(ProductPack)
        .join(Product, ProductPack.product_id == Product.id)
        .join(Brand, Product.brand_id == Brand.id)
        .where(
            ProductPack.organization_id == organization_id,
            ProductPack.is_active.is_(True),
        )
        .options(selectinload(ProductPack.product))
    )
    if tokens:
        for token in tokens:
            token_pattern = f"%{token}%"
            statement = statement.where(
                or_(
                    Product.name.ilike(token_pattern),
                    Brand.name.ilike(token_pattern),
                    ProductPack.sku_code.ilike(token_pattern),
                )
            )
    else:
        pattern = f"%{query_text}%"
        statement = statement.where(
            or_(
                Product.name.ilike(pattern),
                Brand.name.ilike(pattern),
                ProductPack.sku_code.ilike(pattern),
            )
        )
    if pack_size:
        statement = statement.where(ProductPack.pack_size_label.ilike(f"%{pack_size.strip()}%"))
    packs = list((await session.scalars(statement)).all())
    if not packs:
        raise APIError(status_code=404, code="sku_not_found", message="No matching SKU found")
    if len(packs) > 1:
        labels = [
            {
                "sku_code": pack.sku_code,
                "pack_size": pack.pack_size_label,
                "selling_unit": pack.selling_unit_label,
            }
            for pack in packs
        ]
        raise APIError(
            status_code=409,
            code="sku_ambiguous",
            message="More than one SKU matches; ask the retailer to clarify the pack size",
            details={"candidates": labels},
        )
    return packs[0]


def new_order_number() -> str:
    return f"MRO-{datetime.now(UTC):%Y%m%d}-{uuid4().hex[:6].upper()}"


def summary_hash(order: Order) -> str:
    payload = {
        "retailer_id": str(order.retailer_id),
        "distributor_id": str(order.distributor_id),
        "items": sorted(
            [
                {
                    "pack": str(item.product_pack_id),
                    "qty": item.quantity_packs,
                    "price": str(item.unit_price_inr),
                }
                for item in order.items
            ],
            key=lambda item: str(item["pack"]),
        ),
    }
    canonical = json.dumps(payload, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def recalculate(order: Order) -> None:
    subtotal = sum((item.line_total_inr for item in order.items), ZERO)
    order.subtotal_inr = money(subtotal)
    # GST policy is unresolved. The prototype never invents a tax amount.
    order.tax_status = "unresolved"
    order.tax_amount_inr = None
    order.total_inr = money(subtotal)


async def create_draft_order(
    session: AsyncSession,
    *,
    organization_id: UUID,
    retailer_id: UUID,
    user_id: UUID | None,
    call_session_id: UUID | None = None,
    source: str = "voice_browser",
) -> Order:
    retailer = await get_retailer(session, organization_id=organization_id, retailer_id=retailer_id)
    if retailer.distributor_id is None:
        raise APIError(
            status_code=409,
            code="distributor_missing",
            message="Retailer has no distributor assignment; order cannot be created",
        )
    order = Order(
        organization_id=organization_id,
        order_number=new_order_number(),
        retailer_id=retailer.id,
        distributor_id=retailer.distributor_id,
        status="draft",
        currency="INR",
        subtotal_inr=ZERO,
        tax_status="unresolved",
        total_inr=ZERO,
        source=source,
        call_session_id=call_session_id,
        created_by_user_id=user_id,
    )
    session.add(order)
    await session.flush()
    await record_event(
        session,
        organization_id=organization_id,
        actor_user_id=user_id,
        action="order.draft_created",
        entity_type="order",
        entity_id=str(order.id),
        after={"order_number": order.order_number, "retailer_id": str(retailer.id)},
    )
    return order


async def get_order(session: AsyncSession, *, organization_id: UUID, order_id: UUID) -> Order:
    order = await session.scalar(
        select(Order)
        .where(Order.organization_id == organization_id, Order.id == order_id)
        .options(
            selectinload(Order.items),
            selectinload(Order.retailer),
            selectinload(Order.distributor),
        )
    )
    if order is None:
        raise APIError(status_code=404, code="order_not_found", message="Order not found")
    return order


async def order_summary(
    session: AsyncSession, *, organization_id: UUID, order_id: UUID
) -> dict[str, Any]:
    order = await get_order(session, organization_id=organization_id, order_id=order_id)
    rows = list(
        (
            await session.execute(
                select(OrderItem, ProductPack, Product, Brand)
                .join(ProductPack, OrderItem.product_pack_id == ProductPack.id)
                .join(Product, ProductPack.product_id == Product.id)
                .join(Brand, Product.brand_id == Brand.id)
                .where(OrderItem.order_id == order.id)
                .order_by(ProductPack.sku_code)
            )
        ).all()
    )
    items = [
        {
            "pack_id": str(pack.id),
            "sku_code": pack.sku_code,
            "brand": brand.name,
            "product": product.name,
            "pack_size": pack.pack_size_label,
            "selling_unit": pack.selling_unit_label,
            "quantity_packs": item.quantity_packs,
            "unit_price_inr": float(item.unit_price_inr),
            "line_total_inr": float(item.line_total_inr),
        }
        for item, pack, product, brand in rows
    ]
    return {
        "id": str(order.id),
        "order_number": order.order_number,
        "status": order.status,
        "retailer": {
            "id": str(order.retailer.id),
            "code": order.retailer.code,
            "name": order.retailer.name,
        },
        "distributor": {
            "id": str(order.distributor.id),
            "code": order.distributor.code,
            "name": order.distributor.name,
            "name_status": order.distributor.name_status,
        },
        "currency": order.currency,
        "items": items,
        "item_count": len(items),
        "total_packs": sum(item["quantity_packs"] for item in items),
        "subtotal_inr": float(order.subtotal_inr),
        "tax_status": order.tax_status,
        "tax_amount_inr": float(order.tax_amount_inr) if order.tax_amount_inr else None,
        "total_inr": float(order.total_inr),
        "tax_note": "GST policy is unresolved; no tax was calculated or invented.",
        "confirmation_text": order.confirmation_text,
        "summary_hash": order.summary_hash or summary_hash(order),
        "confirmed_at": iso(order.confirmed_at),
        "created_at": iso(order.created_at),
        "updated_at": iso(order.updated_at),
    }


async def available_packs(
    session: AsyncSession,
    *,
    organization_id: UUID,
    distributor_id: UUID,
    product_pack_id: UUID,
) -> tuple[int, InventorySnapshot | None]:
    snapshot = await latest_snapshot(session, organization_id=organization_id)
    if snapshot is None:
        return 0, None
    line = await session.scalar(
        select(DistributorInventory).where(
            DistributorInventory.organization_id == organization_id,
            DistributorInventory.snapshot_id == snapshot.id,
            DistributorInventory.distributor_id == distributor_id,
            DistributorInventory.product_pack_id == product_pack_id,
        )
    )
    return (line.available_packs if line is not None else 0), snapshot


async def set_order_item(
    session: AsyncSession,
    *,
    organization_id: UUID,
    order_id: UUID,
    sku_code: str | None = None,
    product_query: str | None = None,
    pack_size: str | None = None,
    quantity_packs: int = 1,
) -> dict[str, Any]:
    order = await get_order(session, organization_id=organization_id, order_id=order_id)
    if order.status != "draft":
        raise APIError(
            status_code=409,
            code="order_not_editable",
            message="Only draft orders can be edited",
        )
    if quantity_packs < 0:
        raise APIError(
            status_code=400,
            code="quantity_invalid",
            message="quantity_packs must be zero or greater",
        )
    pack = await resolve_pack(
        session,
        organization_id=organization_id,
        sku_code=sku_code,
        product_query=product_query,
        pack_size=pack_size,
    )
    existing = next((item for item in order.items if item.product_pack_id == pack.id), None)
    if quantity_packs == 0:
        if existing is not None:
            await session.delete(existing)
            await session.flush()
            if existing in order.items:
                order.items.remove(existing)
        recalculate(order)
        return await order_summary(session, organization_id=organization_id, order_id=order_id)

    stock, snapshot = await available_packs(
        session,
        organization_id=organization_id,
        distributor_id=order.distributor_id,
        product_pack_id=pack.id,
    )
    if quantity_packs > stock:
        raise APIError(
            status_code=409,
            code="insufficient_stock",
            message="Requested quantity exceeds the mapped distributor snapshot",
            details={
                "sku_code": pack.sku_code,
                "requested_packs": quantity_packs,
                "available_packs": stock,
                "snapshot_date": iso(snapshot.snapshot_date) if snapshot else None,
                "inventory_is_live": False,
            },
        )

    unit_price = money(pack.distributor_billing_price_inr)
    line_total = money(unit_price * quantity_packs)
    if existing is None:
        existing = OrderItem(
            organization_id=organization_id,
            order_id=order.id,
            product_pack_id=pack.id,
            quantity_packs=quantity_packs,
            unit_price_inr=unit_price,
            line_total_inr=line_total,
        )
        session.add(existing)
        order.items.append(existing)
    else:
        existing.quantity_packs = quantity_packs
        existing.unit_price_inr = unit_price
        existing.line_total_inr = line_total
    await session.flush()
    recalculate(order)
    await session.flush()
    return await order_summary(session, organization_id=organization_id, order_id=order_id)


async def remove_order_item(
    session: AsyncSession,
    *,
    organization_id: UUID,
    order_id: UUID,
    pack_id: UUID,
) -> dict[str, Any]:
    order = await get_order(session, organization_id=organization_id, order_id=order_id)
    if order.status != "draft":
        raise APIError(
            status_code=409,
            code="order_not_editable",
            message="Only draft orders can be edited",
        )
    item = next((item for item in order.items if item.product_pack_id == pack_id), None)
    if item is None:
        raise APIError(status_code=404, code="order_item_not_found", message="Order item not found")
    await session.delete(item)
    await session.flush()
    if item in order.items:
        order.items.remove(item)
    recalculate(order)
    return await order_summary(session, organization_id=organization_id, order_id=order_id)


async def confirm_order(
    session: AsyncSession,
    *,
    organization_id: UUID,
    order_id: UUID,
    confirmation_text: str,
    user_id: UUID | None,
    expected_summary_hash: str | None = None,
) -> dict[str, Any]:
    order = await get_order(session, organization_id=organization_id, order_id=order_id)
    if order.status == "confirmed":
        return await order_summary(session, organization_id=organization_id, order_id=order_id)
    if order.status != "draft":
        raise APIError(
            status_code=409,
            code="order_not_confirmable",
            message=f"Order status {order.status!r} cannot be confirmed",
        )
    if not order.items:
        raise APIError(
            status_code=409,
            code="order_empty",
            message="An empty order cannot be confirmed",
        )
    if len(confirmation_text.strip()) < 3:
        raise APIError(
            status_code=400,
            code="confirmation_required",
            message="Explicit retailer confirmation text is required",
        )
    current_hash = summary_hash(order)
    if expected_summary_hash and expected_summary_hash != current_hash:
        raise APIError(
            status_code=409,
            code="order_changed_requires_readback",
            message=(
                "The order changed after it was read back. Read the current order again "
                "and ask the retailer to confirm the new summary."
            ),
            details={
                "expected_summary_hash": expected_summary_hash,
                "current_summary_hash": current_hash,
            },
        )
    recalculate(order)
    order.status = "confirmed"
    order.confirmation_text = confirmation_text.strip()
    order.summary_hash = current_hash
    order.confirmed_at = datetime.now(UTC)
    await record_event(
        session,
        organization_id=organization_id,
        actor_user_id=user_id,
        action="order.confirmed",
        entity_type="order",
        entity_id=str(order.id),
        after={
            "order_number": order.order_number,
            "summary_hash": order.summary_hash,
            "total_inr": str(order.total_inr),
            "tax_status": order.tax_status,
        },
    )
    await enqueue(
        session,
        organization_id=organization_id,
        event_type="order.confirmed",
        aggregate_type="order",
        aggregate_id=str(order.id),
        payload={
            "order_id": str(order.id),
            "order_number": order.order_number,
            "retailer_code": order.retailer.code,
            "retailer_name": order.retailer.name,
            "confirmation_text": order.confirmation_text,
            "summary_hash": order.summary_hash,
            "total_inr": str(order.total_inr),
            "total_packs": sum(item.quantity_packs for item in order.items),
            "tax_status": order.tax_status,
        },
    )
    await session.flush()
    return await order_summary(session, organization_id=organization_id, order_id=order_id)


async def dashboard(session: AsyncSession, *, organization_id: UUID) -> dict[str, Any]:
    retailer_count = await session.scalar(
        select(func.count(Retailer.id)).where(Retailer.organization_id == organization_id)
    )
    suppressed_count = await session.scalar(
        select(func.count(SuppressionEntry.id)).where(
            SuppressionEntry.organization_id == organization_id,
            SuppressionEntry.is_active.is_(True),
        )
    )
    order_count = await session.scalar(
        select(func.count(Order.id)).where(Order.organization_id == organization_id)
    )
    confirmed_count = await session.scalar(
        select(func.count(Order.id)).where(
            Order.organization_id == organization_id, Order.status == "confirmed"
        )
    )
    confirmed_value = await session.scalar(
        select(func.coalesce(func.sum(Order.total_inr), 0)).where(
            Order.organization_id == organization_id, Order.status == "confirmed"
        )
    )
    snapshot = await latest_snapshot(session, organization_id=organization_id)
    recent = list(
        (
            await session.scalars(
                select(Order)
                .where(Order.organization_id == organization_id)
                .order_by(Order.created_at.desc())
                .limit(8)
            )
        ).all()
    )
    return {
        "retailers": retailer_count or 0,
        "suppressed_retailers": suppressed_count or 0,
        "orders": order_count or 0,
        "confirmed_orders": confirmed_count or 0,
        "confirmed_value_inr": float(confirmed_value or 0),
        "inventory_snapshot": (
            {
                "snapshot_date": iso(snapshot.snapshot_date),
                "is_live": False,
                "source_kind": snapshot.source_kind,
            }
            if snapshot
            else None
        ),
        "recent_orders": [
            {
                "id": str(order.id),
                "order_number": order.order_number,
                "status": order.status,
                "total_inr": float(order.total_inr),
                "created_at": iso(order.created_at),
            }
            for order in recent
        ],
    }


async def create_call_session(
    session: AsyncSession,
    *,
    organization_id: UUID,
    retailer_id: UUID,
    user_id: UUID | None,
    max_concurrent_calls: int | None = None,
    channel: str = "browser_voice",
    agent_id: UUID | None = None,
    provider_call_sid: str | None = None,
    direction: str = "inbound",
    consent_id: UUID | None = None,
    test_call: bool = False,
) -> CallSession:
    retailer = await get_retailer(session, organization_id=organization_id, retailer_id=retailer_id)
    suppression = await active_suppression(
        session, organization_id=organization_id, retailer_id=retailer_id
    )
    if suppression is not None:
        raise APIError(
            status_code=409,
            code="retailer_suppressed",
            message="This retailer is on the do-not-call list. Suppression cannot be bypassed.",
            details={"reason": suppression.reason, "source": suppression.source},
        )
    cutoff = datetime.now(UTC) - timedelta(minutes=30)
    # Serialise admission per organisation inside this transaction. The
    # advisory lock makes the capacity count and the insert one atomic step,
    # even with several API workers sharing the database.
    lock_key = int.from_bytes(organization_id.bytes[:8], "big", signed=True)
    await session.execute(select(func.pg_advisory_xact_lock(lock_key)))
    await session.execute(
        update(CallSession)
        .where(
            CallSession.organization_id == organization_id,
            CallSession.status == "active",
            CallSession.started_at <= cutoff,
        )
        .values(status="completed", outcome="abandoned", ended_at=datetime.now(UTC))
    )
    if max_concurrent_calls is not None and max_concurrent_calls > 0:
        active_count = await session.scalar(
            select(func.count(CallSession.id)).where(
                CallSession.organization_id == organization_id,
                CallSession.status == "active",
                CallSession.started_at > cutoff,
            )
        )
        if (active_count or 0) >= max_concurrent_calls:
            raise APIError(
                status_code=429,
                code="call_capacity_reached",
                message="All concurrent call slots are in use. Try again shortly.",
                details={"limit": max_concurrent_calls},
            )
    agent: Agent | None = None
    if agent_id is not None:
        agent = await session.scalar(
            select(Agent).where(
                Agent.organization_id == organization_id,
                Agent.id == agent_id,
                Agent.status == "active",
            )
        )
        if agent is None:
            raise APIError(
                status_code=409,
                code="agent_not_available",
                message="The assigned agent is not active.",
            )
        agent_active = await session.scalar(
            select(func.count(CallSession.id)).where(
                CallSession.organization_id == organization_id,
                CallSession.agent_id == agent.id,
                CallSession.status == "active",
                CallSession.started_at > cutoff,
            )
        )
        if (agent_active or 0) >= agent.max_concurrent_calls:
            raise APIError(
                status_code=429,
                code="agent_capacity_reached",
                message="The assigned agent is at capacity.",
                details={"agent": agent.code, "limit": agent.max_concurrent_calls},
            )
    active = await session.scalar(
        select(CallSession.id)
        .where(
            CallSession.organization_id == organization_id,
            CallSession.retailer_id == retailer.id,
            CallSession.status == "active",
            CallSession.started_at > cutoff,
        )
        .limit(1)
    )
    if active is not None:
        raise APIError(
            status_code=409,
            code="call_in_progress",
            message="A call with this retailer is already active.",
            details={"session_id": str(active)},
        )
    call_session = CallSession(
        organization_id=organization_id,
        retailer_id=retailer.id,
        status="active",
        channel=channel,
        language_code=retailer.language_code or "en-IN",
        started_at=datetime.now(UTC),
        transcript=[],
        metrics={},
        created_by_user_id=user_id,
        agent_id=agent.id if agent else None,
        provider_call_sid=provider_call_sid,
        direction=direction,
        consent_id=consent_id,
        test_call=test_call,
    )
    session.add(call_session)
    await session.flush()
    if agent is not None:
        agent.last_assigned_at = datetime.now(UTC)
    await record_event(
        session,
        organization_id=organization_id,
        actor_user_id=user_id,
        action="call.session_started",
        entity_type="call_session",
        entity_id=str(call_session.id),
        after={
            "retailer_id": str(retailer.id),
            "channel": channel,
            "language_code": call_session.language_code,
        },
    )
    return call_session


async def get_call_session(
    session: AsyncSession, *, organization_id: UUID, session_id: UUID
) -> CallSession:
    call_session = await session.scalar(
        select(CallSession).where(
            CallSession.organization_id == organization_id, CallSession.id == session_id
        )
    )
    if call_session is None:
        raise APIError(status_code=404, code="call_session_not_found", message="Session not found")
    return call_session


async def finish_call_session(
    session: AsyncSession,
    *,
    organization_id: UUID,
    session_id: UUID,
    outcome: str,
    transcript: list[dict[str, object]],
    metrics: dict[str, object],
) -> CallSession:
    call_session = await get_call_session(
        session, organization_id=organization_id, session_id=session_id
    )
    call_session.status = "completed"
    call_session.outcome = outcome
    call_session.transcript = transcript
    call_session.metrics = metrics
    call_session.ended_at = datetime.now(UTC)
    await session.execute(
        update(CampaignMember)
        .where(CampaignMember.call_session_id == session_id)
        .values(status="called", outcome=outcome)
    )
    await session.execute(
        update(Callback)
        .where(
            Callback.call_session_id == session_id,
            Callback.status.in_(("in_progress", "due", "open")),
        )
        .values(status="completed", completed_at=datetime.now(UTC))
    )
    await session.flush()
    return call_session


async def find_call_session_by_provider_sid(
    session: AsyncSession, *, provider_call_sid: str
) -> CallSession | None:
    if not provider_call_sid:
        return None
    return await session.scalar(
        select(CallSession)
        .where(CallSession.provider_call_sid == provider_call_sid)
        .order_by(CallSession.started_at.desc())
        .limit(1)
    )


async def close_call_session_from_provider(
    session: AsyncSession,
    *,
    provider_call_sid: str,
    provider_status: str,
) -> CallSession | None:
    """Close an active call when the carrier reports a terminal status.

    The media stream normally finishes the session, but a call can fail before
    the stream opens (busy, no answer, canceled). This keeps the operator view
    honest instead of leaving a stale active call.
    """

    call_session = await find_call_session_by_provider_sid(
        session, provider_call_sid=provider_call_sid
    )
    if call_session is None:
        return None
    if call_session.status != "active":
        return call_session
    call_session.status = "completed"
    call_session.outcome = provider_status
    call_session.ended_at = datetime.now(UTC)
    await session.flush()
    await record_event(
        session,
        organization_id=call_session.organization_id,
        actor_user_id=None,
        action="call.session_closed_by_provider",
        entity_type="call_session",
        entity_id=str(call_session.id),
        after={"provider_status": provider_status},
    )
    return call_session


def parse_callback_due(requested_for: str | None, *, now: datetime | None = None) -> datetime:
    """Best-effort parsing of a spoken callback time into UTC.

    Supported forms: "in 2 minutes", "2 minutes", "5pm", "17:00",
    "after 5 pm", "tomorrow 10 am", and ISO timestamps. Anything else gets a
    five-minute default so the request is not lost.
    """

    current = now or datetime.now(UTC)
    if not requested_for or not requested_for.strip():
        return current + timedelta(minutes=5)
    text = requested_for.strip().lower()

    try:
        parsed = datetime.fromisoformat(text)
        if parsed.tzinfo is None:
            parsed = parsed.replace(tzinfo=UTC)
        return parsed.astimezone(UTC)
    except ValueError:
        pass

    minutes = re.search(r"(?:in\s+|after\s+)?(\d{1,3})\s*(minute|min|hour|hr)", text)
    if minutes:
        amount = int(minutes.group(1))
        if minutes.group(2).startswith("h"):
            amount *= 60
        return current + timedelta(minutes=amount)

    day_offset = 1 if "tomorrow" in text else 0

    clock = re.search(r"\b(\d{1,2})(?::(\d{2}))?\s*(am|pm)?\b", text)
    if clock:
        hour = int(clock.group(1))
        minute = int(clock.group(2) or 0)
        suffix = clock.group(3)
        if suffix == "pm" and hour < 12:
            hour += 12
        if suffix == "am" and hour == 12:
            hour = 0
        local_now = current.astimezone(CALLBACK_TIMEZONE)
        local_target = (local_now + timedelta(days=day_offset)).replace(
            hour=hour, minute=minute, second=0, microsecond=0
        )
        if local_target <= local_now:
            local_target += timedelta(days=1)
        return local_target.astimezone(UTC)

    return current + timedelta(minutes=5)


async def record_callback(
    session: AsyncSession,
    *,
    organization_id: UUID,
    retailer_id: UUID,
    call_session_id: UUID | None,
    reason: str,
    requested_for: str | None,
    user_id: UUID | None,
    priority: int = 0,
) -> Callback:
    retailer = await get_retailer(session, organization_id=organization_id, retailer_id=retailer_id)
    if (
        await active_suppression(session, organization_id=organization_id, retailer_id=retailer_id)
        is not None
    ):
        raise APIError(
            status_code=409,
            code="retailer_suppressed",
            message="A callback cannot be scheduled for a do-not-call retailer.",
        )
    callback = Callback(
        organization_id=organization_id,
        retailer_id=retailer_id,
        call_session_id=call_session_id,
        reason=reason,
        requested_for=requested_for,
        status="open",
        due_at=parse_callback_due(requested_for),
        priority=priority,
    )
    session.add(callback)
    await session.flush()
    await record_event(
        session,
        organization_id=organization_id,
        actor_user_id=user_id,
        action="callback.created",
        entity_type="callback",
        entity_id=str(callback.id),
        after={"retailer_id": str(retailer_id), "reason": reason},
    )
    await enqueue(
        session,
        organization_id=organization_id,
        event_type="callback.created",
        aggregate_type="callback",
        aggregate_id=str(callback.id),
        payload={
            "callback_id": str(callback.id),
            "retailer_id": str(retailer_id),
            "retailer_code": retailer.code,
            "retailer_name": retailer.name,
            "reason": reason,
            "requested_for": requested_for,
            "due_at": iso(callback.due_at),
        },
    )
    return callback


async def record_complaint(
    session: AsyncSession,
    *,
    organization_id: UUID,
    retailer_id: UUID,
    call_session_id: UUID | None,
    summary: str,
    user_id: UUID | None,
) -> Complaint:
    retailer = await get_retailer(session, organization_id=organization_id, retailer_id=retailer_id)
    complaint = Complaint(
        organization_id=organization_id,
        retailer_id=retailer_id,
        call_session_id=call_session_id,
        summary=summary,
        status="open",
    )
    session.add(complaint)
    await session.flush()
    await record_event(
        session,
        organization_id=organization_id,
        actor_user_id=user_id,
        action="complaint.created",
        entity_type="complaint",
        entity_id=str(complaint.id),
        after={"retailer_id": str(retailer_id), "summary": summary},
    )
    await enqueue(
        session,
        organization_id=organization_id,
        event_type="complaint.created",
        aggregate_type="complaint",
        aggregate_id=str(complaint.id),
        payload={
            "complaint_id": str(complaint.id),
            "retailer_id": str(retailer_id),
            "retailer_code": retailer.code,
            "retailer_name": retailer.name,
            "summary": summary,
        },
    )
    return complaint


async def add_suppression(
    session: AsyncSession,
    *,
    organization_id: UUID,
    retailer_id: UUID,
    reason: str,
    source: str,
    user_id: UUID | None,
) -> SuppressionEntry:
    retailer = await get_retailer(session, organization_id=organization_id, retailer_id=retailer_id)
    existing = await active_suppression(
        session, organization_id=organization_id, retailer_id=retailer_id
    )
    if existing is not None:
        return existing
    entry = SuppressionEntry(
        organization_id=organization_id,
        scope="retailer",
        retailer_id=retailer_id,
        reason=reason,
        source=source,
        is_active=True,
    )
    session.add(entry)
    await session.flush()
    await record_event(
        session,
        organization_id=organization_id,
        actor_user_id=user_id,
        action="suppression.created",
        entity_type="suppression_entry",
        entity_id=str(entry.id),
        after={"retailer_id": str(retailer_id), "reason": reason, "source": source},
    )
    await enqueue(
        session,
        organization_id=organization_id,
        event_type="suppression.created",
        aggregate_type="suppression_entry",
        aggregate_id=str(entry.id),
        payload={
            "suppression_id": str(entry.id),
            "retailer_id": str(retailer_id),
            "retailer_code": retailer.code,
            "retailer_name": retailer.name,
            "reason": reason,
            "source": source,
        },
    )

    # A do-not-call request must cancel work that is already queued. Do not
    # touch an in-progress call here; that call closes through its own runner.
    now = datetime.now(UTC)
    canceled = list(
        (
            await session.execute(
                select(Callback)
                .where(
                    Callback.organization_id == organization_id,
                    Callback.retailer_id == retailer_id,
                    Callback.status.in_(("open", "due")),
                )
                .with_for_update()
            )
        ).scalars()
    )
    for callback in canceled:
        callback.status = "canceled"
        callback.completed_at = now
        await record_event(
            session,
            organization_id=organization_id,
            actor_user_id=user_id,
            action="callback.canceled_by_suppression",
            entity_type="callback",
            entity_id=str(callback.id),
            after={"reason": reason, "source": source},
        )
        await enqueue(
            session,
            organization_id=organization_id,
            event_type="callback.canceled",
            aggregate_type="callback",
            aggregate_id=str(callback.id),
            payload={
                "callback_id": str(callback.id),
                "retailer_id": str(retailer_id),
                "retailer_code": retailer.code,
                "retailer_name": retailer.name,
                "reason": reason,
            },
        )
    await session.execute(
        update(CampaignMember)
        .where(
            CampaignMember.organization_id == organization_id,
            CampaignMember.retailer_id == retailer_id,
            CampaignMember.status == "queued",
        )
        .values(status="skipped", outcome="dnc")
    )
    return entry


async def remove_suppression(
    session: AsyncSession,
    *,
    organization_id: UUID,
    retailer_id: UUID,
    reason: str,
    user_id: UUID | None,
) -> SuppressionEntry:
    """Authorised DNC removal.

    This is the only path that deactivates a suppression. Import never calls it,
    and ordinary campaign execution has no access to it.
    """

    entry = await active_suppression(
        session, organization_id=organization_id, retailer_id=retailer_id
    )
    if entry is None:
        raise APIError(
            status_code=404,
            code="suppression_not_found",
            message="No active suppression exists for this retailer",
        )
    retailer = await get_retailer(session, organization_id=organization_id, retailer_id=retailer_id)
    if len(reason.strip()) < 5:
        raise APIError(
            status_code=400,
            code="removal_reason_required",
            message="A substantive removal reason is required",
        )
    before = {
        "retailer_id": str(entry.retailer_id),
        "reason": entry.reason,
        "source": entry.source,
        "is_active": entry.is_active,
    }
    entry.is_active = False
    entry.removed_at = datetime.now(UTC)
    entry.removed_by_user_id = user_id
    entry.removal_reason = reason.strip()
    await session.flush()
    await record_event(
        session,
        organization_id=organization_id,
        actor_user_id=user_id,
        action="suppression.removed",
        entity_type="suppression_entry",
        entity_id=str(entry.id),
        before=before,
        after={
            "is_active": False,
            "removal_reason": entry.removal_reason,
            "removed_by_user_id": str(user_id) if user_id else None,
        },
    )
    await enqueue(
        session,
        organization_id=organization_id,
        event_type="suppression.removed",
        aggregate_type="suppression_entry",
        aggregate_id=str(entry.id),
        payload={
            "suppression_id": str(entry.id),
            "retailer_id": str(retailer_id),
            "retailer_code": retailer.code,
            "retailer_name": retailer.name,
            "removal_reason": entry.removal_reason,
            "removed_by_user_id": str(user_id) if user_id else None,
        },
    )
    return entry


async def list_orders(
    session: AsyncSession,
    *,
    organization_id: UUID,
    limit: int = 50,
) -> list[dict[str, Any]]:
    rows = list(
        (
            await session.execute(
                select(Order, Retailer)
                .join(Retailer, Order.retailer_id == Retailer.id)
                .where(Order.organization_id == organization_id)
                .order_by(Order.created_at.desc())
                .limit(limit)
            )
        ).all()
    )
    return [
        {
            "id": str(order.id),
            "order_number": order.order_number,
            "retailer_code": retailer.code,
            "retailer_name": retailer.name,
            "status": order.status,
            "total_inr": float(order.total_inr),
            "tax_status": order.tax_status,
            "created_at": iso(order.created_at),
        }
        for order, retailer in rows
    ]


async def least_loaded_agent(session: AsyncSession, *, organization_id: UUID) -> Agent | None:
    cutoff = datetime.now(UTC) - timedelta(minutes=30)
    agents = list(
        (
            await session.scalars(
                select(Agent).where(
                    Agent.organization_id == organization_id,
                    Agent.status == "active",
                )
            )
        ).all()
    )
    candidates: list[tuple[int, datetime | None, str, Agent]] = []
    for agent in agents:
        active = await session.scalar(
            select(func.count(CallSession.id)).where(
                CallSession.organization_id == organization_id,
                CallSession.agent_id == agent.id,
                CallSession.status == "active",
                CallSession.started_at > cutoff,
            )
        )
        if (active or 0) >= agent.max_concurrent_calls:
            continue
        candidates.append((int(active or 0), agent.last_assigned_at, agent.code, agent))
    if not candidates:
        return None
    candidates.sort(key=lambda row: (row[0], row[1] or datetime.min.replace(tzinfo=UTC), row[2]))
    return candidates[0][3]


async def claim_callback(
    session: AsyncSession,
    *,
    organization_id: UUID,
    callback_id: UUID,
    user_id: UUID | None,
) -> dict[str, Any]:
    callback = await session.scalar(
        select(Callback)
        .where(Callback.organization_id == organization_id, Callback.id == callback_id)
        .with_for_update()
    )
    if callback is None:
        raise APIError(status_code=404, code="callback_not_found", message="Callback not found")
    if callback.status not in {"open", "due"}:
        raise APIError(
            status_code=409,
            code="callback_not_claimable",
            message=f"Callback status {callback.status!r} cannot be claimed",
        )
    if (
        await active_suppression(
            session,
            organization_id=organization_id,
            retailer_id=callback.retailer_id,
        )
        is not None
    ):
        raise APIError(
            status_code=409,
            code="retailer_suppressed",
            message="This retailer is on the do-not-call list; the callback cannot be claimed.",
        )
    agent = await least_loaded_agent(session, organization_id=organization_id)
    callback.status = "in_progress"
    callback.attempts += 1
    callback.last_attempt_at = datetime.now(UTC)
    if agent is not None:
        callback.assigned_agent_id = agent.id
        agent.last_assigned_at = datetime.now(UTC)
    await session.flush()
    await record_event(
        session,
        organization_id=organization_id,
        actor_user_id=user_id,
        action="callback.claimed",
        entity_type="callback",
        entity_id=str(callback.id),
        after={
            "agent_id": str(agent.id) if agent else None,
            "attempts": callback.attempts,
        },
    )
    retailer = await get_retailer(
        session, organization_id=organization_id, retailer_id=callback.retailer_id
    )
    return {
        "id": str(callback.id),
        "status": callback.status,
        "retailer_id": str(retailer.id),
        "retailer_code": retailer.code,
        "retailer_name": retailer.name,
        "due_at": iso(callback.due_at),
        "assigned_agent_id": str(agent.id) if agent else None,
    }


async def attach_callback_to_call(
    session: AsyncSession,
    *,
    organization_id: UUID,
    callback_id: UUID,
    call_session_id: UUID,
    retailer_id: UUID,
) -> Callback:
    callback = await session.scalar(
        select(Callback)
        .where(Callback.organization_id == organization_id, Callback.id == callback_id)
        .with_for_update()
    )
    if callback is None:
        raise APIError(status_code=404, code="callback_not_found", message="Callback not found")
    if callback.retailer_id != retailer_id:
        raise APIError(
            status_code=409,
            code="callback_retailer_mismatch",
            message="This callback belongs to a different retailer.",
        )
    if callback.status not in {"open", "due", "in_progress"}:
        raise APIError(
            status_code=409,
            code="callback_not_callable",
            message=f"Callback status {callback.status!r} cannot be called",
        )
    if (
        await active_suppression(session, organization_id=organization_id, retailer_id=retailer_id)
        is not None
    ):
        raise APIError(
            status_code=409,
            code="retailer_suppressed",
            message="This retailer is on the do-not-call list; the callback cannot be started.",
        )
    callback.status = "in_progress"
    callback.call_session_id = call_session_id
    callback.attempts += 1
    callback.last_attempt_at = datetime.now(UTC)
    await session.flush()
    return callback


async def complete_callback(
    session: AsyncSession,
    *,
    organization_id: UUID,
    callback_id: UUID,
    user_id: UUID | None,
) -> dict[str, Any]:
    callback = await session.scalar(
        select(Callback).where(
            Callback.organization_id == organization_id, Callback.id == callback_id
        )
    )
    if callback is None:
        raise APIError(status_code=404, code="callback_not_found", message="Callback not found")
    callback.status = "completed"
    callback.completed_at = datetime.now(UTC)
    await session.flush()
    await record_event(
        session,
        organization_id=organization_id,
        actor_user_id=user_id,
        action="callback.completed",
        entity_type="callback",
        entity_id=str(callback.id),
    )
    return {"id": str(callback.id), "status": callback.status}


async def reschedule_callback(
    session: AsyncSession,
    *,
    organization_id: UUID,
    callback_id: UUID,
    requested_for: str,
    user_id: UUID | None,
) -> dict[str, Any]:
    callback = await session.scalar(
        select(Callback)
        .where(Callback.organization_id == organization_id, Callback.id == callback_id)
        .with_for_update()
    )
    if callback is None:
        raise APIError(status_code=404, code="callback_not_found", message="Callback not found")
    if callback.status == "completed":
        raise APIError(
            status_code=409,
            code="callback_completed",
            message="A completed callback cannot be rescheduled.",
        )
    callback.status = "open"
    callback.due_at = parse_callback_due(requested_for)
    callback.requested_for = requested_for
    callback.call_session_id = None
    callback.completed_at = None
    callback.assigned_agent_id = None
    await session.flush()
    await record_event(
        session,
        organization_id=organization_id,
        actor_user_id=user_id,
        action="callback.rescheduled",
        entity_type="callback",
        entity_id=str(callback.id),
        after={"requested_for": requested_for, "due_at": iso(callback.due_at)},
    )
    retailer = await get_retailer(
        session, organization_id=organization_id, retailer_id=callback.retailer_id
    )
    await enqueue(
        session,
        organization_id=organization_id,
        event_type="callback.rescheduled",
        aggregate_type="callback",
        aggregate_id=str(callback.id),
        payload={
            "callback_id": str(callback.id),
            "retailer_id": str(retailer.id),
            "retailer_code": retailer.code,
            "retailer_name": retailer.name,
            "requested_for": requested_for,
            "due_at": iso(callback.due_at),
        },
    )
    return {
        "id": str(callback.id),
        "status": callback.status,
        "requested_for": callback.requested_for,
        "due_at": iso(callback.due_at),
    }


async def list_callback_attempts(
    session: AsyncSession,
    *,
    organization_id: UUID,
    callback_id: UUID,
) -> list[dict[str, Any]]:
    callback = await session.scalar(
        select(Callback.id).where(
            Callback.organization_id == organization_id,
            Callback.id == callback_id,
        )
    )
    if callback is None:
        raise APIError(status_code=404, code="callback_not_found", message="Callback not found")
    attempts = list(
        (
            await session.scalars(
                select(OutboundAttempt)
                .where(
                    OutboundAttempt.organization_id == organization_id,
                    OutboundAttempt.callback_id == callback_id,
                )
                .order_by(OutboundAttempt.created_at.desc())
            )
        ).all()
    )
    return [
        {
            "id": str(attempt.id),
            "call_session_id": str(attempt.call_session_id) if attempt.call_session_id else None,
            "status": attempt.status,
            "attempt_number": attempt.attempt_number,
            "provider_call_sid": attempt.provider_call_sid,
            "error_code": attempt.error_code,
            "error_message": attempt.error_message,
            "created_at": iso(attempt.created_at),
        }
        for attempt in attempts
    ]


async def mark_due_callbacks(session: AsyncSession, *, organization_id: UUID | None = None) -> int:
    now = datetime.now(UTC)
    statement = (
        select(Callback, Retailer)
        .join(Retailer, Callback.retailer_id == Retailer.id)
        .where(
            Callback.status == "open",
            Callback.due_at.is_not(None),
            Callback.due_at <= now,
        )
        .order_by(Callback.due_at)
        .with_for_update(skip_locked=True, of=Callback)
    )
    if organization_id is not None:
        statement = statement.where(Callback.organization_id == organization_id)
    rows = list((await session.execute(statement)).all())
    for callback, retailer in rows:
        callback.status = "due"
        await enqueue(
            session,
            organization_id=callback.organization_id,
            event_type="callback.due",
            aggregate_type="callback",
            aggregate_id=str(callback.id),
            payload={
                "callback_id": str(callback.id),
                "retailer_id": str(retailer.id),
                "retailer_code": retailer.code,
                "retailer_name": retailer.name,
                "reason": callback.reason,
                "due_at": iso(callback.due_at),
            },
        )
    await session.flush()
    return len(rows)


async def list_callbacks(
    session: AsyncSession,
    *,
    organization_id: UUID,
    status_filter: str | None = None,
    limit: int = 100,
) -> list[dict[str, Any]]:
    statement = (
        select(Callback, Retailer)
        .join(Retailer, Callback.retailer_id == Retailer.id)
        .where(Callback.organization_id == organization_id)
        .order_by(Callback.created_at.desc())
        .limit(limit)
    )
    if status_filter:
        statement = statement.where(Callback.status == status_filter)
    rows = list((await session.execute(statement)).all())
    now = datetime.now(UTC)
    return [
        {
            "id": str(callback.id),
            "retailer_id": str(retailer.id),
            "retailer_code": retailer.code,
            "retailer_name": retailer.name,
            "reason": callback.reason,
            "requested_for": callback.requested_for,
            "due_at": iso(callback.due_at),
            "is_due": bool(
                callback.status in {"open", "due"}
                and callback.due_at is not None
                and callback.due_at <= now
            ),
            "priority": callback.priority,
            "attempts": callback.attempts,
            "assigned_agent_id": str(callback.assigned_agent_id)
            if callback.assigned_agent_id
            else None,
            "status": callback.status,
            "call_session_id": str(callback.call_session_id) if callback.call_session_id else None,
            "created_at": iso(callback.created_at),
        }
        for callback, retailer in rows
    ]


CAMPAIGN_STATUSES = {"draft", "running", "paused", "completed"}


def _campaign_counts(members: list[CampaignMember]) -> dict[str, int]:
    counts = {"total": len(members), "queued": 0, "calling": 0, "called": 0, "skipped": 0}
    for member in members:
        if member.status in counts:
            counts[member.status] += 1
    return counts


def _campaign_member_payload(member: CampaignMember) -> dict[str, Any]:
    retailer = member.retailer
    return {
        "id": str(member.id),
        "retailer_id": str(member.retailer_id),
        "retailer_code": retailer.code,
        "retailer_name": retailer.name,
        "city": retailer.city,
        "state": retailer.state,
        "language_code": retailer.language_code,
        "language_label": retailer.language_label,
        "position": member.position,
        "status": member.status,
        "outcome": member.outcome,
        "call_session_id": str(member.call_session_id) if member.call_session_id else None,
        "called_at": iso(member.called_at),
    }


async def campaign_detail(
    session: AsyncSession, *, organization_id: UUID, campaign_id: UUID
) -> dict[str, Any]:
    campaign = await session.scalar(
        select(Campaign)
        .where(Campaign.organization_id == organization_id, Campaign.id == campaign_id)
        .options(selectinload(Campaign.members).selectinload(CampaignMember.retailer))
    )
    if campaign is None:
        raise APIError(status_code=404, code="campaign_not_found", message="Campaign not found")
    members = sorted(campaign.members, key=lambda member: member.position)
    return {
        "id": str(campaign.id),
        "name": campaign.name,
        "status": campaign.status,
        "channel": campaign.channel,
        "notes": campaign.notes,
        "created_at": iso(campaign.created_at),
        "started_at": iso(campaign.started_at),
        "completed_at": iso(campaign.completed_at),
        "counts": _campaign_counts(members),
        "members": [_campaign_member_payload(member) for member in members],
    }


async def create_campaign(
    session: AsyncSession,
    *,
    organization_id: UUID,
    name: str,
    retailer_ids: list[UUID] | None,
    user_id: UUID | None,
    notes: str | None = None,
) -> dict[str, Any]:
    cleaned_name = name.strip()
    if len(cleaned_name) < 2:
        raise APIError(
            status_code=422,
            code="campaign_name_required",
            message="Campaign name is required",
        )

    if retailer_ids:
        unique_ids = list(dict.fromkeys(retailer_ids))
        rows = list(
            (
                await session.scalars(
                    select(Retailer).where(
                        Retailer.organization_id == organization_id,
                        Retailer.id.in_(unique_ids),
                        Retailer.is_active.is_(True),
                    )
                )
            ).all()
        )
        by_id = {retailer.id: retailer for retailer in rows}
        ordered = [by_id[retailer_id] for retailer_id in unique_ids if retailer_id in by_id]
    else:
        ordered = list(
            (
                await session.scalars(
                    select(Retailer)
                    .where(
                        Retailer.organization_id == organization_id,
                        Retailer.is_active.is_(True),
                    )
                    .order_by(Retailer.code)
                )
            ).all()
        )

    suppressed_ids = await active_suppression_ids(
        session,
        organization_id=organization_id,
        retailer_ids=[retailer.id for retailer in ordered],
    )
    included = [retailer for retailer in ordered if retailer.id not in suppressed_ids]
    if not included:
        raise APIError(
            status_code=409,
            code="no_callable_retailers",
            message="No callable retailers were selected; DNC records are excluded.",
        )

    campaign = Campaign(
        organization_id=organization_id,
        name=cleaned_name,
        status="draft",
        channel="browser_voice",
        notes=notes,
        created_by_user_id=user_id,
    )
    session.add(campaign)
    await session.flush()
    for position, retailer in enumerate(included, start=1):
        session.add(
            CampaignMember(
                organization_id=organization_id,
                campaign_id=campaign.id,
                retailer_id=retailer.id,
                position=position,
                status="queued",
            )
        )
    await session.flush()
    await record_event(
        session,
        organization_id=organization_id,
        actor_user_id=user_id,
        action="campaign.created",
        entity_type="campaign",
        entity_id=str(campaign.id),
        after={
            "name": campaign.name,
            "members": len(included),
            "excluded_suppressed": len(ordered) - len(included),
        },
    )
    return await campaign_detail(session, organization_id=organization_id, campaign_id=campaign.id)


async def list_campaigns(
    session: AsyncSession, *, organization_id: UUID, limit: int = 50
) -> list[dict[str, Any]]:
    campaigns = list(
        (
            await session.scalars(
                select(Campaign)
                .where(Campaign.organization_id == organization_id)
                .options(selectinload(Campaign.members))
                .order_by(Campaign.created_at.desc())
                .limit(limit)
            )
        ).all()
    )
    return [
        {
            "id": str(campaign.id),
            "name": campaign.name,
            "status": campaign.status,
            "channel": campaign.channel,
            "created_at": iso(campaign.created_at),
            "started_at": iso(campaign.started_at),
            "completed_at": iso(campaign.completed_at),
            "counts": _campaign_counts(campaign.members),
        }
        for campaign in campaigns
    ]


async def set_campaign_status(
    session: AsyncSession,
    *,
    organization_id: UUID,
    campaign_id: UUID,
    status: str,
    user_id: UUID | None,
) -> dict[str, Any]:
    if status not in CAMPAIGN_STATUSES:
        raise APIError(
            status_code=422,
            code="invalid_campaign_status",
            message="Status must be draft, running, paused or completed",
        )
    campaign = await session.scalar(
        select(Campaign).where(
            Campaign.organization_id == organization_id, Campaign.id == campaign_id
        )
    )
    if campaign is None:
        raise APIError(status_code=404, code="campaign_not_found", message="Campaign not found")
    if campaign.status == "completed" and status != "completed":
        raise APIError(
            status_code=409,
            code="campaign_completed",
            message="A completed campaign cannot be reopened",
        )
    before = campaign.status
    campaign.status = status
    if status == "running" and campaign.started_at is None:
        campaign.started_at = datetime.now(UTC)
    if status == "completed":
        campaign.completed_at = datetime.now(UTC)
    await session.flush()
    await record_event(
        session,
        organization_id=organization_id,
        actor_user_id=user_id,
        action="campaign.status_changed",
        entity_type="campaign",
        entity_id=str(campaign.id),
        before={"status": before},
        after={"status": status},
    )
    return await campaign_detail(session, organization_id=organization_id, campaign_id=campaign.id)


async def next_campaign_member(
    session: AsyncSession, *, organization_id: UUID, campaign_id: UUID
) -> dict[str, Any]:
    campaign = await session.scalar(
        select(Campaign)
        .where(Campaign.organization_id == organization_id, Campaign.id == campaign_id)
        .options(selectinload(Campaign.members).selectinload(CampaignMember.retailer))
    )
    if campaign is None:
        raise APIError(status_code=404, code="campaign_not_found", message="Campaign not found")
    if campaign.status != "running":
        raise APIError(
            status_code=409,
            code="campaign_not_running",
            message="Start the campaign before requesting the next call.",
        )
    queued = sorted(
        (member for member in campaign.members if member.status == "queued"),
        key=lambda member: member.position,
    )
    for member in queued:
        suppression = await active_suppression(
            session,
            organization_id=organization_id,
            retailer_id=member.retailer_id,
        )
        if suppression is not None:
            member.status = "skipped"
            member.outcome = "suppressed"
            continue
        return {
            "campaign_id": str(campaign.id),
            "campaign_name": campaign.name,
            "campaign_status": campaign.status,
            "member": _campaign_member_payload(member),
        }
    campaign.status = "completed"
    campaign.completed_at = datetime.now(UTC)
    await session.flush()
    return {
        "campaign_id": str(campaign.id),
        "campaign_name": campaign.name,
        "campaign_status": campaign.status,
        "member": None,
    }


async def mark_campaign_member_calling(
    session: AsyncSession,
    *,
    organization_id: UUID,
    campaign_id: UUID,
    member_id: UUID,
    call_session_id: UUID,
    retailer_id: UUID | None = None,
) -> CampaignMember:
    member = await session.scalar(
        select(CampaignMember)
        .join(Campaign, CampaignMember.campaign_id == Campaign.id)
        .where(
            CampaignMember.organization_id == organization_id,
            CampaignMember.id == member_id,
            CampaignMember.campaign_id == campaign_id,
            Campaign.status == "running",
        )
        .with_for_update()
    )
    if member is None:
        raise APIError(
            status_code=409,
            code="campaign_member_not_callable",
            message="Campaign member is missing, already called, or the campaign is not running.",
        )
    if retailer_id is not None and member.retailer_id != retailer_id:
        raise APIError(
            status_code=409,
            code="campaign_member_mismatch",
            message="The selected campaign member belongs to a different retailer.",
        )
    if member.status == "calling" and member.call_session_id == call_session_id:
        return member
    if member.status != "queued":
        raise APIError(
            status_code=409,
            code="campaign_member_not_callable",
            message="Campaign member is not queued.",
        )
    member.status = "calling"
    member.call_session_id = call_session_id
    member.called_at = datetime.now(UTC)
    await session.flush()
    return member


TELEPHONY_PROVIDERS = {"twilio", "plivo", "exotel"}


def agent_summary(agent: Agent, active_calls: int = 0) -> dict[str, Any]:
    return {
        "id": str(agent.id),
        "code": agent.code,
        "name": agent.name,
        "language_codes": agent.language_codes,
        "max_concurrent_calls": agent.max_concurrent_calls,
        "active_calls": active_calls,
        "status": agent.status,
        "last_assigned_at": iso(agent.last_assigned_at),
    }


async def list_agents(session: AsyncSession, *, organization_id: UUID) -> list[dict[str, Any]]:
    agents = list(
        (
            await session.scalars(
                select(Agent).where(Agent.organization_id == organization_id).order_by(Agent.code)
            )
        ).all()
    )
    cutoff = datetime.now(UTC) - timedelta(minutes=30)
    result = []
    for agent in agents:
        active = await session.scalar(
            select(func.count(CallSession.id)).where(
                CallSession.organization_id == organization_id,
                CallSession.agent_id == agent.id,
                CallSession.status == "active",
                CallSession.started_at > cutoff,
            )
        )
        result.append(agent_summary(agent, int(active or 0)))
    return result


async def create_agent(
    session: AsyncSession,
    *,
    organization_id: UUID,
    code: str,
    name: str,
    language_codes: str,
    max_concurrent_calls: int,
    user_id: UUID | None,
) -> dict[str, Any]:
    exists = await session.scalar(
        select(Agent.id).where(
            Agent.organization_id == organization_id, Agent.code == code.strip().upper()
        )
    )
    if exists is not None:
        raise APIError(
            status_code=409,
            code="agent_code_exists",
            message="An agent with this code already exists.",
        )
    agent = Agent(
        organization_id=organization_id,
        code=code.strip().upper(),
        name=name.strip(),
        language_codes=language_codes.strip() or "hi-IN,en-IN",
        max_concurrent_calls=max(1, max_concurrent_calls),
        status="active",
    )
    session.add(agent)
    await session.flush()
    await record_event(
        session,
        organization_id=organization_id,
        actor_user_id=user_id,
        action="agent.created",
        entity_type="agent",
        entity_id=str(agent.id),
        after=agent_summary(agent),
    )
    return agent_summary(agent)


async def update_agent(
    session: AsyncSession,
    *,
    organization_id: UUID,
    agent_id: UUID,
    changes: dict[str, Any],
    user_id: UUID | None,
) -> dict[str, Any]:
    agent = await session.scalar(
        select(Agent).where(Agent.organization_id == organization_id, Agent.id == agent_id)
    )
    if agent is None:
        raise APIError(status_code=404, code="agent_not_found", message="Agent not found")
    before = agent_summary(agent)
    for field in ("name", "language_codes", "status"):
        if field in changes and changes[field] is not None:
            setattr(agent, field, str(changes[field]).strip())
    if "max_concurrent_calls" in changes and changes["max_concurrent_calls"] is not None:
        agent.max_concurrent_calls = max(1, int(changes["max_concurrent_calls"]))
    await session.flush()
    await record_event(
        session,
        organization_id=organization_id,
        actor_user_id=user_id,
        action="agent.updated",
        entity_type="agent",
        entity_id=str(agent.id),
        before=before,
        after=agent_summary(agent),
    )
    return agent_summary(agent)


async def resolve_agent_for_number(
    session: AsyncSession, *, number: TelephonyNumber
) -> Agent | None:
    """Pick the explicitly mapped agent, or the least-loaded active agent."""

    cutoff = datetime.now(UTC) - timedelta(minutes=30)
    if number.agent_id is not None:
        agent = await session.scalar(
            select(Agent).where(
                Agent.organization_id == number.organization_id,
                Agent.id == number.agent_id,
                Agent.status == "active",
            )
        )
        if agent is not None:
            active = await session.scalar(
                select(func.count(CallSession.id)).where(
                    CallSession.organization_id == number.organization_id,
                    CallSession.agent_id == agent.id,
                    CallSession.status == "active",
                    CallSession.started_at > cutoff,
                )
            )
            if (active or 0) >= agent.max_concurrent_calls:
                return None
            return agent

    agents = list(
        (
            await session.scalars(
                select(Agent).where(
                    Agent.organization_id == number.organization_id,
                    Agent.status == "active",
                )
            )
        ).all()
    )
    if not agents:
        return None
    candidates: list[tuple[int, datetime | None, str, Agent]] = []
    for agent in agents:
        active = await session.scalar(
            select(func.count(CallSession.id)).where(
                CallSession.organization_id == number.organization_id,
                CallSession.agent_id == agent.id,
                CallSession.status == "active",
                CallSession.started_at > cutoff,
            )
        )
        if (active or 0) >= agent.max_concurrent_calls:
            continue
        candidates.append(
            (
                int(active or 0),
                agent.last_assigned_at,
                agent.code,
                agent,
            )
        )
    if not candidates:
        raise APIError(
            status_code=429,
            code="agent_capacity_reached",
            message="All agents are at capacity.",
        )
    candidates.sort(key=lambda row: (row[0], row[1] or datetime.min.replace(tzinfo=UTC), row[2]))
    return candidates[0][3]


def _agent_id_or_none(value: Any) -> UUID | None:
    if value in (None, ""):
        return None
    return UUID(str(value))


def telephony_number_summary(number: TelephonyNumber) -> dict[str, Any]:
    return {
        "id": str(number.id),
        "provider": number.provider,
        "phone_e164": number.phone_e164,
        "label": number.label,
        "agent_name": number.agent_name,
        "agent_id": str(number.agent_id) if number.agent_id else None,
        "language_code": number.language_code,
        "status": number.status,
        "inbound_enabled": number.inbound_enabled,
        "outbound_enabled": number.outbound_enabled,
        "provider_number_sid": number.provider_number_sid,
        "notes": number.notes,
        "created_at": iso(number.created_at),
    }


async def list_telephony_numbers(
    session: AsyncSession, *, organization_id: UUID
) -> list[dict[str, Any]]:
    numbers = list(
        (
            await session.scalars(
                select(TelephonyNumber)
                .where(TelephonyNumber.organization_id == organization_id)
                .order_by(TelephonyNumber.created_at.desc())
            )
        ).all()
    )
    return [telephony_number_summary(number) for number in numbers]


async def create_telephony_number(
    session: AsyncSession,
    *,
    organization_id: UUID,
    provider: str,
    phone_e164: str,
    label: str,
    agent_name: str,
    language_code: str,
    provider_number_sid: str | None,
    notes: str | None,
    user_id: UUID | None,
    agent_id: UUID | None = None,
) -> dict[str, Any]:
    provider = provider.strip().lower()
    if provider not in TELEPHONY_PROVIDERS:
        raise APIError(
            status_code=422,
            code="unsupported_telephony_provider",
            message=f"Provider must be one of {sorted(TELEPHONY_PROVIDERS)}",
        )
    if language_code not in LANGUAGE_LABELS:
        raise APIError(
            status_code=422,
            code="unsupported_language",
            message=f"Unsupported language code: {language_code}",
        )
    phone = normalize_phone_e164(phone_e164)
    if agent_id is not None:
        agent_exists = await session.scalar(
            select(Agent.id).where(Agent.organization_id == organization_id, Agent.id == agent_id)
        )
        if agent_exists is None:
            raise APIError(
                status_code=422,
                code="agent_not_found",
                message="The selected agent does not belong to this organisation.",
            )
    duplicate = await session.scalar(
        select(TelephonyNumber.organization_id).where(
            TelephonyNumber.provider == provider,
            TelephonyNumber.phone_e164 == phone,
        )
    )
    if duplicate is not None:
        raise APIError(
            status_code=409,
            code="telephony_number_exists",
            message="This number is already owned by another organisation.",
        )
    number = TelephonyNumber(
        organization_id=organization_id,
        provider=provider,
        phone_e164=phone,
        label=label.strip() or phone,
        agent_name=agent_name.strip() or "Riya",
        language_code=language_code,
        status="active",
        inbound_enabled=True,
        provider_number_sid=provider_number_sid,
        notes=notes,
        agent_id=agent_id,
    )
    session.add(number)
    await session.flush()
    await record_event(
        session,
        organization_id=organization_id,
        actor_user_id=user_id,
        action="telephony.number_linked",
        entity_type="telephony_number",
        entity_id=str(number.id),
        after={
            "provider": number.provider,
            "phone": mask_phone_e164(number.phone_e164),
            "agent_name": number.agent_name,
            "language_code": number.language_code,
        },
    )
    return telephony_number_summary(number)


async def update_telephony_number(
    session: AsyncSession,
    *,
    organization_id: UUID,
    number_id: UUID,
    changes: dict[str, Any],
    user_id: UUID | None,
) -> dict[str, Any]:
    number = await session.scalar(
        select(TelephonyNumber).where(
            TelephonyNumber.organization_id == organization_id,
            TelephonyNumber.id == number_id,
        )
    )
    if number is None:
        raise APIError(
            status_code=404,
            code="telephony_number_not_found",
            message="Telephony number not found",
        )
    before = telephony_number_summary(number)
    for field in ("label", "agent_name", "status", "provider_number_sid", "notes"):
        if field in changes and changes[field] is not None:
            setattr(number, field, str(changes[field]).strip())
    if "language_code" in changes and changes["language_code"] is not None:
        language_code = str(changes["language_code"])
        if language_code not in LANGUAGE_LABELS:
            raise APIError(
                status_code=422,
                code="unsupported_language",
                message=f"Unsupported language code: {language_code}",
            )
        number.language_code = language_code
    if "inbound_enabled" in changes and changes["inbound_enabled"] is not None:
        number.inbound_enabled = bool(changes["inbound_enabled"])
    if "outbound_enabled" in changes and changes["outbound_enabled"] is not None:
        number.outbound_enabled = bool(changes["outbound_enabled"])
    if "agent_id" in changes:
        new_agent_id = _agent_id_or_none(changes["agent_id"])
        if new_agent_id is not None:
            agent_exists = await session.scalar(
                select(Agent.id).where(
                    Agent.organization_id == organization_id, Agent.id == new_agent_id
                )
            )
            if agent_exists is None:
                raise APIError(
                    status_code=422,
                    code="agent_not_found",
                    message="The selected agent does not belong to this organisation.",
                )
        number.agent_id = new_agent_id
    await session.flush()
    await record_event(
        session,
        organization_id=organization_id,
        actor_user_id=user_id,
        action="telephony.number_updated",
        entity_type="telephony_number",
        entity_id=str(number.id),
        before=before,
        after=telephony_number_summary(number),
    )
    return telephony_number_summary(number)


async def find_telephony_number(
    session: AsyncSession, *, provider: str, phone_e164: str
) -> TelephonyNumber | None:
    try:
        phone = normalize_phone_e164(phone_e164)
    except Exception:
        return None
    return await session.scalar(
        select(TelephonyNumber).where(
            TelephonyNumber.provider == provider.lower(),
            TelephonyNumber.phone_e164 == phone,
        )
    )


async def prepare_inbound_telephony_call(
    session: AsyncSession,
    *,
    number: TelephonyNumber,
    caller_phone: str,
    provider_call_sid: str,
    agent_id: UUID | None = None,
) -> tuple[CallSession, dict[str, Any]]:

    resolution = await resolve_inbound_caller(
        session,
        organization_id=number.organization_id,
        phone_e164=caller_phone,
        spoken_name="Unknown inbound caller",
        city="Pending",
        state="Pending",
        language_code=number.language_code,
        create_if_missing=True,
        force_create=True,
        actor_user_id=None,
    )
    retailer_payload = resolution.get("retailer")
    if not isinstance(retailer_payload, dict):
        raise APIError(
            status_code=409,
            code="inbound_caller_unresolved",
            message="The inbound caller could not be resolved.",
        )
    call_session = await create_call_session(
        session,
        organization_id=number.organization_id,
        retailer_id=UUID(str(retailer_payload["id"])),
        user_id=None,
        channel="telephony_twilio"
        if number.provider == "twilio"
        else f"telephony_{number.provider}",
        agent_id=agent_id,
        provider_call_sid=provider_call_sid or None,
    )
    return call_session, retailer_payload


async def schedule_busy_callback(
    session: AsyncSession,
    *,
    number: TelephonyNumber,
    caller_phone: str,
) -> Callback | None:
    """When every agent is full, promise a callback in about two minutes."""

    resolution = await resolve_inbound_caller(
        session,
        organization_id=number.organization_id,
        phone_e164=caller_phone,
        spoken_name="Unknown inbound caller",
        city="Pending",
        state="Pending",
        language_code=number.language_code,
        create_if_missing=True,
        force_create=True,
        actor_user_id=None,
    )
    retailer_payload = resolution.get("retailer")
    if not isinstance(retailer_payload, dict):
        return None
    retailer_id = UUID(str(retailer_payload["id"]))
    if (
        await active_suppression(
            session, organization_id=number.organization_id, retailer_id=retailer_id
        )
        is not None
    ):
        return None
    since = datetime.now(UTC) - timedelta(minutes=10)
    existing = await session.scalar(
        select(Callback)
        .where(
            Callback.organization_id == number.organization_id,
            Callback.retailer_id == retailer_id,
            Callback.reason == "all_agents_busy",
            Callback.status.in_(("open", "due", "in_progress")),
            Callback.created_at >= since,
        )
        .order_by(Callback.created_at.desc())
        .limit(1)
    )
    if existing is not None:
        return existing
    return await record_callback(
        session,
        organization_id=number.organization_id,
        retailer_id=retailer_id,
        call_session_id=None,
        reason="all_agents_busy",
        requested_for="in 2 minutes",
        user_id=None,
        priority=1,
    )


CALL_CONSENT_SOURCES = {
    "retailer_callback_request",
    "inbound_call_request",
    "operator_attested",
    "operator_self_test",
    "web_form",
}


def _parse_hhmm(value: str) -> time:
    hours, minutes = value.strip().split(":", 1)
    return time(int(hours), int(minutes))


def within_calling_window(
    *,
    now: datetime | None = None,
    start: str = "10:00",
    end: str = "19:00",
) -> bool:
    current = (now or datetime.now(UTC)).astimezone(CALLBACK_TIMEZONE).time()
    start_time = _parse_hhmm(start)
    end_time = _parse_hhmm(end)
    if start_time <= end_time:
        return start_time <= current <= end_time
    return current >= start_time or current <= end_time


async def upsert_call_consent(
    session: AsyncSession,
    *,
    organization_id: UUID,
    retailer_id: UUID,
    phone_e164: str,
    source: str,
    evidence: str | None,
    user_id: UUID | None,
    expires_at: datetime | None = None,
) -> CallConsent:
    retailer = await get_retailer(session, organization_id=organization_id, retailer_id=retailer_id)
    del retailer
    if source not in CALL_CONSENT_SOURCES:
        raise APIError(
            status_code=422,
            code="invalid_consent_source",
            message=f"Consent source must be one of {sorted(CALL_CONSENT_SOURCES)}.",
        )
    phone = normalize_phone_e164(phone_e164)
    now = datetime.now(UTC)
    consent = await session.scalar(
        select(CallConsent).where(
            CallConsent.organization_id == organization_id,
            CallConsent.retailer_id == retailer_id,
            CallConsent.phone_e164 == phone,
        )
    )
    if consent is None:
        consent = CallConsent(
            organization_id=organization_id,
            retailer_id=retailer_id,
            phone_e164=phone,
            status="granted",
            source=source,
            evidence=evidence,
            granted_at=now,
            expires_at=expires_at,
            created_by_user_id=user_id,
        )
        session.add(consent)
    else:
        consent.status = "granted"
        consent.source = source
        consent.evidence = evidence
        consent.granted_at = now
        consent.revoked_at = None
        consent.expires_at = expires_at
    await session.flush()
    await record_event(
        session,
        organization_id=organization_id,
        actor_user_id=user_id,
        action="call.consent_granted",
        entity_type="call_consent",
        entity_id=str(consent.id),
        after={"retailer_id": str(retailer_id), "source": source, "phone": mask_phone_e164(phone)},
    )
    return consent


async def active_call_consent(
    session: AsyncSession,
    *,
    organization_id: UUID,
    retailer_id: UUID,
    phone_e164: str,
) -> CallConsent | None:
    phone = normalize_phone_e164(phone_e164)
    now = datetime.now(UTC)
    return await session.scalar(
        select(CallConsent).where(
            CallConsent.organization_id == organization_id,
            CallConsent.retailer_id == retailer_id,
            CallConsent.phone_e164 == phone,
            CallConsent.status == "granted",
            or_(CallConsent.expires_at.is_(None), CallConsent.expires_at > now),
        )
    )


async def select_outbound_number(
    session: AsyncSession, *, organization_id: UUID
) -> TelephonyNumber | None:
    return await session.scalar(
        select(TelephonyNumber)
        .where(
            TelephonyNumber.organization_id == organization_id,
            TelephonyNumber.provider == "twilio",
            TelephonyNumber.status == "active",
            TelephonyNumber.outbound_enabled.is_(True),
        )
        .order_by(TelephonyNumber.created_at)
        .limit(1)
    )


async def prepare_outbound_call(
    session: AsyncSession,
    *,
    organization_id: UUID,
    retailer_id: UUID,
    phone_e164: str,
    source: str,
    evidence: str | None,
    user_id: UUID | None,
    callback_id: UUID | None = None,
    campaign_member_id: UUID | None = None,
    test_call: bool = False,
    agent_id: UUID | None = None,
    max_concurrent_calls: int | None = None,
    consent_expires_at: datetime | None = None,
) -> tuple[CallSession, OutboundAttempt, TelephonyNumber]:
    await get_retailer(session, organization_id=organization_id, retailer_id=retailer_id)
    phone = normalize_phone_e164(phone_e164)
    if (
        await active_suppression(session, organization_id=organization_id, retailer_id=retailer_id)
        is not None
    ):
        raise APIError(
            status_code=409,
            code="retailer_suppressed",
            message="An outbound call cannot be placed to a do-not-call retailer.",
        )

    callback: Callback | None = None
    campaign_id: UUID | None = None
    if callback_id is not None:
        callback = await session.scalar(
            select(Callback).where(
                Callback.organization_id == organization_id,
                Callback.id == callback_id,
            )
        )
        if callback is None:
            raise APIError(status_code=404, code="callback_not_found", message="Callback not found")
        if callback.retailer_id != retailer_id:
            raise APIError(
                status_code=409,
                code="callback_retailer_mismatch",
                message="This callback belongs to a different retailer.",
            )
        if callback.status not in {"open", "due"}:
            raise APIError(
                status_code=409,
                code="callback_not_callable",
                message=f"Callback status {callback.status!r} cannot be dialled.",
            )

    if campaign_member_id is not None:
        member = await session.scalar(
            select(CampaignMember).where(
                CampaignMember.organization_id == organization_id,
                CampaignMember.id == campaign_member_id,
            )
        )
        if member is None:
            raise APIError(
                status_code=404,
                code="campaign_member_not_found",
                message="Campaign member not found.",
            )
        if member.retailer_id != retailer_id:
            raise APIError(
                status_code=409,
                code="campaign_member_retailer_mismatch",
                message="This campaign member belongs to a different retailer.",
            )
        if member.status != "queued":
            raise APIError(
                status_code=409,
                code="campaign_member_not_queued",
                message=f"Campaign member status {member.status!r} is not queued.",
            )
        campaign_id = UUID(str(member.campaign_id))

    consent = await upsert_call_consent(
        session,
        organization_id=organization_id,
        retailer_id=retailer_id,
        phone_e164=phone,
        source=source,
        evidence=evidence,
        user_id=user_id,
        expires_at=consent_expires_at,
    )
    number = await select_outbound_number(session, organization_id=organization_id)
    if number is None:
        raise APIError(
            status_code=409,
            code="no_outbound_number",
            message="No active Twilio number has outbound calling enabled.",
        )

    call_session = await create_call_session(
        session,
        organization_id=organization_id,
        retailer_id=retailer_id,
        user_id=user_id,
        max_concurrent_calls=max_concurrent_calls,
        channel="telephony_twilio_outbound",
        agent_id=agent_id,
        direction="outbound",
        consent_id=consent.id,
        test_call=test_call,
    )
    attempt = OutboundAttempt(
        organization_id=organization_id,
        retailer_id=retailer_id,
        call_session_id=call_session.id,
        callback_id=callback.id if callback else None,
        campaign_member_id=campaign_member_id,
        phone_e164=phone,
        status="queued",
        attempt_number=(callback.attempts + 1) if callback else 1,
    )
    session.add(attempt)
    await session.flush()

    if callback is not None:
        await attach_callback_to_call(
            session,
            organization_id=organization_id,
            callback_id=callback.id,
            call_session_id=call_session.id,
            retailer_id=retailer_id,
        )
    if campaign_member_id is not None and campaign_id is not None:
        await mark_campaign_member_calling(
            session,
            organization_id=organization_id,
            campaign_id=campaign_id,
            member_id=campaign_member_id,
            call_session_id=call_session.id,
            retailer_id=retailer_id,
        )
    return call_session, attempt, number


async def record_outbound_dial(
    session: AsyncSession,
    *,
    attempt: OutboundAttempt,
    provider_call_sid: str,
) -> None:
    call_session = await session.get(CallSession, attempt.call_session_id)
    attempt.provider_call_sid = provider_call_sid
    attempt.status = "dialing"
    if call_session is not None:
        call_session.provider_call_sid = provider_call_sid
    await session.flush()


async def record_outbound_dial_failure(
    session: AsyncSession,
    *,
    attempt: OutboundAttempt,
    error_code: str,
    error_message: str,
) -> None:
    now = datetime.now(UTC)
    attempt.status = "failed"
    attempt.error_code = error_code[:20]
    attempt.error_message = error_message
    if attempt.call_session_id is not None:
        call_session = await session.get(CallSession, attempt.call_session_id)
        if call_session is not None and call_session.status == "active":
            call_session.status = "completed"
            call_session.outcome = "dial_failed"
            call_session.ended_at = now
    await session.flush()


async def apply_provider_status(
    session: AsyncSession,
    *,
    provider_call_sid: str,
    provider_status: str,
    max_attempts: int = 3,
    retry_minutes: int = 15,
    error_code: str | None = None,
) -> CallSession | None:
    call_session = await find_call_session_by_provider_sid(
        session, provider_call_sid=provider_call_sid
    )
    if call_session is None:
        return None
    status = provider_status.strip().lower()
    if status in {"queued", "initiated", "ringing"}:
        return call_session
    if status in {"in-progress", "answered"}:
        attempt = await session.scalar(
            select(OutboundAttempt)
            .where(OutboundAttempt.call_session_id == call_session.id)
            .order_by(OutboundAttempt.created_at.desc())
            .limit(1)
        )
        if attempt is not None:
            attempt.status = "answered"
            await session.flush()
        return call_session
    terminal = {"completed", "busy", "failed", "no-answer", "canceled"}
    if status not in terminal:
        return call_session
    if call_session.status != "active":
        return call_session

    now = datetime.now(UTC)
    mapped = {
        "completed": "completed",
        "busy": "busy",
        "failed": "failed",
        "no-answer": "no_answer",
        "canceled": "canceled",
    }[status]
    call_session.status = "completed"
    call_session.outcome = mapped
    call_session.ended_at = now

    attempt = await session.scalar(
        select(OutboundAttempt)
        .where(OutboundAttempt.call_session_id == call_session.id)
        .order_by(OutboundAttempt.created_at.desc())
        .limit(1)
    )
    callback: Callback | None = None
    if attempt is not None:
        attempt.status = mapped
        if error_code:
            attempt.error_code = error_code[:20]
        if attempt.callback_id is not None:
            callback = await session.scalar(
                select(Callback).where(
                    Callback.organization_id == call_session.organization_id,
                    Callback.id == attempt.callback_id,
                )
            )
    if callback is None:
        callback = await session.scalar(
            select(Callback).where(Callback.call_session_id == call_session.id)
        )

    if callback is not None:
        if mapped == "completed":
            callback.status = "completed"
            callback.completed_at = now
        elif attempt is not None and attempt.attempt_number < max_attempts:
            callback.status = "open"
            callback.call_session_id = None
            callback.due_at = now + timedelta(minutes=retry_minutes)
            callback.requested_for = f"retry in {retry_minutes} minutes"
            await enqueue(
                session,
                organization_id=call_session.organization_id,
                event_type="callback.retry_scheduled",
                aggregate_type="callback",
                aggregate_id=str(callback.id),
                payload={
                    "callback_id": str(callback.id),
                    "retailer_id": str(callback.retailer_id),
                    "due_at": iso(callback.due_at),
                    "reason": mapped,
                },
            )
        else:
            callback.status = "failed"
            callback.completed_at = now
            await enqueue(
                session,
                organization_id=call_session.organization_id,
                event_type="callback.failed",
                aggregate_type="callback",
                aggregate_id=str(callback.id),
                payload={
                    "callback_id": str(callback.id),
                    "retailer_id": str(callback.retailer_id),
                    "reason": mapped,
                },
            )

    await record_event(
        session,
        organization_id=call_session.organization_id,
        actor_user_id=None,
        action="call.outbound_status",
        entity_type="call_session",
        entity_id=str(call_session.id),
        after={"provider_status": status, "outcome": mapped},
    )
    await session.flush()
    return call_session
