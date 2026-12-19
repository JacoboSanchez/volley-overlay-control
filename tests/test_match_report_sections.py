"""Section renderers of the match report (``app.match_report.sections``).

Pure functions over a hand-built audit log: what each section shows, and
which sections a report gets depending on what was recorded.
"""
import re

from app.match_report.sections import (
    ReportData,
    render_head_to_head,
    render_hero,
    render_lead_share,
    render_momentum_chart,
    render_more_matches,
    render_point_types,
    render_set_cards,
    set_flows,
)
from app.match_report.stats import _compute_stats


def _audit(sets, *, serve=True, tags=None, timeouts=()):
    """Audit log from per-set rally-winner strings, e.g. ``["1121", "22"]``.

    *timeouts* are ``(set, rallies before it, team)``; *tags* maps a rally's
    ``(set, index)`` to extra ``add_point`` params.
    """
    records = []
    ts = 1000.0
    for set_num, winners in enumerate(sets, start=1):
        a = b = 0
        for index, winner in enumerate(winners):
            for at_set, before, team in timeouts:
                if (at_set, before) == (set_num, index):
                    ts += 30
                    records.append({
                        "ts": ts, "action": "add_timeout",
                        "params": {"team": team, "undo": False},
                        "result": {"current_set": set_num},
                    })
            team = int(winner)
            a, b = a + (team == 1), b + (team == 2)
            ts += 20
            result = {
                "current_set": set_num, "score_set": set_num,
                "team_1": {"score": a}, "team_2": {"score": b},
            }
            if serve:
                result["serve"] = "A" if team == 1 else "B"
            records.append({
                "ts": ts, "action": "add_point",
                "params": {"team": team, "undo": False, **(tags or {}).get((set_num, index), {})},
                "result": result,
            })
    return records


def _data(sets, *, initial_serve=1, names=("Alpha", "Bravo"), locale="en", **kw):
    audit = _audit(sets, **kw)
    scores = tuple((s.count("1"), s.count("2")) for s in sets)
    return ReportData(
        locale=locale, names=names,
        sets_won=(sum(a > b for a, b in scores), sum(b > a for a, b in scores)),
        set_scores=scores, flows=set_flows(audit),
        stats=_compute_stats(audit, initial_serve=initial_serve),
    )


def _result_only(scores, **kw):
    """A match archived with its final score but no point-by-point log."""
    return ReportData(
        locale=kw.get("locale", "en"), names=("Alpha", "Bravo"),
        sets_won=(sum(a > b for a, b in scores), sum(b > a for a, b in scores)),
        set_scores=tuple(scores), flows={}, stats=_compute_stats([]),
    )


def _h2h_row(html, label):
    """``(team 1 text, team 2 text)`` of the head-to-head row named *label*."""
    for row in html.split("<tr>")[1:]:
        if f'<th scope="row">{label}</th>' in row:
            return tuple(re.findall(r'<span class="num">([^<]*)</span>', row))
    raise AssertionError(f"no {label!r} row")


class TestSetFlow:
    def test_runs_leads_and_ties(self):
        flow = set_flows(_audit(["1112222111"]))[1]
        assert flow.pairs[-1] == (6, 4)
        assert flow.rally_winners == [1, 1, 1, 2, 2, 2, 2, 1, 1, 1]
        assert (flow.best_run(1), flow.best_run(2)) == (3, 4)
        assert (flow.biggest_lead(1), flow.biggest_lead(2)) == (3, 1)
        # Level at 3-3 and 4-4.
        assert flow.ties == 2

    def test_manual_score_edit_breaks_a_run(self):
        audit = _audit(["11"])
        audit.append({
            "ts": 2000.0, "action": "set_score",
            "params": {"team": 1, "set_number": 1, "value": 5},
            "result": {"current_set": 1, "team_1": {"score": 5}, "team_2": {"score": 0}},
        })
        audit.append({
            "ts": 2010.0, "action": "add_point", "params": {"team": 1, "undo": False},
            "result": {"current_set": 1, "team_1": {"score": 6}, "team_2": {"score": 0}},
        })
        flow = set_flows(audit)[1]
        assert flow.rally_winners == [1, 1, None, 1]
        assert flow.best_run(1) == 2

    def test_timeouts_are_placed_and_counted_per_team(self):
        flow = set_flows(_audit(["1122"], timeouts=[(1, 2, 2), (1, 3, 1)]))[1]
        assert flow.timeouts == [(2, 2), (1, 3)]
        assert (flow.timeout_count(1), flow.timeout_count(2)) == (1, 1)


