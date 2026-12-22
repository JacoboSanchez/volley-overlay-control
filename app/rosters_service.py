"""Player rosters — a user's private, optional player lists per team.

Every function is scoped to a ``user_id``. A roster may list a global catalog
team or one of the caller's custom teams; either way the roster itself is only
ever visible to its owner (and to whoever runs the owner's boards).
"""

from __future__ import annotations

from collections.abc import Sequence

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.schemas import PlayerTag, RosterPlayerIn
from app.db.models.roster import PlayerRoster, RosterPlayer
from app.db.models.team import Team
from app.service_errors import (
    ConflictServiceError,
    NotFoundServiceError,
    ServiceError,
)

MAX_ROSTERS_PER_USER = 200


class RosterError(ServiceError):
    """A caller-fixable roster error (repeated number, blank name, ...)."""


class RosterNotFoundError(RosterError, NotFoundServiceError):
    """The roster, team or player does not exist in the caller's scope."""

    status_code = 404


class RosterConflictError(RosterError, ConflictServiceError):
    """A duplicate team + category, or the per-user cap."""

    status_code = 409


def _clean(raw: str) -> str:
    """Collapse whitespace and drop control characters (PostgreSQL rejects NUL)."""
    return " ".join("".join(c if c.isprintable() else " " for c in raw).split())


def _owned(db: Session, user_id: int, roster_id: int, *, lock: bool = False) -> PlayerRoster:
    stmt = select(PlayerRoster).where(
        PlayerRoster.id == roster_id, PlayerRoster.user_id == user_id,
    )
    if lock:
        # ``of`` keeps the row lock off the outer-joined team.
        stmt = stmt.with_for_update(of=PlayerRoster)
    row = db.execute(stmt).scalar_one_or_none()
    if row is None:
        raise RosterNotFoundError("Roster not found.")
    return row


def _visible_team(db: Session, user_id: int, team_id: int) -> Team:
    team = db.get(Team, team_id)
    if team is None or not (team.is_global or team.owner_user_id == user_id):
        raise RosterNotFoundError("Team not found.")
    return team


def _check_category_free(
    db: Session, user_id: int, team_id: int, category: str, *, exclude_id: int | None = None,
) -> None:
    """Two rosters of one team need different labels to be told apart."""
    rows = db.execute(
        select(PlayerRoster.id, PlayerRoster.category).where(
            PlayerRoster.user_id == user_id, PlayerRoster.team_id == team_id,
        )
    ).all()
    if any(r.id != exclude_id and r.category.casefold() == category.casefold() for r in rows):
        raise RosterConflictError("This team already has a roster with that category.")


def _apply_players(roster: PlayerRoster, players: Sequence[RosterPlayerIn]) -> None:
    """Make *players* the roster's whole list, keeping the ids it names.

    Ids matter: recorded points refer to them, so an edited player must stay
    the same row rather than be recreated.
    """
    numbers = [p.number for p in players]
    if len(numbers) != len(set(numbers)):
        raise RosterError("Two players cannot have the same number.")
    ids = [p.id for p in players if p.id is not None]
    if len(ids) != len(set(ids)):
        raise RosterError("A player is listed twice.")
    current = {p.id: p for p in roster.players}
    if any(player_id not in current for player_id in ids):
        raise RosterNotFoundError("Player not found in this roster.")
    result: list[RosterPlayer] = []
    for item in players:
        name = _clean(item.name)
        if not name:
            raise RosterError("Player name is required.")
        row = current[item.id] if item.id is not None else RosterPlayer()
        row.number = item.number
        row.name = name
        row.position = item.position
        row.available = item.available
        result.append(row)
    result.sort(key=lambda p: p.number)
    roster.players = result


def list_rosters(
    db: Session, user_id: int, *, limit: int | None = None, offset: int = 0,
) -> list[PlayerRoster]:
    stmt = (
        select(PlayerRoster)
        .outerjoin(Team, PlayerRoster.team_id == Team.id)
        .where(PlayerRoster.user_id == user_id)
        .order_by(
            func.coalesce(Team.name, PlayerRoster.team_name),
            PlayerRoster.category,
            PlayerRoster.id,
        )
        .offset(offset)
    )
    if limit is not None:
        stmt = stmt.limit(limit)
    return list(db.execute(stmt).scalars().all())


def count_rosters(db: Session, user_id: int) -> int:
    return int(db.execute(
        select(func.count()).select_from(PlayerRoster).where(PlayerRoster.user_id == user_id)
    ).scalar_one())


def get_roster(db: Session, user_id: int, roster_id: int) -> PlayerRoster:
    return _owned(db, user_id, roster_id)


