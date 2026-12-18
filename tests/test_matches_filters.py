"""Report-list filters on ``GET /api/v1/matches`` (+ ``/days``, ``/facets``):
several day windows, event membership and team name."""
from __future__ import annotations

from fastapi.testclient import TestClient

from app.api import match_archive
from app.bootstrap import create_app
from app.db.engine import session_scope
from app.db.models.report import MatchReport
from app.overlay_key import make_skey
from tests.conftest import login_client

DAY = 86400.0
# 2026-12-12 12:00 UTC
T0 = 1797076800.0


def _archive(user_id, *, names=("Wolves", "Hawks"), ended=T0, mode="indoor",
             oid="court1", customization=None) -> str:
    if customization is None:
        customization = {"Team 1 Name": names[0], "Team 2 Name": names[1]}
    match_id = match_archive.archive_match(
        oid=make_skey(user_id, oid),
        final_state={
            "team_1": {"sets": 2}, "team_2": {"sets": 0},
            **({"config": {"mode": mode}} if mode else {}),
        },
        customization=customization,
        winning_team=1,
    )
    assert match_id is not None
    with session_scope() as db:
        db.query(MatchReport).filter_by(match_id=match_id).one().ended_at = ended
    return match_id


def _ids(client, query: str = "") -> list[str]:
    res = client.get(f"/api/v1/matches?limit=100{query}")
    assert res.status_code == 200, res.text
    body = res.json()
    assert body["count"] == len(body["matches"])
    return [m["match_id"] for m in body["matches"]]


def _days(client, query: str = "") -> list[str]:
    res = client.get(f"/api/v1/matches/days?tz=UTC{query}")
    assert res.status_code == 200, res.text
    return res.json()["days"]


def _event(client, name: str, match_ids: list[str]) -> int:
    res = client.post("/api/v1/tournaments", json={"name": name, "match_ids": match_ids})
    assert res.status_code == 201, res.text
    return res.json()["id"]


def test_ended_in_keeps_matches_in_any_window(auth_client, db_session):
    uid = auth_client.test_user_id
    d0 = _archive(uid, ended=T0)
    _archive(uid, ended=T0 + DAY)
    d2 = _archive(uid, ended=T0 + 2 * DAY)
    start = T0 - DAY / 2  # midnight of day 0
    one = f"&ended_in={start},{start + DAY}"
    assert _ids(auth_client, one) == [d0]
    two = f"{one}&ended_in={start + 2 * DAY},{start + 3 * DAY}"
    assert _ids(auth_client, two) == [d2, d0]
    # The window's end is exclusive, its start inclusive.
    assert _ids(auth_client, f"&ended_in={T0 - 10},{T0}") == []
    assert _ids(auth_client, f"&ended_in={T0},{T0 + 1}") == [d0]


def test_ended_in_combines_with_the_single_range(auth_client, db_session):
    uid = auth_client.test_user_id
    d0 = _archive(uid, ended=T0)
    _archive(uid, ended=T0 + DAY)
    query = f"&ended_in={T0 - 1},{T0 + 2 * DAY}&ended_to={T0 + 1}"
    assert _ids(auth_client, query) == [d0]


def test_ended_in_is_validated(auth_client, db_session):
    def get(q):
        return auth_client.get(f"/api/v1/matches?{q}").status_code
    assert get("ended_in=abc") == 422
    assert get("ended_in=1") == 422
    assert get("ended_in=1,2,3") == 422
    assert get("ended_in=5,5") == 422
    assert get("ended_in=9,1") == 422
    assert get("ended_in=nan,5") == 422
    assert get("ended_in=1,inf") == 422
    many = "&".join(f"ended_in={i},{i + 1}" for i in range(63))
    assert get(many) == 422
    assert get("&".join(f"ended_in={i},{i + 1}" for i in range(62))) == 200


