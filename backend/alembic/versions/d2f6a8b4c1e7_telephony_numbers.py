"""telephony numbers linked to an agent

Revision ID: d2f6a8b4c1e7
Revises: b8e5d3f1c2a4
Create Date: 2026-12-10
"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "d2f6a8b4c1e7"
down_revision: str | None = "b8e5d3f1c2a4"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "telephony_numbers",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("organization_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("provider", sa.String(length=30), nullable=False, server_default="twilio"),
        sa.Column("phone_e164", sa.String(length=24), nullable=False),
        sa.Column("label", sa.String(length=120), nullable=False),
        sa.Column("agent_name", sa.String(length=120), nullable=False, server_default="Riya"),
        sa.Column(
            "language_code",
            sa.String(length=20),
            nullable=False,
            server_default="hi-IN",
        ),
        sa.Column("status", sa.String(length=20), nullable=False, server_default="active"),
        sa.Column(
            "inbound_enabled",
            sa.Boolean(),
            nullable=False,
            server_default=sa.text("true"),
        ),
        sa.Column("provider_number_sid", sa.String(length=64), nullable=True),
        sa.Column("notes", sa.Text(), nullable=True),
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
        sa.UniqueConstraint(
            "organization_id",
            "phone_e164",
            name="uq_telephony_numbers_org_phone",
        ),
    )
    op.create_index(
        "ix_telephony_numbers_organization_id",
        "telephony_numbers",
        ["organization_id"],
    )
    op.create_index(
        "ix_telephony_numbers_org_status",
        "telephony_numbers",
        ["organization_id", "status"],
    )


def downgrade() -> None:
    op.drop_index("ix_telephony_numbers_org_status", table_name="telephony_numbers")
    op.drop_index("ix_telephony_numbers_organization_id", table_name="telephony_numbers")
    op.drop_table("telephony_numbers")
