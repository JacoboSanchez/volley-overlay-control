"""Match history archive — one DB row per finished match.

When ``GameService`` transitions a session from in-progress to
``match_finished``, the match is archived to the ``match_reports`` table
(was ``data/matches/*.json`` before the multi-user refactor — moved to the
database because the per-user report volume grows).

The public surface is unchanged so callers (the finish hook, the match
routes, and the print report) need no changes:

* ``archive_match(skey, …)`` — insert a row, return the ``match_id``.
* ``list_matches(skey | None)`` — newest-first summaries.
* ``load_match(match_id)`` — full snapshot.
* ``delete_match(match_id)`` / ``delete_for_oid(skey)``.

The ``match_id`` keeps the historical ``match_<sha256(skey)[:20]>_<UTC>``
shape so the HMAC-signed report URLs (:mod:`app.match_report_signing`) and
the ``/match/{id}/report`` route keep working. Every summary/payload reports
``oid`` as the *storage key* (``user_id:oid``) — callers split it back to the
human oid via :mod:`app.overlay_key`.
"""

from __future__ import annotations

import datetime
import logging
import math
import re
from dataclasses import dataclass
from typing import Any

from sqlalchemy import ColumnElement, false, func, nullslast, or_, select, union
from sqlalchemy import delete as sa_delete
from sqlalchemy import update as sa_update
from sqlalchemy.orm import Session, load_only
from sqlalchemy.sql import Select

from app.api import action_log
from app.api._persistence_paths import DEFAULT_HASH_LEN, hashed_filename
from app.api._persistence_paths import data_dir as _shared_data_dir
from app.api.match_rules import VALID_MODES
from app.db.engine import session_scope
from app.db.models.report import MatchReport
from app.db.models.tournament import TournamentMatch
from app.overlay_key import is_valid_skey, make_skey, split_skey
from app.team_names import MAX_TEAM_FILTER, stored_team_name, team_search_key
from app.video_timing import VideoTimeFormat, VideoTiming, stored_video_timing
from app.video_url import stored_video_url

logger = logging.getLogger(__name__)

_FILENAME_HASH_LEN = DEFAULT_HASH_LEN
# ``match_<20-hex>_<UTC-ISO>`` (no ``.json`` now — it is an id, not a file).
_MATCH_ID_RE = re.compile(r"^match_[0-9a-f]{20}_\d{8}T\d{6}_\d{6}Z$")

# Listing a report needs these columns and no others. In particular,
# ``audit_log`` can be several hundred JSON records per match; selecting the
# whole ORM entity made a 20-row account page deserialize 20 complete match
# transcripts just to render dates, names and scores.
SUMMARY_COLUMNS = (
    MatchReport.id,
    MatchReport.match_id,
    MatchReport.user_id,
    MatchReport.oid,
    MatchReport.started_at,
    MatchReport.ended_at,
    MatchReport.duration_s,
    MatchReport.winning_team,
    MatchReport.final_state,
    MatchReport.customization,
    MatchReport.video_url,
)


def _data_dir() -> str:
    # Retained (unused for storage) so the test isolation fixture that
    # monkeypatches ``match_archive._data_dir`` keeps working.
    return _shared_data_dir("matches")


def _skey_hash(skey: str) -> str:
    return hashed_filename("", skey, "")


def _ts_for_now() -> str:
    now = datetime.datetime.now(datetime.UTC)
    return now.strftime("%Y%m%dT%H%M%S") + f"_{now.microsecond:06d}Z"


def present_summary(summary: dict[str, Any]) -> dict[str, Any]:
    """Return a copy with the storage-key ``oid`` mapped to the raw oid.

    Summaries carry the internal ``<user_id>:<oid>`` key; owner-facing
    responses show the overlay id the user typed.
    """
    out = dict(summary)
    skey = out.get("oid")
    if isinstance(skey, str) and is_valid_skey(skey):
        out["oid"] = split_skey(skey)[1]
    return out