def test_tournament_filters(auth_client, db_session):
    uid = auth_client.test_user_id
    a = _archive(uid, ended=T0)
    b = _archive(uid, ended=T0 + DAY)
    c = _archive(uid, ended=T0 + 2 * DAY)
    cup = _event(auth_client, "Cup", [a])
    league = _event(auth_client, "League", [a, b])
    assert _ids(auth_client, f"&tournament_id={cup}") == [a]
    assert _ids(auth_client, f"&tournament_id={league}") == [b, a]
    assert _ids(auth_client, "&no_tournament=true") == [c]
    assert _ids(auth_client, "&no_tournament=false") == [c, b, a]
    # Combined with the picker's "not in this event".
    assert _ids(auth_client, f"&tournament_id={league}&not_in_tournament={cup}") == [b]
    assert _ids(auth_client, f"&tournament_id={cup}&no_tournament=true") == []
    assert _days(auth_client, f"&tournament_id={cup}") == ["2026-12-12"]
    assert _days(auth_client, "&no_tournament=true") == ["2026-12-14"]
    for path in ("matches", "matches/days"):
        assert auth_client.get(f"/api/v1/{path}?tournament_id=999999").status_code == 404
        assert auth_client.get(f"/api/v1/{path}?tournament_id=0").status_code == 422


def test_team_filter_matches_either_side_ignoring_case(auth_client, db_session):
    uid = auth_client.test_user_id
    a = _archive(uid, names=("Harbor Herons", "Delta Spikers"), ended=T0)
    b = _archive(uid, names=("Ridge Aces", "Harbor Herons"), ended=T0 + DAY)
    c = _archive(uid, names=("Ridge Aces", "Metro Blockers"), ended=T0 + 2 * DAY)
    assert _ids(auth_client, "&team=harbor") == [b, a]
    assert _ids(auth_client, "&team=RIDGE%20ACES") == [c, b]
    assert _ids(auth_client, "&team=%20%20spik%20") == [a]
    assert _ids(auth_client, "&team=nobody") == []
    assert _days(auth_client, "&team=metro") == ["2026-12-14"]
    assert _days(auth_client, "&team=nobody") == []
    # Blank or over-long means "no filter", never an error.
    assert _ids(auth_client, "&team=%20") == [c, b, a]
    assert _ids(auth_client, "&team=" + "x" * 201) == [c, b, a]
    assert _days(auth_client, "&team=" + "x" * 5000) == ["2026-12-14", "2026-12-13", "2026-12-12"]
    # LIKE wildcards are literal text.
    assert _ids(auth_client, "&team=%25") == []
    assert _ids(auth_client, "&team=_") == []


def test_team_filter_folds_case_beyond_ascii(auth_client, db_session):
    uid = auth_client.test_user_id
    a = _archive(uid, names=("ÁGUILAS Ñu", "Straße"))
    assert _ids(auth_client, "&team=águilas%20ñ") == [a]
    assert _ids(auth_client, "&team=STRASSE") == [a]


def test_team_filter_reads_the_keys_the_list_shows(auth_client, db_session):
    uid = auth_client.test_user_id
    legacy = _archive(uid, ended=T0, customization={
        "Team 1 Text Name": "Legacy Lions", "team_2_name": "Snake Sharks",
    })
    # A blank canonical key falls through to the next one, as in the list.
    blank = _archive(uid, ended=T0 + DAY, customization={
        "Team 1 Name": "   ", "name1": "Fallback Foxes", "Team 2 Name": "Away",
    })
    unnamed = _archive(uid, ended=T0 + 2 * DAY, customization={})
    assert _ids(auth_client, "&team=lions") == [legacy]
    assert _ids(auth_client, "&team=sharks") == [legacy]
    assert _ids(auth_client, "&team=foxes") == [blank]
    # An unnamed side shows as a localized placeholder; it has no name to match.
    assert unnamed not in _ids(auth_client, "&team=team")
    shown = {m["match_id"]: m for m in auth_client.get("/api/v1/matches").json()["matches"]}
    assert shown[blank]["team_1_name"] == "Fallback Foxes"


def test_filters_combine_and_count_follows(auth_client, db_session):
    uid = auth_client.test_user_id
    keep = _archive(uid, names=("Harbor Herons", "Ridge Aces"), ended=T0, mode="beach")
    other_mode = _archive(uid, names=("Harbor Herons", "Ridge Aces"), ended=T0 + 60)
    other_day = _archive(uid, names=("Harbor Herons", "Ridge Aces"), ended=T0 + 3 * DAY, mode="beach")
    other_team = _archive(uid, names=("Delta", "Metro"), ended=T0 + 120, mode="beach")
    outside = _archive(uid, names=("Harbor Herons", "Ridge Aces"), ended=T0 + 180, mode="beach")
    cup = _event(auth_client, "Cup", [keep, other_mode, other_day, other_team])
    assert outside
    query = (
        f"&mode=beach&team=heron&tournament_id={cup}"
        f"&ended_in={T0 - 1},{T0 + DAY}&ended_in={T0 + 10 * DAY},{T0 + 11 * DAY}"
    )
    res = auth_client.get(f"/api/v1/matches?limit=1{query}").json()
    assert res["count"] == 1
    assert [m["match_id"] for m in res["matches"]] == [keep]
    # ``count`` is the filtered total, not the page length.
    page = auth_client.get("/api/v1/matches?limit=1&team=heron").json()
    assert page["count"] == 4 and len(page["matches"]) == 1