class TestDataAvailability:
    """Sections that need a point-by-point log vanish without one."""

    def test_result_only_match_gets_a_reduced_head_to_head(self):
        data = _result_only([(25, 20), (18, 25), (15, 9)])
        assert not data.has_point_log
        assert render_lead_share(data) == ""
        assert render_momentum_chart(data) == ""
        assert render_set_cards(data) == ""
        assert render_point_types(data) == ""
        table = render_head_to_head(data)
        assert _h2h_row(table, "Sets won") == ("2", "1")
        assert _h2h_row(table, "Total points") == ("58", "54")
        assert _h2h_row(table, "Biggest set margin") == ("6", "7")
        assert "Best run" not in table and "Points on serve" not in table
        assert "no point-by-point log" in table

    def test_point_log_unlocks_the_full_sections(self):
        data = _data(["1112222111", "2222"])
        assert data.has_point_log
        table = render_head_to_head(data)
        assert "Sets won" not in table and "no point-by-point log" not in table
        assert _h2h_row(table, "Total points") == ("6", "8")
        assert _h2h_row(table, "Best run") == ("3", "4")
        assert _h2h_row(table, "Biggest lead") == ("3", "4")
        for render in (render_lead_share, render_momentum_chart, render_set_cards):
            assert render(data) != ""
        # ...but untagged points still get no "how the points were won".
        assert render_point_types(data) == ""


class TestHeadToHead:
    def test_serve_rows_need_a_known_server(self):
        table = render_head_to_head(_data(["1122"], serve=False, initial_serve=None))
        assert "Points on serve" not in table and "Reception efficiency" not in table

    def test_serve_and_reception_rows(self):
        # Team 1 serves first. Rallies: 1 (srv 1), 1 (srv 1), 2 (srv 1), 2 (srv 2), 1 (srv 2).
        table = render_head_to_head(_data(["11221"]))
        assert _h2h_row(table, "Points on serve") == ("2", "1")
        # Team 1 received 2 serves and won 1; team 2 received 3 and won 1.
        assert _h2h_row(table, "Reception efficiency") == ("50%", "33%")

    def test_team_that_never_received_has_no_reception_figure(self):
        # Team 1 serves first and wins every rally: team 1 never receives.
        table = render_head_to_head(_data(["111"]))
        assert _h2h_row(table, "Points on serve") == ("3", "0")
        assert _h2h_row(table, "Reception efficiency") == ("—", "0%")
        row = next(r for r in table.split("<tr>") if ">Reception efficiency<" in r)
        # Nothing to compare against: no emphasis on either side.
        assert " lead" not in row

    def test_timeouts_row_is_neutral_and_only_when_called(self):
        assert "Timeouts" not in render_head_to_head(_data(["1122"]))
        table = render_head_to_head(_data(["1122"], timeouts=[(1, 2, 2)]))
        assert _h2h_row(table, "Timeouts") == ("0", "1")
        row = next(r for r in table.split("<tr>") if ">Timeouts<" in r)
        # More timeouts is not "winning" the row: no emphasis, neutral bars.
        assert " lead" not in row and row.count("neutral") == 2

    def test_leader_of_a_row_is_emphasised(self):
        table = render_head_to_head(_data(["1112"]))
        assert '<td class="h2h-val t1 lead"><span class="num">3</span>' in table
        assert '<td class="h2h-val t2"><span class="num">1</span>' in table

    def test_team_names_are_escaped(self):
        table = render_head_to_head(_data(["1112"], names=("<b>A</b>", "B&C")))
        assert "<b>A</b>" not in table and "&lt;b&gt;A&lt;/b&gt;" in table and "B&amp;C" in table


