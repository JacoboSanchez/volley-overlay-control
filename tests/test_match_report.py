"""Tests for the print-friendly match report at /match/{match_id}/report."""
import re
import time

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.api import action_log, match_archive
from app.match_report import match_report_router
from app.overlay_key import is_valid_skey, make_skey
from tests.helpers.audit import write_audit_records

pytestmark = pytest.mark.usefixtures("clean_sessions")

# These legacy print-report tests predate the per-user storage keys and seed
# matches by bare oid. Match reports are DB-backed and keyed by a real user
# now, so a single autouse fixture transparently maps every bare oid to a
# fixed "reporter" user's storage key (archival, listing, deletion, and the
# audit-log writes), keeping the tests focused on report rendering / access.
_REPORTER_UID = 0


def _sk(oid):
    """Map a bare oid to the reporter user's storage key (skey pass-through)."""
    if oid is None or is_valid_skey(oid):
        return oid
    return make_skey(_REPORTER_UID, oid)


@pytest.fixture(autouse=True)
def _reporter_user(db_session, monkeypatch):
    from app.auth import service

    global _REPORTER_UID
    user = service.create_user(db_session, username="reporter", password="password123")
    db_session.commit()
    _REPORTER_UID = user.id

    real_archive = match_archive.archive_match
    real_list = match_archive.list_matches
    real_delete_for = match_archive.delete_for_oid
    real_append = action_log.append
    monkeypatch.setattr(match_archive, "archive_match", lambda oid, **kw: real_archive(_sk(oid), **kw))
    monkeypatch.setattr(match_archive, "list_matches", lambda oid=None: real_list(_sk(oid)))
    monkeypatch.setattr(match_archive, "delete_for_oid", lambda oid: real_delete_for(_sk(oid)))
    monkeypatch.setattr(action_log, "append", lambda oid, *a, **k: real_append(_sk(oid), *a, **k))


def _chart_vars(body: str, team: int) -> tuple[str, str]:
    """``(light, dark)`` values of the page's ``--t{team}-chart`` variable.

    Team chart colours never appear as inline SVG attributes: the
    sections carry ``t1`` / ``t2`` classes that the stylesheet paints
    from these custom properties — the ``:root`` value (light scheme,
    also what gets printed) and its override inside the
    ``prefers-color-scheme: dark`` block.
    """
    dark_block_at = body.index("@media screen and (prefers-color-scheme: dark)")
    matches = list(re.finditer(
        rf"--t{team}-chart:\s*(#[0-9a-fA-F]{{3,6}});", body,
    ))
    assert len(matches) == 2, [m.group(0) for m in matches]
    light, dark = matches
    assert light.start() < dark_block_at < dark.start()
    return light.group(1), dark.group(1)


def _css_rule(body: str, selector: str) -> str:
    """Declarations of the first stylesheet rule whose selector is *selector*."""
    match = re.search(
        r"(?:^|[};])\s*" + re.escape(selector) + r"\s*\{([^}]*)\}", body, flags=re.M,
    )
    assert match is not None, f"no CSS rule for {selector!r}"
    return match.group(1)


def _set_cards(body: str) -> list[str]:
    """The "Set-by-set" cards, one ``<article>`` fragment per played set."""
    return re.findall(
        r'<article class="card pad set-card">.*?</article>', body, flags=re.S,
    )


def _h2h_rows(fragment: str) -> dict[str, tuple[str, str]]:
    """Head-to-head rows as ``{stat label: (team 1 text, team 2 text)}``."""
    rows: dict[str, tuple[str, str]] = {}
    for row in re.findall(
        r'<tr>(<td class="h2h-val t1.*?)</tr>', fragment, flags=re.S,
    ):
        label = re.search(r'<th scope="row">([^<]*)</th>', row)
        assert label is not None, row
        values = re.findall(
            r'<td class="h2h-val (t[12])[^"]*"><span class="num">([^<]*)</span>',
            row,
        )
        assert [cls for cls, _ in values] == ["t1", "t2"], row
        rows[label.group(1)] = (values[0][1], values[1][1])
    return rows


def _pt_team_blocks(fragment: str) -> dict[str, str]:
    """"How the points were won" blocks as ``{team name: block markup}``."""
    blocks: dict[str, str] = {}
    for block in fragment.split('<div class="pt-team">')[1:]:
        name = re.match(r'<h3><span class="dot t[12]"></span>(.*?) <span', block)
        assert name is not None, block
        blocks[name.group(1)] = block
    return blocks


def _report_data(
    audit: list[dict], *, locale: str = "en",
    names: tuple[str, str] = ("Alpha", "Beta"),
    initial_serve: int | None = None,
):
    """Section-renderer input for *audit*, built the way the route does.

    The route reads the final per-set scores from the archived state;
    these fixtures have none, so each set's last running score stands in.
    """
    from app.match_report.sections import ReportData, set_flows
    from app.match_report.stats import _compute_stats

    flows = set_flows(audit)
    set_scores = tuple(flows[n].pairs[-1] for n in sorted(flows))
    return ReportData(
        locale=locale,
        names=names,
        sets_won=(
            sum(1 for a, b in set_scores if a > b),
            sum(1 for a, b in set_scores if b > a),
        ),
        set_scores=set_scores,
        flows=flows,
        stats=_compute_stats(audit, initial_serve=initial_serve),
    )


def _highlights_block(body: str) -> str:
    """The "Key moments" grid: ``<div class="highlights">`` … its ``</div>``."""
    start = body.index('<div class="highlights">')
    depth, cursor = 1, start + len('<div class="highlights">')
    while depth and cursor < len(body):
        no = body.find('<div', cursor)
        nc = body.find('</div>', cursor)
        if nc == -1:
            break
        if no != -1 and no < nc:
            depth += 1
            cursor = no + 4
        else:
            depth -= 1
            cursor = nc + 6
    return body[start:cursor]


def _highlight_card(body: str, label: str) -> str:
    """Return the single ``<div class="highlight">`` that owns ``label``."""
    block = _highlights_block(body)
    marker = f'<div class="label">{label}</div>'
    label_at = block.index(marker)
    # Walk backwards to find the enclosing ``<div class="highlight">``.
    card_start = block.rfind('<div class="highlight">', 0, label_at)
    cursor = card_start + len('<div class="highlight">')
    depth = 1
    while depth and cursor < len(block):
        no = block.find('<div', cursor)
        nc = block.find('</div>', cursor)
        if nc == -1:
            break
        if no != -1 and no < nc:
            depth += 1
            cursor = no + 4
        else:
            depth -= 1
            cursor = nc + 6
    return block[card_start:cursor]


def _seed_realistic_audit(oid: str, base_ts: float) -> None:
    """Write a deterministic audit JSONL covering streak, comeback,
    running-score and undo paths. Bypasses ``action_log.append`` so the
    timestamps we care about don't depend on wallclock.
    """


    records: list[dict] = []

    def _add(action: str, params: dict, result: dict, offset: float) -> None:
        # Mirror the live engine: every audit result snapshots the
        # post-action serve, and in volleyball the serve follows the
        # rally winner. This feeds the serve/receive breakdown the
        # same way real logs do.
        if action == "add_point" and params.get("team") in (1, 2):
            result.setdefault("serve", "A" if params["team"] == 1 else "B")
        records.append({
            "ts": base_ts + offset,
            "action": action,
            "params": params,
            "result": result,
        })

    # Set 1: team 1 takes a 5-0 streak (longest streak), team 2 catches up.
    for i in range(5):
        _add("add_point", {"team": 1, "undo": False},
             {"current_set": 1, "team_1": {"score": i + 1},
              "team_2": {"score": 0}}, offset=i * 30)
    _add("add_point", {"team": 2, "undo": False},
         {"current_set": 1, "team_1": {"score": 5},
          "team_2": {"score": 1}}, offset=180)
    _add("add_point", {"team": 2, "undo": False},
         {"current_set": 1, "team_1": {"score": 5},
          "team_2": {"score": 2}}, offset=210)
    # An undo pair: team 2 scores then retracts. The retraction must
    # mark the prior record as ``_was_undone`` in the collapsed timeline.
    _add("add_point", {"team": 2, "undo": False},
         {"current_set": 1, "team_1": {"score": 5},
          "team_2": {"score": 3}}, offset=240)
    _add("add_point", {"team": 2, "undo": True},
         {"current_set": 1, "team_1": {"score": 5},
          "team_2": {"score": 2}}, offset=260)

    # Set 2: 6-0 deficit then full comeback (biggest comeback = 6 points).
    for i in range(6):
        _add("add_point", {"team": 1, "undo": False},
             {"current_set": 2, "team_1": {"score": i + 1},
              "team_2": {"score": 0}}, offset=600 + i * 30)
    _add("add_point", {"team": 2, "undo": False},
         {"current_set": 2, "team_1": {"score": 6},
          "team_2": {"score": 1}}, offset=900)
    _add("add_point", {"team": 2, "undo": False},
         {"current_set": 2, "team_1": {"score": 22},
          "team_2": {"score": 25}}, offset=1500)

    write_audit_records(_sk(oid), records)


@pytest.fixture
def rich_match():
    """A match snapshot with a realistic audit log — exercises the
    running-score, comeback, streak, undo and chart paths in one go.
    """
    base_ts = time.time() - 3600
    _seed_realistic_audit("rich-1", base_ts)
    match_id = match_archive.archive_match(
        oid="rich-1",
        final_state={
            "current_set": 2,
            "team_1": {"sets": 0, "timeouts": 0,
                       "scores": {"set_1": 25, "set_2": 22}},
            "team_2": {"sets": 2, "timeouts": 1,
                       "scores": {"set_1": 23, "set_2": 25}},
        },
        customization={
            "Team 1 Name": "Alpha",
            "Team 2 Name": "Bravo",
            "Team 1 Logo": "https://example.com/alpha.png",
            "Color 1": "#0047AB",
            "Color 2": "#E21836",
            "Text Color 1": "#FFFFFF",
            "Text Color 2": "#FFFFFF",
        },
        started_at=base_ts,
        winning_team=2,
        points_limit=25,
        points_limit_last_set=15,
        sets_limit=3,
    )
    assert match_id is not None
    return match_id


@pytest.fixture
def client(monkeypatch):
    """Default client: report endpoint open via MATCH_REPORT_PUBLIC.

    Tests that exercise the auth gate use ``gated_client`` instead.
    """
    monkeypatch.setenv("MATCH_REPORT_PUBLIC", "true")
    monkeypatch.delenv("OVERLAY_MANAGER_PASSWORD", raising=False)
    app = FastAPI()
    app.include_router(match_report_router)
    return TestClient(app)


@pytest.fixture
def archived_match():
    """Seed a fully-populated archive snapshot and return its match_id."""
    action_log.append("rep-1", "add_point", {"team": 1, "undo": False},
                      {"team_1": {"score": 1}})
    action_log.append("rep-1", "add_point", {"team": 2, "undo": False},
                      {"team_2": {"score": 1}})
    match_id = match_archive.archive_match(
        oid="rep-1",
        final_state={
            "current_set": 4,
            "team_1": {
                "sets": 3,
                "timeouts": 2,
                "scores": {"set_1": 25, "set_2": 18, "set_3": 25,
                           "set_4": 25, "set_5": 0},
            },
            "team_2": {
                "sets": 1,
                "timeouts": 1,
                "scores": {"set_1": 18, "set_2": 25, "set_3": 22,
                           "set_4": 21, "set_5": 0},
            },
        },
        customization={
            "Team 1 Name": "Thunder Wolves",
            "Team 2 Name": "Solar Hawks",
            "Color 1": "#0047AB",
            "Color 2": "#FFD700",
            "Text Color 1": "#FFFFFF",
            "Text Color 2": "#000000",
        },
        started_at=time.time() - 5400,
        winning_team=1,
        points_limit=25,
        points_limit_last_set=15,
        sets_limit=5,
    )
    assert match_id is not None
    return match_id


class TestMatchReportTemplateStructure:
    """Structural guardrails for the ``str.format``-based templates.

    The report module renders HTML by ``str.format``-ing the
    ``_REPORT_TEMPLATE`` string template.
    A stray single ``{`` or ``}`` in a CSS / JS block would parse
    fine when the file loads but raise ``KeyError`` (or ``IndexError``)
    the next time the report is rendered — a runtime regression
    that's invisible to type checkers and easy to introduce when
    adding new style rules. ``string.Formatter().parse()`` does the
    bracket-matching pass without needing actual values, so we run
    it once per template here as a fast structural smoke test.
    """

    @pytest.mark.parametrize("name", ["_REPORT_TEMPLATE"])
    def test_template_has_balanced_braces(self, name):
        import string

        import app.match_report as mr
        tpl = getattr(mr, name)
        # Forces the formatter to scan every brace — a literal single
        # ``{`` (without a matching ``}`` or its escaped ``{{`` form)
        # raises ``ValueError`` here, surfacing the bug in CI instead
        # of in a 500 response from /match/{id}/report.
        list(string.Formatter().parse(tpl))


