"""match reports: an optional public link to the match video

Revision ID: 0013_match_report_video_url
Revises: 0012_player_rosters
Create Date: 2026-12-24
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0013_match_report_video_url"
down_revision: str | None = "0012_player_rosters"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # Plain ``ADD COLUMN``, not a batch operation: see 0011 for why a SQLite
    # table rebuild of ``match_reports`` must be avoided.
    op.add_column("match_reports", sa.Column("video_url", sa.Text(), nullable=True))


def downgrade() -> None:
    op.drop_column("match_reports", "video_url")
