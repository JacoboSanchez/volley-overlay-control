"""Integration checks for the single-match overview and expandable breakdowns."""

import re
from dataclasses import replace

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.api import match_archive
from app.match_report import match_report_router
from app.match_report.i18n import SUPPORTED_LOCALES, t
from app.match_report.overview import render_overview
from app.match_report.players import collect_players, render_players
from app.match_report.sections import render_head_to_head, render_lead_share, set_flows
from app.match_report.stats import _compute_stats
from app.match_report.team_charts import errors_by_cause
from app.match_report.template import REPORT_TEMPLATE
from tests.test_match_report_sections import _audit, _data, _h2h_row, _result_only

PLAYER = {"id": 13, "number": 7, "name": 'Alex <a> & "B"'}
TAGS = {
    (1, 0): {"point_type": "opp_error", "error_type": "serve_error", "player": PLAYER},
    (1, 1): {"point_type": "opp_error", "error_type": "attack_error"},
    (1, 2): {"point_type": "block", "player": PLAYER},
    (2, 0): {"point_type": "opp_error", "player": PLAYER},
    (2, 1): {"point_type": "opp_error", "error_type": "net_fault"},
}
SETS = ["112", "121"]


def _report(monkeypatch, audit, locale):
    monkeypatch.setenv("MATCH_REPORT_PUBLIC", "true")
    payload = {
        "final_state": {
            "team_1": {"sets": 2, "scores": {"set_1": 2, "set_2": 2}},
            "team_2": {"sets": 0, "scores": {"set_1": 1, "set_2": 1}},
        },
        "audit_log": audit,
        "customization": {"Team 1 Name": "Alpha", "Team 2 Name": "Beta <X>"},
    }
    monkeypatch.setattr(match_archive, "load_match", lambda _: payload)
    app = FastAPI()
    app.include_router(match_report_router)
    response = TestClient(app).get(f"/match/demo/report?lang={locale}")
    assert response.status_code == 200
    return response.text.split("<body>")[1].split("<script>")[0]


@pytest.mark.parametrize("locale", SUPPORTED_LOCALES)
def test_archived_report_in_every_locale(monkeypatch, locale):
    page = _report(monkeypatch, _audit(SETS, tags=TAGS), locale)
    assert re.findall(r'<details class="report-fold" id="([^"]+)">', page) == [
        "report-details", "report-players", "report-timeline-section",
    ]
    assert '<details open' not in page
    assert 'id="evolution-2" checked' in page
    for key in ("reportDetails", "setEvolution", "playerStats", "errorPlayers",
                "errorTeams", "pointLog", "matchComparison"):
        assert t(locale, key) in page
    before, timeline = page.split('id="report-timeline-section"')
    assert before.count('class="player-error"') == 5  # match (2), first set (2), second set (1)
    assert '<strong>Alpha</strong>' in timeline
    assert t(locale, "rallyBlock") in timeline
    assert t(locale, "causeServe") in timeline
    assert 'Beta &lt;X&gt; · #7 Alex &lt;a&gt; &amp; &quot;B&quot;' in timeline
    assert "<X>" not in page and "Alex <a>" not in page
    assert timeline.count('class="timeline-set"') == 2


def test_team_errors_without_named_players(monkeypatch):
    audit = _audit(SETS, tags={(1, 0): {"point_type": "opp_error"}})
    page = _report(monkeypatch, audit, "es")
    assert "Sin causa anotada" in page
    assert 'id="report-players"' not in page
    assert 'id="report-timeline-section"' in page


def test_result_only_stays_readable(monkeypatch):
    page = _report(monkeypatch, [], "en")
    assert "Head to head" in page and "Match facts" in page
    assert 'id="report-timeline-section"' not in page
    assert 'id="report-players"' not in page
    assert render_overview(_result_only([(25, 16)])) == ""


def test_errors_are_charged_to_the_opponent_by_set():
    html = errors_by_cause(_data(SETS, tags=TAGS))
    match, first, second = html.split('<div class="pl-panel">')[1:]
    assert _h2h_row(match, "Serve errors") == ("0", "1")
    assert _h2h_row(first, "Attack errors") == ("0", "1")
    assert "Net faults" not in first
    assert _h2h_row(second, "Net faults") == ("1", "0")
    assert _h2h_row(second, "No cause recorded") == ("0", "1")
    assert "Serve errors" not in second


def test_player_errors_keep_the_set_and_post_point_score():
    audit = _audit(SETS, tags=TAGS)
    audit[0]["result"]["current_set"] = 2  # a winning rally belongs to score_set
    players = collect_players(audit)
    assert set(players) == {2}
    assert players[2].scopes[None][13].errors == 2
    assert players[2].scopes[None][None].errors == 1
    page = render_players(players, ("Alpha", "Beta"), "en")
    match, first, second = page.split('<div class="pl-panel">')[1:]
    assert "Set 1 · 1–0" in match and "Set 2 · 1–0" in match
    assert "Set 2 ·" not in first and "Set 1 ·" not in second
    assert "No cause recorded" in second
    assert "Unassigned" in first