class TestMatchReport:
    def test_404_for_unknown_match(self, client):
        response = client.get("/match/match_zzzz_invalid/report")
        assert response.status_code == 404

    def test_404_for_path_traversal(self, client):
        response = client.get("/match/..%2F..%2Fetc%2Fpasswd/report")
        assert response.status_code in (404, 422)

    def test_renders_html(self, client, archived_match):
        response = client.get(f"/match/{archived_match}/report")
        assert response.status_code == 200
        assert "text/html" in response.headers["content-type"]

    def test_renders_team_names(self, client, archived_match):
        response = client.get(f"/match/{archived_match}/report")
        assert "Thunder Wolves" in response.text
        assert "Solar Hawks" in response.text

    def test_renders_team_names_from_legacy_text_name_alias(self, client):
        """Customization that uses the legacy ``Team {n} Text Name``
        alias (``Customization.A_TEAM`` / ``B_TEAM``) instead of the
        canonical ``Team {n} Name`` should still surface the names
        in the report. Regression: UNO-backed sessions round-trip
        the legacy form via the overlays.uno cloud customization
        API, and an earlier version of ``_team_name`` only checked
        the canonical key — so UNO match reports rendered the
        literal ``Team 1`` / ``Team 2`` fallback strings.
        """
        action_log.append(
            "legacy-1", "add_point", {"team": 1, "undo": False},
            {"team_1": {"score": 1}},
        )
        match_id = match_archive.archive_match(
            oid="legacy-1",
            final_state={
                "current_set": 1,
                "team_1": {"sets": 0, "timeouts": 0,
                           "scores": {"set_1": 1}},
                "team_2": {"sets": 0, "timeouts": 0,
                           "scores": {"set_1": 0}},
            },
            customization={
                # Legacy alias only — no canonical key.
                "Team 1 Text Name": "Aurora",
                "Team 2 Text Name": "Boreal",
            },
            started_at=time.time() - 60,
            sets_limit=3,
        )
        assert match_id is not None
        response = client.get(f"/match/{match_id}/report")
        assert response.status_code == 200
        assert "Aurora" in response.text
        assert "Boreal" in response.text
        # Sanity: the literal fallback strings should NOT appear.
        assert ">Team 1<" not in response.text
        assert ">Team 2<" not in response.text

    def test_lang_query_overrides_accept_language(self, client, archived_match):
        """An explicit ``?lang=`` should win over the browser's
        ``Accept-Language`` header so an operator who shares the
        report from a Spanish-set control UI doesn't get an
        English render at the receiving end (browser default).
        """
        # Browser advertises French; operator's link forces ``es``.
        response = client.get(
            f"/match/{archived_match}/report?lang=es",
            headers={"Accept-Language": "fr"},
        )
        assert response.status_code == 200
        # The ``matchFacts`` heading is rendered for every match (the
        # "Set a set" cards need a point-by-point log this fixture
        # lacks), so its Spanish form is a cheap locale fingerprint.
        assert "Datos del partido" in response.text
        assert 'lang="es"' in response.text
        # Defensive — no stray French / English heading from a
        # half-applied locale override.
        assert "Données du match" not in response.text
        assert "Match facts" not in response.text

    def test_lang_query_falls_back_to_accept_language_when_unknown(
        self, client, archived_match,
    ):
        """An unknown ``?lang=`` value falls through to
        ``Accept-Language`` rather than locking the report into
        the default. Mirrors how ``resolve_locale`` already
        handles malformed ``Accept-Language`` tokens.
        """
        response = client.get(
            f"/match/{archived_match}/report?lang=xx",
            headers={"Accept-Language": "es"},
        )
        assert response.status_code == 200
        assert "Datos del partido" in response.text
        assert "Match facts" not in response.text

    def test_hostile_lang_never_reflects_into_markup(
        self, client, archived_match,
    ):
        """Regression for CodeQL ``py/reflective-xss``: the resolved
        locale flows into ``<html lang="…">`` unquoted, so a hostile
        ``?lang=`` / ``Accept-Language`` must both fall back to a
        supported tag and never echo attacker bytes into the page.
        """
        payload = '"><script>alert(1)</script>'
        response = client.get(
            f"/match/{archived_match}/report",
            params={"lang": payload},
            headers={"Accept-Language": f"{payload}, es;q=0.9"},
        )
        assert response.status_code == 200
        assert "<script>alert(1)" not in response.text
        # The malformed tags fall through to the ``es`` header entry.
        assert 'lang="es"' in response.text

    def test_renders_final_score(self, client, archived_match):
        response = client.get(f"/match/{archived_match}/report")
        # Set scores 3-1; the winner is implicit from those plus the
        # ``Team 1 3 – 1 Team 2`` page title (no separate badge — the
        # scores themselves carry the verdict).
        assert ">3<" in response.text
        assert ">1<" in response.text
        # The legacy "Match winner" badge below the winning team's
        # score has been removed; just being a higher number says it.
        assert "Match winner" not in response.text

    def test_renders_set_by_set_scores(self, client, archived_match):
        body = client.get(f"/match/{archived_match}/report").text
        # One chip per played set under the hero's sets score, in set
        # order, team 1's points first. The unplayed fifth set of this
        # best-of-5 gets none.
        chips = body[body.index('<ol class="set-chips">'):body.index("</ol>")]
        assert re.findall(
            r'<span class="lbl">([^<]*)</span><span class="sc">'
            r'<span class="[^"]*">(\d+)</span>–<span class="[^"]*">(\d+)</span>',
            chips,
        ) == [
            ("Set 1", "25", "18"),
            ("Set 2", "18", "25"),
            ("Set 3", "25", "22"),
            ("Set 4", "25", "21"),
        ]

    def test_renders_audit_timeline(self, client, archived_match):
        response = client.get(f"/match/{archived_match}/report")
        # Two add_point entries were logged before archive.
        assert "Point — Team 1" in response.text
        assert "Point — Team 2" in response.text

    def test_uses_team_colors_from_customization(self, client, archived_match):
        response = client.get(f"/match/{archived_match}/report")
        assert "#0047AB" in response.text
        assert "#FFD700" in response.text

    def test_oid_is_not_exposed_in_report_html(self, client, archived_match):
        # The single-match report URL uses an opaque hash-prefixed
        # match_id, not the OID — so the OID is not derivable from
        # the link. The page must not leak it back, otherwise anyone
        # who receives a report URL learns which control session
        # produced it. Both the literal OID string and the "OID"
        # label row must be gone.
        response = client.get(f"/match/{archived_match}/report")
        assert response.status_code == 200
        assert "rep-1" not in response.text
        assert ">OID<" not in response.text

    # ── Print toolbar + page-break hints ───────────────────────────────

    def test_renders_print_and_copy_toolbar(self, client, archived_match):
        response = client.get(f"/match/{archived_match}/report")
        assert 'data-action="print"' in response.text
        assert 'data-action="copy"' in response.text
        # Permalink anchor on the toolbar; lets the JS grab it without
        # parsing window.location.
        assert f'data-permalink="/match/{archived_match}/report"' in response.text
        # The include-the-timeline question is a dialog of the page's own,
        # answered Yes or No (both print); its close button prints nothing.
        # The browser's confirm() could only offer OK / Cancel.
        page = response.text
        assert 'data-action="print" aria-haspopup="dialog"' in page
        dialog = page[page.index('<dialog class="print-ask"'):page.index("</dialog>")]
        assert "Include the action timeline in the printout?" in dialog
        assert '<button type="submit" value="no">No</button>' in dialog
        assert 'value="yes" autofocus>Yes</button>' in dialog
        assert 'value="close" aria-label="Close"' in dialog
        assert "Cancel" not in dialog
        assert "window.confirm(includePrompt)" not in page
        # Timeline section gets an id so the JS can toggle ``print-hidden``.
        assert 'id="report-timeline-section"' in response.text
        assert ".print-hidden" in response.text

    def test_print_question_speaks_the_report_language(self, client, archived_match):
        page = client.get(f"/match/{archived_match}/report?lang=es").text
        dialog = page[page.index('<dialog class="print-ask"'):page.index("</dialog>")]
        assert "¿Incluir la cronología de acciones en la impresión?" in dialog
        assert ">Sí</button>" in dialog and ">No</button>" in dialog
        assert 'aria-label="Cerrar"' in dialog

    def test_links_are_relative_until_the_public_url_is_known(
        self, client, archived_match, monkeypatch,
    ):
        # Without OVERLAY_PUBLIC_URL the page resolves the path against the
        # address it was opened on; the script does that for both links.
        monkeypatch.delenv("OVERLAY_PUBLIC_URL", raising=False)
        page = client.get(f"/match/{archived_match}/report").text
        assert f'data-permalink="/match/{archived_match}/report"' in page
        assert "new URL(href, window.location.href)" in page
        assert "footerLink.textContent = absolute(" in page

    def test_links_carry_the_public_url(self, client, archived_match, monkeypatch):
        monkeypatch.setenv("OVERLAY_PUBLIC_URL", "https://scores.example.com/")
        page = client.get(f"/match/{archived_match}/report").text
        url = f"https://scores.example.com/match/{archived_match}/report"
        assert f'data-permalink="{url}"' in page
        assert f'<a href="{url}" class="footer-permalink">{url}</a>' in page

    def _seed_minimal_chart_audit(self, oid: str) -> None:
        """Two-point audit log so the chart layer has something to plot."""
        records = [
            {"ts": time.time(), "action": "add_point",
             "params": {"team": 1, "undo": False},
             "result": {"current_set": 1, "team_1": {"score": 1},
                        "team_2": {"score": 0}}},
            {"ts": time.time() + 1, "action": "add_point",
             "params": {"team": 2, "undo": False},
             "result": {"current_set": 1, "team_1": {"score": 1},
                        "team_2": {"score": 1}}},
        ]
        write_audit_records(_sk(oid), records)

    def test_team_color_priority_prefers_team_identity_keys(self, client):
        # The customization separates *overlay* colours (alternating
        # row strips, ``Color 1`` / ``Color 2``) from *team identity*
        # colours (``Team 1 Color`` / ``Team 2 Color``). The report
        # should pick the team's own colour even when both kinds are
        # set — otherwise team 2's chart line snaps to whatever the
        # overlay's row 2 happens to be (often the default red).
        oid = "color-priority"
        self._seed_minimal_chart_audit(oid)
        match_id = match_archive.archive_match(
            oid=oid,
            final_state={
                "team_1": {"sets": 0, "scores": {"set_1": 1}},
                "team_2": {"sets": 0, "scores": {"set_1": 1}},
            },
            customization={
                "Team 1 Name": "A",
                "Team 2 Name": "B",
                # Overlay-wide row colours — should NOT win.
                "Color 1": "#000000",
                "Color 2": "#E21836",
                # Team identity colours — should win.
                "Team 1 Color": "#FFFFFF",
                "Team 1 Text Color": "#000000",
                "Team 2 Color": "#0047AB",
                "Team 2 Text Color": "#FFFFFF",
            },
            winning_team=None, sets_limit=3,
        )
        body = client.get(f"/match/{match_id}/report").text
        # Team 2's chart colour should be blue (the team-identity
        # colour) — not red (the overlay's ``Color 2`` row). Same for
        # the brand ring around each team mark.
        assert _chart_vars(body, 2)[0] == "#0047AB"
        assert "--t1: #FFFFFF;" in body
        assert "--t2: #0047AB;" in body
        # The overlay row colours win nowhere on the page.
        assert "#E21836" not in body
        assert "--t1: #000000;" not in body

    def test_chart_uses_contrast_safe_color_for_white_team(self, client):
        # Team 2 picks pure white as its primary brand colour. That's
        # invisible on the report's white surface, so the chart layer
        # should snap to the team's text colour or the fallback palette
        # instead.
        oid = "white-team"
        self._seed_minimal_chart_audit(oid)
        match_id = match_archive.archive_match(
            oid=oid,
            final_state={
                "team_1": {"sets": 0, "scores": {"set_1": 1}},
                "team_2": {"sets": 0, "scores": {"set_1": 1}},
            },
            customization={
                "Team 1 Name": "A",
                "Team 2 Name": "B",
                "Color 1": "#0047AB",
                "Color 2": "#FFFFFF",
                "Text Color 1": "#FFFFFF",
                "Text Color 2": "#000000",
            },
            winning_team=None, sets_limit=3,
        )
        from app.match_report.color_utils import (
            _CHART_SURFACE,
            _MIN_CHART_CONTRAST,
            _contrast_ratio,
        )
        body = client.get(f"/match/{match_id}/report").text
        # The chart colour for team 2 must be a darker one (text colour
        # ``#000000`` or the fallback palette) on the light scheme —
        # the brand white only survives as the ring around the mark.
        light_t2 = _chart_vars(body, 2)[0]
        assert light_t2 in ("#000000", "#E21836")
        assert _contrast_ratio(light_t2, _CHART_SURFACE) >= _MIN_CHART_CONTRAST
        assert "--t2: #FFFFFF;" in body
        # No section paints a literal colour: the SVG / bar elements
        # only carry ``t1`` / ``t2`` classes fed by the variable.
        assert 'class="chart-line t2"' in body
        assert 'stroke="#' not in body

    def test_chart_colors_are_distinct_when_both_teams_share_a_colour(
            self, client):
        # Both teams pick the same brand colour. The chart layer
        # forces a fallback on team 2 so the two teams' traces remain
        # distinguishable.
        oid = "same-team-color"
        self._seed_minimal_chart_audit(oid)
        match_id = match_archive.archive_match(
            oid=oid,
            final_state={
                "team_1": {"sets": 0, "scores": {"set_1": 1}},
                "team_2": {"sets": 0, "scores": {"set_1": 1}},
            },
            customization={
                "Team 1 Name": "A",
                "Team 2 Name": "B",
                "Color 1": "#0047AB",
                "Color 2": "#0047AB",
                "Text Color 1": "#FFFFFF",
                "Text Color 2": "#FFFFFF",
            },
            winning_team=None, sets_limit=3,
        )
        body = client.get(f"/match/{match_id}/report").text
        assert _chart_vars(body, 1)[0] == "#0047AB"
        assert _chart_vars(body, 2)[0] == "#E21836"

    def test_chart_colors_are_distinct_when_both_resolve_near_white_on_dark(
            self, client):
        # Both teams have dark brand colours, so the dark-scheme pass
        # falls back to each team's text colour — two near-identical
        # whites. Exact-equality collision detection waved this pair
        # through and the chart rendered as a single visible trace.
        oid = "near-white-dark"
        self._seed_minimal_chart_audit(oid)
        match_id = match_archive.archive_match(
            oid=oid,
            final_state={
                "team_1": {"sets": 0, "scores": {"set_1": 1}},
                "team_2": {"sets": 0, "scores": {"set_1": 1}},
            },
            customization={
                "Team 1 Name": "A",
                "Team 2 Name": "B",
                "Color 1": "#111111",
                "Color 2": "#1a1a2e",
                "Text Color 1": "#FFFFFF",
                "Text Color 2": "#F5F5F5",
            },
            winning_team=None, sets_limit=3,
        )
        body = client.get(f"/match/{match_id}/report").text
        # Dark palette: team 1 keeps its white, team 2 is swapped to the
        # dark-surface fallback farthest from white.
        assert _chart_vars(body, 1)[1] == "#FFFFFF"
        assert _chart_vars(body, 2)[1] == "#ff6b6b"

    def test_winner_badge_does_not_unbalance_team_columns(
            self, client, archived_match):
        # The winner's column is one badge taller than the loser's. The
        # hero grid must pin both team columns to the top of the row
        # (never centre or bottom-align them) and each column must
        # stack mark → name → badge from the top — otherwise the badge
        # pushes the winner's mark and name out of line with the
        # loser's.
        body = client.get(f"/match/{archived_match}/report").text
        grid_rule = _css_rule(body, ".hero-grid")
        assert "display: grid" in grid_rule
        grid_align = re.search(r"align-items:\s*([a-z-]+)", grid_rule)
        # ``stretch`` (the default when undeclared) would top-align the
        # columns' content just as well as an explicit ``start``.
        assert grid_align is None or grid_align.group(1) in (
            "start", "flex-start", "stretch",
        )
        team_rule = _css_rule(body, ".hteam")
        assert "flex-direction: column" in team_rule
        # Horizontal centring only: nothing re-centres the stack along
        # the column's main (vertical) axis.
        assert "align-items: center" in team_rule
        assert "justify-content" not in team_rule
        # And the badge is the *last* thing in the winner's column, so
        # it hangs below the name instead of displacing it.
        winner_col = body[
            body.index('<div class="hteam t1 won">'):body.index('<div class="hscore">')
        ]
        assert winner_col.index('<div class="mark t1">') \
            < winner_col.index('<div class="name">') \
            < winner_col.index('<div class="winner-badge">')
        assert winner_col.endswith(" Winner</div></div>")

    def test_print_media_query_hides_toolbar_and_unbounds_timeline(
            self, client, archived_match):
        body = client.get(f"/match/{archived_match}/report").text
        # The page-level print block is the last ``@media print`` rule
        # of the stylesheet (an earlier one only restyles timeline
        # chips).
        print_css = body[body.rindex("@media print"):body.index("</style>")]
        # Screen-only chrome (toolbar, links to other matches) is hidden…
        hidden = re.search(r"([^{}]*)\{\s*display:\s*none;\s*\}", print_css)
        assert hidden is not None
        assert ".toolbar" in [s.strip() for s in hidden.group(1).split(",")]
        # …the timeline's scroll box is unbounded so every row prints…
        timeline_rule = re.search(r"\.timeline\s*\{([^}]*)\}", print_css)
        assert timeline_rule is not None
        assert "max-height: none" in timeline_rule.group(1)
        assert "overflow: visible" in timeline_rule.group(1)
        # …and cards are kept whole across page breaks.
        assert "break-inside: avoid" in print_css

    # ── Team logos ─────────────────────────────────────────────────────

    def test_renders_team_logo_when_customization_has_url(self, client):
        match_id = match_archive.archive_match(
            oid="logo-1",
            final_state={"team_1": {"sets": 0}, "team_2": {"sets": 0}},
            customization={
                "Team 1 Logo": "https://example.com/alpha.png",
                "Team 2 Logo": "data:image/png;base64,iVBORw0",
            },
            winning_team=1, sets_limit=3,
        )
        response = client.get(f"/match/{match_id}/report")
        assert 'src="https://example.com/alpha.png"' in response.text
        assert 'src="data:image/png;base64,iVBORw0"' in response.text

    def test_logo_with_dangerous_scheme_is_dropped(self, client):
        match_id = match_archive.archive_match(
            oid="logo-xss",
            final_state={"team_1": {"sets": 0}, "team_2": {"sets": 0}},
            customization={
                "Team 1 Logo": "javascript:alert(1)",
                "Team 2 Logo": "  http://ok.example/img.png  ",
            },
            winning_team=1, sets_limit=3,
        )
        response = client.get(f"/match/{match_id}/report")
        assert "javascript:alert(1)" not in response.text
        # The other team's safe URL still renders (whitespace stripped).
        assert 'src="http://ok.example/img.png"' in response.text


