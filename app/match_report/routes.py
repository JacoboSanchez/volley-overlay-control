"""Server-rendered match-report routes at ``/match/{match_id}/report``.

Reads the archive snapshot written by :mod:`app.api.match_archive` and
renders a single self-contained HTML page suitable for the browser's
built-in "Save as PDF" workflow.

Authentication
--------------

By default the route is **gated**: the snapshot bundles the audit log
and full team customization (logos, names, colors) and is strictly
more sensitive than live overlay state. ``app.match_report_access``
admits a reader if any of:

* the request carries the **owner's** session cookie (the user whose
  overlay produced the match);
* the URL carries a valid HMAC capability (``?exp=…&sig=…``), minted
  by the owner via ``POST /api/v1/matches/{id}/sign-url`` and signed
  with ``MATCH_REPORT_SIGNING_SECRET``;
* the URL carries a tournament share token (``?t=…``) and the match is a
  member of that tournament (see :mod:`app.match_report.tournament`);
* ``MATCH_REPORT_PUBLIC=true``, in which case any caller with the
  (non-guessable, hash-prefixed) ``match_id`` can read the report.
  This matches the ``/overlay/{public_token}`` model and is
  appropriate for deployments that already share output URLs widely.

Otherwise the route returns 401. Deleting a match is owner-only and
lives on the account API (``DELETE /api/v1/matches/{match_id}``).
"""

from __future__ import annotations

import html
import logging
import time
from urllib.parse import urlencode

from fastapi import APIRouter, Header, HTTPException, Query, Request
from fastapi.responses import HTMLResponse, Response
from pydantic import ValidationError

from app.api import match_archive
from app.api.overlay_links_service import configured_public_url
from app.match_report.access import check_read_access, cookie_user_owns, cookie_user_owns_payload
from app.match_report.cards import _render_highlights
from app.match_report.color_utils import (
    _CHART_FALLBACK_DARK,
    _CHART_SURFACE_DARK,
    _chart_color,
    _ensure_distinct_chart_colors,
)
from app.match_report.export import csv_filename, render_point_log_csv
from app.match_report.i18n import pick_locale
from app.match_report.i18n import t as _t
from app.match_report.overview import render_overview
from app.match_report.player_highlights import render_player_highlights
from app.match_report.players import collect_players, render_players
from app.match_report.render import (
    LOCAL_TIME_JS,
    _fmt_seconds,
    _fmt_ts,
    _fmt_ts_html,
    _render_logo,
    _render_timeline,
    _team_color,
    _team_name,
)
from app.match_report.sections import (
    ReportData,
    render_head_to_head,
    render_hero,
    render_momentum_chart,
    render_more_matches,
    render_point_types,
    render_set_cards,
    set_flows,
)
from app.match_report.stats import (
    _collapse_undos,
    _compute_stats,
    _effective_started_at,
    _initial_serve_from_pregame,
    _played_set_count,
    _safe_int,
    _trim_pregame,
)
from app.match_report.team_charts import errors_by_cause, render_team_charts
from app.match_report.template import REPORT_TEMPLATE as _REPORT_TEMPLATE
from app.match_report.tournament import SHARE_HEADERS, report_context, report_url
from app.match_report.video_player import (
    PLAYER_CSS,
    PLAYER_JS,
    player_csp,
    render_player,
    render_preview,
)
from app.video_timing import VideoPlayer, stored_video_timing, video_player_default

logger = logging.getLogger(__name__)

match_report_router = APIRouter()


