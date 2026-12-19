"""Public event page and the report opened from it: behaviours pinned after
the code review (token hygiene, times, filters that never dead-end, shared
calendar markup, lenient query handling)."""
import time
from datetime import datetime

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import update

from app import tournaments_service
from app.bootstrap import create_app
from app.db.models.report import MatchReport
from app.match_report import history as history_page
from app.match_report import tournament as tournament_page
from tests.conftest import login_client
from tests.test_tournaments import _archive, _card, _create, _played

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


def _end(db_session, match_id, when):
    """Set *match_id*'s end time (a ``datetime`` or an epoch)."""
    ts = when.timestamp() if isinstance(when, datetime) else when
    db_session.execute(
        update(MatchReport).where(MatchReport.match_id == match_id).values(ended_at=ts)
    )
    db_session.commit()


def _phases(client, tournament_id, phases):
    res = client.patch(f"/api/v1/tournaments/{tournament_id}", json={"phases": phases})
    assert res.status_code == 200, res.text
    return res.json()["phases"]


def _file(client, tournament_id, match_ids, phase_id):
    res = client.post(
        f"/api/v1/tournaments/{tournament_id}/matches/phase",
        json={"match_ids": match_ids, "phase_id": phase_id},
    )
    assert res.status_code == 200, res.text


class TestShareTokenHygiene:
    def test_report_opened_with_the_token_sends_the_event_page_headers(self, client, anon):
        m = _archive(client.test_user_id)
        token = _create(client, match_ids=[m])["share_token"]
        shared = anon.get(f"/match/{m}/report?t={token}")
        assert shared.status_code == 200
        assert shared.headers["referrer-policy"] == "no-referrer"
        assert shared.headers["x-robots-tag"] == "noindex"
        event = anon.get(f"/event/{token}")
        assert event.headers["referrer-policy"] == "no-referrer"
        assert event.headers["x-robots-tag"] == "noindex"

    def test_report_without_a_covering_token_keeps_the_default_headers(self, client):
        m = _archive(client.test_user_id)
        _create(client, match_ids=[m])
        # The owner's own view, and a token that does not cover the match.
        for url in (f"/match/{m}/report", f"/match/{m}/report?t=nope"):
            res = client.get(url)
            assert res.status_code == 200
            assert res.headers.get("referrer-policy") != "no-referrer"
            assert "x-robots-tag" not in res.headers

    def test_printing_takes_the_token_off_the_address_bar(self, client, anon):
        m = _archive(client.test_user_id)
        token = _create(client, match_ids=[m])["share_token"]
        page = anon.get(f"/match/{m}/report?t={token}").text
        before = page.index("addEventListener('beforeprint'")
        after = page.index("addEventListener('afterprint'")
        assert "searchParams.delete('t')" in page[before:after]
        # ... and puts it back, so a reload after printing still works.
        assert "replaceState(window.history.state, '', tokenUrl)" in page[after:]

    def test_the_token_is_resolved_once_per_report(self, client, anon, monkeypatch):
        m = _archive(client.test_user_id)
        token = _create(client, match_ids=[m])["share_token"]
        calls = []
        real = tournaments_service.share_token_member

        def counting(db, tok, match_id):
            calls.append(match_id)
            return real(db, tok, match_id)

        monkeypatch.setattr(tournaments_service, "share_token_member", counting)
        assert anon.get(f"/match/{m}/report?t={token}").status_code == 200
        assert calls == [m]

    def test_report_loads_only_a_few_sibling_matches(self, client, anon, monkeypatch):
        uid = client.test_user_id
        current = _archive(uid, names=("Wolves", "Hawks"))
        same = [_archive(uid, names=(f"Same{i}", "Hawks")) for i in range(2)]
        rest = [_archive(uid, names=(f"Rest{i}", "Owls")) for i in range(7)]
        t = _create(client, match_ids=[current, *same, *rest])
        final, = _phases(client, t["id"], [{"name": "Final"}])
        _file(client, t["id"], [current, *same], final["id"])

        def whole_event(*_args, **_kwargs):
            raise AssertionError("the report must not load every member match")

        monkeypatch.setattr(tournaments_service, "list_member_reports", whole_event)
        page = anon.get(f"/match/{current}/report?t={t['share_token']}").text
        links = [
            mid for mid in (*same, *rest)
            if f"/match/{mid}/report?t={t['share_token']}" in page
        ]
        assert len(links) == tournament_page._MAX_OTHER_MATCHES
        # Matches of the same phase come first, so both made the cut.
        assert set(same) <= set(links)
        assert f"/match/{current}/report?t=" not in page.split("data-permalink", 1)[1].split(">", 1)[1]


