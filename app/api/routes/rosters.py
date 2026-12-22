"""Player rosters API — the caller's private player lists per team.

- ``GET  /api/v1/my/rosters``       list them, with their players
- ``POST /api/v1/my/rosters``       create one for a visible team
- ``PATCH /api/v1/my/rosters/{id}`` edit it (``players`` replaces the list)
- ``DELETE /api/v1/my/rosters/{id}``
- ``GET  /api/v1/my/rosters/{id}/stats`` its matches, with who did what
- ``GET  /api/v1/board/rosters``    what a board can choose, and what it uses
- ``PUT  /api/v1/board/rosters``    choose the roster of each team (per overlay)
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, Response
from sqlalchemy.orm import Session

from app import roster_stats_service, rosters_service
from app.api.dependencies import get_mutation_session, get_session
from app.api.pagination import PAGINATED_RESPONSES, Page, PageDep, with_total
from app.api.schemas import (
    ActionResponse,
    BoardRosterOption,
    BoardRostersOut,
    BoardRostersRequest,
    RosterCreateRequest,
    RosterOut,
    RosterStatsOut,
    RosterUpdateRequest,
    RowId,
)
from app.api.session_manager import GameSession
from app.auth.dependencies import require_user
from app.db.engine import get_db
from app.db.models.user import User
from app.overlay_key import split_skey

router = APIRouter()


@router.get("/my/rosters", response_model=list[RosterOut], responses=PAGINATED_RESPONSES)
def list_my_rosters(
    response: Response,
    user: User = Depends(require_user),
    db: Session = Depends(get_db, scope="function"),
    page: Page = PageDep,
) -> list[RosterOut]:
    with_total(response, rosters_service.count_rosters(db, user.id))
    rows = rosters_service.list_rosters(db, user.id, limit=page.limit, offset=page.offset)
    return [RosterOut.of(r) for r in rows]


@router.post("/my/rosters", response_model=RosterOut, status_code=201)
def create_my_roster(
    body: RosterCreateRequest,
    user: User = Depends(require_user),
    db: Session = Depends(get_db, scope="function"),
) -> RosterOut:
    """Create a roster for a global team or one of the caller's custom teams."""
    return RosterOut.of(rosters_service.create_roster(
        db,
        user.id,
        body.team_id,
        category=body.category,
        enabled=body.enabled,
        players=body.players,
    ))


@router.patch("/my/rosters/{roster_id}", response_model=RosterOut)
def update_my_roster(
    roster_id: RowId,
    body: RosterUpdateRequest,
    user: User = Depends(require_user),
    db: Session = Depends(get_db, scope="function"),
) -> RosterOut:
    return RosterOut.of(rosters_service.update_roster(
        db,
        user.id,
        roster_id,
        team_id=body.team_id,
        category=body.category,
        enabled=body.enabled,
        players=body.players,
    ))


@router.delete("/my/rosters/{roster_id}")
def delete_my_roster(
    roster_id: RowId,
    user: User = Depends(require_user),
    db: Session = Depends(get_db, scope="function"),
) -> dict[str, bool]:
    rosters_service.delete_roster(db, user.id, roster_id)
    return {"ok": True}


@router.get("/my/rosters/{roster_id}/stats", response_model=RosterStatsOut)
def my_roster_stats(
    roster_id: RowId,
    user: User = Depends(require_user),
    db: Session = Depends(get_db, scope="function"),
) -> RosterStatsOut:
    """The archived matches the roster was used in, with each player's tally."""
    return roster_stats_service.roster_stats(db, user.id, roster_id)


# ---- board (any board credential; always the board owner's rosters) --------


@router.get("/board/rosters", response_model=BoardRostersOut)
def board_rosters(
    session: GameSession = Depends(get_session),
    db: Session = Depends(get_db, scope="function"),
) -> BoardRostersOut:
    owner_id, _oid = split_skey(session.skey)

    def chosen(team: int) -> RosterOut | None:
        roster = rosters_service.board_roster(db, owner_id, session.roster_ids[team])
        return RosterOut.of(roster) if roster is not None else None

    return BoardRostersOut(
        options=[
            BoardRosterOption(id=r.id, team_name=r.display_team_name, category=r.category)
            for r in rosters_service.board_options(db, owner_id)
        ],
        team_1=chosen(1),
        team_2=chosen(2),
    )


@router.put("/board/rosters", response_model=ActionResponse)
def set_board_rosters(
    body: BoardRostersRequest,
    session: GameSession = Depends(get_mutation_session),
    db: Session = Depends(get_db, scope="function"),
) -> ActionResponse:
    """Choose which player roster each team uses, or none."""
    from app.api.game_service import GameService

    owner_id, _oid = split_skey(session.skey)
    chosen: dict[int, int | None] = {}
    for team, field in ((1, "team_1"), (2, "team_2")):
        if field not in body.model_fields_set:
            continue
        roster_id: int | None = getattr(body, field)
        if roster_id is not None:
            roster = rosters_service.board_roster(db, owner_id, roster_id)
            # One without a team is not on offer, only kept where in use.
            if roster is None or (
                roster.team_id is None and session.roster_ids[team] != roster_id
            ):
                raise rosters_service.RosterNotFoundError("Roster not found.")
        chosen[team] = roster_id
    return GameService.set_rosters(session, chosen)
