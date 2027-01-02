"""GET /matches, /matches/{match_id} — read the caller's archived matches.

Archives are stored per-user (keyed by ``<user_id>:<oid>``); these routes
scope every listing/lookup to the authenticated user and present the
human-facing ``oid`` (never the internal storage key) in responses.
"""

import dataclasses
import datetime
import math
import time
from typing import Any, Literal
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session
from starlette.concurrency import run_in_threadpool

from app import tournaments_service
from app.api import match_archive
from app.api.game_service import GameService
from app.api.match_rules import MatchMode
from app.api.schemas import MatchDateRequest, MatchVideoRequest, MatchVideoResponse
from app.api.session_manager import SessionManager
from app.auth.dependencies import require_user
from app.db.engine import get_db
from app.db.models.user import User
from app.match_report.signing import make_signed_query
from app.match_report.video import video_moments
from app.overlay_key import make_skey
from app.overlay_lifecycle import OverlayLifecycleBusy, overlay_lifecycle_gate
from app.video_timing import video_player_default

router = APIRouter()

MatchSort = Literal["ended", "duration"]
SortDirection = Literal["asc", "desc"]


class BulkDeleteMatchesRequest(BaseModel):
    match_ids: list[str] = Field(min_length=1, max_length=100)


class BulkDeleteMatchesResponse(BaseModel):
    requested: int
    deleted: int


def _owns(skey: object, user: User) -> bool:
    return isinstance(skey, str) and skey.startswith(f"{user.id}:")


def _require_owned(match_id: str, user: User) -> None:
    """404 unless *match_id* exists and belongs to *user*.

    Reads only ``match_reports.user_id`` — routes that never touch the snapshot
    must not drag ``final_state``, ``customization`` and the entire
    ``audit_log`` JSON column across the wire just to compare an integer.
    """
    if match_archive.owner_user_id(match_id) != user.id:
        raise HTTPException(status_code=404, detail="Match not found.")


MAX_ENDED_RANGES = 62


class MatchFacets(BaseModel):
    modes: list[MatchMode]
    teams: list[str]


def _ended_ranges(raw: list[str] | None) -> tuple[tuple[float, float], ...]:
    """Parse repeated ``ended_in=<from>,<to>`` values; 422 on a bad one."""
    if not raw:
        return ()
    if len(raw) > MAX_ENDED_RANGES:
        raise HTTPException(
            status_code=422, detail=f"At most {MAX_ENDED_RANGES} ended_in ranges.",
        )
    ranges: list[tuple[float, float]] = []
    for value in raw:
        parts = value.split(",")
        try:
            start, end = (float(part) for part in parts)
        except ValueError as exc:
            raise HTTPException(
                status_code=422, detail="ended_in must be '<from>,<to>' in Unix seconds.",
            ) from exc
        if not (math.isfinite(start) and math.isfinite(end)) or start >= end:
            raise HTTPException(
                status_code=422, detail="Each ended_in range needs from < to.",
            )
        ranges.append((start, end))
    return tuple(ranges)


def _scope(user: User, oid: str | None) -> dict[str, Any]:
    """Archive scope arguments: one overlay of the caller's, or all of them.

    A provided ``oid`` becomes the caller's own storage key (the archive fails
    *closed* on a malformed one); without it the ``user_id`` predicate goes
    into SQL. Either way only rows of this user can come back.
    """
    return {"oid": make_skey(user.id, oid) if oid else None, "user_id": None if oid else user.id}


def match_filter(
    mode: MatchMode | None = Query(None, description="Filter by match mode"),
    not_in_tournament: int | None = Query(
        None, ge=1, le=tournaments_service.MAX_ID,
        description="Leave out the matches already in this tournament of the caller's",
    ),
    tournament_id: int | None = Query(
        None, ge=1, le=tournaments_service.MAX_ID,
        description="Only the matches in this tournament of the caller's",
    ),
    no_tournament: bool = Query(
        False, description="Only the matches that are in no tournament at all",
    ),
    # No ``max_length``: a term longer than any team name matches nothing
    # (the archive decides), it is not a malformed request.
    team: str | None = Query(None, description="Case-insensitive part of either team's name"),
    user: User = Depends(require_user),
    db: Session = Depends(get_db, scope="function"),
) -> match_archive.MatchFilter:
    """The filters ``/matches`` and ``/matches/days`` share, validated.

    A tournament named here must be one of the caller's own (404 otherwise),
    so the membership filters can only narrow the caller's listing.
    """
    if no_tournament and tournament_id is not None:
        raise HTTPException(
            status_code=422,
            detail="no_tournament and tournament_id cannot be combined.",
        )
    for tid in (not_in_tournament, tournament_id):
        if tid is not None:
            tournaments_service.get_tournament(db, user.id, tid)
    return match_archive.MatchFilter(
        mode=mode,
        not_in_tournament=not_in_tournament,
        tournament_id=tournament_id,
        no_tournament=no_tournament,
        team=team,
    )


