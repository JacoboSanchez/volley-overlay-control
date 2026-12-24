"""The "Teams in detail" cards of the match report.

Four small charts that split the match by set, by stretch of the set and by
cause of error. Each one appears only when the match recorded what it needs,
and the section goes away when none does.
"""

from __future__ import annotations

from app.api.schemas import ERROR_TYPES
from app.match_report.cards import _ET_LABEL_KEYS, _PT_LABEL_KEYS, _pct
from app.match_report.controls import scope_tabs
from app.match_report.i18n import t as _t
from app.match_report.sections import (
    _POINT_TYPE_ORDER,
    CompareRow,
    ReportData,
    _esc,
    _section,
    compare_table,
)

_STRETCH_KEYS = ("stretchStart", "stretchMiddle", "stretchEnd")


def stretch_of(before: tuple[int, int], limit: int) -> int:
    """Third of the set (0-2) a rally belongs to, from the score before it.

    The leading score decides, against the points the set is played to; extra
    points beyond that target are still the last stretch.
    """
    return min(2, 3 * max(before) // max(limit, 1))


def _card(title: str, hint: str, body: str) -> str:
    return (
        f'<div class="card pad tc-card"><h3>{_esc(title)}</h3>'
        f'<p class="hint">{_esc(hint)}</p>{body}</div>'
    )


def points_by_set(data: ReportData) -> str:
    """Each team's points per set, stacked by how they were won."""
    if not data.has_point_types:
        return ""
    locale = data.locale
    by_set = data.stats.get("point_types_by_set") or {}
    # ``(counts by type, total)`` per set and team. A corrected score can
    # leave fewer points than were tagged; the tagged ones still count.
    sets: list[list[tuple[dict[str, int], int]]] = []
    for number, score in enumerate(data.set_scores, start=1):
        sides = []
        for team in (1, 2):
            tagged = (by_set.get(number) or {}).get(team) or {}
            counts = {k: tagged.get(k) or 0 for k in _POINT_TYPE_ORDER}
            total = max(score[team - 1], sum(counts.values()))
            sides.append((counts | {"untagged": total - sum(counts.values())}, total))
        sets.append(sides)
    widest = max((total for sides in sets for _, total in sides), default=0)
    if not widest:
        return ""
    labels = {k: _t(locale, _PT_LABEL_KEYS[k]) for k in _POINT_TYPE_ORDER}
    labels["untagged"] = _t(locale, "pointTypeUntagged")
    blocks = []
    for number, sides in enumerate(sets, start=1):
        bars = []
        for team, (counts, total) in enumerate(sides, start=1):
            parts = {k: n for k, n in counts.items() if n}
            text = f"{data.names[team - 1]}, {_t(locale, 'pointsValue', n=total)}"
            if parts:
                text += ": " + ", ".join(f"{labels[k]} {n}" for k, n in parts.items())
            # The number goes inside the segments with room for it.
            segments = "".join(
                f'<span class="seg pt-{k}" style="flex-grow:{n}">'
                f'{n if k != "untagged" and n >= 0.08 * widest else ""}</span>'
                for k, n in parts.items()
            )
            bars.append(
                f'<div class="tc-row" role="img" aria-label="{_esc(text, quote=True)}" '
                f'title="{_esc(text, quote=True)}"><span class="dot t{team}"></span>'
                f'<span class="tc-name">{_esc(data.names[team - 1])}</span>'
                f'<span class="tc-lane"><span class="pt-bar" '
                f'style="width:{100 * total / widest:.0f}%">{segments}</span></span>'
                f'<span class="tc-num">{total}</span></div>'
            )
        blocks.append(
            f'<div class="tc-set"><h4>{_esc(_t(locale, "setLabel", n=number))}</h4>'
            f'{"".join(bars)}</div>'
        )
    legend = "".join(
        f'<li><span class="dot pt-{key}"></span>{_esc(label)}</li>'
        for key, label in labels.items()
        if any(counts[key] for sides in sets for counts, _ in sides)
    )
    return _card(
        _t(locale, "chartPointsBySet"), _t(locale, "chartPointsBySetHint"),
        f'{"".join(blocks)}<ul class="pt-legend">{legend}</ul>',
    )


def stretches(data: ReportData) -> str:
    """Points won at the start, in the middle and at the end of the sets."""
    if not data.has_point_log:
        return ""
    won = [[0, 0], [0, 0], [0, 0]]
    for flow in data.played_flows:
        limit = data.points_limit(flow.number)
        before = (0, 0)
        for winner, pair in zip(flow.rally_winners, flow.pairs, strict=True):
            if winner is not None:
                won[stretch_of(before, limit)][winner - 1] += 1
            before = pair
    rows: list[CompareRow] = [
        (_t(data.locale, key), str(a), str(b), a, b, True)
        for key, (a, b) in zip(_STRETCH_KEYS, won, strict=True) if a or b
    ]
    if len(rows) < 2:
        return ""
    return _card(
        _t(data.locale, "chartStretches"), _t(data.locale, "chartStretchesHint"),
        compare_table(data, rows, top=max(max(r[3], r[4]) for r in rows)),
    )


def reception_by_set(data: ReportData) -> str:
    """Share of the rival's serves each team won back, set by set."""
    by_set = data.stats.get("serve_receive_by_set") or {}
    rows: list[CompareRow] = []
    for number in range(1, len(data.set_scores) + 1):
        serve = by_set.get(number)
        if not serve:
            continue
        # What a team receives is what the other one serves.
        received = (serve[2]["served"], serve[1]["served"])
        won = (serve[2]["served"] - serve[2]["won"], serve[1]["served"] - serve[1]["won"])
        pcts = [_pct(won[i], received[i]) if received[i] else None for i in (0, 1)]
        texts = [f"{p}%" if p is not None else "—" for p in pcts]
        rows.append((
            _t(data.locale, "setLabel", n=number), texts[0], texts[1],
            pcts[0] or 0, pcts[1] or 0, all(p is not None for p in pcts),
        ))
    if len(rows) < 2:  # one set is the whole match: head to head has it
        return ""
    return _card(
        _t(data.locale, "chartReception"), _t(data.locale, "chartReceptionHint"),
        compare_table(data, rows, top=100),
    )


def _error_panel(data: ReportData, scope: int | None) -> str:
    if scope is None:
        errors = data.stats.get("error_types") or {}
        types = data.stats.get("point_types") or {}
    else:
        errors = data.stats.get("error_types_by_set", {}).get(scope, {})
        types = data.stats.get("point_types_by_set", {}).get(scope, {})
        if not types:
            return f'<p class="notice">{_esc(_t(data.locale, "noClassifiedPoints"))}</p>'
    # Tagged on the point they cost, so a team's errors sit with its rival.
    given = [errors.get(2) or {}, errors.get(1) or {}]
    rows: list[CompareRow] = []
    for key in ERROR_TYPES:
        a, b = given[0].get(key) or 0, given[1].get(key) or 0
        if a or b:
            rows.append((_t(data.locale, _ET_LABEL_KEYS[key]), str(a), str(b), a, b, False))
    rows.sort(key=lambda row: -(row[3] + row[4]))
    unknown = [
        max(0, ((types.get(rival) or {}).get("opp_error") or 0) - sum(causes.values()))
        for rival, causes in ((2, given[0]), (1, given[1]))
    ]
    if any(unknown):
        rows.append((
            _t(data.locale, "errorTypeUnknown"), str(unknown[0]), str(unknown[1]),
            unknown[0], unknown[1], False,
        ))
    totals = [sum(int(row[col]) for row in rows) for col in (3, 4)]
    header = (
        f'<div class="error-count"><b class="team-a">{totals[0]}</b>'
        f'{_esc(_t(data.locale, "playersErrors"))}<b class="team-b">{totals[1]}</b></div>'
    )
    return header + compare_table(
        data, rows, top=max((max(r[3], r[4]) for r in rows), default=1), tinted=True,
    )


def errors_by_cause(data: ReportData) -> str:
    """Compare errors conceded, even if the scorer left the cause blank."""
    if not any(row.get("opp_error") for row in data.stats.get("point_types", {}).values()):
        return ""
    heading = _t(data.locale, "errorTeams")
    panels: list[tuple[int | None, str]] = [(None, _error_panel(data, None))]
    if len(data.set_scores) > 1:
        panels.extend((n, _error_panel(data, n)) for n in range(1, len(data.set_scores) + 1))
    return _card(
        heading, _t(data.locale, "chartErrorsHint"),
        scope_tabs(data.locale, "errors", heading, panels),
    )


def render_team_charts(data: ReportData) -> str:
    cards = "".join(
        chart(data) for chart in (points_by_set, stretches, reception_by_set)
    )
    if not cards:
        return ""
    return _section(_t(data.locale, "teamCharts"), f'<div class="tc-grid">{cards}</div>')