def test_filters_respect_the_scoreboard(auth_client, db_session):
    uid = auth_client.test_user_id
    one = _archive(uid, names=("Wolves", "Hawks"), oid="court1")
    _archive(uid, names=("Wolves", "Owls"), oid="court2", ended=T0 + DAY)
    assert _ids(auth_client, "&oid=court1&team=wolves") == [one]
    assert _ids(auth_client, "&oid=court1&team=owls") == []
    assert _days(auth_client, "&oid=court1&team=wolves") == ["2026-12-12"]


def test_facets_list_only_what_the_archive_holds(auth_client, db_session):
    uid = auth_client.test_user_id
    assert auth_client.get("/api/v1/matches/facets").json() == {"modes": [], "teams": []}
    _archive(uid, names=("ridge Aces", "Harbor Herons"))
    _archive(uid, names=("Harbor Herons", "Delta Spikers"), oid="court2", ended=T0 + 1)
    _archive(uid, ended=T0 + 2, customization={})
    one = auth_client.get("/api/v1/matches/facets")
    assert one.status_code == 200, one.text
    assert one.json() == {
        "modes": ["indoor"],
        "teams": ["Delta Spikers", "Harbor Herons", "ridge Aces"],
    }
    _archive(uid, names=("Net Ninjas", "Spin Kings"), mode="table_tennis", ended=T0 + 3)
    _archive(uid, names=("Sand A", "Sand B"), mode="beach", ended=T0 + 4)
    _archive(uid, names=("Old A", "Old B"), mode=None, ended=T0 + 5)
    several = auth_client.get("/api/v1/matches/facets").json()
    assert several["modes"] == ["indoor", "beach", "table_tennis"]
    assert "Old A" in several["teams"] and "Team 1" not in several["teams"]
    scoped = auth_client.get("/api/v1/matches/facets?oid=court2").json()
    assert scoped == {"modes": ["indoor"], "teams": ["Delta Spikers", "Harbor Herons"]}
    assert auth_client.get("/api/v1/matches/facets?oid=ghost").json() == {"modes": [], "teams": []}


def test_facets_cap_the_team_list(auth_client, db_session, monkeypatch):
    monkeypatch.setattr(match_archive, "MAX_FACET_TEAMS", 3)
    uid = auth_client.test_user_id
    for i in range(3):
        _archive(uid, names=(f"A{i}", f"B{i}"), ended=T0 + i)
    assert auth_client.get("/api/v1/matches/facets").json()["teams"] == ["A0", "A1", "A2"]


def test_other_users_matches_never_leak(db_session):
    owner = TestClient(create_app())
    login_client(owner, db_session, username="filters-owner")
    mine = _archive(owner.test_user_id, names=("Mine A", "Mine B"))
    cup = _event(owner, "Cup", [mine])
    other = TestClient(create_app())
    login_client(other, db_session, username="filters-other")
    theirs = _archive(other.test_user_id, names=("Mine A", "Theirs"), mode="beach")

    assert _ids(other, "&team=mine") == [theirs]
    assert _ids(other, "&no_tournament=true") == [theirs]
    assert other.get(f"/api/v1/matches?tournament_id={cup}").status_code == 404
    assert other.get(f"/api/v1/matches/days?tournament_id={cup}").status_code == 404
    assert other.get("/api/v1/matches/facets").json() == {
        "modes": ["beach"], "teams": ["Mine A", "Theirs"],
    }
    assert owner.get("/api/v1/matches/facets").json() == {
        "modes": ["indoor"], "teams": ["Mine A", "Mine B"],
    }
    assert _ids(owner, "&team=theirs") == []


def test_filters_need_a_login(db_session):
    anon = TestClient(create_app())
    assert anon.get("/api/v1/matches/facets").status_code == 401
    assert anon.get("/api/v1/matches?team=x").status_code == 401
