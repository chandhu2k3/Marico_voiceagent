"""outbound consent, call direction and attempts

Revision ID: e5f9a3c7d1b4
Revises: d4e8f2b6c9a1
Create Date: 2026-12-10
"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "e5f9a3c7d1b4"
down_revision: str | None = "d4e8f2b6c9a1"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "call_consents",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "organization_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("organizations.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "retailer_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("retailers.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column("phone_e164", sa.String(length=20), nullable=False),
        sa.Column("status", sa.String(length=20), nullable=False, server_default="granted"),
        sa.Column("source", sa.String(length=40), nullable=False),
        sa.Column("evidence", sa.Text(), nullable=True),
        sa.Column("granted_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_by_user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="SET NULL"),
            nullable=True,
        ),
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
        sa.UniqueConstraint(
            "organization_id",
            "retailer_id",
            "phone_e164",
            name="uq_call_consents_org_retailer_phone",
        ),
    )
    op.create_index(
        "ix_call_consents_organization_id",
        "call_consents",
        ["organization_id"],
    )
    op.create_index(
        "ix_call_consents_org_status",
        "call_consents",
        ["organization_id", "status"],
    )

    op.add_column(
        "call_sessions",
        sa.Column("direction", sa.String(length=20), nullable=False, server_default="inbound"),
    )
    op.add_column(
        "call_sessions",
        sa.Column("consent_id", postgresql.UUID(as_uuid=True), nullable=True),
    )
    op.add_column(
        "call_sessions",
        sa.Column("test_call", sa.Boolean(), nullable=False, server_default=sa.text("false")),
    )
    op.create_foreign_key(
        "fk_call_sessions_consent_id",
        "call_sessions",
        "call_consents",
        ["consent_id"],
        ["id"],
        ondelete="SET NULL",
    )
    op.add_column(
        "telephony_numbers",
        sa.Column(
            "outbound_enabled",
            sa.Boolean(),
            nullable=False,
            server_default=sa.text("true"),
        ),
    )

    op.create_table(
        "outbound_attempts",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "organization_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("organizations.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "retailer_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("retailers.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column(
            "call_session_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("call_sessions.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column(
            "callback_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("callbacks.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column(
            "campaign_member_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("campaign_members.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("phone_e164", sa.String(length=20), nullable=False),
        sa.Column("provider_call_sid", sa.String(length=64), nullable=True),
        sa.Column("status", sa.String(length=20), nullable=False, server_default="queued"),
        sa.Column("error_code", sa.String(length=20), nullable=True),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.Column("attempt_number", sa.Integer(), nullable=False, server_default="1"),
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
    )
    op.create_index(
        "ix_outbound_attempts_organization_id",
        "outbound_attempts",
        ["organization_id"],
    )
    op.create_index(
        "ix_outbound_attempts_org_created",
        "outbound_attempts",
        ["organization_id", "created_at"],
    )
    op.create_index(
        "ix_outbound_attempts_session",
        "outbound_attempts",
        ["call_session_id"],
    )


def downgrade() -> None:
    op.drop_index("ix_outbound_attempts_session", table_name="outbound_attempts")
    op.drop_index("ix_outbound_attempts_organization_id", table_name="outbound_attempts")
    op.drop_index("ix_outbound_attempts_org_created", table_name="outbound_attempts")
    op.drop_table("outbound_attempts")
    op.drop_column("telephony_numbers", "outbound_enabled")
    op.drop_constraint("fk_call_sessions_consent_id", "call_sessions", type_="foreignkey")
    op.drop_column("call_sessions", "test_call")
    op.drop_column("call_sessions", "consent_id")
    op.drop_column("call_sessions", "direction")
    op.drop_index("ix_call_consents_org_status", table_name="call_consents")
    op.drop_index("ix_call_consents_organization_id", table_name="call_consents")
    op.drop_table("call_consents")
