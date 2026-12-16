"""/tournaments — the caller's shareable collections of match reports.

A tournament groups archived matches from any of the caller's overlays under
one name and one permanent share link (``/tournament/{share_token}``). Every
route is owner-only and scoped to the authenticated user; the public page
lives in :mod:`app.match_report.tournament`.
"""

from typing import Annotated, Any

from fastapi import APIRouter, Depends, Path, Request
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app import tournaments_service
from app.api.overlay_links_service import public_base_url
from app.auth.dependencies import require_user
from app.db.engine import get_db
from app.db.models.tournament import Tournament, TournamentPhase
from app.db.models.user import User
from app.overlay_key import is_valid_skey, split_skey

router = APIRouter()

# Ids are 32-bit integer primary keys. Bounding them at the boundary turns an
# out-of-range value into a 422 instead of a database overflow error (500).
_MAX_ID = 2**31 - 1
TournamentId = Annotated[int, Path(ge=1, le=_MAX_ID)]

class PhaseOut(BaseModel):
    id: int
    name: str
    is_group: bool = Field(
        False, description="Group stage: the public page shows its standings",
    )
    decides_winner: bool = Field(
        False, description="This phase decides the tournament winner (at most one)",
    )


class PhaseIn(BaseModel):
    id: int | None = Field(
        None, ge=1, le=_MAX_ID, description="Existing phase to keep; omit to create one",
    )
    name: str = Field(..., min_length=1, max_length=tournaments_service.PHASE_NAME_MAX_LENGTH)
    is_group: bool | None = Field(
        None, description="Omit to keep an existing phase's value (false for a new one)",
    )
    decides_winner: bool | None = Field(
        None, description="Omit to keep an existing phase's value; only one phase may set it",
    )


class TournamentOut(BaseModel):
    id: int
    name: str
    share_token: str
    share_url: str = Field(..., description="Public page; permanent until regenerated")
    match_count: int
    auto_add_oids: list[str] = Field(
        ..., description="Overlays whose finished matches join automatically",
    )
    phases: list[PhaseOut] = Field(
        ..., description="Ordered phases (e.g. Semi-final, Final) matches can be filed under",
    )
    auto_add_phase_id: int | None = Field(
        None, description="Phase automatically added matches are filed under, if any",
    )
    created_at: float | None = None


class TournamentDetailOut(TournamentOut):
    matches: list[dict[str, Any]] = Field(
        ..., description="Member match summaries (each with its ``phase_id``), newest first",
    )


class CreateTournamentRequest(BaseModel):
    name: str = Field(..., min_length=1, max_length=tournaments_service.NAME_MAX_LENGTH)
    match_ids: list[str] = Field(default_factory=list, max_length=100)
    auto_add_oids: list[str] = Field(default_factory=list, max_length=50)
    phases: list[PhaseIn] = Field(
        default_factory=list,
        max_length=tournaments_service.MAX_PHASES_PER_TOURNAMENT,
        description="Phases to start with, in order (their ``id`` must be omitted)",
    )
    auto_add_phase_index: int | None = Field(
        None, ge=0, lt=tournaments_service.MAX_PHASES_PER_TOURNAMENT,
        description=(
            "Index into ``phases`` of the one automatically added matches "
            "are filed under"
        ),
    )


class UpdateTournamentRequest(BaseModel):
    name: str | None = Field(
        None, min_length=1, max_length=tournaments_service.NAME_MAX_LENGTH,
    )
    auto_add_oids: list[str] | None = Field(None, max_length=50)
    phases: list[PhaseIn] | None = Field(
        None,
        max_length=tournaments_service.MAX_PHASES_PER_TOURNAMENT,
        description="The complete ordered phase list; phases left out are deleted",
    )
    auto_add_phase_id: int | None = Field(
        None, ge=1, le=_MAX_ID,
        description=(
            "Phase automatically added matches are filed under; send null to "
            "clear it, omit to leave it unchanged"
        ),
    )


class TournamentMatchesRequest(BaseModel):
    match_ids: list[str] = Field(min_length=1, max_length=100)


class AddTournamentMatchesRequest(TournamentMatchesRequest):
    phase_id: int | None = Field(
        None, ge=1, le=_MAX_ID,
        description="File the matches this request adds under this phase",
    )