class TestChartColorContrast:
    """``_chart_color`` must keep every polyline readable on the chart surface.

    The old luminance cap waved through light-but-not-white brand colours
    (e.g. ``#d3d3d3``) that then sat well below 2:1 against the report's
    light card surface (``_CHART_SURFACE``) — effectively invisible. The
    contrast-ratio model guarantees a floor and preserves hue by darkening
    rather than discarding the colour.
    """

    @staticmethod
    def _contrast(c1, c2):
        from app.match_report_render import _relative_luminance
        l1, l2 = _relative_luminance(c1), _relative_luminance(c2)
        lo, hi = sorted((l1, l2))
        return (hi + 0.05) / (lo + 0.05)

    @pytest.mark.parametrize(
        "brand,fg",
        [
            ("#ffffff", "#000000"),  # white brand, dark text
            ("#ffffff", "#f5f5f5"),  # white brand, light text (worst case)
            ("#e0e0e0", "#ffffff"),  # light grey brand + light text
            ("#d3d3d3", "#ffffff"),  # lightgrey brand
            ("#cccccc", "#eeeeee"),  # silver brand + light text
            ("#90ee90", "#ffffff"),  # pale green
            ("#0047ab", "#ffffff"),  # already-strong brand
        ],
    )
    def test_every_resolved_colour_clears_the_contrast_floor(self, brand, fg):
        from app.match_report_render import (
            _CHART_SURFACE,
            _MIN_CHART_CONTRAST,
            _chart_color,
        )
        for team in (1, 2):
            resolved = _chart_color(team, brand, fg)
            assert self._contrast(resolved, _CHART_SURFACE) >= _MIN_CHART_CONTRAST

    def test_light_coloured_brand_keeps_its_hue(self):
        # A pale green that fails the floor is darkened (green channel stays
        # dominant), not swapped for the generic blue/red fallback.
        from app.match_report_render import _CHART_FALLBACK, _chart_color, _hex_to_rgb
        resolved = _chart_color(1, "#90ee90", "#ffffff")
        assert resolved not in _CHART_FALLBACK
        r, g, b = _hex_to_rgb(resolved)
        assert g > r and g > b

    def test_strong_brand_colour_is_left_untouched(self):
        from app.match_report_render import _chart_color
        assert _chart_color(1, "#0047AB", "#ffffff") == "#0047AB"

    @pytest.mark.parametrize(
        "brand,fg",
        [
            ("#000000", "#ffffff"),  # black brand, would vanish on dark
            ("#00234f", "#0a0a0a"),  # navy brand + dark text (worst case)
            ("#1a1a1a", "#333333"),  # near-surface greys
            ("#90ee90", "#ffffff"),  # pale green (fine on dark already)
            ("#0047ab", "#ffffff"),  # cobalt — too dark for the dark surface
        ],
    )
    def test_dark_surface_colours_clear_the_floor(self, brand, fg):
        from app.match_report_render import (
            _CHART_FALLBACK_DARK,
            _CHART_SURFACE_DARK,
            _MIN_CHART_CONTRAST,
            _chart_color,
        )
        for team in (1, 2):
            resolved = _chart_color(
                team, brand, fg,
                surface=_CHART_SURFACE_DARK, fallbacks=_CHART_FALLBACK_DARK,
            )
            assert self._contrast(resolved, _CHART_SURFACE_DARK) \
                >= _MIN_CHART_CONTRAST

    def test_dark_brand_is_lightened_keeping_hue(self):
        # A navy that fails on the dark surface is lifted toward white
        # (blue channel stays dominant), not swapped for the fallback.
        from app.match_report_render import (
            _CHART_FALLBACK_DARK,
            _CHART_SURFACE_DARK,
            _chart_color,
            _hex_to_rgb,
        )
        resolved = _chart_color(
            1, "#00234f", "#0a0a0a",
            surface=_CHART_SURFACE_DARK, fallbacks=_CHART_FALLBACK_DARK,
        )
        assert resolved not in _CHART_FALLBACK_DARK
        r, g, b = _hex_to_rgb(resolved)
        assert b > r and b > g

    def test_dark_fallback_palette_clears_the_floor(self):
        from app.match_report_render import (
            _CHART_FALLBACK_DARK,
            _CHART_SURFACE_DARK,
            _MIN_CHART_CONTRAST,
        )
        for color in _CHART_FALLBACK_DARK:
            assert self._contrast(color, _CHART_SURFACE_DARK) \
                >= _MIN_CHART_CONTRAST


class TestDistinctChartColors:
    """``_ensure_distinct_chart_colors`` must catch *near*-identical pairs.

    Exact-equality collision detection let two almost-equal colours (e.g.
    both teams resolving to near-white on the dark surface) render as a
    single visible trace. The check is now a perceptual RGB distance,
    mirroring ``resolveChartColors`` in ``overlay_static/js/spectator.js``.
    """

    def test_clearly_different_colours_pass_through(self):
        from app.match_report_render import _ensure_distinct_chart_colors
        assert _ensure_distinct_chart_colors("#0047AB", "#E21836") \
            == ("#0047AB", "#E21836")

    def test_identical_colours_swap_team2_to_fallback(self):
        from app.match_report_render import _ensure_distinct_chart_colors
        assert _ensure_distinct_chart_colors("#0047AB", "#0047AB") \
            == ("#0047AB", "#E21836")

    def test_near_identical_whites_swap_team2_on_dark_palette(self):
        from app.match_report_render import (
            _CHART_FALLBACK_DARK,
            _ensure_distinct_chart_colors,
        )
        c1, c2 = _ensure_distinct_chart_colors(
            "#ffffff", "#f5f5f5", fallbacks=_CHART_FALLBACK_DARK,
        )
        assert c1 == "#ffffff"
        assert c2 in _CHART_FALLBACK_DARK

    def test_swap_picks_the_fallback_farthest_from_team1(self):
        # Team 1 sits on (a near-copy of) the red fallback; a colliding
        # team 2 must get the blue one, never a red-on-red swap.
        from app.match_report_render import _ensure_distinct_chart_colors
        _, c2 = _ensure_distinct_chart_colors("#E21836", "#d21430")
        assert c2 == "#0047AB"

    def test_resolved_pair_clears_the_collision_threshold(self):
        from app.match_report_render import (
            _CHART_COLOR_COLLISION_THRESHOLD,
            _CHART_FALLBACK,
            _CHART_FALLBACK_DARK,
            _color_distance,
            _ensure_distinct_chart_colors,
        )
        pairs = [
            ("#ffffff", "#f5f5f5", _CHART_FALLBACK_DARK),
            ("#e8e8e8", "#ffffff", _CHART_FALLBACK_DARK),
            ("#0047ab", "#1a51b8", _CHART_FALLBACK),
            ("#e21836", "#d21430", _CHART_FALLBACK),
            ("#111111", "#1a1a2e", _CHART_FALLBACK),
        ]
        for a, b, fallbacks in pairs:
            c1, c2 = _ensure_distinct_chart_colors(a, b, fallbacks=fallbacks)
            assert _color_distance(c1, c2) > _CHART_COLOR_COLLISION_THRESHOLD

    def test_unparseable_colour_never_triggers_the_swap(self):
        # "Can't tell the distance" must not clobber a colour that may
        # actually be fine — mirrors spectator.js returning Infinity.
        from app.match_report_render import _ensure_distinct_chart_colors
        assert _ensure_distinct_chart_colors("not-a-colour", "#0047AB") \
            == ("not-a-colour", "#0047AB")


class TestMatchReportI18n:
    """Locale resolution from ``Accept-Language`` header."""

    def test_default_locale_is_english(self, client, archived_match):
        response = client.get(f"/match/{archived_match}/report")
        assert response.status_code == 200
        assert "Match facts" in response.text
        assert 'lang="en"' in response.text

    def test_spanish_when_accept_language_es(self, client, archived_match):
        response = client.get(
            f"/match/{archived_match}/report",
            headers={"Accept-Language": "es-ES,es;q=0.9,en;q=0.8"},
        )
        assert "Datos del partido" in response.text
        assert 'lang="es"' in response.text

    def test_german_when_accept_language_de(self, client, archived_match):
        response = client.get(
            f"/match/{archived_match}/report",
            headers={"Accept-Language": "de"},
        )
        assert "Spieldaten" in response.text

    def test_unknown_locale_falls_back_to_english(self, client, archived_match):
        response = client.get(
            f"/match/{archived_match}/report",
            headers={"Accept-Language": "kl,xx-YY"},
        )
        assert "Match facts" in response.text


