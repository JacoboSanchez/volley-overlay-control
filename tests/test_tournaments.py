"""Tournaments: owner API, share-token report access, public page, auto-add."""
from datetime import datetime

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select, update

from app import overlays_service, tournaments_service
from app.api import match_archive
from app.bootstrap import create_app
from app.db.models.report import MatchReport
from app.db.models.tournament import TournamentAutoAdd, TournamentMatch
from app.overlay_key import make_skey
from tests.conftest import login_client, make_user
from tests.helpers.matches import archive_match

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
    return archive_match(user_id, oid, sets=sets, names=names)


def _played(user_id, names, scores, oid="court1"):
    """Archive a match from its per-set ``(team 1, team 2)`` scores."""
    won = [sum(a > b for a, b in scores), sum(b > a for a, b in scores)]
    return match_archive.archive_match(
        oid=make_skey(user_id, oid),
        final_state={
            f"team_{n}": {
                "sets": won[n - 1],
                "scores": {f"set_{i}": s[n - 1] for i, s in enumerate(scores, start=1)},
            }
            for n in (1, 2)
        },
        customization={"Team 1 Name": names[0], "Team 2 Name": names[1]},
        winning_team=1 if won[0] > won[1] else 2,
    )


def _card(match_id):
    """Marker for *match_id*'s card on the public page (its report link)."""
    return f"/match/{match_id}/report?t="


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
        assert t["share_url"].endswith(f"/event/{t['share_token']}")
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

    def test_other_user_cannot_touch_matches_or_settings(self, client, db_session):
        m = _archive(client.test_user_id)
        t = _create(client, match_ids=[m])
        with TestClient(create_app()) as c2:
            login_client(c2, db_session, username="intruder")
            base = f"/api/v1/tournaments/{t['id']}"
            ids = {"match_ids": [m]}
            assert c2.post(f"{base}/matches", json=ids).status_code == 404
            assert c2.post(f"{base}/matches/remove", json=ids).status_code == 404
            assert c2.post(
                f"{base}/matches/phase", json={**ids, "phase_id": None},
            ).status_code == 404
            assert c2.patch(base, json={"phases": [{"name": "Final"}]}).status_code == 404
            assert c2.patch(base, json={"auto_add_oids": []}).status_code == 404
        detail = client.get(f"/api/v1/tournaments/{t['id']}").json()
        assert detail["match_count"] == 1 and detail["phases"] == []

    def test_out_of_range_ids_are_rejected_not_500(self, client):
        huge = 10**30
        t = _create(client, match_ids=[_archive(client.test_user_id)])
        assert client.get(f"/api/v1/tournaments/{huge}").status_code == 422
        assert client.delete(f"/api/v1/tournaments/{huge}").status_code == 422
        base = f"/api/v1/tournaments/{t['id']}"
        res = client.post(
            f"{base}/matches/phase", json={"match_ids": ["x"], "phase_id": huge},
        )
        assert res.status_code == 422
        res = client.patch(base, json={"phases": [{"id": huge, "name": "Final"}]})
        assert res.status_code == 422

    def test_partially_valid_patch_changes_nothing(self, client, db_session):
        overlays_service.create_overlay(db_session, client.test_user_id, "court1")
        db_session.commit()
        t = _create(client)
        res = client.patch(f"/api/v1/tournaments/{t['id']}", json={
            "name": "Renamed",
            "auto_add_oids": ["court1"],
            "phases": [{"name": "Final"}, {"name": "FINAL"}],
        })
        assert res.status_code == 400
        after = client.get(f"/api/v1/tournaments/{t['id']}").json()
        assert (after["name"], after["auto_add_oids"], after["phases"]) == (
            "Winter Cup", [], [],
        )

    def test_losing_a_concurrent_add_skips_the_duplicate(self, client, db_session, monkeypatch):
        """A double-submitted add must not surface the unique violation."""
        uid = client.test_user_id
        m1, m2 = _archive(uid), _archive(uid)
        t = _create(client)
        real_count = tournaments_service.match_count

        def racing_count(db, tournament_id):
            # The other request wins the race for the first match, after this
            # one has already checked which matches are new.
            monkeypatch.undo()
            report_id = db.execute(
                select(MatchReport.id).where(MatchReport.match_id == m1)
            ).scalar_one()
            db.add(TournamentMatch(tournament_id=tournament_id, match_report_id=report_id))
            db.flush()
            return real_count(db, tournament_id)

        monkeypatch.setattr(tournaments_service, "match_count", racing_count)
        added = tournaments_service.add_matches(db_session, uid, t["id"], [m1, m2])
        db_session.commit()
        assert added == 1
        assert client.get(f"/api/v1/tournaments/{t['id']}").json()["match_count"] == 2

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
        assert f"/event/{token}" in res.text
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
        assert anon.get(f"/event/{old}").status_code == 404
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

    def test_token_for_one_tournament_does_not_open_anothers_match(self, client, anon):
        uid = client.test_user_id
        in_a, in_b = _archive(uid), _archive(uid)
        token_a = _create(client, name="A", match_ids=[in_a])["share_token"]
        _create(client, name="B", match_ids=[in_b])
        assert anon.get(f"/match/{in_b}/report?t={token_a}").status_code == 401
        assert anon.get(f"/match/{in_b}/report.csv?t={token_a}").status_code == 401

    def test_print_footer_never_carries_the_token(self, client, anon):
        m = _archive(client.test_user_id)
        token = _create(client, match_ids=[m])["share_token"]
        page = anon.get(f"/match/{m}/report?t={token}").text
        footer = page[page.index('class="footer-permalink"') - 200:]
        footer = footer[:footer.index("</a>")]
        assert f"/match/{m}/report" in footer
        assert token not in footer
        # The copy-link button still hands the next reader a working link.
        assert f'data-permalink="/match/{m}/report?t={token}"' in page

    def test_shared_report_link_carries_the_public_url(self, client, anon, monkeypatch):
        monkeypatch.setenv("OVERLAY_PUBLIC_URL", "https://scores.example.com")
        m = _archive(client.test_user_id)
        token = _create(client, match_ids=[m])["share_token"]
        page = anon.get(f"/match/{m}/report?t={token}").text
        base = f"https://scores.example.com/match/{m}/report"
        assert f'data-permalink="{base}?t={token}"' in page
        assert f'<a href="{base}" class="footer-permalink">' in page

    def test_report_without_a_timeline_asks_nothing_before_printing(self, client):
        m = _archive(client.test_user_id)
        page = client.get(f"/match/{m}/report").text
        assert 'id="report-timeline-section"' not in page
        assert 'id="print-ask"' not in page
        assert '<button type="button" data-action="print">' in page

    def test_owner_report_without_token_has_no_back_link(self, client):
        m = _archive(client.test_user_id)
        _create(client, match_ids=[m])
        res = client.get(f"/match/{m}/report")
        assert res.status_code == 200
        assert "/event/" not in res.text
        assert "More matches from" not in res.text and 'class="phase-chip"' not in res.text

    def test_report_names_its_phase_and_links_sibling_matches(self, client, anon):
        uid = client.test_user_id
        semi_a = _played(uid, ("Wolves", "Hawks"), [(25, 20), (25, 22)])
        semi_b = _played(uid, ("Herons", "Owls"), [(25, 20), (25, 22)])
        final = _played(uid, ("Wolves", "Herons"), [(20, 25), (25, 27)])
        outsider = _played(uid, ("Ravens", "Crows"), [(25, 20), (25, 22)])
        t = _create(client, name="Winter <Cup>", match_ids=[final, semi_a, semi_b])
        token = t["share_token"]
        res = client.patch(
            f"/api/v1/tournaments/{t['id']}",
            json={"phases": [{"name": "Semi-final"}, {"name": "Final"}]},
        )
        semi_phase = res.json()["phases"][0]["id"]
        client.post(
            f"/api/v1/tournaments/{t['id']}/matches/phase",
            json={"match_ids": [semi_a, semi_b], "phase_id": semi_phase},
        )

        page = anon.get(f"/match/{semi_a}/report?t={token}").text
        assert '<span class="phase-chip">Semi-final</span>' in page
        assert "More matches from Winter &lt;Cup&gt;" in page
        more = page[page.index('class="more"'):]
        more = more[:more.index("</ul>")]
        # Same-phase matches first; never the report itself or a non-member.
        assert more.index(_card(semi_b)) < more.index(_card(final))
        assert _card(semi_a) not in more and outsider not in more
        assert "Herons 2–0 Owls" in more and "Wolves 0–2 Herons" in more
        assert '<span class="ph">Semi-final</span>' in more
        # Every sibling link keeps the reader inside the shared tournament.
        assert more.count(f"t={token}") == 2

        # A match with no phase shows no chip.
        assert 'class="phase-chip"' not in anon.get(f"/match/{final}/report?t={token}").text
        # The only match of a tournament has no siblings to list.
        solo = _create(client, name="Solo", match_ids=[outsider])["share_token"]
        assert "More matches from" not in anon.get(f"/match/{outsider}/report?t={solo}").text


