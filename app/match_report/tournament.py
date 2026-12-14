"""Public tournament page at ``/tournament/{share_token}``.

A tournament is an owner-curated set of archived matches (see
:mod:`app.tournaments_service`). Its ``share_token`` **is** the credential:
anyone holding the link can browse the tournament's matches and open their
reports (each report link carries ``?t=<share_token>``, which
``app.match_report.access`` accepts for member matches only). Unlike
``/matches/{public_token}`` this neither needs ``MATCH_REPORT_PUBLIC`` nor
reveals an overlay's ``public_token``.

Server-rendered with the same look, sort and paging as the per-overlay
history page. Two chip rows filter the list: one per day that has matches,
and — when the owner defined phases (Semi-final, Final, ...) — one per phase.
"""

from __future__ import annotations

import html
from urllib.parse import urlencode

from fastapi import APIRouter, Header, HTTPException, Query
from fastapi.responses import HTMLResponse

from app import tournaments_service
from app.db.engine import session_scope
from app.match_report.history import (
    _PAGE_CSS,
    PAGE_SIZE,
    _day_bounds,
    _day_key,
    _fmt_date,
    _fmt_duration,
    _t,
    _teams_cell,
    _valid_day,
)
from app.match_report.i18n import resolve_locale

tournament_router = APIRouter()

# The share token must never leak through a ``Referer`` header when a reader
# follows an outbound link, and the page must stay out of search indexes.
_HEADERS = {"Referrer-Policy": "no-referrer", "X-Robots-Tag": "noindex"}


def _parse_phase(raw: str, known: set[int]) -> int | None:
    """The phase id *raw* names, or ``None`` (= no phase filter).

    Anything that is not one of this tournament's phase ids degrades to "no
    filter": a stale id, another tournament's id, or junk. ``isdigit`` alone
    is not enough to guard ``int()`` — it accepts characters such as ``²``
    that ``int`` rejects, and an absurdly long digit string trips Python's
    int-conversion limit — so restrict to short ASCII digit strings.
    """
    if not (raw.isascii() and raw.isdigit() and len(raw) <= 10):
        return None
    value = int(raw)
    return value if value in known else None


def _url(token: str, *, sort: str, direction: str, day: str, phase: int | None,
         locale: str, page: int = 1) -> str:
    params: dict[str, object] = {"sort": sort, "dir": direction}
    if day:
        params["day"] = day
    if phase is not None:
        params["phase"] = phase
    if page and page != 1:
        params["page"] = page
    params["lang"] = locale
    return f"/tournament/{token}?{urlencode(params)}"


def _sort_link(token: str, locale: str, label: str, col: str,
               sort: str, direction: str, day: str, phase: int | None) -> str:
    nxt = "asc" if (sort == col and direction != "asc") else "desc"
    arrow = ""
    if sort == col:
        arrow = " ▲" if direction == "asc" else " ▼"
    href = _url(token, sort=col, direction=nxt, day=day, phase=phase, locale=locale)
    return f"<a href='{html.escape(href)}'>{html.escape(label)}{arrow}</a>"


def _chips(items: list[tuple[str, str, bool]]) -> str:
    """One filter row from ``(href, label, active)`` triples."""
    out = []
    for href, label, active in items:
        cls = " class='active'" if active else ""
        out.append(f"<a{cls} href='{html.escape(href)}'>{html.escape(label)}</a>")
    return "<div class='filters'>" + "".join(out) + "</div>"


def _phase_chips(token: str, locale: str, phases: list[tuple[int, str]],
                 active_phase: int | None, day: str, sort: str, direction: str) -> str:
    if not phases:
        return ""
    options: list[tuple[int | None, str]] = [(None, _t(locale, "allPhases")), *phases]
    return _chips([
        (_url(token, sort=sort, direction=direction, day=day, phase=value, locale=locale),
         label, value == active_phase)
        for value, label in options
    ])


def _day_chips(token: str, locale: str, days: list[str], active_day: str,
               phase: int | None, sort: str, direction: str) -> str:
    if len(days) < 2:
        return ""
    return _chips([
        (_url(token, sort=sort, direction=direction, day=value, phase=phase, locale=locale),
         label, value == active_day)
        for value, label in [("", _t(locale, "allDays")), *((d, d) for d in days)]
    ])


