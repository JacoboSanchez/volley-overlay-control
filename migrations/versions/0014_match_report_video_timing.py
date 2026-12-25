"""match reports: where the match is in its video

Revision ID: 0014_match_report_video_timing
Revises: 0013_match_report_video_url
Create Date: 2026-12-25
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0014_match_report_video_timing"
down_revision: str | None = "0013_match_report_video_url"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # Plain ``ADD COLUMN``, not a batch operation: see 0011.
    op.add_column("match_reports", sa.Column("video_timing", sa.JSON(), nullable=True))


def downgrade() -> None:
    op.drop_column("match_reports", "video_timing")