class TestPublicPage:
    def test_unknown_token_404(self, anon):
        assert anon.get("/event/nope").status_code == 404

    def test_lists_only_member_matches(self, client, anon):
        uid = client.test_user_id
        member = _archive(uid, names=("Wolves", "Hawks"))
        _archive(uid, names=("Herons", "Owls"))
        token = _create(client, name="Winter <Cup>", match_ids=[member])["share_token"]
        res = anon.get(f"/event/{token}")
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
        # A day the event has no match on is no filter at all: the page never
        # dead-ends on an old link.
        res = anon.get(f"/event/{token}?day=1999-01-01&lang=es")
        assert res.status_code == 200
        assert "Wolves" in res.text and "Informe" in res.text
        assert "day=1999-01-01" not in res.text
        # The page is titled with the tournament's name alone.
        assert "Evento" not in res.text and "<title>Winter Cup</title>" in res.text
        # An impossible date degrades to "no filter" instead of a 500.
        assert anon.get(f"/event/{token}?day=2026-02-30").status_code == 200

    def test_lists_every_match_on_one_page(self, client, anon):
        uid = client.test_user_id
        ids = [_archive(uid) for _ in range(25)]
        page = anon.get(f"/event/{_create(client, match_ids=ids)['share_token']}").text
        assert all(_card(m) in page for m in ids)
        assert "<b>25</b> matches" in page

    def test_match_card_shows_set_scores_and_header_counts(self, client, anon):
        uid = client.test_user_id
        m = _played(uid, ("Wolves", "Hawks"), [(25, 20), (18, 25), (15, 9)])
        token = _create(client, match_ids=[m])["share_token"]
        page = anon.get(f"/event/{token}").text
        assert "<b>2</b> teams" in page and "<b>3</b> sets played" in page
        assert "<b>1</b> match<" in page
        # Per-set points, the set winner's emphasised.
        assert '<span class="sw">25</span><span>18</span><span class="sw">15</span>' in page
        assert '<span>20</span><span class="sw">25</span><span>9</span>' in page
        # The winner's line is the emphasised one.
        won = page[page.index('<div class="line won">'):]
        assert won.index("Wolves") < won.index('<div class="line">') < won.index("Hawks")
        # No winner card without a phase that decides the winner.
        assert "Champion" not in page and "Leader" not in page

    def test_header_counts_follow_the_filters(self, client, anon):
        uid = client.test_user_id
        m1 = _played(uid, ("Wolves", "Hawks"), [(25, 20), (25, 20)])
        m2 = _played(uid, ("Herons", "Owls"), [(25, 20), (18, 25), (15, 9)])
        m3 = _played(uid, ("Owls", "Wolves"), [(25, 20), (25, 20)])
        t = _create(client, match_ids=[m1, m2, m3])
        token = t["share_token"]

        def stats(query=""):
            page = anon.get(f"/event/{token}{query}").text
            return page[page.index('<div class="stats">'):page.index("</header>")]

        # No filter: the whole event, as before.
        whole = stats()
        assert "<b>4</b> teams" in whole and "<b>3</b> matches" in whole
        assert "<b>7</b> sets played" in whole and " of " not in whole
        # A team: only its matches, and out of how many.
        wolves = stats("?team=wolves")
        assert "<b>3</b> teams" in wolves and "<b>2</b> of 3 matches" in wolves
        assert "<b>4</b> sets played" in wolves
        # A phase: the same.
        res = client.patch(
            f"/api/v1/tournaments/{t['id']}", json={"phases": [{"name": "Final"}]},
        )
        final = res.json()["phases"][0]["id"]
        client.post(
            f"/api/v1/tournaments/{t['id']}/matches/phase",
            json={"match_ids": [m2], "phase_id": final},
        )
        in_final = stats(f"?phase={final}")
        assert "<b>2</b> teams" in in_final and "<b>1</b> of 3 matches" in in_final
        assert "<b>3</b> sets played" in in_final
        # Nothing left: zeros, still out of the event's total.
        none = stats(f"?phase={final}&team=hawks")
        assert "<b>0</b> teams" in none and "<b>0</b> of 3 matches" in none
        # Another language, another grammar for "of N".
        assert "<b>2</b> von 3 Spielen" in stats("?team=wolves&lang=de")

    def test_team_filter(self, client, anon):
        uid = client.test_user_id
        m1 = _played(uid, ("Wolves", "Hawks"), [(25, 20), (25, 20)])
        m2 = _played(uid, ("Herons", "Owls"), [(25, 20), (25, 20)])
        m3 = _played(uid, ("Owls", "WOLVES"), [(25, 20), (25, 20)])
        token = _create(client, match_ids=[m1, m2, m3])["share_token"]
        page = anon.get(f"/event/{token}").text
        # Spelling variants are one team.
        assert "<b>4</b> teams" in page and page.count("<option") == 5
        wolves = anon.get(f"/event/{token}?team=WoLvEs").text
        assert _card(m1) in wolves and _card(m3) in wolves and _card(m2) not in wolves
        assert '<option value="wolves" selected>' in wolves
        # An unknown team degrades to the unfiltered list.
        unknown = anon.get(f"/event/{token}?team=nobody").text
        assert all(_card(m) in unknown for m in (m1, m2, m3))
        assert "selected" not in unknown

    def test_team_names_are_escaped(self, client, anon):
        uid = client.test_user_id
        m = _played(uid, ('<b>"x"</b>', "Hawks"), [(25, 20), (25, 20)])
        page = anon.get(f"/event/{_create(client, match_ids=[m])['share_token']}").text
        assert '<b>"x"</b>' not in page and "&lt;b&gt;" in page

    def test_empty_tournament_renders(self, client, anon):
        token = _create(client)["share_token"]
        res = anon.get(f"/event/{token}")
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
        assert 'aria-label="All phases"' not in anon.get(f"/event/{token}").text

        semi, final = self._phases(
            client, t["id"], [{"name": "Semi-final"}, {"name": "Final"}],
        )
        url = f"/api/v1/tournaments/{t['id']}/matches/phase"
        client.post(url, json={"match_ids": [m_semi], "phase_id": semi["id"]})
        client.post(url, json={"match_ids": [m_final], "phase_id": final["id"]})

        page = anon.get(f"/event/{token}").text
        # The chip reads "All"; its accessible name keeps the full wording.
        assert 'aria-label="All phases">All</a>' in page and "Semi-final" in page
        assert "Wolves" in page and "Herons" in page

        # One section per phase, the latest phase first.
        assert page.index("<h2>Final</h2>") < page.index("<h2>Semi-final</h2>")
        assert page.index(_card(m_final)) < page.index(_card(m_semi))

        only_final = anon.get(f"/event/{token}?phase={final['id']}").text
        assert _card(m_final) in only_final and _card(m_semi) not in only_final
        assert "<h2>Semi-final</h2>" not in only_final
        # The filter survives the other filters' links.
        assert f"phase={final['id']}" in only_final
        # A stale / foreign phase id degrades to the unfiltered list.
        stale = anon.get(f"/event/{token}?phase=999999").text
        assert _card(m_semi) in stale and _card(m_final) in stale

    def test_matches_without_a_phase_get_their_own_section(self, client, anon):
        uid = client.test_user_id
        m_final, m_loose = _archive(uid), _archive(uid)
        t = _create(client, match_ids=[m_final, m_loose])
        (final,) = self._phases(client, t["id"], [{"name": "Final"}])
        client.post(
            f"/api/v1/tournaments/{t['id']}/matches/phase",
            json={"match_ids": [m_final], "phase_id": final["id"]},
        )
        page = anon.get(f"/event/{t['share_token']}").text
        assert page.index("<h2>Final</h2>") < page.index("<h2>No phase</h2>")
        assert page.index(_card(m_final)) < page.index(_card(m_loose))

    def test_malformed_phase_param_degrades_to_no_filter(self, client, anon):
        uid = client.test_user_id
        t = _create(client, match_ids=[_archive(uid)])
        self._phases(client, t["id"], [{"name": "Final"}])
        token = t["share_token"]
        for junk in ("%C2%B2", "9" * 5000, "-1", "abc", "1e3", "%20"):
            res = anon.get(f"/event/{token}?phase={junk}")
            assert res.status_code == 200, junk
            assert "Wolves" in res.text

    def test_day_and_phase_filters_combine(self, client, anon, db_session):
        uid = client.test_user_id
        m = _archive(uid)
        t = _create(client, match_ids=[m])
        (final,) = self._phases(client, t["id"], [{"name": "Final"}])
        client.post(
            f"/api/v1/tournaments/{t['id']}/matches/phase",
            json={"match_ids": [m], "phase_id": final["id"]},
        )
        token = t["share_token"]
        hit = anon.get(f"/event/{token}?phase={final['id']}").text
        assert _card(m) in hit
        # A second, unfiled match on another day gives the event a calendar.
        other = _archive(uid, names=("Herons", "Owls"))
        client.post(f"/api/v1/tournaments/{t['id']}/matches", json={"match_ids": [other]})
        db_session.execute(
            update(MatchReport).where(MatchReport.match_id == other)
            .values(ended_at=datetime(2026, 11, 29, 12).timestamp())
        )
        db_session.commit()
        miss = anon.get(f"/event/{token}?phase={final['id']}&day=2026-11-29").text
        assert _card(m) not in miss and _card(other) not in miss
        # The filters left nothing: say so — not that the event is empty —
        # and offer the way out.
        assert "No archived matches yet." not in miss
        assert "No matches for these filters." in miss
        assert f'<a href="/event/{token}?lang=en">Clear filters</a>' in miss
        # Each filter's links keep the other filter.
        assert f"phase={final['id']}" in miss and "day=2026-11-29" in miss

    def test_day_filter_is_a_calendar_of_the_days_played(self, client, anon, db_session):
        uid = client.test_user_id
        first = _archive(uid, names=("Wolves", "Hawks"))
        second = _archive(uid, names=("Herons", "Owls"))
        for match_id, day in ((first, datetime(2026, 11, 29, 12)), (second, datetime(2026, 12, 1, 12))):
            db_session.execute(
                update(MatchReport).where(MatchReport.match_id == match_id)
                .values(ended_at=day.timestamp())
            )
        db_session.commit()
        token = _create(client, match_ids=[first, second])["share_token"]
        page = anon.get(f"/event/{token}?lang=es").text
        # One grid per month played in, named in the reader's language.
        assert "noviembre 2026" in page and "diciembre 2026" in page
        # Only days with matches are links; the others are plain numbers.
        assert 'aria-label="2026-11-29" href="/event/' in page
        assert 'aria-label="2026-12-01"' in page
        assert 'aria-label="2026-11-30"' not in page and '<span class="cal-cell">30</span>' in page
        assert "Todos los días</summary>" in page

        picked = anon.get(f"/event/{token}?day=2026-12-01&lang=es").text
        assert _card(second) in picked and _card(first) not in picked
        # The chosen day is shown on the button, and choosing it again clears it.
        assert '<span data-day="2026-12-01">2026-12-01</span></summary>' in picked
        assert 'class="cal-cell has sel" aria-current="true" aria-label="2026-12-01"' in picked
        assert 'class="cal-all"' in picked

    def test_a_single_day_needs_no_day_filter(self, client, anon):
        token = _create(client, match_ids=[_archive(client.test_user_id)])["share_token"]
        assert 'class="dayf"' not in anon.get(f"/event/{token}").text

    def test_phase_kinds_round_trip_and_survive_a_plain_reorder(self, client):
        t = _create(client)
        a, b = self._phases(client, t["id"], [
            {"name": "Groups", "is_group": True},
            {"name": "Final", "decides_winner": True},
        ])
        assert (a["is_group"], a["decides_winner"]) == (True, False)
        assert (b["is_group"], b["decides_winner"]) == (False, True)
        # A client that only reorders / renames (no flags) clears nothing.
        b2, a2 = self._phases(client, t["id"], [
            {"id": b["id"], "name": "Grand final"}, {"id": a["id"], "name": "Groups"},
        ])
        assert (a2["is_group"], b2["decides_winner"]) == (True, True)
        # Flags can be turned off explicitly, and combined on one phase.
        (only,) = self._phases(client, t["id"], [
            {"id": a["id"], "name": "League", "is_group": True, "decides_winner": True},
        ])
        assert (only["is_group"], only["decides_winner"]) == (True, True)

    def test_only_one_phase_can_decide_the_winner(self, client):
        t = _create(client)
        res = client.patch(f"/api/v1/tournaments/{t['id']}", json={"phases": [
            {"name": "Semi", "decides_winner": True},
            {"name": "Final", "decides_winner": True},
        ]})
        assert res.status_code == 400
        assert client.get(f"/api/v1/tournaments/{t['id']}").json()["phases"] == []
        # Moving the flag from one phase to another in one save is fine.
        semi, final = self._phases(client, t["id"], [
            {"name": "Semi", "decides_winner": True}, {"name": "Final"},
        ])
        semi2, final2 = self._phases(client, t["id"], [
            {"id": semi["id"], "name": "Semi", "decides_winner": False},
            {"id": final["id"], "name": "Final", "decides_winner": True},
        ])
        assert (semi2["decides_winner"], final2["decides_winner"]) == (False, True)


