"""retailer verification status

Revision ID: f3a1c9d2b7e4
Revises: 385dd621e9d1
Create Date: 2026-12-09

Adds a verification status so retailers created from an inbound call can be
distinguished from workbook-imported records until an operator verifies them.
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "f3a1c9d2b7e4"
down_revision: str | None = "385dd621e9d1"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "retailers",
        sa.Column(
            "verification_status",
            sa.String(length=30),
            nullable=False,
            server_default="verified",
        ),
    )


def downgrade() -> None:
    op.drop_column("retailers", "verification_status")
