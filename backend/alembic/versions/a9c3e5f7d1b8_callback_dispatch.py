"""callback due times and dispatch fields

Revision ID: a9c3e5f7d1b8
Revises: f4b8c2d6e9a1
Create Date: 2026-12-10
"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "a9c3e5f7d1b8"
down_revision: str | None = "f4b8c2d6e9a1"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("callbacks", sa.Column("due_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column(
        "callbacks",
        sa.Column("priority", sa.Integer(), nullable=False, server_default="0"),
    )
    op.add_column(
        "callbacks",
        sa.Column("attempts", sa.Integer(), nullable=False, server_default="0"),
    )
    op.add_column(
        "callbacks",
        sa.Column("assigned_agent_id", postgresql.UUID(as_uuid=True), nullable=True),
    )
    op.add_column(
        "callbacks",
        sa.Column("last_attempt_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.add_column(
        "callbacks",
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_foreign_key(
        "fk_callbacks_assigned_agent_id",
        "callbacks",
        "agents",
        ["assigned_agent_id"],
        ["id"],
        ondelete="SET NULL",
    )
    op.create_index(
        "ix_callbacks_org_due",
        "callbacks",
        ["organization_id", "status", "due_at"],
    )


def downgrade() -> None:
    op.drop_index("ix_callbacks_org_due", table_name="callbacks")
    op.drop_constraint("fk_callbacks_assigned_agent_id", "callbacks", type_="foreignkey")
    op.drop_column("callbacks", "completed_at")
    op.drop_column("callbacks", "last_attempt_at")
    op.drop_column("callbacks", "assigned_agent_id")
    op.drop_column("callbacks", "attempts")
    op.drop_column("callbacks", "priority")
    op.drop_column("callbacks", "due_at")
