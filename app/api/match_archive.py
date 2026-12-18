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
import re
from typing import Any

from sqlalchemy import ColumnElement, false, func, nullslast, or_, select
from sqlalchemy import delete as sa_delete
from sqlalchemy.orm import Session, load_only
from sqlalchemy.sql import Select

from app.api import action_log
from app.api._persistence_paths import DEFAULT_HASH_LEN, hashed_filename
from app.api._persistence_paths import data_dir as _shared_data_dir
from app.db.engine import session_scope
from app.db.models.report import MatchReport
from app.db.models.tournament import TournamentMatch
from app.overlay_key import is_valid_skey, make_skey, split_skey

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
    MatchReport.ended_at,
    MatchReport.duration_s,
    MatchReport.winning_team,
    MatchReport.final_state,
    MatchReport.customization,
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
    # Team names live in the captured customization. Resolve them through the
    # same multi-key fallback the printed report uses (``_team_name``:
    # canonical "Team N Name", the legacy "Team N Text Name" alias, snake_case
    # and "nameN") so the list and the report always agree on who played.
    # Reading only "Team N Name" here meant any match whose names were stored
    # under a non-canonical key (e.g. seeded from a preset / predefined team)
    # showed the literal "Team 1" / "Team 2" in the list while the report
    # rendered the real name. ``_team_name`` returns the "Team N" sentinel when
    # truly unnamed; map that back to ``None`` to keep the contract that lets
    # the UI localize the placeholder ("Team 1" / "Equipo 1").
    # Function-local import: ``match_report_render`` imports ``app.api.schemas``
    # at module load, so a top-level import here would create an
    # ``app.api`` <-> ``match_report_render`` cycle that breaks whenever the
    # render module is imported before the ``app.api`` package finishes
    # initializing. By call time both modules are fully loaded.
    from app.match_report.render import _team_name
    cust = r.customization or {}
    name1 = _team_name(cust, 1)
    name2 = _team_name(cust, 2)
    return {
        "match_id": r.match_id,
        "oid": make_skey(r.user_id, r.oid),
        "ended_at": r.ended_at,
        "duration_s": r.duration_s,
        "winning_team": r.winning_team,
        "team_1_sets": t1.get("sets"),
        "team_2_sets": t2.get("sets"),
        "team_1_name": (None if name1 == "Team 1" else name1),
        "team_2_name": (None if name2 == "Team 2" else name2),
        "current_set": fs.get("current_set"),
        # Match mode (indoor / beach / table_tennis) is captured inside the
        # archived ``final_state.config`` (GameStateResponse.config). Surface
        # it so the reports list can filter by match type. ``None`` for
        # matches archived before the mode was recorded.
        "mode": (fs.get("config") or {}).get("mode"),
    }


def _payload(r: MatchReport) -> dict:
    return {
        "match_id": r.match_id,
        "oid": make_skey(r.user_id, r.oid),
        "started_at": r.started_at,
        "ended_at": r.ended_at,
        "duration_s": r.duration_s,
        "winning_team": r.winning_team,
        "final_state": r.final_state or {},
        "customization": r.customization or {},
        "audit_log": r.audit_log or [],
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
            )
            db.add(report)
            db.flush()
            _auto_add_to_tournaments(db, user_id, raw_oid, report.id)
    except Exception as exc:
        logger.warning("Failed to archive match for %r: %s", skey, exc)
        return None
    return match_id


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


MATCH_MODES = ("indoor", "beach", "table_tennis")
MAX_FACET_TEAMS = 500


def _team_name_expr(team: int) -> ColumnElement[str | None]:
    """SQL for team *team*'s stored name: the first non-blank of the
    customization keys :func:`summarize` reads, in the same order."""
    from app.match_report.render import team_name_keys
    return func.coalesce(*[
        func.nullif(func.trim(MatchReport.customization[key].as_string()), "")
        for key in team_name_keys(team)
    ])


