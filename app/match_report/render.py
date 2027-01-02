"""HTML/SVG fragment builders for packaged match-report pages.

Split out of :mod:`app.match_report`: formatting helpers, contrast-safe
chart colours, and the renderers for the key-moments cards and the
timeline. The report's other sections live in
:mod:`app.match_report.sections`. Page templates live in
:mod:`app.match_report_template`.
"""

from __future__ import annotations

import datetime
import html
import re
from typing import Any

from app.api.schemas import is_safe_logo_url
from app.match_report import cards as _cards
from app.match_report import color_utils as _color_utils
from app.match_report.i18n import t as _t
from app.match_report.players import player_of
from app.match_report.stats import _is_score_action, _result_set, _running_score_pair
from app.match_report.video import event_links
from app.match_report.video_player import play_attrs
from app.team_names import raw_team_name, team_placeholder
from app.video_timing import VideoPlayer, VideoTiming


def __getattr__(name: str) -> Any:
    """Forward historical render-module helpers to their focused modules."""
    for module in (_cards, _color_utils):
        try:
            return getattr(module, name)
        except AttributeError:
            continue
    raise AttributeError(name)

def _fmt_seconds(seconds: float | None) -> str:
    if seconds is None:
        return "—"
    seconds = max(0, int(seconds))
    h, rem = divmod(seconds, 3600)
    m, s = divmod(rem, 60)
    if h:
        return f"{h}h {m:02d}m {s:02d}s"
    return f"{m}m {s:02d}s"


def _fmt_ts(ts: float | None) -> str:
    if ts is None:
        return "—"
    try:
        dt = datetime.datetime.fromtimestamp(float(ts), datetime.UTC)
    except (TypeError, ValueError, OverflowError):
        return "—"
    return dt.strftime("%Y-%m-%d %H:%M UTC")


# Progressive enhancement shared by the report and the event page: rewrite
# every server-rendered ``data-utc-ts`` timestamp into the viewer's
# locale/timezone. The zone-labelled original moves to the tooltip; without
# JS it simply stands. Plain statements, to be dropped inside a script's IIFE.
LOCAL_TIME_JS = (
    "document.querySelectorAll('[data-utc-ts]').forEach(function(el){"
    "var epoch=parseFloat(el.getAttribute('data-utc-ts'));"
    "if(!isFinite(epoch))return;"
    "el.title=el.textContent;"
    "el.textContent=new Date(epoch*1000).toLocaleString(undefined,"
    "{year:'numeric',month:'2-digit',day:'2-digit',hour:'2-digit',minute:'2-digit'});"
    "});"
)


def _fmt_ts_html(ts: float | None) -> str:
    """``_fmt_ts`` wrapped in a span carrying the raw epoch.

    The ``data-utc-ts`` attribute is the hook for the template's
    progressive-enhancement script, which rewrites the text into the
    viewer's local time; without JS (and in any non-browser consumer)
    the server-rendered UTC string stands. Missing/invalid inputs
    render the bare ``—``, and a non-numeric-but-parseable value (a
    stringified epoch from a legacy archive) degrades to the plain
    UTC text — an epoch span is only emitted for a real number.
    """
    if not isinstance(ts, (int, float)):
        return _fmt_ts(ts)
    text = _fmt_ts(ts)
    if text == "—":
        return text
    return f'<span data-utc-ts="{int(ts)}">{text}</span>'


_HEX_COLOR_RE = re.compile(r"^#(?:[0-9a-fA-F]{3}|[0-9a-fA-F]{6})$")


