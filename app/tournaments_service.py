"""Tournaments — per-user, shareable collections of archived match reports.

Owns the ``tournaments``, ``tournament_matches`` and ``tournament_auto_add``
tables (see :mod:`app.db.models.tournament`). Every owner-facing function is
scoped to a ``user_id``; the public surface resolves a tournament only by its
unguessable ``share_token``.
"""

from __future__ import annotations

import logging
import secrets
from dataclasses import dataclass
from typing import Any

from sqlalchemy import delete as sa_delete
from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy.orm import Session, load_only

from app import overlays_service
from app.db.models.report import MatchReport
from app.db.models.tournament import (
    Tournament,
    TournamentAutoAdd,
    TournamentMatch,
    TournamentPhase,
)
from app.service_errors import (
    ConflictServiceError,
    NotFoundServiceError,
    ServiceError,
)

logger = logging.getLogger(__name__)

_SHARE_TOKEN_BYTES = 18  # → 24-char url-safe token, same as overlay tokens
NAME_MAX_LENGTH = 120
MAX_TOURNAMENTS_PER_USER = 200
MAX_MATCHES_PER_TOURNAMENT = 500
PHASE_NAME_MAX_LENGTH = 60
MAX_PHASES_PER_TOURNAMENT = 20
# Ids are 32-bit integer primary keys. The routes bound them with this, so an
# out-of-range value is a 422 instead of a database overflow error (a 500).
MAX_ID = 2**31 - 1


class TournamentError(ServiceError):
    """A caller-fixable tournament error (blank name, unknown overlay, ...)."""


class TournamentNotFoundError(TournamentError, NotFoundServiceError):
    """The tournament does not exist in the caller's scope."""


class TournamentLimitError(TournamentError, ConflictServiceError):
    """A per-user or per-tournament cap would be exceeded."""


def _generate_share_token(db: Session) -> str:
    for _ in range(8):
        token = secrets.token_urlsafe(_SHARE_TOKEN_BYTES)
        exists = db.execute(
            select(Tournament.id).where(Tournament.share_token == token)
        ).first()
        if exists is None:
            return token
    raise TournamentError("Could not allocate a unique share token.")  # pragma: no cover


def _clean_name(raw: str) -> str:
    name = " ".join((raw or "").split())
    if not name:
        raise TournamentError("Event name must not be empty.")
    if len(name) > NAME_MAX_LENGTH:
        raise TournamentError(
            f"Event name must be at most {NAME_MAX_LENGTH} characters."
        )
    return name


def _owned(
    db: Session, user_id: int, tournament_id: int, *, lock: bool = False,
) -> Tournament:
    """The caller's tournament, or :class:`TournamentNotFoundError`.

    *lock* takes a row lock (``SELECT ... FOR UPDATE``) for writers that
    replace child rows: two overlapping saves of the same tournament then run
    one after the other, so the second sees the first one's rows instead of
    colliding with them on a unique constraint. SQLite ignores the clause —
    it already serializes writers.
    """
    stmt = select(Tournament).where(
        Tournament.id == tournament_id, Tournament.user_id == user_id,
    )
    if lock:
        stmt = stmt.with_for_update()
    row = db.execute(stmt).scalar_one_or_none()
    if row is None:
        raise TournamentNotFoundError("Event not found.")
    return row


# -- owner CRUD -----------------------------------------------------------


def list_tournaments(db: Session, user_id: int) -> list[Tournament]:
    return list(db.execute(
        select(Tournament)
        .where(Tournament.user_id == user_id)
        .order_by(Tournament.created_at.desc(), Tournament.id.desc())
    ).scalars().all())


def get_tournament(db: Session, user_id: int, tournament_id: int) -> Tournament:
    return _owned(db, user_id, tournament_id)


