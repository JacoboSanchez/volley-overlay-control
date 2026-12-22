"""The player roster each team of a board uses."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from app.api.session_manager import SessionManager
from app.bootstrap import create_app
from tests.conftest import login_client

pytestmark = pytest.mark.usefixtures("clean_sessions")


@pytest.fixture
def owner(db_session):
    return login_client(TestClient(create_app()), db_session, "root", role="admin")


def _roster(client, team_name, category="", **fields):
    teams = {t["name"]: t["id"] for t in client.get("/api/v1/teams/catalog").json()}
    if team_name not in teams:
        r = client.post("/api/v1/admin/teams", json={"name": team_name})
        teams[team_name] = r.json()["id"]
    r = client.post("/api/v1/my/rosters", json={
        "team_id": teams[team_name],
        "category": category,
        "players": [{"number": 7, "name": "Marta"}],
        **fields,
    })
    assert r.status_code == 201, r.text
    return r.json()["id"]


@pytest.fixture
def board(owner):
    """Query string of the operator's link to a board with a live session."""
    ctrl = owner.post("/api/v1/overlays", json={"oid": "liga"}).json()["control_token"]
    q = f"c={ctrl}"
    assert owner.post(f"/api/v1/session/init?{q}", json={"oid": "liga"}).status_code == 200
    return q


@pytest.fixture
def operator():
    return TestClient(create_app())


def _put(client, q, **teams):
    return client.put(f"/api/v1/board/rosters?{q}", json=teams)


def _get(client, q):
    r = client.get(f"/api/v1/board/rosters?{q}")
    assert r.status_code == 200, r.text
    return r.json()


def _rename(client, q, **names):
    model = {f"Team {n[-1]} Name": v for n, v in names.items()}
    r = client.put(f"/api/v1/customization?{q}", json=model)
    assert r.json()["success"], r.text
    return r.json()["state"]


def test_operator_sees_the_options_but_only_the_chosen_players(owner, operator, board):
    wolves = _roster(owner, "Wolves", "U16")
    _roster(owner, "Hawks")
    _roster(owner, "Off", enabled=False)
    got = _get(operator, board)
    assert [(o["team_name"], o["category"]) for o in got["options"]] == [
        ("Hawks", ""), ("Wolves", "U16"),
    ]
    assert (got["team_1"], got["team_2"]) == (None, None)
    assert "Marta" not in str(got)

    r = _put(operator, board, team_2=wolves)
    assert r.status_code == 200, r.text
    assert r.json()["state"]["team_1"]["roster_id"] is None
    assert r.json()["state"]["team_2"]["roster_id"] == wolves
    got = _get(operator, board)
    assert got["team_1"] is None
    assert got["team_2"]["players"][0]["name"] == "Marta"


def test_a_team_left_out_keeps_its_roster(owner, operator, board):
    wolves = _roster(owner, "Wolves")
    _put(operator, board, team_1=wolves, team_2=wolves)
    state = _put(operator, board, team_1=None).json()["state"]
    assert (state["team_1"]["roster_id"], state["team_2"]["roster_id"]) == (None, wolves)


def test_only_the_owners_rosters_can_be_chosen(owner, operator, board, db_session):
    team = owner.post("/api/v1/admin/teams", json={"name": "Wolves"}).json()["id"]
    other = login_client(TestClient(create_app()), db_session, "bob", role="user")
    foreign = other.post("/api/v1/my/rosters", json={"team_id": team}).json()["id"]
    assert _put(operator, board, team_1=foreign).status_code == 404
    off = _roster(owner, "Hawks", enabled=False)
    # One bad id changes nothing.
    ok = _roster(owner, "Bears")
    assert _put(operator, board, team_1=ok, team_2=off).status_code == 404
    assert _get(operator, board)["team_1"] is None


def test_needs_a_board_credential(operator, board):
    assert _put(operator, "oid=liga", team_1=None).status_code == 401
    assert operator.get("/api/v1/board/rosters?oid=liga").status_code == 401


def test_changing_a_team_takes_its_roster_off(owner, operator, board):
    _rename(operator, board, team1="Wolves", team2="Hawks")
    wolves, hawks = _roster(owner, "Wolves"), _roster(owner, "Hawks")
    _put(operator, board, team_1=wolves, team_2=hawks)
    # Saving the same names again is not a change.
    state = _rename(operator, board, team1="Wolves", team2="Hawks")
    assert state["team_1"]["roster_id"] == wolves
    state = _rename(operator, board, team1="Bears")
    assert (state["team_1"]["roster_id"], state["team_2"]["roster_id"]) == (None, hawks)


def test_choice_survives_a_restart_and_a_reset(owner, operator, board):
    wolves = _roster(owner, "Wolves")
    _put(operator, board, team_1=wolves)
    r = operator.post(f"/api/v1/game/reset?{board}")
    assert r.json()["state"]["team_1"]["roster_id"] == wolves
    SessionManager.clear()
    operator.post(f"/api/v1/session/init?{board}", json={"oid": "liga"})
    assert _get(operator, board)["team_1"]["id"] == wolves


def test_a_deleted_or_disabled_roster_stops_being_offered(owner, operator, board):
    wolves, hawks = _roster(owner, "Wolves"), _roster(owner, "Hawks")
    _put(operator, board, team_1=wolves, team_2=hawks)
    owner.delete(f"/api/v1/my/rosters/{wolves}")
    owner.patch(f"/api/v1/my/rosters/{hawks}", json={"enabled": False})
    got = _get(operator, board)
    assert got == {"options": [], "team_1": None, "team_2": None}
    # A new roster never takes over the deleted one's place on the board.
    _roster(owner, "Bears")
    assert _get(operator, board)["team_1"] is None


def test_deleting_the_team_does_not_stop_a_match(owner, operator, board):
    wolves = _roster(owner, "Wolves")
    _put(operator, board, team_1=wolves)
    team = owner.get("/api/v1/my/rosters").json()[0]["team_id"]
    owner.delete(f"/api/v1/admin/teams/{team}")
    got = _get(operator, board)
    assert (got["options"], got["team_1"]["id"]) == ([], wolves)
    # In use it can be sent again, but not chosen where it was not.
    assert _put(operator, board, team_1=wolves).status_code == 200
    assert _put(operator, board, team_2=wolves).status_code == 404


def test_choosing_checks_the_revision(owner, operator, board):
    wolves = _roster(owner, "Wolves")
    r = operator.put(
        f"/api/v1/board/rosters?{board}", json={"team_1": wolves},
        headers={"X-Expected-State-Revision": "999"},
    )
    assert r.status_code == 409
    assert _get(operator, board)["team_1"] is None


def test_public_bookmark_uses_the_owners_rosters(owner, operator, board):
    wolves = _roster(owner, "Wolves")
    q = "u=root&oid=liga"
    assert operator.get(f"/api/v1/board/rosters?{q}").status_code == 403
    owner.patch("/api/v1/overlays/liga", json={"public_control": True})
    assert _put(operator, q, team_1=wolves).status_code == 200
    assert _get(operator, q)["team_1"]["id"] == wolves
