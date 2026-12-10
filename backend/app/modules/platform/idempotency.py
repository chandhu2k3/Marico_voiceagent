from __future__ import annotations

from datetime import UTC, datetime, timedelta
from hashlib import sha256
from json import dumps
from typing import Any
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.core.errors import APIError
from app.modules.platform.models import IdempotencyKey


def payload_hash(payload: Any) -> str:
    canonical = dumps(payload, sort_keys=True, separators=(",", ":"), default=str)
    return sha256(canonical.encode("utf-8")).hexdigest()


class IdempotencyClaim:
    def __init__(
        self,
        *,
        record: IdempotencyKey | None,
        replayed: bool = False,
        response_status: int | None = None,
        response_body: dict[str, Any] | None = None,
    ) -> None:
        self.record = record
        self.replayed = replayed
        self.response_status = response_status
        self.response_body = response_body


async def begin(
    session: AsyncSession,
    *,
    settings: Settings,
    organization_id: UUID,
    scope: str,
    key: str,
    payload: Any,
) -> IdempotencyClaim:
    now = datetime.now(UTC)
    fingerprint = payload_hash(payload)

    existing = await session.scalar(
        select(IdempotencyKey)
        .where(
            IdempotencyKey.organization_id == organization_id,
            IdempotencyKey.scope == scope,
            IdempotencyKey.idempotency_key == key,
        )
        .with_for_update()
    )
    if existing is not None and existing.expires_at <= now:
        await session.delete(existing)
        await session.flush()
        existing = None

    if existing is not None:
        if existing.request_hash != fingerprint:
            raise APIError(
                status_code=409,
                code="idempotency_conflict",
                message="The idempotency key was already used with a different payload",
            )
        if existing.response_status is not None:
            return IdempotencyClaim(
                record=existing,
                replayed=True,
                response_status=existing.response_status,
                response_body=existing.response_body,
            )
        raise APIError(
            status_code=409,
            code="idempotency_in_progress",
            message="A request with this idempotency key is already in progress",
        )

    record = IdempotencyKey(
        organization_id=organization_id,
        scope=scope,
        idempotency_key=key,
        request_hash=fingerprint,
        expires_at=now + timedelta(hours=settings.idempotency_ttl_hours),
    )
    try:
        async with session.begin_nested():
            session.add(record)
            await session.flush()
    except IntegrityError as exc:
        existing = await session.scalar(
            select(IdempotencyKey).where(
                IdempotencyKey.organization_id == organization_id,
                IdempotencyKey.scope == scope,
                IdempotencyKey.idempotency_key == key,
            )
        )
        if existing is not None and existing.request_hash == fingerprint:
            if existing.response_status is not None:
                return IdempotencyClaim(
                    record=existing,
                    replayed=True,
                    response_status=existing.response_status,
                    response_body=existing.response_body,
                )
            raise APIError(
                status_code=409,
                code="idempotency_in_progress",
                message="A request with this idempotency key is already in progress",
            ) from exc
        raise APIError(
            status_code=409,
            code="idempotency_conflict",
            message="The idempotency key is already in use",
        ) from exc

    return IdempotencyClaim(record=record)


async def complete(
    session: AsyncSession,
    *,
    claim: IdempotencyClaim,
    response_status: int,
    response_body: dict[str, Any],
) -> None:
    if claim.record is None:  # pragma: no cover - defensive
        return
    claim.record.response_status = response_status
    claim.record.response_body = response_body
    claim.record.completed_at = datetime.now(UTC)
    await session.flush()
