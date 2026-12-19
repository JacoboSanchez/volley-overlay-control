"""Report-list filters on ``GET /api/v1/matches`` (+ ``/days``, ``/facets``):
several day windows, event membership and team name."""
from __future__ import annotations

import json
import unicodedata
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text

from app.api import match_archive
from app.bootstrap import create_app
from app.db.engine import session_scope
from app.db.models.report import MatchReport
from app.team_names import MAX_TEAM_FILTER
from tests.conftest import login_client
from tests.helpers.matches import archive_match

ALEMBIC_INI = Path(__file__).resolve().parent.parent / "alembic.ini"

DAY = 86400.0
# 2026-12-12 12:00 UTC
T0 = 1797076800.0


def _archive(user_id, *, names=("Wolves", "Hawks"), ended=T0, mode="indoor",
             oid="court1", customization=None) -> str:
    return archive_match(
        user_id, oid, sets=(2, 0), names=names, customization=customization,
        mode=mode, ended=ended,
    )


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
    assert _days(auth_client, f"&tournament_id={cup}") == ["2026-12-12"]
    assert _days(auth_client, "&no_tournament=true") == ["2026-12-14"]
    for path in ("matches", "matches/days"):
        assert auth_client.get(f"/api/v1/{path}?tournament_id=999999").status_code == 404
        assert auth_client.get(f"/api/v1/{path}?tournament_id=0").status_code == 422
        # "In this event" and "in no event" contradict each other.
        both = auth_client.get(f"/api/v1/{path}?tournament_id={cup}&no_tournament=true")
        assert both.status_code == 422, both.text
        assert auth_client.get(
            f"/api/v1/{path}?tournament_id={cup}&no_tournament=false",
        ).status_code == 200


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
    # Blank means "no filter"; longer than any name can be matches nothing.
    assert _ids(auth_client, "&team=%20") == [c, b, a]
    assert _ids(auth_client, "&team=" + "x" * MAX_TEAM_FILTER) == []
    assert _ids(auth_client, "&team=" + "x" * (MAX_TEAM_FILTER + 1)) == []
    assert _days(auth_client, "&team=" + "x" * 5000) == []
    # Surrounding blanks are not part of the term, however many there are.
    assert _ids(auth_client, "&team=" + "%20" * 300 + "spik") == [a]
    # LIKE wildcards are literal text.
    assert _ids(auth_client, "&team=%25") == []
    assert _ids(auth_client, "&team=_") == []
    assert _ids(auth_client, "&team=%5C") == []
    odd = _archive(uid, names=("100% Volley", "Under_Score\\Slash"), ended=T0 + 3 * DAY)
    assert _ids(auth_client, "&team=0%25%20v") == [odd]
    assert _ids(auth_client, "&team=r_s") == [odd]
    assert _ids(auth_client, "&team=e%5Cs") == [odd]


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


def test_team_filter_ignores_how_accents_are_composed(auth_client, db_session):
    uid = auth_client.test_user_id
    composed = unicodedata.normalize("NFC", "José Ñandú")
    decomposed = unicodedata.normalize("NFD", "José Ñandú")
    assert composed != decomposed
    a = _archive(uid, names=(composed, "Away"), ended=T0)
    b = _archive(uid, names=("Home", decomposed), ended=T0 + DAY)
    for term in (composed, decomposed, composed.upper(), "ＪＯＳÉ"):
        res = auth_client.get("/api/v1/matches", params={"team": term})
        assert [m["match_id"] for m in res.json()["matches"]] == [b, a], term


