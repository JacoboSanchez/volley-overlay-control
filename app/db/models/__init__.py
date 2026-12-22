"""ORM models — imported here so ``Base.metadata`` is fully populated.

Alembic's ``env.py`` and the test ``create_all`` both rely on importing
this package to discover every table.
"""

from __future__ import annotations

from app.db.models.icon import Icon
from app.db.models.overlay import UserOverlay
from app.db.models.preset import Preset
from app.db.models.report import MatchReport
from app.db.models.roster import PlayerRoster, RosterPlayer
from app.db.models.setting import Setting
from app.db.models.team import Team, TeamGroup, TeamGroupMember, UserGroupTeam
from app.db.models.tournament import (
    Tournament,
    TournamentAutoAdd,
    TournamentMatch,
    TournamentPhase,
)
from app.db.models.user import AuthSession, User

__all__ = [
    "AuthSession",
    "Icon",
    "MatchReport",
    "PlayerRoster",
    "Preset",
    "RosterPlayer",
    "Setting",
    "Team",
    "TeamGroup",
    "TeamGroupMember",
    "Tournament",
    "TournamentAutoAdd",
    "TournamentMatch",
    "TournamentPhase",
    "User",
    "UserGroupTeam",
    "UserOverlay",
]
