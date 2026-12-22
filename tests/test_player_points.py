"""Points recorded for a player of the roster a board uses."""

from __future__ import annotations

import json
import threading

import pytest
from fastapi.testclient import TestClient

from app.api import action_log
from app.api.session_manager import SessionManager
from app.bootstrap import create_app
from app.overlay import overlay_state_store
from app.overlay_executor import get_overlay_executor
from app.overlay_key import make_skey
from tests.conftest import login_client

pytestmark = pytest.mark.usefixtures("clean_sessions")


class Board:
    def __init__(self, client):
        self.client = client
        client.post("/api/v1/overlays", json={"oid": "liga"})
        client.post("/api/v1/session/init?oid=liga", json={"oid": "liga"})
        self.skey = make_skey(client.test_user_id, "liga")
        self.roster, self.players = self.add_roster("Wolves", "Marta", "Zoe")

    def add_roster(self, team, *names):
        team_id = self.client.post("/api/v1/admin/teams", json={"name": team}).json()["id"]
        r = self.client.post("/api/v1/my/rosters", json={
            "team_id": team_id,
            "players": [{"number": n, "name": name} for n, name in enumerate(names, 7)],
        }).json()
        return r["id"], [p["id"] for p in r["players"]]

    def use(self, **teams):
        assert self.client.put("/api/v1/board/rosters?oid=liga", json=teams).status_code == 200

    def point(self, team=1, **body):
        r = self.client.post("/api/v1/game/add-point?oid=liga", json={"team": team, **body})
        assert r.status_code == 200, r.text
        assert r.json()["success"]
        return r.json()

    def params(self):
        return [r["params"] for r in action_log.read_all(self.skey)]


@pytest.fixture
def board(db_session):
    board = Board(login_client(TestClient(create_app()), db_session, "root", role="admin"))
    board.use(team_1=board.roster)
    return board


def test_the_log_keeps_the_players_number_and_name(board):
    zoe = board.players[1]
    assert board.point(point_type="kill", player_id=zoe)["message"] is None
    assert board.params()[-1]["player"] == {
        "id": zoe, "number": 8, "name": "Zoe", "roster_id": board.roster,
    }
    board.client.delete(f"/api/v1/my/rosters/{board.roster}")
    assert board.params()[-1]["player"]["name"] == "Zoe"


def test_an_error_belongs_to_the_side_that_lost_the_point(board):
    marta, _ = board.players
    board.point(team=2, point_type="opp_error", error_type="serve_error", player_id=marta)
    assert board.params()[-1]["player"]["name"] == "Marta"
    # Team 1 has the roster, so its player cannot err for team 2.
    body = board.point(team=1, point_type="opp_error", player_id=marta)
    assert "without a player" in body["message"]
    assert "player" not in board.params()[-1]


def test_an_unknown_player_never_costs_the_point(board):
    _, others = board.add_roster("Hawks", "Eva")
    for player_id in (others[0], 999):
        body = board.point(point_type="ace", player_id=player_id)
        assert "without a player" in body["message"]
    assert body["state"]["team_1"]["scores"]["set_1"] == 2
    board.client.patch(f"/api/v1/my/rosters/{board.roster}", json={"enabled": False})
    board.point(point_type="ace", player_id=board.players[0])
    assert [p.get("player") for p in board.params()] == [None, None, None]


def test_a_player_needs_a_point_type(board):
    r = board.client.post(
        "/api/v1/game/add-point?oid=liga", json={"team": 1, "player_id": board.players[0]},
    )
    assert r.status_code == 422


def test_undo_takes_the_player_away_with_the_point(board, monkeypatch):
    monkeypatch.setattr("app.api.game_rapid_pair.RAPID_PAIR_WINDOW_S", -1)
    board.point(point_type="kill", player_id=board.players[0])
    board.client.post("/api/v1/game/undo?oid=liga")
    assert [p for p in board.params() if not p.get("undo")] == []
    # A player sent with an undo is ignored, without a complaint.
    board.point()
    assert board.point(undo=True, player_id=999)["message"] is None


def test_scoring_again_for_another_player_is_a_new_record(board):
    marta, zoe = board.players
    board.point(point_type="kill", player_id=marta)
    # Another record in between, so that the undo stays in the log.
    SessionManager.get(board.skey).rapid_pair_cache.clear()
    board.point(undo=True)
    board.point(point_type="kill", player_id=zoe)
    visible = [p for p in board.params() if not p.get("undo")]
    assert [p["player"]["name"] for p in visible] == ["Zoe"]


def test_scoring_again_for_the_same_player_restores_the_record(board):
    marta, _ = board.players
    board.point(point_type="kill", player_id=marta)
    SessionManager.get(board.skey).rapid_pair_cache.clear()
    board.point(undo=True)
    board.point(point_type="kill", player_id=marta)
    assert [p["player"]["name"] for p in board.params()] == ["Marta"]


def test_public_output_never_names_players(board):
    board.point(point_type="kill", player_id=board.players[0])
    # The push to the overlay runs on a background thread, one item at a time
    # per board: once this one ran, so did the push.
    done = threading.Event()
    get_overlay_executor().submit(board.skey, done.set)
    assert done.wait(10)
    text = json.dumps(overlay_state_store.get_state(board.skey), default=str)
    assert "kill" in text  # the point itself did arrive
    assert "Marta" not in text
    assert '"player"' not in text and "roster" not in text


# -- corrections ----------------------------------------------------------


def _amend(board, record, **body):
    r = board.client.post(
        "/api/v1/game/amend-point?oid=liga", json={"ts": record["ts"], **body},
    )
    assert r.status_code == 200, r.text
    return r.json()