def test_team_filter_agrees_with_the_names_the_list_shows(auth_client, db_session):
    """The filter reads the same resolution as the list: padded names are
    trimmed, non-strings skipped, and a ``Team N`` placeholder is only "no
    name" on its own side."""
    uid = auth_client.test_user_id
    padded = _archive(uid, ended=T0, customization={
        "Team 1 Name": "  Padded Pumas  ", "Team 2 Name": "\tTabbed Tigers\n",
    })
    typed = _archive(uid, ended=T0 + DAY, customization={
        "Team 1 Name": 12345, "Team 1 Text Name": ["x"], "name1": "Typed Terns",
        "Team 2 Name": None, "team_2_name": {"a": 1},
    })
    # Side 1 is literally called "Team 2" (a real name there); side 2 still
    # carries its own placeholder (no name).
    crossed = _archive(uid, ended=T0 + 2 * DAY, customization={
        "Team 1 Name": "Team 2", "Team 2 Name": "Team 2",
    })
    own = _archive(uid, ended=T0 + 3 * DAY, customization={
        "Team 1 Name": "Team 1", "Team 2 Name": " Team 2 ",
    })
    assert _ids(auth_client, "&team=padded%20pumas") == [padded]
    assert _ids(auth_client, "&team=tabbed%20tigers") == [padded]
    assert _ids(auth_client, "&team=terns") == [typed]
    assert _ids(auth_client, "&team=12345") == []
    assert _ids(auth_client, "&team=team%202") == [crossed]
    assert _ids(auth_client, "&team=team%201") == []
    shown = {m["match_id"]: m for m in auth_client.get("/api/v1/matches").json()["matches"]}
    assert shown[padded]["team_1_name"] == "Padded Pumas"
    assert shown[padded]["team_2_name"] == "Tabbed Tigers"
    assert (shown[typed]["team_1_name"], shown[typed]["team_2_name"]) == ("Typed Terns", None)
    assert (shown[crossed]["team_1_name"], shown[crossed]["team_2_name"]) == ("Team 2", None)
    assert (shown[own]["team_1_name"], shown[own]["team_2_name"]) == (None, None)
    assert auth_client.get("/api/v1/matches/facets").json()["teams"] == [
        "Padded Pumas", "Tabbed Tigers", "Team 2", "Typed Terns",
    ]


def test_team_names_follow_a_changed_customization(auth_client, db_session):
    uid = auth_client.test_user_id
    match_id = _archive(uid, names=("Before", "Away"))
    with session_scope() as db:
        row = db.query(MatchReport).filter_by(match_id=match_id).one()
        assert (row.team_1_name, row.team_1_key) == ("Before", "before")
        row.customization = {"Team 1 Name": "AFTER", "Team 2 Name": "Team 2"}
    with session_scope() as db:
        row = db.query(MatchReport).filter_by(match_id=match_id).one()
        assert (row.team_1_name, row.team_1_key) == ("AFTER", "after")
        assert (row.team_2_name, row.team_2_key) == (None, None)
    assert _ids(auth_client, "&team=after") == [match_id]
    assert _ids(auth_client, "&team=before") == []


BULK = 8500


def test_a_broad_team_term_over_many_names(auth_client, db_session):
    """One letter that occurs in thousands of distinct names: the filter is a
    column test, so there is no list of names to outgrow a statement.

    The size is the point. Binding every matching name once per side needs
    ``4 * BULK`` parameters here, past SQLite's limit of 32766 — which is how
    this request used to answer 500."""
    uid = auth_client.test_user_id
    with session_scope() as db:
        db.add_all([
            MatchReport(
                match_id=f"match_bulk_{i}", user_id=uid, oid="court1",
                ended_at=T0 + i, final_state={},
                customization={"Team 1 Name": f"Club {i:05d}", "Team 2 Name": f"Rival {i:05d}"},
                audit_log=[],
            )
            for i in range(BULK)
        ])
    res = auth_client.get("/api/v1/matches?team=c&limit=5")
    assert res.status_code == 200, res.text
    body = res.json()
    assert body["count"] == BULK and len(body["matches"]) == 5
    assert auth_client.get("/api/v1/matches?team=club%2001234").json()["count"] == 1
    assert len(_days(auth_client, "&team=l")) == 1
    facets = auth_client.get("/api/v1/matches/facets").json()
    assert len(facets["teams"]) == match_archive.MAX_FACET_TEAMS
    assert facets["teams"][0] == "Club 00000"


def test_ended_in_leaves_out_matches_without_an_end_time(auth_client, db_session):
    uid = auth_client.test_user_id
    ended = _archive(uid, ended=T0)
    open_ended = _archive(uid, ended=T0 + 1)
    with session_scope() as db:
        db.query(MatchReport).filter_by(match_id=open_ended).one().ended_at = None
    assert set(_ids(auth_client)) == {ended, open_ended}
    assert _ids(auth_client, f"&ended_in={T0 - DAY},{T0 + DAY}") == [ended]
    assert _ids(auth_client, f"&ended_in=-1,{T0 + DAY}") == [ended]
    assert _ids(auth_client, f"&ended_from=0&ended_to={T0 + DAY}") == [ended]
    assert _days(auth_client) == ["2026-12-12"]


