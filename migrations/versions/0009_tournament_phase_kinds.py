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
    # A plain ``ALTER TABLE ... ADD COLUMN``, not a batch operation: on SQLite
    # a batch add with an SQL-expression default rebuilds the table, and
    # dropping the old ``tournament_phases`` would fire ``ON DELETE SET NULL``
    # on every ``tournament_matches.phase_id`` that references it.
    op.add_column("tournament_phases", sa.Column(
        "is_group", sa.Boolean(), server_default=sa.false(), nullable=False,
    ))
    op.add_column("tournament_phases", sa.Column(
        "decides_winner", sa.Boolean(), server_default=sa.false(), nullable=False,
    ))


def downgrade() -> None:
    connection = op.get_bind()
    sqlite = connection.dialect.name == "sqlite"
    if sqlite:
        # Dropping a column rebuilds the table on SQLite. Disable FK actions
        # for that structural copy (as 0007 does) so matches keep their phase;
        # the copied phase ids keep every reference valid.
        connection.exec_driver_sql("PRAGMA foreign_keys=OFF")
    with op.batch_alter_table("tournament_phases") as batch:
        batch.drop_column("decides_winner")
        batch.drop_column("is_group")
    if sqlite:
        connection.exec_driver_sql("PRAGMA foreign_keys=ON")