def _stored_team_names(db: Session, oid: str | None, user_id: int | None) -> set[str]:
    """Every distinct stored team name in scope, exactly as SQL yields it."""
    names: set[str] = set()
    for team in (1, 2):
        expr = _team_name_expr(team)
        stmt = _scope_predicates(select(expr).distinct(), oid, user_id)
        if stmt is None:
            return set()
        for value in db.execute(stmt.where(expr.is_not(None))).scalars().all():
            # ``summarize`` shows a team still called "Team N" as unnamed.
            if isinstance(value, str) and value.strip() and value.strip() != f"Team {team}":
                names.add(value)
    return names


def _team_predicate(
    db: Session, oid: str | None, user_id: int | None, team: str | None,
) -> ColumnElement[bool] | None:
    """Predicate for "either team's name contains *team*", or ``None``.

    The match is case-insensitive for any script, which neither database's
    ``lower()``/``LIKE`` guarantees (SQLite folds ASCII only). So the names in
    scope are folded in Python and the query then selects the matching ones
    by equality on the very expression they were read from.
    """
    term = (team or "").strip().casefold()
    if not term:
        return None
    wanted = [n for n in _stored_team_names(db, oid, user_id) if term in n.casefold()]
    if not wanted:
        return false()
    return or_(_team_name_expr(1).in_(wanted), _team_name_expr(2).in_(wanted))


def _summary_filters[S: Select[Any]](
    stmt: S,
    *,
    mode: str | None = None,
    ended_from: float | None = None,
    ended_to: float | None = None,
    ended_in: list[tuple[float, float]] | None = None,
    not_in_tournament: int | None = None,
    tournament_id: int | None = None,
    no_tournament: bool = False,
    team: ColumnElement[bool] | None = None,
) -> S:
    """Apply filters shared by summary, count, and calendar-time queries.

    ``JSON.as_string`` compiles to the native JSON scalar extraction for both
    supported databases (SQLite and PostgreSQL), so old rows can be filtered
    by the mode captured in ``final_state.config`` without a schema migration.
    The end bound is exclusive, which makes adjacent local-day ranges meet
    without double-counting a match exactly at midnight.
    """
    if mode:
        stmt = stmt.where(
            MatchReport.final_state["config"]["mode"].as_string() == mode,
        )
    if ended_from is not None:
        stmt = stmt.where(MatchReport.ended_at >= ended_from)
    if ended_to is not None:
        stmt = stmt.where(MatchReport.ended_at < ended_to)
    if not_in_tournament is not None:
        # The caller has already checked the tournament is the user's own;
        # this only hides the matches it already holds (the "add matches"
        # picker), it never widens the scope.
        stmt = stmt.where(MatchReport.id.not_in(
            select(TournamentMatch.match_report_id).where(
                TournamentMatch.tournament_id == not_in_tournament,
            )
        ))
    if ended_in:
        # Several ``[from, to)`` windows (the days picked on the calendar),
        # any of which may hold the match.
        stmt = stmt.where(or_(*[
            (MatchReport.ended_at >= start) & (MatchReport.ended_at < end)
            for start, end in ended_in
        ]))
    if tournament_id is not None:
        # As above: ownership of the tournament is the caller's check.
        stmt = stmt.where(MatchReport.id.in_(
            select(TournamentMatch.match_report_id).where(
                TournamentMatch.tournament_id == tournament_id,
            )
        ))
    if no_tournament:
        stmt = stmt.where(MatchReport.id.not_in(
            select(TournamentMatch.match_report_id)
        ))
    if team is not None:
        stmt = stmt.where(team)
    return stmt