def summarize(r: MatchReport) -> dict:
    fs = r.final_state or {}
    t1 = fs.get("team_1", {}) or {}
    t2 = fs.get("team_2", {}) or {}
    # Team names live in the captured customization and are resolved through
    # the same multi-key fallback the printed report uses
    # (:mod:`app.team_names`), so the list and the report always agree on who
    # played. An unnamed team is ``None`` — the UI localizes the placeholder
    # ("Team 1" / "Equipo 1").
    cust = r.customization or {}
    return {
        "match_id": r.match_id,
        "oid": make_skey(r.user_id, r.oid),
        "started_at": r.started_at,
        "ended_at": r.ended_at,
        "duration_s": r.duration_s,
        "winning_team": r.winning_team,
        "team_1_sets": t1.get("sets"),
        "team_2_sets": t2.get("sets"),
        "team_1_name": stored_team_name(cust, 1),
        "team_2_name": stored_team_name(cust, 2),
        "current_set": fs.get("current_set"),
        # Match mode (indoor / beach / table_tennis) is captured inside the
        # archived ``final_state.config`` (GameStateResponse.config). Surface
        # it so the reports list can filter by match type. ``None`` for
        # matches archived before the mode was recorded.
        "mode": (fs.get("config") or {}).get("mode"),
        "video_url": stored_video_url(r.video_url),
    }


# When the match really ended on its board, whatever date its report has now.
_board_ended_at = MatchReport.ended_at - MatchReport.date_shift


def _shifted(audit: list[Any], seconds: int) -> list[Any]:
    if not seconds:
        return audit
    return [
        {**r, "ts": r["ts"] + seconds} if isinstance(r.get("ts"), (int, float)) else r
        for r in audit
    ]


def _payload(r: MatchReport) -> dict:
    timing = stored_video_timing(r.video_timing)
    return {
        "match_id": r.match_id,
        "oid": make_skey(r.user_id, r.oid),
        "started_at": r.started_at,
        "ended_at": r.ended_at,
        "duration_s": r.duration_s,
        "winning_team": r.winning_team,
        "final_state": r.final_state or {},
        "customization": r.customization or {},
        "audit_log": _shifted(r.audit_log or [], r.date_shift),
        "video_url": stored_video_url(r.video_url),
        "video_timing": None if timing is None else timing.model_dump(exclude_unset=True),
        "config": {
            "points_limit": r.points_limit,
            "points_limit_last_set": r.points_limit_last_set,
            "sets_limit": r.sets_limit,
        },
    }


def archive_match(
    oid: str,
    final_state: dict,
    customization: dict | None = None,
    started_at: float | None = None,
    winning_team: int | None = None,
    points_limit: int | None = None,
    points_limit_last_set: int | None = None,
    sets_limit: int | None = None,
    video_url: str | None = None,
) -> str | None:
    """Insert a snapshot of *oid*'s (a storage key) match. Returns the match_id.

    Returns ``None`` for a non-storage-key (no owning user can be derived)
    or on any DB error — archival never blocks the match-end response.
    """
    skey = oid
    if not is_valid_skey(skey):
        return None
    user_id, raw_oid = split_skey(skey)
    ended_at = datetime.datetime.now(datetime.UTC).timestamp()
    match_id = f"match_{_skey_hash(skey)}_{_ts_for_now()}"
    duration = None if started_at is None else max(0.0, ended_at - float(started_at))
    try:
        with session_scope() as db:
            report = MatchReport(
                match_id=match_id,
                user_id=user_id,
                oid=raw_oid,
                started_at=started_at,
                ended_at=ended_at,
                duration_s=duration,
                winning_team=winning_team,
                final_state=final_state or {},
                customization=customization or {},
                audit_log=action_log.read_all(skey),
                points_limit=points_limit,
                points_limit_last_set=points_limit_last_set,
                sets_limit=sets_limit,
                video_url=video_url,
            )
            db.add(report)
            db.flush()
            _auto_add_to_tournaments(db, user_id, raw_oid, report.id)
    except Exception as exc:
        logger.warning("Failed to archive match for %r: %s", skey, exc)
        return None
    return match_id


def amend_point(oid: str, ts: float, tags: dict) -> None:
    """Correct a point's tags in the reports of *oid* that contain it.

    None while the match is being played, normally one afterwards, and two
    if the match point was undone and scored again.
    """
    user_id, raw_oid = split_skey(oid)
    with session_scope() as db:
        for report in db.scalars(
            select(MatchReport).where(
                MatchReport.user_id == user_id,
                MatchReport.oid == raw_oid,
                _board_ended_at >= ts,
            )
        ):
            # A new list: the JSON column does not notice changes in place.
            report.audit_log = [
                action_log.with_tags(r, tags) if r.get("ts") == ts else r
                for r in report.audit_log or []
            ]


