"""Exercise a real SQLite connection through the public Ozma runtime constructor.

The replay copies this test module into a temporary parent snapshot. Keeping a
strong reference to the connection prevents garbage collection from hiding a
missed close. The injected transaction error happens *after* the write.
"""
import sqlite3

import pytest


@pytest.mark.parametrize("stage", ["success", "setup", "transaction"])
def test_connection_cleanup(tmp_path, monkeypatch, stage):
    from jellyfin_compat import JellyfinCompatibilityRuntime

    class Interrupted(Exception):
        pass

    events, handles = [], []
    connect = sqlite3.connect

    class Tracked(sqlite3.Connection):
        def execute(self, sql, *args, **kwargs):
            result = super().execute(sql, *args, **kwargs)
            if stage == "setup" and "busy_timeout" in sql:
                raise Interrupted(stage)
            if stage == "transaction" and "INSERT OR IGNORE INTO compat_meta" in sql:
                assert self.in_transaction
                raise Interrupted(stage)
            return result

        def __exit__(self, kind, error, traceback):
            outcome = super().__exit__(kind, error, traceback)
            events.append("rollback" if kind else "commit")
            return outcome

        def close(self):
            super().close()
            events.append("close")

    def track(*args, **kwargs):
        handle = connect(*args, **kwargs, factory=Tracked)
        handles.append(handle)
        return handle

    monkeypatch.setattr(sqlite3, "connect", track)
    path = tmp_path / "local.db"
    try:
        if stage == "success":
            JellyfinCompatibilityRuntime(user_manager=None, database_path=path)
        else:
            with pytest.raises(Interrupted, match=stage):
                JellyfinCompatibilityRuntime(user_manager=None, database_path=path)
        assert len(handles) == 1
        if stage != "setup":
            db = connect(path)
            try:
                saved = db.execute("SELECT COUNT(*) FROM compat_meta").fetchone()[0]
                assert saved == int(stage == "success")
            finally:
                db.close()
        expected = {"success": ["commit"], "setup": [], "transaction": ["rollback"]}
        assert events == [*expected[stage], "close"]
        with pytest.raises(sqlite3.ProgrammingError):
            handles[0].execute("SELECT 1")
    finally:
        for handle in handles:
            sqlite3.Connection.close(handle)


def track_suite():
    """Observe the existing tests without changing the calls under test."""
    from dataclasses import dataclass
    import json
    from pathlib import Path
    import sys
    from unittest.mock import patch

    connect = sqlite3.connect
    # Some callers run in worker threads. Keep per-open counters here,
    # leaving connection ownership and cleanup in the originating thread.
    observations = {"production": [], "direct": []}
    paths = {Path("controller/jellyfin_compat.py").resolve(): "production",
             Path(sys.argv[1]).resolve(): "direct"}

    @dataclass
    class Observation:
        closes: int = 0

    class Counted(sqlite3.Connection):
        def close(self):
            super().close()
            self.observation.closes += 1

    def track(*args, **kwargs):
        source = Path(sys._getframe(1).f_code.co_filename).resolve()
        if source not in paths:
            return connect(*args, **kwargs)
        handle = connect(*args, **kwargs, factory=Counted)
        handle.observation = Observation()
        observations[paths[source]].append(handle.observation)
        return handle

    with patch.object(sqlite3, "connect", track):
        code = pytest.main(["-q", "--tb=short", "--junitxml=results.xml", sys.argv[1]])
    result = {name: {"opened": len(items), "closed_once": sum(h.closes == 1 for h in items)}
              for name, items in observations.items()}
    Path("observations.json").write_text(json.dumps(result))
    return code


if __name__ == "__main__":
    raise SystemExit(track_suite())