def list_matches(
    oid: str | None = None,
    *,
    user_id: int | None = None,
    limit: int | None = None,
    offset: int = 0,
    mode: str | None = None,
    ended_from: float | None = None,
    ended_to: float | None = None,
    ended_in: list[tuple[float, float]] | None = None,
    not_in_tournament: int | None = None,
    tournament_id: int | None = None,
    no_tournament: bool = False,
    team: str | None = None,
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
        stmt = _summary_filters(
            stmt,
            mode=mode,
            ended_from=ended_from,
            ended_to=ended_to,
            ended_in=ended_in,
            not_in_tournament=not_in_tournament,
            tournament_id=tournament_id,
            no_tournament=no_tournament,
            team=_team_predicate(db, oid, user_id, team),
        )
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
    mode: str | None = None,
    ended_from: float | None = None,
    ended_to: float | None = None,
    ended_in: list[tuple[float, float]] | None = None,
    not_in_tournament: int | None = None,
    tournament_id: int | None = None,
    no_tournament: bool = False,
    team: str | None = None,
) -> int:
    """Total matches in the same scope ``list_matches`` would use."""
    with session_scope() as db:
        stmt = _scope_predicates(
            select(func.count()).select_from(MatchReport), oid, user_id,
        )
        if stmt is None:
            return 0
        stmt = _summary_filters(
            stmt,
            mode=mode,
            ended_from=ended_from,
            ended_to=ended_to,
            ended_in=ended_in,
            not_in_tournament=not_in_tournament,
            tournament_id=tournament_id,
            no_tournament=no_tournament,
            team=_team_predicate(db, oid, user_id, team),
        )
        return int(db.execute(stmt).scalar_one())


def list_match_times(
    oid: str | None = None,
    *,
    user_id: int | None = None,
    mode: str | None = None,
    not_in_tournament: int | None = None,
    tournament_id: int | None = None,
    no_tournament: bool = False,
    team: str | None = None,
) -> list[float]:
    """Return only non-null end timestamps for calendar highlighting.

    This intentionally has its own scalar projection. Calendar dots need the
    complete set of days but not a single state/customization/audit JSON value.
    """
    with session_scope() as db:
        stmt = _scope_predicates(select(MatchReport.ended_at), oid, user_id)
        if stmt is None:
            return []
        stmt = _summary_filters(
            stmt,
            mode=mode,
            not_in_tournament=not_in_tournament,
            tournament_id=tournament_id,
            no_tournament=no_tournament,
            team=_team_predicate(db, oid, user_id, team),
        ).where(MatchReport.ended_at.is_not(None))
        return [
            float(ts) for ts in db.execute(stmt).scalars().all() if ts is not None
        ]


def list_facets(oid: str | None = None, *, user_id: int | None = None) -> dict[str, list[str]]:
    """What the caller's archive can be filtered by: the match modes it
    holds (in :data:`MATCH_MODES` order) and its team names, sorted without
    regard to case and capped at :data:`MAX_FACET_TEAMS`."""
    with session_scope() as db:
        mode = MatchReport.final_state["config"]["mode"].as_string()
        stmt = _scope_predicates(select(mode).distinct(), oid, user_id)
        if stmt is None:
            return {"modes": [], "teams": []}
        present = set(db.execute(stmt).scalars().all())
        names = {n.strip() for n in _stored_team_names(db, oid, user_id)}
        teams = sorted(names, key=lambda n: (n.casefold(), n))[:MAX_FACET_TEAMS]
        return {"modes": [m for m in MATCH_MODES if m in present], "teams": teams}


def _latest_match_stmt(oid: str) -> Select[Any] | None:
    """Build the newest-match query, or ``None`` when the key matches nothing.

    ``ended_at`` is nullable, and PostgreSQL sorts nulls *first* under
    ``DESC``. Without ``nullslast`` an undated row — an import, or a
    historical row predating the timestamp — would outrank every real match
    and be served as the latest report. ``list_matches`` already gets the
    same guarantee from its ``coalesce`` ordering; both answer "which match
    is newest?" and must agree.
    """
    stmt = _scope_predicates(select(MatchReport.match_id), oid, None)
    if stmt is None:
        return None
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
