"""tournament phases: group-stage flag and winner-deciding flag

Revision ID: 0009_tournament_phase_kinds
Revises: 0008_tournaments
Create Date: 2026-12-14
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0009_tournament_phase_kinds"
down_revision: str | None = "0008_tournaments"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    with op.batch_alter_table("tournament_phases") as batch:
        batch.add_column(sa.Column(
            "is_group", sa.Boolean(), server_default=sa.false(), nullable=False,
        ))
        batch.add_column(sa.Column(
            "decides_winner", sa.Boolean(), server_default=sa.false(), nullable=False,
        ))


def downgrade() -> None:
    with op.batch_alter_table("tournament_phases") as batch:
        batch.drop_column("decides_winner")
        batch.drop_column("is_group")
