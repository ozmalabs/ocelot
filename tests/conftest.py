"""tests/conftest.py — session-wide safety net.

Twice-bitten (runs 47/48): `domains/teach.py`'s `teach()` persists to
`seeds/<category>.json` (the REAL boot seed dir) by default. Several migrated
test files exercise teach()-backed helpers (e.g. `domains/stroke_codebook.py`'s
`grow_stroke_quantum`) without the per-file tmp-redirect fixture, so the bench
mutates `seeds/stroke_shapes.json` — a file owned across sessions. That has
clobbered a parallel session's working file twice.

This arms `domains.teach`'s env-gated guard (`OZMA_SEED_PERSIST_DISABLED`) for
the ENTIRE test session, so no test — present or future, isolated or not —
can write to the real seeds/ dir. Individual tests that WANT to exercise
persistence still can: they pass an explicit `seeds_dir=tmp_path`, which never
resolves to the real SEEDS dir and so is never blocked by the guard (see
`domains/teach.py::_persist_blocked`).
"""
from __future__ import annotations

import os

import pytest


def pytest_configure(config):
    config.addinivalue_line("markers", "slow: exercise a long-running integration or benchmark")


@pytest.fixture(scope="session", autouse=True)
def _disable_real_seed_persistence():
    """Session-scoped, autouse: block every default/real-dir teach() write for
    the whole pytest run, regardless of which test forgets isolation."""
    prev = os.environ.get("OZMA_SEED_PERSIST_DISABLED")
    os.environ["OZMA_SEED_PERSIST_DISABLED"] = "1"
    try:
        yield
    finally:
        if prev is None:
            os.environ.pop("OZMA_SEED_PERSIST_DISABLED", None)
        else:
            os.environ["OZMA_SEED_PERSIST_DISABLED"] = prev


@pytest.fixture
def conclusions_seed(tmp_path, monkeypatch):
    """Observe persistence in a private directory, including in guarded runs."""
    from functools import partial
    import domains.teach as teaching
    monkeypatch.setattr(teaching, "teach", partial(teaching.teach, seeds_dir=tmp_path))
    return tmp_path / "experiment_conclusions.json"


@pytest.fixture
def offline_experiments(monkeypatch):
    """Reap only the child simulations launched by this test, even on timeout."""
    from subprocess import TimeoutExpired
    from domains import experiment_dispatch

    running = {}
    monkeypatch.setattr(experiment_dispatch, "_INFLIGHT", running)
    try:
        yield
    finally:
        for record in running.values():
            proc = record["proc"]
            if proc.poll() is None:
                proc.terminate()
                try:
                    proc.wait(timeout=5)
                except TimeoutExpired:
                    proc.kill()
                    proc.wait()
            record["logf"].close()


@pytest.fixture
def without_repository_editor(monkeypatch):
    """Reject fresh imports as well as calls through any already loaded editor."""
    import sys
    import domains

    def unexpected(*args, **kwargs):
        pytest.fail("a learned preview used the repository runner")

    editor = sys.modules.get("domains.repository_coding")
    if editor is not None:
        monkeypatch.setattr(editor, "_run", unexpected)
    monkeypatch.delattr(domains, "repository_coding", raising=False)
    monkeypatch.setitem(sys.modules, "domains.repository_coding", None)