def _team_color(customization: dict, team: int, primary: bool) -> str:
    """Resolve a strict hex colour from the customization dict.

    Falls back to a sensible default when the key is missing or the
    stored value is anything but ``#RGB`` / ``#RRGGBB``. Strictness is
    load-bearing: this value is interpolated into a CSS custom
    property, so a malformed input could otherwise inject CSS.

    Key priority: the team-identity colours (``Team 1 Color`` /
    ``Team 1 Text Color``) come first because they're the *team's*
    brand, set per-team in the operator UI. The overlay-wide
    ``Color 1`` / ``Text Color 1`` keys are alternating row colours
    and shouldn't override the team's own colour in the report.
    """
    fallback_bg = ("#0047AB", "#E21836")[team - 1]
    fallback_fg = "#FFFFFF"
    bg_keys = {
        1: ("Team 1 Color", "Color 1", "color_primary"),
        2: ("Team 2 Color", "Color 2", "color_primary"),
    }
    fg_keys = {
        1: ("Team 1 Text Color", "Text Color 1"),
        2: ("Team 2 Text Color", "Text Color 2"),
    }
    keys = bg_keys[team] if primary else fg_keys[team]
    for key in keys:
        value = customization.get(key)
        if isinstance(value, str) and _HEX_COLOR_RE.match(value):
            return value
    return fallback_bg if primary else fallback_fg


def _team_name(customization: dict, team: int) -> str:
    """Team *team*'s name for the report, or the ``Team N`` placeholder."""
    return raw_team_name(customization, team) or team_placeholder(team)


def _player_suffix(params: dict, locale: str) -> str:
    """`` · #7 Marta``, saying so when it was that player's error."""
    player = player_of(params)
    if player is None:
        return ""
    label = f"#{player['number']} {player['name']}"
    if params.get("point_type") == "opp_error":
        label = _t(locale, "playersErrorBy", player=label)
    return f" · {label}"


def _action_label(record: dict, locale: str) -> str:
    """Human-readable label for an audit-log row in the report.

    No ``(undone)`` suffix is emitted: ``_collapse_undos`` strips
    every undo record (and its forward pair) before this function
    runs, so a row reaching here always represents an action that
    survived to the final state.
    """
    action = record.get("action", "")
    params = record.get("params") or {}
    team = params.get("team")
    if action == "add_point":
        return _t(locale, "actionPoint", team=team) + _player_suffix(params, locale)
    if action == "add_set":
        return _t(locale, "actionSet", team=team)
    if action == "add_timeout":
        return _t(locale, "actionTimeout", team=team)
    if action == "change_serve":
        return _t(locale, "actionServe", team=team)
    if action == "set_score":
        return _t(
            locale, "actionScore",
            team=team,
            set=params.get("set_number"),
            value=params.get("value"),
        )
    if action == "reset":
        return _t(locale, "actionReset")
    return action or _t(locale, "actionUnknown")


# Single source of truth for the timeline chip palette. Each entry
# pairs the chip kind (used as a CSS modifier ``chip-{kind}``) with
# the glyph rendered inside the accent strip and, when applicable,
# the i18n key that names it in the bottom legend.
#
# Order matters — the legend section iterates the catalogue in the
# order entries appear here, so the operator scans them top-to-
# bottom (per-team points, then set / timeout / serve / edit /
# reset).
#
# There is intentionally no ``undone`` entry: ``_collapse_undos``
# strips both halves of every undo pair upstream, so no row that
# reaches the timeline carries an undone state. The frontend
# audit drawer's ``chipCatalogue.ts`` keeps an ``undone`` entry
# because the live operator transcript still surfaces individual
# undo records as their own rows.
_CHIP_CATALOGUE: dict[str, dict[str, str | None]] = {
    "point-t1": {"glyph": "+1", "legend_key": "legendPointT1"},
    "point-t2": {"glyph": "+1", "legend_key": "legendPointT2"},
    # Generic point chip used for legacy/missing-team rows. Not
    # surfaced in the legend because the per-team variants already
    # cover the shared semantics.
    "point":    {"glyph": "+1", "legend_key": None},
    "set":      {"glyph": "🏆", "legend_key": "legendSet"},
    "timeout":  {"glyph": "⏸", "legend_key": "legendTimeout"},
    "serve":    {"glyph": "⇄", "legend_key": "legendServe"},
    "edit":     {"glyph": "✎", "legend_key": "legendEdit"},
    "reset":    {"glyph": "⟲", "legend_key": "legendReset"},
    # Final fallback — keeps unknown actions from rendering a blank
    # accent strip. Intentionally unlabelled in the legend.
    "other":    {"glyph": "•", "legend_key": None},
}