def create_tournament(
    db: Session,
    user_id: int,
    name: str,
    *,
    phases: list[PhaseSpec] | None = None,
    auto_add_oids: list[str] | None = None,
    match_ids: list[str] | None = None,
) -> Tournament:
    """Create a tournament, optionally with its phases, the overlays it
    follows and its first matches. Any part being rejected raises, and the
    caller's transaction rolls the whole tournament back."""
    count = db.execute(
        select(func.count()).select_from(Tournament).where(Tournament.user_id == user_id)
    ).scalar_one()
    if count >= MAX_TOURNAMENTS_PER_USER:
        raise TournamentLimitError(
            f"You can have at most {MAX_TOURNAMENTS_PER_USER} events."
        )
    row = Tournament(
        user_id=user_id, name=_clean_name(name), share_token=_generate_share_token(db),
    )
    db.add(row)
    db.flush()
    if phases:
        _set_phases(db, row, phases)
    if auto_add_oids:
        _set_auto_add_oids(db, row, auto_add_oids)
    if match_ids:
        _add_matches(db, row, match_ids, None)
    return row


def update_tournament(
    db: Session,
    user_id: int,
    tournament_id: int,
    *,
    name: str | None = None,
    auto_add_oids: list[str] | None = None,
    phases: list[PhaseSpec] | None = None,
) -> Tournament:
    """Apply the given parts of an edit; a part left as ``None`` is untouched.

    Any part being rejected raises, and the caller's transaction rolls the
    whole edit back — a save never lands half-applied.
    """
    row = _owned(db, user_id, tournament_id, lock=True)
    if name is not None:
        row.name = _clean_name(name)
        db.flush()
    if auto_add_oids is not None:
        _set_auto_add_oids(db, row, auto_add_oids)
    if phases is not None:
        _set_phases(db, row, phases)
    return row


def rename_tournament(
    db: Session, user_id: int, tournament_id: int, name: str,
) -> Tournament:
    return update_tournament(db, user_id, tournament_id, name=name)


def delete_tournament(db: Session, user_id: int, tournament_id: int) -> None:
    db.delete(_owned(db, user_id, tournament_id))
    db.flush()


def regenerate_share_token(
    db: Session, user_id: int, tournament_id: int,
) -> Tournament:
    """Mint a fresh share token; the previous link stops working at once."""
    row = _owned(db, user_id, tournament_id)
    row.share_token = _generate_share_token(db)
    db.flush()
    return row


# -- membership -----------------------------------------------------------


def match_count(db: Session, tournament_id: int) -> int:
    return int(db.execute(
        select(func.count()).select_from(TournamentMatch)
        .where(TournamentMatch.tournament_id == tournament_id)
    ).scalar_one())


def match_counts(db: Session, tournament_ids: list[int]) -> dict[int, int]:
    if not tournament_ids:
        return {}
    rows = db.execute(
        select(TournamentMatch.tournament_id, func.count())
        .where(TournamentMatch.tournament_id.in_(tournament_ids))
        .group_by(TournamentMatch.tournament_id)
    ).all()
    return {int(tid): int(n) for tid, n in rows}


def _phase_of(db: Session, tournament: Tournament, phase_id: int) -> TournamentPhase:
    phase = db.get(TournamentPhase, phase_id)
    if phase is None or phase.tournament_id != tournament.id:
        raise TournamentError("Unknown phase.")
    return phase


def add_matches(
    db: Session,
    user_id: int,
    tournament_id: int,
    match_ids: list[str],
    phase_id: int | None = None,
) -> int:
    """Add the caller's own matches to their tournament. Returns rows added.

    Ownership of the reports is part of the lookup, so ids belonging to
    another account (or malformed / unknown ones) are silently skipped —
    the same contract as the bulk delete. *phase_id* files the matches this
    call adds under that phase; ones already in the tournament keep theirs.
    """
    return _add_matches(db, _owned(db, user_id, tournament_id), match_ids, phase_id)


