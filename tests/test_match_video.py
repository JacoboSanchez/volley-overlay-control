"""The public link to the match video: set on the board, kept in the report."""

from __future__ import annotations

import html
import json
import re
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

import pytest
from fastapi.testclient import TestClient

from app.api import match_archive
from app.api.game_service import GameService
from app.api.session_manager import SessionManager
from app.bootstrap import create_app
from app.match_report.stats import _collapse_undos
from app.match_report.video import event_links, event_starts, video_moments
from app.overlay_key import make_skey, split_skey
from app.video_timing import VideoTiming, link_at, stored_video_timing, video_player_default
from app.video_url import MAX_VIDEO_URL_LENGTH, normalize_video_url, stored_video_url
from tests.conftest import login_client, make_user
from tests.helpers.audit import write_audit_records
from tests.helpers.matches import archive_match

URL = "https://video.example/watch?v=abc&t=5"
OTHER = "http://peertube.example/w/xyz"

pytestmark = pytest.mark.usefixtures("clean_sessions")


# --- what counts as a link ---------------------------------------------------


@pytest.mark.parametrize("value, stored", [
    (URL, URL),
    (f"  {OTHER}\n", OTHER),
    ("HTTPS://Video.Example/A", "HTTPS://Video.Example/A"),
    ("", None),
    ("   ", None),
    (None, None),
])
def test_normalize_accepts_any_web_address(value, stored):
    assert normalize_video_url(value) == stored


@pytest.mark.parametrize("value", [
    "javascript:alert(1)",
    "data:text/html,x",
    "ftp://video.example/a",
    "//video.example/a",
    "/watch",
    "video.example/a",
    "https://",
    "https:///a",
    "https://[bad/a",
    "https://video.example/a b",
    "https://video.example\\@evil.example/",
    "https://video.example/\x00",
    "https://video.example/\ud800",
    "https://exa<mple.com/",
    "https://video.example:99999/",
    "https://video.example/" + "a" * MAX_VIDEO_URL_LENGTH,
])
def test_normalize_rejects_anything_else(value):
    with pytest.raises(ValueError):
        normalize_video_url(value)
    assert stored_video_url(value) is None


# --- on the board ------------------------------------------------------------


@pytest.fixture
def session(db_session, mock_conf, api_backend):
    user = make_user(db_session, "video-owner")
    return SessionManager.get_or_create(make_skey(user.id, "court1"), mock_conf, api_backend)


def _finish(session):
    result = None
    for _ in range(3):
        result = GameService.add_set(session, team=1)
    return result.state


def _reload(session, mock_conf, api_backend):
    """The same board after a restart, its scores kept."""
    state = session.game_manager.get_current_state()
    SessionManager.clear()
    api_backend.get_current_model.return_value = state.get_current_model()
    return SessionManager.get_or_create(session.oid, mock_conf, api_backend)


def test_link_moves_to_the_report_and_not_to_the_next_match(session):
    assert GameService.set_video_url(session, URL).state.video_url == URL
    GameService.add_point(session, team=1)
    state = _finish(session)
    assert state.video_url == URL
    report = match_archive.load_match(state.last_match_id)
    assert report["video_url"] == URL
    assert "video_url" not in report["final_state"]

    assert GameService.reset(session).state.video_url is None
    second = _finish(session).last_match_id
    assert match_archive.load_match(second)["video_url"] is None
    assert match_archive.load_match(state.last_match_id)["video_url"] == URL


def test_reset_clears_a_link_even_if_nothing_was_played(session):
    GameService.set_video_url(session, URL)
    assert GameService.reset(session).state.video_url is None


def test_finished_match_is_only_edited_in_its_report(session):
    GameService.set_video_url(session, URL)
    _finish(session)
    result = GameService.set_video_url(session, OTHER)
    assert result.success is False
    assert result.state.video_url == URL


