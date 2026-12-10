"""telephony integrity: unique call sid and global DID ownership

Revision ID: d4e8f2b6c9a1
Revises: b3d7f1a9c5e2
Create Date: 2026-12-10
"""

from collections.abc import Sequence

from alembic import op

revision: str = "d4e8f2b6c9a1"
down_revision: str | None = "b3d7f1a9c5e2"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.drop_index("ix_call_sessions_provider_call_sid", table_name="call_sessions")
    op.create_index(
        "ix_call_sessions_provider_call_sid",
        "call_sessions",
        ["provider_call_sid"],
        unique=True,
    )
    op.drop_constraint(
        "uq_telephony_numbers_org_phone",
        "telephony_numbers",
        type_="unique",
    )
    op.create_unique_constraint(
        "uq_telephony_numbers_provider_phone",
        "telephony_numbers",
        ["provider", "phone_e164"],
    )


def downgrade() -> None:
    op.drop_constraint(
        "uq_telephony_numbers_provider_phone",
        "telephony_numbers",
        type_="unique",
    )
    op.create_unique_constraint(
        "uq_telephony_numbers_org_phone",
        "telephony_numbers",
        ["organization_id", "phone_e164"],
    )
    op.drop_index("ix_call_sessions_provider_call_sid", table_name="call_sessions")
    op.create_index(
        "ix_call_sessions_provider_call_sid",
        "call_sessions",
        ["provider_call_sid"],
    )
