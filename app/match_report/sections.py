"""Section renderers for the match report page.

Everything here is derived from the archived snapshot alone (final state +
collapsed audit log). What a report can show depends on what was recorded:

* **Final result only** (no point-by-point log): the hero and a reduced
  head-to-head built from the per-set scores.
* **Point-by-point log**: also who led the scoreboard, the full
  head-to-head, the match-long lead chart and the set-by-set cards.
* **Tagged points** (opt-in scouting tags): also how the points were won.

Team colours never appear as literal values in these fragments: the SVG and
bar elements carry ``t1`` / ``t2`` classes that the page stylesheet paints
from its scheme-aware ``--t1-chart`` / ``--t2-chart`` variables.
"""

from __future__ import annotations

import html
from dataclasses import dataclass, field
from typing import Any

from app.api.schemas import ERROR_TYPES
from app.match_report.cards import _ET_LABEL_KEYS, _PT_LABEL_KEYS, _fmt_seconds, _pct
from app.match_report.i18n import t as _t
from app.match_report.render import _initials
from app.match_report.stats import (
    _is_score_action,
    _result_set,
    _running_score_pair,
    _without_interim_edits,
)

_esc = html.escape


# ---------------------------------------------------------------------------
# Per-set flow, from the audit log
# ---------------------------------------------------------------------------


@dataclass
class SetFlow:
    """One set as the audit log tells it."""

    number: int
    # Running score after each scoring record, in order.
    pairs: list[tuple[int, int]] = field(default_factory=list)
    # ``(team, scoring records before it)`` per timeout.
    timeouts: list[tuple[int, int]] = field(default_factory=list)
    edits: set[int] = field(default_factory=set)
    # Rally winners since the last manual edit, which hides who won the points
    # it covers. Includes rallies whose post-point score is missing.
    point_winners: list[int] = field(default_factory=list)

    @property
    def diffs(self) -> list[int]:
        return [a - b for a, b in self.pairs]

    @property
    def rally_diffs(self) -> list[int]:
        """Lead after each rally with a known score, ignoring manual edits."""
        return [d for i, d in enumerate(self.diffs) if i not in self.edits]

    @property
    def rally_winners(self) -> list[int | None]:
        """Who won each rally; ``None`` where the score did not move by one
        point for exactly one team (a manual score edit)."""
        out: list[int | None] = []
        prev = (0, 0)
        for index, pair in enumerate(self.pairs):
            step = (pair[0] - prev[0], pair[1] - prev[1])
            winner = 1 if step == (1, 0) else 2 if step == (0, 1) else None
            out.append(None if index in self.edits else winner)
            prev = pair
        return out

    def best_run(self, team: int) -> int:
        best = run = 0
        for winner in self.rally_winners:
            run = run + 1 if winner == team else 0
            best = max(best, run)
        return best

    def biggest_lead(self, team: int) -> int:
        sign = 1 if team == 1 else -1
        return max([0, *(sign * d for d in self.diffs)])

    @property
    def ties(self) -> int:
        """Times the set was level after a rally."""
        return self.rally_diffs.count(0)

    def timeout_count(self, team: int) -> int:
        return sum(1 for t, _ in self.timeouts if t == team)


def set_flows(audit: list[dict]) -> dict[int, SetFlow]:
    """Group the (already collapsed) audit log into per-set flows."""
    flows: dict[int, SetFlow] = {}
    for record in _without_interim_edits(audit):
        number = _result_set(record)
        if number is None:
            continue
        flow = flows.setdefault(number, SetFlow(number))
        if _is_score_action(record):
            team = (record.get("params") or {}).get("team")
            if record["action"] == "add_point" and team in (1, 2):
                flow.point_winners.append(int(team))
            elif record["action"] == "set_score":
                flow.point_winners.clear()
            pair = _running_score_pair(record)
            if pair is not None:
                if record["action"] == "set_score":
                    flow.edits.add(len(flow.pairs))
                flow.pairs.append(pair)
        elif record.get("action") == "add_timeout":
            team = (record.get("params") or {}).get("team")
            if team in (1, 2):
                flow.timeouts.append((team, len(flow.pairs)))
    return flows