def _chip_glyph(kind: str) -> str:
    """Glyph shown inside the chip accent strip for a given kind."""
    entry = _CHIP_CATALOGUE.get(kind, _CHIP_CATALOGUE["other"])
    glyph = entry["glyph"]
    return glyph if isinstance(glyph, str) else "•"


# Classifier-driven chip metadata. Returns the (modifier, glyph) pair
# the timeline ``<li>`` and its accent strip use to differentiate
# action kinds at a glance. Glyphs come from ``_CHIP_CATALOGUE`` so
# the legend, the per-row strip and any future surface that needs
# the same palette stay consistent without manual sync.
def _chip_classifier(action: str, team: object) -> tuple[str, str]:
    """Map an audit-record action+team to a chip ``(modifier, glyph)``.

    ``modifier`` keys the chip's CSS class (``chip-{modifier}``) so
    the stylesheet can paint a different accent and background per
    action kind. Team-bound rows use ``point-t1`` / ``point-t2`` so
    the running score reads alongside its team colour without
    requiring per-team chip glyphs. ``_collapse_undos`` upstream
    guarantees no undone records reach this function.
    """
    if action == "add_point":
        if team == 1:
            kind = "point-t1"
        elif team == 2:
            kind = "point-t2"
        else:
            kind = "point"
    elif action == "add_set":
        kind = "set"
    elif action == "add_timeout":
        kind = "timeout"
    elif action == "change_serve":
        kind = "serve"
    elif action == "set_score":
        kind = "edit"
    elif action == "reset":
        kind = "reset"
    else:
        kind = "other"
    return (kind, _chip_glyph(kind))


def _clock(seconds: int) -> str:
    """``0:15`` / ``1:23:45``."""
    h, rem = divmod(seconds, 3600)
    m, s = divmod(rem, 60)
    return f"{h}:{m:02d}:{s:02d}" if h else f"{m}:{s:02d}"


def _format_relative_ts(ts: float | None, base_ts: float | None) -> str:
    """``+0:15`` / ``+1:23:45`` style offset from the match start.

    Returns ``"—"`` for missing inputs and ``"+0:00"`` for the very
    first record (relative to itself). Negative deltas would mean an
    out-of-order log; we clamp to zero rather than render a minus sign
    that would baffle the operator.
    """
    if ts is None or base_ts is None:
        return "—"
    return f"+{_clock(max(0, int(float(ts) - float(base_ts))))}"


def _initials(name: str) -> str:
    """Up to two initials for a team mark shown when it has no logo."""
    words = [w for w in name.replace("-", " ").split() if w[:1].isalnum()]
    if len(words) >= 2:
        return (words[0][0] + words[1][0]).upper()
    return (words[0][:2] if words else "?").upper()


def _logo_url(customization: dict, team: int) -> str | None:
    """Return a sanitised logo URL for *team*, or ``None`` if missing.

    Delegates to :func:`app.api.schemas.is_safe_logo_url` — the single
    source of truth for what may reach an ``<img src=…>`` — so hosted
    same-origin icons (``/media/icons/…``) render in the report while
    ``javascript:``-style payloads stay out.
    """
    for key in (f"Team {team} Logo", f"team_{team}_logo", f"logo{team}"):
        value = customization.get(key)
        if not isinstance(value, str):
            continue
        candidate = value.strip()
        if not candidate:
            continue
        if is_safe_logo_url(candidate):
            return candidate
    return None


