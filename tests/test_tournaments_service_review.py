"""Tournaments: migration data safety, add atomicity and edit semantics."""
from __future__ import annotations

from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select, text
from sqlalchemy.dialects import postgresql
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app import tournaments_service
from app.api import match_archive
from app.bootstrap import create_app
from app.db import Base
from app.db.models.report import MatchReport
from app.db.models.tournament import Tournament, TournamentMatch
from app.db.models.user import User
from app.overlay_key import make_skey
from tests.conftest import login_client

pytestmark = pytest.mark.usefixtures("clean_sessions")

ALEMBIC_INI = Path(__file__).resolve().parent.parent / "alembic.ini"


@pytest.fixture
def client(db_session):
    with TestClient(create_app()) as c:
        login_client(c, db_session)
        yield c


def _archive(user_id, oid="court1"):
    return match_archive.archive_match(
        oid=make_skey(user_id, oid),
        final_state={"team_1": {"sets": 3}, "team_2": {"sets": 1}},
        customization={"Team 1 Name": "Wolves", "Team 2 Name": "Hawks"},
        winning_team=1,
    )


def _create(client, name="Winter Cup", **extra):
    res = client.post("/api/v1/tournaments", json={"name": name, **extra})
    assert res.status_code == 201, res.text
    return res.json()


# -- migrations -----------------------------------------------------------


def _phase_ids(engine):
    with engine.begin() as conn:
        return conn.execute(
            text("SELECT phase_id FROM tournament_matches ORDER BY id")
        ).scalars().all()


def test_phase_migrations_keep_matches_filed_under_their_phase(tmp_path, monkeypatch):
    """0009/0010 must not clear ``tournament_matches.phase_id`` on SQLite.

    A batch rebuild of ``tournament_phases`` drops the old table; with foreign
    keys enforced that fires ``ON DELETE SET NULL`` on every match filed under
    a phase. Upgrades add the columns in place and downgrades rebuild with FK
    actions off — this pins the outcome in both directions.
    """
    url = f"sqlite:///{tmp_path / 'phases.db'}"
    monkeypatch.setenv("DATABASE_URL", url)
    cfg = Config(str(ALEMBIC_INI))
    cfg.set_main_option("sqlalchemy.url", url)
    command.upgrade(cfg, "0008_tournaments")

    engine = create_engine(url)
    with engine.begin() as conn:
        conn.execute(text(
            "INSERT INTO users "
            "(id, username, password_hash, role, is_active, must_change_password, "
            "storage_namespace) VALUES (1, 'alice', 'x', 'user', 1, 0, 'ns')"
        ))
        conn.execute(text(
            "INSERT INTO match_reports "
            "(id, match_id, user_id, oid, final_state, customization, audit_log) "
            "VALUES (1, 'match_abc_1', 1, 'oid-a', '{}', '{}', '[]')"
        ))
        conn.execute(text(
            "INSERT INTO tournaments (id, user_id, name, share_token) "
            "VALUES (1, 1, 'Cup', 'tok')"
        ))
        conn.execute(text(
            "INSERT INTO tournament_phases (id, tournament_id, name, position) "
            "VALUES (7, 1, 'Final', 0)"
        ))
        conn.execute(text(
            "INSERT INTO tournament_matches (id, tournament_id, match_report_id, phase_id) "
            "VALUES (1, 1, 1, 7)"
        ))

    command.upgrade(cfg, "0009_tournament_phase_kinds")
    assert _phase_ids(engine) == [7]
    command.upgrade(cfg, "head")
    assert _phase_ids(engine) == [7]
    with engine.begin() as conn:
        flags = conn.execute(text(
            "SELECT is_group, decides_winner, auto_add_target FROM tournament_phases"
        )).one()
    assert [bool(f) for f in flags] == [False, False, False]

    command.downgrade(cfg, "0009_tournament_phase_kinds")
    assert _phase_ids(engine) == [7]
    command.downgrade(cfg, "0008_tournaments")
    assert _phase_ids(engine) == [7]
    with engine.begin() as conn:
        columns = [row[1] for row in conn.execute(text("PRAGMA table_info(tournament_phases)"))]
        phases = conn.execute(text("SELECT id, name FROM tournament_phases")).all()
    engine.dispose()
    assert columns == ["id", "tournament_id", "name", "position"]
    assert [tuple(p) for p in phases] == [(7, "Final")]


# -- add_matches ----------------------------------------------------------


def test_add_matches_is_undone_by_a_rollback(tmp_path):
    """The add must stay inside the caller's transaction.

    On pysqlite a ``SAVEPOINT`` that follows only SELECTs opens — and its
    ``RELEASE`` commits — the transaction, so per-row savepoints made every
    added row permanent at once. This uses a real file database and plain
    sessions: after a rollback nothing may be left behind.
    """
    engine = create_engine(f"sqlite:///{tmp_path / 'atomic.db'}")
    Base.metadata.create_all(engine)
    with Session(engine) as db:
        user = User(username="alice", password_hash="x", storage_namespace="ns")
        db.add(user)
        db.flush()
        db.add_all(
            MatchReport(
                match_id=f"m{i}", user_id=user.id, oid="court1",
                final_state={}, customization={}, audit_log=[],
            )
            for i in range(3)
        )
        tournament = Tournament(user_id=user.id, name="Cup", share_token="tok")
        db.add(tournament)
        db.commit()
        uid, tid = user.id, tournament.id

    with Session(engine) as db:
        assert tournaments_service.add_matches(db, uid, tid, ["m0", "m1", "m2"]) == 3
        db.rollback()

    with Session(engine) as db:
        assert tournaments_service.match_count(db, tid) == 0
        # And the same add commits whole when the caller commits.
        assert tournaments_service.add_matches(db, uid, tid, ["m0", "m1", "m2"]) == 3
        db.commit()
    with Session(engine) as db:
        assert tournaments_service.match_count(db, tid) == 3
    engine.dispose()


