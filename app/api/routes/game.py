"""POST /game/* — game actions (points, sets, timeouts, serve, reset).

Every handler hands ``GameService`` to ``run_in_threadpool``: the action
path writes the overlay state to disk, persists session meta and submits
background work to the bounded overlay executor, whose backpressure
blocks until a slot frees. None of that may run on the event-loop
thread — see ``app/overlay_executor.py`` and the "Do not block the event
loop" pitfall in AGENTS.md. ``get_mutation_session`` still holds the
board's asyncio lock across the hop, so mutations stay serialized.
"""

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session
from starlette.concurrency import run_in_threadpool

from app import rosters_service
from app.api import action_log
from app.api.dependencies import get_mutation_session
from app.api.game_service import GameService
from app.api.schemas import (
    ActionResponse,
    AddPointRequest,
    AmendPointRequest,
    PlayerTag,
    ServeRequest,
    SetScoreRequest,
    SetSetsRequest,
    TeamActionRequest,
)
from app.api.session_manager import GameSession
from app.db.engine import get_db
from app.overlay_key import split_skey

router = APIRouter()

PLAYER_NOT_RECORDED = "Player not found in the roster. The point was recorded without a player."
PLAYER_NOT_FOUND = "Player not found in the roster. The point was not changed."
POINT_NOT_FOUND = "That point is no longer in the match."


def _tag_side(team: int, point_type: str | None) -> int:
    """The team a tagged player belongs to: an error is made by the side that
    loses the point."""
    return 3 - team if point_type == "opp_error" else team


def _player_tag(db: Session, session: GameSession, side: int, player_id: int) -> PlayerTag | None:
    owner_id, _oid = split_skey(session.skey)
    return rosters_service.player_tag(db, owner_id, session.roster_ids[side], player_id)


@router.post(
    "/game/add-point",
    response_model=ActionResponse,
)
async def add_point(req: AddPointRequest,
                    session: GameSession = Depends(get_mutation_session),
                    db: Session = Depends(get_db, scope="function")) -> ActionResponse:
    return await run_in_threadpool(_add_point, req, session, db)


def _add_point(req: AddPointRequest, session: GameSession, db: Session) -> ActionResponse:
    player = None
    if req.player_id is not None and not req.undo:
        side = _tag_side(req.team, req.point_type)
        player = _player_tag(db, session, side, req.player_id)
    result = GameService.add_point(
        session, req.team, req.undo,
        point_type=req.point_type, error_type=req.error_type, player=player,
    )
    # The rally was played either way: a player who has just left the roster
    # must not cost the operator the point.
    if result.success and req.player_id is not None and not req.undo and player is None:
        result.message = PLAYER_NOT_RECORDED
    return result


@router.post(
    "/game/amend-point",
    response_model=ActionResponse,
    summary="Correct how a recorded point was won, or by whom",
)
async def amend_point(req: AmendPointRequest,
                      session: GameSession = Depends(get_mutation_session),
                      db: Session = Depends(get_db, scope="function")) -> ActionResponse:
    """Replace the tags of a point of the current match; the score stays.

    Works until the board is reset, so also once the match is over: its
    archived report is corrected too. Answers ``success: false`` and changes
    nothing when the point was undone or the player is not in the roster.
    """
    return await run_in_threadpool(_amend_point, req, session, db)


def _amend_point(req: AmendPointRequest, session: GameSession, db: Session) -> ActionResponse:
    point = action_log.find_point(session.oid, req.ts)
    if point is None:
        return ActionResponse(success=False, message=POINT_NOT_FOUND)
    params = point["params"]
    side = _tag_side(params["team"], req.point_type)
    player = None
    if req.player_id is not None:
        player = _player_tag(db, session, side, req.player_id)
        if player is None:
            return ActionResponse(success=False, message=PLAYER_NOT_FOUND)
    elif (
        "player_id" not in req.model_fields_set
        and req.point_type is not None
        and side == _tag_side(params["team"], params.get("point_type"))
    ):
        player = params.get("player")
    return GameService.amend_point(session, req.ts, req.point_type, req.error_type, player)


@router.post(
    "/game/add-set",
    response_model=ActionResponse,
)
async def add_set(req: TeamActionRequest,
                  session: GameSession = Depends(get_mutation_session)) -> ActionResponse:
    return await run_in_threadpool(GameService.add_set, session, req.team, req.undo)


@router.post(
    "/game/add-timeout",
    response_model=ActionResponse,
)
async def add_timeout(req: TeamActionRequest,
                      session: GameSession = Depends(get_mutation_session)) -> ActionResponse:
    return await run_in_threadpool(GameService.add_timeout, session, req.team, req.undo)


@router.post(
    "/game/change-serve",
    response_model=ActionResponse,
)
async def change_serve(req: ServeRequest,
                       session: GameSession = Depends(get_mutation_session)) -> ActionResponse:
    return await run_in_threadpool(GameService.change_serve, session, req.team)


@router.post(
    "/game/set-score",
    response_model=ActionResponse,
)
async def set_score(req: SetScoreRequest,
                    session: GameSession = Depends(get_mutation_session)) -> ActionResponse:
    return await run_in_threadpool(
        GameService.set_score, session, req.team, req.set_number, req.value,
    )


@router.post(
    "/game/set-sets",
    response_model=ActionResponse,
)
async def set_sets(req: SetSetsRequest,
                   session: GameSession = Depends(get_mutation_session)) -> ActionResponse:
    return await run_in_threadpool(GameService.set_sets_value, session, req.team, req.value)


@router.post(
    "/game/reset",
    response_model=ActionResponse,
)
async def reset_game(session: GameSession = Depends(get_mutation_session)) -> ActionResponse:
    return await run_in_threadpool(GameService.reset, session)


@router.post(
    "/game/start-match",
    response_model=ActionResponse,
    summary="Arm the match-start timer without scoring a point",
)
async def start_match(session: GameSession = Depends(get_mutation_session)) -> ActionResponse:
    """Stamps ``match_started_at`` with the current wallclock if the
    match isn't already armed. Idempotent — a second call leaves the
    original anchor in place. The HUD timer / report duration / undo
    flow all read this field downstream.
    """
    return await run_in_threadpool(GameService.start_match, session)


@router.post(
    "/game/undo",
    response_model=ActionResponse,
    summary="Reverse the most recent undoable action",
)
async def undo_last(session: GameSession = Depends(get_mutation_session)) -> ActionResponse:
    """Pops the most recent forward ``add_point`` / ``add_set`` /
    ``add_timeout`` from the audit log and applies the inverse via
    ``undo=True``. Returns ``success=false`` with message
    ``"Nothing to undo."`` when the log has no eligible entry.
    """
    return await run_in_threadpool(GameService.undo_last, session)
