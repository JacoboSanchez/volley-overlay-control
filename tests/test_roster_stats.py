"""A roster's statistics across the matches it was used in."""

from __future__ import annotations

import copy

import pytest
from fastapi.testclient import TestClient

from app import roster_stats_service
from app.bootstrap import create_app
from app.db.models.report import MatchReport
from tests.conftest import login_client

pytestmark = pytest.mark.usefixtures("clean_sessions")


class Club:
    def __init__(self, client):
        self.client = client
        client.post("/api/v1/overlays", json={"oid": "liga"})
        client.post("/api/v1/session/init?oid=liga", json={"oid": "liga"})
        self.ok("post", "/session/rules?oid=liga", {
            "points_limit": 3, "points_limit_last_set": 3, "sets_limit": 1,
        })
        self.wolves = self.roster("Wolves", "Emma", "Olivia")
        self.hawks = self.roster("Hawks", "Grace")

    def ok(self, method, path, body=None):
        r = getattr(self.client, method)(f"/api/v1{path}", **({"json": body} if body else {}))
        assert r.status_code < 300, r.text
        return r.json() if r.content else None

    def roster(self, team, *names):
        team_id = self.ok("post", "/admin/teams", {"name": team})["id"]
        return self.ok("post", "/my/rosters", {
            "team_id": team_id,
            "players": [{"number": n, "name": name} for n, name in enumerate(names, 7)],
        })

    def match(self, *points, **rosters):
        """Play *points* (``(team, type, player id)``), then clear the board."""
        self.ok("put", "/board/rosters?oid=liga", {"team_1": None, "team_2": None, **rosters})
        for team, kind, player in points:
            state = self.ok("post", "/game/add-point?oid=liga", {
                "team": team, "point_type": kind, "player_id": player,
            })["state"]
        assert state["match_finished"]
        self.ok("post", "/game/reset?oid=liga")
        return state["last_match_id"]

    def stats(self, roster):
        return self.ok("get", f"/my/rosters/{roster['id']}/stats")


@pytest.fixture
def club(db_session):
    return Club(login_client(TestClient(create_app()), db_session, "root", role="admin"))


def _lines(match):
    return {
        line["player_id"]: (line["kill"], line["ace"], line["block"], line["error"])
        for line in match["lines"]
    }


def test_the_matches_of_a_roster_on_either_side(club):
    emma, olivia = (p["id"] for p in club.wolves["players"])
    first = club.match(
        (1, "kill", emma), (2, "opp_error", olivia), (1, "ace", emma), (1, "block", None),
        team_1=club.wolves["id"],
    )
    second = club.match(
        (1, "ace", None), (2, "kill", olivia), (1, None, None), (1, "opp_error", emma),
        team_2=club.wolves["id"],
    )
    club.match((1, "ace", None), (1, "ace", None), (1, "ace", None))  # without it

    got = club.stats(club.wolves)
    assert (got["team_name"], got["omitted"]) == ("Wolves", 0)
    newest, oldest = got["matches"]
    assert [newest["match_id"], oldest["match_id"]] == [second, first]
    assert (oldest["won"], oldest["sets_won"], oldest["sets_lost"]) == (True, 1, 0)
    assert (newest["won"], newest["sets_won"], newest["sets_lost"]) == (False, 0, 1)
    assert _lines(oldest) == {
        emma: (1, 1, 0, 0), olivia: (0, 0, 0, 1), None: (0, 0, 1, 0),
    }
    # The rival's untyped point is not theirs to explain.
    assert _lines(newest) == {emma: (0, 0, 0, 1), olivia: (1, 0, 0, 0)}
    assert newest["untyped"] == 0
    assert club.stats(club.hawks)["matches"] == []


def test_players_who_left_keep_their_name(club):
    emma, olivia = (p["id"] for p in club.wolves["players"])
    club.match(*[(1, "kill", emma)] * 3, team_1=club.wolves["id"])
    club.ok("patch", f"/my/rosters/{club.wolves['id']}", {
        "players": [{"id": olivia, "number": 10, "name": "Olivia Reed"}],
    })
    players = {p["id"]: p for p in club.stats(club.wolves)["players"]}
    assert players[emma] == {"id": emma, "number": 7, "name": "Emma", "in_roster": False}
    assert players[olivia]["name"] == "Olivia Reed"
    assert players[olivia]["in_roster"]


