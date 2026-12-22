"""A roster's statistics across the matches it was used in.

An archived match keeps, in ``final_state``, the roster each team used, and in
its audit log the player of every point. Both are read as they were saved, so
editing a match's points (or deleting the match) shows here at once.
"""

from __future__ import annotations

from typing import Literal

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app import rosters_service
from app.api.schemas import (
    RosterStatsLineOut,
    RosterStatsMatchOut,
    RosterStatsOut,
    RosterStatsPlayerOut,
    RosterStatsTournamentOut,
)
from app.db.models.report import MatchReport
from app.db.models.roster import PlayerRoster, RosterPlayer
from app.db.models.tournament import Tournament, TournamentMatch
from app.match_report.players import SCORING_TYPES, PlayerLine, collect_players
from app.match_report.stats import _collapse_undos, _safe_int, _trim_pregame

#: Newest matches read; each one is a whole audit log.
MAX_MATCHES = 500


_TEAMS: tuple[Literal[1, 2], ...] = (1, 2)


def _without(
    lines: dict[int | None, PlayerLine], roster_id: int, strangers: set[int],
) -> dict[int | None, PlayerLine]:
    """*lines* with what players of other rosters did moved to nobody's line.

    *strangers* are those known today, for points that do not say the roster.
    """
    out: dict[int | None, PlayerLine] = {}
    for key, line in lines.items():
        ours = (
            key not in strangers if line.roster_id is None else line.roster_id == roster_id
        )
        if key is not None and ours:
            out[key] = line
            continue
        nobody = out.setdefault(None, PlayerLine())
        for kind in (*SCORING_TYPES, "opp_error"):
            nobody.counts[kind] += line.counts[kind]
    return out


def roster_stats(db: Session, user_id: int, roster_id: int) -> RosterStatsOut:
    """Every match of *user_id* that used the roster, newest first."""
    roster = rosters_service.get_roster(db, user_id, roster_id)
    used = [
        MatchReport.final_state[f"team_{team}"]["roster_id"].as_integer() == roster_id
        for team in (1, 2)
    ]
    mine = (MatchReport.user_id == user_id, or_(*used))
    total = db.execute(
        select(func.count()).select_from(MatchReport).where(*mine)
    ).scalar_one()
    rows = db.execute(
        select(
            MatchReport.id,
            MatchReport.match_id,
            MatchReport.ended_at,
            MatchReport.winning_team,
            MatchReport.team_1_name,
            MatchReport.team_2_name,
            MatchReport.final_state,
            MatchReport.audit_log,
        )
        .where(*mine)
        .order_by(func.coalesce(MatchReport.ended_at, 0.0).desc(), MatchReport.id.desc())
        .limit(MAX_MATCHES)
        # One log at a time: together they can take a lot of memory.
        .execution_options(yield_per=20)
    )

    # A board that changed roster during the match has points of both.
    strangers = set(db.execute(
        select(RosterPlayer.id)
        .join(PlayerRoster, PlayerRoster.id == RosterPlayer.roster_id)
        .where(PlayerRoster.user_id == user_id, PlayerRoster.id != roster_id)
    ).scalars())

    recorded: dict[int, tuple[int, str]] = {}
    matches: list[tuple[int, RosterStatsMatchOut]] = []
    for row in rows:
        state = row.final_state or {}
        players = collect_players(_collapse_undos(_trim_pregame(row.audit_log or [])), named=False)
        for team in _TEAMS:
            own = state.get(f"team_{team}") or {}
            if own.get("roster_id") != roster_id:
                continue
            rival = state.get(f"team_{3 - team}") or {}
            lines = _without(players[team].scopes.get(None, {}), roster_id, strangers)
            for key, line in lines.items():
                if key is not None and line.number is not None:
                    recorded.setdefault(key, (line.number, line.name))
            matches.append((row.id, RosterStatsMatchOut(
                match_id=row.match_id,
                team=team,
                ended_at=row.ended_at,
                rival_name=row.team_2_name if team == 1 else row.team_1_name,
                won=row.winning_team == team if row.winning_team in (1, 2) else None,
                sets_won=_safe_int(own.get("sets"), 0),
                sets_lost=_safe_int(rival.get("sets"), 0),
                tournament_ids=[],
                untyped=players[team].untyped.get(None, 0),
                lines=[
                    RosterStatsLineOut(
                        player_id=key,
                        kill=line.counts["kill"],
                        ace=line.counts["ace"],
                        block=line.counts["block"],
                        error=line.errors,
                    )
                    for key, line in lines.items()
                ],
            )))

    tournaments: dict[int, str] = {}
    by_report: dict[int, list[int]] = {}
    for report_id, tournament_id, name in db.execute(
        select(TournamentMatch.match_report_id, Tournament.id, Tournament.name)
        .join(Tournament, Tournament.id == TournamentMatch.tournament_id)
        .join(MatchReport, MatchReport.id == TournamentMatch.match_report_id)
        .where(Tournament.user_id == user_id, *mine)
        .order_by(Tournament.name, Tournament.id)
    ):
        tournaments[tournament_id] = name
        by_report.setdefault(report_id, []).append(tournament_id)
    for report_id, match in matches:
        match.tournament_ids = by_report.get(report_id, [])
    seen = {t for _, match in matches for t in match.tournament_ids}

    current = {p.id: (p.number, p.name) for p in roster.players}
    return RosterStatsOut(
        team_name=roster.display_team_name,
        category=roster.category,
        players=[
            RosterStatsPlayerOut(id=key, number=number, name=name, in_roster=key in current)
            for key, (number, name) in {**recorded, **current}.items()
        ],
        matches=[match for _, match in matches],
        omitted=max(0, total - MAX_MATCHES),
        tournaments=[
            RosterStatsTournamentOut(id=key, name=name)
            for key, name in tournaments.items() if key in seen
        ],
    )