def _auto_add_to_tournaments(
    db: Session, user_id: int, raw_oid: str, report_id: int,
) -> None:
    """Join the new report to the tournaments following its overlay.

    Runs in a savepoint so a failure here can only lose the membership rows,
    never the archived match itself.
    """
    # Function-local: ``tournaments_service`` imports this module.
    from app import tournaments_service

    try:
        with db.begin_nested():
            tournaments_service.auto_add_report(db, user_id, raw_oid, report_id)
    except Exception as exc:
        logger.warning("Tournament auto-add failed for report %s: %s", report_id, exc)


def _scope_predicates[S: Select[Any]](
    stmt: S,
    oid: str | None,
    user_id: int | None,
) -> S | None:
    """Apply the skey / user_id scoping shared by list and count.

    Generic over the statement so callers keep its concrete row type:
    under SQLAlchemy 2.1's variadic ``Select``, a ``Select[Any]`` return
    widens to ``Select[*tuple[Any, ...]]`` and ``.scalars()`` types as
    ``ScalarResult[Never]``.

    Returns the scoped statement, or ``None`` when a provided-but-invalid
    key must match nothing (fail closed).
    """
    if oid and is_valid_skey(oid):
        uid, raw_oid = split_skey(oid)
        return stmt.where(MatchReport.user_id == uid, MatchReport.oid == raw_oid)
    if oid:
        return None
    if user_id is not None:
        return stmt.where(MatchReport.user_id == user_id)
    return stmt


MAX_FACET_TEAMS = 500


@dataclass(frozen=True, slots=True)
class MatchFilter:
    """What narrows a match listing inside its scope (overlay or user).

    One value serves the page, its total and the calendar days, so the three
    cannot disagree about what is being listed. The caller has already checked
    that the tournaments named here are the user's own; these only narrow the
    scope, they never widen it.
    """

    mode: str | None = None
    #: Inclusive / exclusive Unix-seconds bounds on ``ended_at``.
    ended_from: float | None = None
    ended_to: float | None = None
    #: Several ``[from, to)`` windows (the days picked on a calendar); a match
    #: in any of them is kept. ANDed with the two bounds above.
    ended_in: tuple[tuple[float, float], ...] = ()
    #: Leave out the matches this tournament already holds.
    not_in_tournament: int | None = None
    #: Only the matches this tournament holds.
    tournament_id: int | None = None
    #: Only the matches no tournament holds.
    no_tournament: bool = False
    #: Part of either team's name, compared on the folded search keys.
    team: str | None = None


NO_FILTER = MatchFilter()

def _mode_expr() -> ColumnElement[str | None]:
    """The match mode captured in ``final_state.config`` (``JSON.as_string``
    compiles to the native scalar extraction on SQLite and PostgreSQL)."""
    return MatchReport.final_state["config"]["mode"].as_string()


def _in_tournament(tournament_id: int | None = None) -> ColumnElement[bool]:
    """Whether the report is a member of *tournament_id* — of any tournament
    when it is ``None``."""
    member = select(TournamentMatch.id).where(
        TournamentMatch.match_report_id == MatchReport.id,
    )
    if tournament_id is not None:
        member = member.where(TournamentMatch.tournament_id == tournament_id)
    return member.exists()


def _team_predicate(team: str | None) -> ColumnElement[bool] | None:
    """Predicate for "either team's name contains *team*", or ``None``.

    Both sides of the comparison are folded the same way in Python
    (:func:`team_search_key`), so the match is case-insensitive in any script
    without relying on either database's ``lower()``; the stored keys make it
    a plain substring test (``LIKE`` with its wildcards escaped) and need no
    per-request scan of the names. An unnamed
    side has no key and never matches. A term longer than any name the UI
    accepts matches nothing.
    """
    term = (team or "").strip()
    if not term:
        return None
    key = team_search_key(term)
    if key is None or len(term) > MAX_TEAM_FILTER:
        return false()
    return or_(
        MatchReport.team_1_key.contains(key, autoescape=True),
        MatchReport.team_2_key.contains(key, autoescape=True),
    )


