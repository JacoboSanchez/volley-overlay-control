"""Tournaments: owner API, share-token report access, public page, auto-add."""
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from app import overlays_service, tournaments_service
from app.api import match_archive
from app.bootstrap import create_app
from app.db.models.tournament import TournamentAutoAdd, TournamentMatch
from app.overlay_key import make_skey
from tests.conftest import login_client, make_user

pytestmark = pytest.mark.usefixtures("clean_sessions")


@pytest.fixture
def client(db_session):
    with TestClient(create_app()) as c:
        login_client(c, db_session)
        yield c


@pytest.fixture
def anon():
    with TestClient(create_app()) as c:
        yield c


def _archive(user_id, oid="court1", sets=(3, 1), names=("Wolves", "Hawks")):
    return match_archive.archive_match(
        oid=make_skey(user_id, oid),
        final_state={"team_1": {"sets": sets[0]}, "team_2": {"sets": sets[1]}},
        customization={"Team 1 Name": names[0], "Team 2 Name": names[1]},
        winning_team=1,
    )


def _create(client, name="Winter Cup", **extra):
    res = client.post("/api/v1/tournaments", json={"name": name, **extra})
    assert res.status_code == 201, res.text
    return res.json()


class TestOwnerApi:
    def test_requires_login(self, anon):
        assert anon.get("/api/v1/tournaments").status_code == 401
        assert anon.post("/api/v1/tournaments", json={"name": "x"}).status_code == 401

    def test_create_with_matches_and_list(self, client):
        uid = client.test_user_id
        m1, m2 = _archive(uid), _archive(uid, oid="court2")
        t = _create(client, match_ids=[m1, m2])
        assert t["name"] == "Winter Cup"
        assert t["match_count"] == 2
        assert t["share_url"].endswith(f"/tournament/{t['share_token']}")
        # Matches from two overlays; ``oid`` is the human id, not the skey.
        assert {m["oid"] for m in t["matches"]} == {"court1", "court2"}

        listed = client.get("/api/v1/tournaments").json()
        assert [x["id"] for x in listed] == [t["id"]]
        assert listed[0]["match_count"] == 2

    def test_blank_name_rejected(self, client):
        res = client.post("/api/v1/tournaments", json={"name": "   "})
        assert res.status_code == 400

    def test_rename_and_delete_keeps_reports(self, client):
        m = _archive(client.test_user_id)
        t = _create(client, match_ids=[m])
        res = client.patch(f"/api/v1/tournaments/{t['id']}", json={"name": " Spring  Cup "})
        assert res.json()["name"] == "Spring Cup"
        assert client.delete(f"/api/v1/tournaments/{t['id']}").status_code == 204
        assert client.get(f"/api/v1/tournaments/{t['id']}").status_code == 404
        assert match_archive.load_match(m) is not None

    def test_add_and_remove_matches(self, client):
        uid = client.test_user_id
        m1, m2 = _archive(uid), _archive(uid)
        t = _create(client)
        url = f"/api/v1/tournaments/{t['id']}/matches"
        res = client.post(url, json={"match_ids": [m1, m2, m1, "bogus"]}).json()
        assert res == {"requested": 4, "changed": 2, "match_count": 2}
        # Adding again is a no-op, not a duplicate row.
        assert client.post(url, json={"match_ids": [m1]}).json()["changed"] == 0
        res = client.post(f"{url}/remove", json={"match_ids": [m1]}).json()
        assert res["changed"] == 1 and res["match_count"] == 1
        assert match_archive.load_match(m1) is not None

    def test_cannot_add_another_users_match(self, client, db_session):
        other = make_user(db_session, "other")
        foreign = _archive(other.id)
        t = _create(client)
        res = client.post(
            f"/api/v1/tournaments/{t['id']}/matches", json={"match_ids": [foreign]},
        ).json()
        assert res["changed"] == 0 and res["match_count"] == 0

    def test_other_user_cannot_see_or_edit(self, client, db_session):
        t = _create(client)
        with TestClient(create_app()) as c2:
            login_client(c2, db_session, username="intruder")
            base = f"/api/v1/tournaments/{t['id']}"
            assert c2.get(base).status_code == 404
            assert c2.patch(base, json={"name": "x"}).status_code == 404
            assert c2.delete(base).status_code == 404
            assert c2.post(f"{base}/regenerate-token").status_code == 404
            assert c2.get("/api/v1/tournaments").json() == []

    def test_match_limit(self, client, monkeypatch):
        uid = client.test_user_id
        monkeypatch.setattr(tournaments_service, "MAX_MATCHES_PER_TOURNAMENT", 1)
        t = _create(client, match_ids=[_archive(uid)])
        res = client.post(
            f"/api/v1/tournaments/{t['id']}/matches", json={"match_ids": [_archive(uid)]},
        )
        assert res.status_code == 409

    def test_matches_list_reports_membership(self, client):
        uid = client.test_user_id
        m1, m2 = _archive(uid), _archive(uid)
        t = _create(client, match_ids=[m1])
        by_id = {
            m["match_id"]: m["tournaments"]
            for m in client.get("/api/v1/matches").json()["matches"]
        }
        assert by_id[m1] == [{"id": t["id"], "name": "Winter Cup"}]
        assert by_id[m2] == []

    def test_deleting_a_match_drops_membership(self, client, db_session):
        m = _archive(client.test_user_id)
        t = _create(client, match_ids=[m])
        assert client.delete(f"/api/v1/matches/{m}").status_code == 204
        assert client.get(f"/api/v1/tournaments/{t['id']}").json()["match_count"] == 0
        assert db_session.execute(select(TournamentMatch)).first() is None


