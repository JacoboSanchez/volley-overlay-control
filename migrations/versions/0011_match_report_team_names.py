"""match reports: team names as columns, so they can be searched and listed

Revision ID: 0011_match_report_team_names
Revises: 0010_tournament_auto_add_phase
Create Date: 2026-12-18
"""

from __future__ import annotations

import unicodedata
from collections.abc import Sequence
from typing import Any

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0011_match_report_team_names"
down_revision: str | None = "0010_tournament_auto_add_phase"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_COLUMNS = ("team_1_name", "team_2_name", "team_1_key", "team_2_key")
_BATCH = 500


# A frozen copy of how ``app.team_names`` resolved a team's name when this
# migration was written. Deliberately not imported: the application code may
# change, and what this revision wrote must not change with it.
def _stored_name(customization: Any, team: int) -> str | None:
    """Team *team*'s name as the reports show it, ``None`` when it has none
    (blank, or still the ``Team N`` placeholder of its own side)."""
    if not isinstance(customization, dict):
        return None
    for key in (f"Team {team} Name", f"Team {team} Text Name", f"team_{team}_name", f"name{team}"):
        value = customization.get(key)
        if isinstance(value, str) and value.strip():
            name = value.strip()
            return None if name == f"Team {team}" else name
    return None


def _search_key(name: str | None) -> str | None:
    if name is None:
        return None
    return unicodedata.normalize("NFKC", name).casefold() or None


def upgrade() -> None:
    # Plain ``ALTER TABLE ... ADD COLUMN`` (nullable, no default), not a batch
    # operation: a SQLite batch could rebuild ``match_reports``, and dropping
    # the old table would fire ``ON DELETE CASCADE`` on every
    # ``tournament_matches.match_report_id`` that references it.
    for column in _COLUMNS:
        op.add_column("match_reports", sa.Column(column, sa.Text(), nullable=True))

    reports = sa.table(
        "match_reports",
        sa.column("id", sa.Integer),
        sa.column("customization", sa.JSON),
        *(sa.column(column, sa.Text) for column in _COLUMNS),
    )
    connection = op.get_bind()
    fill = (
        sa.update(reports)
        .where(reports.c.id == sa.bindparam("row_id"))
        .values({column: sa.bindparam(column) for column in _COLUMNS})
    )
    last_id = 0
    while True:
        rows = connection.execute(
            sa.select(reports.c.id, reports.c.customization)
            .where(reports.c.id > last_id)
            .order_by(reports.c.id)
            .limit(_BATCH)
        ).all()
        if not rows:
            break
        last_id = rows[-1].id
        params = []
        for row in rows:
            names = {team: _stored_name(row.customization, team) for team in (1, 2)}
            if names[1] is None and names[2] is None:
                continue  # the new columns are already NULL
            params.append({
                "row_id": row.id,
                "team_1_name": names[1],
                "team_2_name": names[2],
                "team_1_key": _search_key(names[1]),
                "team_2_key": _search_key(names[2]),
            })
        if params:
            connection.execute(fill, params)


def downgrade() -> None:
    connection = op.get_bind()
    sqlite = connection.dialect.name == "sqlite"
    if sqlite:
        # Dropping a column rebuilds the table on SQLite. Disable FK actions
        # for that structural copy (as 0007 does) so tournaments keep their
        # matches; the copied report ids keep every reference valid.
        connection.exec_driver_sql("PRAGMA foreign_keys=OFF")
    with op.batch_alter_table("match_reports") as batch:
        for column in _COLUMNS:
            batch.drop_column(column)
    if sqlite:
        connection.exec_driver_sql("PRAGMA foreign_keys=ON")
