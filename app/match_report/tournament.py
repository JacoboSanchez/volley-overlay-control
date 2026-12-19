"""Public tournament page at ``/event/{share_token}``.

A tournament is an owner-curated set of archived matches (see
:mod:`app.tournaments_service`). Its ``share_token`` **is** the credential:
anyone holding the link can browse the tournament's matches and open their
reports (each report link carries ``?t=<share_token>``, which
``app.match_report.access`` accepts for member matches only). Unlike
``/matches/{public_token}`` this neither needs ``MATCH_REPORT_PUBLIC`` nor
reveals an overlay's ``public_token``.

Server-rendered. Matches are grouped by the owner's phases, latest phase
first, each as a card with its per-set scores. A phase flagged as a group
stage gets a standings table computed from its matches; the phase flagged as
deciding the winner feeds the card at the top — the *champion* (winner of
its latest match) or, when that phase is a group stage, the standings
*leader*. Chips filter by phase, a calendar popover by day and a select by
team.

Times follow the match report's convention: each is printed with its zone
(the server's, which is also the zone the day filter groups by) and rewritten
into the reader's local time by a small script.
"""

from __future__ import annotations

import html
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any
from urllib.parse import urlencode

from fastapi import APIRouter, Header, HTTPException, Query
from fastapi.responses import HTMLResponse

from app import tournaments_service
from app.db.engine import session_scope
from app.match_report.history import (
    _MONTHS,
    _day_key,
    _fmt_duration,
    _month_grid,
    _valid_day,
    _week_row,
)
from app.match_report.history import _t as _history_t
from app.match_report.i18n import pick_locale
from app.match_report.render import (
    LOCAL_TIME_JS,
    _initials,
    _logo_url,
    _team_color,
    _team_name,
)
from app.match_report.stats import _safe_int
from app.team_names import MAX_TEAM_FILTER

tournament_router = APIRouter()

# The share token must never leak through a ``Referer`` header when a reader
# follows an outbound link, and the page must stay out of search indexes.
SHARE_HEADERS = {"Referrer-Policy": "no-referrer", "X-Robots-Tag": "noindex"}

_MAX_SETS = 9

# Strings specific to this page (the shared ones — "All phases", "All days",
# "{n} min", ... — come from the history page's table).
_STRINGS: dict[str, dict[str, str]] = {
    "en": {
        "champion": "Champion", "leader": "Leader", "allTeams": "All teams",
        "standings": "Standings", "matches": "Matches", "report": "Report",
        "viewReport": "View report", "noPhase": "No phase",
        "played": "Played", "playedAbbr": "P", "won": "Won", "wonAbbr": "W",
        "lost": "Lost", "lostAbbr": "L", "sets": "Sets", "points": "Points",
        "ratio": "Ratio", "record": "{w} won · {l} lost", "filters": "Filters",
        "noFilterMatches": "No matches for these filters.", "clearFilters": "Clear filters",
        "ofTotalMatches": "of {total} matches", "ofOneMatch": "of 1 match",
    },
    "es": {
        "champion": "Campeón", "leader": "Líder", "allTeams": "Todos los equipos",
        "standings": "Clasificación", "matches": "Partidos", "report": "Informe",
        "viewReport": "Ver informe", "noPhase": "Sin fase",
        "played": "Jugados", "playedAbbr": "PJ", "won": "Ganados", "wonAbbr": "G",
        "lost": "Perdidos", "lostAbbr": "P", "sets": "Sets", "points": "Puntos",
        "ratio": "Ratio", "record": "{w} ganados · {l} perdidos", "filters": "Filtros",
        "noFilterMatches": "Ningún partido coincide con estos filtros.",
        "clearFilters": "Quitar filtros", "ofTotalMatches": "de {total} partidos", "ofOneMatch": "de 1 partido",
    },
    "pt": {
        "champion": "Campeão", "leader": "Líder", "allTeams": "Todas as equipas",
        "standings": "Classificação", "matches": "Jogos", "report": "Relatório",
        "viewReport": "Ver relatório", "noPhase": "Sem fase",
        "played": "Jogados", "playedAbbr": "J", "won": "Vitórias", "wonAbbr": "V",
        "lost": "Derrotas", "lostAbbr": "D", "sets": "Sets", "points": "Pontos",
        "ratio": "Rácio", "record": "{w} vitórias · {l} derrotas", "filters": "Filtros",
        "noFilterMatches": "Nenhum jogo corresponde a estes filtros.",
        "clearFilters": "Limpar filtros", "ofTotalMatches": "de {total} jogos", "ofOneMatch": "de 1 jogo",
    },
    "it": {
        "champion": "Campione", "leader": "Capolista", "allTeams": "Tutte le squadre",
        "standings": "Classifica", "matches": "Partite", "report": "Report",
        "viewReport": "Vedi report", "noPhase": "Senza fase",
        "played": "Giocate", "playedAbbr": "G", "won": "Vinte", "wonAbbr": "V",
        "lost": "Perse", "lostAbbr": "P", "sets": "Set", "points": "Punti",
        "ratio": "Quoziente", "record": "{w} vinte · {l} perse", "filters": "Filtri",
        "noFilterMatches": "Nessuna partita corrisponde a questi filtri.",
        "clearFilters": "Rimuovi filtri", "ofTotalMatches": "su {total} partite", "ofOneMatch": "su 1 partita",
    },
    "fr": {
        "champion": "Champion", "leader": "Leader", "allTeams": "Toutes les équipes",
        "standings": "Classement", "matches": "Matchs", "report": "Rapport",
        "viewReport": "Voir le rapport", "noPhase": "Sans phase",
        "played": "Joués", "playedAbbr": "J", "won": "Gagnés", "wonAbbr": "G",
        "lost": "Perdus", "lostAbbr": "P", "sets": "Sets", "points": "Points",
        "ratio": "Ratio", "record": "{w} gagnés · {l} perdus", "filters": "Filtres",
        "noFilterMatches": "Aucun match ne correspond à ces filtres.",
        "clearFilters": "Effacer les filtres", "ofTotalMatches": "sur {total} matchs", "ofOneMatch": "sur 1 match",
    },
    "de": {
        "champion": "Sieger", "leader": "Tabellenführer", "allTeams": "Alle Teams",
        "standings": "Tabelle", "matches": "Spiele", "report": "Bericht",
        "viewReport": "Bericht ansehen", "noPhase": "Ohne Phase",
        "played": "Gespielt", "playedAbbr": "Sp", "won": "Siege", "wonAbbr": "S",
        "lost": "Niederlagen", "lostAbbr": "N", "sets": "Sätze", "points": "Punkte",
        "ratio": "Quotient", "record": "{w} Siege · {l} Niederlagen", "filters": "Filter",
        "noFilterMatches": "Keine Spiele für diese Filter.", "clearFilters": "Filter zurücksetzen",
        "ofTotalMatches": "von {total} Spielen", "ofOneMatch": "von 1 Spiel",
    },
}


