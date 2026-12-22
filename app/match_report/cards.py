"""Highlight-card rendering for match reports."""

from __future__ import annotations

import html
from collections.abc import Callable
from typing import Any

from app.match_report.i18n import t as _t

CardWriter = Callable[[str, str, str], None]
TeamLabel = Callable[[int | None], str]


def _fmt_seconds(seconds: float | None) -> str:
    if seconds is None:
        return "—"
    seconds = max(0, int(seconds))
    hours, remainder = divmod(seconds, 3600)
    minutes, seconds = divmod(remainder, 60)
    if hours:
        return f"{hours}h {minutes:02d}m {seconds:02d}s"
    return f"{minutes}m {seconds:02d}s"


_PT_LABEL_KEYS = {
    "ace": "pointTypeAce",
    "kill": "pointTypeKill",
    "block": "pointTypeBlock",
    "opp_error": "pointTypeOppError",
}
_ET_LABEL_KEYS = {
    "serve_error": "errorTypeServe",
    "attack_error": "errorTypeAttack",
    "reception_error": "errorTypeReception",
    "set_error": "errorTypeSet",
    "defense_error": "errorTypeDefense",
    "ball_handling": "errorTypeBallHandling",
    "net_fault": "errorTypeNet",
    "position_fault": "errorTypePosition",
    "other": "errorTypeOther",
}


def error_cause_key(cause: object) -> str:
    """Short label for a single fault in a player line or a timeline entry."""
    if not isinstance(cause, str) or cause not in _ET_LABEL_KEYS:
        return "errorTypeUnknown"
    return _ET_LABEL_KEYS[cause].replace("errorType", "cause")


def _pct(n: int, denom: int) -> int:
    return round(100 * n / denom) if denom else 0


def _comeback_card(
    card: CardWriter,
    team_label: TeamLabel,
    locale: str,
    data: dict[Any, Any],
    *,
    qualifies: bool, label_key: str, value_key: str,
    field: str = "deficit",
) -> None:
    """Append one best-of-both-teams highlight card.

    *data* is a per-team ``{team: {field, "set"}}`` accumulator from
    ``_compute_stats`` — historically the comeback deficits, and via
    *field* also the biggest-lead flavour. When both teams' best value
    is the same, a single tied-card is rendered instead of arbitrarily
    picking one team. *qualifies* carries the flavour-specific
    threshold check.
    """
    if not qualifies:
        return
    d1 = (data.get(1) or {}).get(field, 0)
    d2 = (data.get(2) or {}).get(field, 0)
    if d1 == d2:
        card(
            _t(locale, label_key),
            _t(locale, "pointsValue", n=max(d1, d2)),
            _t(locale, "comebackTie"),
        )
        return
    team = 1 if d1 > d2 else 2
    entry = data[team]
    card(
        _t(locale, label_key),
        _t(locale, value_key, n=entry[field], set=entry.get("set") or "?"),
        team_label(team),
    )


def _render_highlights(
    stats: dict[str, Any],
    locale: str,
    *, team1_name: str, team2_name: str,
) -> str:
    """Build the "Key moments" cards (streak / comebacks / lead / rally / set lengths).

    Returns ``""`` when nothing qualifies, so the caller can drop the
    section. Totals, the serve/receive split and the point-type mix live in
    the head-to-head and "how the points were won" sections instead
    (:mod:`app.match_report.sections`).

    *team1_name* / *team2_name* are the human-readable team labels so
    the cards say "Alpha" instead of the cryptic "Team 1". Falls back
    to the i18n ``team`` template when a card references a team
    number we somehow can't map (defensive — shouldn't happen).
    """
    cards: list[str] = []

    def _team_label(team: int | None) -> str:
        if team == 1:
            return team1_name
        if team == 2:
            return team2_name
        if team:
            return _t(locale, "team", team=team)
        return ""

    def _card(label: str, value: str, detail: str = "") -> None:
        detail_html = (
            f'<div class="detail">{html.escape(detail)}</div>' if detail else ""
        )
        cards.append(
            f'<div class="highlight"><div class="label">{html.escape(label)}</div>'
            f'<div class="value">{html.escape(value)}</div>{detail_html}</div>'
        )

    streak = stats.get("longest_streak") or {}
    if streak.get("n", 0) >= 2 and streak.get("team"):
        _card(
            _t(locale, "highlightStreak"),
            _t(locale, "pointsValue", n=streak["n"]),
            f"{_team_label(streak['team'])} · "
            + _t(locale, "setLabel", n=streak.get("set") or "?"),
        )

    # Set-winning comeback: surface only big erased deficits (≥5 pts).
    set_win = stats.get("set_win_comeback") or {}
    sw_max = max(
        (set_win.get(1) or {}).get("deficit", 0),
        (set_win.get(2) or {}).get("deficit", 0),
    )
    _comeback_card(
        _card, _team_label, locale, set_win,
        qualifies=sw_max >= 5,
        label_key="highlightComeback",
        value_key="deltaValue",
    )

    # Partial comeback: a deficit a team trimmed but couldn't close.
    # Threshold > 3 pts so we don't celebrate a one-rally swing.
    partial = stats.get("partial_comeback") or {}
    p_max = max(
        (partial.get(1) or {}).get("deficit", 0),
        (partial.get(2) or {}).get("deficit", 0),
    )
    _comeback_card(
        _card, _team_label, locale, partial,
        qualifies=p_max > 3,
        label_key="highlightPartialComeback",
        value_key="partialDeltaValue",
    )

    # Biggest lead either team opened. The ≥5 floor matches the
    # set-win comeback threshold — a lead is, after all, the other
    # team's deficit.
    lead = stats.get("biggest_lead") or {}
    lead_max = max(
        (lead.get(1) or {}).get("lead", 0),
        (lead.get(2) or {}).get("lead", 0),
    )
    _comeback_card(
        _card, _team_label, locale, lead,
        qualifies=lead_max >= 5,
        label_key="highlightBiggestLead",
        value_key="leadValue",
        field="lead",
    )

    rally = stats.get("longest_rally") or {}
    rally_duration = rally.get("duration_s") or 0
    if rally_duration >= 1 and rally.get("set"):
        # Sub-second rallies are noise (back-to-back action_log
        # appends at the same wallclock); only show when there's
        # actually a measurable gap.
        _card(
            _t(locale, "highlightLongestRally"),
            _fmt_seconds(rally_duration),
            _t(locale, "setLabel", n=rally["set"]),
        )

    durations = stats.get("set_durations") or {}
    if durations:
        longest = max(durations.items(), key=lambda kv: kv[1])
        shortest = min(durations.items(), key=lambda kv: kv[1])
        _card(
            _t(locale, "highlightLongestSet"),
            _fmt_seconds(longest[1]),
            _t(locale, "setLabel", n=longest[0]),
        )
        if shortest[0] != longest[0]:
            _card(
                _t(locale, "highlightShortestSet"),
                _fmt_seconds(shortest[1]),
                _t(locale, "setLabel", n=shortest[0]),
            )

    return "".join(cards)