def test_count_follows_ended_in_across_pages(auth_client, db_session):
    uid = auth_client.test_user_id
    inside = [_archive(uid, ended=T0 + i) for i in range(5)]
    _archive(uid, ended=T0 + 5 * DAY)
    window = f"&ended_in={T0 - 1},{T0 + DAY}"
    seen: list[str] = []
    for offset in (0, 2, 4):
        page = auth_client.get(f"/api/v1/matches?limit=2&offset={offset}{window}").json()
        assert page["count"] == 5
        seen += [m["match_id"] for m in page["matches"]]
    assert seen == inside[::-1]


def test_team_filter_with_not_in_tournament(auth_client, db_session):
    """The Add-matches dialog: a team search among the matches not yet in the event."""
    uid = auth_client.test_user_id
    filed = _archive(uid, names=("Harbor Herons", "Ridge Aces"), ended=T0)
    free = _archive(uid, names=("Harbor Herons", "Delta"), ended=T0 + DAY)
    other = _archive(uid, names=("Metro", "Delta"), ended=T0 + 2 * DAY)
    cup = _event(auth_client, "Cup", [filed])
    league = _event(auth_client, "League", [free, other])
    assert _ids(auth_client, f"&team=heron&not_in_tournament={cup}") == [free]
    assert _ids(auth_client, f"&team=delta&not_in_tournament={cup}") == [other, free]
    assert _ids(auth_client, f"&team=heron&not_in_tournament={league}") == [filed]
    assert _ids(
        auth_client, f"&team=heron&not_in_tournament={cup}&tournament_id={league}",
    ) == [free]
    assert _ids(auth_client, f"&team=heron&not_in_tournament={cup}&no_tournament=true") == []
    assert _days(auth_client, f"&team=heron&not_in_tournament={cup}") == ["2026-12-13"]


def test_days_with_a_scoreboard_and_a_tournament(auth_client, db_session):
    uid = auth_client.test_user_id
    a = _archive(uid, oid="court1", ended=T0)
    b = _archive(uid, oid="court2", ended=T0 + DAY)
    c = _archive(uid, oid="court1", ended=T0 + 2 * DAY)
    _archive(uid, oid="court1", ended=T0 + 3 * DAY)
    cup = _event(auth_client, "Cup", [a, b, c])
    assert _days(auth_client, f"&tournament_id={cup}") == [
        "2026-12-14", "2026-12-13", "2026-12-12",
    ]
    assert _days(auth_client, f"&oid=court1&tournament_id={cup}") == ["2026-12-14", "2026-12-12"]
    assert _days(auth_client, f"&oid=court2&tournament_id={cup}") == ["2026-12-13"]
    assert _days(auth_client, f"&oid=ghost&tournament_id={cup}") == []
    assert _days(auth_client, "&oid=court1&no_tournament=true") == ["2026-12-15"]


@pytest.mark.parametrize("backend_filter", [
    match_archive.MatchFilter(team=None),
    match_archive.MatchFilter(team="   "),
    match_archive.NO_FILTER,
])
def test_a_blank_filter_is_no_filter(auth_client, db_session, backend_filter):
    uid = auth_client.test_user_id
    _archive(uid)
    assert match_archive.count_matches(user_id=uid, filters=backend_filter) == 1
    assert len(match_archive.list_matches(user_id=uid, filters=backend_filter)) == 1
    assert match_archive.list_match_times(user_id=uid, filters=backend_filter) == [T0]