# Counted nouns as ``(singular, plural)``.
_COUNTS: dict[str, dict[str, tuple[str, str]]] = {
    "en": {"teams": ("team", "teams"), "matches": ("match", "matches"),
           "sets": ("set played", "sets played")},
    "es": {"teams": ("equipo", "equipos"), "matches": ("partido", "partidos"),
           "sets": ("set jugado", "sets jugados")},
    "pt": {"teams": ("equipa", "equipas"), "matches": ("jogo", "jogos"),
           "sets": ("set jogado", "sets jogados")},
    "it": {"teams": ("squadra", "squadre"), "matches": ("partita", "partite"),
           "sets": ("set giocato", "set giocati")},
    "fr": {"teams": ("équipe", "équipes"), "matches": ("match", "matchs"),
           "sets": ("set joué", "sets joués")},
    "de": {"teams": ("Team", "Teams"), "matches": ("Spiel", "Spiele"),
           "sets": ("gespielter Satz", "gespielte Sätze")},
}


def _noun(locale: str, key: str, n: int) -> str:
    """The counted noun for *n* (without the number)."""
    singular, plural = _COUNTS.get(locale, _COUNTS["en"])[key]
    return singular if n == 1 else plural


def _t(locale: str, key: str, **kwargs: object) -> str:
    own = _STRINGS.get(locale, _STRINGS["en"]).get(key) or _STRINGS["en"].get(key)
    if own is None:
        return _history_t(locale, key, **kwargs)
    return own.format(**kwargs) if kwargs else own


# ---------------------------------------------------------------------------
# Data
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class _Phase:
    id: int
    name: str
    is_group: bool
    decides_winner: bool


@dataclass(frozen=True)
class _Match:
    """One member match, reduced to what a card and the standings need."""

    match_id: str
    ended_at: float | None
    duration_s: float | None
    phase_id: int | None
    names: tuple[str | None, str | None]
    colors: tuple[str, str]
    logos: tuple[str | None, str | None]
    sets: tuple[int, int]
    set_scores: tuple[tuple[int, int], ...]
    winner: int | None

    def team_key(self, team: int) -> str | None:
        name = self.names[team - 1]
        return name.casefold() if name else None


def _match_from_report(report: Any, phase_id: int | None) -> _Match:
    state = report.final_state or {}
    cust = report.customization or {}
    teams = [state.get(f"team_{n}") or {} for n in (1, 2)]
    set_scores: list[tuple[int, int]] = []
    for i in range(1, _MAX_SETS + 1):
        a = _safe_int((teams[0].get("scores") or {}).get(f"set_{i}"), 0)
        b = _safe_int((teams[1].get("scores") or {}).get(f"set_{i}"), 0)
        if a or b:
            set_scores.append((a, b))
    sets = (_safe_int(teams[0].get("sets"), 0), _safe_int(teams[1].get("sets"), 0))
    winner = report.winning_team if report.winning_team in (1, 2) else None
    if winner is None and sets[0] != sets[1]:
        winner = 1 if sets[0] > sets[1] else 2

    def _name(team: int) -> str | None:
        name = _team_name(cust, team)
        return None if name == f"Team {team}" else name

    ended = report.ended_at
    return _Match(
        match_id=report.match_id,
        ended_at=float(ended) if isinstance(ended, (int, float)) else None,
        duration_s=report.duration_s,
        phase_id=phase_id,
        names=(_name(1), _name(2)),
        # Strict-hex brand colours: only ever the ring around a team mark.
        colors=(_team_color(cust, 1, True), _team_color(cust, 2, True)),
        logos=(_logo_url(cust, 1), _logo_url(cust, 2)),
        sets=sets,
        set_scores=tuple(set_scores),
        winner=winner,
    )


