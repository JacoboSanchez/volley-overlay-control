"""Where each event of a match begins, to open the video there."""

from __future__ import annotations

from itertools import pairwise
from typing import Any

from app.match_report.stats import (
    _collapse_undos,
    _effective_started_at,
    _result_set,
    _running_score_pair,
    _trim_pregame,
)
from app.video_timing import VideoTiming, link_at

# What ends a rally or a pause. A change of serve or a corrected score can be
# entered in the middle of a rally, so neither says where the next one begins.
_MARKERS = ("add_point", "add_timeout", "add_set")
# The events that get a link.
_LINKED = ("add_point", "add_timeout")

# Without the Start button the match starts with its first point, which is
# when that rally ends: open the video this much earlier instead.
UNSEEN_RALLY_SECONDS = 10

# The break between sets is not worth watching: the first event of a set opens
# this long before it was logged.
SET_START_SECONDS = 20


def _seconds(record: dict, base_ts: float) -> float | None:
    ts = record.get("ts")
    return max(0.0, float(ts) - base_ts) if isinstance(ts, (int, float)) else None


def event_starts(audit: list[dict], base_ts: float | None) -> list[float | None]:
    """For each record, the second of the match at which it begins.

    An event is logged when it ends, so it begins where the previous one
    ended, and the first one at the start of the match. After the end of a
    set it begins ``SET_START_SECONDS`` before it was logged. ``None`` for a
    record that gets no link.
    """
    if base_ts is None:
        return [None] * len(audit)
    starts: list[float | None] = []
    previous: float | None = None
    last: dict = {}
    for record in audit:
        action = record.get("action")
        end = _seconds(record, base_ts)
        if previous is None:
            begin = -float(UNSEEN_RALLY_SECONDS) if end is not None and end < 1 else 0.0
        else:
            begin = previous
            set_ended = last["action"] == "add_set" or _result_set(last) != _result_set(record)
            if set_ended and end is not None:
                begin = max(begin, end - SET_START_SECONDS)
        starts.append(begin if action in _LINKED else None)
        if action in _MARKERS and end is not None:
            previous, last = end, record
    return starts


def event_links(
    audit: list[dict], base_ts: float | None, video: tuple[str, VideoTiming] | None,
) -> dict[int, tuple[str, int]]:
    """``(link, video second)`` by the ``id()`` of each record that has one."""
    if video is None:
        return {}
    links: dict[int, tuple[str, int]] = {}
    for record, begin in zip(audit, event_starts(audit, base_ts), strict=True):
        if begin is None:
            continue
        link = link_at(*video, begin)
        if link is None and link_at(*video, _seconds(record, base_ts or 0.0) or 0.0):
            # The recording begins in the middle of this one.
            link = link_at(*video, -video[1].offset)
        if link is not None:
            links[id(record)] = link
    return links


def video_moments(payload: dict) -> dict[str, Any]:
    """The moments that can line a match up with its video, and one to check.

    ``at`` is in whole seconds from the start of the match. Every moment is
    something to be seen in the video: a point is seen when it ends.
    """
    audit = _collapse_undos(_trim_pregame(payload.get("audit_log") or []))
    base_ts = _effective_started_at(payload, audit)
    points: list[tuple[int, dict, float | None]] = []
    if base_ts is not None:
        for record, begin in zip(audit, event_starts(audit, base_ts), strict=True):
            end = _seconds(record, base_ts)
            if record.get("action") == "add_point" and end is not None:
                points.append((int(end), record, begin))
    if not points:
        return {"moments": [], "check": None}

    def moment(kind: str, at: int, record: dict | None = None) -> dict[str, Any]:
        return {
            "kind": kind, "at": at,
            "set": _result_set(record) if record else None,
            "score": _running_score_pair(record) if record else None,
        }

    first_at, first, _ = points[0]
    moments = [moment("point", first_at, first)]
    if first_at >= 1:
        moments.insert(0, moment("start", 0))
    set_one = [p for p in points if _result_set(p[1]) == 1]
    if set_one and len(set_one) < len(points):
        moments.append(moment("set_end", set_one[-1][0], set_one[-1][1]))
    # Late in the match, where a wrong offset or a cut video would show, and
    # not the first point of a set, which does not open at the end of another.
    inside = [
        point for before, point in pairwise(points)
        if _result_set(before[1]) == _result_set(point[1])
    ] or points
    _, late, begin = inside[len(inside) * 3 // 4]
    return {"moments": moments, "check": moment("point", int(begin or 0), late)}
