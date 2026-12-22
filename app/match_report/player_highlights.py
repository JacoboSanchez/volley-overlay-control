"""The "Top players" section of the match report.

Per team with recorded players: who stood out in each thing, how the top
scorers added up their points through the match, and everybody's points by
set. Like :mod:`app.match_report.players`, it only reads the audit log.
"""

from __future__ import annotations

from collections.abc import Callable

from app.match_report.cards import _pct
from app.match_report.i18n import t as _t
from app.match_report.players import (
    SCORING_TYPES,
    PlayerLine,
    TeamPlayers,
    concerned_team,
    player_of,
)
from app.match_report.sections import ReportData, _esc, _section
from app.match_report.stats import _result_set, _running_score_pair
from app.match_report.team_charts import stretch_of

#: A card needs at least this much to name somebody.
_MIN_TO_STAND_OUT = 2
#: More names than this on one card stand for nobody in particular.
_MAX_TIED = 2
_MAX_LINES = 5
_MAX_LABEL = 22

#: ``(rally, set, player id)`` of every point a player scored.
Score = tuple[int, int | None, int]


class _MatchPoints:
    """The rallies of the match, and who scored them for each team."""

    def __init__(self, audit: list[dict], data: ReportData) -> None:
        self.rallies = 0
        #: Rallies played before each set, in order.
        self.set_starts: list[tuple[int, int]] = []
        self.scores: dict[int, list[Score]] = {1: [], 2: []}
        #: Points per player in the last stretch of the sets.
        self.finish: dict[int, dict[int, int]] = {1: {}, 2: {}}
        for record in audit:
            params = record.get("params") or {}
            if record.get("action") != "add_point" or params.get("undo"):
                continue
            set_num = _result_set(record)
            # Going back to correct an earlier set does not start it again.
            if set_num and (not self.set_starts or self.set_starts[-1][0] < set_num):
                self.set_starts.append((set_num, self.rallies))
            self.rallies += 1
            player = player_of(params)
            team = concerned_team(params)
            if player is None or team is None or params["point_type"] not in SCORING_TYPES:
                continue
            self.scores[team].append((self.rallies, set_num, player["id"]))
            pair = _running_score_pair(record)
            if pair is None or set_num is None:
                continue
            before = (pair[0] - (team == 1), pair[1] - (team == 2))
            if stretch_of(before, data.points_limit(set_num)) == 2:
                self.finish[team][player["id"]] = self.finish[team].get(player["id"], 0) + 1


def _players(team: TeamPlayers) -> dict[int, PlayerLine]:
    return {key: line for key, line in team.scopes[None].items() if key is not None}


def _label(line: PlayerLine) -> str:
    return f"#{line.number} {line.name}"


def _cards(
    players: dict[int, PlayerLine], finish: dict[int, int], team_points: int, locale: str,
) -> str:
    def points(n: int) -> str:
        return _t(locale, "pointsValue", n=n)

    def scorer(n: int) -> str:
        if not team_points:
            return points(n)
        return f"{points(n)} · {_t(locale, 'topShare', pct=_pct(n, team_points))}"

    kinds: list[tuple[str, Callable[[int, PlayerLine], int], Callable[[int], str]]] = [
        ("topScorer", lambda _, p: p.points, scorer),
        ("topKills", lambda _, p: p.counts["kill"], str),
        ("topAces", lambda _, p: p.counts["ace"], str),
        ("topBlocks", lambda _, p: p.counts["block"], str),
        ("topBalance", lambda _, p: p.points - p.errors, lambda n: f"+{n}"),
        ("topFinish", lambda key, _: finish.get(key, 0), points),
    ]
    cards = []
    for key, value_of, show in kinds:
        values = {pid: value_of(pid, line) for pid, line in players.items()}
        best = max(values.values())
        winners = [players[pid] for pid, value in values.items() if value == best]
        if best < _MIN_TO_STAND_OUT or len(winners) > _MAX_TIED:
            continue
        winners.sort(key=lambda p: (p.number or 0, p.name))
        names = " · ".join(_label(p) for p in winners)
        cards.append(
            f'<div class="highlight"><div class="label">{_esc(_t(locale, key))}</div>'
            f'<div class="value">{_esc(names)}</div>'
            f'<div class="detail">{_esc(show(best))}</div></div>'
        )
    return f'<div class="highlights">{"".join(cards)}</div>' if cards else ""


