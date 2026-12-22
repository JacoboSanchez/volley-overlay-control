"""The "Top players" section of the match report."""
import itertools
import re

import app.api  # noqa: F401  (first: app.match_report and app.api import each other)
from app.match_report.player_highlights import _spread, render_player_highlights
from app.match_report.players import collect_players
from tests.test_match_report_sections import _audit, _data

MARTA = {"id": 1, "number": 7, "name": "Marta"}
ANA = {"id": 2, "number": 4, "name": "Ana"}
ZOE = {"id": 9, "number": 3, "name": "Zoe"}


def _render(sets, tags, **kw):
    audit = _audit(sets, tags=tags)
    return render_player_highlights(audit, collect_players(audit), _data(sets, tags=tags, **kw))


def _by(player, kind="kill"):
    return {"point_type": kind, "player": player}


def _cards(page):
    return {
        label: (name, detail) for label, name, detail in re.findall(
            r'<div class="label">([^<]*)</div><div class="value">([^<]*)</div>'
            r'<div class="detail">([^<]*)</div>', page,
        )
    }


def test_nothing_without_players():
    assert _render(["111"], {(1, 0): {"point_type": "kill"}}) == ""


def test_who_stood_out():
    tags = {(1, i): _by(MARTA) for i in range(4)}
    tags |= {(1, 4): _by(ANA, "ace"), (1, 5): _by(ANA, "ace"), (1, 6): _by(ZOE, "block")}
    tags |= {(1, 7): _by(MARTA, "opp_error"), (1, 8): _by(MARTA, "opp_error"), (1, 9): _by(MARTA, "opp_error")}
    cards = _cards(_render(["1111111222"], tags))
    assert cards["Top scorer"] == ("#7 Marta", "4 pts · 57% of the team&#x27;s points")
    assert cards["Most kills"] == ("#7 Marta", "4")
    assert cards["Most aces"] == ("#4 Ana", "2")
    assert cards["Best balance"] == ("#4 Ana", "+2")  # Marta gave 3 points back
    assert "Most blocks" not in cards  # one block does not stand out


def test_ties_name_two_players_but_not_a_crowd():
    two = {(1, i): _by(p) for i, p in enumerate([MARTA, MARTA, ANA, ANA])}
    assert _cards(_render(["1111"], two))["Top scorer"][0] == "#4 Ana · #7 Marta"
    three = two | {(1, 4): _by(ZOE), (1, 5): _by(ZOE)}
    assert "Top scorer" not in _cards(_render(["111111"], three))


def test_the_end_of_the_sets():
    # From 17 points on; the first 17 rallies are everybody's.
    tags = {(1, 0): _by(MARTA), (1, 1): _by(MARTA), (1, 2): _by(MARTA)}
    tags |= {(1, 18): _by(ANA), (1, 20): _by(ANA)}
    cards = _cards(_render(["1" * 25], tags))
    assert cards["Top scorer"][0] == "#7 Marta"
    assert cards["Best at the end of the sets"] == ("#4 Ana", "2 pts")


def test_race_highlights_the_best_and_lists_everyone():
    tags = {(1, 0): _by(MARTA), (1, 1): _by(MARTA), (1, 2): _by(ANA), (2, 0): _by(MARTA)}
    page = _render(["1112", "12"], tags)
    assert page.count("<svg") == 2  # wide and narrow
    assert 'aria-label="Points through the match: #7 Marta 3, #4 Ana 1"' in page
    wide = page.split("<svg")[1]
    assert wide.count('class="race t1"') == 1 and wide.count('class="race"') == 1
    marta = re.search(r'class="race t1"><title>#7 Marta: 3</title><path[^>]* d="([^"]*)"', wide)
    assert marta and marta[1].count("V") == 3
    assert wide.count("race-divider") == 1


def test_no_race_with_a_single_scorer():
    assert "<svg" not in _render(["1111"], {(1, i): _by(MARTA) for i in range(4)})


def test_points_by_set():
    tags = {(1, 0): _by(MARTA), (1, 1): _by(ANA), (2, 0): _by(MARTA), (2, 1): _by(MARTA)}
    page = _render(["11", "11"], tags)
    rows = re.findall(r'<tr><th scope="row">([^<]*)</th>(.*?)</tr>', page)
    assert [(n, re.findall(r"<b>(\d+)</b>", cells)) for n, cells in rows] == [
        ("#7 Marta", ["1", "2"]), ("#4 Ana", ["1", "0"]),
    ]
    assert "Points per player and set" not in _render(["1111"], {(1, 0): _by(MARTA), (1, 1): _by(ANA)})


def test_only_errors_still_renders():
    # A roster whose players only appear for their errors: nobody to highlight.
    assert _render(["22"], {(1, 0): _by(MARTA, "opp_error"), (1, 1): _by(MARTA, "opp_error")}) == ""


def test_names_are_escaped():
    evil = {**MARTA, "name": '"><script>'}
    page = _render(["1111", "11"], {(1, 0): _by(evil), (1, 1): _by(evil), (1, 2): _by(evil), (2, 0): _by(ANA)})
    assert "<script" not in page and page


def test_spread_keeps_labels_apart_and_inside():
    out = _spread([10, 10, 10, 90, 95], 20, 0, 100)
    assert all(b - a >= 20 for a, b in itertools.pairwise(out))
    assert min(out) >= 0 and max(out) <= 100


def test_a_set_without_tags_keeps_its_column():
    tags = {(1, 0): _by(MARTA), (1, 1): _by(ANA), (3, 0): _by(MARTA)}
    page = _render(["11", "11", "11"], tags)
    table = page.split('class="tp-map"')[1]
    assert re.findall(r'<th scope="col">(Set \d)</th>', table) == ["Set 1", "Set 2", "Set 3"]


def test_records_without_a_set_number():
    tags = {(1, i): _by(MARTA if i < 3 else ANA) for i in range(4)}
    audit = _audit(["1111"], tags=tags)
    for record in audit:
        record["result"] = {}
        record["params"].pop("set", None)
    page = render_player_highlights(audit, collect_players(audit), _data(["1111"], tags=tags))
    assert page.count("<svg") == 2 and "race-divider" not in page


def test_going_back_to_a_set_does_not_draw_it_twice():
    tags = {(1, i): _by(MARTA) for i in range(3)} | {(2, 0): _by(ANA)}
    audit = _audit(["1111", "11"], tags=tags)
    audit.append(audit.pop(3))  # the last point of set 1, recorded after set 2
    page = render_player_highlights(audit, collect_players(audit), _data(["1111", "11"], tags=tags))
    assert page.split("<svg")[1].count("race-divider") == 1


def test_a_wide_name_is_fitted_to_the_margin():
    wide = {**MARTA, "name": "W" * 40}
    page = _render(["1111"], {(1, i): _by(wide if i < 3 else ANA) for i in range(4)})
    label = re.findall(r'<text class="race-name"[^>]*>', page)
    assert [("textLength" in t) for t in label] == [False, True, False, False]
