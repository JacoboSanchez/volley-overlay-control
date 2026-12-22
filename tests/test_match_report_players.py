"""Player statistics in the match report: the section, timeline and CSV."""
import csv
import io
import re

import app.api  # noqa: F401  (first: app.match_report and app.api import each other)
from app.api import match_archive
from app.match_report.export import CSV_COLUMNS, render_point_log_csv
from app.match_report.players import collect_players, render_players
from app.match_report.render import _action_label

MARTA = {"id": 1, "number": 7, "name": "Marta"}
ANA = {"id": 2, "number": 4, "name": "Ana"}
ZOE = {"id": 9, "number": 3, "name": "Zoe"}


def _point(team, point_type=None, player=None, set_num=1):
    params = {"team": team, "undo": False}
    if point_type:
        params["point_type"] = point_type
    if player:
        params["player"] = player
    return {"ts": 1000.0, "action": "add_point", "params": params,
            "result": {"current_set": set_num}}


def _render(audit):
    return render_players(collect_players(audit), ("Alpha", "Bravo"), "en")


def _rows(page):
    """Every table row as its cell texts, tags and short headings stripped."""
    page = re.sub(r"<abbr.*?</abbr>", "", page)
    return [
        [re.sub(r"<[^>]*>", "", c).strip() for c in re.findall(r"<t[hd][^>]*>(.*?)</t[hd]>", row)]
        for row in re.findall(r"<tr[^>]*>(.*?)</tr>", page)
    ]


class TestSection:
    def test_nothing_without_players(self):
        assert _render([]) == ""
        assert _render([_point(1, "kill"), _point(2)]) == ""

    def test_points_go_to_the_scorer_and_errors_to_who_made_them(self):
        page = _render([
            _point(1, "kill", ANA), _point(1, "ace", MARTA), _point(1, "block", MARTA),
            # Bravo scores on Marta's error: it counts for Alpha's table.
            _point(2, "opp_error", MARTA), _point(2, "opp_error"),
            _point(2, "kill"), _point(1, "kill"), _point(1),
        ])
        assert _rows(page) == [
            ["Player", "Pts", "Kills", "Aces", "Blocks", "Errors", "Balance"],
            ["7 Marta", "2", "0", "1", "1", "1", "+1"],
            ["4 Ana", "1", "1", "0", "0", "0", "+1"],
            ["Unassigned", "1", "1", "0", "0", "1", "0"],
            ["Total", "4", "2", "1", "1", "2", "+2"],
        ]
        assert "Points won without a type, not included: 1" in page

    def test_only_the_team_with_players_is_shown(self):
        page = _render([_point(1, "kill"), _point(1, "opp_error", ZOE)])
        assert "Bravo" in page and "Alpha" not in page
        assert ["3 Zoe", "0", "0", "0", "0", "1", "\u22121"] in _rows(page)

    def test_one_set_needs_no_choice(self):
        assert 'type="radio"' not in _render([_point(1, "kill", ANA)])

    def test_the_match_and_each_set_can_be_chosen(self):
        page = _render([_point(1, "kill", ANA), _point(1, "ace", ANA, 2), _point(1, "ace", MARTA, 2)])
        assert re.findall(r'<label for="[^"]*">([^<]*)', page) == ["Match", "Set 1", "Set 2"]
        assert page.count(" checked") == 1
        match, one, two = page.split('<div class="pl-panel">')[1:]
        assert ["4 Ana", "2", "1", "1", "0", "0", "+2"] in _rows(match)
        assert ["4 Ana", "1", "1", "0", "0", "0", "+1"] in _rows(one)
        assert "Marta" not in one
        assert ["7 Marta", "1", "0", "1", "0", "0", "+1"] in _rows(two)

    def test_a_set_nobody_classified_can_still_be_chosen(self):
        page = _render([_point(1, "kill", ANA), _point(1, set_num=2), _point(1, set_num=2)])
        two = page.split('<div class="pl-panel">')[3]
        assert "not included: 2" in two
        assert _rows(two)[1:] == [["Total", "0", "0", "0", "0", "0", "0"]]

    def test_a_player_renamed_during_the_match_keeps_one_row(self):
        page = _render([_point(1, "kill", MARTA), _point(1, "kill", {**MARTA, "number": 8, "name": "Marta R."})])
        assert [r[:2] for r in _rows(page)[1:-1]] == [["8 Marta R.", "2"]]

    def test_names_are_escaped(self):
        page = _render([_point(1, "kill", {**ANA, "name": "<img src=x>"})])
        assert "<img" not in page and "&lt;img" in page

    def test_malformed_tags_count_as_unassigned(self):
        odd = [_point(1, "kill", bad) for bad in ("x", {"id": 1}, {"id": 1, "number": "7", "name": 3})]
        assert _render(odd) == ""
        assert ["Unassigned", "3", "3", "0", "0", "0", "+3"] in _rows(_render([*odd, _point(1, "kill", ANA)]))


def test_timeline_names_the_player():
    assert _action_label(_point(1, "kill", MARTA), "en").endswith(" · #7 Marta")
    assert _action_label(_point(1, "opp_error", ZOE), "es").endswith(" · error de #3 Zoe")
    assert "·" not in _action_label(_point(1, "kill"), "en")


class TestCsv:
    def _rows(self, audit):
        return list(csv.reader(io.StringIO(render_point_log_csv(audit, base_ts=1000.0).lstrip("\ufeff"))))

    def test_no_new_columns_without_players(self):
        assert self._rows([_point(1, "kill")])[0] == list(CSV_COLUMNS)

    def test_player_columns(self):
        rows = self._rows([_point(1, "kill", MARTA), _point(2)])
        assert rows[0] == [*CSV_COLUMNS, "player_number", "player_name"]
        assert rows[1][-2:] == ["7", "Marta"]
        assert rows[2][-2:] == ["", ""]
        assert {len(r) for r in rows} == {len(CSV_COLUMNS) + 2}

    def test_a_name_cannot_be_a_formula(self):
        assert self._rows([_point(1, "kill", {**ANA, "name": "=1+1"})])[1][-1] == "'=1+1"


def test_report_and_csv_of_an_archived_match(monkeypatch, db_session):
    from fastapi import FastAPI
    from fastapi.testclient import TestClient

    from app.auth import service
    from app.match_report import match_report_router
    from app.overlay_key import make_skey

    user = service.create_user(db_session, username="reporter", password="password123")
    db_session.commit()
    monkeypatch.setenv("MATCH_REPORT_PUBLIC", "true")
    undone = _point(1, "ace", ANA)
    undo = {**undone, "params": {"team": 1, "undo": True}}
    monkeypatch.setattr(match_archive.action_log, "read_all", lambda *_a, **_k: [
        _point(1, "kill", MARTA), undone, undo,
    ])
    match_id = match_archive.archive_match(
        oid=make_skey(user.id, "players"), customization={"Team 1 Name": "Alpha"}, sets_limit=3,
        final_state={"team_1": {"scores": {"set_1": 1}}, "team_2": {}},
    )
    application = FastAPI()
    application.include_router(match_report_router)
    client = TestClient(application)
    page = client.get(f"/match/{match_id}/report?lang=en").text
    assert "#7 Marta" in page and ">Players<" in page
    assert "Ana" not in page  # the undone point took its player with it
    table = client.get(f"/match/{match_id}/report.csv").text.splitlines()
    assert table[0].endswith(",player_number,player_name") and table[1].endswith(",7,Marta")
    assert len(table) == 2