def test_team_name_migration_backfills_and_reverts(tmp_path, monkeypatch):
    """0011 fills the name columns from each report's customization without
    rebuilding ``match_reports`` (which would cascade-delete tournament
    memberships on SQLite), and its downgrade keeps rows and memberships."""
    url = f"sqlite:///{tmp_path / 'names.db'}"
    monkeypatch.setenv("DATABASE_URL", url)
    cfg = Config(str(ALEMBIC_INI))
    cfg.set_main_option("sqlalchemy.url", url)
    command.upgrade(cfg, "0010_tournament_auto_add_phase")

    decomposed = unicodedata.normalize("NFD", "ÁGUILAS Straße")
    customizations = {
        1: {"Team 1 Name": "  Harbor Herons ", "Team 2 Name": "Team 2"},
        2: {"Team 1 Name": "   ", "Team 1 Text Name": 7, "name1": decomposed,
            "Team 2 Name": "Team 1"},
        3: {},
        4: None,
        5: ["not", "a", "mapping"],
    }
    engine = create_engine(url)
    with engine.begin() as conn:
        conn.execute(text(
            "INSERT INTO users "
            "(id, username, password_hash, role, is_active, must_change_password, "
            "storage_namespace) VALUES (1, 'alice', 'x', 'user', 1, 0, 'ns')"
        ))
        for row_id, customization in customizations.items():
            conn.execute(
                text(
                    "INSERT INTO match_reports "
                    "(id, match_id, user_id, oid, final_state, customization, audit_log) "
                    "VALUES (:id, :match_id, 1, 'oid-a', '{}', :customization, '[]')"
                ),
                {
                    "id": row_id, "match_id": f"match_abc_{row_id}",
                    "customization": json.dumps(
                        {} if customization is None else customization,
                    ) if row_id != 4 else "null",
                },
            )
        conn.execute(text(
            "INSERT INTO tournaments (id, user_id, name, share_token) "
            "VALUES (1, 1, 'Cup', 'tok')"
        ))
        for row_id in customizations:
            conn.execute(text(
                "INSERT INTO tournament_matches (id, tournament_id, match_report_id) "
                f"VALUES ({row_id}, 1, {row_id})"
            ))

    def memberships() -> list[int]:
        with engine.begin() as conn:
            return [r[0] for r in conn.execute(text(
                "SELECT match_report_id FROM tournament_matches ORDER BY match_report_id"
            ))]

    command.upgrade(cfg, "0011_match_report_team_names")
    assert memberships() == [1, 2, 3, 4, 5]
    with engine.begin() as conn:
        rows = {r[0]: tuple(r[1:]) for r in conn.execute(text(
            "SELECT id, team_1_name, team_1_key, team_2_name, team_2_key "
            "FROM match_reports ORDER BY id"
        ))}
    assert rows == {
        1: ("Harbor Herons", "harbor herons", None, None),
        # "Team 1" on side 2 is a name, not that side's placeholder.
        2: (decomposed, "águilas strasse", "Team 1", "team 1"),
        3: (None, None, None, None),
        4: (None, None, None, None),
        5: (None, None, None, None),
    }
    assert rows[2][1] == unicodedata.normalize("NFC", "águilas strasse")

    command.downgrade(cfg, "0010_tournament_auto_add_phase")
    assert memberships() == [1, 2, 3, 4, 5]
    with engine.begin() as conn:
        columns = {r[1] for r in conn.execute(text("PRAGMA table_info(match_reports)"))}
        kept = conn.execute(text(
            "SELECT customization FROM match_reports WHERE id = 1"
        )).scalar_one()
        assert conn.execute(text("PRAGMA foreign_key_check")).all() == []
    assert not columns & {"team_1_name", "team_2_name", "team_1_key", "team_2_key"}
    assert json.loads(kept) == customizations[1]

    # And forward again over the same data.
    command.upgrade(cfg, "head")
    assert memberships() == [1, 2, 3, 4, 5]
    engine.dispose()


def test_the_migration_and_the_app_resolve_names_alike():
    """The migration carries a frozen copy of the resolution; at the time it
    was written it must agree with what new reports get."""
    import importlib.util

    from app.team_names import stored_team_name, team_search_key
    path = ALEMBIC_INI.parent / "migrations" / "versions" / "0011_match_report_team_names.py"
    spec = importlib.util.spec_from_file_location("m0011", path)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    samples = [
        {}, {"Team 1 Name": " A ", "Team 2 Name": "Team 2"}, {"Team 1 Name": "Team 2"},
        {"Team 1 Name": 3, "name1": "ＦＵＬＬ Ｗidth"}, {"team_2_name": "Straße"},
        {"Team 1 Name": "", "Team 1 Text Name": "\t", "team_1_name": "İstanbul"},
    ]
    for customization in samples:
        for team in (1, 2):
            name = stored_team_name(customization, team)
            assert module._stored_name(customization, team) == name
            assert module._search_key(name) == team_search_key(name)