@dataclass
class _Row:
    """One team's line in a group-stage standings table."""

    name: str
    color: str
    logo: str | None
    played: int = 0
    won: int = 0
    lost: int = 0
    sets_for: int = 0
    sets_against: int = 0
    points_for: int = 0
    points_against: int = 0
    _seen: float = field(default=float("-inf"), repr=False)

    @property
    def ratio(self) -> float:
        return self.points_for / self.points_against if self.points_against else float(
            self.points_for,
        )


def _standings(matches: list[_Match]) -> list[_Row]:
    """Standings for one phase, from its decided matches.

    Teams are matched by name (case-insensitively) — the archive has no team
    identity beyond what the operator typed — so unnamed sides are left out.
    Order: wins, then set difference, then points ratio.
    """
    table: dict[str, _Row] = {}
    for m in matches:
        if m.winner is None:
            continue
        for team in (1, 2):
            key = m.team_key(team)
            if key is None:
                continue
            i, o = team - 1, 2 - team
            row = table.get(key)
            if row is None:
                row = table[key] = _Row(
                    name=m.names[i] or "", color=m.colors[i], logo=m.logos[i],
                )
            # Identity (spelling, colour, logo) follows the team's latest match.
            when = m.ended_at if m.ended_at is not None else float("-inf")
            if when >= row._seen:
                row._seen = when
                row.name, row.color, row.logo = m.names[i] or row.name, m.colors[i], m.logos[i]
            row.played += 1
            row.won += m.winner == team
            row.lost += m.winner != team
            row.sets_for += m.sets[i]
            row.sets_against += m.sets[o]
            row.points_for += sum(s[i] for s in m.set_scores)
            row.points_against += sum(s[o] for s in m.set_scores)
    return sorted(
        table.values(),
        key=lambda r: (-r.won, -(r.sets_for - r.sets_against), -r.ratio, r.name.casefold()),
    )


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


@dataclass(frozen=True)
class ReportContext:
    """What a match report shows when it was opened from a tournament."""

    share_token: str
    name: str
    phase: str | None
    # ``(match_id, label, phase name)`` of a few other matches, same phase first.
    others: tuple[tuple[str, str, str | None], ...]


_MAX_OTHER_MATCHES = 6


def report_context(match_id: str, token: str | None, locale: str) -> ReportContext | None:
    """Tournament context for *match_id*'s report, iff *token* covers it.

    ``None`` for a missing token or one whose tournament does not hold the
    match, so a stray ``?t=`` never renders tournament links. A non-``None``
    result is also the proof that the token grants read access.
    """
    if not token:
        return None
    with session_scope() as db:
        found = tournaments_service.share_token_member(db, token, match_id)
        if found is None:
            return None
        tournament, phase_id = found
        phases = {p.id: p.name for p in tournaments_service.list_phases(db, tournament.id)}
        # Same-phase matches first, each group newest first.
        rest = [
            _match_from_report(report, pid)
            for report, pid in tournaments_service.list_sibling_reports(
                db, tournament.id, match_id, phase_id, _MAX_OTHER_MATCHES,
            )
        ]
        share_token, name = tournament.share_token, tournament.name
    others = tuple(
        (
            m.match_id,
            f"{_team_label(locale, m.names[0], 1)} {m.sets[0]}–{m.sets[1]} "
            f"{_team_label(locale, m.names[1], 2)}",
            phases.get(m.phase_id) if m.phase_id else None,
        )
        for m in rest
    )
    return ReportContext(share_token, name, phases.get(phase_id) if phase_id else None, others)


def report_url(token: str, locale: str, match_id: str) -> str:
    return f"/match/{match_id}/report?{urlencode([('t', token), ('lang', locale)])}"


# ---------------------------------------------------------------------------
# Rendering
# ---------------------------------------------------------------------------


def _url(token: str, *, locale: str, day: str = "", phase: int | None = None,
         team: str = "") -> str:
    params: list[tuple[str, str]] = []
    if phase is not None:
        params.append(("phase", str(phase)))
    if day:
        params.append(("day", day))
    if team:
        params.append(("team", team))
    params.append(("lang", locale))
    return f"/event/{token}?{urlencode(params)}"


def _badge(name: str, color: str, logo: str | None, size: str = "") -> str:
    """A team's round mark: its logo when it has one, else its initials."""
    cls = f"badge {size}".strip()
    if logo:
        inner = f'<img src="{html.escape(logo, quote=True)}" alt="" loading="lazy" decoding="async">'
    else:
        inner = html.escape(_initials(name))
    return f'<span class="{cls}" aria-hidden="true" style="border-color:{color}">{inner}</span>'


def _team_label(locale: str, name: str | None, team: int) -> str:
    return name or f"{_history_t(locale, 'team')} {team}"


def _when_html(ended_at: float | None) -> str:
    """When a match ended, as HTML.

    Server-local time **with its zone name** — the same zone the day filter
    groups by — in a ``data-utc-ts`` span, which the page script rewrites into
    the reader's local time exactly as the match report does. On a UTC server
    the text is the report's own ``YYYY-MM-DD HH:MM UTC``.
    """
    if ended_at is None:
        return "—"
    local = datetime.fromtimestamp(ended_at).astimezone()
    text = f"{local.strftime('%Y-%m-%d %H:%M')} {local.tzname() or ''}".strip()
    return f'<span data-utc-ts="{int(ended_at)}">{html.escape(text)}</span>'