def test_undoing_the_match_point_opens_the_link_again(session):
    GameService.set_video_url(session, URL)
    _finish(session)
    assert GameService.undo_last(session).state.video_url == URL
    assert GameService.set_video_url(session, OTHER).success is True
    final = GameService.add_set(session, team=1).state
    assert match_archive.load_match(final.last_match_id)["video_url"] == OTHER


def test_setting_a_link_advances_the_state_revision(session):
    before = GameService.get_state(session).revision
    assert GameService.set_video_url(session, URL).state.revision == before + 1


def test_link_survives_a_restart(session, mock_conf, api_backend):
    GameService.set_video_url(session, URL)
    assert _reload(session, mock_conf, api_backend).video_url == URL


def test_restart_reads_the_link_edited_in_the_report(session, mock_conf, api_backend):
    GameService.set_video_url(session, URL)
    match_id = _finish(session).last_match_id
    match_archive.set_video(split_skey(session.oid)[0], match_id, OTHER)
    restored = _reload(session, mock_conf, api_backend)
    state = GameService.get_state(restored)
    assert (state.last_match_id, state.video_url) == (match_id, OTHER)


def test_match_without_a_report_does_not_offer_the_previous_one(session):
    """Typing the final score ends the match without archiving it."""
    _finish(session)
    GameService.reset(session)
    state = GameService.set_sets_value(session, team=2, value=3).state
    assert state.match_finished is True
    assert state.last_match_id is None
    assert GameService.set_video_url(session, URL).success is True


def test_match_ended_by_the_rules_does_not_offer_the_previous_report(session):
    first = _finish(session).last_match_id
    GameService.reset(session)
    GameService.add_set(session, team=1)
    GameService.add_set(session, team=1)
    state = GameService.set_rules(session, sets_limit=3).state
    assert state.match_finished is True
    assert state.last_match_id is None
    assert GameService.set_video_url(session, URL).success is True
    assert match_archive.load_match(first)["video_url"] is None


def test_typed_ending_after_an_undo_is_not_the_undone_report(session):
    GameService.set_video_url(session, URL)
    _finish(session)
    GameService.undo_last(session)
    GameService.set_video_url(session, OTHER)
    state = GameService.set_sets_value(session, team=1, value=3).state
    assert (state.last_match_id, state.video_url) == (None, OTHER)


def test_board_takes_the_link_the_report_kept(session):
    """Two edits at once: the one that reaches the board last may be older."""
    match_id = _finish(session).last_match_id
    match_archive.set_video(split_skey(session.oid)[0], match_id, OTHER)
    GameService.sync_report_video_url(session, match_id)
    assert GameService.get_state(session).video_url == OTHER


# --- over HTTP ---------------------------------------------------------------


@pytest.fixture
def owner(db_session):
    with TestClient(create_app()) as client:
        yield login_client(client, db_session, username="owner")


def _init(client, oid="court1"):
    assert client.post("/api/v1/session/init", json={"oid": oid}).json()["success"]


def test_whoever_holds_the_control_link_can_set_it(owner, db_session):
    created = owner.post("/api/v1/overlays", json={"oid": "court1", "description": ""})
    token = created.json()["control_token"]
    _init(owner)
    operator = TestClient(create_app())
    response = operator.post(f"/api/v1/session/video?c={token}", json={"video_url": URL})
    assert response.status_code == 200, response.text
    assert response.json()["state"]["video_url"] == URL
    assert operator.post(
        "/api/v1/session/video?oid=court1", json={"video_url": URL},
    ).status_code == 401
    bad = owner.post("/api/v1/session/video?oid=court1", json={"video_url": "javascript:x"})
    assert bad.status_code == 422
    # Valid JSON, but text that cannot be encoded: it must not get in, where
    # it would break every later answer of the board.
    # (The error reply cannot quote it either, hence not simply a 422.)
    lone = TestClient(owner.app, cookies=owner.cookies, raise_server_exceptions=False).post(
        "/api/v1/session/video?oid=court1",
        content='{"video_url": "https://a.example/\\ud800"}',
        headers={"Content-Type": "application/json"},
    )
    assert lone.status_code >= 400
    assert owner.get("/api/v1/state?oid=court1").status_code == 200