def _apply_filter[S: Select[Any]](stmt: S, f: MatchFilter) -> S:
    """Apply *f* to a summary, count or calendar-time query.

    The end bounds are exclusive, which makes adjacent local-day ranges meet
    without double-counting a match exactly at midnight.
    """
    if f.mode:
        stmt = stmt.where(_mode_expr() == f.mode)
    if f.ended_from is not None:
        stmt = stmt.where(MatchReport.ended_at >= f.ended_from)
    if f.ended_to is not None:
        stmt = stmt.where(MatchReport.ended_at < f.ended_to)
    if f.ended_in:
        stmt = stmt.where(or_(*[
            (MatchReport.ended_at >= start) & (MatchReport.ended_at < end)
            for start, end in f.ended_in
        ]))
    if f.not_in_tournament is not None:
        stmt = stmt.where(~_in_tournament(f.not_in_tournament))
    if f.tournament_id is not None:
        stmt = stmt.where(_in_tournament(f.tournament_id))
    if f.no_tournament:
        stmt = stmt.where(~_in_tournament())
    team = _team_predicate(f.team)
    if team is not None:
        stmt = stmt.where(team)
    return stmt


def list_matches(
    oid: str | None = None,
    *,
    user_id: int | None = None,
    filters: MatchFilter = NO_FILTER,
    limit: int | None = None,
    offset: int = 0,
    sort: str = "ended",
    direction: str = "desc",
) -> list[dict]:
    """Return filtered, deterministically ordered match summaries.

    Scope with either a full storage key (*oid* = ``"<user_id>:<oid>"``) for a
    single overlay, or *user_id* for all of one user's matches — both push a
    ``WHERE`` predicate into SQL so a per-user listing never falls back to the
    full-table scan. *limit*/*offset* page the result in SQL; ``limit=None``
    keeps the full listing for internal callers. ``sort`` accepts ``ended`` or
    ``duration``; every order ends in the unique row id so offset pages cannot
    duplicate/drop tied rows.
    """
    with session_scope() as db:
        stmt = _scope_predicates(
            select(MatchReport).options(load_only(*SUMMARY_COLUMNS)),
            oid,
            user_id,
        )
        if stmt is None:
            return []
        stmt = _apply_filter(stmt, filters)
        order_col = MatchReport.duration_s if sort == "duration" else MatchReport.ended_at
        # Preserve the previous UI's treatment of missing values as zero while
        # making ties stable across page requests.
        order_value = func.coalesce(order_col, 0.0)
        if direction == "asc":
            stmt = stmt.order_by(order_value.asc(), MatchReport.id.asc())
        else:
            stmt = stmt.order_by(order_value.desc(), MatchReport.id.desc())
        if offset:
            stmt = stmt.offset(offset)
        if limit is not None:
            stmt = stmt.limit(limit)
        return [summarize(r) for r in db.execute(stmt).scalars().all()]


def count_matches(
    oid: str | None = None,
    *,
    user_id: int | None = None,
    filters: MatchFilter = NO_FILTER,
) -> int:
    """Total matches in the same scope ``list_matches`` would use."""
    with session_scope() as db:
        stmt = _scope_predicates(
            select(func.count()).select_from(MatchReport), oid, user_id,
        )
        if stmt is None:
            return 0
        return int(db.execute(_apply_filter(stmt, filters)).scalar_one())


def list_match_times(
    oid: str | None = None,
    *,
    user_id: int | None = None,
    filters: MatchFilter = NO_FILTER,
) -> list[float]:
    """Return only non-null end timestamps for calendar highlighting.

    This intentionally has its own scalar projection. Calendar dots need the
    complete set of days but not a single state/customization/audit JSON value.
    """
    with session_scope() as db:
        stmt = _scope_predicates(select(MatchReport.ended_at), oid, user_id)
        if stmt is None:
            return []
        stmt = _apply_filter(stmt, filters).where(MatchReport.ended_at.is_not(None))
        return [
            float(ts) for ts in db.execute(stmt).scalars().all() if ts is not None
        ]


def list_facets(oid: str | None = None, *, user_id: int | None = None) -> dict[str, list[str]]:
    """What the caller's archive can be filtered by: the match modes it
    holds (in :data:`VALID_MODES` order) and its team names, sorted without
    regard to case and capped at :data:`MAX_FACET_TEAMS`.

    Scoped like a listing but deliberately not narrowed by a
    :class:`MatchFilter`, so the choices on offer stay put while filtering.
    """
    with session_scope() as db:
        modes = _scope_predicates(select(_mode_expr()).distinct(), oid, user_id)
        if modes is None:
            return {"modes": [], "teams": []}
        present = set(db.execute(modes).scalars().all())
        sides = [
            _scope_predicates(select(name.label("name")).where(name.is_not(None)), oid, user_id)
            for name in (MatchReport.team_1_name, MatchReport.team_2_name)
        ]
        # ``UNION`` (not ``ALL``) removes the duplicates in SQL, and the cap
        # is applied there too: only the names returned are ever read.
        names = union(*[side for side in sides if side is not None]).subquery()
        rows = db.execute(
            select(names.c.name).order_by(names.c.name).limit(MAX_FACET_TEAMS)
        ).scalars().all()
        teams = sorted(rows, key=lambda n: (team_search_key(n) or "", n))
        return {"modes": [m for m in VALID_MODES if m in present], "teams": teams}