def _chips(items: list[tuple[str, str, bool]], *, first_name: str = "") -> str:
    """One filter row from ``(href, label, active)`` triples.

    *first_name* is the accessible name of the first chip, for a row whose
    "all" chip shows a label too short to stand alone when read out of
    context. It must contain the visible label.
    """
    out = []
    for i, (href, label, active) in enumerate(items):
        current = ' class="active" aria-current="true"' if active else ""
        name = (
            f' aria-label="{html.escape(first_name, quote=True)}"'
            if first_name and i == 0 else ""
        )
        out.append(
            f'<a{current} href="{html.escape(href, quote=True)}"{name}>'
            f"{html.escape(label)}</a>"
        )
    return '<div class="chips">' + "".join(out) + "</div>"


def _match_card(token: str, locale: str, m: _Match) -> str:
    def line(team: int) -> str:
        i = team - 1
        won = m.winner == team
        label = _team_label(locale, m.names[i], team)
        sets = "".join(
            f'<span{" class=\"sw\"" if s[i] > s[1 - i] else ""}>{s[i]}</span>'
            for s in m.set_scores
        )
        return (
            f'<div class="line{" won" if won else ""}">'
            f'{_badge(label, m.colors[i], m.logos[i], "sm")}'
            f'<span class="tname">{html.escape(label)}</span>'
            f'<span class="tsets">{m.sets[i]}</span>'
            f'<span class="tpts">{sets}</span></div>'
        )

    meta = _when_html(m.ended_at)
    duration = _fmt_duration(locale, m.duration_s)
    if duration != "—":
        meta += f" · {html.escape(duration)}"
    return (
        f'<a class="card match" href="{html.escape(report_url(token, locale, m.match_id), quote=True)}">'
        f'<div class="meta"><span>{meta}</span>'
        f'<span class="go">{html.escape(_t(locale, "report"))} ›</span></div>'
        f"{line(1)}{line(2)}</a>"
    )


def _standings_table(locale: str, rows: list[_Row]) -> str:
    def th(key: str, abbr: str | None = None) -> str:
        if abbr is None:
            return f'<th scope="col" class="num">{html.escape(_t(locale, key))}</th>'
        return (
            f'<th scope="col" class="num"><abbr title="{html.escape(_t(locale, key), quote=True)}">'
            f"{html.escape(_t(locale, abbr))}</abbr></th>"
        )

    body = "".join(
        "<tr>"
        f'<td class="pos">{n}</td>'
        f'<th scope="row"><span class="trow">{_badge(r.name, r.color, r.logo, "md")}'
        f"<span>{html.escape(r.name)}</span></span></th>"
        f'<td class="num">{r.played}</td><td class="num strong">{r.won}</td>'
        f'<td class="num">{r.lost}</td>'
        f'<td class="num">{r.sets_for}–{r.sets_against}</td>'
        f'<td class="num">{r.points_for}–{r.points_against}</td>'
        f'<td class="num dim">{r.ratio:.2f}</td>'
        "</tr>"
        for n, r in enumerate(rows, start=1)
    )
    return (
        '<div class="card scroll"><table class="standings"><thead><tr>'
        '<th scope="col" class="pos">#</th>'
        f'<th scope="col">{html.escape(_history_t(locale, "team"))}</th>'
        + th("played", "playedAbbr") + th("won", "wonAbbr") + th("lost", "lostAbbr")
        + th("sets") + th("points") + th("ratio")
        + f"</tr></thead><tbody>{body}</tbody></table></div>"
    )


def _winner_card(token: str, locale: str, phases: list[_Phase],
                 matches: list[_Match]) -> str:
    """The card at the top: champion, or leader of a deciding group stage."""
    decider = next((p for p in phases if p.decides_winner), None)
    if decider is None:
        return ""
    in_phase = [m for m in matches if m.phase_id == decider.id]
    if decider.is_group:
        rows = _standings(in_phase)
        if not rows:
            return ""
        top = rows[0]
        return (
            f'<div class="card hero" style="border-color:{top.color}">'
            f'<div class="hero-team">{_badge(top.name, top.color, top.logo, "lg")}'
            '<div><div class="hero-tag">'
            f'{html.escape(_t(locale, "leader"))}</div>'
            f'<div class="hero-name">{html.escape(top.name)}</div></div></div>'
            f'<div class="hero-info"><div class="dim">{html.escape(decider.name)}</div>'
            f'<div>{html.escape(_t(locale, "record", w=top.won, l=top.lost))}</div>'
            f'<div class="dim">{html.escape(_t(locale, "sets"))} {top.sets_for}–{top.sets_against}'
            f' · {html.escape(_t(locale, "points"))} {top.points_for}–{top.points_against}</div>'
            "</div></div>"
        )
    decided = [m for m in in_phase if m.winner is not None]
    if not decided:
        return ""
    final = max(decided, key=lambda m: m.ended_at if m.ended_at is not None else float("-inf"))
    assert final.winner is not None
    w, lo = final.winner - 1, 2 - final.winner
    winner = _team_label(locale, final.names[w], final.winner)
    loser = _team_label(locale, final.names[lo], lo + 1)
    color = final.colors[w]
    scores = " · ".join(f"{s[w]}–{s[lo]}" for s in final.set_scores)
    meta = f"{html.escape(decider.name)} · {_when_html(final.ended_at)}"
    duration = _fmt_duration(locale, final.duration_s)
    if duration != "—":
        meta += f" · {html.escape(duration)}"
    return (
        f'<a class="card hero" style="border-color:{color}" '
        f'href="{html.escape(report_url(token, locale, final.match_id), quote=True)}">'
        f'<div class="hero-team">{_badge(winner, color, final.logos[w], "lg")}'
        '<div><div class="hero-tag">'
        f'{html.escape(_t(locale, "champion"))}</div>'
        f'<div class="hero-name">{html.escape(winner)}</div></div></div>'
        f'<div class="hero-info"><div class="dim">{meta}</div>'
        f"<div><strong>{html.escape(winner)} {final.sets[w]}</strong>"
        f'<span class="dim"> – {final.sets[lo]} {html.escape(loser)}</span></div>'
        f'<div class="dim">{html.escape(scores)}</div></div>'
        f'<span class="go">{html.escape(_t(locale, "viewReport"))} ›</span></a>'
    )