def test_it_names_the_tournaments_and_caps_the_matches(club, monkeypatch):
    emma = club.wolves["players"][0]["id"]
    ids = [
        club.match(*[(1, "kill", emma)] * 3, team_1=club.wolves["id"]) for _ in range(2)
    ]
    cup = club.ok("post", "/tournaments", {"name": "Winter Cup"})["id"]
    club.ok("post", f"/tournaments/{cup}/matches", {"match_ids": ids[:1]})
    got = club.stats(club.wolves)
    assert got["tournaments"] == [{"id": cup, "name": "Winter Cup"}]
    assert [m["tournament_ids"] for m in got["matches"]] == [[], [cup]]

    monkeypatch.setattr(roster_stats_service, "MAX_MATCHES", 1)
    got = club.stats(club.wolves)
    assert [m["match_id"] for m in got["matches"]] == ids[1:]
    assert got["omitted"] == 1
    assert got["tournaments"] == []


@pytest.mark.parametrize("deleted", [False, True])
def test_points_of_another_roster_are_nobodys(club, deleted):
    """The operator picked the wrong roster first."""
    emma, grace = club.wolves["players"][0]["id"], club.hawks["players"][0]["id"]
    club.ok("put", "/board/rosters?oid=liga", {"team_1": club.hawks["id"]})
    club.ok("post", "/game/add-point?oid=liga", {
        "team": 1, "point_type": "kill", "player_id": grace,
    })
    club.match((1, "kill", None), (1, "ace", emma), team_1=club.wolves["id"])
    if deleted:
        club.ok("delete", f"/my/rosters/{club.hawks['id']}")
    got = club.stats(club.wolves)
    assert _lines(got["matches"][0]) == {None: (2, 0, 0, 0), emma: (0, 1, 0, 0)}
    assert grace not in [p["id"] for p in got["players"]]


def test_points_recorded_before_the_roster_was_kept(club, db_session):
    emma, grace = club.wolves["players"][0]["id"], club.hawks["players"][0]["id"]
    club.match(*[(1, "kill", emma)] * 3, team_1=club.wolves["id"])
    report = db_session.query(MatchReport).one()
    log = copy.deepcopy(report.audit_log)
    tags = [r["params"]["player"] for r in log if (r.get("params") or {}).get("player")]
    for tag in tags:
        del tag["roster_id"]
    tags[0].update(id=grace, name="Grace")
    report.audit_log = log
    db_session.commit()
    assert _lines(club.stats(club.wolves)["matches"][0]) == {
        emma: (2, 0, 0, 0), None: (1, 0, 0, 0),
    }


def test_a_practice_match_counts_for_both_sides(club):
    emma, olivia = (p["id"] for p in club.wolves["players"])
    club.match(
        (2, "kill", olivia), *[(1, "ace", emma)] * 3,
        team_1=club.wolves["id"], team_2=club.wolves["id"],
    )
    one, two = club.stats(club.wolves)["matches"]
    assert (one["team"], one["won"], _lines(one)) == (1, True, {emma: (0, 3, 0, 0)})
    assert (two["team"], two["won"], _lines(two)) == (2, False, {olivia: (1, 0, 0, 0)})


def test_correcting_a_point_shows_at_once(club):
    emma, olivia = (p["id"] for p in club.wolves["players"])
    club.ok("put", "/board/rosters?oid=liga", {"team_1": club.wolves["id"]})
    for _ in range(3):
        club.ok("post", "/game/add-point?oid=liga", {
            "team": 1, "point_type": "kill", "player_id": emma,
        })
    assert _lines(club.stats(club.wolves)["matches"][0]) == {emma: (3, 0, 0, 0)}
    point = club.ok("get", "/audit?oid=liga&limit=1")["records"][0]
    club.ok("post", "/game/amend-point?oid=liga", {
        "ts": point["ts"], "point_type": "ace", "player_id": olivia,
    })
    assert _lines(club.stats(club.wolves)["matches"][0]) == {
        emma: (2, 0, 0, 0), olivia: (0, 1, 0, 0),
    }


def test_only_the_owner_reads_them(club, db_session):
    other = login_client(TestClient(create_app()), db_session, "other")
    url = f"/api/v1/my/rosters/{club.wolves['id']}/stats"
    assert other.get(url).status_code == 404
    assert TestClient(create_app()).get(url).status_code == 401