def test_public_bookmark_cannot_set_it(owner):
    created = owner.post("/api/v1/overlays", json={"oid": "court1", "description": ""}).json()
    response = owner.patch("/api/v1/overlays/court1", json={"public_control": True})
    assert response.status_code == 200, response.text
    _init(owner)
    visitor = TestClient(create_app())
    query = "u=owner&oid=court1"
    # The bookmark does open the board...
    assert visitor.get(f"/api/v1/state?{query}").status_code == 200
    # ...but not the link, not even with the owner's cookie alongside.
    for client in (visitor, owner):
        denied = client.post(f"/api/v1/session/video?{query}", json={"video_url": URL})
        assert denied.status_code == 403
    assert visitor.get(f"/api/v1/state?{query}").json()["video_url"] is None
    token = created["control_token"]
    allowed = visitor.post(f"/api/v1/session/video?{query}&c={token}", json={"video_url": URL})
    assert allowed.status_code == 200


def test_owner_edits_a_report_and_its_board_follows(owner):
    _init(owner)
    for _ in range(3):
        state = owner.post("/api/v1/game/add-set?oid=court1", json={"team": 1}).json()["state"]
    match_id = state["last_match_id"]

    def patch(url):
        return owner.patch(f"/api/v1/matches/{match_id}", json={"video_url": url})

    def board():
        return owner.get("/api/v1/state?oid=court1").json()["video_url"]

    assert patch(URL).status_code == 204
    assert board() == URL
    assert owner.get("/api/v1/matches").json()["matches"][0]["video_url"] == URL
    assert patch("nope").status_code == 422
    assert patch(None).status_code == 204
    assert board() is None

    # A new match on the board is not touched by an edit of the old report.
    owner.post("/api/v1/game/reset?oid=court1")
    assert patch(URL).status_code == 204
    assert board() is None
    assert owner.get(f"/api/v1/matches/{match_id}").json()["video_url"] == URL


def test_only_the_owner_edits_a_report(owner, db_session):
    match_id = archive_match(owner.test_user_id, video_url=URL)
    other = TestClient(create_app())
    path = f"/api/v1/matches/{match_id}"
    assert other.patch(path, json={"video_url": None}).status_code == 401
    login_client(other, db_session, username="intruder")
    assert other.patch(path, json={"video_url": None}).status_code == 404
    assert match_archive.load_match(match_id)["video_url"] == URL


# --- the report page ---------------------------------------------------------


def _report(client, match_id, **params):
    response = client.get(f"/match/{match_id}/report", params={"lang": "en", **params})
    assert response.status_code == 200
    return response.text


def test_report_links_to_the_video_and_only_the_owner_edits(owner, monkeypatch):
    monkeypatch.setenv("MATCH_REPORT_PUBLIC", "true")
    match_id = archive_match(owner.test_user_id, video_url=URL)
    escaped = URL.replace("&", "&amp;")
    page = _report(TestClient(create_app()), match_id)
    assert f'class="watch-video" href="{escaped}" target="_blank" rel="noopener noreferrer"' in page
    assert "Watch video" in page
    assert 'href="/reports?' not in page

    page = _report(owner, match_id)
    assert ">Edit video</a>" in page


def test_report_without_a_link_has_no_button(owner):
    page = _report(owner, archive_match(owner.test_user_id))
    assert 'class="watch-video"' not in page
    assert ">Add video</a>" in page


def test_report_never_renders_an_unsafe_stored_link(owner):
    match_id = archive_match(owner.test_user_id, video_url="javascript:alert(1)")
    assert "javascript:alert" not in _report(owner, match_id)


# --- opening the video at a point --------------------------------------------