def _spread(targets: list[float], gap: float, low: float, high: float) -> list[float]:
    """Move sorted label positions apart by at least *gap*, inside the plot."""
    out: list[float] = []
    for y in targets:
        out.append(max(y, low, out[-1] + gap if out else low))
    limit = high
    for i in range(len(out) - 1, -1, -1):
        out[i] = min(out[i], limit)
        limit = out[i] - gap
    return out


def _race_chart(
    team: int, players: dict[int, PlayerLine], match: _MatchPoints, data: ReportData,
) -> str:
    """Points of the top scorers as they added up, the best one highlighted.

    Drawn twice, for wide and for narrow pages (the stylesheet shows one):
    scaling a single drawing down to a phone would make it unreadable.
    """
    top = sorted(
        ((pid, line) for pid, line in players.items() if line.points),
        key=lambda item: (-item[1].points, item[1].errors, item[1].number or 0),
    )[:_MAX_LINES]
    if len(top) < 2 or top[0][1].points < 3:
        return ""
    return (
        f'<div class="tp-chart"><h4>{_esc(_t(data.locale, "topRace"))}</h4>'
        f"{_race_svg(team, top, match, data.locale, narrow=False)}"
        f"{_race_svg(team, top, match, data.locale, narrow=True)}</div>"
    )


