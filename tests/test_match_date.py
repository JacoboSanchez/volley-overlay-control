"""Changing when an archived match was played."""

from __future__ import annotations

import datetime
import time

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import update

from app.api import action_log, match_archive
from app.api.game_service import GameService
from app.api.session_manager import SessionManager
from app.bootstrap import create_app
from app.db.engine import session_scope
from app.db.models.report import MatchReport
from app.match_report.video import video_moments
from app.overlay_key import make_skey
from app.video_timing import VideoTiming
from tests.conftest import login_client, make_user
from tests.helpers.audit import write_audit_records
from tests.helpers.matches import archive_match

pytestmark = pytest.mark.usefixtures("clean_sessions")

PLAYED = 1_710_000_000  # 2024-03-09


def _point(ts, score):
    return {
        "ts": ts, "action": "add_point", "params": {"team": 1},
        "result": {
            "current_set": 1, "score_set": 1,
            "team_1": {"score": score}, "team_2": {"score": 0},
        },
    }


@pytest.fixture
def owner(db_session):
    with TestClient(create_app()) as client:
        yield login_client(client, db_session, username="owner")


def _archived(user_id, oid="court1", **kwargs):
    start = time.time() - 600
    write_audit_records(
        make_skey(user_id, oid), [_point(start + 31.25, 1), _point(start + 58.5, 2)],
    )
    return archive_match(user_id, oid, **{"started_at": start, **kwargs})


def _move(client, match_id, started_at):
    return client.put(f"/api/v1/matches/{match_id}/date", json={"started_at": started_at})


def test_the_whole_report_moves(owner):
    match_id = _archived(owner.test_user_id)
    before = match_archive.load_match(match_id)
    assert _move(owner, match_id, PLAYED).status_code == 204
    after = match_archive.load_match(match_id)

    assert PLAYED <= after["started_at"] < PLAYED + 1
    assert after["duration_s"] == before["duration_s"]
    assert after["ended_at"] - after["started_at"] == pytest.approx(before["duration_s"])
    assert after["audit_log"][0]["ts"] == pytest.approx(after["started_at"] + 31.25)
    assert video_moments(after) == video_moments(before)
    # And again from there, back to where it was.
    assert _move(owner, match_id, before["started_at"]).status_code == 204
    assert match_archive.load_match(match_id)["audit_log"] == before["audit_log"]


def test_list_report_and_filters_use_the_new_date(owner):
    older, newer = _archived(owner.test_user_id), _archived(owner.test_user_id)
    _move(owner, newer, PLAYED)
    rows = owner.get("/api/v1/matches").json()["matches"]
    assert [m["match_id"] for m in rows] == [older, newer]
    assert int(rows[1]["started_at"]) == PLAYED
    days = owner.get("/api/v1/matches/days?tz=UTC").json()["days"]
    assert "2024-03-09" in days
    page = owner.get(f"/match/{newer}/report").text
    assert f'data-utc-ts="{PLAYED}"' in page
    assert ">Change date</a>" in page


def test_a_match_without_a_start_moves_by_its_end(owner):
    match_id = _archived(owner.test_user_id, started_at=None)
    _move(owner, match_id, PLAYED)
    moved = match_archive.load_match(match_id)
    assert moved["started_at"] is None
    assert PLAYED <= moved["ended_at"] < PLAYED + 1


def test_the_next_video_still_starts_from_the_last_one_set_up(owner):
    user_id = owner.test_user_id
    matches = {}
    for year, param in ((2020, "old"), (2021, "new")):
        matches[param] = match_id = _archived(user_id)
        timing = VideoTiming(param=param, format="seconds", position="query", offset=0)
        match_archive.set_video(user_id, match_id, "https://video.example/a", timing)
        with session_scope() as db:
            db.execute(update(MatchReport).where(MatchReport.match_id == match_id).values(
                updated_at=datetime.datetime(year, 1, 1, tzinfo=datetime.UTC),
            ))
    _move(owner, matches["old"], PLAYED)
    assert match_archive.last_video_time_format(user_id).param == "new"


@pytest.mark.parametrize("value", [-1, None, "x", 4_000_000_000])
def test_unusable_dates_are_refused(owner, value):
    match_id = _archived(owner.test_user_id)
    before = match_archive.load_match(match_id)
    assert _move(owner, match_id, value).status_code == 422
    assert match_archive.load_match(match_id) == before


def test_only_the_owner_changes_it(owner, db_session):
    match_id = _archived(owner.test_user_id)
    before = match_archive.load_match(match_id)
    stranger = TestClient(create_app())
    assert _move(stranger, match_id, PLAYED).status_code == 401
    assert ">Change date</a>" not in stranger.get(f"/match/{match_id}/report").text
    login_client(stranger, db_session, "stranger")
    assert _move(stranger, match_id, PLAYED).status_code == 404
    assert match_archive.load_match(match_id) == before


@pytest.fixture
def finished(db_session, mock_conf, api_backend):
    """A board showing its finished match, whose report has another date."""
    user = make_user(db_session, "date-owner")
    session = SessionManager.get_or_create(make_skey(user.id, "court1"), mock_conf, api_backend)
    GameService.add_point(session, team=1, point_type="kill")
    for _ in range(3):
        state = GameService.add_set(session, team=1).state
    assert state.last_match_id is not None
    assert match_archive.set_start(user.id, state.last_match_id, PLAYED)
    return session, state.last_match_id


def test_the_board_still_finds_its_report_after_a_restart(finished, mock_conf, api_backend):
    session, match_id = finished
    model = session.game_manager.get_current_state().get_current_model()
    SessionManager.clear()
    api_backend.get_current_model.return_value = model
    again = SessionManager.get_or_create(session.oid, mock_conf, api_backend)
    assert GameService.get_state(again).last_match_id == match_id


def test_a_point_corrected_on_the_board_still_reaches_the_report(finished):
    session, match_id = finished
    point = next(r for r in action_log.read_all(session.oid) if r["action"] == "add_point")
    match_archive.amend_point(session.oid, point["ts"], {"point_type": "ace"})
    log = match_archive.load_match(match_id)["audit_log"]
    amended = next(r for r in log if r["action"] == "add_point")
    assert amended["params"]["point_type"] == "ace"
    assert amended["ts"] == pytest.approx(PLAYED, abs=2)