def _add_matches(
    db: Session, tournament: Tournament, match_ids: list[str], phase_id: int | None,
) -> int:
    if phase_id is not None:
        _phase_of(db, tournament, phase_id)
    wanted = list(dict.fromkeys(m for m in match_ids if isinstance(m, str)))
    if not wanted:
        return 0
    report_ids = db.execute(
        select(MatchReport.id).where(
            MatchReport.user_id == tournament.user_id,
            MatchReport.match_id.in_(wanted),
        )
    ).scalars().all()
    existing = set(db.execute(
        select(TournamentMatch.match_report_id).where(
            TournamentMatch.tournament_id == tournament.id,
            TournamentMatch.match_report_id.in_(report_ids),
        )
    ).scalars().all()) if report_ids else set()
    fresh = [rid for rid in report_ids if rid not in existing]
    if not fresh:
        return 0
    if match_count(db, tournament.id) + len(fresh) > MAX_MATCHES_PER_TOURNAMENT:
        raise TournamentLimitError(
            f"An event can hold at most {MAX_MATCHES_PER_TOURNAMENT} matches."
        )
    # The existence check above races with a concurrent add of the same match
    # (a double-submitted dialog). One ``INSERT ... ON CONFLICT DO NOTHING``
    # lets the loser of that race skip exactly the duplicate — the unique
    # (tournament_id, match_report_id) pair — while any other integrity
    # failure (a phase deleted meanwhile, say) still fails the request. It is
    # a single statement, so the add lands whole or not at all.
    insert = pg_insert if db.get_bind().dialect.name == "postgresql" else sqlite_insert
    result = db.execute(
        insert(TournamentMatch)
        .values([
            {"tournament_id": tournament.id, "match_report_id": rid, "phase_id": phase_id}
            for rid in fresh
        ])
        .on_conflict_do_nothing(index_elements=["tournament_id", "match_report_id"])
        # Count the rows that landed from RETURNING: ``rowcount`` of a
        # multi-row insert is not reported by every driver (psycopg gives -1).
        .returning(TournamentMatch.id)
    )
    return len(result.all())


def remove_matches(
    db: Session, user_id: int, tournament_id: int, match_ids: list[str],
) -> int:
    tournament = _owned(db, user_id, tournament_id)
    wanted = list(dict.fromkeys(m for m in match_ids if isinstance(m, str)))
    if not wanted:
        return 0
    report_ids = select(MatchReport.id).where(
        MatchReport.user_id == user_id, MatchReport.match_id.in_(wanted),
    )
    result = db.execute(
        sa_delete(TournamentMatch).where(
            TournamentMatch.tournament_id == tournament.id,
            TournamentMatch.match_report_id.in_(report_ids),
        )
    )
    return int(getattr(result, "rowcount", 0) or 0)


# ``match_archive`` is imported inside the functions that need it: it lives in
# the ``app.api`` package, whose ``__init__`` imports the tournament routes,
# which import this module.


def _summaries_stmt(tournament_id: int) -> Any:
    from app.api import match_archive

    return (
        select(MatchReport, TournamentMatch.phase_id)
        .options(load_only(*match_archive.SUMMARY_COLUMNS))
        .join(TournamentMatch, TournamentMatch.match_report_id == MatchReport.id)
        .where(TournamentMatch.tournament_id == tournament_id)
    )


def list_member_reports(
    db: Session, tournament_id: int,
) -> list[tuple[MatchReport, int | None]]:
    """Member matches with their phase id, newest first.

    The reports carry only the summary columns (no audit log), so the public
    page can aggregate a whole tournament — capped at
    ``MAX_MATCHES_PER_TOURNAMENT`` rows — without loading match transcripts.
    """
    stmt = _summaries_stmt(tournament_id).order_by(
        func.coalesce(MatchReport.ended_at, 0.0).desc(), MatchReport.id.desc(),
    )
    return [(report, pid) for report, pid in db.execute(stmt).all()]


def list_match_summaries(db: Session, tournament_id: int) -> list[dict[str, Any]]:
    """Member matches as ``match_archive`` summaries (``oid`` is the skey).

    Each summary also carries the match's ``phase_id`` in this tournament
    (``None`` when unassigned).
    """
    from app.api import match_archive

    return [
        {**match_archive.summarize(report), "phase_id": pid}
        for report, pid in list_member_reports(db, tournament_id)
    ]


