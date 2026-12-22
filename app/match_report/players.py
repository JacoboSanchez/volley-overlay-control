"""The per-player section of the match report.

Built from the audit log alone: a point recorded for a player carries that
player's number and name, so the report never depends on the roster, which may
have changed since. A team shows up only if some point of the match names one
of its players.
"""

from __future__ import annotations

import html
from collections import Counter
from dataclasses import dataclass, field

from app.match_report.cards import error_cause_key
from app.match_report.controls import scope_tabs
from app.match_report.i18n import t as _t
from app.match_report.stats import _result_set, _running_score_pair

_esc = html.escape

#: Table columns, in order: the ways a player scores, then their errors.
SCORING_TYPES = ("kill", "ace", "block")
_COLUMN_KEYS = {
    "kill": "playersKill", "ace": "playersAce", "block": "playersBlock",
    "opp_error": "playersErrors",
}
_SHORT_HEADINGS = ("playersKill", "playersBlock", "playersErrors", "playersBalance")


@dataclass(frozen=True)
class PlayerError:
    cause: str
    set_number: int | None
    score: tuple[int, int] | None


@dataclass
class PlayerLine:
    """What one player did; ``number`` is ``None`` for the unassigned row."""

    number: int | None = None
    name: str = ""
    error_log: list[PlayerError] = field(default_factory=list)
    #: The player's roster; ``None`` too for points recorded before it was kept.
    roster_id: int | None = None
    counts: dict[str, int] = field(default_factory=lambda: dict.fromkeys(_COLUMN_KEYS, 0))

    @property
    def points(self) -> int:
        return sum(self.counts[k] for k in SCORING_TYPES)

    @property
    def errors(self) -> int:
        return self.counts["opp_error"]

    @property
    def actions(self) -> int:
        return self.points + self.errors


def player_of(params: dict) -> dict | None:
    """The well-formed player tag of an ``add_point``, if it has one."""
    player = params.get("player")
    if (
        isinstance(player, dict)
        and isinstance(player.get("name"), str)
        and isinstance(player.get("number"), int)
        and isinstance(player.get("id"), int)
    ):
        return player
    return None


def concerned_team(params: dict) -> int | None:
    """Whose player the point is about: the rival's for an opponent error."""
    team = params.get("team")
    if team not in (1, 2) or params.get("point_type") not in _COLUMN_KEYS:
        return None
    return 3 - team if params["point_type"] == "opp_error" else team


@dataclass
class TeamPlayers:
    """One team's lines: ``scopes[None]`` is the match, ``scopes[n]`` set n."""

    scopes: dict[int | None, dict[int | None, PlayerLine]] = field(default_factory=dict)
    #: Points the team won that nobody classified, so they are in no line.
    untyped: dict[int | None, int] = field(default_factory=dict)


def collect_players(audit: list[dict], *, named: bool = True) -> dict[int, TeamPlayers]:
    """Per-player tallies of the (already collapsed) audit log, by team.

    Only teams with at least one named player are returned, or both with
    *named* off. The unassigned line (key ``None``) holds the team's points
    and errors without a player.
    """
    teams = {1: TeamPlayers(), 2: TeamPlayers()}
    labels: dict[int, dict] = {}
    for record in audit:
        params = record.get("params") or {}
        if record.get("action") != "add_point" or params.get("undo"):
            continue
        number = _result_set(record)
        scopes = {None, number}
        team = concerned_team(params)
        if team is None:
            if params.get("team") in (1, 2):
                untyped = teams[params["team"]].untyped
                for scope in scopes:
                    untyped[scope] = untyped.get(scope, 0) + 1
            continue
        player = player_of(params)
        if player:
            labels[player["id"]] = player  # the latest number and name win
        key = player["id"] if player else None
        error = None
        if params["point_type"] == "opp_error":
            error = PlayerError(error_cause_key(params.get("error_type")), number, _running_score_pair(record))
        for scope in scopes:
            line = teams[team].scopes.setdefault(scope, {}).setdefault(key, PlayerLine())
            line.counts[params["point_type"]] += 1
            if error is not None:
                line.error_log.append(error)

    result = {}
    for number, data in teams.items():
        if named and not any(key is not None for key in data.scopes.get(None, {})):
            continue
        for lines in data.scopes.values():
            for key, line in lines.items():
                if key is not None:
                    line.number, line.name = labels[key]["number"], labels[key]["name"]
                    line.roster_id = labels[key].get("roster_id")
        result[number] = data
    return result


def _row(line: PlayerLine, label: str, *, widest: int, css: str = "") -> str:
    cells = "".join(f"<td>{line.counts[k]}</td>" for k in _COLUMN_KEYS)
    balance = line.points - line.errors
    sign = "+" if balance > 0 else "\u2212" if balance < 0 else ""
    bar_html = (
        f'<div class="pl-bar" style="width:{100 * line.points / widest:.0f}%" '
        'aria-hidden="true"></div>'
        if widest and line.points else ""
    )
    return (
        f'<tr{css}><th scope="row">{label}{bar_html}</th><td class="pl-pts">{line.points}</td>'
        f"{cells}<td>{sign}{abs(balance)}</td></tr>"
    )


def _heading(key: str, locale: str) -> str:
    """Column name, with a short form for phones where a whole one is long."""
    full = _esc(_t(locale, key))
    if key not in _SHORT_HEADINGS:
        return full
    short = _esc(_t(locale, f"{key}Short"))
    return (
        f'<span class="pl-full">{full}</span>'
        f'<abbr class="pl-short" title="{full}">{short}</abbr>'
    )