_RALLY_KEYS = {
    "ace": "rallyAce", "kill": "rallyKill", "block": "rallyBlock", "opp_error": "rallyError",
}


def _rally_info(label: str, team: str, description: str) -> str:
    return (
        f'<span class="rally-info" title="{html.escape(label)}">'
        f'<strong>{html.escape(team)}</strong>'
        f'<span>{html.escape(description)}</span></span>'
    )


def _point_detail(params: dict, names: tuple[str, str], locale: str, label: str) -> str:
    """The point goes to one side, but an opponent error belongs to the other."""
    team = int(params["team"])
    kind = params.get("point_type", "")
    key = _RALLY_KEYS.get(kind, "pointTypeUntagged")
    description = _t(locale, key)
    if kind == "opp_error":
        cause = _cards.error_cause_key(params.get("error_type"))
        if cause != "errorTypeUnknown":
            description += f" · {_t(locale, cause)}"
        description += f" · {names[2 - team]}"
    if player := player_of(params):
        description += f" · #{player['number']} {player['name']}"
    return _rally_info(label, names[team - 1], description)


def _event_detail(record: dict, names: tuple[str, str], locale: str, label: str) -> str:
    params = record["params"]
    if record["action"] == "add_point":
        return _point_detail(params, names, locale, label)
    return _rally_info(label, names[int(params["team"]) - 1], _t(locale, "legendTimeout"))


def _play_link(
    link: tuple[str, int], label: str, player: VideoPlayer | None, *, visible: bool = False,
) -> str:
    """A link into the match video: its time, or with *visible* the label.

    With a *player*, the page's script plays it there instead."""
    url, second = link
    text = label if visible else _clock(second)
    # What is read out includes what is seen, for control by voice.
    name = label if visible else f"{label}, {text}"
    return (
        f'<a class="play" href="{html.escape(url, quote=True)}"{play_attrs(player, second)} target="_blank" '
        f'rel="noopener noreferrer" aria-label="{html.escape(name, quote=True)}">'
        '<svg aria-hidden="true" width="12" height="12" viewBox="0 0 14 14" fill="currentColor">'
        f'<path d="M3 1l9 6-9 6z"/></svg><span>{html.escape(text)}</span></a>'
    )


