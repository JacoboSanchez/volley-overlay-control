"""GET /matches, /matches/{match_id} — read the caller's archived matches.

Archives are stored per-user (keyed by ``<user_id>:<oid>``); these routes
scope every listing/lookup to the authenticated user and present the
human-facing ``oid`` (never the internal storage key) in responses.
"""

import datetime
import time
from typing import Any, Literal
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app import tournaments_service
from app.api import match_archive
from app.auth.dependencies import require_user
from app.db.engine import get_db
from app.db.models.user import User
from app.match_report.signing import make_signed_query
from app.overlay_key import is_valid_skey, make_skey, split_skey

router = APIRouter()

MatchMode = Literal["indoor", "beach", "table_tennis"]
MatchSort = Literal["ended", "duration"]
SortDirection = Literal["asc", "desc"]


class BulkDeleteMatchesRequest(BaseModel):
    match_ids: list[str] = Field(min_length=1, max_length=100)


class BulkDeleteMatchesResponse(BaseModel):
    requested: int
    deleted: int


def _present(summary: dict[str, Any]) -> dict[str, Any]:
    """Return a copy with the storage-key ``oid`` mapped to the raw oid."""
    out = dict(summary)
    skey = out.get("oid")
    if isinstance(skey, str) and is_valid_skey(skey):
        out["oid"] = split_skey(skey)[1]
    return out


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


# Ids fit a signed 32-bit column; a larger value would only reach the
# database as an out-of-range bind (a 500 on PostgreSQL).
_MAX_ID = 2**31 - 1


def _require_own_tournament(db: Session, user: User, tournament_id: int | None) -> None:
    """404 unless *tournament_id* (when given) is one of the caller's own."""
    if tournament_id is None:
        return
    try:
        tournaments_service.get_tournament(db, user.id, tournament_id)
    except tournaments_service.TournamentNotFoundError as exc:
        raise HTTPException(status_code=404, detail="Tournament not found.") from exc


@router.get("/matches", summary="List the caller's archived matches")
def list_matches(
    oid: str | None = Query(None, description="Filter to a single overlay id"),
    mode: MatchMode | None = Query(None, description="Filter by match mode"),
    ended_from: float | None = Query(None, description="Inclusive Unix-seconds end time"),
    ended_to: float | None = Query(None, description="Exclusive Unix-seconds end time"),
    sort: MatchSort = Query("ended", description="Summary column to sort"),
    direction: SortDirection = Query("desc", description="Sort direction"),
    limit: int = Query(20, ge=1, le=100, description="Page size"),
    offset: int = Query(0, ge=0, description="Rows to skip (newest first)"),
    not_in_tournament: int | None = Query(
        None, ge=1, le=_MAX_ID,
        description="Leave out the matches already in this tournament of the caller's",
    ),
    user: User = Depends(require_user),
    db: Session = Depends(get_db, scope="function"),
) -> dict[str, Any]:
    """Return one filtered/sorted page of the caller's archived matches.

    ``count`` is the total in scope (not the page length), so a client can
    page with ``offset``/``limit`` until it has everything.
    """
    # The ``_owns`` filter below is the real authorization gate, applied
    # unconditionally to every branch. Note the two ``list_matches`` shapes:
    # a provided ``oid`` is scoped to this user's skey and fails *closed* on a
    # malformed key (returns ``[]``); the no-``oid`` branch pushes the
    # ``user_id`` predicate into SQL (defense-in-depth then narrows it).
    # Either way the caller only ever sees rows whose skey starts with
    # ``"<their id>:"``.
    if ended_from is not None and ended_to is not None and ended_from >= ended_to:
        raise HTTPException(status_code=422, detail="ended_from must be less than ended_to.")
    _require_own_tournament(db, user, not_in_tournament)

    skey = make_skey(user.id, oid) if oid else None
    raw = match_archive.list_matches(
        oid=skey,
        user_id=None if oid else user.id,
        mode=mode,
        ended_from=ended_from,
        ended_to=ended_to,
        not_in_tournament=not_in_tournament,
        limit=limit,
        offset=offset,
        sort=sort,
        direction=direction,
    )
    total = match_archive.count_matches(
        oid=skey,
        user_id=None if oid else user.id,
        mode=mode,
        ended_from=ended_from,
        ended_to=ended_to,
        not_in_tournament=not_in_tournament,
    )
    summaries = [s for s in raw if _owns(s.get("oid"), user)]
    # Which tournaments each listed match belongs to, so the Reports page can
    # show membership without one request per row.
    memberships = tournaments_service.tournaments_for_matches(
        db, user.id, [s["match_id"] for s in summaries],
    )
    return {
        "count": total,
        "matches": [
            {**_present(s), "tournaments": memberships.get(s["match_id"], [])}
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
    mode: MatchMode | None = Query(None, description="Filter by match mode"),
    timezone: str = Query("UTC", alias="tz", min_length=1, max_length=64),
    not_in_tournament: int | None = Query(
        None, ge=1, le=_MAX_ID,
        description="Leave out the matches already in this tournament of the caller's",
    ),
    user: User = Depends(require_user),
    db: Session = Depends(get_db, scope="function"),
) -> dict[str, list[str]]:
    """Return distinct local ``YYYY-MM-DD`` keys without loading report JSON.

    The browser sends its IANA timezone, so historical dates honour the offset
    (and daylight-saving rule) that applied when each match ended.
    """
    try:
        zone = ZoneInfo(timezone)
    except (ZoneInfoNotFoundError, ValueError) as exc:
        raise HTTPException(status_code=422, detail="Unknown timezone.") from exc
    _require_own_tournament(db, user, not_in_tournament)
    skey = make_skey(user.id, oid) if oid else None
    times = match_archive.list_match_times(
        oid=skey,
        user_id=None if oid else user.id,
        mode=mode,
        not_in_tournament=not_in_tournament,
    )
    days = sorted({
        datetime.datetime.fromtimestamp(ts, zone).date().isoformat()
        for ts in times
    }, reverse=True)
    return {"days": days}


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
    return _present(payload)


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
