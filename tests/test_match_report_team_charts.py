"""The "Teams in detail" charts of the match report."""

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

import app.api  # noqa: F401  (first: app.match_report and app.api import each other)
from app.api import match_archive
from app.api.schemas import ERROR_TYPES
from app.auth import service
from app.match_report import match_report_router
from app.match_report.stats import _compute_stats, _serve_receive_by_set, _serve_receive_summary
from app.match_report.team_charts import (
    errors_by_cause,
    points_by_set,
    reception_by_set,
    render_team_charts,
    stretch_of,
    stretches,
)
from app.overlay_key import make_skey
from tests.test_match_report_sections import _audit, _data, _h2h_row, _result_only


@pytest.mark.parametrize("before, limit, third", [
    ((0, 0), 25, 0), ((8, 3), 25, 0), ((3, 9), 25, 1), ((16, 16), 25, 1),
    ((17, 2), 25, 2), ((27, 27), 25, 2), ((5, 0), 15, 1), ((0, 0), 0, 0),
])
def test_stretch_of(before, limit, third):
    assert stretch_of(before, limit) == third


def test_nothing_without_a_point_log():
    assert render_team_charts(_result_only([(25, 20), (25, 18)])) == ""


def test_a_match_without_tags_gets_only_what_it_can_show():
    page = render_team_charts(_data(["1" * 25 + "2" * 10, "2" * 25]))
    assert "Points by stretch of the set" in page and "Reception efficiency by set" in page
    assert "Points by set" not in page and "Own errors by cause" not in page


def test_stretches_follow_the_leading_score():
    page = stretches(_data(["1" * 9 + "2" * 9 + "1" * 16]))
    # 0-8 is the start; from 9 on, the leader is in the middle, from 17 the end.
    assert _h2h_row(page, "Start") == ("9", "0")
    assert _h2h_row(page, "Middle") == ("8", "9")
    assert _h2h_row(page, "End") == ("8", "0")


def test_the_deciding_set_is_split_by_its_own_target():
    data = _data(["1" * 25, "2" * 25, "1" * 15])
    decider = type(data)(**{**data.__dict__, "sets_limit": 3})
    assert _h2h_row(stretches(decider), "Start") == ("14", "9")  # 9 + 5 of 15
    assert decider.points_limit(2) == 25 and decider.points_limit(3) == 15


def test_points_by_set_shows_types_and_the_untagged_rest():
    page = points_by_set(_data(["1112", "2"], tags={
        (1, 0): {"point_type": "kill"}, (1, 1): {"point_type": "ace"},
    }))
    assert 'aria-label="Alpha, 3 pts: Kills 1, Aces 1, Untagged 1"' in page
    assert 'aria-label="Bravo, 1 pts: Untagged 1"' in page
    assert 'aria-label="Alpha, 0 pts"' in page
    assert "Blocks" not in page  # not in the legend: nobody blocked


def test_names_are_escaped():
    page = points_by_set(_data(["1"], names=('A"><b>', "B"), tags={(1, 0): {"point_type": "kill"}}))
    assert "<b>" not in page


def test_reception_is_what_the_rival_served():
    # Alpha serves first. Set 1: loses the 2nd rally on serve, then receives.
    page = reception_by_set(_data(["12121", "11"]))
    assert _h2h_row(page, "Set 1") == ("100%", "67%")
    assert _h2h_row(page, "Set 2") == ("—", "0%")
    assert reception_by_set(_data(["12121"])) == ""


def test_the_sets_add_up_to_the_match():
    audit = _audit(["12121", "2211", "1"])
    by_set = _serve_receive_by_set(audit, 1)
    assert set(by_set) == {1, 2, 3}
    assert sum(s[t]["served"] for s in by_set.values() for t in (1, 2)) == 10
    assert _compute_stats(audit, initial_serve=1)["serve_receive"] == _serve_receive_summary(audit, 1)


def test_errors_belong_to_the_team_that_made_them():
    page = errors_by_cause(_data(["112"], tags={
        (1, 0): {"point_type": "opp_error", "error_type": "serve_error"},
        (1, 1): {"point_type": "opp_error", "error_type": "serve_error"},
        (1, 2): {"point_type": "opp_error", "error_type": "net_fault"},
    }))
    assert _h2h_row(page, "Serve errors") == ("0", "2")
    assert _h2h_row(page, "Net faults") == ("1", "0")
    assert " lead" not in page  # more errors is not better


def test_every_cause_has_its_own_row():
    page = errors_by_cause(_data(["1" * len(ERROR_TYPES)], tags={
        (1, i): {"point_type": "opp_error", "error_type": cause}
        for i, cause in enumerate(ERROR_TYPES)
    }))
    for label in ("Reception errors", "Setting errors", "Defense errors", "Other errors"):
        assert _h2h_row(page, label) == ("0", "1")
    assert "No cause recorded" not in page


def test_errors_without_a_cause_are_not_hidden():
    page = errors_by_cause(_data(["111"], tags={
        (1, 0): {"point_type": "opp_error", "error_type": "serve_error"},
        (1, 1): {"point_type": "opp_error"}, (1, 2): {"point_type": "opp_error"},
    }))
    assert _h2h_row(page, "Serve errors") == ("0", "1")
    assert _h2h_row(page, "No cause recorded") == ("0", "2")


def test_a_score_corrected_below_the_tagged_points():
    data = _data(["1111"], tags={(1, i): {"point_type": "kill"} for i in range(4)})
    page = points_by_set(type(data)(**{**data.__dict__, "set_scores": ((2, 0),)}))
    assert 'aria-label="Alpha, 4 pts: Kills 4"' in page


def test_the_archived_rules_reach_the_charts(monkeypatch, db_session):
    monkeypatch.setenv("MATCH_REPORT_PUBLIC", "true")
    user = service.create_user(db_session, username="reporter", password="password123")
    db_session.commit()
    monkeypatch.setattr(match_archive.action_log, "read_all", lambda *_a, **_k: _audit(["1" * 21]))
    match_id = match_archive.archive_match(
        oid=make_skey(user.id, "beach"), customization={},
        points_limit=21, points_limit_last_set=15, sets_limit=3,
        final_state={"team_1": {"scores": {"set_1": 21}}, "team_2": {}},
    )
    application = FastAPI()
    application.include_router(match_report_router)
    page = TestClient(application).get(f"/match/{match_id}/report?lang=en").text
    assert "Teams in detail" in page
    assert _h2h_row(page, "Start") == ("7", "0")  # a third of 21