def create_roster(
    db: Session,
    user_id: int,
    team_id: int,
    *,
    category: str = "",
    enabled: bool = True,
    players: Sequence[RosterPlayerIn] = (),
) -> PlayerRoster:
    team = _visible_team(db, user_id, team_id)
    if count_rosters(db, user_id) >= MAX_ROSTERS_PER_USER:
        raise RosterConflictError(f"At most {MAX_ROSTERS_PER_USER} rosters are allowed.")
    category = _clean(category)
    _check_category_free(db, user_id, team.id, category)
    roster = PlayerRoster(
        user_id=user_id, team=team, team_name=team.name, category=category, enabled=enabled,
    )
    _apply_players(roster, players)
    db.add(roster)
    db.flush()
    return roster


def update_roster(
    db: Session,
    user_id: int,
    roster_id: int,
    *,
    team_id: int | None = None,
    category: str | None = None,
    enabled: bool | None = None,
    players: Sequence[RosterPlayerIn] | None = None,
) -> PlayerRoster:
    """Edit a roster. Only provided fields change; *players* replaces the list."""
    roster = _owned(db, user_id, roster_id, lock=True)
    team = roster.team if team_id is None else _visible_team(db, user_id, team_id)
    new_category = roster.category if category is None else _clean(category)
    if team is not None and (team_id is not None or category is not None):
        _check_category_free(db, user_id, team.id, new_category, exclude_id=roster.id)
    if team_id is not None and team is not None:
        roster.team = team
        roster.team_name = team.name
    roster.category = new_category
    if enabled is not None:
        roster.enabled = enabled
    if players is not None:
        _apply_players(roster, players)
    db.flush()
    return roster


def delete_roster(db: Session, user_id: int, roster_id: int) -> None:
    db.delete(_owned(db, user_id, roster_id))
    db.flush()


# -- boards ---------------------------------------------------------------


def board_options(db: Session, user_id: int) -> list[PlayerRoster]:
    """The rosters a board of *user_id* can use: switched on, with a team."""
    return [r for r in list_rosters(db, user_id) if r.enabled and r.team_id is not None]


def board_roster(db: Session, user_id: int, roster_id: int | None) -> PlayerRoster | None:
    """The roster a board refers to, unless it was deleted or switched off.

    It stays usable if only its team was deleted: the match goes on.
    """
    if roster_id is None:
        return None
    roster = db.get(PlayerRoster, roster_id)
    if roster is None or roster.user_id != user_id or not roster.enabled:
        return None
    return roster


def player_tag(
    db: Session, user_id: int, roster_id: int | None, player_id: int,
) -> PlayerTag | None:
    """What to record for a player of the roster a board uses, if still there.

    ``available`` is not checked: it only decides who the board offers.
    """
    roster = board_roster(db, user_id, roster_id)
    for p in roster.players if roster is not None else ():
        if p.id == player_id:
            return PlayerTag(id=p.id, number=p.number, name=p.name, roster_id=p.roster_id)
    return None


# -- team catalog replacement ---------------------------------------------


def ids_of_teams(db: Session, team_ids: Sequence[int]) -> list[int]:
    """Ids of every user's rosters that list one of *team_ids*."""
    if not team_ids:
        return []
    return list(db.execute(
        select(PlayerRoster.id).where(PlayerRoster.team_id.in_(team_ids))
    ).scalars().all())


def reattach_by_team_name(db: Session, roster_ids: Sequence[int]) -> None:
    """Point *roster_ids* at the global team that now has their team's name.

    Replacing the catalog deletes and recreates every global team, so the
    rosters lose their team even when it is still in the new catalog.
    """
    if not roster_ids:
        return
    by_name: dict[str, int] = {}
    for team_id, name in db.execute(
        select(Team.id, Team.name).where(Team.is_global.is_(True)).order_by(Team.id)
    ).all():
        by_name.setdefault(name, team_id)
    rosters = db.execute(
        select(PlayerRoster)
        .where(PlayerRoster.id.in_(roster_ids))
        .order_by(PlayerRoster.id)
        .execution_options(populate_existing=True)
    ).scalars().all()
    taken: set[tuple[int, int, str]] = set()
    for roster in rosters:
        if roster.team_id is not None or roster.team_name not in by_name:
            continue
        team_id = by_name[roster.team_name]
        # Two old teams can share a name. A second roster with the same
        # category stays without a team, for its owner to reassign.
        key = (roster.user_id, team_id, roster.category.casefold())
        if key not in taken:
            taken.add(key)
            roster.team_id = team_id
    db.flush()