_CSS = """\
:root { color-scheme: light dark; --bg:#f5f6f8; --fg:#161a22; --muted:#5b6474; --line:#d5dae3;
  --surface:#ffffff; --surface2:#eceff4; --link:#1d4ed8; }
@media (prefers-color-scheme: dark) { :root { --bg:#0d1016; --fg:#eef1f6; --muted:#a3adc2; --line:#2a3142;
  --surface:#151a23; --surface2:#1c2230; --link:#a8c8ff; } }
* { box-sizing: border-box; }
body { margin:0; padding:20px 16px 48px; background:var(--bg); color:var(--fg);
  font:15px/1.5 system-ui,-apple-system,'Segoe UI',Roboto,sans-serif; }
main { max-width:1040px; margin:0 auto; display:flex; flex-direction:column; gap:28px; }
a { color:var(--link); } a:hover { color:var(--fg); }
.dim { color:var(--muted); } .strong { font-weight:700; }
h1 { margin:0 0 8px; font-size:clamp(34px,7vw,64px); line-height:1; font-weight:800; letter-spacing:-.01em; }
.stats { display:flex; flex-wrap:wrap; gap:4px 20px; color:var(--muted); }
.stats b { color:var(--fg); font-weight:600; }
h2 { margin:0; font-size:13px; font-weight:600; letter-spacing:.08em; text-transform:uppercase; color:var(--muted); }
h3 { margin:0; font-size:15px; font-weight:600; }
section { display:flex; flex-direction:column; gap:12px; }
.phase-head { display:flex; flex-wrap:wrap; align-items:baseline; gap:6px 12px; }
.phase-head span { font-size:13px; color:var(--muted); }
.card { background:var(--surface); border:1px solid var(--line); border-radius:14px; }
.scroll { overflow-x:auto; }
.grid { display:grid; grid-template-columns:repeat(auto-fill,minmax(min(100%,300px),1fr)); gap:12px; }
.badge { flex:0 0 auto; display:inline-flex; align-items:center; justify-content:center; overflow:hidden;
  width:28px; height:28px; border-radius:50%; border:2px solid; box-shadow:0 0 0 1px var(--line); background:var(--surface2); color:var(--fg);
  font-size:11px; font-weight:800; letter-spacing:.02em; }
.badge.md { width:32px; height:32px; font-size:12px; }
.badge.lg { width:72px; height:72px; font-size:28px; }
.badge img { width:100%; height:100%; object-fit:contain; }
.hero { display:flex; flex-wrap:wrap; align-items:center; gap:16px 28px; padding:20px; color:var(--fg); text-decoration:none; }
.hero-team { flex:1 1 260px; display:flex; align-items:center; gap:16px; min-width:0; }
.hero-tag { color:var(--muted); font-size:12px; font-weight:700; letter-spacing:.08em; text-transform:uppercase; }
.hero-name { font-size:clamp(26px,5vw,38px); font-weight:800; line-height:1.1; overflow-wrap:anywhere; }
.hero-info { flex:1 1 280px; display:flex; flex-direction:column; gap:4px; min-width:0; }
.hero-info strong { font-weight:700; }
.go { flex:0 0 auto; font-weight:600; color:var(--link); }
.filters { display:flex; flex-wrap:wrap; align-items:center; justify-content:space-between; gap:12px; }
.filters .rows { display:flex; flex-direction:column; gap:8px; }
.chips { display:flex; flex-wrap:wrap; gap:8px; }
.chips a { display:inline-flex; align-items:center; min-height:44px; padding:0 16px; border:1px solid var(--line);
  border-radius:999px; color:var(--fg); text-decoration:none; font-size:14px; }
.chips a:hover { background:var(--surface2); }
.chips a.active { background:var(--fg); border-color:var(--fg); color:var(--bg); font-weight:600; }
.dayf { position:relative; align-self:flex-start; }
.dayf summary { display:inline-flex; align-items:center; gap:6px; min-height:44px; padding:0 16px; border:1px solid var(--line);
  border-radius:999px; font-size:14px; cursor:pointer; list-style:none; }
.dayf summary::-webkit-details-marker { display:none; }
.dayf summary::after { content:"▾"; color:var(--muted); }
.dayf summary:hover { background:var(--surface2); }
.dayf summary.active { background:var(--fg); border-color:var(--fg); color:var(--bg); font-weight:600; }
.dayf summary.active .dim, .dayf summary.active::after { color:inherit; }
.cal { position:absolute; z-index:5; top:calc(100% + 6px); left:0; width:min(300px,calc(100vw - 32px)); max-height:70vh; overflow-y:auto;
  padding:14px; display:flex; flex-direction:column; gap:6px; box-shadow:0 12px 32px rgba(0,0,0,.25); }
.cal-month { font-weight:600; text-transform:capitalize; }
.cal-month:not(:first-child) { margin-top:10px; }
.cal-grid { display:grid; grid-template-columns:repeat(7,1fr); gap:4px; }
.cal-week span { text-align:center; color:var(--muted); font-size:11px; }
.cal-cell { display:flex; align-items:center; justify-content:center; aspect-ratio:1; border-radius:8px;
  font-size:14px; color:var(--muted); opacity:.55; }
.cal-cell.blank { visibility:hidden; }
.cal-cell.has { opacity:1; color:var(--fg); font-weight:700; text-decoration:none; border:1px solid var(--link); background:var(--surface2); }
.cal-cell.has:hover { background:var(--line); }
.cal-cell.sel, .cal-cell.sel:hover { background:var(--fg); border-color:var(--fg); color:var(--bg); }
.cal-all { align-self:flex-start; margin-top:8px; font-size:14px; }
.teamf { display:inline-flex; align-items:center; gap:8px; font-size:14px; color:var(--muted); }
.teamf select, .teamf button { min-height:44px; padding:0 12px; border:1px solid var(--line); border-radius:10px;
  background:var(--surface); color:var(--fg); font:inherit; }
.teamf button { cursor:pointer; font-weight:600; }
.teamf button:hover { background:var(--surface2); }
.match { display:flex; flex-direction:column; gap:8px; padding:14px 16px; color:var(--fg); text-decoration:none; }
.match:hover, a.hero:hover { background:var(--surface2); color:var(--fg); }
.meta { display:flex; justify-content:space-between; gap:12px; font-size:13px; color:var(--muted); }
.line { display:flex; align-items:center; gap:10px; color:var(--muted); }
.line.won { color:var(--fg); }
.line.won .tname { font-weight:700; }
.tname { flex:1 1 auto; min-width:0; overflow-wrap:anywhere; }
.tsets { min-width:20px; text-align:right; font-size:22px; font-weight:800; line-height:1; }
.tpts { display:flex; gap:2px; padding-left:10px; border-left:1px solid var(--line); font-size:14px; font-variant-numeric:tabular-nums; }
.tpts span { min-width:26px; text-align:right; color:var(--muted); }
.tpts span.sw { color:var(--fg); font-weight:600; }
.standings { width:100%; min-width:600px; border-collapse:separate; border-spacing:0; }
.standings th, .standings td { padding:12px 10px; border-bottom:1px solid var(--line); text-align:left; }
.standings tbody tr:last-child th, .standings tbody tr:last-child td { border-bottom:0; }
.standings thead th { font-size:12px; font-weight:500; color:var(--muted); }
.standings abbr { text-decoration:none; }
.standings .num { text-align:right; font-variant-numeric:tabular-nums; }
.standings .pos { text-align:center; color:var(--muted); width:6%; }
.standings tbody th { font-weight:600; }
.trow { display:flex; align-items:center; gap:10px; }
.empty { margin:0; color:var(--muted); }
"""