def listing_filter(
    ended_from: float | None = Query(None, description="Inclusive Unix-seconds end time"),
    ended_to: float | None = Query(None, description="Exclusive Unix-seconds end time"),
    ended_in: list[str] | None = Query(
        None,
        description="Repeatable '<from>,<to>' Unix-seconds window (from inclusive, "
        "to exclusive); a match in any of them is kept",
    ),
    base: match_archive.MatchFilter = Depends(match_filter),
) -> match_archive.MatchFilter:
    """:func:`match_filter` plus the end-time bounds only the list takes."""
    if ended_from is not None and ended_to is not None and ended_from >= ended_to:
        raise HTTPException(status_code=422, detail="ended_from must be less than ended_to.")
    return dataclasses.replace(
        base, ended_from=ended_from, ended_to=ended_to, ended_in=_ended_ranges(ended_in),
    )


@router.get("/matches", summary="List the caller's archived matches")
def list_matches(
    oid: str | None = Query(None, description="Filter to a single overlay id"),
    sort: MatchSort = Query("ended", description="Summary column to sort"),
    direction: SortDirection = Query("desc", description="Sort direction"),
    limit: int = Query(20, ge=1, le=100, description="Page size"),
    offset: int = Query(0, ge=0, description="Rows to skip (newest first)"),
    filters: match_archive.MatchFilter = Depends(listing_filter),
    user: User = Depends(require_user),
    db: Session = Depends(get_db, scope="function"),
) -> dict[str, Any]:
    """Return one filtered/sorted page of the caller's archived matches.

    ``count`` is the total in scope (not the page length), so a client can
    page with ``offset``/``limit`` until it has everything.
    """
    scope = _scope(user, oid)
    raw = match_archive.list_matches(
        **scope, filters=filters, limit=limit, offset=offset, sort=sort, direction=direction,
    )
    total = match_archive.count_matches(**scope, filters=filters)
    # The scope above already limits SQL to this user; ``_owns`` re-checks
    # every row unconditionally (defense in depth).
    summaries = [s for s in raw if _owns(s.get("oid"), user)]
    # Which tournaments each listed match belongs to, so the Reports page can
    # show membership without one request per row.
    memberships = tournaments_service.tournaments_for_matches(
        db, user.id, [s["match_id"] for s in summaries],
    )
    return {
        "count": total,
        "matches": [
            {**match_archive.present_summary(s), "tournaments": memberships.get(s["match_id"], [])}
            for s in summaries
        ],
        "limit": limit,
        "offset": offset,
        "sort": sort,
        "direction": direction,
    }


@router.get("/matches/days", summary="List local calendar days containing matches")
def list_match_days(
    oid: str | None = Query(None, description="Filter to a single overlay id"),
    timezone: str = Query("UTC", alias="tz", min_length=1, max_length=64),
    filters: match_archive.MatchFilter = Depends(match_filter),
    user: User = Depends(require_user),
) -> dict[str, list[str]]:
    """Return distinct local ``YYYY-MM-DD`` keys without loading report JSON.

    The browser sends its IANA timezone, so historical dates honour the offset
    (and daylight-saving rule) that applied when each match ended.
    """
    try:
        zone = ZoneInfo(timezone)
    except (ZoneInfoNotFoundError, ValueError) as exc:
        raise HTTPException(status_code=422, detail="Unknown timezone.") from exc
    times = match_archive.list_match_times(**_scope(user, oid), filters=filters)
    days = sorted({
        datetime.datetime.fromtimestamp(ts, zone).date().isoformat()
        for ts in times
    }, reverse=True)
    return {"days": days}


@router.get(
    "/matches/facets",
    response_model=MatchFacets,
    summary="Match modes and team names present in the caller's archive",
)
def match_facets(
    oid: str | None = Query(None, description="Limit to a single overlay id"),
    user: User = Depends(require_user),
) -> MatchFacets:
    """What the report filters can offer: only the modes that actually occur
    (so a single-mode archive needs no mode filter) and the team names to
    suggest. Not narrowed by the other filters, so the choices stay put."""
    return MatchFacets.model_validate(match_archive.list_facets(**_scope(user, oid)))


