"""Tournaments — named, shareable collections of archived match reports.

A tournament belongs to one user and may hold matches from any of that user's
overlays. Its ``share_token`` is an unguessable capability: whoever holds it
can list the tournament's matches at ``/tournament/{share_token}`` and read
exactly those reports — nothing else in the account. The token is permanent
until the owner regenerates it (which revokes the old link) or deletes the
tournament.

A tournament may define ordered **phases** (``TournamentPhase`` — "Group
stage", "Semi-final", "Final", ...). Each member match is in at most one phase
(``TournamentMatch.phase_id``); deleting a phase leaves its matches in the
tournament, unassigned.

``TournamentAutoAdd`` names the overlays whose newly archived matches join the
tournament automatically. It stores the bare ``oid`` string, like
``match_reports.oid``, so it needs no foreign key to ``user_overlays``. Those
matches are filed under the phase flagged ``auto_add_target``, if any.
"""

from __future__ import annotations

from sqlalchemy import Boolean, ForeignKey, Integer, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column
from sqlalchemy.sql.expression import false

from app.db.base import Base, TimestampMixin


class Tournament(Base, TimestampMixin):
    __tablename__ = "tournaments"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True,
    )
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    share_token: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)


class TournamentPhase(Base):
    __tablename__ = "tournament_phases"
    __table_args__ = (
        UniqueConstraint(
            "tournament_id", "name", name="uq_tournament_phases_tournament_id_name",
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    tournament_id: Mapped[int] = mapped_column(
        ForeignKey("tournaments.id", ondelete="CASCADE"), nullable=False, index=True,
    )
    name: Mapped[str] = mapped_column(String(60), nullable=False)
    # Display order within the tournament (0-based, dense after every save).
    position: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    # A group-stage phase gets a standings table on the public page.
    is_group: Mapped[bool] = mapped_column(
        Boolean, default=False, server_default=false(), nullable=False,
    )
    # At most one phase per tournament decides its winner (enforced by the
    # service): the winner of its match, or the standings leader when the
    # phase is also a group stage.
    decides_winner: Mapped[bool] = mapped_column(
        Boolean, default=False, server_default=false(), nullable=False,
    )
    # At most one phase per tournament (enforced by the service) receives the
    # matches that join automatically; with none they arrive unassigned.
    auto_add_target: Mapped[bool] = mapped_column(
        Boolean, default=False, server_default=false(), nullable=False,
    )


class TournamentMatch(Base):
    __tablename__ = "tournament_matches"
    __table_args__ = (
        UniqueConstraint(
            "tournament_id", "match_report_id",
            name="uq_tournament_matches_tournament_id_match_report_id",
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    tournament_id: Mapped[int] = mapped_column(
        ForeignKey("tournaments.id", ondelete="CASCADE"), nullable=False, index=True,
    )
    # Cascades so deleting a report (or its overlay) drops the membership.
    match_report_id: Mapped[int] = mapped_column(
        ForeignKey("match_reports.id", ondelete="CASCADE"), nullable=False, index=True,
    )
    phase_id: Mapped[int | None] = mapped_column(
        ForeignKey("tournament_phases.id", ondelete="SET NULL"), index=True,
    )


class TournamentAutoAdd(Base):
    __tablename__ = "tournament_auto_add"
    __table_args__ = (
        UniqueConstraint(
            "tournament_id", "oid", name="uq_tournament_auto_add_tournament_id_oid",
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    tournament_id: Mapped[int] = mapped_column(
        ForeignKey("tournaments.id", ondelete="CASCADE"), nullable=False, index=True,
    )
    oid: Mapped[str] = mapped_column(String(64), nullable=False)
