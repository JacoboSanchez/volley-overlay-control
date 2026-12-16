"""tournament phases: the phase automatically added matches are filed under

Revision ID: 0010_tournament_auto_add_phase
Revises: 0009_tournament_phase_kinds
Create Date: 2026-12-16
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0010_tournament_auto_add_phase"
down_revision: str | None = "0009_tournament_phase_kinds"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    with op.batch_alter_table("tournament_phases") as batch:
        batch.add_column(sa.Column(
            "auto_add_target", sa.Boolean(), server_default=sa.false(), nullable=False,
        ))


def downgrade() -> None:
    with op.batch_alter_table("tournament_phases") as batch:
        batch.drop_column("auto_add_target")