class TestStandingsAndWinner:
    def _setup(self, client, phases, assign):
        """Create a tournament with *phases*; *assign* maps phase index -> match ids."""
        ids = [m for group in assign.values() for m in group]
        t = _create(client, match_ids=ids)
        res = client.patch(f"/api/v1/tournaments/{t['id']}", json={"phases": phases})
        assert res.status_code == 200, res.text
        for index, group in assign.items():
            client.post(
                f"/api/v1/tournaments/{t['id']}/matches/phase",
                json={"match_ids": group, "phase_id": res.json()["phases"][index]["id"]},
            )
        return t["share_token"], res.json()["phases"]

    def _pool(self, uid):
        return [
            _played(uid, ("Wolves", "Hawks"), [(25, 20), (25, 22)]),
            _played(uid, ("Hawks", "Owls"), [(25, 10), (20, 25), (15, 13)]),
            _played(uid, ("owls", "Wolves"), [(25, 23), (19, 25), (10, 15)]),
        ]

    def test_group_stage_shows_standings(self, client, anon):
        pool = self._pool(client.test_user_id)
        token, _ = self._setup(client, [{"name": "Pool A", "is_group": True}], {0: pool})
        page = anon.get(f"/event/{token}").text
        assert "Standings" in page
        body = page[page.index("<tbody>"):page.index("</tbody>")]
        # Wolves 2-0, Hawks 1-1, Owls 0-2 (one team despite the two spellings).
        assert body.index("Wolves") < body.index("Hawks") < body.index("owls")
        assert body.count("<tr>") == 3
        # Wolves: played 2, won 2, lost 0, sets 4-1, points 113-96.
        assert (
            '<td class="num">2</td><td class="num strong">2</td><td class="num">0</td>'
            '<td class="num">4–1</td><td class="num">113–96</td>'
        ) in body
        # A group stage that does not decide the winner names no leader.
        assert "Leader" not in page and "Champion" not in page

    def test_standings_ignore_filters_and_stay_with_the_selected_phase(self, client, anon):
        pool = self._pool(client.test_user_id)
        # One more match, outside the pool, between two other teams.
        extra = _played(client.test_user_id, ("Lynx", "Bears"), [(25, 20), (25, 20)])
        token, phases = self._setup(
            client, [{"name": "Pool A", "is_group": True}, {"name": "Friendly"}],
            {0: pool, 1: [extra]},
        )
        page = anon.get(f"/event/{token}?team=hawks").text
        assert _card(pool[2]) not in page
        assert page[page.index("<tbody>"):].count("<tr>") == 3
        # Filtered down to no match at all, the picked phase keeps its table.
        empty = anon.get(f"/event/{token}?phase={phases[0]['id']}&team=lynx").text
        assert "Standings" in empty and "/report?t=" not in empty

    def test_ordinary_phases_have_no_standings(self, client, anon):
        pool = self._pool(client.test_user_id)
        token, _ = self._setup(client, [{"name": "Round 1"}], {0: pool})
        assert "Standings" not in anon.get(f"/event/{token}").text

    def test_deciding_match_names_the_champion(self, client, anon):
        uid = client.test_user_id
        semi = _played(uid, ("Wolves", "Hawks"), [(25, 20), (25, 22)])
        final = _played(uid, ("Wolves", "Owls"), [(20, 25), (25, 27)])
        token, _ = self._setup(
            client,
            [{"name": "Semi-final"}, {"name": "Final", "decides_winner": True}],
            {0: [semi], 1: [final]},
        )
        page = anon.get(f"/event/{token}").text
        hero = page[page.index('class="card hero"'):page.index("</a>", page.index('class="card hero"'))]
        assert "Champion" in hero and "Leader" not in hero
        assert '<div class="hero-name">Owls</div>' in hero
        assert "<strong>Owls 2</strong>" in hero and "25–20 · 27–25" in hero
        # The card opens the deciding match's report.
        assert _card(final) in page[:page.index('class="card hero"')] + hero
        assert "Campeón" in anon.get(f"/event/{token}?lang=es").text

    def test_no_champion_until_the_deciding_phase_has_a_match(self, client, anon):
        uid = client.test_user_id
        semi = _played(uid, ("Wolves", "Hawks"), [(25, 20), (25, 22)])
        token, _ = self._setup(
            client,
            [{"name": "Semi-final"}, {"name": "Final", "decides_winner": True}],
            {0: [semi]},
        )
        page = anon.get(f"/event/{token}").text
        assert "Champion" not in page and 'class="card hero"' not in page

    def test_deciding_group_stage_names_the_leader(self, client, anon):
        pool = self._pool(client.test_user_id)
        token, _ = self._setup(
            client, [{"name": "League", "is_group": True, "decides_winner": True}], {0: pool},
        )
        page = anon.get(f"/event/{token}").text
        start = page.index('class="card hero"')
        hero = page[start:page.index("<nav", start)]
        assert "Leader" in hero and "Champion" not in page
        assert '<div class="hero-name">Wolves</div>' in hero
        assert "2 won · 0 lost" in hero
        # Not a link: the leader is a standing, not one match.
        assert page[start - 5:start].endswith("<div ")
        assert "Líder" in anon.get(f"/event/{token}?lang=es").text