def _team_names(matches: list[_Match]) -> dict[str, str]:
    """Case-folded key -> display name for every named team (latest spelling)."""
    names: dict[str, str] = {}
    for m in matches:  # newest first, so the first spelling seen is the latest
        for team in (1, 2):
            key = m.team_key(team)
            if key is not None:
                names.setdefault(key, m.names[team - 1] or "")
    return names


def _day_html(day: str) -> str:
    """A ``YYYY-MM-DD`` day as HTML: the page script writes it in the
    reader's own date format, as it does the match times; without
    JavaScript the ISO date stands."""
    return f'<span data-day="{html.escape(day, quote=True)}">{html.escape(day)}</span>'


def _header(locale: str, name: str, shown: list[_Match], total: int, *,
            filtered: bool) -> str:
    """Title and the event in numbers: its days, teams, matches and sets.

    The numbers describe the matches on screen, so a filter changes them
    too; while one is on, the match count says out of how many ("3 of 9
    matches") so the smaller numbers never pass for the whole event.
    """
    esc = html.escape
    days = sorted({d for m in shown if (d := _day_key(m.ended_at))})
    stats = []
    if days:
        stats.append(
            _day_html(days[0]) if days[0] == days[-1]
            else f"{_day_html(days[0])} – {_day_html(days[-1])}"
        )
    team_count = len(_team_names(shown))
    stats.append(f"<b>{team_count}</b> {esc(_noun(locale, 'teams', team_count))}")
    if filtered:
        stats.append(
            f"<b>{len(shown)}</b> "
            + esc(_t(locale, "ofOneMatch") if total == 1
                  else _t(locale, "ofTotalMatches", total=total))
        )
    else:
        stats.append(f"<b>{total}</b> {esc(_noun(locale, 'matches', total))}")
    sets = sum(len(m.set_scores) for m in shown)
    stats.append(f"<b>{sets}</b> {esc(_noun(locale, 'sets', sets))}")
    return (
        f"<header><h1>{esc(name)}</h1>"
        f'<div class="stats">{"".join(f"<span>{s}</span>" for s in stats)}</div></header>'
    )