TIMING = {"param": "t", "format": "seconds", "position": "query", "offset": 754}
LINK_CASES = json.loads(
    (Path(__file__).parent.parent / "frontend/src/test/fixtures/videoLinks.json").read_text()
)


def _event(action, ts, team=1, score=(0, 0), set_=1, **params):
    return {
        "ts": ts, "action": action, "params": {"team": team, **params},
        "result": {
            "current_set": set_, "score_set": set_,
            "team_1": {"score": score[0]}, "team_2": {"score": score[1]},
        },
    }


LOG = [
    _event("add_point", 1031, 1, (1, 0)),
    _event("add_point", 1058, 2, (1, 1)),
    _event("change_serve", 1070, 1, (1, 1)),
    _event("add_timeout", 1075, 2, (1, 1)),
    _event("add_point", 1120, 1, (25, 1)),
    _event("add_point", 1400, 2, (0, 1), set_=2),
]


def _archived(user_id, log=LOG, started_at=1000.0):
    write_audit_records(make_skey(user_id, "court1"), log)
    return archive_match(user_id, video_url=URL, started_at=started_at)


@pytest.mark.parametrize("case", LINK_CASES, ids=lambda c: c["link"])
def test_link_at_writes_the_time_as_the_site_does(case):
    timing = VideoTiming(offset=case["second"], **{k: case[k] for k in ("param", "format", "position")})
    assert link_at(case["url"], timing, 0) == (case["link"], case["second"])


def test_no_link_before_the_recording():
    timing = VideoTiming(**{**TIMING, "offset": -30})
    assert link_at(URL, timing, 29) is None
    assert link_at(URL, timing, 30.9) == ("https://video.example/watch?v=abc&t=0", 0)


@pytest.mark.parametrize("change", [
    {"param": ""}, {"param": "a&b"}, {"param": "t\n"}, {"param": "é"}, {"param": "a" * 33},
    {"format": "x"}, {"position": "path"}, {"offset": 864_001}, {"offset": None},
])
def test_unusable_timing_is_refused_and_never_read_back(owner, change):
    match_id = _archived(owner.test_user_id)
    bad = {**TIMING, **change}
    body = {"video_url": URL, "video_timing": bad}
    assert owner.patch(f"/api/v1/matches/{match_id}", json=body).status_code == 422
    assert stored_video_timing(bad) is None


def test_every_event_begins_where_the_previous_one_ended():
    # The change of serve is neither linked nor a beginning.
    assert event_starts(LOG, 1000.0) == [0.0, 31.0, None, 58.0, 75.0, 380.0]


def test_a_set_opens_shortly_before_its_first_event():
    won = _event("add_point", 1100, 1, (25, 20))
    given = _event("add_set", 1100, 1, (0, 0), set_=2)
    for end in (won, given):
        first = _event("add_point", 1400, 2, (0, 1), set_=2)
        second = _event("add_point", 1430, 2, (0, 2), set_=2)
        assert event_starts([end, first, second], 1000.0)[1:] == [380.0, 400.0]
        # Never before the previous set was over.
        early = _event("add_timeout", 1112, 2, (0, 0), set_=2)
        assert event_starts([end, early], 1000.0)[1] == 100.0


def test_a_match_started_by_its_first_point_opens_a_little_earlier():
    assert event_starts(LOG, 1031.0)[:2] == [-10.0, 0.0]
    assert [m["kind"] for m in video_moments(
        {"audit_log": LOG, "started_at": 1031.0},
    )["moments"]] == ["point", "set_end"]


def test_moments_to_line_up_with(owner):
    match_id = _archived(owner.test_user_id)
    body = owner.get(f"/api/v1/matches/{match_id}/video").json()
    assert body["match"]["match_id"] == match_id
    assert body["match"]["oid"] == "court1"
    assert (body["video_url"], body["video_timing"], body["last_format"]) == (URL, None, None)
    assert body["moments"] == [
        {"kind": "start", "at": 0, "set": None, "score": None},
        {"kind": "point", "at": 31, "set": 1, "score": [1, 0]},
        {"kind": "set_end", "at": 120, "set": 1, "score": [25, 1]},
    ]
    # Not the first point of set 2, though it is later.
    assert body["check"] == {"kind": "point", "at": 75, "set": 1, "score": [25, 1]}

    empty = owner.get(f"/api/v1/matches/{archive_match(owner.test_user_id, "court2")}/video").json()
    assert (empty["moments"], empty["check"]) == ([], None)