@match_report_router.get(
    "/match/{match_id}/report",
    response_class=HTMLResponse,
    summary="Print-friendly HTML report for an archived match",
)
def match_report(
    match_id: str,
    request: Request,
    exp: str | None = Query(default=None,
                               description="Signed-URL expiry (unix seconds)."),
    sig: str | None = Query(default=None,
                               description="Signed-URL HMAC-SHA256 hex digest."),
    t: str | None = Query(default=None,
                             description="Tournament share token."),
    lang: str | None = Query(
        default=None,
        description=(
            "Force the report locale (en/es/pt/it/fr/de). When the "
            "operator shares the report from the React control UI, "
            "the share dialog appends ``?lang=<active-locale>`` so "
            "the spectator sees the same language the operator was "
            "using. Falls back to the request's ``Accept-Language`` "
            "header (browser preference) when omitted, then to "
            "English. Unsupported values fall back the same way."
        ),
    ),
    accept_language: str | None = Header(default=None),
) -> HTMLResponse:
    # Explicit ``?lang=`` wins over the browser's ``Accept-Language``.
    # Without this, a report shared from a Spanish-set control UI to
    # a browser with an English Accept-Language would render in
    # English — surprising the operator who set the locale.
    # An unsupported ``?lang=xx`` falls through to ``Accept-Language``
    # rather than locking the report into the default — otherwise
    # the cap would silently override a usable browser preference.
    locale = pick_locale(lang, accept_language)
    # A reader who arrived from a tournament page keeps that context: the
    # copy-link button / CSV carry the share token (so the copied link
    # works for the next reader too), the toolbar links back to the
    # tournament and names the match's phase, and the page ends with a few
    # more of its matches. ``tournament`` is ``None`` for a token that does
    # not cover this match, so a stray ``?t=`` never renders a link. It is
    # resolved once, here, and doubles as the token's access check.
    tournament = report_context(match_id, t, locale)
    check_read_access(
        request, match_id, exp=exp, sig=sig, tournament_granted=tournament is not None,
    )
    payload = match_archive.load_match(match_id)
    if payload is None:
        raise HTTPException(status_code=404, detail="Match not found.")
    customization = payload.get("customization", {}) or {}
    final = payload.get("final_state", {}) or {}
    config = payload.get("config", {}) or {}
    video_url = payload.get("video_url")
    video_timing = stored_video_timing(payload.get("video_timing"))
    if video_timing and video_timing.player and video_player_default() == "disabled":
        video_timing.player = None
    timeline_video = (video_url, video_timing) if video_url and video_timing else None
    player = video_timing.player if timeline_video and video_timing else None
    # Only the owner may edit the link, however this page was reached.
    is_owner = cookie_user_owns_payload(request, payload)
    raw_audit = payload.get("audit_log", []) or []
    # The "match" only exists from the first scored point onward — see
    # ``_first_scoring_index`` for the rationale. Every audit consumer
    # below operates on the trimmed slice so pre-game noise (resets,
    # stray clicks) doesn't skew durations, the chart, or relative times.
    # ``_collapse_undos`` then drops both halves of every undo pair so
    # every reducer (set flows, key moments, lead chart, …) sees the same
    # final-state narrative the timeline renders.
    audit = _collapse_undos(_trim_pregame(raw_audit))
    # The serve/receive walk needs to know who served the *first*
    # rally, and that fact lives in the pregame slice the trim just
    # dropped (the operator's pre-match serve assignment). Seed it
    # from the raw log before the slice is forgotten.
    initial_serve = _initial_serve_from_pregame(raw_audit)

    team1_name = _team_name(customization, 1)
    team2_name = _team_name(customization, 2)

    team1 = final.get("team_1", {}) or {}
    team2 = final.get("team_2", {}) or {}
    team1_sets = team1.get("sets") or 0
    team2_sets = team2.get("sets") or 0
    sets_limit = config.get("sets_limit") or 5
    # Trailing sets that never saw points (e.g. set 3 of a 2-0 best-of-3)
    # don't earn a column / chart / duration cell; they'd just read as
    # ``—``s and dilute the rest of the report.
    played_sets = _played_set_count(final, sets_limit)

    t1_color = _team_color(customization, 1, primary=True)
    t1_fg = _team_color(customization, 1, primary=False)
    t2_color = _team_color(customization, 2, primary=True)
    t2_fg = _team_color(customization, 2, primary=False)
    # The team's brand colour can be white-on-white (or the same hue
    # for both teams) on the report's neutral surface — that would
    # erase the chart polylines and the highlight text. Snap to a
    # contrast-safe pick for the chart / legend layer; the panel
    # backgrounds in ``.scoreboard`` keep the original brand colour.
    t1_chart, t2_chart = _ensure_distinct_chart_colors(
        _chart_color(1, t1_color, t1_fg),
        _chart_color(2, t2_color, t2_fg),
    )
    # Same resolution against the dark surface for the
    # ``prefers-color-scheme: dark`` palette — a navy brand that reads
    # fine on the light page would vanish on #1e1e1e without this.
    t1_chart_dark, t2_chart_dark = _ensure_distinct_chart_colors(
        _chart_color(
            1, t1_color, t1_fg,
            surface=_CHART_SURFACE_DARK, fallbacks=_CHART_FALLBACK_DARK,
        ),
        _chart_color(
            2, t2_color, t2_fg,
            surface=_CHART_SURFACE_DARK, fallbacks=_CHART_FALLBACK_DARK,
        ),
        fallbacks=_CHART_FALLBACK_DARK,
    )

    stats = _compute_stats(audit, initial_serve=initial_serve)

    effective_started_at = _effective_started_at(payload, audit)
    ended_at = payload.get("ended_at")
    effective_duration: float | None
    if (
        effective_started_at is not None
        and isinstance(ended_at, (int, float))
    ):
        effective_duration = max(
            0.0, float(ended_at) - effective_started_at,
        )
    else:
        effective_duration = payload.get("duration_s")

    # ``winning_team`` is archived at match end; snapshots without it
    # (aborted matches, legacy rows) render no winner emphasis at all.
    winning_team = payload.get("winning_team")
    winner = winning_team if winning_team in (1, 2) else None

    # Final per-set scores of the sets that saw points. They feed the hero
    # chips, the set cards and the Open Graph description — what a chat-app
    # unfurl should say about a match.
    played_scores = tuple(
        (
            _safe_int((team1.get("scores") or {}).get(f"set_{i}"), 0),
            _safe_int((team2.get("scores") or {}).get(f"set_{i}"), 0),
        )
        for i in range(1, played_sets + 1)
    )
    if not any(a or b for a, b in played_scores):
        played_scores = ()
    set_scores = ", ".join(f"{a}–{b}" for a, b in played_scores if a or b)

    data = ReportData(
        locale=locale,
        names=(team1_name, team2_name),
        sets_won=(_safe_int(team1_sets, 0), _safe_int(team2_sets, 0)),
        set_scores=played_scores,
        flows=set_flows(audit),
        stats=stats,
        set_points=_safe_int(config.get("points_limit"), 0) or 25,
        last_set_points=_safe_int(config.get("points_limit_last_set"), 0) or 15,
        sets_limit=_safe_int(sets_limit, 5),
    )

    # ``match_label`` and ``permalink`` are kept raw here — every
    # consumer escapes at insertion time. Pre-escaping the source
    # would push the title through ``html.escape`` twice (once here,
    # once at the template kwarg) and produce ``&amp;amp;`` for any
    # ``&`` in a team name.
    match_label = f"{team1_name} {team1_sets} – {team2_sets} {team2_name}"
    # The footer permalink is what ends up on paper / in a saved PDF, so it
    # stays the bare report URL: printing one report must not hand out the
    # token that opens the whole tournament. Only the interactive copy-link
    # button (``permalink``) carries it.
    #
    # Both are absolute when ``OVERLAY_PUBLIC_URL`` names the public address,
    # so a pasted or printed link opens. Without it they stay relative and the
    # page's script resolves them against the address it was opened on, which
    # is right for its reader even behind a proxy that hides the host.
    footer_permalink = f"{configured_public_url()}/match/{match_id}/report"
    permalink = footer_permalink
    tournament_back = ""
    more_matches = ""
    if tournament is not None:
        permalink += "?" + urlencode({"t": tournament.share_token})
        back_href = f"/event/{tournament.share_token}?" + urlencode({"lang": locale})
        tournament_back = (
            f'<a class="toolbar-link" href="{html.escape(back_href, quote=True)}">'
            f"\u2039 {html.escape(tournament.name)}</a>"
        )
        if tournament.phase:
            tournament_back += (
                f'<span class="phase-chip">{html.escape(tournament.phase)}</span>'
            )
        more_matches = render_more_matches(
            _t(locale, "moreMatches", name=tournament.name),
            [
                (report_url(tournament.share_token, locale, other_id), label, phase)
                for other_id, label, phase in tournament.others
            ],
        )
    og_description = (
        _t(locale, "ogDescription",
           sets=set_scores, date=_fmt_ts(payload.get("ended_at")))
        if set_scores else match_label
    )
    # The Download-CSV anchor must keep working for signed-URL
    # readers: carry the capability params through so the CSV route's
    # identical access ladder admits them. Built server-side so the
    # link works without JS.
    csv_params = urlencode(
        [(k, v) for k, v in (
            ("exp", exp), ("sig", sig),
            ("t", tournament.share_token if tournament is not None else None),
        ) if v],
    )
    csv_href = f"/match/{match_id}/report.csv" + (
        f"?{csv_params}" if csv_params else ""
    )

    # ``config`` values are operator-controlled — the string is escaped
    # wherever it lands. ``Best of {sets_limit}`` is the *match rule* and
    # stays at sets_limit even when fewer sets actually got played.
    format_desc = _t(
        locale, "formatDesc",
        sets=sets_limit,
        points=config.get("points_limit") or "—",
        last=config.get("points_limit_last_set") or "—",
    )
    total_points = sum(a + b for a, b in played_scores)
    # ``_fmt_ts_html`` wraps the UTC text in a ``data-utc-ts`` span so the
    # template script can rewrite it into the viewer's local time; it is
    # inserted unescaped by design.
    ended_at_display = _fmt_ts_html(payload.get("ended_at"))
    hero_meta = ended_at_display
    if winner is not None:
        hero_meta = (
            f'<span class="status">{html.escape(_t(locale, "statusFinal"))}</span>'
            f" &middot; {hero_meta}"
        )
    hero_foot = " · ".join(part for part in (
        f"{_t(locale, 'duration')} {_fmt_seconds(effective_duration)}",
        _t(locale, "totalPointsValue", n=total_points) if total_points else "",
        format_desc,
    ) if part)

    moments = _render_highlights(
        stats, locale, team1_name=team1_name, team2_name=team2_name,
    )
    players = collect_players(audit)
    overview = render_overview(data) if data.has_point_log else render_head_to_head(data)
    sections_html = "".join((
        errors_by_cause(data),
        render_head_to_head(data) if data.has_point_log else "",
        render_momentum_chart(data),
        render_set_cards(data),
        render_point_types(data),
        render_team_charts(data),
        (
            f'<section class="block"><h2>{html.escape(_t(locale, "keyMoments"))}</h2>'
            f'<div class="highlights">{moments}</div></section>'
            if moments else ""
        ),
    ))
    player_section = (
        '<details class="report-fold" id="report-players">'
        f'<summary>{html.escape(_t(locale, "playerStats"))}</summary>'
        + render_players(players, data.names, locale, set_count=played_sets)
        + render_player_highlights(audit, players, data)
        + "</details>"
    ) if players else ""

    # A match archived without a point-by-point log has no timeline to show.
    timeline_section = (
        '<details class="report-fold" id="report-timeline-section">'
        f'<summary>{html.escape(_t(locale, "pointLog"))}</summary>'
        f'<p class="hint">{html.escape(_t(locale, "timelineHint"))}'
        + (f' {html.escape(_t(locale, "timelineVideoHint"))}' if timeline_video else "")
        + "</p>"
        '<div class="timeline">'
        + _render_timeline(
            audit, locale, played_sets, base_ts=effective_started_at,
            names=data.names, set_scores=played_scores, video=timeline_video,
        )
        + "</div></details>"
    ) if audit else ""
    if 'class="play"' not in timeline_section:
        player = None  # Nothing to play.

    # The reports page has the forms, and comes back to this same address.
    back = f"/match/{match_id}/report" + (f"?{request.url.query}" if request.url.query else "")
    edit_buttons = "".join(
        f'<a class="toolbar-link" href="/reports?'
        f'{html.escape(urlencode({form: match_id, "return": back}), quote=True)}">'
        f'{html.escape(_t(locale, label))}</a>'
        for form, label in (
            ("date", "changeDate"), ("video", "editVideo" if video_url else "addVideo"),
        )
    ) if is_owner else ""

    rendered = _REPORT_TEMPLATE.format(
        # ``locale`` derives from the ``?lang=`` param / ``Accept-Language``
        # header and lands in the ``<html lang="…">`` attribute — escape it
        # like every other request-derived kwarg (and like the matches-index
        # page already does) so the template line can never reflect
        # attacker bytes.
        locale=html.escape(locale, quote=True),
        title=html.escape(_t(locale, "title", label=match_label)),
        og_description=html.escape(og_description, quote=True),
        match_label=html.escape(match_label),
        match_id=html.escape(payload.get("match_id", match_id)),
        # Strict-hex values (``_team_color`` / the contrast machinery),
        # inserted raw into CSS custom properties.
        team1_color=t1_color,
        team2_color=t2_color,
        team1_chart=t1_chart,
        team2_chart=t2_chart,
        team1_chart_dark=t1_chart_dark,
        team2_chart_dark=t2_chart_dark,
        hero_html=render_hero(
            data,
            logos=(_render_logo(customization, 1), _render_logo(customization, 2)),
            winner=winner, meta_html=hero_meta, foot=hero_foot, video_url=video_url,
            video_button=player is None,
        ),
        overview=overview,
        details_heading=html.escape(_t(locale, "reportDetails")),
        sections_html=sections_html,
        player_section=player_section,
        more_matches=more_matches,
        format_desc=html.escape(format_desc),
        started_at_display=_fmt_ts_html(effective_started_at),
        ended_at_display=ended_at_display,
        duration_display=html.escape(_fmt_seconds(effective_duration)),
        audit_count=len(audit),
        timeline_section=timeline_section,
        # i18n labels
        h_match_facts=html.escape(_t(locale, "matchFacts")),
        h_match_id=html.escape(_t(locale, "matchId")),
        h_format=html.escape(_t(locale, "format")),
        h_started=html.escape(_t(locale, "started")),
        h_ended=html.escape(_t(locale, "ended")),
        h_duration=html.escape(_t(locale, "duration")),
        h_audit_entries=html.escape(_t(locale, "auditEntries")),
        footer_text=html.escape(_t(locale, "footer")),
        permalink_label=html.escape(_t(locale, "permalinkLabel")),
        permalink_display=html.escape(footer_permalink),
        footer_permalink=html.escape(footer_permalink, quote=True),
        generated_label=html.escape(_t(locale, "generatedLabel")),
        # Same shape (and same local-time enhancement) as the started /
        # ended cells in the match-facts table, so the footer reads
        # consistently regardless of locale.
        generated_at_display=_fmt_ts_html(time.time()),
        btn_print=html.escape(_t(locale, "print")),
        # No timeline, no "include it in the printout?" question.
        print_button_attrs=' aria-haspopup="dialog"' if timeline_section else "",
        print_dialog=_print_dialog(locale) if timeline_section else "",
        edit_buttons=edit_buttons,
        btn_copy=html.escape(_t(locale, "copyLink")),
        btn_copy_ok=html.escape(_t(locale, "copyLinkOk")),
        btn_csv=html.escape(_t(locale, "downloadCsv")),
        csv_href=html.escape(csv_href, quote=True),
        permalink=html.escape(permalink, quote=True),
        tournament_back=tournament_back,
        local_time_js=LOCAL_TIME_JS,
        video_section=render_player(player, video_url or "", locale) if player else "",
        player_css=PLAYER_CSS if player else "",
        player_js=PLAYER_JS if player else "",
    )
    # With the share token in its URL the page must not leak it through a
    # ``Referer`` (team logos can be third-party images) nor be indexed —
    # the same headers the event page itself sends.
    headers = dict(SHARE_HEADERS) if tournament is not None else {}
    if player:
        headers["Content-Security-Policy"] = player_csp(player)
    return HTMLResponse(content=rendered, headers=headers)