class TestShareAccess:
    def test_token_opens_member_report_only(self, client, anon):
        uid = client.test_user_id
        member, outsider = _archive(uid), _archive(uid)
        token = _create(client, match_ids=[member])["share_token"]

        assert anon.get(f"/match/{member}/report").status_code == 401
        res = anon.get(f"/match/{member}/report?t={token}")
        assert res.status_code == 200
        # Back link, and the copy-link / CSV keep the capability.
        assert f"/tournament/{token}" in res.text
        assert f"/match/{member}/report?t={token}" in res.text
        assert f"/match/{member}/report.csv?t={token}" in res.text
        assert anon.get(f"/match/{member}/report.csv?t={token}").status_code == 200

        assert anon.get(f"/match/{outsider}/report?t={token}").status_code == 401
        assert anon.get(f"/match/{member}/report?t=not-a-token").status_code == 401

    def test_regenerating_revokes_the_old_link(self, client, anon):
        m = _archive(client.test_user_id)
        t = _create(client, match_ids=[m])
        old = t["share_token"]
        new = client.post(
            f"/api/v1/tournaments/{t['id']}/regenerate-token",
        ).json()["share_token"]
        assert new != old
        assert anon.get(f"/tournament/{old}").status_code == 404
        assert anon.get(f"/match/{m}/report?t={old}").status_code == 401
        assert anon.get(f"/match/{m}/report?t={new}").status_code == 200

    def test_removed_match_and_deleted_tournament_lose_access(self, client, anon):
        uid = client.test_user_id
        m1, m2 = _archive(uid), _archive(uid)
        t = _create(client, match_ids=[m1, m2])
        token = t["share_token"]
        client.post(
            f"/api/v1/tournaments/{t['id']}/matches/remove", json={"match_ids": [m1]},
        )
        assert anon.get(f"/match/{m1}/report?t={token}").status_code == 401
        client.delete(f"/api/v1/tournaments/{t['id']}")
        assert anon.get(f"/match/{m2}/report?t={token}").status_code == 401

    def test_owner_report_without_token_has_no_back_link(self, client):
        m = _archive(client.test_user_id)
        _create(client, match_ids=[m])
        res = client.get(f"/match/{m}/report")
        assert res.status_code == 200
        assert "/tournament/" not in res.text