class TestTimes:
    def test_cards_carry_the_epoch_for_local_time_like_the_report(self, client, anon, db_session):
        m = _archive(client.test_user_id)
        _end(db_session, m, 1772407800)
        token = _create(client, match_ids=[m])["share_token"]
        page = anon.get(f"/event/{token}").text
        assert '<span data-utc-ts="1772407800">' in page
        # The same enhancement script as the report rewrites it for the reader.
        assert "querySelectorAll('[data-utc-ts]')" in page
        report = anon.get(f"/match/{m}/report?t={token}").text
        assert 'data-utc-ts="1772407800"' in report
        assert "querySelectorAll('[data-utc-ts]')" in report

    def test_time_names_its_zone_and_agrees_with_the_day(
        self, client, anon, db_session, monkeypatch,
    ):
        monkeypatch.setenv("TZ", "Asia/Tokyo")
        time.tzset()
        try:
            m = _archive(client.test_user_id)
            _end(db_session, m, 1772407800)  # 2026-03-01 23:30 UTC
            token = _create(client, match_ids=[m])["share_token"]
            page = anon.get(f"/event/{token}").text
            # Server-local, labelled — and the same day the header files it under.
            assert '<span data-utc-ts="1772407800">2026-03-02 08:30 JST</span>' in page
            assert '<span data-day="2026-03-02">2026-03-02</span>' in page
        finally:
            monkeypatch.delenv("TZ")
            time.tzset()

    def test_utc_server_prints_the_reports_own_text(
        self, client, anon, db_session, monkeypatch,
    ):
        monkeypatch.setenv("TZ", "UTC")
        time.tzset()
        try:
            m = _archive(client.test_user_id)
            _end(db_session, m, 1772407800)
            token = _create(client, match_ids=[m])["share_token"]
            text = '<span data-utc-ts="1772407800">2026-03-01 23:30 UTC</span>'
            assert text in anon.get(f"/event/{token}").text
            assert text in anon.get(f"/match/{m}/report?t={token}").text
        finally:
            monkeypatch.delenv("TZ")
            time.tzset()