class TestMatchReportRichSections:
    """Coverage for key moments, the lead chart, set cards, timeline running-score and undo collapse."""

    def test_highlights_section_renders(self, client, rich_match):
        body = client.get(f"/match/{rich_match}/report").text
        # Header is rendered via i18n ("Key moments"); the seeded audit
        # guarantees the streak / comeback / set-duration cards all
        # qualify.
        assert "<h2>Key moments</h2>" in body
        assert "<h2>Highlights</h2>" not in body
        # Longest streak: team 1's 6-0 opening of set 2 (set 1's run
        # stopped at 5).
        streak = _highlight_card(body, "Longest scoring streak")
        assert '<div class="value">6 pts</div>' in streak
        assert "Alpha · Set 2" in streak
        # Biggest set-winning comeback in this audit is 6 (team 2
        # trailed 0-6 in set 2 and won it 25-22), well above the
        # 5-point threshold.
        comeback = _highlight_card(body, "Biggest set-winning comeback")
        assert '<div class="value">down 6 in set 2</div>' in comeback
        assert "Bravo" in comeback
        durations = _highlight_card(body, "Longest set")
        assert "15m 00s" in durations and "Set 2" in durations
        # The match total is no longer a card: it sits in the hero foot
        # (25 + 23 + 22 + 25 = 95).
        assert '<div class="label">Total points</div>' not in body
        assert re.search(
            r'<div class="hero-foot">[^<]* · 95 points · [^<]*</div>', body,
        )

    def test_chart_renders_one_inline_svg_spanning_every_set(
            self, client, rich_match):
        body = client.get(f"/match/{rich_match}/report").text
        # A single lead-difference chart covers the whole match…
        assert body.count('class="momentum-chart"') == 1
        assert 'class="set-chart"' not in body
        # …with one labelled stretch per played set in the audit (1 and
        # 2) and a divider between them. The label carries the set's
        # last logged score.
        labels = re.findall(r'<text class="chart-set"[^>]*>([^<]*)</text>', body)
        assert len(labels) == 2
        assert labels[0].startswith("Set 1 · ")
        assert labels[1] == "Set 2 · 22–25"
        assert body.count('<line class="chart-divider"') == 1
        # Both colours from the customization paint it, through the
        # stylesheet variables the ``t1`` / ``t2`` classes read.
        assert _chart_vars(body, 1)[0] == "#0047AB"
        assert _chart_vars(body, 2)[0] == "#E21836"
        assert ".momentum-chart .chart-line.t1 { stroke: var(--t1-chart); }" in body
        assert ".momentum-chart .chart-line.t2 { stroke: var(--t2-chart); }" in body
        # The per-set view is the "Set-by-set" cards: one per played
        # set, each with its own rally strip.
        cards = _set_cards(body)
        assert len(cards) == 2
        assert all(card.count('<svg class="point-strip"') == 1 for card in cards)

    def test_chart_plots_every_rally_and_labels_the_lead_axis(
            self, client, rich_match):
        body = client.get(f"/match/{rich_match}/report").text
        # Every rally is a vertex of the lead line: 15 scoring records
        # survive the undo collapse (7 in set 1, 8 in set 2), and each
        # set adds a level start plus a closing drop back to zero.
        for team in ("t1", "t2"):
            line = re.search(
                rf'<polyline class="chart-line {team}"[^>]*points="([^"]*)"', body,
            )
            assert line is not None
            assert len(line.group(1).split()) == 15 + 2 * 2
        # A dot marks how each set ended, on the side of whoever was
        # ahead: Alpha in set 1's log (5–2), Bravo in set 2 (22–25).
        assert re.findall(r'<circle class="chart-end (\w+)"', body) == ["t1", "t2"]
        # The lead axis has its zero line and a gridline every 5 points
        # either side of it, labelled with the size of the lead (the
        # biggest one here is 6, so only the ±5 pair is drawn).
        assert body.count('<line class="chart-zero"') == 1
        assert body.count('<line class="chart-grid"') == 2
        assert re.findall(
            r'<text class="chart-axis"[^>]*>([^<]*)</text>', body,
        ) == ["+5", "+5"]
        # The X axis is rallies, always: the old time / rally axis
        # switch is gone.
        assert "data-x-axis" not in body

    def test_highlights_use_team_names_not_indices(self, client, rich_match):
        response = client.get(f"/match/{rich_match}/report")
        # The timeline still spells out ``Team 1 / Team 2`` in the
        # action labels (that's the audit-log idiom), so we slice
        # just the highlights region to assert *that* uses the
        # human-readable name from customization.
        highlights_block = _highlights_block(response.text)
        # Key moments mention real team names — ``Alpha`` / ``Bravo``
        # — rather than the opaque ``Team 1`` label.
        assert "Alpha" in highlights_block
        assert "Bravo" in highlights_block
        assert "Team 1" not in highlights_block
        assert "Team 2" not in highlights_block

    def test_set_winning_point_groups_under_previous_set(self, client):
        # Set-winning ``add_point`` records advance ``current_set`` in
        # the audit result, but the scores still belong to the set
        # that just ended. ``score_set`` tags this in the audit log;
        # the report must use it so the winning point doesn't
        # leak into the *next* set's timeline / chart.
        oid = "score-set-bug"
        records = [
            # Set 1: just one point to keep the fixture small.
            {"ts": 1700000000, "action": "add_point",
             "params": {"team": 1, "undo": False},
             "result": {"current_set": 1, "score_set": 1,
                        "team_1": {"score": 1},
                        "team_2": {"score": 0}}},
            # Set-winning point of set 1: ``current_set`` has advanced
            # to 2 but ``score_set`` keeps the scores anchored to 1.
            {"ts": 1700000010, "action": "add_point",
             "params": {"team": 1, "undo": False},
             "result": {"current_set": 2, "score_set": 1,
                        "team_1": {"score": 25},
                        "team_2": {"score": 18}}},
            # First real point of set 2.
            {"ts": 1700000020, "action": "add_point",
             "params": {"team": 1, "undo": False},
             "result": {"current_set": 2, "score_set": 2,
                        "team_1": {"score": 1},
                        "team_2": {"score": 0}}},
        ]
        write_audit_records(_sk(oid), records)
        match_id = match_archive.archive_match(
            oid=oid,
            final_state={
                "team_1": {"sets": 1,
                           "scores": {"set_1": 25, "set_2": 1}},
                "team_2": {"sets": 0,
                           "scores": {"set_1": 18, "set_2": 0}},
            },
            customization={"Team 1 Name": "A", "Team 2 Name": "B"},
            winning_team=1, sets_limit=3,
        )
        response = client.get(f"/match/{match_id}/report")
        # The 25-18 record is grouped under set 1 — set 2's running
        # scores in the timeline must NOT include ``(25–18)``. The
        # timeline groups its sets with ``<section class="timeline-set">``,
        # so we slice between those markers to scope the assertion.
        body = response.text
        timeline_set1 = body.index('<section class="timeline-set"')
        timeline_set2 = body.index(
            '<section class="timeline-set"', timeline_set1 + 1,
        )
        set1_slice = body[timeline_set1:timeline_set2]
        set2_slice = body[timeline_set2:body.index("</div>", timeline_set2)]
        assert "25–18" in set1_slice
        assert "25–18" not in set2_slice
        # Same grouping on the lead chart: set 1 ends on the winning
        # point's score, set 2 only holds its own first rally.
        assert re.findall(
            r'<text class="chart-set"[^>]*>([^<]*)</text>', body,
        ) == ["Set 1 · 25–18", "Set 2 · 1–0"]

    def test_longest_rally_card_renders(self, client, rich_match):
        response = client.get(f"/match/{rich_match}/report")
        # The rich fixture's set 2 has a 5m 0s gap (last point at
        # offset 1500, second-to-last at 900 — but those aren't
        # consecutive in the audit; the actual sorted gap depends
        # on the seed). Any non-zero rally duration should produce
        # the card with the i18n label.
        assert "Longest rally" in response.text

    def test_longest_rally_ignores_manual_score_overrides(self, client):
        # Operator scores 1-0 at t=0 then *5 minutes* later corrects
        # the score via ``set_score`` (typo / late edit). That gap is
        # editorial, not a real rally — the longest-rally card
        # should ignore it and fall back to the actual ``add_point``
        # cadence (which here is just a single point, not enough
        # for a rally calculation).
        oid = "rally-edit"
        records = [
            {"ts": 1700000000, "action": "add_point",
             "params": {"team": 1, "undo": False},
             "result": {"current_set": 1, "team_1": {"score": 1},
                        "team_2": {"score": 0}}},
            {"ts": 1700000300, "action": "set_score",
             "params": {"team": 1, "set_number": 1, "value": 5},
             "result": {"current_set": 1, "team_1": {"score": 5},
                        "team_2": {"score": 0}}},
        ]
        write_audit_records(_sk(oid), records)
        match_id = match_archive.archive_match(
            oid=oid,
            final_state={"team_1": {"scores": {"set_1": 5}},
                         "team_2": {"scores": {"set_1": 0}}},
            customization={"Team 1 Name": "A", "Team 2 Name": "B"},
            winning_team=None, sets_limit=3,
        )
        response = client.get(f"/match/{match_id}/report")
        # The set card legitimately shows ``5m 00s`` (set 1 spans
        # 300 s of audit timestamps), but the longest-rally card must
        # not exist at all — there's only one ``add_point`` in the
        # fixture, so no consecutive-rally gap to measure.
        assert '<span class="set-time">5m 00s</span>' in response.text
        assert "Longest rally" not in response.text

    def test_timeline_groups_by_set_and_shows_running_score(
            self, client, rich_match):
        response = client.get(f"/match/{rich_match}/report")
        # Grouped sections — one per set. Running score is rendered as
        # ``(t1-t2)`` next to point actions.
        assert response.text.count('class="timeline-set"') >= 2
        assert "(5–0)" in response.text  # mid-streak running score
        assert "(22–25)" in response.text  # set-2 final running score

    def test_timeline_uses_relative_timestamps(self, client, rich_match):
        response = client.get(f"/match/{rich_match}/report")
        # Base ts == first record (offset 0) → ``+0:00``. Later offsets
        # progress monotonically. Spot-check a known offset (180s = +3:00).
        assert "+0:00" in response.text
        assert "+3:00" in response.text

    def test_undo_pairs_disappear_from_timeline(self, client, rich_match):
        """Both halves of an undo pair (the forward action and the
        explicit undo) should be stripped from the rendered timeline
        — the report reads as if the action never happened. Replaces
        the legacy strikethrough behaviour, which left the forward
        line struck-through with an "↶ Undone" badge.
        """
        import re
        response = client.get(f"/match/{rich_match}/report")
        text = response.text
        # No row carries the ``undone`` modifier any more.
        assert not re.search(r'class="timeline-li[^"]*\bundone\b', text)
        assert 'class="undone-badge"' not in text
        assert 'chip-undone' not in text
        # No "(undone)" / "(undo)" suffix from the old i18n key.
        assert '(undone)' not in text
        assert '(undo)' not in text
        # The fixture's undone team-2 add_point was paired with an
        # explicit undo (see ``_seed_realistic_audit``). Set 1's
        # team-2 score should never reach 3 in the timeline running
        # tally — the running-score chip on team-2's last surviving
        # record should be ``(5–2)`` or earlier, not ``(5–3)``.
        assert '(5–3)' not in text

    def test_footer_carries_permalink_and_generated_at(self, client, rich_match):
        """Phase 3 enriches the report footer with the canonical
        ``/match/{id}/report`` permalink and a "Generated at" line so
        a shared print/PDF stays self-describing.
        """
        response = client.get(f"/match/{rich_match}/report")
        assert 'class="footer-permalink"' in response.text
        assert f'/match/{rich_match}/report' in response.text
        assert 'class="footer-line"' in response.text
        # English locale is the default; the permalink + generated
        # labels both render as standalone <strong> headings on
        # their own line.
        assert 'Permalink' in response.text
        assert 'Generated at' in response.text

    def test_timeline_emits_typed_chips_per_action(self, client, rich_match):
        """Phase 3 styles each timeline ``<li>`` with a per-action chip
        modifier (``chip-point-t1``, ``chip-set``, …) plus a glyph
        cell. The legend at the bottom of the timeline should also
        be present so the colour palette is decodable at a glance.
        """
        response = client.get(f"/match/{rich_match}/report")
        # Both team chips appear (rich fixture has add_point for both).
        assert 'class="timeline-li chip-point-t1"' in response.text
        assert 'class="timeline-li chip-point-t2"' in response.text
        # Glyph cell rendered for each row.
        assert 'class="chip-glyph chip-glyph-point-t1"' in response.text
        assert 'class="chip-glyph chip-glyph-point-t2"' in response.text
        # Mini legend renders once per timeline.
        assert 'class="timeline-legend"' in response.text
        assert 'class="timeline-legend-item"' in response.text

    def test_no_undone_artefacts_in_rendered_html(self, client, rich_match):
        """Defensive: confirm the report ships none of the legacy
        undo affordances. A future regression that re-introduces
        strikethrough rows (``.undone`` modifier) or the
        ``↶ Undone`` badge should fail this case loudly.
        """
        response = client.get(f"/match/{rich_match}/report")
        assert 'undone-badge' not in response.text
        assert 'chip-undone' not in response.text
        assert 'chip-glyph-undone' not in response.text
        assert 'legendUndone' not in response.text

    def test_orphan_undo_records_are_dropped(self):
        """Unified-undo logs only carry the trailing undo record (the
        forward was popped by ``action_log.pop_last_forward``). The
        report must not surface those orphan rows — they reference an
        action that no longer exists in the timeline.
        """
        from app.match_report import _collapse_undos
        audit = [
            {"ts": 1.0, "action": "add_point",
             "params": {"team": 1, "undo": False},
             "result": {"current_set": 1,
                        "team_1": {"score": 1}, "team_2": {"score": 0}}},
            # Orphan undo: no matching forward survived in the log.
            {"ts": 2.0, "action": "add_point",
             "params": {"team": 2, "undo": True},
             "result": {"current_set": 1,
                        "team_1": {"score": 1}, "team_2": {"score": 0}}},
        ]
        out = _collapse_undos(audit)
        # The legitimate forward survives, the orphan undo is dropped.
        assert len(out) == 1
        assert out[0]["params"]["team"] == 1
        assert not (out[0].get("params") or {}).get("undo")

    def test_set_cards_show_set_durations_with_seconds(self, client, rich_match):
        body = client.get(f"/match/{rich_match}/report").text
        # Set 1 last surviving record is the offset-210 team-2 point
        # (the offset-240 forward + its offset-260 undo are both
        # dropped by the up-front ``_collapse_undos`` pass, so the
        # set-1 duration spans 0..210). Set 2 still spans 600..1500.
        # The exact text comes from ``_fmt_seconds``; each duration
        # sits in the head of its own set card, next to the score.
        cards = _set_cards(body)
        assert len(cards) == 2
        assert "<h3>Set 1</h3>" in cards[0]
        assert '<span class="set-time">3m 30s</span>' in cards[0]
        assert "<h3>Set 2</h3>" in cards[1]
        assert '<span class="set-time">15m 00s</span>' in cards[1]
        # The old table row and its label are gone.
        assert "Set durations" not in body


class TestMatchReportComebacks:
    """The "Key moments" block surfaces two comeback flavours.

    * *Set-winning comeback*: only when the erased deficit was 5 pts
      or more. Smaller "comebacks" by the eventual winner are noise
      (a 2-point swing inside a tight set is nothing remarkable).
    * *Partial comeback*: the largest deficit a team trimmed but
      ultimately couldn't close, threshold > 3 pts.

    When team 1 and team 2 share the same maximum the card swaps to
    a "tied between both teams" detail rather than picking a winner.
    """

    def _seed(self, oid: str, sets: list[list[tuple[int, int]]]) -> None:
        """Write a deterministic JSONL audit for a sequence of sets.

        Each set is a list of ``(team_1_score, team_2_score)`` running
        scores after every ``add_point`` action; the team that scored
        is inferred from the diff vs. the previous record.
        """
        records: list[dict] = []
        ts = 1700000000.0
        for set_idx, scores in enumerate(sets, start=1):
            prev = (0, 0)
            for s1, s2 in scores:
                team = 1 if s1 > prev[0] else 2
                records.append({
                    "ts": ts,
                    "action": "add_point",
                    "params": {"team": team, "undo": False},
                    "result": {
                        "current_set": set_idx,
                        "score_set": set_idx,
                        "team_1": {"score": s1},
                        "team_2": {"score": s2},
                    },
                })
                ts += 30.0
                prev = (s1, s2)
        write_audit_records(_sk(oid), records)

    def _archive(self, oid: str, *, winning_team: int = 1) -> str:
        match_id = match_archive.archive_match(
            oid=oid,
            final_state={
                "team_1": {"sets": 1 if winning_team == 1 else 0},
                "team_2": {"sets": 1 if winning_team == 2 else 0},
            },
            customization={"Team 1 Name": "Alpha", "Team 2 Name": "Bravo"},
            winning_team=winning_team,
            sets_limit=3,
        )
        assert match_id is not None
        return match_id

    def test_set_win_comeback_below_5_is_suppressed(self, client):
        # Team 1 trailed 0-3 then won 25-23 — comeback of 3 pts, below
        # the 5-point threshold. The card must not appear.
        scores = [(0, 1), (0, 2), (0, 3), (1, 3), (24, 3), (25, 23)]
        oid = "cb-small"
        self._seed(oid, [scores])
        match_id = self._archive(oid, winning_team=1)
        body = client.get(f"/match/{match_id}/report").text
        assert "set-winning comeback" not in body.lower()

    _highlights_block = staticmethod(_highlights_block)
    _highlight_card = staticmethod(_highlight_card)

    def test_set_win_comeback_at_5_renders(self, client):
        # Team 2 trailed 0-5 in set 1 and won 25-23 — comeback of 5.
        scores = [(i, 0) for i in range(1, 6)] + [(5, 23), (5, 25)]
        oid = "cb-five"
        self._seed(oid, [scores])
        match_id = self._archive(oid, winning_team=2)
        body = client.get(f"/match/{match_id}/report").text
        assert "Biggest set-winning comeback" in body
        assert "down 5" in body
        # Only the eventual set winner can credit a set-winning comeback.
        assert "Bravo" in self._highlights_block(body)

    def test_set_win_comeback_tie_renders_message(self, client):
        # Set 1: team 1 wins from 0-5 down. Set 2: team 2 wins from
        # 0-5 down. Both maxima are 5 → tie message.
        s1 = [(0, i) for i in range(1, 6)] + [(23, 5), (25, 5)]
        s2 = [(i, 0) for i in range(1, 6)] + [(5, 23), (5, 25)]
        oid = "cb-tie"
        self._seed(oid, [s1, s2])
        match_id = self._archive(oid, winning_team=1)
        body = client.get(f"/match/{match_id}/report").text
        # On a tie, the card collapses to the magnitude alone ("5 pts")
        # and the per-team detail is replaced by the tie text.
        card = self._highlight_card(body, "Biggest set-winning comeback")
        assert "5 pts" in card
        assert "Tied between both teams" in card
        assert "Alpha" not in card and "Bravo" not in card

    def test_partial_comeback_below_4_is_suppressed(self, client):
        # Team 2 trailed 0-3 then crawled back to 1-3 (recovery of 1
        # pt), still lost 25-22. The 1-point recovery is below the
        # >3 threshold; partial card must not appear.
        scores = [(1, 0), (2, 0), (3, 0), (3, 1), (25, 22)]
        oid = "pc-small"
        self._seed(oid, [scores])
        match_id = self._archive(oid, winning_team=1)
        body = client.get(f"/match/{match_id}/report").text
        assert "partial comeback" not in body.lower()

    def test_partial_comeback_above_3_renders_for_loser(self, client):
        # Team 2 trailed 0-10, fought back to 4-10 (recovery of 4),
        # then lost 25-14. 4 > 3 → partial card surfaces and must
        # credit the *losing* team (Bravo).
        scores = [(i, 0) for i in range(1, 11)]
        scores += [(10, j) for j in range(1, 5)]
        scores += [(25, 14)]
        oid = "pc-loser"
        self._seed(oid, [scores])
        match_id = self._archive(oid, winning_team=1)
        body = client.get(f"/match/{match_id}/report").text
        card = self._highlight_card(body, "Biggest partial comeback")
        assert "made up 4 pts" in card
        # The card credits the *losing* team for the partial recovery.
        assert "Bravo" in card
        assert "Alpha" not in card

    def test_partial_comeback_recovery_caps_at_the_tie(self, client):
        # Team 2 trailed 0-10 (peak deficit 10), crawled all the way
        # back to a brief 10-12 lead, then bled out as team 1 closed
        # 25-12. The "partial comeback" must be 10 (the tying
        # recovery), not 12 — the +2 lead segment is a separate
        # story and must not extend the "points recovered while
        # trailing" counter.
        scores = [(i, 0) for i in range(1, 11)]       # 1-0..10-0
        scores += [(10, j) for j in range(1, 13)]     # 10-1..10-12
        scores += [(k, 12) for k in range(11, 26)]    # 11-12..25-12
        oid = "pc-cap-at-tie"
        self._seed(oid, [scores])
        match_id = self._archive(oid, winning_team=1)
        body = client.get(f"/match/{match_id}/report").text
        card = self._highlight_card(body, "Biggest partial comeback")
        # 10 = peak deficit; the +2 lead segment is NOT credited.
        assert "made up 10 pts" in card
        assert "made up 12 pts" not in card
        # Credited to the losing team (Bravo).
        assert "Bravo" in card

    def test_loser_who_only_led_then_collapsed_is_not_a_comeback(self, client):
        # Team 2 leads 5-0 from the opening and then bleeds the lead
        # without ever trailing → final 5-25. Team 2 was *never*
        # behind, so neither a set-winning nor a partial comeback
        # should be credited (the bug was that the diff between
        # ``loser_deficit = -5`` and the initial ``loser_min_after_peak
        # = 0`` was being read as a 5-point recovery).
        scores = [(0, i) for i in range(1, 6)]
        scores += [(j, 5) for j in range(1, 26)]
        oid = "pc-led-then-lost"
        self._seed(oid, [scores])
        match_id = self._archive(oid, winning_team=1)
        body = client.get(f"/match/{match_id}/report").text
        assert "partial comeback" not in body.lower()
        # The set-winning side gets a 5-pt comeback for team 1
        # (trailed 0-5 then won) — that one *is* legit and stays.
        assert "Biggest set-winning comeback" in body

    def test_partial_comeback_tie_renders_message(self, client):
        # Set 1 won by team 1: team 2 trims a 0-10 deficit to 4-10
        # (partial recovery of 4) before losing 25-14.
        # Set 2 won by team 2: team 1 trims a 0-10 deficit to 4-10
        # (partial recovery of 4) before losing 14-25.
        # Maxima are tied at 4 → expect the tie message.
        s1 = [(i, 0) for i in range(1, 11)]
        s1 += [(10, j) for j in range(1, 5)]
        s1 += [(25, 14)]
        s2 = [(0, i) for i in range(1, 11)]
        s2 += [(j, 10) for j in range(1, 5)]
        s2 += [(14, 25)]
        oid = "pc-tie"
        self._seed(oid, [s1, s2])
        match_id = self._archive(oid, winning_team=1)
        body = client.get(f"/match/{match_id}/report").text
        card = self._highlight_card(body, "Biggest partial comeback")
        assert "4 pts" in card
        assert "Tied between both teams" in card
        assert "Alpha" not in card and "Bravo" not in card