def _latest_match_stmt(oid: str, since: float | None = None) -> Select[Any] | None:
    """Build the newest-match query, or ``None`` when the key matches nothing.

    ``ended_at`` is nullable, and PostgreSQL sorts nulls *first* under
    ``DESC``. Without ``nullslast`` an undated row — an import, or a
    historical row predating the timestamp — would outrank every real match
    and be served as the latest report. ``list_matches`` already gets the
    same guarantee from its ``coalesce`` ordering; both answer "which match
    is newest?" and must agree.

    *since*, a time of the board, leaves out what ended before it (undated
    rows included).
    """
    stmt = _scope_predicates(select(MatchReport.match_id), oid, None)
    if stmt is None:
        return None
    if since is not None:
        stmt = stmt.where(_board_ended_at >= since)
    return stmt.order_by(
        nullslast(MatchReport.ended_at.desc()), MatchReport.id.desc(),
    ).limit(1)


def latest_match_id(oid: str) -> str | None:
    """Return the newest match id for one storage key with a scalar query."""
    stmt = _latest_match_stmt(oid)
    if stmt is None:
        return None
    with session_scope() as db:
        return db.execute(stmt).scalars().first()


def finished_match_report(oid: str, finished_at: float) -> tuple[str, str | None] | None:
    """``(match_id, video_url)`` of the report of the match that finished on
    *oid* at *finished_at*, or ``None`` if it was not archived."""
    stmt = _latest_match_stmt(oid, finished_at)
    if stmt is None:
        return None
    with session_scope() as db:
        row = db.execute(stmt.add_columns(MatchReport.video_url)).first()
        return None if row is None else (row.match_id, stored_video_url(row.video_url))


def video_url_of(match_id: str) -> str | None:
    """The video link of *match_id*'s report."""
    with session_scope() as db:
        return stored_video_url(db.execute(
            select(MatchReport.video_url).where(MatchReport.match_id == match_id)
        ).scalar_one_or_none())


def set_video(
    user_id: int, match_id: str, video_url: str | None,
    timing: VideoTiming | None = None, *, keep_timing: bool = False,
) -> str | None:
    """Replace the (validated) video link of one of *user_id*'s matches.

    *timing* belongs to the video, so it goes with the link; *keep_timing*
    leaves the stored one alone as long as the link stays the same, and so
    does a *timing* that leaves out its ``player`` with the stored player.

    Returns the storage key of the match's board, ``None`` when the user has
    no such match.
    """
    with session_scope() as db:
        report = db.scalars(
            select(MatchReport)
            .where(MatchReport.match_id == match_id, MatchReport.user_id == user_id)
            .options(load_only(
                MatchReport.oid, MatchReport.video_url, MatchReport.video_timing,
                raiseload=True,
            ))
            .with_for_update()
        ).one_or_none()
        if report is None:
            return None
        values: dict[str, Any] = {"video_url": video_url}
        if video_url is None or (keep_timing and report.video_url != video_url):
            values["video_timing"] = None
        elif not keep_timing:
            values["video_timing"] = new = (
                None if timing is None else timing.model_dump(exclude_unset=True)
            )
            stored = stored_video_timing(report.video_timing)
            if (
                new is not None and "player" not in new and report.video_url == video_url
                and stored is not None and "player" in stored.model_fields_set
            ):
                new["player"] = stored.model_dump()["player"]
        db.execute(sa_update(MatchReport).where(MatchReport.id == report.id).values(**values))
        return make_skey(user_id, report.oid)