class TestFilters:
    def _two_days(self, client, db_session):
        uid = client.test_user_id
        first = _archive(uid, names=("Wolves", "Hawks"))
        second = _archive(uid, names=("Herons", "Owls"))
        _end(db_session, first, datetime(2026, 11, 29, 12))
        _end(db_session, second, datetime(2026, 12, 1, 12))
        t = _create(client, match_ids=[first, second])
        return t, first, second

    def test_a_day_without_matches_is_ignored(self, client, anon, db_session):
        t, first, second = self._two_days(client, db_session)
        page = anon.get(f"/event/{t['share_token']}?day=2026-11-30").text
        assert _card(first) in page and _card(second) in page
        # Not shown as chosen, and not carried by any link or the team form.
        assert "day=2026-11-30" not in page and 'name="day"' not in page
        assert "All days</summary>" in page

    def test_a_stale_day_on_a_single_day_event_is_no_dead_end(self, client, anon):
        m = _archive(client.test_user_id)
        token = _create(client, match_ids=[m])["share_token"]
        for day in ("2026-03-05", datetime.now().strftime("%Y-%m-%d")):
            page = anon.get(f"/event/{token}?day={day}").text
            assert _card(m) in page, day
            assert "No archived matches yet." not in page
            assert f"day={day}" not in page and 'name="day"' not in page

    def test_filters_that_leave_nothing_say_so_with_a_way_out(self, client, anon, db_session):
        t, first, second = self._two_days(client, db_session)
        token = t["share_token"]
        page = anon.get(f"/event/{token}?day=2026-11-29&team=owls&lang=es").text
        assert _card(first) not in page and _card(second) not in page
        assert "Aún no hay partidos archivados." not in page
        assert "Ningún partido coincide con estos filtros." in page
        assert f'<a href="/event/{token}?lang=es">Quitar filtros</a>' in page

    def test_an_empty_event_still_says_it_has_no_matches(self, client, anon):
        token = _create(client)["share_token"]
        page = anon.get(f"/event/{token}?team=wolves").text
        assert "No archived matches yet." in page and "Clear filters" not in page

    def test_calendar_days_follow_the_phase_and_team_filters(self, client, anon, db_session):
        t, _first, second = self._two_days(client, db_session)
        final, = _phases(client, t["id"], [{"name": "Final"}])
        _file(client, t["id"], [second], final["id"])
        token = t["share_token"]
        everything = anon.get(f"/event/{token}").text
        assert 'aria-label="2026-11-29"' in everything and 'aria-label="2026-12-01"' in everything
        for query in (f"phase={final['id']}", "team=owls"):
            page = anon.get(f"/event/{token}?{query}").text
            # Only the day the filtered matches were played on is a link; the
            # other month is still drawn, dimmed.
            assert 'aria-label="2026-12-01"' in page, query
            assert 'aria-label="2026-11-29"' not in page, query
            assert "November 2026" in page and '<span class="cal-cell">29</span>' in page
        # The header's dates describe the matches on screen, as its counts do.
        # Each day is marked for the page script, which writes it in the
        # reader's date format (as the match times); the ISO text is the
        # fallback without JavaScript.
        assert (
            '<span data-day="2026-11-29">2026-11-29</span> – '
            '<span data-day="2026-12-01">2026-12-01</span>'
        ) in everything
        assert "toLocaleDateString(undefined" in everything
        owls = anon.get(f"/event/{token}?team=owls").text
        header = owls[owls.index('<div class="stats">'):owls.index("</header>")]
        assert '<span><span data-day="2026-12-01">2026-12-01</span></span>' in header
        assert "2026-11-29" not in header

    def test_the_chosen_day_stays_a_link_to_clear_it(self, client, anon, db_session):
        t, _first, _second = self._two_days(client, db_session)
        page = anon.get(f"/event/{t['share_token']}?day=2026-11-29&team=owls").text
        # The filter's button names the day in the reader's date format too.
        assert '</span> <span data-day="2026-11-29">2026-11-29</span></summary>' in page
        assert 'class="cal-cell has sel" aria-current="true" aria-label="2026-11-29"' in page

    def test_team_filter_has_its_own_button_and_no_inline_handler(self, client, anon, db_session):
        t, _first, _second = self._two_days(client, db_session)
        page = anon.get(f"/event/{t['share_token']}").text
        form = page[page.index('<form class="teamf"'):page.index("</form>")]
        assert '<button type="submit">Filter</button>' in form
        assert "<noscript>" not in page and "onchange" not in page

    def test_no_empty_filter_row(self, client, anon):
        # Two teams but neither phases nor a second day: only the team filter.
        token = _create(client, match_ids=[_archive(client.test_user_id)])["share_token"]
        page = anon.get(f"/event/{token}").text
        assert '<form class="teamf"' in page and 'class="rows"' not in page

    def test_escape_hands_focus_back_and_only_acts_on_an_open_calendar(
        self, client, anon, db_session,
    ):
        t, _first, _second = self._two_days(client, db_session)
        page = anon.get(f"/event/{t['share_token']}").text
        assert "if(e.key!=='Escape'||!d.open)return;" in page
        assert "if(f)d.querySelector('summary').focus();" in page
        assert "if(d.open&&!d.contains(e.target))d.open=false;" in page


