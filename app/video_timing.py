"""Links that open a match's video at one moment.

A platform is nothing more here than how it writes a time in a link: the name
of the parameter, the format of the time and whether it goes after ``?`` or
``#``. The presets that fill those in live in the UI
(``frontend/src/utils/videoTiming.ts``, which builds the same links for the
preview); the server never looks at where a video is.
"""

from __future__ import annotations

from typing import Literal
from urllib.parse import unquote_plus

from pydantic import BaseModel, Field, ValidationError


class VideoTimeFormat(BaseModel):
    """How a video site writes a time in its links."""

    param: str = Field(pattern=r"^[A-Za-z0-9_.-]{1,32}$")
    # 3044 / 3044s / 50m44s / 00:50:44
    format: Literal["seconds", "seconds_unit", "units", "clock"]
    position: Literal["query", "fragment"]


class VideoTiming(VideoTimeFormat):
    """A :class:`VideoTimeFormat` plus where the match is in the video."""

    # The video's second at which the match starts. Negative when the
    # recording began after the match did.
    offset: int = Field(ge=-86_400, le=864_000)


def stored_video_timing(value: object) -> VideoTiming | None:
    """Timing read back from storage, ``None`` when missing or not valid."""
    try:
        return VideoTiming.model_validate(value)
    except ValidationError:
        return None


def format_time(seconds: int, fmt: str) -> str:
    if fmt == "seconds":
        return str(seconds)
    if fmt == "seconds_unit":
        return f"{seconds}s"
    minutes, s = divmod(seconds, 60)
    h, m = divmod(minutes, 60)
    if fmt == "clock":
        return f"{h:02d}:{m:02d}:{s:02d}"
    return (f"{h}h" if h else "") + (f"{m}m" if h or m else "") + f"{s}s"


def link_at(url: str, timing: VideoTiming, match_seconds: float) -> tuple[str, int] | None:
    """``(link, video second)`` for a moment *match_seconds* into the match.

    ``None`` for a moment before the recording. A time the link already
    carries under the same parameter is replaced.
    """
    second = timing.offset + int(match_seconds)
    if second < 0:
        return None
    base, hash_mark, fragment = url.partition("#")
    path, _, query = base.partition("?")

    def with_time(params: str) -> str:
        kept = [
            part for part in params.split("&")
            if part and unquote_plus(part.partition("=")[0]) != timing.param
        ]
        return "&".join([*kept, f"{timing.param}={format_time(second, timing.format)}"])

    if timing.position == "fragment":
        return f"{base}#{with_time(fragment)}", second
    return f"{path}?{with_time(query)}{hash_mark}{fragment}", second