def _race_svg(
    team: int, top: list[tuple[int, PlayerLine]], match: _MatchPoints, locale: str,
    *, narrow: bool,
) -> str:
    width, height = (340, 230) if narrow else (800, 260)
    left, right, top_pad, bottom = (22, 66, 24, 8) if narrow else (34, 210, 28, 12)
    plot_w, plot_h = width - left - right, height - top_pad - bottom
    peak = top[0][1].points
    base_y = top_pad + plot_h

    def x_at(rally: float) -> float:
        return left + plot_w * rally / match.rallies

    def y_at(points: float) -> float:
        return base_y - plot_h * points / peak

    step = max(1, -(-peak // 4))
    parts = [
        f'<line class="race-grid" x1="{left}" y1="{y_at(n):.1f}" x2="{left + plot_w}" y2="{y_at(n):.1f}" />'
        f'<text class="race-axis" x="{left - 8}" y="{y_at(n) + 4:.1f}" text-anchor="end">{n}</text>'
        for n in range(0, peak + 1, step)
    ]
    for i, (number, start) in enumerate(match.set_starts):
        later = match.set_starts[i + 1:]
        end = later[0][1] if later else match.rallies
        if start:
            parts.append(
                f'<line class="race-divider" x1="{x_at(start):.1f}" y1="{top_pad - 8}" '
                f'x2="{x_at(start):.1f}" y2="{base_y}" />'
            )
        parts.append(
            f'<text class="race-axis" x="{x_at((start + end) / 2):.1f}" y="{top_pad - 12}" '
            f'text-anchor="middle">{_esc(_t(locale, "setLabel", n=number))}</text>'
        )
    label_ys = _spread([y_at(line.points) for _, line in top], 16 if narrow else 20, top_pad, base_y)
    lead = 10 if narrow else 16
    # Last first, so the best scorer's line stays on top of the others.
    for (pid, line), label_y in reversed(list(zip(top, label_ys, strict=True))):
        path = [f"M{left:.1f},{base_y:.1f}"]
        total = 0
        for rally, _, who in match.scores[team]:
            if who == pid:
                total += 1
                path.append(f"H{x_at(rally):.1f}V{y_at(total):.1f}")
        path.append(f"H{left + plot_w:.1f}")
        cls = f" t{team}" if pid == top[0][0] else ""
        end_x, end_y = left + plot_w, y_at(line.points)
        name = _label(line)
        if narrow:  # the table below has the names
            short = f"#{line.number}"
        else:
            short = name if len(name) <= _MAX_LABEL else name[: _MAX_LABEL - 1] + "…"
        # Wide letters can outgrow the margin even when shortened: squeeze those.
        room = right - lead - 8
        size = sum(1.0 if c in "MWmw@" else 0.72 if c.isupper() else 0.6 for c in short) + 2.6
        fit = (
            f' textLength="{room}" lengthAdjust="spacingAndGlyphs"'
            if size * (12 if narrow else 14) > room else ""
        )
        parts.append(
            f'<g class="race{cls}"><title>{_esc(name)}: {line.points}</title>'
            f'<path class="race-line" d="{"".join(path)}" />'
            f'<path class="race-lead" d="M{end_x:.1f},{end_y:.1f}L{end_x + lead},{label_y:.1f}" />'
            f'<circle class="race-end" cx="{end_x:.1f}" cy="{end_y:.1f}" r="4.5" />'
            f'<text class="race-name" x="{end_x + lead + 4:.1f}" y="{label_y + 4:.1f}"{fit}>'
            f'{_esc(short)} · <tspan class="race-num">{line.points}</tspan></text></g>'
        )
    aria = _t(
        locale, "topRaceAria",
        players=", ".join(f"{_label(line)} {line.points}" for _, line in top),
    )
    return (
        f'<svg class="race-chart {"race-narrow" if narrow else "race-wide"}" '
        f'viewBox="0 0 {width} {height}" role="img" '
        f'aria-label="{_esc(aria, quote=True)}">{"".join(parts)}</svg>'
    )


def _set_map(team: TeamPlayers, players: dict[int, PlayerLine], number: int, locale: str) -> str:
    """Players by sets: the points of each, on a deeper shade the more there are."""
    # A set with only untyped points still counts: everyone has a 0 there.
    sets = sorted(scope for scope in {*team.scopes, *team.untyped} if scope is not None)
    scorers = sorted(
        ((pid, line) for pid, line in players.items() if line.points),
        key=lambda item: (-item[1].points, item[1].errors, item[1].number or 0),
    )
    if len(sets) < 2 or len(scorers) < 2:
        return ""

    def points(pid: int, set_num: int) -> int:
        line = team.scopes.get(set_num, {}).get(pid)
        return line.points if line else 0

    peak = max(points(pid, n) for pid, _ in scorers for n in sets)
    head = "".join(f'<th scope="col">{_esc(_t(locale, "setLabel", n=n))}</th>' for n in sets)
    rows = []
    for pid, line in scorers:
        cells = "".join(
            f'<td><span class="tp-cell"><span class="tp-shade t{number}" '
            f'style="opacity:{0.45 * points(pid, n) / peak:.2f}"></span><b>{points(pid, n)}</b></span></td>'
            for n in sets
        )
        rows.append(f'<tr><th scope="row">{_esc(_label(line))}</th>{cells}</tr>')
    return (
        f'<div class="tp-chart"><h4>{_esc(_t(locale, "topBySet"))}</h4>'
        f'<div class="pl-scroll"><table class="tp-map"><thead><tr><th scope="col">'
        f'{_esc(_t(locale, "playersPlayer"))}</th>{head}</tr></thead>'
        f'<tbody>{"".join(rows)}</tbody></table></div></div>'
    )


def render_player_highlights(
    audit: list[dict], teams: dict[int, TeamPlayers], data: ReportData,
) -> str:
    """Cards and charts of the players who stood out, for each team with players."""
    if not teams:
        return ""
    match = _MatchPoints(audit, data)
    totals = data.stats.get("total_points_by_team") or {}
    blocks = []
    for number, team in sorted(teams.items()):
        players = _players(team)
        body = (
            _cards(players, match.finish[number], totals.get(number) or 0, data.locale)
            + _race_chart(number, players, match, data)
            + _set_map(team, players, number, data.locale)
        )
        if body:
            blocks.append(
                f'<div class="card pad tp-team"><h3><span class="dot t{number}"></span>'
                f"{_esc(data.names[number - 1])}</h3>{body}</div>"
            )
    if not blocks:
        return ""
    return _section(_t(data.locale, "topPlayers"), "".join(blocks))