def _render(token: str, locale: str, name: str, rows: list[dict], total: int,
            days: list[str], phases: list[tuple[int, str]], sort: str, direction: str,
            day: str, phase: int | None, page: int, pages: int) -> str:
    phase_names = dict(phases)
    span = ""
    if days:
        span = days[0] if days[0] == days[-1] else f"{days[0]} – {days[-1]}"
    sub_parts = [_t(locale, "matchCount", n=total)] + ([span] if span else [])
    header = (
        f"<p class='eyebrow'>{html.escape(_t(locale, 'tournament'))}</p>"
        f"<h1>{html.escape(name)}</h1>"
        f"<p class='sub'>{html.escape(' · '.join(sub_parts))}</p>"
    )
    chips = (
        _phase_chips(token, locale, phases, phase, day, sort, direction)
        + _day_chips(token, locale, days, day, phase, sort, direction)
    )
    if not rows:
        body = chips + f"<p class='empty'>{html.escape(_t(locale, 'empty'))}</p>"
    else:
        trs = []
        for m in rows:
            report = (
                f"/match/{m.get('match_id', '')}/report?"
                + urlencode({"t": token, "lang": locale})
            )
            trs.append(
                "<tr>"
                f"<td>{html.escape(_fmt_date(m.get('ended_at')))}</td>"
                + (
                    f"<td>{html.escape(phase_names.get(m.get('phase_id') or 0, '—'))}</td>"
                    if phases else ""
                )
                + f"<td>{_teams_cell(locale, m)}</td>"
                f"<td>{html.escape(_fmt_duration(locale, m.get('duration_s')))}</td>"
                f"<td><a class='btn' href='{html.escape(report)}'>"
                f"{html.escape(_t(locale, 'open'))}</a></td>"
                "</tr>"
            )
        head = (
            "<tr>"
            f"<th>{_sort_link(token, locale, _t(locale, 'date'), 'ended', sort, direction, day, phase)}</th>"
            + (f"<th>{html.escape(_t(locale, 'phase'))}</th>" if phases else "")
            + f"<th>{html.escape(_t(locale, 'match'))}</th>"
            f"<th>{_sort_link(token, locale, _t(locale, 'duration'), 'duration', sort, direction, day, phase)}</th>"
            "<th></th></tr>"
        )
        pager = ""
        if pages > 1:
            def _page_btn(target: int, key: str, on: bool) -> str:
                if not on:
                    return f"<span class='btn disabled'>{html.escape(_t(locale, key))}</span>"
                href = _url(token, sort=sort, direction=direction, day=day,
                            phase=phase, locale=locale, page=target)
                return f"<a class='btn' href='{html.escape(href)}'>{html.escape(_t(locale, key))}</a>"
            pager = (
                "<div class='pager'>"
                + _page_btn(page - 1, "prev", page > 1)
                + f"<span>{html.escape(_t(locale, 'pageOf', page=page, pages=pages))}</span>"
                + _page_btn(page + 1, "next", page < pages) + "</div>"
            )
        body = (
            chips + "<table><thead>" + head + "</thead><tbody>"
            + "".join(trs) + "</tbody></table>" + pager
        )
    title = f"{_t(locale, 'tournament')} — {name}"
    return f"""<!DOCTYPE html>
<html lang="{html.escape(locale)}"><head>
<meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="robots" content="noindex"><meta name="referrer" content="no-referrer">
<title>{html.escape(title)}</title>
<style>
{_PAGE_CSS}
.eyebrow {{ margin:0; color:#98a2b3; font-size:0.78rem; letter-spacing:0.06em; text-transform:uppercase; }}
h1 {{ margin:4px 0 6px; font-size:1.6rem; }}
.sub {{ margin:0 0 18px; color:#98a2b3; }}
</style></head>
<body>{header}{body}</body></html>"""


@tournament_router.get(
    "/tournament/{share_token}",
    response_class=HTMLResponse,
    summary="Public tournament page (share-token capability)",
)
def tournament_page(
    share_token: str,
    sort: str = Query(default="ended"),
    dir: str = Query(default="desc"),
    day: str = Query(default=""),
    phase: str = Query(default=""),
    page: int = Query(default=1, ge=1),
    lang: str | None = Query(default=None),
    accept_language: str | None = Header(default=None),
) -> HTMLResponse:
    locale = resolve_locale(lang if lang else accept_language)
    sort = "duration" if sort == "duration" else "ended"
    direction = "asc" if dir == "asc" else "desc"
    active_day = _valid_day(day)

    with session_scope() as db:
        tournament = tournaments_service.get_by_share_token(db, share_token)
        if tournament is None:
            raise HTTPException(status_code=404, detail="Not found.")
        days = sorted({
            d for ts in tournaments_service.list_match_times(db, tournament.id)
            if (d := _day_key(ts))
        })
        phases = [(p.id, p.name) for p in tournaments_service.list_phases(db, tournament.id)]
        active_phase = _parse_phase(phase, {pid for pid, _ in phases})
        ended_from: float | None = None
        ended_to: float | None = None
        if active_day:
            ended_from, ended_to = _day_bounds(active_day)
        total_all = tournaments_service.count_match_summaries(db, tournament.id)
        total = (
            tournaments_service.count_match_summaries(
                db, tournament.id,
                ended_from=ended_from, ended_to=ended_to, phase_id=active_phase,
            ) if (active_day or active_phase is not None) else total_all
        )
        pages = max(1, (total + PAGE_SIZE - 1) // PAGE_SIZE)
        page = min(page, pages)
        rows = tournaments_service.list_match_summaries(
            db, tournament.id,
            ended_from=ended_from, ended_to=ended_to, phase_id=active_phase,
            sort=sort, direction=direction,
            limit=PAGE_SIZE, offset=(page - 1) * PAGE_SIZE,
        )
        rendered = _render(
            tournament.share_token, locale, tournament.name, rows, total_all,
            days, phases, sort, direction, active_day, active_phase, page, pages,
        )
    return HTMLResponse(rendered, headers=_HEADERS)