class TestPublicPage:
    def test_unknown_token_404(self, anon):
        assert anon.get("/tournament/nope").status_code == 404

    def test_lists_only_member_matches(self, client, anon):
        uid = client.test_user_id
        member = _archive(uid, names=("Wolves", "Hawks"))
        _archive(uid, names=("Herons", "Owls"))
        token = _create(client, name="Winter <Cup>", match_ids=[member])["share_token"]
        res = anon.get(f"/tournament/{token}")
        assert res.status_code == 200
        assert res.headers["referrer-policy"] == "no-referrer"
        assert "Winter &lt;Cup&gt;" in res.text and "<Cup>" not in res.text
        assert "Wolves" in res.text and "Herons" not in res.text
        assert f"/match/{member}/report?t={token}" in res.text
        # The overlay id never appears on the public page.
        assert "court1" not in res.text

    def test_day_filter_and_locale(self, client, anon):
        uid = client.test_user_id
        token = _create(client, match_ids=[_archive(uid)])["share_token"]
        res = anon.get(f"/tournament/{token}?day=1999-01-01&lang=es")
        assert res.status_code == 200
        assert "Torneo" in res.text
        assert "Aún no hay partidos archivados." in res.text
        # An impossible date degrades to "no filter" instead of a 500.
        assert anon.get(f"/tournament/{token}?day=2026-02-30").status_code == 200

    def test_empty_tournament_renders(self, client, anon):
        token = _create(client)["share_token"]
        res = anon.get(f"/tournament/{token}")
        assert res.status_code == 200 and "No archived matches yet." in res.text


class TestAutoAdd:
    def test_new_matches_join_following_tournaments(self, client, db_session):
        uid = client.test_user_id
        overlays_service.create_overlay(db_session, uid, "court1")
        overlays_service.create_overlay(db_session, uid, "court2")
        db_session.commit()
        t = _create(client, auto_add_oids=["court1"])
        assert t["auto_add_oids"] == ["court1"]

        joined = _archive(uid, oid="court1")
        _archive(uid, oid="court2")
        detail = client.get(f"/api/v1/tournaments/{t['id']}").json()
        assert [m["match_id"] for m in detail["matches"]] == [joined]

        # Unfollowing stops further additions but keeps what is there.
        res = client.patch(f"/api/v1/tournaments/{t['id']}", json={"auto_add_oids": []})
        assert res.json()["auto_add_oids"] == []
        _archive(uid, oid="court1")
        assert client.get(f"/api/v1/tournaments/{t['id']}").json()["match_count"] == 1

    def test_unknown_overlay_rejected(self, client):
        res = client.post(
            "/api/v1/tournaments", json={"name": "x", "auto_add_oids": ["ghost"]},
        )
        assert res.status_code == 400
        assert client.get("/api/v1/tournaments").json() == []

    def test_deleting_the_overlay_stops_following(self, client, db_session):
        uid = client.test_user_id
        overlays_service.create_overlay(db_session, uid, "court1")
        db_session.commit()
        t = _create(client, auto_add_oids=["court1"])
        assert client.delete("/api/v1/overlays/court1").status_code == 200
        assert db_session.execute(select(TournamentAutoAdd)).first() is None
        assert client.get(f"/api/v1/tournaments/{t['id']}").json()["auto_add_oids"] == []

    def test_full_tournament_does_not_block_archiving(self, client, db_session, monkeypatch):
        uid = client.test_user_id
        overlays_service.create_overlay(db_session, uid, "court1")
        db_session.commit()
        t = _create(client, auto_add_oids=["court1"])
        monkeypatch.setattr(tournaments_service, "MAX_MATCHES_PER_TOURNAMENT", 0)
        assert _archive(uid, oid="court1") is not None
        assert client.get(f"/api/v1/tournaments/{t['id']}").json()["match_count"] == 0


