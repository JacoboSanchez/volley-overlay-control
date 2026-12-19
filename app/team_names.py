"""How a match's team names are resolved from its captured customization.

A leaf module (no app imports) so the report renderer, the archive and the
``match_reports`` model can all share one resolution: the printed report, the
report list and the team filter must agree on who played.
"""

from __future__ import annotations

import unicodedata
from collections.abc import Mapping
from typing import Any

# Longest team search term the filters accept.
MAX_TEAM_FILTER = 200


def team_name_keys(team: int) -> tuple[str, ...]:
    """Customization keys that can hold team *team*'s name, most canonical first.

    ``Team {n} Name`` is the canonical key the React control UI writes;
    ``Team {n} Text Name`` is the legacy alias the rest of the codebase still
    honours via ``Customization.A_TEAM`` / ``B_TEAM`` (the overlays.uno cloud
    customization is also known to round-trip it). Snake-case and ``name{n}``
    cover older / external archives.
    """
    return (
        f"Team {team} Name",
        f"Team {team} Text Name",
        f"team_{team}_name",
        f"name{team}",
    )


def team_placeholder(team: int) -> str:
    """What an unnamed team is called until a UI localizes it."""
    return f"Team {team}"


def raw_team_name(customization: Mapping[str, Any] | None, team: int) -> str | None:
    """The first non-blank string under :func:`team_name_keys`, stripped."""
    for key in team_name_keys(team):
        value = (customization or {}).get(key)
        if isinstance(value, str) and value.strip():
            return value.strip()
    return None


def stored_team_name(customization: Mapping[str, Any] | None, team: int) -> str | None:
    """Team *team*'s name as lists show it: ``None`` when it has none, which
    includes a side still carrying its own ``Team N`` placeholder."""
    name = raw_team_name(customization, team)
    return None if name == team_placeholder(team) else name


def team_search_key(name: str | None) -> str | None:
    """*name* folded for searching: compatibility-normalized and case-folded,
    so ``JOSÉ`` typed with a combining accent finds a precomposed ``José``."""
    if not name:
        return None
    return unicodedata.normalize("NFKC", name).casefold() or None
