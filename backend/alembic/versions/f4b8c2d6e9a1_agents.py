"""agents and least-loaded call routing

Revision ID: f4b8c2d6e9a1
Revises: d2f6a8b4c1e7
Create Date: 2026-12-10
"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "f4b8c2d6e9a1"
down_revision: str | None = "d2f6a8b4c1e7"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "agents",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("organization_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("code", sa.String(length=40), nullable=False),
        sa.Column("name", sa.String(length=120), nullable=False),
        sa.Column(
            "language_codes",
            sa.String(length=200),
            nullable=False,
            server_default="hi-IN,en-IN",
        ),
        sa.Column(
            "max_concurrent_calls",
            sa.Integer(),
            nullable=False,
            server_default="10",
        ),
        sa.Column("status", sa.String(length=20), nullable=False, server_default="active"),
        sa.Column("last_assigned_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.ForeignKeyConstraint(["organization_id"], ["organizations.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("organization_id", "code", name="uq_agents_org_code"),
    )
    op.create_index("ix_agents_organization_id", "agents", ["organization_id"])
    op.create_index("ix_agents_org_status", "agents", ["organization_id", "status"])

    op.add_column(
        "telephony_numbers",
        sa.Column("agent_id", postgresql.UUID(as_uuid=True), nullable=True),
    )
    op.create_foreign_key(
        "fk_telephony_numbers_agent_id",
        "telephony_numbers",
        "agents",
        ["agent_id"],
        ["id"],
        ondelete="SET NULL",
    )

    op.add_column(
        "call_sessions",
        sa.Column("agent_id", postgresql.UUID(as_uuid=True), nullable=True),
    )
    op.create_foreign_key(
        "fk_call_sessions_agent_id",
        "call_sessions",
        "agents",
        ["agent_id"],
        ["id"],
        ondelete="SET NULL",
    )


def downgrade() -> None:
    op.drop_constraint("fk_call_sessions_agent_id", "call_sessions", type_="foreignkey")
    op.drop_column("call_sessions", "agent_id")
    op.drop_constraint("fk_telephony_numbers_agent_id", "telephony_numbers", type_="foreignkey")
    op.drop_column("telephony_numbers", "agent_id")
    op.drop_index("ix_agents_org_status", table_name="agents")
    op.drop_index("ix_agents_organization_id", table_name="agents")
    op.drop_table("agents")