def tournaments_for_matches(
    db: Session, user_id: int, match_ids: list[str],
) -> dict[str, list[dict[str, Any]]]:
    """``match_id -> [{id, name}, ...]`` for the caller's reports list."""
    if not match_ids:
        return {}
    rows = db.execute(
        select(MatchReport.match_id, Tournament.id, Tournament.name)
        .join(TournamentMatch, TournamentMatch.match_report_id == MatchReport.id)
        .join(Tournament, Tournament.id == TournamentMatch.tournament_id)
        .where(
            Tournament.user_id == user_id,
            MatchReport.match_id.in_(match_ids),
        )
        .order_by(Tournament.name, Tournament.id)
    ).all()
    out: dict[str, list[dict[str, Any]]] = {}
    for match_id, tid, name in rows:
        out.setdefault(match_id, []).append({"id": int(tid), "name": name})
    return out


# -- phases ---------------------------------------------------------------


def _clean_phase_name(raw: str) -> str:
    name = " ".join((raw or "").split())
    if not name:
        raise TournamentError("Phase name must not be empty.")
    if len(name) > PHASE_NAME_MAX_LENGTH:
        raise TournamentError(
            f"Phase name must be at most {PHASE_NAME_MAX_LENGTH} characters."
        )
    return name


def list_phases(db: Session, tournament_id: int) -> list[TournamentPhase]:
    return list(db.execute(
        select(TournamentPhase)
        .where(TournamentPhase.tournament_id == tournament_id)
        .order_by(TournamentPhase.position, TournamentPhase.id)
    ).scalars().all())


def phases_by_tournament(
    db: Session, tournament_ids: list[int],
) -> dict[int, list[TournamentPhase]]:
    if not tournament_ids:
        return {}
    rows = db.execute(
        select(TournamentPhase)
        .where(TournamentPhase.tournament_id.in_(tournament_ids))
        .order_by(TournamentPhase.position, TournamentPhase.id)
    ).scalars().all()
    out: dict[int, list[TournamentPhase]] = {}
    for row in rows:
        out.setdefault(row.tournament_id, []).append(row)
    return out


@dataclass(frozen=True)
class PhaseSpec:
    """One entry of a tournament's phase list as a caller submits it.

    A flag left as ``None`` keeps an existing phase's current value (and
    means ``False`` for a new one), so a client that only renames or
    reorders never clears one by accident.
    """

    id: int | None
    name: str
    is_group: bool | None = None
    decides_winner: bool | None = None
    auto_add_target: bool | None = None


_PHASE_FLAGS = ("is_group", "decides_winner", "auto_add_target")


def _phase_flags(spec: PhaseSpec, current: TournamentPhase | None) -> dict[str, bool]:
    """*spec*'s flags, each ``None`` resolved to the phase's current value."""
    out: dict[str, bool] = {}
    for attr in _PHASE_FLAGS:
        value = getattr(spec, attr)
        if value is None:
            value = bool(getattr(current, attr)) if current is not None else False
        out[attr] = value
    return out


def set_phases(
    db: Session,
    user_id: int,
    tournament_id: int,
    phases: list[PhaseSpec],
) -> Tournament:
    """Replace the tournament's ordered phase list.

    An entry with an existing ``id`` keeps that phase (and its matches) while
    renaming / reordering / re-flagging it; ``id=None`` creates a phase.
    Phases left out are deleted — their matches stay in the tournament,
    unassigned. At most one phase may decide the winner, and at most one
    may be the phase automatically added matches are filed under.
    """
    return update_tournament(db, user_id, tournament_id, phases=phases)


