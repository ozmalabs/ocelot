"""Bounded memoisation for reads of a live substrate.

Each cache holds at most one revision per world. Values must be detached
data so the cache never keeps a world alive. Unsupported handles always miss.
"""
from __future__ import annotations

import weakref


def graph_revision(sub):
    revision = getattr(sub, "experiment_graph_rule_revision", None)
    return revision()[0] if callable(revision) else None


class GraphCache:
    def __init__(self):
        self._entries = weakref.WeakKeyDictionary()

    def get(self, owner, version):
        if version is None:
            return None
        try:
            entry = self._entries.get(owner)
        except TypeError:
            return None
        # A wrapper may define equality by value. Require identity as well.
        if entry is not None and entry[0]() is owner and entry[1] == version:
            return entry[2]
        return None

    def put(self, owner, version, value) -> bool:
        if version is None:
            return False
        try:
            self._entries[owner] = (weakref.ref(owner), version, value)
        except TypeError:
            return False
        return True

    def clear(self):
        self._entries.clear()