class TestMatchReportPregameTrim:
    """Reset / pregame records must not anchor the report timeline."""

    def _seed_audit(self, oid: str, records: list[dict]) -> None:
        write_audit_records(_sk(oid), records)

    def test_relative_timestamps_anchor_at_first_point_not_reset(self, client):
        # Reset 5 min before the first point; the first point must
        # render as ``+0:00`` (anchoring restarts here) and the
        # second point 60 s later as ``+1:00``. The reset line
        # itself is trimmed and the audit_count drops to 2.
        # In real flow ``GameSession.match_started_at`` is ``None``
        # at reset time and is auto-armed by the first ``add_point``
        # — so the archived ``started_at`` reflects the first point,
        # not the reset. Mirror that here.
        base_ts = time.time() - 1000
        first_pt_ts = base_ts + 300
        oid = "trim-1"
        self._seed_audit(oid, [
            {"ts": base_ts, "action": "reset", "params": {},
             "result": {"current_set": 1, "team_1": {"score": 0},
                        "team_2": {"score": 0}}},
            {"ts": first_pt_ts, "action": "add_point",
             "params": {"team": 1, "undo": False},
             "result": {"current_set": 1, "team_1": {"score": 1},
                        "team_2": {"score": 0}}},
            {"ts": first_pt_ts + 60, "action": "add_point",
             "params": {"team": 2, "undo": False},
             "result": {"current_set": 1, "team_1": {"score": 1},
                        "team_2": {"score": 1}}},
        ])
        match_id = match_archive.archive_match(
            oid=oid, final_state={
                "team_1": {"sets": 0, "scores": {"set_1": 1}},
                "team_2": {"sets": 0, "scores": {"set_1": 1}},
            },
            customization={"Team 1 Name": "A", "Team 2 Name": "B"},
            started_at=first_pt_ts, sets_limit=3,
        )
        response = client.get(f"/match/{match_id}/report")
        # First scored point is the anchor → +0:00; second point 60s
        # later → +1:00.
        assert "+0:00" in response.text
        assert "+1:00" in response.text
        # Reset entry is gone from the rendered timeline. Phase 3 added
        # a "Reset" key in the legend, so the bare ``>Reset<`` substring
        # is no longer load-bearing — pin to the chip-bearing ``<li>``
        # the timeline emits for an actual reset action instead.
        assert 'class="timeline-li chip-reset' not in response.text
        # ``Audit entries`` reflects the trimmed view (3 raw → 2 shown).
        assert ">2</td>" in response.text

    def test_explicit_start_match_anchors_before_first_point(self, client):
        # Operator hits Start match 5 min before the first rally
        # (``GameSession.match_started_at`` set explicitly). The
        # archive then carries ``started_at = T_explicit`` and the
        # report's anchor follows: first point now reads ``+5:00``,
        # not ``+0:00``.
        explicit_start = time.time() - 1000
        first_pt_ts = explicit_start + 300
        oid = "trim-explicit"
        self._seed_audit(oid, [
            {"ts": explicit_start, "action": "start_match",
             "params": {},
             "result": {"current_set": 1, "team_1": {"score": 0},
                        "team_2": {"score": 0}}},
            {"ts": first_pt_ts, "action": "add_point",
             "params": {"team": 1, "undo": False},
             "result": {"current_set": 1, "team_1": {"score": 1},
                        "team_2": {"score": 0}}},
        ])
        match_id = match_archive.archive_match(
            oid=oid,
            final_state={"team_1": {"scores": {"set_1": 1}},
                         "team_2": {"scores": {"set_1": 0}}},
            customization={"Team 1 Name": "A", "Team 2 Name": "B"},
            started_at=explicit_start, sets_limit=3,
        )
        response = client.get(f"/match/{match_id}/report")
        # 300 s gap between the explicit anchor and the first rally.
        assert "+5:00" in response.text

    def test_started_at_uses_first_scoring_ts(self, client):
        # Real-flow archive: started_at == first-point ts (auto-arm).
        # The "Started" row in the match-facts table should render
        # that timestamp.
        import datetime as _dt
        base_ts = time.time() - 1000
        first_pt_ts = base_ts + 300
        oid = "trim-started"
        self._seed_audit(oid, [
            {"ts": base_ts, "action": "reset", "params": {},
             "result": {"current_set": 1, "team_1": {"score": 0},
                        "team_2": {"score": 0}}},
            {"ts": first_pt_ts, "action": "add_point",
             "params": {"team": 1, "undo": False},
             "result": {"current_set": 1, "team_1": {"score": 1},
                        "team_2": {"score": 0}}},
        ])
        match_id = match_archive.archive_match(
            oid=oid,
            final_state={"team_1": {"scores": {"set_1": 1}},
                         "team_2": {"scores": {"set_1": 0}}},
            customization={"Team 1 Name": "A", "Team 2 Name": "B"},
            started_at=first_pt_ts, sets_limit=3,
        )
        response = client.get(f"/match/{match_id}/report")
        first_pt_label = _dt.datetime.fromtimestamp(
            first_pt_ts, _dt.UTC,
        ).strftime("%Y-%m-%d %H:%M UTC")
        reset_label = _dt.datetime.fromtimestamp(
            base_ts, _dt.UTC,
        ).strftime("%Y-%m-%d %H:%M UTC")
        assert first_pt_label in response.text
        if first_pt_label != reset_label:
            assert response.text.count(reset_label) == 0

    def test_timeline_omits_pregame_actions(self, client):
        # Reset + a stray timeout before any point should both be
        # trimmed; only the first scored point survives in the timeline.
        oid = "trim-stray"
        base = time.time() - 3000
        self._seed_audit(oid, [
            {"ts": base, "action": "reset", "params": {},
             "result": {"current_set": 1, "team_1": {"score": 0},
                        "team_2": {"score": 0}}},
            {"ts": base + 30, "action": "add_timeout",
             "params": {"team": 1, "undo": False},
             "result": {"current_set": 1, "team_1": {"score": 0,
                                                     "timeouts": 1},
                        "team_2": {"score": 0, "timeouts": 0}}},
            {"ts": base + 90, "action": "add_point",
             "params": {"team": 1, "undo": False},
             "result": {"current_set": 1, "team_1": {"score": 1},
                        "team_2": {"score": 0}}},
        ])
        match_id = match_archive.archive_match(
            oid=oid,
            final_state={"team_1": {"scores": {"set_1": 1}},
                         "team_2": {"scores": {"set_1": 0}}},
            customization={"Team 1 Name": "A", "Team 2 Name": "B"},
            started_at=base + 90, sets_limit=3,
        )
        response = client.get(f"/match/{match_id}/report")
        # Pregame timeout/reset shouldn't appear in the timeline. The
        # action-label form ``Timeout — Team N`` is the timeline-row
        # marker; no other section uses that phrasing (set cards and
        # the head-to-head table say ``Timeouts``), so the substring
        # isn't load-bearing against any other label.
        assert "Timeout — Team" not in response.text
        # Phase 3 added a "Reset" entry to the timeline legend, so we
        # can no longer ban the bare ``>Reset<`` substring globally.
        # Pin the assertion to the chip-bearing ``<li>`` rendered for
        # an actual reset action — that's the only place a pregame
        # reset would surface in the timeline.
        assert 'class="timeline-li chip-reset' not in response.text
        assert "Point — Team 1" in response.text


class TestMatchReportTimeouts:
    """Timeouts are reported per set and per team, from the audit log.

    Each set card carries a ``Timeouts a–b`` fact (team 1 – team 2)
    when either team called one in that set and omits it otherwise,
    the head-to-head table totals them per team, and the lead chart
    marks every timeout with a dashed guide and a ``T`` glyph tagged
    with the calling team. The old inline ``25 (N)`` score suffix and
    the "Timeouts (final set)" summary row are both gone.
    """

    def _seed_audit(self, oid: str, records: list[dict]) -> None:
        write_audit_records(_sk(oid), records)

    def test_timeouts_are_attributed_to_their_team_and_set(self, client):
        # Set 1: team_1 took 2 timeouts; set 2: team_2 took 1; set 3:
        # neither team. The set cards must read "Timeouts 2–0" /
        # "Timeouts 0–1" / no timeouts fact accordingly, and the lead
        # chart must mark the three of them inside the right set's
        # stretch. Records must be appended in
        # chronological order — ``_trim_pregame`` indexes by FILE
        # position (not timestamp) when searching for the first
        # scoring action, so out-of-order seeding would silently drop
        # the timeouts that came after the seeded first add_point but
        # earlier in the file.
        base_ts = time.time() - 3000
        oid = "to-inline-1"
        records = []

        def _add(action, params, result, off):
            records.append({"ts": base_ts + off, "action": action,
                            "params": params, "result": result})

        # Set 1 — team_1 wins, with 2 timeouts. Two scoring records
        # per set so every set has a stretch of the lead chart for
        # its timeout markers to live in.
        _add("add_point", {"team": 1, "undo": False},
             {"current_set": 1,
              "team_1": {"score": 1}, "team_2": {"score": 0}}, off=5)
        _add("add_timeout", {"team": 1, "undo": False},
             {"current_set": 1,
              "team_1": {"score": 5, "timeouts": 1},
              "team_2": {"score": 3, "timeouts": 0}}, off=10)
        _add("add_point", {"team": 1, "undo": False},
             {"current_set": 1,
              "team_1": {"score": 25}, "team_2": {"score": 23}}, off=100)
        _add("add_timeout", {"team": 1, "undo": False},
             {"current_set": 1,
              "team_1": {"score": 18, "timeouts": 2},
              "team_2": {"score": 16, "timeouts": 0}}, off=120)
        # Set 2 — team_2 takes 1 timeout, between its two scoring
        # records.
        _add("add_point", {"team": 2, "undo": False},
             {"current_set": 2,
              "team_1": {"score": 0}, "team_2": {"score": 1}}, off=200)
        _add("add_timeout", {"team": 2, "undo": False},
             {"current_set": 2,
              "team_1": {"score": 12, "timeouts": 0},
              "team_2": {"score": 14, "timeouts": 1}}, off=300)
        _add("add_point", {"team": 2, "undo": False},
             {"current_set": 2,
              "team_1": {"score": 21}, "team_2": {"score": 25}}, off=400)
        # Set 3 — no timeouts on either side. Two scoring records to
        # confirm absence of timeout markers on a clean chart.
        _add("add_point", {"team": 1, "undo": False},
             {"current_set": 3,
              "team_1": {"score": 1}, "team_2": {"score": 0}}, off=600)
        _add("add_point", {"team": 1, "undo": False},
             {"current_set": 3,
              "team_1": {"score": 25}, "team_2": {"score": 19}}, off=700)
        self._seed_audit(oid, records)

        match_id = match_archive.archive_match(
            oid=oid,
            final_state={
                "current_set": 3,
                "team_1": {"sets": 2, "timeouts": 0,
                           "scores": {"set_1": 25, "set_2": 21,
                                      "set_3": 25}},
                "team_2": {"sets": 1, "timeouts": 0,
                           "scores": {"set_1": 23, "set_2": 25,
                                      "set_3": 19}},
            },
            customization={"Team 1 Name": "A", "Team 2 Name": "B"},
            winning_team=1, sets_limit=3, started_at=base_ts + 5,
        )
        body = client.get(f"/match/{match_id}/report").text

        cards = _set_cards(body)
        assert len(cards) == 3
        # team_1 took both of set 1's timeouts → "Timeouts 2–0"
        assert "<div><dt>Timeouts</dt><dd>2–0</dd></div>" in cards[0]
        # team_2 took set 2's only timeout → "Timeouts 0–1"
        assert "<div><dt>Timeouts</dt><dd>0–1</dd></div>" in cards[1]
        # A set without timeouts drops the fact instead of spelling
        # out a zero count.
        assert "<dt>Timeouts</dt>" not in cards[2]
        assert "0–0" not in cards[2]
        # The head-to-head table totals them per team.
        assert _h2h_rows(body)["Timeouts"] == ("2", "1")
        # The legacy renderings must be gone: the inline "25 (N)"
        # suffix, the "Timeouts (final set)" row and the
        # "Timeouts (T1/T2)" row with its ``N/M`` cells.
        assert "25 (2)" not in body
        assert "25 (1)" not in body
        assert "Timeouts (final set)" not in body
        assert "Timeouts (T1/T2)" not in body
        assert not re.search(r'<td>\d+/\d+</td>', body)

        # The lead chart picks up the timeouts as dashed-guide markers
        # with a ``T`` glyph, one pair per ``add_timeout``, each tagged
        # with the calling team: team-1 took 2 in set 1, team-2 took 1
        # in set 2 — three in total, in match order.
        guides = re.findall(
            r'<line class="set-chart-timeout" data-team="(\d+)" x1="([\d.]+)"',
            body,
        )
        glyphs = re.findall(
            r'<text class="set-chart-timeout-glyph" data-team="(\d+)"[^>]*>T</text>',
            body,
        )
        assert [team for team, _ in guides] == ["1", "1", "2"]
        assert glyphs == ["1", "1", "2"]
        # …and each one sits inside its own set's stretch of the chart:
        # the two dividers separate sets 1|2 and 2|3. (Set 1's second
        # timeout was logged after its last point, so it lands right on
        # the set's closing edge.)
        dividers = [
            float(x) for x in re.findall(
                r'<line class="chart-divider" x1="([\d.]+)"', body,
            )
        ]
        assert len(dividers) == 2
        xs = [float(x) for _, x in guides]
        assert xs[0] < xs[1] <= dividers[0]
        assert dividers[0] < xs[2] < dividers[1]
        # The chart legend explains the glyph.
        assert '<span class="tm">T</span>Timeout</span>' in body

    def test_undone_timeout_does_not_count(self, client):
        """An ``add_timeout`` that was undone must not contribute to
        the set card's ``Timeouts a–b`` fact, the head-to-head
        "Timeouts" row or the lead chart's markers. Regression: the
        per-set timeout count used to skip only records where
        ``params.undo`` is truthy, but the *forward* of an undone
        pair still slipped through. The report pipeline now feeds
        every reducer a ``_collapse_undos`` slice so the forward
        and the undo both disappear.
        """
        base_ts = time.time() - 1000
        oid = "to-undone-1"
        records = []

        def _add(action, params, result, off):
            records.append({"ts": base_ts + off, "action": action,
                            "params": params, "result": result})

        # Set 1: two scoring records ground the set so its card and
        # its stretch of the lead chart actually render; in between,
        # T1 takes a timeout and immediately undoes it. Expected: no
        # ``Timeouts`` fact on the set card AND no chart timeout
        # marker.
        _add("add_point", {"team": 1, "undo": False},
             {"current_set": 1,
              "team_1": {"score": 1}, "team_2": {"score": 0}}, off=5)
        _add("add_timeout", {"team": 1, "undo": False},
             {"current_set": 1,
              "team_1": {"score": 1, "timeouts": 1},
              "team_2": {"score": 0, "timeouts": 0}}, off=10)
        _add("add_timeout", {"team": 1, "undo": True},
             {"current_set": 1,
              "team_1": {"score": 1, "timeouts": 0},
              "team_2": {"score": 0, "timeouts": 0}}, off=15)
        _add("add_point", {"team": 1, "undo": False},
             {"current_set": 1,
              "team_1": {"score": 25}, "team_2": {"score": 23}}, off=100)
        # Set 2 grounding scores so the report has at least two sets
        # and the chart has a second stretch too.
        _add("add_point", {"team": 2, "undo": False},
             {"current_set": 2,
              "team_1": {"score": 1}, "team_2": {"score": 1}}, off=200)
        _add("add_point", {"team": 2, "undo": False},
             {"current_set": 2,
              "team_1": {"score": 23}, "team_2": {"score": 25}}, off=300)
        self._seed_audit(oid, records)

        match_id = match_archive.archive_match(
            oid=oid,
            final_state={
                "current_set": 2,
                "team_1": {"sets": 1, "timeouts": 0,
                           "scores": {"set_1": 25, "set_2": 0}},
                "team_2": {"sets": 0, "timeouts": 0,
                           "scores": {"set_1": 23, "set_2": 1}},
            },
            customization={"Team 1 Name": "A", "Team 2 Name": "B"},
            winning_team=1, sets_limit=3, started_at=base_ts + 5,
        )
        body = client.get(f"/match/{match_id}/report").text

        # The sections that would show a timeout are all on the page…
        cards = _set_cards(body)
        assert len(cards) == 2
        assert all('<dl class="set-facts">' in card for card in cards)
        assert body.count('class="momentum-chart"') == 1
        h2h = _h2h_rows(body)
        assert "Total points" in h2h
        # …and none of them counts the undone one: no ``Timeouts`` fact
        # on either set card, no head-to-head row (it only appears when
        # a team took at least one)…
        assert all("<dt>Timeouts</dt>" not in card for card in cards)
        assert "Timeouts" not in h2h
        # …no dashed guide / glyph on the chart, no legend entry for it…
        assert 'class="set-chart-timeout"' not in body
        assert 'class="set-chart-timeout-glyph"' not in body
        assert '<span class="tm">' not in body
        # …and neither half of the pair in the timeline.
        assert "Timeout — Team" not in body


