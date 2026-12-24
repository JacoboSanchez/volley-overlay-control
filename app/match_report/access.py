"""Access control for the packaged match-report route ``/match/{id}/report``.

A report can be read four ways:

1. ``MATCH_REPORT_PUBLIC=true`` — open access (anyone with the
   non-guessable ``match_id`` can view it).
2. a valid HMAC capability URL (``?exp=…&sig=…``), minted by the report's
   owner via ``POST /api/v1/matches/{id}/sign-url`` and signed with
   ``MATCH_REPORT_SIGNING_SECRET``.
3. a tournament share token (``?t=…``) whose tournament contains this
   match — the owner grouped it into a tournament and shared that link.
4. the report's **owner**, authenticated by their session cookie.
"""

from __future__ import annotations

from typing import Any

from fastapi import HTTPException, Request

from app.env_vars_manager import EnvVarsManager
from app.overlay_key import is_valid_skey, split_skey

_WWW_AUTH = {"WWW-Authenticate": "Cookie"}


def _public_mode_enabled() -> bool:
    return EnvVarsManager.get_bool_env("MATCH_REPORT_PUBLIC")


def cookie_user_owns_payload(request: Request, payload: dict[str, Any]) -> bool:
    """Whether the session cookie belongs to the owner of an archived match."""
    skey = payload.get("oid")
    if not isinstance(skey, str) or not is_valid_skey(skey):
        return False
    from app.auth import sessions
    from app.db.engine import session_scope

    raw = request.cookies.get(sessions.COOKIE_NAME)
    if not raw:
        return False
    with session_scope() as db:
        user = sessions.resolve_session(db, raw)
        return user is not None and split_skey(skey)[0] == user.id


def cookie_user_owns(request: Request, match_id: str | None) -> bool:
    """Whether the request's session cookie belongs to the report's owner."""
    if not match_id:
        return False
    from app.auth import sessions
    from app.db.engine import session_scope

    raw = request.cookies.get(sessions.COOKIE_NAME)
    if not raw:
        return False
    with session_scope() as db:
        user = sessions.resolve_session(db, raw)
        if user is None:
            return False
        from app.api import match_archive

        payload = match_archive.load_match(match_id)
        if payload is None:
            return False
        skey = payload.get("oid")
        if not isinstance(skey, str) or not is_valid_skey(skey):
            return False
        owner_id, _ = split_skey(skey)
        return owner_id == user.id


def tournament_token_grants(match_id: str | None, token: str | None) -> bool:
    """Whether *token* is the share token of a tournament that holds *match_id*."""
    if not match_id or not token:
        return False
    from app import tournaments_service
    from app.db.engine import session_scope

    with session_scope() as db:
        return tournaments_service.share_token_grants(db, token, match_id) is not None


def check_read_access(
    request: Request,
    match_id: str | None = None,
    *,
    exp: str | None = None,
    sig: str | None = None,
    tournament_token: str | None = None,
    tournament_granted: bool | None = None,
) -> None:
    """Raise ``HTTPException`` unless the caller may read this report.

    A caller that already resolved the tournament share token (the report
    route needs the tournament anyway) passes the verdict as
    *tournament_granted* instead of *tournament_token*, so the token is not
    looked up twice.
    """
    if _public_mode_enabled():
        return
    if tournament_granted is None:
        tournament_granted = tournament_token_grants(match_id, tournament_token)
    if tournament_granted:
        return
    if match_id is not None and (exp or sig):
        from app.match_report.signing import verify_signed_query

        if verify_signed_query(match_id, exp, sig):
            return
    if cookie_user_owns(request, match_id):
        return
    raise HTTPException(
        status_code=401,
        detail="Sign in as the report's owner, or open it with a shared link.",
        headers=_WWW_AUTH,
    )
