"""add player rosters (a user's private player lists per team)

Revision ID: 0012_player_rosters
Revises: 0011_match_report_team_names
Create Date: 2026-12-22
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0012_player_rosters"
down_revision: str | None = "0011_match_report_team_names"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "player_rosters",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("team_id", sa.Integer(), nullable=True),
        sa.Column("team_name", sa.String(length=120), nullable=False),
        sa.Column("category", sa.String(length=60), nullable=False),
        sa.Column("enabled", sa.Boolean(), nullable=False),
        sa.Column(
            "created_at", sa.DateTime(timezone=True),
            server_default=sa.func.now(), nullable=False,
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True),
            server_default=sa.func.now(), nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["user_id"], ["users.id"],
            name="fk_player_rosters_user_id_users", ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["team_id"], ["teams.id"],
            name="fk_player_rosters_team_id_teams", ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_player_rosters"),
        # Never reuse a deleted roster's id: boards refer to it.
        sqlite_autoincrement=True,
    )
    op.create_index("ix_player_rosters_user_id", "player_rosters", ["user_id"])
    op.create_index("ix_player_rosters_team_id", "player_rosters", ["team_id"])

    op.create_table(
        "roster_players",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("roster_id", sa.Integer(), nullable=False),
        sa.Column("number", sa.Integer(), nullable=False),
        sa.Column("name", sa.String(length=80), nullable=False),
        sa.Column("position", sa.String(length=16), nullable=True),
        sa.Column("available", sa.Boolean(), nullable=False),
        sa.ForeignKeyConstraint(
            ["roster_id"], ["player_rosters.id"],
            name="fk_roster_players_roster_id_player_rosters", ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_roster_players"),
        # Never reuse a removed player's id: recorded points refer to it.
        sqlite_autoincrement=True,
    )
    op.create_index("ix_roster_players_roster_id", "roster_players", ["roster_id"])


def downgrade() -> None:
    op.drop_table("roster_players")
    op.drop_table("player_rosters")