class TestMatchReportEmptySets:
    """A best-of-3 ending 2-0 must not render a Set 3 chip / card."""

    def test_unplayed_trailing_sets_are_omitted(self, client):
        # Final state: set 1 won 25-22, set 2 won 25-19, set 3 untouched
        # (operator never reached the deciding set).
        match_id = match_archive.archive_match(
            oid="empty-3",
            final_state={
                "team_1": {"sets": 2, "scores": {"set_1": 25, "set_2": 25,
                                                 "set_3": 0}},
                "team_2": {"sets": 0, "scores": {"set_1": 22, "set_2": 19,
                                                 "set_3": 0}},
            },
            customization={"Team 1 Name": "A", "Team 2 Name": "B"},
            winning_team=1, sets_limit=3,
        )
        response = client.get(f"/match/{match_id}/report")
        # The hero's per-set chips (like the set cards and timeline
        # groups) are labelled "Set N"; with set 3 omitted, the
        # substring shouldn't appear at all in the page.
        assert re.findall(r'<span class="lbl">([^<]*)</span>', response.text) \
            == ["Set 1", "Set 2"]
        assert "Set 3" not in response.text
        # The "Best of 3" rule still appears — that's the match
        # configuration, not the played-set count.
        assert "Best of 3" in response.text

    def test_full_three_sets_still_render_when_played(self, client):
        # Best-of-3 going to a deciding set — every set chip must
        # still render (this is the regression guard for the opt-in
        # trimming).
        match_id = match_archive.archive_match(
            oid="empty-full",
            final_state={
                "team_1": {"sets": 2, "scores": {"set_1": 25, "set_2": 22,
                                                 "set_3": 15}},
                "team_2": {"sets": 1, "scores": {"set_1": 22, "set_2": 25,
                                                 "set_3": 13}},
            },
            customization={"Team 1 Name": "A", "Team 2 Name": "B"},
            winning_team=1, sets_limit=3,
        )
        response = client.get(f"/match/{match_id}/report")
        assert re.findall(r'<span class="lbl">([^<]*)</span>', response.text) \
            == ["Set 1", "Set 2", "Set 3"]

    def test_empty_match_paints_no_empty_set_frames(self, client):
        # ``_played_set_count`` returns 1 (not ``sets_limit``) when the
        # archive has no scoring data — otherwise a fresh-archive
        # snapshot would paint 3 or 5 empty frames. On the page even
        # that single frame is dropped: a 0–0 set earns no chip, so the
        # hero shows the 0–0 sets score alone.
        from app.match_report.stats import _played_set_count

        final_state = {
            "team_1": {"sets": 0, "scores": {"set_1": 0, "set_2": 0,
                                             "set_3": 0}},
            "team_2": {"sets": 0, "scores": {"set_1": 0, "set_2": 0,
                                             "set_3": 0}},
        }
        assert _played_set_count(final_state, 3) == 1
        match_id = match_archive.archive_match(
            oid="empty-fresh",
            final_state=final_state,
            customization={"Team 1 Name": "A", "Team 2 Name": "B"},
            winning_team=None, sets_limit=3,
        )
        response = client.get(f"/match/{match_id}/report")
        assert response.status_code == 200
        body = response.text
        assert (
            '<div class="hscore"><span class="">0</span>'
            '<span class="dash">–</span><span class="">0</span></div>'
        ) in body
        assert '<ol class="set-chips">' not in body
        assert _set_cards(body) == []
        for label in ("Set 1", "Set 2", "Set 3"):
            assert label not in body
        # The match rule is still stated.
        assert "Best of 3" in body

    def test_played_set_count_clamps_to_sets_limit(self, client):
        # Defensive: a snapshot reporting set-4 scores in a best-of-3
        # match (data-corruption / mode-change scenario) shouldn't
        # render past the formal limit either, otherwise we'd paint a
        # column the rules don't allow.
        match_id = match_archive.archive_match(
            oid="empty-overrun",
            final_state={
                "team_1": {"sets": 0, "scores": {"set_1": 25, "set_2": 0,
                                                 "set_3": 0, "set_4": 25}},
                "team_2": {"sets": 0, "scores": {"set_1": 22, "set_2": 0,
                                                 "set_3": 0, "set_4": 19}},
            },
            customization={"Team 1 Name": "A", "Team 2 Name": "B"},
            winning_team=1, sets_limit=3,
        )
        response = client.get(f"/match/{match_id}/report")
        assert "Set 4" not in response.text

    def test_team_name_with_ampersand_is_not_double_escaped(self, client):
        # Regression: ``A & B`` was being html.escape'd twice — once
        # into ``match_label`` and again into ``title`` — so it ended
        # up reading ``A &amp;amp; B`` in the browser tab. The label
        # is now raw end-to-end and only escaped at insertion sites.
        match_id = match_archive.archive_match(
            oid="amp-1",
            final_state={"team_1": {"sets": 0}, "team_2": {"sets": 0}},
            customization={"Team 1 Name": "A & B", "Team 2 Name": "C"},
            winning_team=1,
            sets_limit=3,
        )
        response = client.get(f"/match/{match_id}/report")
        assert response.status_code == 200
        assert "&amp;amp;" not in response.text
        # The expected single-pass escape: literal ``&`` becomes
        # ``&amp;`` exactly once in both ``<title>`` and ``<h1>``.
        assert response.text.count("A &amp; B") >= 2

    def test_team_name_html_escaped(self, client):
        action_log.append("rep-xss", "add_point",
                          {"team": 1, "undo": False}, {})
        match_id = match_archive.archive_match(
            oid="rep-xss",
            final_state={"team_1": {"sets": 0}, "team_2": {"sets": 0}},
            customization={"Team 1 Name": "<script>alert(1)</script>"},
            winning_team=1,
            sets_limit=3,
        )
        response = client.get(f"/match/{match_id}/report")
        assert response.status_code == 200
        assert "<script>alert(1)</script>" not in response.text
        assert "&lt;script&gt;" in response.text

    def test_color_injection_falls_back_to_default(self, client):
        """Malformed customization colours must not flow into CSS verbatim.

        ``_HEX_COLOR_RE`` only accepts ``#RGB`` / ``#RRGGBB``. Anything
        else (right length, wrong characters; CSS-breaking content) is
        replaced by the team's default.
        """
        match_id = match_archive.archive_match(
            oid="rep-css",
            final_state={"team_1": {"sets": 0}, "team_2": {"sets": 0}},
            customization={
                "Color 1": "#a;}b",          # length 5 — rejected
                "Color 2": "#zzz",           # length 4, non-hex — rejected
                "Text Color 1": "red; }",    # not a hex string — rejected
            },
            winning_team=1,
            sets_limit=3,
        )
        response = client.get(f"/match/{match_id}/report")
        assert response.status_code == 200
        # Defaults (team 1 background) appear in the CSS.
        assert "#0047AB" in response.text
        assert "#E21836" in response.text
        # Malformed values do not.
        assert "#a;}b" not in response.text
        assert "#zzz" not in response.text
        assert "red; }" not in response.text


class TestMatchReportAuth:
    """Cookie-owner / signed-URL / public access for /match/{id}/report."""

    def _seed(self, oid="auth-1"):
        match_id = match_archive.archive_match(
            oid=oid,
            final_state={"team_1": {"sets": 3}, "team_2": {"sets": 0}},
            customization={"Team 1 Name": "Home", "Team 2 Name": "Away"},
            winning_team=1, sets_limit=3,
        )
        assert match_id is not None
        return match_id

    def test_public_mode_allows_anyone(self, monkeypatch):
        monkeypatch.setenv("MATCH_REPORT_PUBLIC", "true")
        app = FastAPI()
        app.include_router(match_report_router)
        c = TestClient(app)
        match_id = self._seed("pub")
        assert c.get(f"/match/{match_id}/report").status_code == 200

    def test_non_public_without_cookie_is_401(self, monkeypatch):
        monkeypatch.delenv("MATCH_REPORT_PUBLIC", raising=False)
        app = FastAPI()
        app.include_router(match_report_router)
        c = TestClient(app)
        match_id = self._seed("priv")
        assert c.get(f"/match/{match_id}/report").status_code == 401

    def test_signed_url_allows_access(self, monkeypatch):
        monkeypatch.delenv("MATCH_REPORT_PUBLIC", raising=False)
        monkeypatch.setenv("SESSION_SECRET", "test-signing-secret")
        from app.match_report_signing import make_signed_query
        app = FastAPI()
        app.include_router(match_report_router)
        c = TestClient(app)
        match_id = self._seed("signed")
        sq = make_signed_query(match_id)
        assert c.get(f"/match/{match_id}/report?exp={sq['exp']}&sig={sq['sig']}").status_code == 200
        # A tampered signature is rejected.
        assert c.get(f"/match/{match_id}/report?exp={sq['exp']}&sig=deadbeef").status_code == 401

    def test_owner_cookie_allows_access(self, monkeypatch):
        monkeypatch.delenv("MATCH_REPORT_PUBLIC", raising=False)
        from app.bootstrap import create_app
        c = TestClient(create_app())
        # The autouse _reporter_user fixture created "reporter"; sign in so the
        # cookie identifies the report's owner.
        assert c.post(
            "/api/v1/auth/login",
            json={"username": "reporter", "password": "password123"},
        ).status_code == 200
        match_id = self._seed("owned")
        assert c.get(f"/match/{match_id}/report").status_code == 200

    def test_non_owner_cookie_is_401(self, db_session, monkeypatch):
        monkeypatch.delenv("MATCH_REPORT_PUBLIC", raising=False)
        from app.auth import service
        from app.bootstrap import create_app
        service.create_user(db_session, username="intruder", password="password123")
        db_session.commit()
        c = TestClient(create_app())
        c.post("/api/v1/auth/login", json={"username": "intruder", "password": "password123"})
        match_id = self._seed("owned-by-reporter")
        assert c.get(f"/match/{match_id}/report").status_code == 401