def set_start(user_id: int, match_id: str, started_at: float) -> bool:
    """Move one of *user_id*'s matches in time, to start at *started_at*.

    Everything moves together, so durations and the match's place in its
    video stay. A match without a start time is moved by its end. Returns
    whether the user has such a match.
    """
    with session_scope() as db:
        report = db.scalars(
            select(MatchReport)
            .where(MatchReport.match_id == match_id, MatchReport.user_id == user_id)
            .options(load_only(
                MatchReport.started_at, MatchReport.ended_at, MatchReport.date_shift,
                raiseload=True,
            ))
            .with_for_update()
        ).one_or_none()
        if report is None:
            return False
        current = report.started_at if report.started_at is not None else report.ended_at
        # Up, so that it never shows the minute before the one asked for.
        shift = 0 if current is None else math.ceil(started_at - current)
        db.execute(sa_update(MatchReport).where(MatchReport.id == report.id).values(
            started_at=None if report.started_at is None else report.started_at + shift,
            ended_at=started_at if report.ended_at is None else report.ended_at + shift,
            date_shift=report.date_shift + shift,
            # Says nothing about its video: see ``last_video_time_format``.
            updated_at=MatchReport.updated_at,
        ))
        return True


def last_video_time_format(user_id: int) -> VideoTimeFormat | None:
    """The format of the newest of *user_id*'s reports that has one: most
    people keep their videos on one site."""
    with session_scope() as db:
        timing = stored_video_timing(db.scalars(
            select(MatchReport.video_timing)
            .where(MatchReport.user_id == user_id, MatchReport.video_timing.is_not(None))
            .order_by(MatchReport.updated_at.desc(), MatchReport.id.desc())
            .limit(1)
        ).first())
    return None if timing is None else VideoTimeFormat(**timing.model_dump(exclude={"offset", "player"}))


def owner_user_id(match_id: str) -> int | None:
    """The ``user_id`` that owns *match_id*, or ``None`` if there is no such row.

    The cheap half of :func:`load_match`: selects one integer column instead of
    materialising ``final_state``, ``customization`` and the whole ``audit_log``
    JSON blob. Use this wherever the payload is only being loaded to answer
    "does the caller own this?".
    """
    if not isinstance(match_id, str) or _MATCH_ID_RE.match(match_id) is None:
        return None
    with session_scope() as db:
        return db.execute(
            select(MatchReport.user_id).where(MatchReport.match_id == match_id)
        ).scalars().first()


def load_owned_match(user_id: int, match_id: str) -> tuple[dict, dict] | None:
    """One of *user_id*'s matches: what the reports list shows of it, and its
    full snapshot."""
    with session_scope() as db:
        row = db.scalars(
            select(MatchReport)
            .where(MatchReport.match_id == match_id, MatchReport.user_id == user_id)
        ).one_or_none()
        return None if row is None else (present_summary(summarize(row)), _payload(row))


def load_match(match_id: str) -> dict | None:
    """Return the full archived snapshot for *match_id*, or ``None``."""
    if not isinstance(match_id, str) or _MATCH_ID_RE.match(match_id) is None:
        return None
    with session_scope() as db:
        row = db.execute(
            select(MatchReport).where(MatchReport.match_id == match_id)
        ).scalar_one_or_none()
        return _payload(row) if row is not None else None


def delete_match(match_id: str) -> bool:
    """Delete the archived match identified by *match_id*."""
    if not isinstance(match_id, str) or _MATCH_ID_RE.match(match_id) is None:
        return False
    with session_scope() as db:
        row = db.execute(
            select(MatchReport).where(MatchReport.match_id == match_id)
        ).scalar_one_or_none()
        if row is None:
            return False
        db.delete(row)
        return True


def delete_matches_for_user(user_id: int, match_ids: list[str]) -> int:
    """Delete a bounded set of one user's matches in one transaction.

    Ownership is part of the ``DELETE`` predicate, so a mixed list cannot
    reveal or remove another account's rows. Duplicate/malformed ids are
    ignored and therefore cannot inflate the returned affected-row count.
    """
    valid_ids = list(dict.fromkeys(
        mid for mid in match_ids
        if isinstance(mid, str) and _MATCH_ID_RE.match(mid) is not None
    ))
    if not valid_ids:
        return 0
    with session_scope() as db:
        result = db.execute(
            sa_delete(MatchReport).where(
                MatchReport.user_id == user_id,
                MatchReport.match_id.in_(valid_ids),
            )
        )
        return int(getattr(result, "rowcount", 0) or 0)


def delete_for_oid(oid: str) -> int:
    """Delete every archived match for a storage key. Returns the count."""
    if not is_valid_skey(oid):
        return 0
    user_id, raw_oid = split_skey(oid)
    with session_scope() as db:
        result = db.execute(
            sa_delete(MatchReport).where(
                MatchReport.user_id == user_id, MatchReport.oid == raw_oid,
            )
        )
        # Result is typed without rowcount; DML returns a CursorResult that
        # has it.
        return int(getattr(result, "rowcount", 0) or 0)