class TournamentMatchPhaseRequest(BaseModel):
    match_ids: list[str] = Field(min_length=1, max_length=100)
    phase_id: int | None = Field(
        ..., ge=1, le=_MAX_ID, description="Target phase, or null for no phase",
    )


class TournamentMatchesResponse(BaseModel):
    requested: int
    changed: int
    match_count: int


def _out(
    request: Request,
    row: Tournament,
    *,
    match_count: int,
    auto_add_oids: list[str],
    phases: list[TournamentPhase],
) -> dict[str, Any]:
    return {
        "id": row.id,
        "name": row.name,
        "share_token": row.share_token,
        "share_url": f"{public_base_url(request)}/tournament/{row.share_token}",
        "match_count": match_count,
        "auto_add_oids": auto_add_oids,
        "phases": [
            {
                "id": p.id, "name": p.name,
                "is_group": p.is_group, "decides_winner": p.decides_winner,
            }
            for p in phases
        ],
        "auto_add_phase_id": tournaments_service.auto_add_phase_id(phases),
        "created_at": row.created_at.timestamp() if row.created_at else None,
    }


def _specs(phases: list[PhaseIn]) -> list[tournaments_service.PhaseSpec]:
    return [
        tournaments_service.PhaseSpec(
            id=p.id, name=p.name, is_group=p.is_group, decides_winner=p.decides_winner,
        )
        for p in phases
    ]


def _one(request: Request, db: Session, row: Tournament) -> dict[str, Any]:
    return _out(
        request, row,
        match_count=tournaments_service.match_count(db, row.id),
        auto_add_oids=tournaments_service.auto_add_oids(db, row.id),
        phases=tournaments_service.list_phases(db, row.id),
    )


def _present(summary: dict[str, Any]) -> dict[str, Any]:
    """Map the storage-key ``oid`` back to the human overlay id."""
    out = dict(summary)
    skey = out.get("oid")
    if isinstance(skey, str) and is_valid_skey(skey):
        out["oid"] = split_skey(skey)[1]
    return out


def _detail(request: Request, db: Session, row: Tournament) -> dict[str, Any]:
    out = _one(request, db, row)
    out["matches"] = [
        _present(s) for s in tournaments_service.list_match_summaries(db, row.id)
    ]
    return out


@router.get(
    "/tournaments",
    response_model=list[TournamentOut],
    summary="List the caller's tournaments",
)
def list_tournaments(
    request: Request,
    user: User = Depends(require_user),
    db: Session = Depends(get_db, scope="function"),
) -> list[dict[str, Any]]:
    rows = tournaments_service.list_tournaments(db, user.id)
    ids = [r.id for r in rows]
    counts = tournaments_service.match_counts(db, ids)
    auto = tournaments_service.auto_add_oids_by_tournament(db, ids)
    phases = tournaments_service.phases_by_tournament(db, ids)
    return [
        _out(
            request, r,
            match_count=counts.get(r.id, 0),
            auto_add_oids=auto.get(r.id, []),
            phases=phases.get(r.id, []),
        )
        for r in rows
    ]


@router.post(
    "/tournaments",
    response_model=TournamentDetailOut,
    status_code=201,
    summary="Create a tournament (optionally with matches)",
)
def create_tournament(
    body: CreateTournamentRequest,
    request: Request,
    user: User = Depends(require_user),
    db: Session = Depends(get_db, scope="function"),
) -> dict[str, Any]:
    row = tournaments_service.create_tournament(db, user.id, body.name)
    if body.phases:
        tournaments_service.set_phases(db, user.id, row.id, _specs(body.phases))
    if body.auto_add_phase_index is not None:
        created_phases = tournaments_service.list_phases(db, row.id)
        if body.auto_add_phase_index >= len(created_phases):
            raise tournaments_service.TournamentError("Unknown phase.")
        tournaments_service.set_auto_add_phase(
            db, user.id, row.id, created_phases[body.auto_add_phase_index].id,
        )
    if body.auto_add_oids:
        tournaments_service.set_auto_add_oids(db, user.id, row.id, body.auto_add_oids)
    if body.match_ids:
        tournaments_service.add_matches(db, user.id, row.id, body.match_ids)
    return _detail(request, db, row)


@router.get(
    "/tournaments/{tournament_id}",
    response_model=TournamentDetailOut,
    summary="One tournament with its matches",
)
def get_tournament(
    tournament_id: TournamentId,
    request: Request,
    user: User = Depends(require_user),
    db: Session = Depends(get_db, scope="function"),
) -> dict[str, Any]:
    row = tournaments_service.get_tournament(db, user.id, tournament_id)
    return _detail(request, db, row)