class TestPointTypeBreakdown:
    """Per-point classification breakdown in stats + its report section.

    The opt-in scouting tags feed the "How the points were won"
    section: one block per team with a count and share per point type
    and, under it, the tagged causes of the opponent errors that team
    profited from.
    """

    @staticmethod
    def _point(team, score_pair, *, point_type=None, error_type=None, ts=1.0):
        params = {"team": team, "undo": False}
        if point_type:
            params["point_type"] = point_type
        if error_type:
            params["error_type"] = error_type
        return {
            "ts": ts,
            "action": "add_point",
            "params": params,
            "result": {
                "current_set": 1,
                "team_1": {"score": score_pair[0]},
                "team_2": {"score": score_pair[1]},
                "serve": "A" if team == 1 else "B",
            },
        }

    def test_compute_stats_tallies_types_and_errors(self):
        from app.match_report import _compute_stats

        audit = [
            self._point(1, (1, 0), point_type="ace", ts=1.0),
            self._point(1, (2, 0), point_type="kill", ts=2.0),
            self._point(1, (3, 0), point_type="opp_error",
                        error_type="serve_error", ts=3.0),
            self._point(2, (3, 1), point_type="block", ts=4.0),
        ]
        stats = _compute_stats(audit)
        assert stats["point_types"][1] == {
            "ace": 1, "kill": 1, "block": 0, "opp_error": 1,
        }
        assert stats["point_types"][2]["block"] == 1
        assert stats["error_types"][1]["serve_error"] == 1
        # Per-team totals back the composition percentages.
        assert stats["total_points_by_team"] == {1: 3, 2: 1}

    def test_point_types_section_shows_percentages(self):
        from app.match_report.sections import render_point_types

        # Team 1 wins 4 points: 1 ace + 3 kills → ace = 25%, kill = 75%.
        audit = [
            self._point(1, (1, 0), point_type="ace", ts=1.0),
            self._point(1, (2, 0), point_type="kill", ts=2.0),
            self._point(1, (3, 0), point_type="kill", ts=3.0),
            self._point(1, (4, 0), point_type="kill", ts=4.0),
        ]
        blocks = _pt_team_blocks(render_point_types(_report_data(audit)))
        # Beta won nothing, so only Alpha gets a block.
        assert list(blocks) == ["Alpha"]
        alpha = blocks["Alpha"]
        assert 'Aces: <b>1</b> <span class="dim">(25%)</span>' in alpha
        assert 'Kills: <b>3</b> <span class="dim">(75%)</span>' in alpha
        # Every point was tagged and no other type occurred: nothing
        # else is listed, and the bar splits 3 : 1.
        assert alpha.count("<li>") == 2
        assert '<span class="seg pt-kill" style="flex-grow:3"></span>' in alpha
        assert '<span class="seg pt-ace" style="flex-grow:1"></span>' in alpha

    def test_error_causes_are_attributed_to_the_faulting_team(self):
        from app.match_report.sections import render_point_types

        # Team 1 wins 3 points off team 2's faults (2 serve, 1 net);
        # team 2 wins 1 clean point. So the 3 errors are Beta's.
        audit = [
            self._point(1, (1, 0), point_type="opp_error",
                        error_type="serve_error", ts=1.0),
            self._point(1, (2, 0), point_type="opp_error",
                        error_type="serve_error", ts=2.0),
            self._point(1, (3, 0), point_type="opp_error",
                        error_type="net_fault", ts=3.0),
            self._point(2, (3, 1), point_type="kill", ts=4.0),
        ]
        blocks = _pt_team_blocks(render_point_types(_report_data(audit)))
        assert list(blocks) == ["Alpha", "Beta"]
        # Beta (team 2) gave away the 3 points, so they show up as
        # *opponent* errors in Alpha's block — all 3 of Alpha's 3
        # points (100%) — with the cause breakdown right under it.
        alpha = blocks["Alpha"]
        assert (
            'Opponent errors: <b>3</b> <span class="dim">(100%)</span>'
        ) in alpha
        assert (
            '<p class="pt-causes">Serve errors: 2 · Net faults: 1</p>'
        ) in alpha
        # Alpha committed no faults → Beta's block lists its one kill,
        # no opponent errors and no causes line.
        beta = blocks["Beta"]
        assert 'Kills: <b>1</b> <span class="dim">(100%)</span>' in beta
        assert "Opponent errors" not in beta
        assert "pt-causes" not in beta

    def test_point_types_section_is_localized(self):
        from app.match_report.sections import render_point_types

        audit = [
            self._point(1, (1, 0), point_type="ace", ts=1.0),
            self._point(1, (2, 0), point_type="opp_error",
                        error_type="net_fault", ts=2.0),
        ]
        html_en = render_point_types(_report_data(audit))
        assert "<h2>How the points were won</h2>" in html_en
        assert "Aces: <b>1</b>" in html_en
        assert "Opponent errors: <b>1</b>" in html_en
        # Error cause detail.
        assert '<p class="pt-causes">Net faults: 1</p>' in html_en
        # Locale labels resolve (Spanish heading, types and causes).
        html_es = render_point_types(_report_data(audit, locale="es"))
        assert "<h2>Cómo se ganaron los puntos</h2>" in html_es
        assert "Saques directos: <b>1</b>" in html_es
        assert '<p class="pt-causes">Faltas de red: 1</p>' in html_es
        assert "How the points were won" not in html_es
        assert "Aces" not in html_es

    def test_untyped_match_renders_no_point_types_section(self, client):
        from app.match_report.sections import render_point_types

        audit = [
            self._point(1, (1, 0), ts=1.0),
            self._point(2, (1, 1), ts=2.0),
        ]
        data = _report_data(audit)
        # The other sections have a point log to work with…
        assert data.has_point_log
        # …but without tags there is nothing to break down.
        assert render_point_types(data) == ""

        # Same through the full page: the section is omitted entirely.
        write_audit_records(_sk("pt-untyped"), audit)
        match_id = match_archive.archive_match(
            oid="pt-untyped",
            final_state={"team_1": {"scores": {"set_1": 1}},
                         "team_2": {"scores": {"set_1": 1}}},
            customization={"Team 1 Name": "Alpha", "Team 2 Name": "Beta"},
            sets_limit=3,
        )
        body = client.get(f"/match/{match_id}/report").text
        assert "<h2>Head to head</h2>" in body
        assert "How the points were won" not in body
        assert 'class="pt-team"' not in body


class TestServeReceiveBreakdown:
    """Serve/receive attribution walk + its head-to-head rows.

    The server of rally N is the ``result.serve`` snapshot of record
    N-1 (post-action serve follows the rally winner), seeded for the
    very first rally from the pregame slice. The report shows the
    split as two head-to-head rows: "Points on serve" (rallies won on
    one's own serve) and "Reception efficiency" (share of the
    opponent's serves won back). Both rows need each team to have
    served at least once.
    """

    # Reuse the realistic record builder — its results already carry
    # the winner-serves-next snapshot.
    _point = staticmethod(TestPointTypeBreakdown._point)

    @staticmethod
    def _serve_change(serve: str, *, ts: float) -> dict:
        return {
            "ts": ts,
            "action": "change_serve",
            "params": {"team": 1 if serve == "A" else 2},
            "result": {
                "current_set": 1,
                "team_1": {"score": 0},
                "team_2": {"score": 0},
                "serve": serve,
            },
        }

    def test_points_attributed_by_previous_records_serve(self):
        from app.match_report_stats import _serve_receive_summary

        # Seeded: team 1 serves rally 1 and wins it (hold), serves
        # rally 2 and loses it (team 2 side-out), then team 2 serves
        # rally 3 and wins it (hold).
        audit = [
            self._point(1, (1, 0), ts=1.0),   # server: seed (1) → won
            self._point(2, (1, 1), ts=2.0),   # server: 1 → lost (side-out)
            self._point(2, (1, 2), ts=3.0),   # server: 2 → won
        ]
        out = _serve_receive_summary(audit, initial_serve=1)
        assert out[1] == {"served": 2, "won": 1}
        assert out[2] == {"served": 1, "won": 1}

    def test_unseeded_first_point_excluded_from_totals(self):
        from app.match_report_stats import _serve_receive_summary

        audit = [
            self._point(1, (1, 0), ts=1.0),   # server unknown → skipped
            self._point(1, (2, 0), ts=2.0),   # server: 1 (from record 1)
        ]
        out = _serve_receive_summary(audit)
        assert out[1] == {"served": 1, "won": 1}
        assert out[2] == {"served": 0, "won": 0}

    def test_initial_serve_seeded_from_pregame_change_serve(self):
        from app.match_report_stats import _initial_serve_from_pregame

        raw = [
            self._serve_change("B", ts=1.0),
            self._point(1, (1, 0), ts=2.0),
        ]
        assert _initial_serve_from_pregame(raw) == 2

    def test_pregame_serve_none_clears_the_seed(self):
        from app.match_report_stats import _initial_serve_from_pregame

        # The reset's ``serve: "None"`` supersedes the earlier
        # assignment — resurrecting it would guess.
        raw = [
            self._serve_change("A", ts=1.0),
            {"ts": 2.0, "action": "reset", "params": {},
             "result": {"current_set": 1, "team_1": {"score": 0},
                        "team_2": {"score": 0}, "serve": "None"}},
            self._point(1, (1, 0), ts=3.0),
        ]
        assert _initial_serve_from_pregame(raw) is None

    def test_no_scoring_action_yields_no_seed(self):
        from app.match_report_stats import _initial_serve_from_pregame

        assert _initial_serve_from_pregame([]) is None
        assert _initial_serve_from_pregame(
            [self._serve_change("A", ts=1.0)],
        ) is None

    def test_undo_records_do_not_move_counters_or_tracker(self):
        from app.match_report_stats import _serve_receive_summary

        # Uncollapsed log (live-style): the undo record must neither
        # count as a rally nor update the serve tracker.
        undo = self._point(2, (1, 0), ts=3.0)
        undo["params"]["undo"] = True
        audit = [
            self._point(1, (1, 0), ts=1.0),
            self._point(2, (1, 1), ts=2.0),
            undo,
            self._point(1, (2, 1), ts=4.0),  # server: 2 (not the undo's B)
        ]
        out = _serve_receive_summary(audit, initial_serve=1)
        assert out[1] == {"served": 2, "won": 1}
        assert out[2] == {"served": 1, "won": 0}

    def test_legacy_log_without_serve_renders_no_serve_rows(self):
        from app.match_report.sections import render_head_to_head

        audit = []
        for i, team in enumerate((1, 2, 1), start=1):
            record = self._point(team, (i, 0), ts=float(i))
            del record["result"]["serve"]
            audit.append(record)
        data = _report_data(audit)
        assert data.stats["serve_receive"][1] == {"served": 0, "won": 0}
        assert data.stats["serve_receive"][2] == {"served": 0, "won": 0}
        rows = _h2h_rows(render_head_to_head(data))
        # The table itself renders from the point log…
        assert "Total points" in rows
        assert "Best run" in rows
        # …but the serve stats, which need a known server, are skipped.
        assert "Points on serve" not in rows
        assert "Reception efficiency" not in rows

    def test_rows_render_with_names_and_percentages(self):
        from app.match_report.sections import render_head_to_head

        # Team 2 serves the opening rally and loses it; team 1 then
        # serves and wins both of its rallies. Alpha: 2 of 2 on serve,
        # and it won back team 2's only serve (100%); Beta: no point
        # on its own serve and 0 side-outs of 2 receives (0%).
        audit = [
            self._point(1, (1, 0), ts=1.0),
            self._point(1, (2, 0), ts=2.0),
            self._point(1, (3, 0), ts=3.0),
        ]
        data = _report_data(audit, initial_serve=2)
        assert data.stats["serve_receive"][1] == {"served": 2, "won": 2}
        assert data.stats["serve_receive"][2] == {"served": 1, "won": 0}
        html = render_head_to_head(data)
        # The columns are headed by the team names, team 1 first.
        assert '<th scope="col" class="h2h-team t1">Alpha</th>' in html
        assert '<th scope="col" class="h2h-team t2">Beta</th>' in html
        rows = _h2h_rows(html)
        assert rows["Points on serve"] == ("2", "0")
        assert rows["Reception efficiency"] == ("100%", "0%")

    def test_report_route_renders_serve_rows_from_pregame_seed(self, client):
        # End-to-end through the archive: pregame serve assignment →
        # trimmed report still attributes the first rally.
        seeder = TestMatchReportPregameTrim()
        base_ts = time.time() - 1000
        oid = "serve-route-1"
        seeder._seed_audit(oid, [
            self._serve_change("A", ts=base_ts),
            self._point(1, (1, 0), ts=base_ts + 10),
            self._point(2, (1, 1), ts=base_ts + 40),
            self._point(1, (2, 1), ts=base_ts + 70),
        ])
        match_id = match_archive.archive_match(
            oid=oid,
            final_state={"team_1": {"scores": {"set_1": 2}},
                         "team_2": {"scores": {"set_1": 1}}},
            customization={"Team 1 Name": "Alpha", "Team 2 Name": "Beta"},
            started_at=base_ts + 10, sets_limit=3,
        )
        response = client.get(f"/match/{match_id}/report")
        assert response.status_code == 200
        # The first two rallies were served by team 1 (seed, then
        # hold); team 2 served the third and lost it. Alpha: 1 of 2 on
        # serve, and it won back team 2's one serve (100%); Beta: 0 of
        # 1 on serve, 1 side-out of 2 receives (50%). Without the
        # pregame seed the first rally would have no server and Alpha
        # would read 0 on serve, Beta 100% in reception.
        rows = _h2h_rows(response.text)
        assert rows["Points on serve"] == ("1", "0")
        assert rows["Reception efficiency"] == ("100%", "50%")

    def test_localized_row_labels(self):
        from app.match_report.sections import render_head_to_head

        audit = [
            self._point(1, (1, 0), ts=1.0),
            self._point(1, (2, 0), ts=2.0),
        ]
        html = render_head_to_head(
            _report_data(audit, locale="es", initial_serve=2),
        )
        rows = _h2h_rows(html)
        assert "Puntos con saque" in rows
        assert "Eficacia en recepción" in rows
        assert "<h2>Cara a cara</h2>" in html
        assert "Points on serve" not in html
        assert "Reception efficiency" not in html


class TestBiggestLeadHighlight:
    """Largest score gap either team opened, as a highlight card.

    Threshold mirrors the set-win comeback floor (>= 5): a lead is
    the other team's deficit, so the two cards should agree on what
    counts as noteworthy.
    """

    # Reuse the running-score seeder / card extractor from the
    # comeback suite — the data shape is identical.
    _seed = TestMatchReportComebacks._seed
    _archive = TestMatchReportComebacks._archive
    _highlight_card = staticmethod(_highlight_card)

    def test_lead_below_5_is_suppressed(self, client):
        # Team 1 never leads by more than 4.
        scores = [(1, 0), (2, 0), (3, 0), (4, 0), (4, 1)]
        oid = "lead-small"
        self._seed(oid, [scores])
        match_id = self._archive(oid, winning_team=1)
        body = client.get(f"/match/{match_id}/report").text
        # The other key-moment cards still render (4-point streak), so
        # the grid is there to look in. Match the card label, not the
        # bare phrase: the head-to-head table has a "Biggest lead" row
        # of its own for matches with a point-by-point log.
        assert '<div class="label">Longest scoring streak</div>' in body
        assert '<div class="label">Biggest lead</div>' not in body

    def test_lead_at_5_renders_with_team_and_set(self, client):
        # Team 1 opens a 5-0 gap and the margin never grows past 5.
        scores = [(1, 0), (2, 0), (3, 0), (4, 0), (5, 0), (5, 1), (6, 1)]
        oid = "lead-five"
        self._seed(oid, [scores])
        match_id = self._archive(oid, winning_team=1)
        body = client.get(f"/match/{match_id}/report").text
        card = self._highlight_card(body, "Biggest lead")
        assert "led by 5 in set 1" in card
        assert "Alpha" in card

    def test_lead_tie_renders_tie_message(self, client):
        # Team 1 leads 5-0; team 2 storms back to lead 5-10 — both
        # peak at +5, so the card must not pick a side.
        scores = [(1, 0), (2, 0), (3, 0), (4, 0), (5, 0)] + [
            (5, n) for n in range(1, 11)
        ]
        oid = "lead-tie"
        self._seed(oid, [scores])
        match_id = self._archive(oid, winning_team=2)
        body = client.get(f"/match/{match_id}/report").text
        card = self._highlight_card(body, "Biggest lead")
        assert "Tied between both teams" in card

    def test_lead_recorded_when_no_comeback_qualifies(self):
        from app.match_report import _compute_stats

        # A one-sided 25-10 set: no comeback story at all, but a
        # 15-point lead worth surfacing.
        audit = []
        s1 = s2 = 0
        ts = 1.0
        while s1 < 25 or s2 < 10:
            team = 1 if (s1 < 25 and (s2 >= 10 or (s1 + s2) % 3 != 2)) else 2
            s1, s2 = (s1 + 1, s2) if team == 1 else (s1, s2 + 1)
            audit.append({
                "ts": ts, "action": "add_point",
                "params": {"team": team, "undo": False},
                "result": {"current_set": 1, "score_set": 1,
                           "team_1": {"score": s1}, "team_2": {"score": s2}},
            })
            ts += 30.0
        stats = _compute_stats(audit)
        assert stats["biggest_lead"][1] == {"lead": 15, "set": 1}
        assert stats["biggest_lead"][2] == {"lead": 0, "set": None}
        assert stats["set_win_comeback"][1]["deficit"] == 0