def _day_picker(token: str, locale: str, days: list[str], have: set[str], *,
                active_phase: int | None, active_day: str, active_team: str) -> str:
    """The day filter: a button that opens a calendar of the months the
    tournament was played in (*days*). Only the days in *have* — those with a
    match under the other active filters — are links; the rest are dimmed. A
    ``<details>`` element, so it works without JavaScript."""
    esc = html.escape
    months = _MONTHS.get(locale, _MONTHS["en"])

    def href(day: str) -> str:
        return _url(token, locale=locale, day=day, phase=active_phase, team=active_team)

    week = _week_row(locale)
    blocks = [
        f'<div class="cal-month">{esc(months[month - 1])} {year}</div>{week}'
        + _month_grid(year, month, have, active_day, href)
        for year, month in sorted({(int(d[:4]), int(d[5:7])) for d in days})
    ]
    reset = (
        f'<a class="cal-all" href="{esc(href(""), quote=True)}">{esc(_t(locale, "allDays"))}</a>'
        if active_day else ""
    )
    label = _day_html(active_day) if active_day else esc(_t(locale, "allDays"))
    return (
        f'<details class="dayf"><summary{" class=\"active\"" if active_day else ""}>'
        f'<span class="dim">{esc(_t(locale, "day"))}</span> {label}</summary>'
        f'<div class="cal card">{"".join(blocks)}{reset}</div></details>'
    )


def _filters(token: str, locale: str, phases: list[_Phase], days: list[str],
             filter_days: set[str], team_names: dict[str, str], *, active_phase: int | None,
             active_day: str, active_team: str) -> str:
    esc = html.escape
    rows = []
    if phases:
        phase_options: list[tuple[int | None, str]] = [
            (None, _t(locale, "all")), *((p.id, p.name) for p in phases),
        ]
        # The phase names beside it say what "All" covers; a screen reader
        # still gets the full "All phases".
        rows.append(_chips([
            (_url(token, locale=locale, day=active_day, phase=value, team=active_team),
             label, value == active_phase)
            for value, label in phase_options
        ], first_name=_t(locale, "allPhases")))
    if len(days) >= 2:
        rows.append(_day_picker(
            token, locale, days, filter_days,
            active_phase=active_phase, active_day=active_day, active_team=active_team,
        ))
    team_filter = ""
    if len(team_names) >= 2:
        # A plain GET form with its own submit button — a select that reloaded
        # the page on change would navigate away under a keyboard user
        # arrowing through it. The other active filters ride along.
        hidden = "".join(
            f'<input type="hidden" name="{k}" value="{esc(v, quote=True)}">'
            for k, v in (
                ("phase", str(active_phase) if active_phase is not None else ""),
                ("day", active_day), ("lang", locale),
            ) if v
        )
        options = f'<option value="">{esc(_t(locale, "allTeams"))}</option>' + "".join(
            f'<option value="{esc(key, quote=True)}"{" selected" if key == active_team else ""}>'
            f"{esc(label)}</option>"
            for key, label in sorted(team_names.items(), key=lambda kv: kv[1].casefold())
        )
        team_filter = (
            f'<form class="teamf" method="get" action="/event/{esc(token, quote=True)}">'
            f'{hidden}<label for="team">{esc(_history_t(locale, "team"))}</label>'
            f'<select id="team" name="team">{options}</select>'
            f'<button type="submit">{esc(_t(locale, "filter"))}</button>'
            "</form>"
        )
    if not rows and not team_filter:
        return ""
    return (
        f'<nav class="filters" aria-label="{esc(_t(locale, "filters"), quote=True)}">'
        + (f'<div class="rows">{"".join(rows)}</div>' if rows else "")
        + f"{team_filter}</nav>"
    )


def _phase_section(token: str, locale: str, phase: _Phase | None, items: list[_Match],
                   matches: list[_Match], *, selected: bool) -> str:
    """One phase: its standings (group stages) and its visible match cards."""
    esc = html.escape
    standings = ""
    if phase is not None and phase.is_group:
        # Standings always cover the whole phase, whatever is filtered.
        table = _standings([m for m in matches if m.phase_id == phase.id])
        if table:
            standings = f"<h3>{esc(_t(locale, 'standings'))}</h3>" + _standings_table(locale, table)
    # A phase with no visible match is skipped — unless it is the one the
    # reader picked and it still has standings to show.
    if not items and not (standings and selected):
        return ""
    body = standings
    if items:
        if standings:
            body += f"<h3>{esc(_t(locale, 'matches'))}</h3>"
        body += _grid(token, locale, items)
    title = phase.name if phase is not None else _t(locale, "noPhase")
    return (
        f'<section><div class="phase-head"><h2>{esc(title)}</h2>'
        f"<span>{len(items)} {esc(_noun(locale, 'matches', len(items)))}</span></div>{body}</section>"
    )


def _grid(token: str, locale: str, items: list[_Match]) -> str:
    return '<div class="grid">' + "".join(_match_card(token, locale, m) for m in items) + "</div>"


