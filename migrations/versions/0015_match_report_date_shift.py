"""match reports: a date the owner can change

Revision ID: 0015_match_report_date_shift
Revises: 0014_match_report_video_timing
Create Date: 2026-12-25
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0015_match_report_date_shift"
down_revision: str | None = "0014_match_report_video_timing"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # Plain ``ADD COLUMN``, not a batch operation: see 0011.
    op.add_column(
        "match_reports",
        sa.Column("date_shift", sa.Integer(), nullable=False, server_default="0"),
    )


def downgrade() -> None:
    op.drop_column("match_reports", "date_shift")