def _table(lines: dict[int | None, PlayerLine], untyped: int, locale: str, widest: int) -> str:
    players = sorted(
        (line for key, line in lines.items() if key is not None),
        key=lambda p: (-p.points, p.errors, p.number, p.name),
    )
    rows = [
        _row(p, f'<span class="pl-num">{p.number}</span> {_esc(p.name)}', widest=widest)
        for p in players
    ]
    unassigned = lines.get(None)
    if unassigned:
        rows.append(_row(
            unassigned, _esc(_t(locale, "playersUnassigned")), widest=0, css=' class="dim"',
        ))
    total = PlayerLine()
    for line in lines.values():
        for kind, n in line.counts.items():
            total.counts[kind] += n
    head = "".join(
        f'<th scope="col">{_heading(key, locale)}</th>'
        for key in ("playersPlayer", "playersPoints", *_COLUMN_KEYS.values(), "playersBalance")
    )
    note = (
        f'<p class="pt-causes">{_esc(_t(locale, "playersUntyped", n=untyped))}</p>'
        if untyped else ""
    )
    return (
        f'<div class="pl-scroll"><table class="pl-table"><thead><tr>{head}</tr></thead>'
        f'<tbody>{"".join(rows)}</tbody>'
        f'<tfoot>{_row(total, _esc(_t(locale, "playersTotal")), widest=0)}</tfoot></table></div>{note}'
    )


def render_players(
    players: dict[int, TeamPlayers], names: tuple[str, str], locale: str, *, set_count: int = 0,
) -> str:
    """One card per team with player data; nothing when there is none.

    The match / set choice is a group of radio buttons that needs no script:
    each one shows the panel that follows it (see ``.pl-tabs``).
    """
    if not players:
        return ""
    numbers = sorted({
        n for team in players.values() for n in {*team.scopes, *team.untyped} if n is not None
    })
    scopes: list[int | None] = [None]
    if len(numbers) > 1 or set_count > 1:
        scopes.extend(numbers)
    panels: list[tuple[int | None, str]] = []
    for scope in scopes:
        widest = max(
            (line.points for data in players.values()
             for key, line in data.scopes.get(scope, {}).items() if key is not None),
            default=0,
        )
        cards = "".join(
            _player_card(team, data, scope, names[team - 1], locale, widest)
            for team, data in sorted(players.items())
            if scope in data.scopes or scope in data.untyped
        )
        panels.append((scope, f'<div class="player-grid">{cards}</div>'))
    heading = _t(locale, "playersSection")
    tabs = scope_tabs(locale, "players", heading, panels)
    return (
        f'<section class="block"><h2>{_esc(heading)}</h2>'
        f'<p class="hint">{_esc(_t(locale, "playersHint"))}</p>{tabs}</section>'
    )


def _player_card(team: int, data: TeamPlayers, scope: int | None, name: str, locale: str, widest: int) -> str:
    lines = data.scopes.get(scope, {})
    total = sum(line.actions for line in lines.values())
    assigned = sum(line.actions for key, line in lines.items() if key is not None)
    coverage = (
        _t(locale, "assignedActions", n=assigned, total=total)
        if assigned else _t(locale, "noPlayerTags")
    )
    if not assigned:
        # Keep the original unassigned totals accessible without suggesting
        # individual statistics exist or showing an empty table by default.
        return (
            f'<details class="unassigned-team"><summary>{_esc(name)} · {_esc(coverage)}</summary>'
            f'{_table(lines, data.untyped.get(scope, 0), locale, widest)}'
            f'{_error_list(lines, locale)}</details>'
        )
    return (
        f'<div class="card pad pl-team" data-team="{team}"><h3><span class="dot t{team}"></span>'
        f'{_esc(name)} <small>{_esc(coverage)}</small></h3>'
        f'{_table(lines, data.untyped.get(scope, 0), locale, widest)}'
        f'{_error_list(lines, locale)}</div>'
    )


def _error_item(event: PlayerError, locale: str) -> str:
    context = []
    if event.set_number is not None:
        context.append(_t(locale, "setLabel", n=event.set_number))
    if event.score is not None:
        context.append(f"{event.score[0]}–{event.score[1]}")
    return (
        f'<li><span>{_esc(" · ".join(context))}</span>'
        f'<span>{_esc(_t(locale, event.cause))}</span></li>'
    )


def _error_list(lines: dict[int | None, PlayerLine], locale: str) -> str:
    entries = []
    for line in sorted(lines.values(), key=lambda p: (p.number is None, -p.errors, p.number)):
        if not line.error_log:
            continue
        name = _t(locale, "playersUnassigned") if line.number is None else f"#{line.number} {line.name}"
        counts = Counter(event.cause for event in line.error_log)
        badges = "".join(
            f'<span>{_esc(_t(locale, cause))} <b>{count}</b></span>'
            for cause, count in counts.most_common()
        )
        events = "".join(_error_item(event, locale) for event in line.error_log)
        entries.append(
            f'<details class="player-error"><summary>{_esc(name)} <b>({line.errors})</b>'
            f'<span class="error-tags">{badges}</span></summary><ol>{events}</ol></details>'
        )
    if not entries:
        return ""
    return (
        f'<h4>{_esc(_t(locale, "errorPlayers"))} · {sum(p.errors for p in lines.values())}</h4>'
        f'<p class="hint">{_esc(_t(locale, "errorHint"))}</p>{"".join(entries)}'
    )