def _sections(token: str, locale: str, phases: list[_Phase], matches: list[_Match],
              visible: list[_Match], active_phase: int | None, *, filtered: bool) -> str:
    if not phases:
        out = [f"<section>{_grid(token, locale, visible)}</section>"] if visible else []
    else:
        # Latest phase first: a reader usually wants the final before the pools.
        out = [
            _phase_section(
                token, locale, p, [m for m in visible if m.phase_id == p.id], matches,
                selected=active_phase == p.id,
            )
            for p in reversed(phases)
        ]
        out.append(_phase_section(
            token, locale, None, [m for m in visible if m.phase_id is None], matches,
            selected=False,
        ))
    rendered = "".join(out)
    if rendered:
        return rendered
    if matches and filtered:
        # The filters left nothing: say so and offer the way back, rather
        # than claiming the event has no matches.
        return (
            f'<p class="empty">{html.escape(_t(locale, "noFilterMatches"))} '
            f'<a href="{html.escape(_url(token, locale=locale), quote=True)}">'
            f'{html.escape(_t(locale, "clearFilters"))}</a></p>'
        )
    return f'<p class="empty">{html.escape(_t(locale, "empty"))}</p>'


# Rewrites the times into the reader's local zone (as the report does), and
# closes the day calendar on a click outside it or on Escape — handing focus
# back to its button when it was inside. Without JavaScript the zone-labelled
# times stand and the button still opens and closes the calendar.
_SCRIPT = (
    "<script>(function(){" + LOCAL_TIME_JS
    # Days (the header's dates, the chosen day) in the same date format as
    # the match times above. Built from the parts, not parsed: "2026-12-13"
    # alone would be read as UTC midnight and could show the day before.
    + "document.querySelectorAll('[data-day]').forEach(function(el){"
    "var p=el.getAttribute('data-day').split('-').map(Number);"
    "if(p.length!==3||p.some(isNaN))return;"
    "el.textContent=new Date(p[0],p[1]-1,p[2]).toLocaleDateString(undefined,"
    "{year:'numeric',month:'2-digit',day:'2-digit'});});"
    + "var d=document.querySelector('details.dayf');if(!d)return;"
    "document.addEventListener('click',function(e){if(d.open&&!d.contains(e.target))d.open=false;});"
    "document.addEventListener('keydown',function(e){if(e.key!=='Escape'||!d.open)return;"
    "var f=d.contains(document.activeElement);d.open=false;"
    "if(f)d.querySelector('summary').focus();});"
    "})();</script>"
)


def _render(token: str, locale: str, name: str, phases: list[_Phase],
            matches: list[_Match], *, active_phase: int | None, active_day: str,
            active_team: str) -> str:
    esc = html.escape
    days = sorted({d for m in matches if (d := _day_key(m.ended_at))})
    team_names = _team_names(matches)
    if active_team not in team_names:
        active_team = ""
    # A day the event has no match on (an old link, a match removed since) is
    # no filter at all — and neither is the only day there is, which has no
    # calendar to clear it from.
    if active_day not in days or len(days) < 2:
        active_day = ""
    in_scope = [
        m for m in matches
        if (active_phase is None or m.phase_id == active_phase)
        and (not active_team or active_team in (m.team_key(1), m.team_key(2)))
    ]
    # The calendar offers the days that have a match under the other filters.
    filter_days = {d for m in in_scope if (d := _day_key(m.ended_at))}
    visible = [m for m in in_scope if not active_day or _day_key(m.ended_at) == active_day]
    filtered = active_phase is not None or bool(active_day) or bool(active_team)
    return (
        f'<!DOCTYPE html>\n<html lang="{esc(locale)}"><head>\n'
        '<meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">\n'
        '<meta name="robots" content="noindex"><meta name="referrer" content="no-referrer">\n'
        f"<title>{esc(name)}</title>\n<style>\n{_CSS}</style></head>\n"
        f"<body><main>{_header(locale, name, visible, len(matches), filtered=filtered)}"
        f"{_winner_card(token, locale, phases, matches)}"
        + _filters(
            token, locale, phases, days, filter_days, team_names,
            active_phase=active_phase, active_day=active_day, active_team=active_team,
        )
        + _sections(token, locale, phases, matches, visible, active_phase, filtered=filtered)
        + "</main>" + _SCRIPT + "</body></html>"
    )


@tournament_router.get(
    "/event/{share_token}",
    response_class=HTMLResponse,
    summary="Public tournament page (share-token capability)",
)
def tournament_page(
    share_token: str,
    day: str = Query(default=""),
    phase: str = Query(default=""),
    team: str = Query(default=""),
    lang: str | None = Query(default=None),
    accept_language: str | None = Header(default=None),
) -> HTMLResponse:
    locale = pick_locale(lang, accept_language)
    # An over-long team is no team anyone could have picked: no filter, not an error.
    team = team.strip().casefold() if len(team) <= MAX_TEAM_FILTER else ""
    with session_scope() as db:
        tournament = tournaments_service.get_by_share_token(db, share_token)
        if tournament is None:
            raise HTTPException(status_code=404, detail="Not found.")
        phases = [
            _Phase(p.id, p.name, bool(p.is_group), bool(p.decides_winner))
            for p in tournaments_service.list_phases(db, tournament.id)
        ]
        matches = [
            _match_from_report(report, phase_id)
            for report, phase_id in tournaments_service.list_member_reports(db, tournament.id)
        ]
        rendered = _render(
            tournament.share_token, locale, tournament.name, phases, matches,
            active_phase=_parse_phase(phase, {p.id for p in phases}),
            active_day=_valid_day(day),
            active_team=team,
        )
    return HTMLResponse(rendered, headers=SHARE_HEADERS)