def test_timing_goes_with_its_link(owner):
    match_id = _archived(owner.test_user_id)
    path = f"/api/v1/matches/{match_id}"

    def patch(**body):
        assert owner.patch(path, json=body).status_code == 204
        return owner.get(path).json()["video_timing"]

    assert patch(video_url=URL, video_timing=TIMING) == TIMING
    assert patch(video_url=URL) == TIMING
    # The format is offered for the next match; the offset is that match's own.
    other = _archived(owner.test_user_id)
    offered = owner.get(f"/api/v1/matches/{other}/video").json()["last_format"]
    assert offered == {"param": "t", "format": "seconds", "position": "query"}

    assert patch(video_url=OTHER) is None
    assert patch(video_url=OTHER, video_timing=TIMING) == TIMING
    assert patch(video_url=OTHER, video_timing=None) is None
    assert patch(video_url=None, video_timing=TIMING) is None


def test_only_the_owner_reads_what_editing_needs(owner, db_session):
    match_id = _archived(owner.test_user_id)
    stranger = TestClient(create_app())
    path = f"/api/v1/matches/{match_id}/video"
    assert stranger.get(path).status_code == 401
    login_client(stranger, db_session, "stranger")
    assert stranger.get(path).status_code == 404


def test_report_links_every_point_and_timeout(owner):
    match_id = _archived(owner.test_user_id)
    assert 'class="play"' not in _report(owner, match_id)
    owner.patch(
        f"/api/v1/matches/{match_id}", json={"video_url": URL, "video_timing": TIMING},
    )
    page = _report(owner, match_id)
    links = re.findall(r'<a class="play" href="([^"]*)"[^>]*aria-label="([^"]*)"', page)
    base = "https://video.example/watch?v=abc&amp;t="
    assert links == [
        (f"{base}754", "Watch set 1"),
        (f"{base}754", "Watch video: 1–0, Point — Team 1, 12:34"),
        (f"{base}785", "Watch video: 1–1, Point — Team 2, 13:05"),
        (f"{base}812", "Watch video: Timeout — Team 2, 13:32"),
        (f"{base}829", "Watch video: 25–1, Point — Team 1, 13:49"),
        (f"{base}1134", "Watch set 2"),
        (f"{base}1134", "Watch video: 0–1, Point — Team 2, 18:54"),
    ]
    assert "Pick any point or timeout to watch it." in page
    # The plain button still opens the video as it was given.
    assert f'class="watch-video" href="{URL.replace("&", "&amp;")}"' in page


def test_report_leads_its_owner_to_the_form_and_back(owner):
    match_id = _archived(owner.test_user_id)
    hrefs = re.findall(r'href="(/reports\?[^"]*)"', _report(owner, match_id))
    assert [parse_qs(urlsplit(html.unescape(href)).query) for href in hrefs] == [
        {form: [match_id], "return": [f"/match/{match_id}/report?lang=en"]}
        for form in ("date", "video")
    ]


def test_a_rally_the_recording_begins_in_opens_at_its_start():
    timing = VideoTiming(**{**TIMING, "offset": -20})
    links = event_links(LOG, 1000.0, (URL, timing))
    # The first point ended 11 seconds into the video, and is seen in it.
    assert links[id(LOG[0])] == ("https://video.example/watch?v=abc&t=0", 0)
    late = VideoTiming(**{**TIMING, "offset": -40})
    assert id(LOG[0]) not in event_links(LOG, 1000.0, (URL, late))