def _target(tournament: dict) -> int | None:
    """Id of the phase automatically added matches are filed under."""
    return next((p["id"] for p in tournament["phases"] if p["auto_add_target"]), None)


class TestSetupFlow:
    """Creating with phases, filing on add, the auto-add phase, the picker filter."""

    def test_create_with_a_phase_template(self, client):
        t = _create(client, phases=[
            {"name": "Group stage", "is_group": True},
            {"name": "Semi-finals"},
            {"name": "Final", "decides_winner": True},
        ])
        assert [
            (p["name"], p["is_group"], p["decides_winner"]) for p in t["phases"]
        ] == [
            ("Group stage", True, False), ("Semi-finals", False, False), ("Final", False, True),
        ]
        assert _target(t) is None

    def test_create_can_point_automatic_adding_at_a_phase(self, client):
        t = _create(client, phases=[
            {"name": "Groups"}, {"name": "Final", "auto_add_target": True},
        ])
        assert _target(t) == t["phases"][1]["id"]
        # Like the deciding phase, only one phase can be the target.
        res = client.post("/api/v1/tournaments", json={"name": "x", "phases": [
            {"name": "Groups", "auto_add_target": True},
            {"name": "Final", "auto_add_target": True},
        ]})
        assert res.status_code == 400
        assert [x["id"] for x in client.get("/api/v1/tournaments").json()] == [t["id"]]

    def test_a_rejected_phase_list_creates_nothing(self, client):
        res = client.post("/api/v1/tournaments", json={
            "name": "x", "phases": [{"name": "Final"}, {"name": "final"}],
        })
        assert res.status_code == 400
        # A phase id cannot be claimed while creating.
        res = client.post("/api/v1/tournaments", json={
            "name": "x", "phases": [{"id": 1, "name": "Final"}],
        })
        assert res.status_code == 400
        assert client.get("/api/v1/tournaments").json() == []

    def test_adding_files_only_the_new_matches_under_the_phase(self, client):
        uid = client.test_user_id
        m1, m2 = _archive(uid), _archive(uid)
        t = _create(client, match_ids=[m1], phases=[{"name": "Semi"}, {"name": "Final"}])
        semi, final = t["phases"]
        url = f"/api/v1/tournaments/{t['id']}/matches"
        client.post(f"{url}/phase", json={"match_ids": [m1], "phase_id": semi["id"]})
        res = client.post(url, json={"match_ids": [m1, m2], "phase_id": final["id"]})
        assert res.json()["changed"] == 1
        detail = client.get(f"/api/v1/tournaments/{t['id']}").json()
        assert {m["match_id"]: m["phase_id"] for m in detail["matches"]} == {
            m1: semi["id"], m2: final["id"],
        }

    def test_adding_under_another_tournaments_phase_is_rejected(self, client):
        m = _archive(client.test_user_id)
        other = _create(client, name="Other", phases=[{"name": "Final"}])
        t = _create(client)
        res = client.post(f"/api/v1/tournaments/{t['id']}/matches", json={
            "match_ids": [m], "phase_id": other["phases"][0]["id"],
        })
        assert res.status_code == 400
        assert client.get(f"/api/v1/tournaments/{t['id']}").json()["match_count"] == 0

    def test_auto_added_matches_arrive_in_the_chosen_phase(self, client, db_session):
        uid = client.test_user_id
        overlays_service.create_overlay(db_session, uid, "court1")
        db_session.commit()
        t = _create(
            client, auto_add_oids=["court1"], phases=[{"name": "Groups"}, {"name": "Final"}],
        )
        groups, final = t["phases"]
        url = f"/api/v1/tournaments/{t['id']}"

        def point_at(target):
            return client.patch(url, json={"phases": [
                {"id": p["id"], "name": p["name"], "auto_add_target": p["id"] == target}
                for p in (groups, final)
            ]})

        unfiled = _archive(uid)
        assert _target(point_at(groups["id"]).json()) == groups["id"]
        in_groups = _archive(uid)
        # Moving it on as the tournament advances.
        point_at(final["id"])
        # A save that only reorders (flags omitted) keeps it, like the others.
        res = client.patch(url, json={"phases": [
            {"id": final["id"], "name": "Final"}, {"id": groups["id"], "name": "Groups"},
        ]})
        assert _target(res.json()) == final["id"]
        in_final = _archive(uid)
        assert _target(client.patch(url, json={"name": "Cup"}).json()) == final["id"]
        assert _target(point_at(None).json()) is None
        cleared = _archive(uid)

        detail = client.get(url).json()
        assert {m["match_id"]: m["phase_id"] for m in detail["matches"]} == {
            unfiled: None, in_groups: groups["id"], in_final: final["id"], cleared: None,
        }

    def test_auto_add_phase_is_exclusive_and_dies_with_its_phase(self, client):
        t = _create(client, phases=[
            {"name": "Groups", "auto_add_target": True}, {"name": "Final"},
        ])
        groups, final = t["phases"]
        url = f"/api/v1/tournaments/{t['id']}"
        # Flagging a second phase without clearing the first is rejected…
        res = client.patch(url, json={"phases": [
            {"id": groups["id"], "name": "Groups"},
            {"id": final["id"], "name": "Final", "auto_add_target": True},
        ]})
        assert res.status_code == 400
        assert _target(client.get(url).json()) == groups["id"]
        # …and deleting the target phase simply clears it.
        res = client.patch(url, json={"phases": [{"id": final["id"], "name": "Final"}]})
        assert _target(res.json()) is None

    def test_match_list_can_leave_out_a_tournaments_members(self, client, db_session):
        uid = client.test_user_id
        inside, outside = _archive(uid), _archive(uid, oid="court2")
        t = _create(client, match_ids=[inside])
        other_tournament = _create(client, name="Other", match_ids=[outside])

        res = client.get("/api/v1/matches", params={"not_in_tournament": t["id"]}).json()
        assert res["count"] == 1
        assert [m["match_id"] for m in res["matches"]] == [outside]
        # Membership of a different tournament does not hide a match.
        assert res["matches"][0]["tournaments"][0]["id"] == other_tournament["id"]
        res = client.get(
            "/api/v1/matches", params={"not_in_tournament": t["id"], "oid": "court1"},
        ).json()
        assert res["count"] == 0 and res["matches"] == []

        all_days = client.get("/api/v1/matches/days").json()["days"]
        assert len(all_days) == 1
        client.post(f"/api/v1/tournaments/{t['id']}/matches", json={"match_ids": [outside]})
        res = client.get("/api/v1/matches/days", params={"not_in_tournament": t["id"]})
        assert res.json() == {"days": []}

    def test_match_list_rejects_someone_elses_tournament(self, client, db_session):
        other = make_user(db_session, "other")
        foreign = tournaments_service.create_tournament(db_session, other.id, "Theirs")
        db_session.commit()
        for path in ("/api/v1/matches", "/api/v1/matches/days"):
            res = client.get(path, params={"not_in_tournament": foreign.id})
            assert res.status_code == 404, path
        assert client.get(
            "/api/v1/matches", params={"not_in_tournament": 2**31},
        ).status_code == 422