class TestLeadShare:
    def test_shares_of_rallies_ahead_and_tied(self):
        # After each rally: 1-0 (T1), 1-1 (tie), 1-2 (T2), 1-3 (T2).
        strip = render_lead_share(_data(["1222"]))
        assert "Alpha <b>25%</b>" in strip
        assert "Tied <b>25%</b>" in strip
        assert "Bravo <b>50%</b>" in strip
        assert 'aria-label="Alpha led after 25% of rallies, Bravo after 50%, tied after 25%"' in strip


class TestMomentumChart:
    def test_one_chart_for_the_whole_match(self):
        chart = render_momentum_chart(_data(["1112", "2221", "11"]))
        assert chart.count("<svg") == 1 and 'class="momentum-chart"' in chart
        # A divider between consecutive sets, a label and an end dot per set.
        assert chart.count('class="chart-divider"') == 2
        assert chart.count('class="chart-set"') == 3
        assert "Set 1 · 3–1" in chart and "Set 2 · 1–3" in chart
        assert chart.count('class="chart-end t1"') == 2
        assert chart.count('class="chart-end t2"') == 1

    def test_set_labels_show_the_archived_score_not_the_logs_last_one(self):
        data = _data(["1112"])
        partial = ReportData(
            locale="en", names=data.names, sets_won=(1, 0),
            set_scores=((25, 23),), flows=data.flows, stats=data.stats,
        )
        chart = render_momentum_chart(partial)
        assert "Set 1 · 25–23" in chart and "3–1" not in chart

    def test_timeouts_are_marked_for_the_calling_team(self):
        chart = render_momentum_chart(_data(["1122"], timeouts=[(1, 2, 2)]))
        assert chart.count('class="set-chart-timeout" data-team="2"') == 1
        assert 'class="set-chart-timeout-glyph" data-team="2"' in chart
        assert 'data-team="1"' not in chart
        assert "Timeout" in chart
        assert "Timeout" not in render_momentum_chart(_data(["1122"]))

    def test_colours_come_from_the_stylesheet(self):
        """No literal colour in the fragment: the page's scheme-aware CSS
        variables paint it, so dark mode and print cannot drift apart."""
        chart = render_momentum_chart(_data(["1112", "2221"]))
        assert not re.search(r"#[0-9a-fA-F]{3,6}\b(?!\))", chart.replace("url(#mc-", ""))
        assert "stroke=" not in chart and "fill=" not in chart


class TestSetCards:
    def test_card_per_played_set_with_facts(self):
        cards = render_set_cards(_data(["1112222111", "2222"], timeouts=[(1, 4, 1)]))
        assert cards.count('class="card pad set-card"') == 2
        first, second = cards.split("</article>")[:2]
        assert '<span class="won t1">6</span>' in first and '<span class="t2">4</span>' in first
        assert "<dt>Max lead</dt><dd>Alpha 3</dd>" in first
        assert "<dt>Best run</dt><dd>Bravo 4</dd>" in first
        assert "<dt>Ties</dt><dd>2</dd>" in first
        assert "<dt>Timeouts</dt><dd>1–0</dd>" in first
        assert '<span class="won t2">4</span>' in second
        assert "Timeouts" not in second
        # One mark per rally on the strip.
        assert first.count("<rect") == 10 and second.count("<rect") == 4

    def test_set_without_a_log_keeps_its_score(self):
        data = _data(["1112"])
        patched = ReportData(
            locale="en", names=data.names, sets_won=(1, 1),
            set_scores=((3, 1), (20, 25)), flows=data.flows, stats=data.stats,
        )
        second = render_set_cards(patched).split("</article>")[1]
        assert '<span class="won t2">25</span>' in second
        assert "point-strip" not in second and "set-facts" not in second