def _last(board):
    return action_log.read_all(board.skey)[-1]


def test_a_point_is_corrected_without_touching_the_score(board):
    marta, zoe = board.players
    board.point(point_type="kill", player_id=marta)
    first = _last(board)
    state = board.point(team=2)["state"]
    body = _amend(board, first, point_type="ace", player_id=zoe)
    assert body["success"]
    assert body["state"]["team_1"]["scores"] == state["team_1"]["scores"]
    assert body["state"]["can_undo"]
    # Whoever keeps the score on another device is not sent back a conflict.
    assert body["state"]["revision"] == state["revision"]
    got = action_log.read_all(board.skey)
    assert [r["params"]["team"] for r in got] == [1, 2]
    assert got[0]["params"]["point_type"] == "ace"
    assert got[0]["params"]["player"]["name"] == "Zoe"
    assert got[0]["result"] == first["result"]
    # What clients read is the corrected record, after a restart as well.
    action_log.evict_cache(board.skey)
    page = board.client.get("/api/v1/audit?oid=liga").json()
    assert page["records"] == got


def test_a_player_is_added_later_and_taken_off_again(board):
    board.point()
    _amend(board, _last(board), point_type="block", player_id=board.players[0])
    assert _last(board)["params"]["player"]["name"] == "Marta"
    _amend(board, _last(board), point_type="block", player_id=None)
    assert "player" not in _last(board)["params"]
    _amend(board, _last(board))
    assert "point_type" not in _last(board)["params"]


def test_a_corrected_type_keeps_the_player_only_on_the_same_side(board):
    board.point(point_type="kill", player_id=board.players[0])
    # Even once the roster is gone.
    board.client.delete(f"/api/v1/my/rosters/{board.roster}")
    _amend(board, _last(board), point_type="ace")
    assert _last(board)["params"]["player"]["name"] == "Marta"
    _amend(board, _last(board), point_type="opp_error", error_type="net_fault")
    assert _last(board)["params"]["error_type"] == "net_fault"
    assert "player" not in _last(board)["params"]


def test_a_correction_that_cannot_be_made_changes_nothing(board, monkeypatch):
    monkeypatch.setattr("app.api.game_rapid_pair.RAPID_PAIR_WINDOW_S", -1)
    board.point(point_type="kill", player_id=board.players[0])
    point = _last(board)
    # Team 2 has no roster, so nobody can have erred for it.
    for body in ({"point_type": "ace", "player_id": 999},
                 {"point_type": "opp_error", "player_id": board.players[0]}):
        assert not _amend(board, point, **body)["success"]
    assert _last(board) == point
    board.client.post("/api/v1/game/undo?oid=liga")
    assert not _amend(board, point, point_type="ace")["success"]
    assert not _amend(board, _last(board), point_type="ace")["success"]
    for body in ({"player_id": board.players[0]}, {"error_type": "other"}):
        r = board.client.post(
            "/api/v1/game/amend-point?oid=liga", json={"ts": point["ts"], **body},
        )
        assert r.status_code == 422


def test_undo_and_restore_keep_the_correction(board):
    marta, zoe = board.players
    board.point(point_type="kill", player_id=marta)
    _amend(board, _last(board), point_type="kill", player_id=zoe)
    SessionManager.get(board.skey).rapid_pair_cache.clear()
    board.point(undo=True)
    # The same point as corrected: the record comes back.
    board.point(point_type="kill", player_id=zoe)
    assert [p["player"]["name"] for p in board.params()] == ["Zoe"]


def test_correcting_after_the_match_updates_its_report(board):
    board.client.post(
        "/api/v1/session/rules?oid=liga",
        json={"points_limit": 2, "points_limit_last_set": 2, "sets_limit": 1},
    )
    board.point()
    first = _last(board)
    match_id = board.point()["state"]["last_match_id"]
    assert match_id
    assert _amend(board, first, point_type="kill", player_id=board.players[1])["success"]
    url = f"/api/v1/matches/{match_id}"
    archived = board.client.get(url).json()["audit_log"]
    assert [
        r["params"].get("player", {}).get("name") for r in archived if r["action"] == "add_point"
    ] == ["Zoe", None]
    assert [r["ts"] for r in archived] == [r["ts"] for r in action_log.read_all(board.skey)]
    # The next match on the board leaves that report alone.
    board.client.post("/api/v1/game/reset?oid=liga")
    assert not _amend(board, first, point_type="ace")["success"]
    assert board.client.get(url).json()["audit_log"] == archived


def test_a_match_point_scored_twice_is_corrected_in_both_reports(board):
    board.client.post(
        "/api/v1/session/rules?oid=liga",
        json={"points_limit": 2, "points_limit_last_set": 2, "sets_limit": 1},
    )
    board.point()
    first = _last(board)
    ids = [board.point()["state"]["last_match_id"]]
    board.point(undo=True)
    ids.append(board.point()["state"]["last_match_id"])
    assert len(set(ids)) == 2
    _amend(board, first, point_type="ace")
    for match_id in ids:
        log = board.client.get(f"/api/v1/matches/{match_id}").json()["audit_log"]
        assert [r["params"]["point_type"] for r in log if r["ts"] == first["ts"]] == ["ace"]


def test_a_correction_reaches_the_live_stats_without_the_player(board):
    board.point(point_type="kill")
    _amend(board, _last(board), point_type="ace", player_id=board.players[0])
    stats = board.client.get("/api/v1/matches/live/stats?oid=liga")
    assert stats.status_code == 200, stats.text
    assert stats.json()["last_point"]["point_type"] == "ace"
    assert "Marta" not in stats.text