def test_current_set_and_last_ten_rallies_only():
    data = _data(["1212", "1" * 11 + "2"], serve=False, initial_serve=None)
    page = render_overview(data)
    assert "Points won on receive" not in page
    recent = page.split('class="recent-strip">')[-1].split("</div>")[0]
    assert recent.count("Alpha") == 9 and recent.count("Bravo") == 1
    assert 'id="evolution-2" checked' in page
    audit = _audit(["111"])
    audit[1]["action"] = "set_score"
    assert set_flows(audit)[1].rally_winners == [1, None, 1]


def test_partial_log_keeps_known_winners_and_excludes_score_edits(monkeypatch):
    audit = _audit(["1212"])
    audit[0]["result"]["team_1"]["score"] = 9
    audit[0]["result"]["team_2"]["score"] = 7
    del audit[1]["result"]["team_1"]
    assert set_flows(audit[:3])[1].point_winners == [1, 2, 1]
    audit[3]["action"] = "set_score"
    flow = set_flows(audit)[1]
    assert flow.diffs == [2, 1, 0]
    assert flow.rally_diffs == [2, 1]
    assert flow.ties == 0
    page = _report(monkeypatch, audit, "en")
    assert 'class="recent-strip"' not in page.split('id="report-details"')[0]


def _score_edit(team, a, b, set_num=1):
    return {
        "ts": 1.0, "action": "set_score", "params": {"team": team, "value": (a, b)[team - 1]},
        "result": {"current_set": set_num, "team_1": {"score": a}, "team_2": {"score": b}},
    }


def test_score_between_two_edits_is_not_a_lead():
    points = _audit(["1" * 24 + "2" * 21 + "1"])[-1:]  # 25-21
    audit = [_score_edit(1, 23, 0), _score_edit(2, 23, 21), _score_edit(1, 24, 21), *points]
    flow = set_flows(audit)[1]
    assert flow.pairs == [(24, 21), (25, 21)]
    assert (flow.biggest_lead(1), flow.biggest_lead(2)) == (4, 0)
    stats = _compute_stats(audit)
    assert stats["biggest_lead"][1]["lead"] == 4
    assert stats["partial_comeback"][2]["deficit"] == 0
    data = replace(_data(["1"]), flows=set_flows(audit), stats=stats, set_scores=((25, 21),))
    assert ">+5</text>" in render_overview(data)
    assert _h2h_row(render_head_to_head(data), "Biggest lead") == ("4", "0")


def test_edits_separated_by_a_rally_or_in_other_sets_are_kept():
    rally = _audit(["1"])[0]
    audit = [_score_edit(1, 0, 0), rally, _score_edit(1, 5, 0), _score_edit(1, 3, 0, set_num=2)]
    flows = set_flows(audit)
    assert flows[1].pairs == [(0, 0), (1, 0), (5, 0)]
    assert flows[2].pairs == [(3, 0)]


def test_recent_points_start_after_the_last_edit():
    before = _audit(["11111"])
    after = _audit(["1" * 25 + "2" * 22])[24:25]
    after[0]["result"]["team_2"]["score"] = 22
    audit = [*before, _score_edit(1, 24, 0), _score_edit(2, 24, 22), *after]
    assert set_flows(audit)[1].point_winners == [1]


def test_player_total_prints_once():
    # Browsers repeat a real footer group on every page the table covers.
    printed = REPORT_TEMPLATE.split("@media print")[-1]
    assert ".pl-table tfoot {{ display: table-row-group; }}" in printed


def test_set_charts_use_the_same_scale():
    page = render_overview(_data(["112", "2" * 9]))
    assert page.count(">+9</text>") == page.count(">−9</text>") == 2


def test_error_without_set_counts_only_towards_match(monkeypatch):
    audit = _audit(SETS, tags=TAGS)
    audit[0]["result"] = {}
    page = _report(monkeypatch, audit, "en")
    errors, players = page.split('id="report-players"')
    match, first, second = errors.split('id="report-details"')[1].split('class="pl-panel">')[1:4]
    assert _h2h_row(match, "Serve errors") == ("0", "1")
    assert "Serve errors" not in first
    assert "Serve errors" not in second.split("</table>")[0]
    assert 'id="players-0" checked' in players
    assert "Serve" in players.split('id="players-1"')[0]


def test_set_without_tags_distinguished_from_zero_errors(monkeypatch):
    tags = {(1, 0): TAGS[1, 0]}
    audit = _audit(["11", "11"], tags=tags)
    page = _report(monkeypatch, audit, "en")
    assert t("en", "noClassifiedPoints") in page
    assert 'id="players-1"' in page  # only one set with player records
    tagged = _audit(SETS, tags={**tags, (2, 1): {"point_type": "block"}})
    page = _report(monkeypatch, tagged, "en")
    assert t("en", "noClassifiedPoints") not in page
    assert t("en", "noPlayerTags") in page


def test_lead_shares_round_to_a_whole_match():
    html = render_lead_share(_data(["122"]))
    assert sum(map(int, re.findall(r"<b>([0-9]+)%</b>", html))) == 100


def test_player_bars_are_printed():
    # Browsers leave backgrounds out of a printout unless told otherwise.
    rule = next(
        line for line in REPORT_TEMPLATE.splitlines() if " print-color-adjust: exact" in line
    )
    assert ".pl-bar," in rule