@match_report_router.get(
    "/match/{match_id}/video-preview",
    response_class=HTMLResponse,
    summary="The video player its owner is setting up, for the form",
)
def video_preview(
    match_id: str, request: Request, player: str = Query(max_length=4096),
    second: int = Query(ge=0, le=2_000_000),
) -> HTMLResponse:
    """The player the owner is setting up, for the form to show in a frame.

    A page of its own, so that only it has to be allowed to embed a site.
    """
    # Not a page to be sent to: it shows whatever address its link carries.
    if request.headers.get("sec-fetch-dest", "iframe") != "iframe":
        raise HTTPException(status_code=403, detail="Only for the video form.")
    if video_player_default() == "disabled" or not cookie_user_owns(request, match_id):
        raise HTTPException(status_code=404, detail="Match not found.")
    try:
        parsed = VideoPlayer.model_validate_json(player)
    except ValidationError as exc:
        raise HTTPException(status_code=422, detail="Not a valid player.") from exc
    return HTMLResponse(
        content=render_preview(parsed, second),
        headers={**SHARE_HEADERS, "Content-Security-Policy": player_csp(parsed)},
    )


def _print_dialog(locale: str) -> str:
    """The "include the timeline?" question asked before printing.

    Its own dialog, not ``window.confirm``: the browser's box can only say
    OK / Cancel, and "Cancel" reads as "don't print". Yes and No both print;
    the close button and Escape leave without printing.
    """
    esc = html.escape
    return (
        '<dialog class="print-ask" id="print-ask" aria-labelledby="print-ask-q">'
        '<form method="dialog">'
        '<div class="print-ask-head">'
        f'<p class="print-ask-q" id="print-ask-q">{esc(_t(locale, "printIncludeLogPrompt"))}</p>'
        '<button type="submit" class="print-ask-close" value="close" '
        f'aria-label="{esc(_t(locale, "close"), quote=True)}">\u00d7</button>'
        "</div>"
        '<div class="print-ask-actions">'
        f'<button type="submit" value="no">{esc(_t(locale, "printNo"))}</button>'
        f'<button type="submit" class="print-ask-yes" value="yes" autofocus>'
        f'{esc(_t(locale, "printYes"))}</button>'
        "</div></form></dialog>"
    )


