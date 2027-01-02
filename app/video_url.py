"""The public link to a match's video: what is accepted, and nothing more.

Any ``http``/``https`` address will do. The app deliberately knows nothing
about streaming platforms, so a link is only checked for being a real web
address, never for where it points.
"""

from __future__ import annotations

import re
from urllib.parse import urlsplit

MAX_VIDEO_URL_LENGTH = 2048

# Whitespace, control characters and backslashes are never part of a pasted
# link, and browsers "repair" them in ways that change where it leads. A lone
# surrogate (valid in JSON) cannot be encoded, so it could not even be stored.
_FORBIDDEN_RE = re.compile(r"[\s\x00-\x1f\x7f\\\ud800-\udfff]")
_FORBIDDEN_HOST_RE = re.compile(r"[<>\"^`{|}]")


def normalize_video_url(value: str | None) -> str | None:
    """Return the link to store, ``None`` for an empty one.

    Raises ``ValueError`` for anything that is not an http/https address.
    """
    url = (value or "").strip()
    if not url:
        return None
    if len(url) > MAX_VIDEO_URL_LENGTH:
        raise ValueError(f"The video link is longer than {MAX_VIDEO_URL_LENGTH} characters.")
    try:
        parts = urlsplit(url)
        host = parts.hostname
        _ = parts.port  # Raises for an impossible port.
        valid = (
            parts.scheme in ("http", "https")
            and bool(host) and _FORBIDDEN_HOST_RE.search(host or "") is None
        )
    except ValueError:
        valid = False
    if not valid or _FORBIDDEN_RE.search(url):
        raise ValueError("The video link must be a web address starting with http:// or https://.")
    return url


def normalize_player_url(value: str) -> str:
    """The address of an embedded player, which goes in a page of ours.

    Only ``https``: browsers load nothing else in a page served that way. And
    no user name, which has no place in it.
    """
    url = normalize_video_url(value)
    if url is None or urlsplit(url).scheme != "https" or urlsplit(url).username is not None:
        raise ValueError("The player address must start with https://.")
    return url


def stored_video_url(value: object) -> str | None:
    """A link read back from storage, ``None`` when it is missing or unsafe."""
    if not isinstance(value, str):
        return None
    try:
        return normalize_video_url(value)
    except ValueError:
        return None