@router.post(
    "/matches/bulk-delete",
    response_model=BulkDeleteMatchesResponse,
    summary="Delete several of the caller's archived matches",
)
def bulk_delete_matches(
    body: BulkDeleteMatchesRequest,
    user: User = Depends(require_user),
) -> BulkDeleteMatchesResponse:
    deleted = match_archive.delete_matches_for_user(user.id, body.match_ids)
    return BulkDeleteMatchesResponse(requested=len(body.match_ids), deleted=deleted)


@router.get("/matches/{match_id}", summary="Full archived match snapshot")
def get_match(
    match_id: str,
    user: User = Depends(require_user),
) -> dict[str, Any]:
    payload = match_archive.load_match(match_id)
    if payload is None or not _owns(payload.get("oid"), user):
        raise HTTPException(status_code=404, detail="Match not found.")
    return match_archive.present_summary(payload)


@router.get(
    "/matches/{match_id}/video",
    response_model=MatchVideoResponse,
    # A ``player`` nobody has chosen yet is left out, not ``null``.
    response_model_exclude_unset=True,
    summary="The video of one of the caller's matches, and what editing it needs",
)
def get_match_video(match_id: str, user: User = Depends(require_user)) -> MatchVideoResponse:
    found = match_archive.load_owned_match(user.id, match_id)
    if found is None:
        raise HTTPException(status_code=404, detail="Match not found.")
    summary, payload = found
    return MatchVideoResponse(
        match=summary,
        video_url=payload["video_url"],
        video_timing=payload["video_timing"],
        last_format=match_archive.last_video_time_format(user.id),
        player_default=video_player_default(),
        **video_moments(payload),
    )


@router.patch(
    "/matches/{match_id}",
    status_code=204,
    summary="Edit the video of one of the caller's matches",
)
async def update_match(
    match_id: str, body: MatchVideoRequest, user: User = Depends(require_user),
) -> None:
    """Set or remove (``null``) the public video link shown in the report, and
    how to open that video at each point (``video_timing``)."""
    skey = await run_in_threadpool(_save_video, match_id, body, user)
    # The match may still be on its board (finished, not reset yet). A board
    # that is not loaded reads the link from the report when it opens.
    try:
        lease = overlay_lifecycle_gate.begin_use(skey)
    except OverlayLifecycleBusy:
        return  # The board is being deleted.
    try:
        session = SessionManager.peek(skey)
        if session is not None:
            async with session.lock:
                await run_in_threadpool(
                    GameService.sync_report_video_url, session, match_id,
                )
    finally:
        lease.release()


def _save_video(match_id: str, body: MatchVideoRequest, user: User) -> str:
    """Store the video and return the storage key of the match's board."""
    skey = match_archive.set_video(
        user.id, match_id, body.video_url, body.video_timing,
        keep_timing="video_timing" not in body.model_fields_set,
    )
    if skey is None:
        raise HTTPException(status_code=404, detail="Match not found.")
    return skey


@router.put(
    "/matches/{match_id}/date",
    status_code=204,
    summary="Change when one of the caller's matches was played",
)
def set_match_date(
    match_id: str, body: MatchDateRequest, user: User = Depends(require_user),
) -> None:
    """Move the whole report to a new start time: its end and the time of each
    point move with it."""
    if not match_archive.set_start(user.id, match_id, body.started_at):
        raise HTTPException(status_code=404, detail="Match not found.")


@router.delete("/matches/{match_id}", status_code=204, summary="Delete one of the caller's matches")
def delete_match(match_id: str, user: User = Depends(require_user)) -> None:
    _require_owned(match_id, user)
    match_archive.delete_match(match_id)


@router.post("/matches/{match_id}/sign-url", summary="Mint a shareable signed report URL")
def sign_match_url(
    match_id: str,
    request: Request,
    ttl_seconds: int | None = Query(None, description="URL lifetime in seconds."),
    user: User = Depends(require_user),
) -> dict[str, str | int]:
    """Return a short-lived capability URL for the caller's own match report.

    The URL embeds an HMAC signature (key: MATCH_REPORT_SIGNING_SECRET),
    so it can be shared without the recipient signing in. Only the report's
    owner may mint one.
    """
    _require_owned(match_id, user)
    signed = make_signed_query(match_id, ttl_seconds)
    if signed is None:  # pragma: no cover - startup always provisions a key
        raise HTTPException(status_code=503, detail="Report signing is unavailable.")
    base = str(request.base_url).rstrip("/")
    return {
        "url": f"{base}/match/{match_id}/report?exp={signed['exp']}&sig={signed['sig']}",
        "expires_at": signed["expires_at"],
        "expires_in": max(0, signed["expires_at"] - int(time.time())),
    }