class TestPointTypes:
    def _tagged(self, **kw):
        tags = {
            (1, 0): {"point_type": "kill"},
            (1, 1): {"point_type": "ace"},
            (1, 2): {"point_type": "opp_error", "error_type": "serve_error"},
            (1, 4): {"point_type": "block"},
        }
        # Rally winners: 1, 1, 1, 1 (untagged), 2.
        return _data(["11112"], tags=tags, **kw)

    def test_shares_are_of_all_points_won_with_untagged_remainder(self):
        section = render_point_types(self._tagged())
        alpha, bravo = section.split('<div class="pt-team">')[1:]
        assert "Alpha" in alpha and "4 pts" in alpha
        assert 'Kills: <b>1</b> <span class="dim">(25%)</span>' in alpha
        assert 'Aces: <b>1</b> <span class="dim">(25%)</span>' in alpha
        assert 'Opponent errors: <b>1</b> <span class="dim">(25%)</span>' in alpha
        assert 'Untagged: <b>1</b> <span class="dim">(25%)</span>' in alpha
        assert "Blocks" not in alpha
        # The cause of the opponent's error sits with the team that won the point.
        assert '<p class="pt-causes">Serve errors: 1</p>' in alpha
        assert 'Blocks: <b>1</b> <span class="dim">(100%)</span>' in bravo
        assert "pt-causes" not in bravo and "Untagged" not in bravo

    def test_localized(self):
        section = render_point_types(self._tagged(locale="es"))
        assert "Cómo se ganaron los puntos" in section and "Sin etiquetar" in section


class TestHero:
    def _hero(self, data, winner):
        return render_hero(data, logos=("", ""), winner=winner, meta_html="META", foot="a & b")

    def test_winner_emphasis_and_set_chips(self):
        hero = self._hero(_result_only([(25, 20), (18, 25), (15, 9)]), 1)
        assert hero.count('class="winner-badge"') == 1
        assert hero.index('class="hteam t1 won"') < hero.index("winner-badge") < hero.index('class="hteam t2"')
        assert '<span class="won">2</span><span class="dash">–</span><span class="">1</span>' in hero
        assert hero.count("<li") == 3
        assert '<li class="w2"><span class="lbl">Set 2</span>' in hero
        assert '<span class="">18</span>–<span class="set-won">25</span>' in hero
        assert "a &amp; b" in hero and "META" in hero

    def test_no_winner_no_badge(self):
        hero = self._hero(_result_only([(3, 2)]), None)
        assert "winner-badge" not in hero and " won" not in hero

    def test_initials_stand_in_for_a_missing_logo(self):
        data = _data(["1112"], names=("Thunder Wolves", "<i>x</i>"))
        hero = render_hero(data, logos=("", '<img class="logo" src="/l.png">'), winner=None,
                           meta_html="", foot="")
        assert '<div class="mark t1">TW</div>' in hero
        assert '<div class="mark t2"><img class="logo" src="/l.png"></div>' in hero
        assert "<i>x</i>" not in hero


class TestMoreMatches:
    def test_links_with_phase_and_escaping(self):
        html = render_more_matches("More <matches>", [
            ("/match/m1/report?t=tok&lang=en", "A 2–0 B", "Semi & final"),
            ("/match/m2/report?t=tok&lang=en", "C 1–2 D", None),
        ])
        assert "More &lt;matches&gt;" in html
        assert 'href="/match/m1/report?t=tok&amp;lang=en"' in html
        assert '<span class="ph">Semi &amp; final</span>' in html
        assert html.count('class="ph"') == 1

    def test_nothing_without_links(self):
        assert render_more_matches("x", []) == ""