def _render_timeline(
    audit: list[dict], locale: str, set_count: int,
    *, base_ts: float | None = None, names: tuple[str, str] | None = None,
    set_scores: tuple[tuple[int, int], ...] = (),
    video: tuple[str, VideoTiming] | None = None,
) -> str:
    """Group the audit by set and emit running-score-aware list items.

    *audit* is expected to already be collapsed via
    ``_collapse_undos`` upstream — every consumer in the report
    pipeline shares the same collapsed slice so the timeline,
    set cards, key moments and lead chart stay coherent.

    *base_ts* is the explicit match-start anchor (Start-match
    button or first-point auto-arm). When supplied, relative
    timestamps are measured from there — so a point scored 5 min
    after Start-match reads ``+5:00``, not ``+0:00``. Falls back
    to the first audit record's ts for legacy snapshots without
    an anchor.

    *video* is the match video's link and timing: with it, every point and
    timeout links to the moment of the video where it begins, or plays it on
    the page if that timing has a player.
    """
    if not audit:
        return f'<em>{html.escape(_t(locale, "noAudit"))}</em>'

    if base_ts is None:
        base_ts = next(
            (r.get("ts") for r in audit
             if isinstance(r.get("ts"), (int, float))),
            None,
        )

    video_links = event_links(audit, base_ts, video)
    player = video[1].player if video else None

    by_set: dict[int, list[dict]] = {}
    orphans: list[dict] = []
    for record in audit:
        set_num = _result_set(record)
        target = by_set.setdefault(set_num, []) if set_num else orphans
        target.append(record)

    blocks: list[str] = []
    ordered_keys = [k for k in range(1, set_count + 1) if k in by_set]
    # Include any audit-mentioned set numbers above the formal limit
    # (e.g. data corruption / mode change). They go at the end so the
    # natural set order still reads top-to-bottom.
    for k in sorted(by_set.keys()):
        if k not in ordered_keys:
            ordered_keys.append(k)

    def _render_li(record: dict) -> str:
        rel = _format_relative_ts(record.get("ts"), base_ts)
        label = _action_label(record, locale)
        running = _running_score_pair(record)
        running_html = (
            f' <span class="running">({running[0]}–{running[1]})</span>'
            if running and _is_score_action(record) else ""
        )
        action = record.get("action", "")
        params = record.get("params") or {}
        team = params.get("team")
        detail = html.escape(label)
        if names and team in (1, 2) and action in ("add_point", "add_timeout"):
            detail = _event_detail(record, names, locale, label)
        chip_kind, chip_icon = _chip_classifier(action, team)
        chip_glyph = (
            f'<span class="chip-glyph chip-glyph-{chip_kind}" '
            f'aria-hidden="true">{html.escape(chip_icon)}</span>'
        )
        play = ""
        if link := video_links.get(id(record)):
            score_text = f"{running[0]}–{running[1]}, " if running and running_html else ""
            play = _play_link(link, f'{_t(locale, "watchVideo")}: {score_text}{label}', player)
        return (
            f'<li class="timeline-li chip-{chip_kind}{" has-video" if play else ""}">{chip_glyph}'
            f'<span class="ts">{html.escape(rel)}</span>'
            f'{detail}{running_html}{play}</li>'
        )

    for set_num in ordered_keys:
        records = by_set[set_num]
        items = "".join(_render_li(r) for r in records)
        score = ""
        if 1 <= set_num <= len(set_scores):
            a, b = set_scores[set_num - 1]
            score = f'<b>{a}–{b}</b>'
        # Beside the fold, not in it: its heading is a control already.
        watch = next((
            _play_link(video_links[id(r)], _t(locale, "watchSet", n=set_num), player, visible=True)
            for r in records if id(r) in video_links
        ), "")
        blocks.append(
            f'<section class="timeline-set{" has-video" if watch else ""}">{watch}<details><summary>'
            f'<h3>{html.escape(_t(locale, "groupedSetLabel", n=set_num))}</h3>'
            f'{score}</summary><ol>{items}</ol></details></section>'
        )

    if orphans:
        items = "".join(_render_li(r) for r in orphans)
        blocks.append(f'<section class="timeline-set"><ol>{items}</ol></section>')

    # Mini legend so the per-action chip palette is decodable at a
    # glance. The order is the catalogue's declaration order; each
    # ``legend_key=None`` entry is skipped (e.g. the generic
    # ``point`` and the ``other`` fallback don't earn a row of
    # their own — they overlap semantically with the team-bound
    # points and an unrenderable action respectively).
    legend_html_parts: list[str] = []
    for kind, meta in _CHIP_CATALOGUE.items():
        legend_key = meta.get("legend_key")
        if not legend_key:
            continue
        label = _t(locale, legend_key)
        legend_html_parts.append(
            '<span class="timeline-legend-item">'
            f'<span class="chip-glyph chip-glyph-{kind}" aria-hidden="true">'
            f'{html.escape(_chip_glyph(kind))}</span>'
            f'{html.escape(label)}</span>'
        )
    blocks.append(
        f'<div class="timeline-legend">{"".join(legend_html_parts)}</div>',
    )

    return "".join(blocks) or f'<em>{html.escape(_t(locale, "noAudit"))}</em>'


def _render_logo(customization: dict, team: int) -> str:
    url = _logo_url(customization, team)
    if not url:
        return ""
    return (
        f'<img class="logo" src="{html.escape(url)}" '
        f'alt="" loading="lazy" decoding="async" />'
    )
