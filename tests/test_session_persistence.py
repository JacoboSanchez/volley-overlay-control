"""Tests for app/api/session_persistence.py and the rehydrate path in
SessionManager.get_or_create.
"""
import threading
from unittest.mock import MagicMock

import pytest

from app.api import session_persistence
from app.api.session_manager import GameSession, SessionManager

pytestmark = pytest.mark.usefixtures("clean_sessions")


# Session-meta isolation comes from the autouse ``runtime_db``
# fixture in tests/conftest.py.


# ---------------------------------------------------------------------------
# session_persistence module
# ---------------------------------------------------------------------------

class TestSessionPersistenceFile:
    def test_save_and_load_round_trip(self):
        session_persistence.save_session_meta(
            "oid-a", {"simple": True, "points_limit": 21}
        )
        loaded = session_persistence.load_session_meta("oid-a")
        assert loaded == {"simple": True, "points_limit": 21}

    def test_load_returns_none_when_absent(self):
        assert session_persistence.load_session_meta("never-saved") is None

    def test_invalid_oid_is_silently_ignored(self):
        # Path-traversal-y inputs (``..``), out-of-range lengths, and OIDs
        # containing whitespace or other disallowed characters must not
        # produce any file. ``with/slash`` is intentionally NOT here:
        # custom-overlay OIDs include slashes (e.g. ``C-foo/line``) and
        # the on-disk basename is a sha256 prefix of the OID, so slashes
        # never reach the filesystem path.
        for bad in ("../escape", "", "a" * 201, "white space", "weird?chars"):
            session_persistence.save_session_meta(bad, {"simple": True})
            assert session_persistence.load_session_meta(bad) is None

    def test_delete_removes_file(self):
        session_persistence.save_session_meta("oid-b", {"sets_limit": 3})
        assert session_persistence.delete_session_meta("oid-b") is True
        assert session_persistence.load_session_meta("oid-b") is None
        # Idempotent: second delete returns False but does not raise.
        assert session_persistence.delete_session_meta("oid-b") is False

    def test_meta_is_one_row_keyed_by_oid(self, runtime_db):
        from sqlalchemy.orm import Session

        from app.db.runtime import RuntimeSessionMeta

        session_persistence.save_session_meta(
            "oid-c", {"simple": False, "sets_limit": 5}
        )
        session_persistence.save_session_meta(
            "oid-c", {"simple": True, "sets_limit": 3}
        )
        with Session(runtime_db) as db:
            rows = db.query(RuntimeSessionMeta).all()
        assert [r.store_key for r in rows] == ["oid-c"]
        assert rows[0].data == {"simple": True, "sets_limit": 3}

    def test_invalid_oid_is_never_stored(self, runtime_db):
        from sqlalchemy.orm import Session

        from app.db.runtime import RuntimeSessionMeta

        session_persistence.save_session_meta("../evil", {"simple": True})
        assert session_persistence.load_session_meta("../evil") is None
        with Session(runtime_db) as db:
            assert db.query(RuntimeSessionMeta).count() == 0


# ---------------------------------------------------------------------------
# GameSession.to_meta_dict / apply_meta
# ---------------------------------------------------------------------------

def _backend_for(model: dict | None = None):
    backend = MagicMock()
    backend.get_current_model.return_value = model or {}
    backend.get_current_customization.return_value = {}
    backend.is_visible.return_value = True
    backend.is_custom_overlay.return_value = False
    return backend