@pytest.mark.parametrize("logged", [True, False])
def test_an_undone_point_does_not_take_a_valid_one_with_it(logged):
    # The live log has already lost the undone point; an old one still has it.
    mistake = _event("add_point", 1060, 1, (2, 1))
    undo = _event("add_point", 1070, 1, (1, 1), undo=True)
    log = [*LOG[:2], *([mistake] if logged else []), undo]
    assert _collapse_undos(log) == LOG[:2]
    # Nor one of the previous set.
    undo = _event("add_point", 1410, 1, (0, 1), set_=2, undo=True)
    assert _collapse_undos([*LOG, undo]) == LOG


def test_an_old_log_loses_an_undone_set_point():
    # Without ``score_set`` the point that won the set is logged in the next.
    won = _event("add_point", 1120, 1, (0, 0), set_=2)
    undo = _event("add_point", 1130, 1, (24, 1), undo=True)
    for record in (won, undo):
        del record["result"]["score_set"]
    assert _collapse_undos([won, undo]) == []


# --- the player in the report ------------------------------------------------

PLAYER = {
    "kind": "frame", "url": "https://video.example/embed/abc?autoplay=1",
    "param": "start", "format": "seconds", "position": "query",
}


def _with_player(owner, player=PLAYER):
    match_id = _archived(owner.test_user_id)
    response = owner.patch(
        f"/api/v1/matches/{match_id}",
        json={"video_url": URL, "video_timing": {**TIMING, "player": player}},
    )
    assert response.status_code == 204, response.text
    return match_id


def _csp(response, name):
    return next((
        part.split()[1:] for part in response.headers["content-security-policy"].split("; ")
        if part.startswith(f"{name} ")
    ), None)


@pytest.mark.parametrize("value, expected", [
    (None, "on"), ("", "on"), ("true", "on"), ("Yes", "on"), ("nonsense", "on"),
    ("false", "off"), ("0", "off"), (" DISABLED ", "disabled"),
])
def test_player_default(monkeypatch, value, expected):
    monkeypatch.delenv("MATCH_VIDEO_PLAYER", raising=False)
    if value is not None:
        monkeypatch.setenv("MATCH_VIDEO_PLAYER", value)
    assert video_player_default() == expected


@pytest.mark.parametrize("change", [
    {"url": "http://video.example/embed"}, {"url": "javascript:alert(1)"}, {"url": ""},
    {"url": "https://me@video.example/"}, {"kind": "object"}, {"param": "a&b"},
])
def test_unusable_player_is_refused(owner, change):
    match_id = _archived(owner.test_user_id)
    assert owner.patch(f"/api/v1/matches/{match_id}", json={
        "video_url": URL, "video_timing": {**TIMING, "player": {**PLAYER, **change}},
    }).status_code == 422


def test_no_choice_is_not_the_choice_of_no_player(owner):
    match_id = _archived(owner.test_user_id)
    path = f"/api/v1/matches/{match_id}"

    def patch(url=URL, **timing):
        body = {"video_url": url, "video_timing": {**TIMING, **timing}}
        assert owner.patch(path, json=body).status_code == 204
        return owner.get(f"{path}/video").json()["video_timing"]

    assert patch() == TIMING
    assert patch(player=None) == {**TIMING, "player": None}
    # Left out, it stays as it was...
    assert patch(offset=5) == {**TIMING, "offset": 5, "player": None}
    assert patch(player=PLAYER) == {**TIMING, "player": PLAYER}
    assert patch() == {**TIMING, "player": PLAYER}
    # ...for the same video.
    assert patch(OTHER) == TIMING


