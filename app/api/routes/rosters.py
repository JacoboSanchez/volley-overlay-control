"""Player rosters API — the caller's private player lists per team.

- ``GET  /api/v1/my/rosters``       list them, with their players
- ``POST /api/v1/my/rosters``       create one for a visible team
- ``PATCH /api/v1/my/rosters/{id}`` edit it (``players`` replaces the list)
- ``DELETE /api/v1/my/rosters/{id}``
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, Response
from sqlalchemy.orm import Session

from app import rosters_service
from app.api.pagination import PAGINATED_RESPONSES, Page, PageDep, with_total
from app.api.schemas import RosterCreateRequest, RosterOut, RosterUpdateRequest, RowId
from app.auth.dependencies import require_user
from app.db.engine import get_db
from app.db.models.user import User

router = APIRouter()


@router.get("/my/rosters", response_model=list[RosterOut], responses=PAGINATED_RESPONSES)
def list_my_rosters(
    response: Response,
    user: User = Depends(require_user),
    db: Session = Depends(get_db, scope="function"),
    page: Page = PageDep,
) -> list[RosterOut]:
    with_total(response, rosters_service.count_rosters(db, user.id))
    rows = rosters_service.list_rosters(db, user.id, limit=page.limit, offset=page.offset)
    return [RosterOut.of(r) for r in rows]


@router.post("/my/rosters", response_model=RosterOut, status_code=201)
def create_my_roster(
    body: RosterCreateRequest,
    user: User = Depends(require_user),
    db: Session = Depends(get_db, scope="function"),
) -> RosterOut:
    """Create a roster for a global team or one of the caller's custom teams."""
    return RosterOut.of(rosters_service.create_roster(
        db,
        user.id,
        body.team_id,
        category=body.category,
        enabled=body.enabled,
        players=body.players,
    ))


@router.patch("/my/rosters/{roster_id}", response_model=RosterOut)
def update_my_roster(
    roster_id: RowId,
    body: RosterUpdateRequest,
    user: User = Depends(require_user),
    db: Session = Depends(get_db, scope="function"),
) -> RosterOut:
    return RosterOut.of(rosters_service.update_roster(
        db,
        user.id,
        roster_id,
        team_id=body.team_id,
        category=body.category,
        enabled=body.enabled,
        players=body.players,
    ))


@router.delete("/my/rosters/{roster_id}")
def delete_my_roster(
    roster_id: RowId,
    user: User = Depends(require_user),
    db: Session = Depends(get_db, scope="function"),
) -> dict[str, bool]:
    rosters_service.delete_roster(db, user.id, roster_id)
    return {"ok": True}