def test_add_matches_does_not_hide_other_integrity_errors(client, db_session, monkeypatch):
    """Only the duplicate pair is skipped; a vanished phase still fails."""
    uid = client.test_user_id
    match_id = _archive(uid)
    t = _create(client)
    # The phase passed validation, then a concurrent save deleted it.
    monkeypatch.setattr(tournaments_service, "_phase_of", lambda *a, **k: None)
    with pytest.raises(IntegrityError):
        tournaments_service.add_matches(db_session, uid, t["id"], [match_id], 999_999)
    db_session.rollback()
    assert tournaments_service.match_count(db_session, t["id"]) == 0


def test_add_matches_counts_only_new_rows(client, db_session):
    uid = client.test_user_id
    m1, m2 = _archive(uid), _archive(uid)
    t = _create(client, match_ids=[m1])
    res = client.post(
        f"/api/v1/tournaments/{t['id']}/matches",
        json={"match_ids": [m1, m2, m2, "unknown"]},
    )
    assert res.status_code == 200
    assert res.json() == {"requested": 4, "changed": 1, "match_count": 2}
    rows = db_session.execute(
        select(TournamentMatch).where(TournamentMatch.tournament_id == t["id"])
    ).scalars().all()
    assert len(rows) == 2


# -- edits ----------------------------------------------------------------


def test_writers_lock_the_tournament_row(db_session, monkeypatch):
    """Overlapping edits of one tournament are serialized on PostgreSQL."""
    seen = []
    real_execute = db_session.execute

    def spy(stmt, *args, **kwargs):
        seen.append(str(stmt.compile(dialect=postgresql.dialect())))
        return real_execute(stmt, *args, **kwargs)

    monkeypatch.setattr(db_session, "execute", spy)
    with pytest.raises(tournaments_service.TournamentNotFoundError):
        tournaments_service.update_tournament(db_session, 1, 1, name="x")
    assert "FOR UPDATE" in seen[0]
    seen.clear()
    with pytest.raises(tournaments_service.TournamentNotFoundError):
        tournaments_service.get_tournament(db_session, 1, 1)
    assert "FOR UPDATE" not in seen[0]


def test_patch_with_only_a_name_keeps_phases_and_auto_add(client, db_session):
    from app import overlays_service

    overlays_service.create_overlay(db_session, client.test_user_id, "court1")
    db_session.commit()
    t = _create(
        client,
        auto_add_oids=["court1"],
        phases=[{"name": "Groups", "is_group": True}, {"name": "Final", "decides_winner": True}],
    )
    res = client.patch(f"/api/v1/tournaments/{t['id']}", json={"name": "Spring Cup"})
    assert res.status_code == 200, res.text
    body = res.json()
    assert body["name"] == "Spring Cup"
    assert body["auto_add_oids"] == ["court1"]
    assert body["phases"] == t["phases"]


def test_patch_with_nothing_changes_nothing(client):
    t = _create(client, phases=[{"name": "Final"}])
    res = client.patch(f"/api/v1/tournaments/{t['id']}", json={})
    assert res.status_code == 200
    assert (res.json()["name"], res.json()["phases"]) == (t["name"], t["phases"])


def test_create_rejects_a_phase_id(client):
    other = _create(client, name="Other", phases=[{"name": "Final"}])
    res = client.post("/api/v1/tournaments", json={
        "name": "Cup", "phases": [{"id": other["phases"][0]["id"], "name": "Final"}],
    })
    assert res.status_code == 400
    assert res.json()["detail"] == "Unknown phase."
    assert [t["name"] for t in client.get("/api/v1/tournaments").json()] == ["Other"]


def test_length_limits_apply_to_the_collapsed_name(client):
    padded_phase = "Semi" + " " * 60 + "final"
    padded_name = "Winter" + " " * 200 + "Cup"
    t = _create(client, name=padded_name, phases=[{"name": padded_phase}])
    assert t["name"] == "Winter Cup"
    assert [p["name"] for p in t["phases"]] == ["Semi final"]
    res = client.patch(f"/api/v1/tournaments/{t['id']}", json={"name": padded_name + "  "})
    assert res.status_code == 200 and res.json()["name"] == "Winter Cup"
    # Still too long once collapsed.
    assert client.post("/api/v1/tournaments", json={"name": "x" * 121}).status_code == 422
    assert client.post("/api/v1/tournaments", json={"name": "   "}).status_code == 400


def test_matches_filter_by_someone_elses_tournament_is_not_found(client):
    for path in ("/api/v1/matches", "/api/v1/matches/days"):
        res = client.get(path, params={"not_in_tournament": 424242})
        assert res.status_code == 404, path
        assert res.json()["detail"] == "Event not found."