@dataclass(frozen=True)
class ReportData:
    """What the section renderers need to know about one match."""

    locale: str
    names: tuple[str, str]
    sets_won: tuple[int, int]
    # Final per-set scores of the sets that were played, in order.
    set_scores: tuple[tuple[int, int], ...]
    flows: dict[int, SetFlow]
    stats: dict[str, Any]
    # The match rules: points to win a set, the deciding one, and how many
    # sets the match can have.
    set_points: int = 25
    last_set_points: int = 15
    sets_limit: int = 5

    def points_limit(self, set_num: int) -> int:
        """Points set *set_num* is played to."""
        return self.last_set_points if set_num >= self.sets_limit else self.set_points

    @property
    def played_flows(self) -> list[SetFlow]:
        """Flows of the played sets that logged at least one rally."""
        return [
            self.flows[n] for n in range(1, len(self.set_scores) + 1)
            if n in self.flows and self.flows[n].pairs
        ]

    @property
    def has_point_log(self) -> bool:
        return sum(len(f.pairs) for f in self.played_flows) >= 2

    @property
    def has_point_types(self) -> bool:
        types = self.stats.get("point_types") or {}
        return any(sum((types.get(team) or {}).values()) > 0 for team in (1, 2))


def _section(heading: str, body: str, *, hint: str = "") -> str:
    hint_html = f'<p class="hint">{_esc(hint)}</p>' if hint else ""
    return f'<section class="block"><h2>{_esc(heading)}</h2>{hint_html}{body}</section>'


# ---------------------------------------------------------------------------
# Hero
# ---------------------------------------------------------------------------


def render_hero(
    data: ReportData, *, logos: tuple[str, str], winner: int | None,
    meta_html: str, foot: str, video_url: str | None = None, video_button: bool = True,
) -> str:
    """The result at a glance: teams, sets won, per-set scores.

    *logos* are ready ``<img>`` fragments (``""`` for a team without one,
    which gets its initials instead). *meta_html* is trusted markup — the
    caller builds it from escaped pieces. *video_url* is the validated public
    link to the match video; on paper it is written out instead of a button.
    *video_button* is off when the page plays the video itself.
    """
    locale = data.locale
    button = (
        f'<a class="watch-video" href="{_esc(video_url, quote=True)}" target="_blank" '
        'rel="noopener noreferrer"><span aria-hidden="true">\u25b6</span> '
        f'{_esc(_t(locale, "watchVideo"))}</a>'
        if video_url and video_button else ""
    )
    video = (
        f'{button}<p class="video-print">{_esc(_t(locale, "matchVideo"))}: {_esc(video_url)}</p>'
        if video_url else ""
    )

    def team(n: int) -> str:
        name = data.names[n - 1]
        mark = logos[n - 1] or _esc(_initials(name))
        badge = (
            '<div class="winner-badge"><span aria-hidden="true">\U0001f3c6</span> '
            f'{_esc(_t(locale, "winnerBadge"))}</div>'
            if winner == n else ""
        )
        return (
            f'<div class="hteam t{n}{" won" if winner == n else ""}">'
            f'<div class="mark t{n}">{mark}</div>'
            f'<div class="name">{_esc(name)}</div>{badge}</div>'
        )

    def sets(n: int) -> str:
        return f'<span class="{"won" if winner == n else ""}">{data.sets_won[n - 1]}</span>'

    chips = "".join(
        f'<li class="{"w1" if a > b else "w2" if b > a else ""}">'
        f'<span class="lbl">{_esc(_t(locale, "setLabel", n=i))}</span>'
        f'<span class="sc"><span class="{"set-won" if a > b else ""}">{a}</span>–'
        f'<span class="{"set-won" if b > a else ""}">{b}</span></span></li>'
        for i, (a, b) in enumerate(data.set_scores, start=1)
    )
    return (
        '<section class="card hero">'
        f'<div class="hero-meta">{meta_html}</div>'
        f'<div class="hero-grid">{team(1)}'
        f'<div class="hscore">{sets(1)}<span class="dash">–</span>{sets(2)}</div>'
        f"{team(2)}</div>"
        + (f'<ol class="set-chips">{chips}</ol>' if chips else "")
        + video
        + f'<div class="hero-foot">{_esc(foot)}</div></section>'
    )


def render_more_matches(heading: str, links: list[tuple[str, str, str | None]]) -> str:
    """Links to other matches of the tournament the reader came from.

    *links* are ``(href, label, phase name or None)``.
    """
    if not links:
        return ""
    items = "".join(
        f'<li><a href="{_esc(href, quote=True)}"><span>{_esc(label)}'
        + (f'<span class="ph">{_esc(phase)}</span>' if phase else "")
        + '</span><span class="go" aria-hidden="true">›</span></a></li>'
        for href, label, phase in links
    )
    return (
        f'<section class="block more-block"><h2>{_esc(heading)}</h2>'
        f'<ul class="more">{items}</ul></section>'
    )