def _set_phases(db: Session, tournament: Tournament, phases: list[PhaseSpec]) -> None:
    if len(phases) > MAX_PHASES_PER_TOURNAMENT:
        raise TournamentLimitError(
            f"An event can have at most {MAX_PHASES_PER_TOURNAMENT} phases."
        )
    cleaned = [(spec.id, _clean_phase_name(spec.name)) for spec in phases]
    folded = [name.casefold() for _, name in cleaned]
    if len(set(folded)) != len(folded):
        raise TournamentError("Phase names must be unique within an event.")
    existing = {p.id: p for p in list_phases(db, tournament.id)}
    kept_ids = [pid for pid, _ in cleaned if pid is not None]
    if len(set(kept_ids)) != len(kept_ids) or any(pid not in existing for pid in kept_ids):
        raise TournamentError("Unknown phase.")
    for existing_id, stale in existing.items():
        if existing_id not in kept_ids:
            db.delete(stale)
    db.flush()
    # A save can swap two names or reuse a just-deleted one; park the kept
    # phases on throwaway names first so the unique (tournament_id, name)
    # constraint never sees a transient duplicate.
    for kept_id in kept_ids:
        existing[kept_id].name = f"~{secrets.token_hex(16)}"
    db.flush()
    flags = [
        _phase_flags(spec, existing[spec.id] if spec.id is not None else None)
        for spec in phases
    ]
    if sum(f["decides_winner"] for f in flags) > 1:
        raise TournamentError("Only one phase can decide the winner.")
    if sum(f["auto_add_target"] for f in flags) > 1:
        raise TournamentError("Only one phase can receive automatically added matches.")
    for position, ((phase_id, name), phase_flags) in enumerate(
        zip(cleaned, flags, strict=True),
    ):
        row = existing[phase_id] if phase_id is not None else TournamentPhase(
            tournament_id=tournament.id,
        )
        row.name = name
        row.position = position
        for attr, value in phase_flags.items():
            setattr(row, attr, value)
        if phase_id is None:
            db.add(row)
    db.flush()


def set_match_phase(
    db: Session,
    user_id: int,
    tournament_id: int,
    match_ids: list[str],
    phase_id: int | None,
) -> int:
    """Move member matches into *phase_id* (``None`` = no phase). Returns rows changed."""
    tournament = _owned(db, user_id, tournament_id)
    if phase_id is not None:
        _phase_of(db, tournament, phase_id)
    wanted = list(dict.fromkeys(m for m in match_ids if isinstance(m, str)))
    if not wanted:
        return 0
    report_ids = select(MatchReport.id).where(
        MatchReport.user_id == user_id, MatchReport.match_id.in_(wanted),
    )
    rows = db.execute(
        select(TournamentMatch).where(
            TournamentMatch.tournament_id == tournament.id,
            TournamentMatch.match_report_id.in_(report_ids),
        )
    ).scalars().all()
    for row in rows:
        row.phase_id = phase_id
    db.flush()
    return len(rows)


# -- auto-add -------------------------------------------------------------


def auto_add_oids(db: Session, tournament_id: int) -> list[str]:
    return list(db.execute(
        select(TournamentAutoAdd.oid)
        .where(TournamentAutoAdd.tournament_id == tournament_id)
        .order_by(TournamentAutoAdd.oid)
    ).scalars().all())


def auto_add_oids_by_tournament(
    db: Session, tournament_ids: list[int],
) -> dict[int, list[str]]:
    if not tournament_ids:
        return {}
    rows = db.execute(
        select(TournamentAutoAdd.tournament_id, TournamentAutoAdd.oid)
        .where(TournamentAutoAdd.tournament_id.in_(tournament_ids))
        .order_by(TournamentAutoAdd.oid)
    ).all()
    out: dict[int, list[str]] = {}
    for tid, oid in rows:
        out.setdefault(int(tid), []).append(oid)
    return out


def set_auto_add_oids(
    db: Session, user_id: int, tournament_id: int, oids: list[str],
) -> Tournament:
    """Replace the overlays whose finished matches join this tournament."""
    return update_tournament(db, user_id, tournament_id, auto_add_oids=oids)


def _set_auto_add_oids(db: Session, tournament: Tournament, oids: list[str]) -> None:
    wanted = list(dict.fromkeys(oids))
    for oid in wanted:
        if overlays_service.get_overlay(db, tournament.user_id, oid) is None:
            raise TournamentError(f"Unknown scoreboard: {oid!r}.")
    db.execute(
        sa_delete(TournamentAutoAdd)
        .where(TournamentAutoAdd.tournament_id == tournament.id)
    )
    db.add_all(
        TournamentAutoAdd(tournament_id=tournament.id, oid=oid) for oid in wanted
    )
    db.flush()