@match_report_router.get(
    "/match/{match_id}/report.csv",
    summary="Point-log CSV export for an archived match",
)
def match_report_csv(
    match_id: str,
    request: Request,
    exp: str | None = Query(default=None,
                               description="Signed-URL expiry (unix seconds)."),
    sig: str | None = Query(default=None,
                               description="Signed-URL HMAC-SHA256 hex digest."),
    t: str | None = Query(default=None,
                             description="Tournament share token."),
) -> Response:
    """Machine-readable point log for the same archived match.

    Access mirrors ``/match/{id}/report`` exactly — owner cookie,
    signed URL, tournament share token, or ``MATCH_REPORT_PUBLIC``. The signature covers only
    ``match_id|exp`` (not the path), so a signed *report* link's
    ``exp``/``sig`` params deliberately open the CSV too: it exposes
    the same collapsed audit slice the report's timeline already
    renders, just in rows.
    """
    check_read_access(request, match_id, exp=exp, sig=sig, tournament_token=t)
    payload = match_archive.load_match(match_id)
    if payload is None:
        raise HTTPException(status_code=404, detail="Match not found.")

    raw_audit = payload.get("audit_log", []) or []
    # Same slice as the HTML report: pregame noise trimmed, undo pairs
    # collapsed — the CSV and the rendered timeline must agree.
    audit = _collapse_undos(_trim_pregame(raw_audit))

    customization = payload.get("customization", {}) or {}
    final = payload.get("final_state", {}) or {}
    team1_sets = (final.get("team_1", {}) or {}).get("sets") or 0
    team2_sets = (final.get("team_2", {}) or {}).get("sets") or 0
    match_label = (
        f"{_team_name(customization, 1)} {team1_sets} "
        f"{team2_sets} {_team_name(customization, 2)}"
    )

    body = render_point_log_csv(
        audit, base_ts=_effective_started_at(payload, audit),
    )
    filename = csv_filename(match_label, payload.get("match_id", match_id))
    return Response(
        content=body,
        media_type="text/csv; charset=utf-8",
        headers={
            "Content-Disposition": f'attachment; filename="{filename}"',
        },
    )
