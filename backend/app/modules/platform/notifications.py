from __future__ import annotations

from typing import Any
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.platform.models import Notification, OutboxEvent

# Event type -> (title, severity). The body is event specific.
EVENT_PRESENTATION: dict[str, tuple[str, str]] = {
    "order.confirmed": ("Order confirmed", "success"),
    "callback.created": ("Callback requested", "warning"),
    "callback.due": ("Callback due now", "warning"),
    "callback.canceled": ("Callback cancelled", "info"),
    "callback.retry_scheduled": ("Callback retry scheduled", "warning"),
    "callback.rescheduled": ("Callback rescheduled", "info"),
    "callback.failed": ("Callback failed", "error"),
    "complaint.created": ("Complaint raised", "error"),
    "suppression.created": ("Do-not-call added", "warning"),
    "suppression.removed": ("Do-not-call removed", "info"),
    "user.created": ("User created", "info"),
}


def _text(value: Any) -> str:
    return str(value).strip() if value is not None else ""


def _inr(value: Any) -> str:
    try:
        return f"INR {float(value):,.2f}"
    except (TypeError, ValueError):
        return "INR 0.00"


def build_notification(event: OutboxEvent) -> tuple[str, str, str]:
    """Return title, body and severity for an outbox event.

    Only persisted fields are used. The consumer never invents a business fact
    such as a tax rate, distributor name or live stock level.
    """

    payload = event.payload or {}
    title, severity = EVENT_PRESENTATION.get(
        event.event_type, (event.event_type.replace(".", " ").title(), "info")
    )
    retailer = _text(payload.get("retailer_name")) or _text(payload.get("retailer_code"))

    if event.event_type == "order.confirmed":
        parts = [
            _text(payload.get("order_number")),
            retailer,
        ]
        total = payload.get("total_inr")
        if total is not None:
            try:
                if float(total) > 0:
                    parts.append(_inr(total))
            except (TypeError, ValueError):
                pass
        packs = payload.get("total_packs")
        if packs:
            parts.append(f"{packs} packs")
        body = " · ".join(part for part in parts if part)
        body = f"{body}. Tax status unresolved."
    elif event.event_type == "callback.created":
        body = f"{retailer}: {_text(payload.get('reason')) or 'Callback requested'}"
        requested_for = _text(payload.get("requested_for"))
        if requested_for:
            body = f"{body} (requested {requested_for})"
    elif event.event_type == "callback.due":
        body = (
            f"{retailer}: callback is due now "
            f"({_text(payload.get('reason')) or 'scheduled callback'})."
        )
    elif event.event_type == "callback.canceled":
        body = (
            f"{retailer}: callback cancelled because the retailer is suppressed "
            f"({_text(payload.get('reason')) or 'do-not-call'})."
        )
    elif event.event_type == "callback.retry_scheduled":
        body = (
            f"{retailer}: callback retry scheduled for "
            f"{_text(payload.get('due_at')) or 'the next window'} "
            f"after {_text(payload.get('reason')) or 'no answer'}."
        )
    elif event.event_type == "callback.rescheduled":
        body = (
            f"{retailer}: callback rescheduled for "
            f"{_text(payload.get('requested_for')) or _text(payload.get('due_at'))}."
        )
    elif event.event_type == "callback.failed":
        body = (
            f"{retailer}: callback failed after the retry policy "
            f"({_text(payload.get('reason')) or 'carrier failure'})."
        )
    elif event.event_type == "complaint.created":
        body = f"{retailer}: {_text(payload.get('summary')) or 'Complaint recorded'}"
    elif event.event_type == "suppression.created":
        body = (
            f"{retailer}: do-not-call added "
            f"({_text(payload.get('reason')) or 'unspecified reason'}, "
            f"source {_text(payload.get('source')) or 'unknown'})."
        )
    elif event.event_type == "suppression.removed":
        body = (
            f"{retailer}: suppression removed after review "
            f"({_text(payload.get('removal_reason')) or 'reason recorded'})."
        )
    elif event.event_type == "user.created":
        body = f"{_text(payload.get('email')) or 'New user'} was created."
    else:
        body = _text(payload.get("message")) or f"Event {event.event_type}."

    return title, body.strip(), severity


async def deliver_event(session: AsyncSession, *, event: OutboxEvent) -> Notification | None:
    """Project an outbox event into the in-app notification feed.

    Idempotent per event: replaying the same outbox row returns the existing
    projection instead of creating a duplicate.
    """

    existing = await session.scalar(
        select(Notification).where(
            Notification.organization_id == event.organization_id,
            Notification.outbox_event_id == event.event_id,
        )
    )
    if existing is not None:
        return existing

    title, body, severity = build_notification(event)
    notification = Notification(
        organization_id=event.organization_id,
        outbox_event_id=event.event_id,
        event_type=event.event_type,
        title=title,
        body=body,
        severity=severity,
        entity_type=event.aggregate_type,
        entity_id=event.aggregate_id,
    )
    session.add(notification)
    await session.flush()
    return notification


async def list_notifications(
    session: AsyncSession,
    *,
    organization_id: UUID,
    unread_only: bool = False,
    limit: int = 50,
) -> list[dict[str, Any]]:
    statement = (
        select(Notification)
        .where(Notification.organization_id == organization_id)
        .order_by(Notification.created_at.desc(), Notification.id)
        .limit(limit)
    )
    if unread_only:
        statement = statement.where(Notification.is_read.is_(False))
    rows = list((await session.scalars(statement)).all())
    return [
        {
            "id": str(row.id),
            "event_type": row.event_type,
            "title": row.title,
            "body": row.body,
            "severity": row.severity,
            "entity_type": row.entity_type,
            "entity_id": row.entity_id,
            "is_read": row.is_read,
            "created_at": row.created_at.isoformat(),
        }
        for row in rows
    ]


async def unread_count(session: AsyncSession, *, organization_id: UUID) -> int:
    count = await session.scalar(
        select(func.count(Notification.id)).where(
            Notification.organization_id == organization_id,
            Notification.is_read.is_(False),
        )
    )
    return int(count or 0)


async def mark_all_read(session: AsyncSession, *, organization_id: UUID) -> int:
    rows = list(
        (
            await session.scalars(
                select(Notification).where(
                    Notification.organization_id == organization_id,
                    Notification.is_read.is_(False),
                )
            )
        ).all()
    )
    for row in rows:
        row.is_read = True
    await session.flush()
    return len(rows)
