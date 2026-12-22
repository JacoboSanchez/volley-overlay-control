"""Player rosters — private per-user player lists for global and custom teams."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from app.bootstrap import create_app
from app.db.models.roster import RosterPlayer
from tests.conftest import login_client

PLAYERS = [
    {"number": 7, "name": "Carla Soto", "position": "opposite"},
    {"number": 1, "name": "Marta Ruiz", "position": "setter", "available": False},
]


def _client(db_session, name="alice", role="user"):
    return login_client(TestClient(create_app()), db_session, name, role=role)


@pytest.fixture
def admin(db_session):
    return _client(db_session, "root", "admin")


@pytest.fixture
def alice(db_session):
    return _client(db_session)


@pytest.fixture
def global_team(admin):
    return admin.post("/api/v1/admin/teams", json={"name": "Wolves"}).json()["id"]


def _create(client, team_id, **fields):
    body = {"team_id": team_id, "category": "U16", "players": PLAYERS, **fields}
    r = client.post("/api/v1/my/rosters", json=body)
    assert r.status_code == 201, r.text
    return r.json()


def _list(client):
    return client.get("/api/v1/my/rosters").json()


def test_a_user_can_keep_a_roster_for_a_global_team(alice, admin, global_team):
    roster = _create(alice, global_team)
    assert roster["team_name"] == "Wolves"
    assert roster["enabled"] is True
    # Sorted by number, whatever order they were sent in.
    assert [(p["number"], p["available"]) for p in roster["players"]] == [(1, False), (7, True)]
    assert _list(alice) == [roster]
    # Private: the admin who owns the catalog does not see it.
    assert _list(admin) == []


def test_requires_login(db_session):
    assert TestClient(create_app()).get("/api/v1/my/rosters").status_code == 401


def test_other_users_cannot_touch_it(alice, admin, global_team):
    path = f"/api/v1/my/rosters/{_create(alice, global_team)['id']}"
    assert admin.patch(path, json={"category": "x"}).status_code == 404
    assert admin.delete(path).status_code == 404
    assert len(_list(alice)) == 1


def test_custom_team_must_be_the_callers(alice, admin):
    team = alice.post("/api/v1/teams/mine/custom", json={"name": "Mine"}).json()["id"]
    _create(alice, team)
    r = admin.post("/api/v1/my/rosters", json={"team_id": team})
    assert r.status_code == 404
    hers = admin.post("/api/v1/teams/mine/custom", json={"name": "Hers"}).json()["id"]
    roster = _create(admin, hers)
    r = admin.patch(f"/api/v1/my/rosters/{roster['id']}", json={"team_id": team})
    assert r.status_code == 404


def test_same_team_needs_different_categories(alice, global_team):
    first = _create(alice, global_team)
    r = alice.post("/api/v1/my/rosters", json={"team_id": global_team, "category": " u16 "})
    assert r.status_code == 409
    second = _create(alice, global_team, category="Senior")
    path = f"/api/v1/my/rosters/{second['id']}"
    assert alice.patch(path, json={"category": "U16"}).status_code == 409
    # Re-sending its own category is not a clash.
    assert alice.patch(
        f"/api/v1/my/rosters/{first['id']}", json={"category": "U16"},
    ).status_code == 200


def test_editing_players_keeps_their_ids(alice, global_team):
    roster = _create(alice, global_team)
    marta, carla = roster["players"]
    r = alice.patch(f"/api/v1/my/rosters/{roster['id']}", json={"players": [
        # Marta and the newcomer swap numbers around Carla, who leaves.
        {**marta, "number": 7, "name": "  Marta   Ruiz "},
        {"number": 1, "name": "Zoe"},
    ]})
    assert r.status_code == 200, r.text
    zoe, moved = r.json()["players"]
    assert (moved["id"], moved["number"], moved["name"]) == (marta["id"], 7, "Marta Ruiz")
    assert zoe["id"] not in (marta["id"], carla["id"])
    assert r.json()["category"] == "U16"


@pytest.mark.parametrize(("players", "status"), [
    ([{"number": 1, "name": "A"}, {"number": 1, "name": "B"}], 400),
    ([{"number": 1, "name": "   "}], 400),
    ([{"number": 1, "name": "A", "id": 999}], 404),
    ([{"number": 100, "name": "A"}], 422),
    ([{"number": 1, "name": "A", "position": "goalkeeper"}], 422),
    ([{"number": n, "name": "A"} for n in range(61)], 422),
])
def test_rejects_invalid_players(alice, global_team, players, status):
    roster = _create(alice, global_team)
    r = alice.patch(f"/api/v1/my/rosters/{roster['id']}", json={"players": players})
    assert r.status_code == status
    assert _list(alice) == [roster]


def test_roster_cap(alice, global_team, monkeypatch):
    monkeypatch.setattr("app.rosters_service.MAX_ROSTERS_PER_USER", 1)
    _create(alice, global_team)
    r = alice.post("/api/v1/my/rosters", json={"team_id": global_team, "category": "b"})
    assert r.status_code == 409


def test_listing_is_paged(alice, global_team):
    for category in ("a", "b", "c"):
        _create(alice, global_team, category=category)
    r = alice.get("/api/v1/my/rosters?limit=2&offset=1")
    assert r.headers["X-Total-Count"] == "3"
    assert [x["category"] for x in r.json()] == ["b", "c"]


def test_deleting_the_team_keeps_the_roster_for_reassignment(alice, admin, global_team):
    roster = _create(alice, global_team)
    # A rename is followed, and the last name is the one kept.
    admin.patch(f"/api/v1/admin/teams/{global_team}", json={"name": "Grey Wolves"})
    assert _list(alice)[0]["team_name"] == "Grey Wolves"
    assert admin.delete(f"/api/v1/admin/teams/{global_team}").status_code == 200

    orphan = _list(alice)[0]
    assert (orphan["team_id"], orphan["team_name"]) == (None, "Grey Wolves")
    assert orphan["players"] == roster["players"]
    # It can still be edited, and moved to another team.
    path = f"/api/v1/my/rosters/{roster['id']}"
    assert alice.patch(path, json={"category": "U18"}).status_code == 200
    other = admin.post("/api/v1/admin/teams", json={"name": "Hawks"}).json()["id"]
    moved = alice.patch(path, json={"team_id": other}).json()
    assert (moved["team_id"], moved["team_name"], moved["category"]) == (other, "Hawks", "U18")


def test_replacing_the_catalog_reattaches_rosters_by_name(alice, admin, global_team):
    gone = admin.post("/api/v1/admin/teams", json={"name": "Gone"}).json()["id"]
    _create(alice, global_team)
    _create(alice, gone)
    r = admin.post("/api/v1/admin/teams/import", json={"teams": {"Wolves": {}}, "replace": True})
    assert r.status_code == 200
    by_name = {x["team_name"]: x["team_id"] for x in _list(alice)}
    catalog = {t["name"]: t["id"] for t in alice.get("/api/v1/teams/catalog").json()}
    assert by_name == {"Wolves": catalog["Wolves"], "Gone": None}


def test_deleting_a_roster(alice, global_team):
    path = f"/api/v1/my/rosters/{_create(alice, global_team)['id']}"
    assert alice.delete(path).status_code == 200
    assert _list(alice) == []
    assert alice.delete(path).status_code == 404


def test_a_removed_players_id_is_never_reused(alice, global_team):
    roster = _create(alice, global_team)
    path = f"/api/v1/my/rosters/{roster['id']}"
    used = {p["id"] for p in roster["players"]}
    alice.patch(path, json={"players": []})
    new = alice.patch(path, json={"players": [{"number": 3, "name": "Zoe"}]}).json()
    assert new["players"][0]["id"] not in used


def test_control_characters_are_dropped(alice, global_team):
    roster = _create(
        alice, global_team, category="a\u0000b", players=[{"number": 1, "name": "Zo\te\u0000"}],
    )
    assert (roster["category"], roster["players"][0]["name"]) == ("a b", "Zo e")


def test_replacing_a_catalog_with_repeated_names_never_doubles_a_category(
    alice, admin, global_team,
):
    twin = admin.post("/api/v1/admin/teams", json={"name": "Twin"}).json()["id"]
    # Creating a repeated name upserts, but a rename can produce one.
    r = admin.patch(f"/api/v1/admin/teams/{twin}", json={"name": "Wolves"})
    assert r.status_code == 200
    first, second = _create(alice, global_team), _create(alice, twin)
    admin.post("/api/v1/admin/teams/import", json={"teams": {"Wolves": {}}, "replace": True})
    teams = {x["id"]: x["team_id"] for x in _list(alice)}
    assert teams[first["id"]] is not None
    assert teams[second["id"]] is None


def test_deleting_a_custom_team_keeps_its_roster(alice):
    team = alice.post("/api/v1/teams/mine/custom", json={"name": "Mine"}).json()["id"]
    _create(alice, team)
    assert alice.delete(f"/api/v1/teams/mine/{team}").status_code == 200
    assert [(r["team_id"], r["team_name"]) for r in _list(alice)] == [(None, "Mine")]


def test_deleting_the_user_deletes_the_rosters(alice, admin, db_session, global_team):
    _create(alice, global_team)
    team = alice.post("/api/v1/teams/mine/custom", json={"name": "Mine"}).json()["id"]
    _create(alice, team)
    r = admin.delete(f"/api/v1/admin/users/{alice.test_user_id}")
    assert r.status_code in (200, 204), r.text
    assert db_session.query(RosterPlayer).count() == 0
