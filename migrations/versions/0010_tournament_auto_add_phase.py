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
    # A plain ``ALTER TABLE ... ADD COLUMN``, not a batch operation: on SQLite
    # a batch add with an SQL-expression default rebuilds the table, and
    # dropping the old ``tournament_phases`` would fire ``ON DELETE SET NULL``
    # on every ``tournament_matches.phase_id`` that references it.
    op.add_column("tournament_phases", sa.Column(
        "auto_add_target", sa.Boolean(), server_default=sa.false(), nullable=False,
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
        batch.drop_column("auto_add_target")
    if sqlite:
        connection.exec_driver_sql("PRAGMA foreign_keys=ON")
