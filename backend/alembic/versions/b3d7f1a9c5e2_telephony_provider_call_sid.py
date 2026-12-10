"""telephony provider call sid

Revision ID: b3d7f1a9c5e2
Revises: a9c3e5f7d1b8
Create Date: 2026-12-10
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "b3d7f1a9c5e2"
down_revision: str | None = "a9c3e5f7d1b8"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "call_sessions",
        sa.Column("provider_call_sid", sa.String(length=64), nullable=True),
    )
    op.create_index(
        "ix_call_sessions_provider_call_sid",
        "call_sessions",
        ["provider_call_sid"],
    )


def downgrade() -> None:
    op.drop_index("ix_call_sessions_provider_call_sid", table_name="call_sessions")
    op.drop_column("call_sessions", "provider_call_sid")
