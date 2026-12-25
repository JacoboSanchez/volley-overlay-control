"""Links that open a match's video at one moment.

A platform is nothing more here than how it writes a time in a link: the name
of the parameter, the format of the time and whether it goes after ``?`` or
``#``. The presets that fill those in live in the UI
(``frontend/src/utils/videoTiming.ts``, which builds the same links for the
preview); the server never looks at where a video is. The same goes for the
player inside the report: an address to embed, and how it takes a time.
"""

from __future__ import annotations

from typing import Literal
from urllib.parse import unquote_plus

from pydantic import BaseModel, Field, ValidationError, field_validator

from app.env_vars_manager import EnvVarsManager, is_truthy
from app.video_url import normalize_player_url

PlayerDefault = Literal["on", "off", "disabled"]


def video_player_default() -> PlayerDefault:
    """``MATCH_VIDEO_PLAYER``: whether the player starts on or off for a match
    whose owner has not chosen, or is not available at all."""
    value = EnvVarsManager.get_enum_env(
        "MATCH_VIDEO_PLAYER", "true",
        ("true", "1", "yes", "on", "t", "y", "false", "0", "no", "off", "f", "n", "disabled"),
    )
    if value == "disabled":
        return "disabled"
    return "on" if is_truthy(value) else "off"


class VideoTimeFormat(BaseModel):
    """How a video site writes a time in its links."""

    param: str = Field(pattern=r"^[A-Za-z0-9_.-]{1,32}$")
    # 3044 / 3044s / 50m44s / 00:50:44
    format: Literal["seconds", "seconds_unit", "units", "clock"]
    position: Literal["query", "fragment"]


class VideoPlayer(VideoTimeFormat):
    """A player to show inside the report, and how its address takes a time."""

    # ``frame`` embeds a page of the video site; ``video`` plays a file.
    kind: Literal["frame", "video"]
    url: str

    @field_validator("url")
    @classmethod
    def validate_url(cls, v: str) -> str:
        return normalize_player_url(v)


class VideoTiming(VideoTimeFormat):
    """A :class:`VideoTimeFormat` plus where the match is in the video."""

    # The video's second at which the match starts. Negative when the
    # recording began after the match did.
    offset: int = Field(ge=-86_400, le=864_000)
    # ``None`` is the owner's choice to have no player. Left out (see
    # ``model_fields_set``) means that nobody has chosen yet.
    player: VideoPlayer | None = None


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

    ``None`` for a moment before the recording.
    """
    second = timing.offset + int(match_seconds)
    return None if second < 0 else (link_to(url, timing, second), second)


def link_to(url: str, how: VideoTimeFormat, second: int) -> str:
    """*url* at *second* of the video. A time it already carries under the
    same parameter is replaced."""
    base, hash_mark, fragment = url.partition("#")
    path, _, query = base.partition("?")

    def with_time(params: str) -> str:
        kept = [
            part for part in params.split("&")
            if part and unquote_plus(part.partition("=")[0]) != how.param
        ]
        return "&".join([*kept, f"{how.param}={format_time(second, how.format)}"])

    if how.position == "fragment":
        return f"{base}#{with_time(fragment)}"
    return f"{path}?{with_time(query)}{hash_mark}{fragment}"