def auto_add_report(db: Session, user_id: int, oid: str, report_id: int) -> int:
    """Add a just-archived report to every tournament following its overlay.

    Called from ``match_archive.archive_match`` inside the archive
    transaction. A tournament already at the cap is skipped (and logged)
    rather than failing the archive. The match is filed under the
    tournament's auto-add phase when it has one.
    """
    tournament_ids = db.execute(
        select(Tournament.id)
        .join(TournamentAutoAdd, TournamentAutoAdd.tournament_id == Tournament.id)
        .where(Tournament.user_id == user_id, TournamentAutoAdd.oid == oid)
    ).scalars().all()
    targets = {
        int(tid): int(pid)
        for tid, pid in db.execute(
            select(TournamentPhase.tournament_id, TournamentPhase.id).where(
                TournamentPhase.tournament_id.in_(tournament_ids),
                TournamentPhase.auto_add_target.is_(True),
            )
        ).all()
    } if tournament_ids else {}
    added = 0
    for tid in tournament_ids:
        if match_count(db, tid) >= MAX_MATCHES_PER_TOURNAMENT:
            logger.warning("Tournament %s is full; match not auto-added.", tid)
            continue
        db.add(TournamentMatch(
            tournament_id=tid, match_report_id=report_id, phase_id=targets.get(tid),
        ))
        added += 1
    if added:
        db.flush()
    return added


def clear_auto_add_for_overlay(db: Session, user_id: int, oid: str) -> int:
    """Stop following a deleted overlay (a recreated oid must not inherit it)."""
    owned = select(Tournament.id).where(Tournament.user_id == user_id)
    result = db.execute(
        sa_delete(TournamentAutoAdd).where(
            TournamentAutoAdd.oid == oid,
            TournamentAutoAdd.tournament_id.in_(owned),
        )
    )
    return int(getattr(result, "rowcount", 0) or 0)


# -- public (share-token) surface -----------------------------------------


def get_by_share_token(db: Session, token: str) -> Tournament | None:
    if not token or len(token) > 64:
        return None
    return db.execute(
        select(Tournament).where(Tournament.share_token == token)
    ).scalar_one_or_none()


def share_token_member(
    db: Session, token: str, match_id: str,
) -> tuple[Tournament, int | None] | None:
    """The tournament *token* names and *match_id*'s phase id in it, iff the
    match is one of its members."""
    tournament = get_by_share_token(db, token)
    if tournament is None:
        return None
    member = db.execute(
        select(TournamentMatch.phase_id)
        .join(MatchReport, MatchReport.id == TournamentMatch.match_report_id)
        .where(
            TournamentMatch.tournament_id == tournament.id,
            MatchReport.match_id == match_id,
        )
    ).first()
    return (tournament, member[0]) if member is not None else None


def share_token_grants(db: Session, token: str, match_id: str) -> Tournament | None:
    """The tournament *token* names, iff *match_id* is one of its members."""
    found = share_token_member(db, token, match_id)
    return found[0] if found is not None else None


def list_sibling_reports(
    db: Session, tournament_id: int, match_id: str, phase_id: int | None, limit: int,
) -> list[tuple[MatchReport, int | None]]:
    """Up to *limit* member matches other than *match_id*: those filed under
    *phase_id* first (``None`` = unassigned), each group newest first."""
    # Phase ids start at 1, so 0 stands in for "no phase" on both sides.
    other_phase = func.coalesce(TournamentMatch.phase_id, 0) != (phase_id or 0)
    stmt = (
        _summaries_stmt(tournament_id)
        .where(MatchReport.match_id != match_id)
        .order_by(
            other_phase,
            func.coalesce(MatchReport.ended_at, 0.0).desc(), MatchReport.id.desc(),
        )
        .limit(limit)
    )
    return [(report, pid) for report, pid in db.execute(stmt).all()]
