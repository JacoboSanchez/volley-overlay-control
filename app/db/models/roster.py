"""Player rosters — a user's private player lists for a team.

A roster belongs to a user, not to the team it lists: any user can keep
rosters for a global catalog team without touching the shared entry, and
nobody else sees them. ``category`` is a free label ("U16", "Senior"), so one
team can have several.

Rosters outlive their team. Deleting the team only clears ``team_id``;
``team_name`` keeps its last name so the owner can recognise the roster and
move it to another team.
"""

from __future__ import annotations

from typing import Any

from sqlalchemy import Boolean, Connection, ForeignKey, Integer, String, event, update
from sqlalchemy.orm import Mapped, Mapper, mapped_column, relationship

from app.db.base import Base, TimestampMixin
from app.db.models.team import Team


class PlayerRoster(Base, TimestampMixin):
    __tablename__ = "player_rosters"
    # Boards keep the id of the roster they use: never reuse a deleted one.
    __table_args__ = {"sqlite_autoincrement": True}

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True,
    )
    # Null once the team was deleted.
    team_id: Mapped[int | None] = mapped_column(
        ForeignKey("teams.id", ondelete="SET NULL"), index=True,
    )
    # The team's name when it was assigned, refreshed when the team is
    # deleted. While the team exists, read ``display_team_name`` instead.
    team_name: Mapped[str] = mapped_column(String(120), nullable=False)
    category: Mapped[str] = mapped_column(String(60), default="", nullable=False)
    # Whether the board asks which of these players was involved in a point.
    enabled: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)

    team: Mapped[Team | None] = relationship(lazy="joined")
    players: Mapped[list[RosterPlayer]] = relationship(
        back_populates="roster",
        cascade="all, delete-orphan",
        passive_deletes=True,
        order_by="[RosterPlayer.number, RosterPlayer.id]",
        lazy="selectin",
    )

    @property
    def display_team_name(self) -> str:
        return self.team.name if self.team is not None else self.team_name


class RosterPlayer(Base):
    __tablename__ = "roster_players"
    # Recorded points keep the player's id, so SQLite must not hand a removed
    # player's id to a new one (PostgreSQL never does). Keep this flag in any
    # migration that rebuilds the table.
    __table_args__ = {"sqlite_autoincrement": True}

    id: Mapped[int] = mapped_column(primary_key=True)
    roster_id: Mapped[int] = mapped_column(
        ForeignKey("player_rosters.id", ondelete="CASCADE"), nullable=False, index=True,
    )
    number: Mapped[int] = mapped_column(Integer, nullable=False)
    name: Mapped[str] = mapped_column(String(80), nullable=False)
    # One of ``app.api.schemas.PLAYER_POSITIONS``, or null.
    position: Mapped[str | None] = mapped_column(String(16))
    # Off = not offered on the board, without losing the player.
    available: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)

    roster: Mapped[PlayerRoster] = relationship(back_populates="players")


@event.listens_for(Team, "before_delete")
def _keep_team_name(_mapper: Mapper[Any], connection: Connection, team: Team) -> None:
    """Record the team's last name on its rosters before the FK is cleared."""
    connection.execute(
        update(PlayerRoster)
        .where(PlayerRoster.team_id == team.id)
        .values(team_name=team.name, updated_at=PlayerRoster.updated_at)
    )
