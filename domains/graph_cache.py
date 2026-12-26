"""Bounded memoisation for reads of a live substrate.

Each cache holds at most one revision per world. Values must be detached
data so the cache never keeps a world alive. Unsupported handles always miss.
"""
from __future__ import annotations

import weakref


def graph_revision(sub):
    revision = getattr(sub, "experiment_graph_rule_revision", None)
    return revision()[0] if callable(revision) else None


class _OwnerToken:
    def __init__(self, owner):
        self.owner = weakref.ref(owner)


_OWNERS = weakref.WeakKeyDictionary()


def graph_token(owner):
    """Share one live identity across caches. Equal wrappers may own different graphs."""
    try:
        token = _OWNERS.get(owner)
        if token is None or token.owner() is not owner:
            token = _OwnerToken(owner)
            _OWNERS[owner] = token
        return token
    except TypeError:
        return None


class GraphCache:
    def __init__(self):
        self._entries = weakref.WeakKeyDictionary()

    def get(self, owner, version):
        token = graph_token(owner) if version is not None else None
        if token is None:
            return None
        entry = self._entries.get(token)
        return entry[1] if entry is not None and entry[0] == version else None

    def put(self, owner, version, value) -> bool:
        token = graph_token(owner) if version is not None else None
        if token is None:
            return False
        self._entries[token] = (version, value)
        return True

    def clear(self):
        self._entries.clear()