class TestGameSessionMeta:
    def test_to_meta_dict_captures_session_flags(self, mock_conf):
        session = GameSession("oid", mock_conf, _backend_for())
        session.simple = True
        session.points_limit = 21
        session.set_summary_style = "brand_ledger"
        meta = session.to_meta_dict()
        assert meta == {
            "simple": True,
            "set_summary": False,
            "set_summary_style": "brand_ledger",
            "sides_swapped_manual": False,
            "auto_swap_sides": False,
            "points_limit": 21,
            "points_limit_last_set": session.points_limit_last_set,
            "sets_limit": session.sets_limit,
            "match_started_at": session.match_started_at,
            "match_finished_at": session.match_finished_at,
            "mode": session.mode,
            "first_server": session.first_server,
            "selected_team_group_id": None,
            "roster_ids": [None, None],
            "video_url": None,
            "state_revision": 0,
            "state_fingerprint": None,
        }

    def test_restored_fingerprint_advances_the_revision_after_a_restart(
        self, mock_conf,
    ):
        """A crash between a durable save and the revision write must not
        leave the changed state reachable at its pre-mutation revision.

        Otherwise a client retrying the mutation whose response was lost
        presents the old expected revision, the conditional check passes, and
        the action applies a second time.
        """
        from app.api.game_service import GameService

        session = GameSession("oid", mock_conf, _backend_for())
        GameService.get_state(session)
        # What the meta file holds before the mutation lands.
        pre_crash = session.to_meta_dict()
        assert pre_crash["state_fingerprint"]

        # Restart: meta comes off disk pre-mutation, while the point itself
        # was already written durably to the game state the session rebuilds
        # from. Set the score directly so nothing else about the session
        # differs — apply_meta would restore fields like match_started_at.
        restarted = GameSession("oid", mock_conf, _backend_for())
        restarted.apply_meta(pre_crash)
        restarted.game_manager.get_current_state().set_game(1, 1, 1)
        assert restarted.state_revision == pre_crash["state_revision"]

        GameService.get_state(restarted)
        assert restarted.state_revision == pre_crash["state_revision"] + 1

    def test_apply_meta_restores_fields(self, mock_conf):
        session = GameSession("oid", mock_conf, _backend_for())
        session.apply_meta({
            "simple": True,
            "points_limit": 21,
            "points_limit_last_set": 11,
            "sets_limit": 3,
            "state_revision": 7,
        })
        assert session.simple is True
        assert session.points_limit == 21
        assert session.points_limit_last_set == 11
        assert session.sets_limit == 3
        assert session.state_revision == 7

    def test_apply_meta_ignores_invalid_values(self, mock_conf):
        session = GameSession("oid", mock_conf, _backend_for())
        original = session.points_limit
        session.apply_meta({"points_limit": "not-an-int"})
        assert session.points_limit == original

    def test_apply_meta_ignores_non_dict(self, mock_conf):
        session = GameSession("oid", mock_conf, _backend_for())
        original = session.simple
        session.apply_meta(None)
        session.apply_meta("garbage")
        assert session.simple == original

    def test_persist_meta_cannot_write_an_older_revision_last(
        self, mock_conf, monkeypatch,
    ):
        session = GameSession("oid", mock_conf, _backend_for())
        first_started = threading.Event()
        release_first = threading.Event()
        writes: list[int] = []

        def delayed_save(_oid: str, meta: dict) -> None:
            revision = int(meta["state_revision"])
            if revision == 1:
                first_started.set()
                release_first.wait(timeout=2)
            writes.append(revision)

        monkeypatch.setattr("app.api.session_manager.save_session_meta", delayed_save)
        session.state_revision = 1
        first = threading.Thread(target=session.persist_meta)
        first.start()
        assert first_started.wait(timeout=1)

        session.state_revision = 2
        second = threading.Thread(target=session.persist_meta)
        second.start()
        release_first.set()
        first.join(timeout=2)
        second.join(timeout=2)

        assert not first.is_alive()
        assert not second.is_alive()
        assert writes == [1, 2]


# ---------------------------------------------------------------------------
# SessionManager.get_or_create rehydrate
# ---------------------------------------------------------------------------

class TestSessionManagerRehydrate:
    def test_meta_is_persisted_when_limits_change(self, mock_conf, api_backend):
        SessionManager.get_or_create(
            "oid-rehydrate", mock_conf, api_backend, points_limit=21,
            points_limit_last_set=11, sets_limit=3,
        )
        loaded = session_persistence.load_session_meta("oid-rehydrate")
        assert loaded is not None
        assert loaded["points_limit"] == 21
        assert loaded["sets_limit"] == 3

    def test_session_restored_after_clear(self, mock_conf, api_backend):
        # First session: persist non-default limits.
        s1 = SessionManager.get_or_create(
            "oid-restart", mock_conf, api_backend, points_limit=21,
            points_limit_last_set=11, sets_limit=3,
        )
        s1.simple = True
        s1.persist_meta()

        # Simulate restart: drop the in-memory session table.
        SessionManager.clear()

        # Second session: no kwargs → should pick up the persisted values.
        s2 = SessionManager.get_or_create("oid-restart", mock_conf, api_backend)
        assert s2.points_limit == 21
        assert s2.points_limit_last_set == 11
        assert s2.sets_limit == 3
        assert s2.simple is True

    def test_explicit_kwargs_win_over_persisted(self, mock_conf, api_backend):
        s1 = SessionManager.get_or_create(
            "oid-override", mock_conf, api_backend, points_limit=21,
            sets_limit=3,
        )
        assert s1.points_limit == 21
        SessionManager.clear()

        s2 = SessionManager.get_or_create(
            "oid-override", mock_conf, api_backend, points_limit=15,
        )
        assert s2.points_limit == 15  # explicit kwarg wins
        assert s2.sets_limit == 3      # restored from disk

    def test_save_and_broadcast_persists_meta(self, mock_conf, api_backend):
        from app.api.game_service import GameService

        session = SessionManager.get_or_create(
            "oid-svc", mock_conf, api_backend,
        )
        session.simple = True
        GameService._save_and_broadcast(session)

        loaded = session_persistence.load_session_meta("oid-svc")
        assert loaded is not None
        assert loaded["simple"] is True