@router.patch(
    "/tournaments/{tournament_id}",
    response_model=TournamentOut,
    summary="Rename a tournament, or replace its auto-add overlays, phases or auto-add phase",
)
def update_tournament(
    tournament_id: TournamentId,
    body: UpdateTournamentRequest,
    request: Request,
    user: User = Depends(require_user),
    db: Session = Depends(get_db, scope="function"),
) -> dict[str, Any]:
    row = tournaments_service.get_tournament(db, user.id, tournament_id)
    if body.name is not None:
        row = tournaments_service.rename_tournament(db, user.id, tournament_id, body.name)
    if body.auto_add_oids is not None:
        row = tournaments_service.set_auto_add_oids(
            db, user.id, tournament_id, body.auto_add_oids,
        )
    if body.phases is not None:
        row = tournaments_service.set_phases(
            db, user.id, tournament_id, _specs(body.phases),
        )
    # After the phases, so one request can add a phase list and point at it.
    # ``null`` is a value here (clear it), so only an explicit field counts.
    if "auto_add_phase_id" in body.model_fields_set:
        row = tournaments_service.set_auto_add_phase(
            db, user.id, tournament_id, body.auto_add_phase_id,
        )
    return _one(request, db, row)


@router.delete(
    "/tournaments/{tournament_id}",
    status_code=204,
    summary="Delete a tournament (its matches are kept)",
)
def delete_tournament(
    tournament_id: TournamentId,
    user: User = Depends(require_user),
    db: Session = Depends(get_db, scope="function"),
) -> None:
    tournaments_service.delete_tournament(db, user.id, tournament_id)


@router.post(
    "/tournaments/{tournament_id}/matches",
    response_model=TournamentMatchesResponse,
    summary="Add the caller's matches to a tournament",
)
def add_tournament_matches(
    tournament_id: TournamentId,
    body: AddTournamentMatchesRequest,
    user: User = Depends(require_user),
    db: Session = Depends(get_db, scope="function"),
) -> TournamentMatchesResponse:
    changed = tournaments_service.add_matches(
        db, user.id, tournament_id, body.match_ids, body.phase_id,
    )
    return TournamentMatchesResponse(
        requested=len(body.match_ids),
        changed=changed,
        match_count=tournaments_service.match_count(db, tournament_id),
    )


@router.post(
    "/tournaments/{tournament_id}/matches/remove",
    response_model=TournamentMatchesResponse,
    summary="Remove matches from a tournament (the reports are kept)",
)
def remove_tournament_matches(
    tournament_id: TournamentId,
    body: TournamentMatchesRequest,
    user: User = Depends(require_user),
    db: Session = Depends(get_db, scope="function"),
) -> TournamentMatchesResponse:
    changed = tournaments_service.remove_matches(
        db, user.id, tournament_id, body.match_ids,
    )
    return TournamentMatchesResponse(
        requested=len(body.match_ids),
        changed=changed,
        match_count=tournaments_service.match_count(db, tournament_id),
    )


@router.post(
    "/tournaments/{tournament_id}/matches/phase",
    response_model=TournamentMatchesResponse,
    summary="File member matches under a phase (or clear it)",
)
def set_tournament_match_phase(
    tournament_id: TournamentId,
    body: TournamentMatchPhaseRequest,
    user: User = Depends(require_user),
    db: Session = Depends(get_db, scope="function"),
) -> TournamentMatchesResponse:
    changed = tournaments_service.set_match_phase(
        db, user.id, tournament_id, body.match_ids, body.phase_id,
    )
    return TournamentMatchesResponse(
        requested=len(body.match_ids),
        changed=changed,
        match_count=tournaments_service.match_count(db, tournament_id),
    )


@router.post(
    "/tournaments/{tournament_id}/regenerate-token",
    response_model=TournamentOut,
    summary="Mint a new share link, revoking the old one",
)
def regenerate_tournament_token(
    tournament_id: TournamentId,
    request: Request,
    user: User = Depends(require_user),
    db: Session = Depends(get_db, scope="function"),
) -> dict[str, Any]:
    row = tournaments_service.regenerate_share_token(db, user.id, tournament_id)
    return _one(request, db, row)