class TestPhases:
    def _phases(self, client, tid, phases):
        res = client.patch(f"/api/v1/tournaments/{tid}", json={"phases": phases})
        assert res.status_code == 200, res.text
        return res.json()["phases"]

    def test_define_reorder_rename_and_delete(self, client):
        uid = client.test_user_id
        m = _archive(uid)
        t = _create(client, match_ids=[m])
        assert t["phases"] == []
        semi, final = self._phases(
            client, t["id"], [{"name": " Semi-final "}, {"name": "Final"}],
        )
        assert (semi["name"], final["name"]) == ("Semi-final", "Final")

        url = f"/api/v1/tournaments/{t['id']}/matches/phase"
        res = client.post(url, json={"match_ids": [m], "phase_id": final["id"]})
        assert res.json()["changed"] == 1

        # Swap the two names and the order in one save; ids (and the match's
        # phase) survive.
        phases = self._phases(client, t["id"], [
            {"id": final["id"], "name": "Semi-final"},
            {"id": semi["id"], "name": "Final"},
        ])
        assert [p["id"] for p in phases] == [final["id"], semi["id"]]
        detail = client.get(f"/api/v1/tournaments/{t['id']}").json()
        assert detail["matches"][0]["phase_id"] == final["id"]

        # Dropping a phase keeps the match in the tournament, unassigned.
        self._phases(client, t["id"], [{"id": semi["id"], "name": "Final"}])
        detail = client.get(f"/api/v1/tournaments/{t['id']}").json()
        assert detail["match_count"] == 1
        assert detail["matches"][0]["phase_id"] is None

    def test_validation(self, client):
        t = _create(client)
        base = f"/api/v1/tournaments/{t['id']}"
        dup = client.patch(base, json={"phases": [{"name": "Final"}, {"name": "final"}]})
        assert dup.status_code == 400
        ghost = client.patch(base, json={"phases": [{"id": 999, "name": "Final"}]})
        assert ghost.status_code == 400
        assert client.get(base).json()["phases"] == []

    def test_cannot_use_another_tournaments_phase(self, client):
        m = _archive(client.test_user_id)
        a = _create(client, name="A", match_ids=[m])
        b = _create(client, name="B")
        (phase_b,) = self._phases(client, b["id"], [{"name": "Final"}])
        res = client.post(
            f"/api/v1/tournaments/{a['id']}/matches/phase",
            json={"match_ids": [m], "phase_id": phase_b["id"]},
        )
        assert res.status_code == 400

    def test_public_page_filters_by_phase(self, client, anon):
        uid = client.test_user_id
        m_semi = _archive(uid, names=("Wolves", "Hawks"))
        m_final = _archive(uid, names=("Herons", "Owls"))
        t = _create(client, match_ids=[m_semi, m_final])
        token = t["share_token"]
        # No phases defined: no phase filter row or column.
        assert "All phases" not in anon.get(f"/tournament/{token}").text

        semi, final = self._phases(
            client, t["id"], [{"name": "Semi-final"}, {"name": "Final"}],
        )
        url = f"/api/v1/tournaments/{t['id']}/matches/phase"
        client.post(url, json={"match_ids": [m_semi], "phase_id": semi["id"]})
        client.post(url, json={"match_ids": [m_final], "phase_id": final["id"]})

        page = anon.get(f"/tournament/{token}").text
        assert "All phases" in page and "Semi-final" in page
        assert "Wolves" in page and "Herons" in page

        only_final = anon.get(f"/tournament/{token}?phase={final['id']}").text
        assert "Herons" in only_final and "Wolves" not in only_final
        # The filter survives sorting links.
        assert f"phase={final['id']}" in only_final
        # A stale / foreign phase id degrades to the unfiltered list.
        stale = anon.get(f"/tournament/{token}?phase=999999").text
        assert "Wolves" in stale and "Herons" in stale
