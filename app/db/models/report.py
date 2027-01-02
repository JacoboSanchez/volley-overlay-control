"""DB-backed match reports (replaces ``data/matches/*.json`` + ``index.jsonl``).

Mirrors the ``archive_match`` payload shape, plus ``user_id`` for ownership
and account-screen listing. ``match_id`` keeps the historical
``match_<20hex>_<UTC>`` format so ``/match/{id}/report`` parsing and the
HMAC report-signing keep working. Per-set summary numbers are computed from
``final_state`` on read rather than stored (they were the ``index.jsonl``
columns).
"""

from __future__ import annotations

from typing import Any

from sqlalchemy import Float, ForeignKey, Index, Integer, String, Text, event
from sqlalchemy.orm import Mapped, mapped_column
from sqlalchemy.types import JSON

from app.db.base import Base, TimestampMixin
from app.team_names import stored_team_name, team_search_key


class MatchReport(Base, TimestampMixin):
    __tablename__ = "match_reports"
    __table_args__ = (
        Index("ix_match_reports_user_oid_ended", "user_id", "oid", "ended_at"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    match_id: Mapped[str] = mapped_column(String(80), unique=True, nullable=False)
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=False,
    )
    oid: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    started_at: Mapped[float | None] = mapped_column(Float)
    ended_at: Mapped[float | None] = mapped_column(Float)
    duration_s: Mapped[float | None] = mapped_column(Float)
    # Seconds the owner moved the match in time. ``started_at`` and
    # ``ended_at`` include it; ``audit_log`` keeps the times of the board, and
    # is moved when it is read. Whole seconds, to leave no rounding behind.
    date_shift: Mapped[int] = mapped_column(Integer, default=0, server_default="0", nullable=False)
    winning_team: Mapped[int | None] = mapped_column(Integer)
    final_state: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    customization: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    audit_log: Mapped[list[Any]] = mapped_column(JSON, default=list, nullable=False)
    points_limit: Mapped[int | None] = mapped_column(Integer)
    points_limit_last_set: Mapped[int | None] = mapped_column(Integer)
    sets_limit: Mapped[int | None] = mapped_column(Integer)
    # Public link to the match video, see :mod:`app.video_url`.
    video_url: Mapped[str | None] = mapped_column(Text)
    # How to open that video at a moment of the match (a
    # :class:`app.video_timing.VideoTiming`), ``None`` for only the plain link.
    video_timing: Mapped[dict[str, Any] | None] = mapped_column(JSON(none_as_null=True))
    # Team names, copied out of ``customization`` when the row is written (see
    # the listener below) so the team filter and the name suggestions are plain
    # column reads. ``*_name`` is what lists show (``None`` = unnamed);
    # ``*_key`` is the same name folded for searching.
    team_1_name: Mapped[str | None] = mapped_column(Text)
    team_2_name: Mapped[str | None] = mapped_column(Text)
    team_1_key: Mapped[str | None] = mapped_column(Text)
    team_2_key: Mapped[str | None] = mapped_column(Text)


@event.listens_for(MatchReport, "before_insert")
@event.listens_for(MatchReport, "before_update")
def _sync_team_names(_mapper: Any, _connection: Any, report: MatchReport) -> None:
    """Keep the name columns in step with ``customization`` on every write."""
    for team in (1, 2):
        name = stored_team_name(report.customization, team)
        setattr(report, f"team_{team}_name", name)
        setattr(report, f"team_{team}_key", team_search_key(name))