# ---------------------------------------------------------------------------
# Who led the scoreboard
# ---------------------------------------------------------------------------


def render_lead_share(data: ReportData) -> str:
    """One strip: the share of rallies each team was ahead, and tied."""
    diffs = [d for flow in data.played_flows for d in flow.rally_diffs]
    if not data.has_point_log or not diffs:
        return ""
    locale = data.locale
    # Allocate rounding remainders so the three percentages always add up to 100.
    counts = [sum(d > 0 for d in diffs), diffs.count(0), sum(d < 0 for d in diffs)]
    shares = [100 * n // len(diffs) for n in counts]
    order = sorted(range(3), key=lambda i: 100 * counts[i] % len(diffs), reverse=True)
    for i in order[:100 - sum(shares)]:
        shares[i] += 1
    labels = [data.names[0], _t(locale, "leadShareTied"), data.names[1]]
    classes = ["t1", "tied", "t2"]
    aria = _t(
        locale, "leadShareAria",
        t1=data.names[0], p1=shares[0], t2=data.names[1], p2=shares[2], tied=shares[1],
    )
    bar = "".join(
        f'<span class="seg {cls}" style="flex-grow:{share}"></span>'
        for cls, share in zip(classes, shares, strict=True) if share > 0
    )
    legend = "".join(
        f'<span class="lead-item"><span class="dot {cls}"></span>'
        f"{_esc(label)} <b>{share}%</b></span>"
        for cls, label, share in zip(classes, labels, shares, strict=True)
    )
    return _section(
        _t(locale, "leadShareHeading"),
        f'<div class="card pad"><div class="lead-bar" role="img" aria-label="{_esc(aria, quote=True)}">'
        f'{bar}</div><div class="lead-legend">{legend}</div></div>',
        hint=_t(locale, "leadShareHint"),
    )


# ---------------------------------------------------------------------------
# Head to head
# ---------------------------------------------------------------------------


#: ``(label, text 1, text 2, value 1, value 2, compare)``; see :func:`_h2h_rows`.
type CompareRow = tuple[str, str, str, float, float, bool]


def _h2h_rows(data: ReportData, *, compact: bool = False) -> list[CompareRow]:
    """``(label, text 1, text 2, value 1, value 2, compare)`` per stat.

    *compare* is ``False`` for stats where a bigger number is not "better"
    (timeouts): they get neutral bars and no emphasis.
    """
    locale = data.locale
    rows: list[CompareRow] = []

    def add(key: str, v1: float, v2: float, *, suffix: str = "", compare: bool = True) -> None:
        rows.append((
            _t(locale, key), f"{v1:g}{suffix}", f"{v2:g}{suffix}", v1, v2, compare,
        ))

    points = (
        sum(s[0] for s in data.set_scores), sum(s[1] for s in data.set_scores),
    )
    if not data.has_point_log:
        add("h2hSets", *data.sets_won)
        add("h2hPoints", *points)
        margins = [
            max([0, *(s[i] - s[1 - i] for s in data.set_scores)]) for i in (0, 1)
        ]
        add("h2hSetMargin", *margins)
        return rows

    add("h2hPoints", *points)
    flows = data.played_flows
    add("h2hBestRun", *(max(f.best_run(team) for f in flows) for team in (1, 2)))
    add("h2hBiggestLead", *(max(f.biggest_lead(team) for f in flows) for team in (1, 2)))
    serve = data.stats.get("serve_receive") or {}
    served = [(serve.get(team) or {}).get("served") or 0 for team in (1, 2)]
    won = [(serve.get(team) or {}).get("won") or 0 for team in (1, 2)]
    # Serve stats need a known server; logs that never recorded one skip them.
    if served[0] or served[1]:
        add("h2hServePoints", won[0], won[1])
        # Reception efficiency: rallies won while the *other* team served.
        # A team that never received a serve has no figure, not a zero.
        received = (served[1], served[0])
        recv_won = (served[1] - won[1], served[0] - won[0])
        if compact:
            add("pointsReceived", *recv_won)
            return rows
        pcts = [_pct(recv_won[i], received[i]) if received[i] else None for i in (0, 1)]
        texts = [f"{p}%" if p is not None else "—" for p in pcts]
        rows.append((
            _t(locale, "h2hSideOut"), texts[0], texts[1],
            float(pcts[0] or 0), float(pcts[1] or 0),
            all(p is not None for p in pcts),
        ))
    timeouts = [sum(f.timeout_count(team) for f in flows) for team in (1, 2)]
    if not compact and any(timeouts):
        add("h2hTimeouts", *timeouts, compare=False)
    return rows


def compare_table(
    data: ReportData, rows: list[CompareRow], *, top: float | None = None, tinted: bool = False,
) -> str:
    """One row per stat with a pair of bars, team 1 on the left.

    Bars are scaled within each row, or against *top* when the rows share a
    unit. *tinted* keeps the team colours on rows that name no better side.
    """
    body = []
    for label, text1, text2, v1, v2, compare in rows:
        scale = top or max(v1, v2) or 1
        cells = []
        for cls, text, value, other in (("t1", text1, v1, v2), ("t2", text2, v2, v1)):
            lead = " lead" if compare and value > other else ""
            neutral = "" if compare else " tint" if tinted else " neutral"
            cells.append(
                f'<td class="h2h-val {cls}{lead}"><span class="num">{_esc(text)}</span>'
                f'<span class="track"><span class="fill {cls}{neutral}" '
                f'style="width:{100 * value / scale:.0f}%"></span></span></td>'
            )
        body.append(
            f'<tr>{cells[0]}<th scope="row">{_esc(label)}</th>{cells[1]}</tr>'
        )
    return (
        '<table class="h2h"><thead><tr>'
        f'<th scope="col" class="h2h-team t1">{_esc(data.names[0])}</th>'
        f'<th scope="col"><span class="sr-only">{_esc(_t(data.locale, "stat"))}</span></th>'
        f'<th scope="col" class="h2h-team t2">{_esc(data.names[1])}</th>'
        f'</tr></thead><tbody>{"".join(body)}</tbody></table>'
    )


def render_head_to_head(data: ReportData) -> str:
    """Side-by-side comparison table, each stat with a pair of bars."""
    rows = _h2h_rows(data)
    if not rows:
        return ""
    locale = data.locale
    notice = "" if data.has_point_log else (
        f'<p class="notice">{_esc(_t(locale, "noPointLog"))}</p>'
    )
    return _section(
        _t(locale, "headToHead"), f'<div class="card">{compare_table(data, rows)}</div>{notice}',
    )


# ---------------------------------------------------------------------------
# Score evolution: lead difference across the whole match
# ---------------------------------------------------------------------------


def render_momentum_chart(data: ReportData) -> str:
    """Inline SVG of the lead (team 1 minus team 2), rally by rally.

    Each set restarts at zero; dashed dividers separate the sets, a dot
    marks how each one ended and thin guides mark the timeouts. Pure SVG,
    so it survives "Save as PDF".
    """
    flows = data.played_flows
    if not data.has_point_log:
        return ""
    locale = data.locale
    total = sum(len(f.pairs) for f in flows)
    peak = max(5, max(abs(d) for f in flows for d in f.diffs))
    width, height = 1000, 280
    left, right, top, bottom = 44, 12, 30, 16
    plot_w, plot_h = width - left - right, height - top - bottom
    zero_y = top + plot_h / 2

    def x_at(rally: float) -> float:
        return left + plot_w * rally / total

    def y_at(diff: float) -> float:
        return zero_y - (plot_h / 2) * diff / peak

    grid = [f'<line class="chart-zero" x1="{left}" y1="{zero_y:.1f}" x2="{left + plot_w}" y2="{zero_y:.1f}" />']
    for step in range(5, peak + 1, 5):
        for value in (step, -step):
            y = y_at(value)
            grid.append(
                f'<line class="chart-grid" x1="{left}" y1="{y:.1f}" x2="{left + plot_w}" y2="{y:.1f}" />'
                f'<text class="chart-axis" x="{left - 6}" y="{y + 3.5:.1f}" text-anchor="end">+{step}</text>'
            )

    line: list[str] = []
    extras: list[str] = []
    offset = 0
    for flow in flows:
        start = x_at(offset)
        if offset:
            extras.append(
                f'<line class="chart-divider" x1="{start:.1f}" y1="{top - 8}" x2="{start:.1f}" y2="{top + plot_h}" />'
            )
        mid = x_at(offset + len(flow.pairs) / 2)
        # The archived final score, not the log's last running score: the
        # two differ when the log is incomplete, and the hero shows this one.
        final = data.set_scores[flow.number - 1]
        extras.append(
            f'<text class="chart-set" x="{mid:.1f}" y="{top - 12}" text-anchor="middle">'
            f'{_esc(_t(locale, "setLabel", n=flow.number))} · {final[0]}–{final[1]}</text>'
        )
        line.append(f"{start:.1f},{zero_y:.1f}")
        line.extend(
            f"{x_at(offset + i):.1f},{y_at(d):.1f}" for i, d in enumerate(flow.diffs, start=1)
        )
        for team, before in flow.timeouts:
            x = x_at(offset + before)
            glyph_y = top + plot_h - 4 if team == 2 else top + 10
            extras.append(
                f'<line class="set-chart-timeout" data-team="{team}" x1="{x:.1f}" y1="{top}" '
                f'x2="{x:.1f}" y2="{top + plot_h}" />'
                f'<text class="set-chart-timeout-glyph" data-team="{team}" x="{x + 3:.1f}" '
                f'y="{glyph_y:.1f}">T</text>'
            )
        end_x, end_d = x_at(offset + len(flow.pairs)), flow.diffs[-1]
        winner = "t1" if end_d > 0 else "t2" if end_d < 0 else "tied"
        extras.append(f'<circle class="chart-end {winner}" cx="{end_x:.1f}" cy="{y_at(end_d):.1f}" r="4.5" />')
        offset += len(flow.pairs)
        # Close the set at the zero line so the next one starts level.
        line.append(f"{end_x:.1f},{zero_y:.1f}")

    points = " ".join(line)
    area = f'{left},{zero_y:.1f} {points} {left + plot_w},{zero_y:.1f}'
    aria = _t(locale, "momentumAria", t1=data.names[0], t2=data.names[1])
    svg = (
        f'<svg viewBox="0 0 {width} {height}" class="momentum-chart" role="img" '
        f'aria-label="{_esc(aria, quote=True)}" preserveAspectRatio="xMidYMid meet">'
        f'<defs><clipPath id="mc-up"><rect x="{left}" y="{top}" width="{plot_w}" height="{plot_h / 2:.1f}" /></clipPath>'
        f'<clipPath id="mc-down"><rect x="{left}" y="{zero_y:.1f}" width="{plot_w}" height="{plot_h / 2:.1f}" /></clipPath></defs>'
        f'{"".join(grid)}'
        f'<polygon class="chart-area t1" clip-path="url(#mc-up)" points="{area}" />'
        f'<polygon class="chart-area t2" clip-path="url(#mc-down)" points="{area}" />'
        f'<polyline class="chart-line t1" clip-path="url(#mc-up)" points="{points}" />'
        f'<polyline class="chart-line t2" clip-path="url(#mc-down)" points="{points}" />'
        f'{"".join(extras)}</svg>'
    )
    legend = (
        '<div class="legend">'
        f'<span class="lead-item"><span class="dot t1"></span>{_esc(data.names[0])} ▲</span>'
        f'<span class="lead-item"><span class="dot t2"></span>{_esc(data.names[1])} ▼</span>'
        + (
            f'<span class="lead-item"><span class="tm">T</span>{_esc(_t(locale, "legendTimeout"))}</span>'
            if any(f.timeouts for f in flows) else ""
        )
        + "</div>"
    )
    return _section(
        _t(locale, "scoreEvolution"),
        f'<div class="card pad chart-card">{legend}<div class="chart-scroll">{svg}</div></div>',
        hint=_t(locale, "momentumHint"),
    )


# ---------------------------------------------------------------------------
# Set by set
# ---------------------------------------------------------------------------


def _point_strip(locale: str, flow: SetFlow) -> str:
    """Two-lane strip: one mark per rally, on the lane of the team that won it."""
    winners = flow.rally_winners
    marks = "".join(
        f'<rect class="t{w}" x="{i + 0.1:.1f}" y="{0 if w == 1 else 1.2}" width="0.8" height="1" rx="0.2" />'
        for i, w in enumerate(winners) if w is not None
    )
    aria = _t(locale, "pointStripAria", n=flow.number)
    return (
        f'<svg class="point-strip" viewBox="0 0 {max(len(winners), 1)} 2.2" preserveAspectRatio="none" '
        f'role="img" aria-label="{_esc(aria, quote=True)}">{marks}</svg>'
    )


def render_set_cards(data: ReportData) -> str:
    """One card per played set: score, duration, point strip and a few facts."""
    if not data.has_point_log:
        return ""
    locale = data.locale
    durations = data.stats.get("set_durations") or {}
    cards = []
    for number, score in enumerate(data.set_scores, start=1):
        flow = data.flows.get(number)
        winner = 1 if score[0] > score[1] else 2 if score[1] > score[0] else 0
        head = (
            f'<div class="set-head"><h3>{_esc(_t(locale, "setLabel", n=number))}</h3>'
            f'<span class="set-score"><span class="{"won t1" if winner == 1 else "t1"}">{score[0]}</span>'
            f'<span class="dash">–</span><span class="{"won t2" if winner == 2 else "t2"}">{score[1]}</span></span>'
            + (
                f'<span class="set-time">{_esc(_fmt_seconds(durations[number]))}</span>'
                if number in durations else ""
            )
            + "</div>"
        )
        body = ""
        if flow is not None and flow.pairs:
            chips: list[tuple[str, str]] = []
            for key, values in (
                ("setChipLead", [flow.biggest_lead(1), flow.biggest_lead(2)]),
                ("setChipRun", [flow.best_run(1), flow.best_run(2)]),
            ):
                top = max(values)
                if top >= 2:
                    who = (
                        data.names[0] if values[0] > values[1]
                        else data.names[1] if values[1] > values[0] else ""
                    )
                    chips.append((_t(locale, key), f"{who} {top}".strip()))
            chips.append((_t(locale, "setChipTies"), str(flow.ties)))
            if flow.timeouts:
                chips.append((
                    _t(locale, "setChipTimeouts"),
                    f"{flow.timeout_count(1)}–{flow.timeout_count(2)}",
                ))
            body = _point_strip(locale, flow) + '<dl class="set-facts">' + "".join(
                f"<div><dt>{_esc(label)}</dt><dd>{_esc(value)}</dd></div>"
                for label, value in chips
            ) + "</dl>"
        cards.append(f'<article class="card pad set-card">{head}{body}</article>')
    return _section(_t(locale, "setByset"), f'<div class="set-grid">{"".join(cards)}</div>')


# ---------------------------------------------------------------------------
# How the points were won (opt-in scouting tags)
# ---------------------------------------------------------------------------

_POINT_TYPE_ORDER = ("kill", "ace", "block", "opp_error")


def render_point_types(data: ReportData) -> str:
    """Per-team stacked bar of the tagged point types.

    Each type is a share of the team's *total* points won, so the untagged
    remainder stays visible instead of silently inflating the percentages.
    Below each bar: what the opponent's errors were, when their cause was
    tagged.
    """
    if not data.has_point_types:
        return ""
    locale = data.locale
    types = data.stats.get("point_types") or {}
    errors = data.stats.get("error_types") or {}
    totals = data.stats.get("total_points_by_team") or {}
    blocks = []
    for team in (1, 2):
        counts = types.get(team) or {}
        tagged = sum(counts.get(k) or 0 for k in _POINT_TYPE_ORDER)
        if tagged <= 0:
            continue
        total = max(totals.get(team) or 0, tagged)
        parts = [(k, counts.get(k) or 0, _t(locale, _PT_LABEL_KEYS[k])) for k in _POINT_TYPE_ORDER]
        parts.append(("untagged", total - tagged, _t(locale, "pointTypeUntagged")))
        bar = "".join(
            f'<span class="seg pt-{key}" style="flex-grow:{n}"></span>'
            for key, n, _ in parts if n > 0
        )
        legend = "".join(
            f'<li><span class="dot pt-{key}"></span>{_esc(label)}: <b>{n}</b> '
            f'<span class="dim">({_pct(n, total)}%)</span></li>'
            for key, n, label in parts if n > 0
        )
        causes = errors.get(team) or {}
        cause_parts = [
            f"{_t(locale, _ET_LABEL_KEYS[k])}: {causes[k]}" for k in ERROR_TYPES if causes.get(k)
        ]
        cause_html = (
            f'<p class="pt-causes">{_esc(" · ".join(cause_parts))}</p>' if cause_parts else ""
        )
        blocks.append(
            f'<div class="pt-team"><h3><span class="dot t{team}"></span>'
            f"{_esc(data.names[team - 1])} <span class=\"dim\">· "
            f'{_esc(_t(locale, "pointsValue", n=total))}</span></h3>'
            f'<div class="pt-bar">{bar}</div><ul class="pt-legend">{legend}</ul>{cause_html}</div>'
        )
    if not blocks:
        return ""
    return _section(
        _t(locale, "pointTypesSection"), f'<div class="card pad pt-grid">{"".join(blocks)}</div>',
    )