class TestSharedCalendar:
    def test_history_and_event_pages_draw_the_same_day_cells(self):
        days = ["2026-12-01", "2026-12-03"]
        history = history_page._calendar(
            "tok", "en", days, "2026-12-01", "", "ended", "desc", "",
        )
        event = tournament_page._day_picker(
            "tok", "en", days, set(days),
            active_phase=None, active_day="2026-12-01", active_team="",
        )
        for page in (history, event):
            assert 'class="cal-cell has sel" aria-current="true" aria-label="2026-12-01"' in page
            assert 'class="cal-cell has" aria-label="2026-12-03"' in page
            assert '<span class="cal-cell">2</span>' in page
            assert '<div class="cal-grid cal-week" aria-hidden="true">' in page
            # December 2026 starts on a Tuesday: one blank cell before day 1.
            assert page.count('<span class="cal-cell blank"></span>') == 1

    def test_a_chosen_day_links_to_clearing_it(self):
        grid = history_page._month_grid(
            2026, 12, {"2026-12-03"}, "2026-12-01", lambda day: f"/x?d={day}&a=1",
        )
        assert 'aria-label="2026-12-01" href="/x?d=&amp;a=1"' in grid
        assert 'aria-label="2026-12-03" href="/x?d=2026-12-03&amp;a=1"' in grid


class TestStandingsTiebreaks:
    def _order(self, client, anon, results):
        uid = client.test_user_id
        ids = [_played(uid, names, scores) for names, scores in results]
        t = _create(client, match_ids=ids)
        pool, = _phases(client, t["id"], [{"name": "Pool", "is_group": True}])
        _file(client, t["id"], ids, pool["id"])
        page = anon.get(f"/event/{t['share_token']}").text
        body = page[page.index("<tbody>"):page.index("</tbody>")]
        teams = {name for names, _ in results for name in names}
        return sorted(teams, key=body.index)

    def test_wins_then_set_difference(self, client, anon):
        order = self._order(client, anon, [
            (("Bravo", "Delta"), [(25, 20), (20, 25), (15, 10)]),  # 2-1
            (("Alpha", "Charlie"), [(25, 20), (25, 20)]),          # 2-0
        ])
        # One win each for Alpha and Bravo; Alpha's +2 sets beats Bravo's +1.
        # Among the losers Delta (-1) is ahead of Charlie (-2).
        assert order == ["Alpha", "Bravo", "Delta", "Charlie"]

    def test_points_ratio_breaks_equal_sets(self, client, anon):
        order = self._order(client, anon, [
            (("Alpha", "Charlie"), [(25, 23), (25, 23)]),
            (("Bravo", "Delta"), [(25, 10), (25, 10)]),
        ])
        # Both winners are 2-0; Bravo's 50/20 beats Alpha's 50/46.
        assert order == ["Bravo", "Alpha", "Charlie", "Delta"]

    def test_name_breaks_a_complete_tie(self, client, anon):
        order = self._order(client, anon, [
            (("Zebras", "delta"), [(25, 20), (25, 20)]),
            (("antelopes", "Charlie"), [(25, 20), (25, 20)]),
        ])
        assert order == ["antelopes", "Zebras", "Charlie", "delta"]


class TestLenientQueries:
    def test_unsupported_lang_defers_to_accept_language(self, client, anon):
        m = _archive(client.test_user_id)
        token = _create(client, match_ids=[m])["share_token"]
        headers = {"Accept-Language": "es-ES,es;q=0.9"}
        event = anon.get(f"/event/{token}?lang=xx", headers=headers)
        report = anon.get(f"/match/{m}/report?t={token}&lang=xx", headers=headers)
        assert '<html lang="es">' in event.text and "Informe" in event.text
        assert 'lang="es"' in report.text
        # A supported ``?lang=`` still wins over the header.
        assert '<html lang="de">' in anon.get(f"/event/{token}?lang=de", headers=headers).text

    def test_an_over_long_team_is_no_filter(self, client, anon):
        m = _archive(client.test_user_id)
        token = _create(client, match_ids=[m])["share_token"]
        res = anon.get(f"/event/{token}?team={'w' * 5000}")
        assert res.status_code == 200 and _card(m) in res.text

    def test_an_over_long_token_is_no_token(self, client, anon):
        m = _archive(client.test_user_id)
        _create(client, match_ids=[m])
        junk = "t" * 500
        # No credential for a stranger; the owner's own cookie still works.
        assert anon.get(f"/match/{m}/report?t={junk}").status_code == 401
        assert anon.get(f"/match/{m}/report.csv?t={junk}").status_code == 401
        owner = client.get(f"/match/{m}/report?t={junk}")
        assert owner.status_code == 200 and "/event/" not in owner.text
        assert client.get(f"/match/{m}/report.csv?t={junk}").status_code == 200
        assert anon.get(f"/event/{junk}").status_code == 404
