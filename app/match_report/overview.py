"""At-a-glance comparisons and per-set rally charts for the match report."""

from html import escape

from app.match_report.controls import scope_tabs
from app.match_report.i18n import t
from app.match_report.sections import ReportData, SetFlow, _h2h_rows, render_lead_share


def _pair(label: str, a: int, b: int) -> str:
    bars = (
        f'<div class="summary-bar" aria-hidden="true">'
        f'<span class="seg t1" style="flex-grow:{a}"></span>'
        f'<span class="seg t2" style="flex-grow:{b}"></span></div>'
        if a + b else ""
    )
    return (
        f'<div class="summary-stat"><b class="team-a">{a}</b>'
        f'{escape(label)}<b class="team-b">{b}</b></div>{bars}'
    )


def _set_chart(data: ReportData, flow: SetFlow, peak: int) -> str:
    """Clip the same polyline above and below zero, including any manual edits."""
    n = flow.number
    diffs = flow.diffs
    points = "0,75 " + " ".join(
        f"{i * 360 / len(diffs):.1f},{75 - diff * 68 / peak:.1f}"
        for i, diff in enumerate(diffs, 1)
    )
    label = t(data.locale, "setLeadAria", n=n, t1=data.names[0], t2=data.names[1])
    return (
        f'<svg class="set-plot" viewBox="-34 -3 398 156" role="img" aria-label="{escape(label)}">'
        f'<defs><clipPath id="above-{n}"><rect width="360" height="75"/></clipPath>'
        f'<clipPath id="below-{n}"><rect y="75" width="360" height="75"/></clipPath></defs>'
        f'<text x="-5" y="11">+{peak}</text><text x="-5" y="79">0</text>'
        f'<text x="-5" y="147">−{peak}</text>'
        '<path d="M0 7H360 M0 143H360" class="plot-grid"/>'
        '<path d="M0 75H360" class="plot-zero" stroke-dasharray="4 4"/>'
        f'<polyline points="{points}" clip-path="url(#above-{n})" class="t1"/>'
        f'<polyline points="{points}" clip-path="url(#below-{n})" class="t2"/>'
        '</svg>'
    )


def _set_panel(data: ReportData, flow: SetFlow, peak: int) -> str:
    locale = data.locale
    a, b = data.set_scores[flow.number - 1]
    # Score corrections do not identify a rally winner.
    winners = flow.point_winners[-10:]
    recent = ""
    if winners:
        recent_label = t(locale, "lastPoint") if len(winners) == 1 else t(locale, "lastPoints", n=len(winners))
        strip = "".join(
            f'<span class="seg t{team}"><span class="sr-only">{escape(data.names[team - 1])}</span></span>'
            for team in winners
        )
        recent = (
            f'<p class="recent-label">{escape(recent_label)}</p>'
            f'<div class="recent-strip">{strip}</div>'
        )
    return (
        '<div class="set-caption">'
        f'<strong>{escape(t(locale, "setLabel", n=flow.number))} · {a}–{b}</strong>'
        f'<span>{escape(t(locale, "setChipTies"))}: {flow.ties}</span></div>'
        f'<div class="team-key"><span class="team-a">▲ {escape(data.names[0])}</span>'
        f'<span class="team-b">{escape(data.names[1])} ▼</span></div>'
        + _set_chart(data, flow, peak) + recent
        + _pair(t(locale, "h2hBestRun"), flow.best_run(1), flow.best_run(2))
    )


def render_overview(data: ReportData) -> str:
    if not data.has_point_log:
        return ""
    locale = data.locale
    summary = "".join(
        _pair(label, int(a), int(b))
        for label, _, _, a, b, _ in _h2h_rows(data, compact=True)
    )
    heading = t(locale, "setEvolution")
    # Keep one vertical scale so the peaks can be compared across sets.
    flows = data.played_flows
    peak = max(5, max(abs(delta) for flow in flows for delta in flow.diffs))
    tabs = scope_tabs(
        locale, "evolution", heading,
        [(flow.number, _set_panel(data, flow, peak)) for flow in flows],
        latest=True,
    )
    return (
        '<div class="overview"><section class="card pad">'
        f'<h2>{escape(t(locale, "matchComparison"))}</h2>'
        f'<div class="team-key"><span class="team-a">● {escape(data.names[0])}</span>'
        f'<span class="team-b">{escape(data.names[1])} ●</span></div>'
        f'{summary}{render_lead_share(data)}</section>'
        f'<section class="card pad"><h2>{escape(heading)}</h2>{tabs}'
        f'<p class="plot-help">{escape(t(locale, "momentumHint"))}</p></section></div>'
    )