class TestMatchReportWinner:
    """Winner badge in the hero + emphasised set-winner scores."""

    def test_winner_badge_on_winning_team_only(self, client, archived_match):
        body = client.get(f"/match/{archived_match}/report").text
        assert body.count('class="winner-badge"') == 1
        # The badge sits inside the team-1 column of the hero: after
        # the (``won``-flagged) t1 div opens and before the big sets
        # score that separates the two teams.
        badge_at = body.index('class="winner-badge"')
        assert body.index('<div class="hteam t1 won">') < badge_at
        assert badge_at < body.index('<div class="hscore">')
        assert "</span> Winner</div>" in body
        # The loser's column carries neither the flag nor a badge.
        assert '<div class="hteam t2">' in body
        assert '<div class="hteam t2 won">' not in body
        # The sets score emphasises the winner's side the same way.
        assert (
            '<div class="hscore"><span class="won">3</span>'
            '<span class="dash">–</span><span class="">1</span></div>'
        ) in body

    def test_no_badge_when_winning_team_missing(self, client):
        match_id = match_archive.archive_match(
            oid="win-none",
            final_state={"team_1": {"scores": {"set_1": 10}},
                         "team_2": {"scores": {"set_1": 8}}},
            customization={"Team 1 Name": "A", "Team 2 Name": "B"},
            sets_limit=3,
        )
        body = client.get(f"/match/{match_id}/report").text
        assert 'class="winner-badge"' not in body
        # No team column or sets score is flagged as the winner's.
        assert '<div class="hteam t1">' in body
        assert '<div class="hteam t2">' in body
        assert 'class="won"' not in body

    def test_winning_set_scores_are_bold(self, client, archived_match):
        body = client.get(f"/match/{archived_match}/report").text
        # Sets 1/3/4 went to team 1 (25-18, 25-22, 25-21); set 2 to
        # team 2 (18-25). Each per-set chip marks the set winner's
        # score ``set-won`` (bold via ``.set-chips .set-won``); the
        # losing scores stay in plain spans.
        assert body.count('<span class="set-won">25</span>') == 4
        assert '<span class="set-won">18</span>' not in body
        assert '<span class="set-won">21</span>' not in body
        assert '<span class="">18</span>' in body
        assert "font-weight: 800" in _css_rule(body, ".set-chips .set-won")
        # The chip itself is flagged with the set winner (``w1`` /
        # ``w2``), in set order, and the winner's score is on its side.
        assert re.findall(r'<li class="(w[12]?)"><span class="lbl">', body) \
            == ["w1", "w2", "w1", "w1"]
        assert (
            '<span class="sc"><span class="set-won">25</span>–'
            '<span class="">18</span></span>'
        ) in body
        assert (
            '<span class="sc"><span class="">18</span>–'
            '<span class="set-won">25</span></span>'
        ) in body

    def test_tied_set_scores_not_bold(self, client):
        match_id = match_archive.archive_match(
            oid="win-tie",
            final_state={"team_1": {"scores": {"set_1": 12}},
                         "team_2": {"scores": {"set_1": 12}}},
            customization={"Team 1 Name": "A", "Team 2 Name": "B"},
            winning_team=1,
            sets_limit=3,
        )
        body = client.get(f"/match/{match_id}/report").text
        # The 12–12 set gets its chip, but neither score is marked and
        # the chip is flagged for neither team.
        assert (
            '<ol class="set-chips"><li class=""><span class="lbl">Set 1</span>'
            '<span class="sc"><span class="">12</span>–'
            '<span class="">12</span></span></li></ol>'
        ) in body
        assert 'class="set-won"' not in body

    def test_badge_is_localized(self, client, archived_match):
        body = client.get(f"/match/{archived_match}/report?lang=es").text
        assert "Ganador" in body
        assert ">Winner<" not in body


class TestMatchReportCsv:
    """/match/{id}/report.csv — point-log export behind the same ladder."""

    HEADER = ("ts_utc,rel_time_s,set,action,team,point_type,error_type,"
              "score_t1,score_t2,sets_t1,sets_t2,serve_after")

    @staticmethod
    def _rows(text: str) -> list[str]:
        return text.lstrip("\ufeff").strip().splitlines()

    def test_media_type_and_attachment_disposition(self, client, rich_match):
        response = client.get(f"/match/{rich_match}/report.csv")
        assert response.status_code == 200
        assert response.headers["content-type"].startswith("text/csv")
        disposition = response.headers["content-disposition"]
        assert disposition.startswith('attachment; filename="match-report-')
        assert disposition.endswith('.csv"')
        assert "alpha" in disposition and "bravo" in disposition
        # Excel-friendly BOM prefix.
        assert response.text.startswith("\ufeff")

    def test_header_row_matches_columns(self, client, rich_match):
        rows = self._rows(client.get(f"/match/{rich_match}/report.csv").text)
        assert rows[0] == self.HEADER

    def test_rows_come_from_collapsed_trimmed_slice(self, client, rich_match):
        # ``rich_match`` seeds 17 audit records including one undo
        # pair; the collapse drops both halves, leaving 15 — the same
        # count the HTML report's "Audit entries" cell shows.
        rows = self._rows(client.get(f"/match/{rich_match}/report.csv").text)
        assert len(rows) == 1 + 15
        first = rows[1].split(",")
        assert first[1] == "0"            # rel_time_s anchored at start
        assert first[2] == "1"            # set 1
        assert first[3] == "add_point"
        assert first[4] == "1"            # team 1 scored
        assert first[7] == "1" and first[8] == "0"  # running score 1-0
        assert first[11] == "1"           # serve after → team 1
        # The undone 5-3 running score never appears in any row.
        assert not any(
            row.split(",")[7:9] == ["5", "3"] for row in rows[1:]
        )

    def test_empty_match_yields_header_only(self, client):
        match_id = match_archive.archive_match(
            oid="csv-empty",
            final_state={"team_1": {}, "team_2": {}},
            customization={},
            sets_limit=3,
        )
        rows = self._rows(client.get(f"/match/{match_id}/report.csv").text)
        assert rows == [self.HEADER]

    def test_toolbar_anchor_plain_when_no_capability_params(
        self, client, rich_match,
    ):
        body = client.get(f"/match/{rich_match}/report").text
        assert f'href="/match/{rich_match}/report.csv"' in body
        assert "Download CSV" in body

    def test_gated_without_credentials_is_401(self, monkeypatch):
        monkeypatch.delenv("MATCH_REPORT_PUBLIC", raising=False)
        app = FastAPI()
        app.include_router(match_report_router)
        c = TestClient(app)
        match_id = match_archive.archive_match(
            oid="csv-priv",
            final_state={"team_1": {"sets": 1}, "team_2": {"sets": 0}},
            customization={}, sets_limit=3,
        )
        assert c.get(f"/match/{match_id}/report.csv").status_code == 401

    def test_signed_report_params_open_the_csv_and_the_anchor_carries_them(
        self, monkeypatch,
    ):
        monkeypatch.delenv("MATCH_REPORT_PUBLIC", raising=False)
        monkeypatch.setenv("SESSION_SECRET", "test-signing-secret")
        from app.match_report_signing import make_signed_query
        app = FastAPI()
        app.include_router(match_report_router)
        c = TestClient(app)
        match_id = match_archive.archive_match(
            oid="csv-signed",
            final_state={"team_1": {"sets": 1}, "team_2": {"sets": 0}},
            customization={}, sets_limit=3,
        )
        sq = make_signed_query(match_id)
        signed = f"exp={sq['exp']}&sig={sq['sig']}"
        # The signature covers match_id|exp only, so the report's
        # capability params open the CSV route too.
        assert c.get(f"/match/{match_id}/report.csv?{signed}").status_code == 200
        assert c.get(f"/match/{match_id}/report.csv?exp={sq['exp']}&sig=deadbeef").status_code == 401
        # And the HTML toolbar link forwards them so the download
        # works for signed-URL readers.
        body = c.get(f"/match/{match_id}/report?{signed}").text
        assert f'href="/match/{match_id}/report.csv?exp={sq["exp"]}&amp;sig={sq["sig"]}"' in body

    def test_owner_cookie_allows_csv(self, monkeypatch):
        monkeypatch.delenv("MATCH_REPORT_PUBLIC", raising=False)
        from app.bootstrap import create_app
        c = TestClient(create_app())
        assert c.post(
            "/api/v1/auth/login",
            json={"username": "reporter", "password": "password123"},
        ).status_code == 200
        match_id = match_archive.archive_match(
            oid="csv-owned",
            final_state={"team_1": {"sets": 1}, "team_2": {"sets": 0}},
            customization={}, sets_limit=3,
        )
        assert c.get(f"/match/{match_id}/report.csv").status_code == 200


class TestMatchReportOpenGraph:
    """Open Graph / Twitter meta so shared links unfurl usefully."""

    def test_og_title_matches_page_title(self, client, archived_match):
        body = client.get(f"/match/{archived_match}/report").text
        title = "Match report — Thunder Wolves 3 – 1 Solar Hawks"
        assert f"<title>{title}</title>" in body
        assert f'<meta property="og:title" content="{title}">' in body
        assert '<meta property="og:type" content="website">' in body
        assert '<meta name="twitter:card" content="summary">' in body

    def test_og_description_contains_set_scores_and_date(
        self, client, archived_match,
    ):
        body = client.get(f"/match/{archived_match}/report").text
        marker = body.index('property="og:description"')
        content = body[marker:body.index(">", marker)]
        assert "25–18, 18–25, 25–22, 25–21" in content
        assert "UTC" in content  # the ended date rides along

    def test_og_values_are_escaped(self, client):
        match_id = match_archive.archive_match(
            oid="og-escape",
            final_state={"team_1": {"scores": {"set_1": 25}},
                         "team_2": {"scores": {"set_1": 20}}},
            customization={"Team 1 Name": 'R&D "A"', "Team 2 Name": "B"},
            winning_team=1, sets_limit=3,
        )
        body = client.get(f"/match/{match_id}/report").text
        marker = body.index('property="og:title"')
        content = body[marker:body.index(">", marker)]
        assert "R&amp;D &quot;A&quot;" in content
        assert '"A"' not in content

    def test_no_og_image_tag(self, client, archived_match):
        body = client.get(f"/match/{archived_match}/report").text
        assert 'property="og:image"' not in body


class TestMatchReportLocalTimestamps:
    """Started/Ended/Generated carry epoch hooks for local-time JS."""

    def test_timestamps_carry_epoch_data_attributes(self, client, archived_match):
        payload = match_archive.load_match(archived_match)
        body = client.get(f"/match/{archived_match}/report").text
        started = int(float(payload["started_at"]))
        ended = int(float(payload["ended_at"]))
        assert f'<span data-utc-ts="{started}">' in body
        assert f'<span data-utc-ts="{ended}">' in body
        # The UTC text stays as the no-JS fallback inside the span.
        import datetime as _dt
        started_label = _dt.datetime.fromtimestamp(
            started, _dt.UTC,
        ).strftime("%Y-%m-%d %H:%M UTC")
        assert f'<span data-utc-ts="{started}">{started_label}</span>' in body

    def test_missing_timestamp_renders_plain_dash(self, client):
        match_id = match_archive.archive_match(
            oid="ts-none",
            final_state={"team_1": {"scores": {"set_1": 1}},
                         "team_2": {"scores": {"set_1": 0}}},
            customization={"Team 1 Name": "A", "Team 2 Name": "B"},
            sets_limit=3,
        )
        body = client.get(f"/match/{match_id}/report").text
        # No audit → no started anchor; the Started cell is a bare
        # dash, not an empty epoch span.
        assert "<td>—</td>" in body
        assert 'data-utc-ts=""' not in body

    def test_converter_script_present(self, client, archived_match):
        body = client.get(f"/match/{archived_match}/report").text
        assert "querySelectorAll('[data-utc-ts]')" in body
        assert "toLocaleString" in body


class TestMatchReportDarkMode:
    """The report follows ``prefers-color-scheme: dark`` on screen only.

    Chart colours are resolved twice server-side (light + dark surface)
    and plumbed through CSS vars; the SVG and bar elements carry only
    ``t1`` / ``t2`` classes, never a literal colour.
    """

    def _archive(self, oid: str, customization: dict) -> str:
        _seed_realistic_audit(oid, time.time() - 3600)
        match_id = match_archive.archive_match(
            oid=oid,
            final_state={
                "team_1": {"sets": 0, "scores": {"set_1": 25, "set_2": 22}},
                "team_2": {"sets": 2, "scores": {"set_1": 23, "set_2": 25}},
            },
            customization=customization,
            winning_team=2, sets_limit=3,
        )
        assert match_id is not None
        return match_id

    def test_dark_media_block_is_screen_scoped(self, client):
        match_id = self._archive("dark-1", {
            "Team 1 Name": "Alpha", "Team 2 Name": "Bravo",
        })
        body = client.get(f"/match/{match_id}/report").text
        assert "@media screen and (prefers-color-scheme: dark)" in body
        assert "color-scheme: light dark" in body

    def test_chart_vars_emitted_for_both_schemes(self, client):
        # A white team 1 brand: the light pass darkens it (or falls
        # back), the dark pass keeps it white — the two var values
        # must differ so each scheme stays readable.
        match_id = self._archive("dark-2", {
            "Team 1 Name": "Alpha", "Team 2 Name": "Bravo",
            "Team 1 Color": "#ffffff", "Team 1 Text Color": "#f5f5f5",
            "Team 2 Color": "#E21836", "Team 2 Text Color": "#FFFFFF",
        })
        body = client.get(f"/match/{match_id}/report").text
        values = re.findall(r"--t1-chart:\s*(#[0-9a-fA-F]{3,6})", body)
        assert len(values) == 2
        light_value, dark_value = values
        assert light_value.lower() != dark_value.lower()
        assert dark_value.lower() == "#ffffff"

    def test_svg_elements_carry_theme_classes_and_no_inline_colours(
            self, client):
        match_id = self._archive("dark-3", {
            "Team 1 Name": "Alpha", "Team 2 Name": "Bravo",
            "Color 1": "#0047AB", "Color 2": "#E21836",
        })
        body = client.get(f"/match/{match_id}/report").text
        assert '<polyline class="chart-line t1"' in body
        assert '<polyline class="chart-line t2"' in body
        assert '<polygon class="chart-area t1"' in body
        assert '<polygon class="chart-area t2"' in body
        assert '<circle class="chart-end t1"' in body
        assert '<circle class="chart-end t2"' in body
        assert '<line class="chart-grid"' in body
        assert '<text class="chart-axis"' in body
        assert '<rect class="t1"' in body  # set cards' rally strips
        assert '<rect class="t2"' in body
        # Each class is painted from the scheme-aware variable…
        for cls in ("t1", "t2"):
            var = f"var(--{cls}-chart)"
            assert f".momentum-chart .chart-line.{cls} {{ stroke: {var}; }}" in body
            assert f".point-strip .{cls} {{ fill: {var}; }}" in body
            assert var in _css_rule(
                body, f".momentum-chart .chart-area.{cls}, .momentum-chart .chart-end.{cls}",
            )
        # …whose two values are the only place the team colours live:
        # nothing in the markup pins a literal colour that would
        # ignore the dark palette.
        assert _chart_vars(body, 1)[0] == "#0047AB"
        assert _chart_vars(body, 2)[0] == "#E21836"
        markup = body[body.index("<body>"):body.index("<script>")]
        assert not re.search(r'\b(?:stroke|fill)="', markup)
        assert not re.search(r"#[0-9a-fA-F]{6}\b", markup)
        # Legend dots are var-driven too.
        assert '<span class="dot t1"></span>Alpha' in body
        assert '<span class="dot t2"></span>Bravo' in body
        assert "background: var(--t1-chart);" in _css_rule(
            body, ".t1.dot, .seg.t1, .fill.t1",
        )
        assert "background: var(--t2-chart);" in _css_rule(
            body, ".t2.dot, .seg.t2, .fill.t2",
        )
