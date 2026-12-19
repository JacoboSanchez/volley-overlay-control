"""add tournaments (shareable collections of match reports)

Revision ID: 0008_tournaments
Revises: 0007_user_storage_namespace
Create Date: 2026-12-14
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0008_tournaments"
down_revision: str | None = "0007_user_storage_namespace"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "tournaments",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("name", sa.String(length=120), nullable=False),
        sa.Column("share_token", sa.String(length=64), nullable=False),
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
            name="fk_tournaments_user_id_users", ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_tournaments"),
        sa.UniqueConstraint("share_token", name="uq_tournaments_share_token"),
    )
    op.create_index("ix_tournaments_user_id", "tournaments", ["user_id"])

    op.create_table(
        "tournament_phases",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("tournament_id", sa.Integer(), nullable=False),
        sa.Column("name", sa.String(length=60), nullable=False),
        sa.Column("position", sa.Integer(), nullable=False),
        sa.ForeignKeyConstraint(
            ["tournament_id"], ["tournaments.id"],
            name="fk_tournament_phases_tournament_id_tournaments",
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_tournament_phases"),
        sa.UniqueConstraint(
            "tournament_id", "name", name="uq_tournament_phases_tournament_id_name",
        ),
    )
    op.create_index(
        "ix_tournament_phases_tournament_id", "tournament_phases", ["tournament_id"],
    )

    op.create_table(
        "tournament_matches",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("tournament_id", sa.Integer(), nullable=False),
        sa.Column("match_report_id", sa.Integer(), nullable=False),
        sa.Column("phase_id", sa.Integer(), nullable=True),
        sa.ForeignKeyConstraint(
            ["phase_id"], ["tournament_phases.id"],
            name="fk_tournament_matches_phase_id_tournament_phases",
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["tournament_id"], ["tournaments.id"],
            name="fk_tournament_matches_tournament_id_tournaments",
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["match_report_id"], ["match_reports.id"],
            name="fk_tournament_matches_match_report_id_match_reports",
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_tournament_matches"),
        sa.UniqueConstraint(
            "tournament_id", "match_report_id",
            name="uq_tournament_matches_tournament_id_match_report_id",
        ),
    )
    op.create_index(
        "ix_tournament_matches_tournament_id", "tournament_matches", ["tournament_id"],
    )
    op.create_index(
        "ix_tournament_matches_match_report_id",
        "tournament_matches", ["match_report_id"],
    )

    op.create_index(
        "ix_tournament_matches_phase_id", "tournament_matches", ["phase_id"],
    )

    op.create_table(
        "tournament_auto_add",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("tournament_id", sa.Integer(), nullable=False),
        sa.Column("oid", sa.String(length=64), nullable=False),
        sa.ForeignKeyConstraint(
            ["tournament_id"], ["tournaments.id"],
            name="fk_tournament_auto_add_tournament_id_tournaments",
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_tournament_auto_add"),
        sa.UniqueConstraint(
            "tournament_id", "oid", name="uq_tournament_auto_add_tournament_id_oid",
        ),
    )
    op.create_index(
        "ix_tournament_auto_add_tournament_id", "tournament_auto_add", ["tournament_id"],
    )


def downgrade() -> None:
    op.drop_table("tournament_auto_add")
    op.drop_table("tournament_matches")
    op.drop_table("tournament_phases")
    op.drop_table("tournaments")