def test_report_plays_the_video(owner):
    match_id = _with_player(owner)
    response = owner.get(f"/match/{match_id}/report?lang=en")
    page = response.text
    embed = "https://video.example/embed/abc?autoplay=1&amp;start="
    seconds = [754, 754, 785, 812, 829, 1134, 1134]
    assert re.findall(r'data-player="([^"]*)"', page) == [f"{embed}{s}" for s in seconds]
    # The links still work without the player, and nothing loads by itself.
    assert page.count('class="play" href="https://video.example/watch') == len(seconds)
    # In sight, right under the result, which has no button to the site then.
    assert page.index('class="card hero"') < page.index('id="match-video"') < page.index('id="report-details"')
    assert 'class="watch-video"' not in page
    assert 'class="video-print"' in page
    assert "<iframe" not in page and "<video" not in page
    assert _csp(response, "frame-src") == ["'self'", "https://video.example"]
    assert _csp(response, "script-src") == ["'self'", "'unsafe-inline'"]


def test_report_plays_a_video_file(owner):
    match_id = _with_player(owner, {**PLAYER, "kind": "video", "url": "https://f.example/m.mp4"})
    response = owner.get(f"/match/{match_id}/report")
    assert 'data-src="https://f.example/m.mp4"' in response.text
    assert 'data-second="785"' in response.text
    assert _csp(response, "media-src") == ["'self'", "https:"]
    assert _csp(response, "frame-src") == ["'self'"]


@pytest.mark.parametrize("player, mode", [(None, "true"), (PLAYER, "disabled")])
def test_report_without_a_player_is_as_it_was(owner, monkeypatch, player, mode):
    match_id = _with_player(owner, player)
    monkeypatch.setenv("MATCH_VIDEO_PLAYER", mode)
    response = owner.get(f"/match/{match_id}/report")
    assert "video-player" not in response.text and "data-player" not in response.text
    assert 'class="watch-video"' in response.text
    assert 'class="play"' in response.text
    assert _csp(response, "frame-src") == ["'self'"]
    form = owner.get(f"/api/v1/matches/{match_id}/video").json()
    assert form["player_default"] == ("disabled" if mode == "disabled" else "on")


def test_there_is_no_player_with_nothing_to_play(owner):
    match_id = archive_match(owner.test_user_id, "court2")
    owner.patch(f"/api/v1/matches/{match_id}", json={
        "video_url": URL, "video_timing": {**TIMING, "player": PLAYER},
    })
    page = _report(owner, match_id)
    assert "video-player" not in page
    assert 'class="watch-video"' in page


def test_the_default_does_not_undo_a_choice(owner, monkeypatch):
    match_id = _with_player(owner)
    monkeypatch.setenv("MATCH_VIDEO_PLAYER", "false")
    assert 'id="video-player"' in _report(owner, match_id)


def test_own_csp_is_left_alone(owner, monkeypatch):
    monkeypatch.setenv("SECURITY_CSP", "default-src 'self'")
    response = owner.get(f"/match/{_with_player(owner)}/report")
    assert response.headers["content-security-policy"] == "default-src 'self'"


def test_only_the_owner_previews_a_player_and_only_in_a_frame(owner, monkeypatch):
    match_id = _with_player(owner)
    path = f"/match/{match_id}/video-preview"
    params = {"player": json.dumps(PLAYER), "second": 90}
    response = owner.get(path, params=params)
    assert response.status_code == 200
    assert 'src="https://video.example/embed/abc?autoplay=1&amp;start=90"' in response.text
    assert _csp(response, "frame-src") == ["'self'", "https://video.example"]
    assert response.headers["x-frame-options"] == "SAMEORIGIN"

    bad = {**params, "player": json.dumps({**PLAYER, "url": "javascript:alert(1)"})}
    assert owner.get(path, params=bad).status_code == 422
    direct = owner.get(path, params=params, headers={"Sec-Fetch-Dest": "document"})
    assert direct.status_code == 403
    monkeypatch.setenv("MATCH_REPORT_PUBLIC", "true")
    assert TestClient(create_app()).get(path, params=params).status_code == 404
    monkeypatch.setenv("MATCH_VIDEO_PLAYER", "disabled")
    assert owner.get(path, params=params).status_code == 404
