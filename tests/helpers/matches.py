"""Archive a finished match for a test, through the real writer."""
from __future__ import annotations

from app.api import match_archive
from app.db.engine import session_scope
from app.db.models.report import MatchReport
from app.overlay_key import make_skey


def archive_match(
    user_id: int,
    oid: str = "court1",
    *,
    sets: tuple[int, int] = (3, 1),
    names: tuple[str, str] = ("Wolves", "Hawks"),
    customization: dict | None = None,
    mode: str | None = None,
    ended: float | None = None,
    **archive_kwargs,
) -> str:
    """Archive one match of *user_id*'s on overlay *oid*; returns its id.

    *customization* replaces the default one built from *names*; *mode*
    lands in ``final_state.config.mode``; *ended* overrides the end time.
    Anything else goes to :func:`match_archive.archive_match` as is.
    """
    if customization is None:
        customization = {"Team 1 Name": names[0], "Team 2 Name": names[1]}
    final_state: dict = {"team_1": {"sets": sets[0]}, "team_2": {"sets": sets[1]}}
    if mode:
        final_state["config"] = {"mode": mode}
    archive_kwargs.setdefault("winning_team", 1 if sets[0] >= sets[1] else 2)
    match_id = match_archive.archive_match(
        oid=make_skey(user_id, oid),
        final_state=final_state,
        customization=customization,
        **archive_kwargs,
    )
    assert match_id is not None
    if ended is not None:
        with session_scope() as db:
            db.query(MatchReport).filter_by(match_id=match_id).one().ended_at = ended
    return match_id
