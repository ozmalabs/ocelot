"""Typed-graph G — now backed by `substrate_rs.Substrate` (the
Rust-bound graph store the audio / speech / video facilities also
target). The Python `TypedGraph` class stays as the API the agent
code expects (Node, Edge, EdgeKey, NodeID dataclasses; out_edges /
in_edges / _insert_node / _delete_edge / _edges etc.), but its
state lives in the Rust substrate. Same graph, two views.

The `NodeID` exported here IS the substrate_rs `NodeID` class — the
two were previously different Python types with identical `.value`
attrs but inequal under `==`; unification means agent code and
audio/speech facilities now mint NodeIDs from the same class and
can compare freely.

Node, Edge, EdgeKey remain Python dataclasses — they're built on
demand from the underlying store's query results and exposed to
callers exactly as the previous Python TypedGraph did.

Mutation API (`_insert_node`, `_insert_edge`, `_delete_*`) bypasses
admissibility — those are the reflection / engine-internal paths
the agent's existing code uses to construct graph data without
going through the Γ-checker. They map to the substrate_rs
`add_edge_unchecked` / `remove_edge_unchecked` primitives.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Iterator

from substrate_rs import Substrate as _RustSubstrate
from substrate_rs._native import NodeID as NodeID


@dataclass
class Node:
    id: NodeID
    type: str
    attrs: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class EdgeKey:
    src: NodeID
    edge_type: str
    tgt: NodeID

    def __hash__(self) -> int:
        # NodeID is a Rust PyClass with its own __hash__ returning
        # the underlying u32 value. Combine src + tgt values with
        # the edge_type to keep collisions rare.
        return hash((self.src.value, self.edge_type, self.tgt.value))


@dataclass
class Edge:
    key: EdgeKey
    attrs: dict[str, Any] = field(default_factory=dict)


class _WriteThroughAttrs(dict):
    """A node's attrs that persist in-place mutations back to the substrate via
    ``set_attr``. The agent pervasively does ``node(x).attrs[k] = v`` and expects
    it to stick — which it did when the backend was a live Python graph. The
    Rust-backed ``node()`` returns a FRESH dict each call from the immutable node
    record, so without write-through every such mutation was silently lost."""

    def __init__(self, inner, nid, initial, py_store):
        super().__init__(initial)
        self._inner = inner
        self._nid = nid
        self._py = py_store  # per-node shadow for non-serializable attr values

    def __setitem__(self, k, v):
        super().__setitem__(k, v)
        try:
            self._inner.set_attr(self._nid, k, v)
            self._py.pop(k, None)            # serializable → substrate-backed
        except Exception:
            # Not substrate-serializable (a Python function/closure/object the
            # agent keeps as in-memory state, e.g. a thread's `step` callable).
            # Hold it in the Python shadow so it survives node() re-reads, as it
            # did when the backend was a live Python dict.
            self._py[k] = v

    def setdefault(self, k, default=None):
        if k not in self:
            self[k] = default
        return self[k]

    def update(self, *args, **kw):
        for k, v in dict(*args, **kw).items():
            self[k] = v

    def __delitem__(self, k):
        super().__delitem__(k)
        self._py.pop(k, None)
        try:
            self._inner.set_attr(self._nid, k, None)  # ≈ remove (reads as None)
        except Exception:
            pass

    def pop(self, k, *default):
        had = k in self
        v = super().pop(k, *default)
        if had:
            self._py.pop(k, None)
            try:
                self._inner.set_attr(self._nid, k, None)
            except Exception:
                pass
        return v


class TypedGraph:
    """View onto a `substrate_rs.Substrate` shaped as the Python
    TypedGraph the agent's code expects.

    The state — every node and edge — lives in the inner Rust
    substrate. The Python wrappers (Node / Edge / EdgeKey
    dataclasses) are built on demand from the inner substrate's
    query results.
    """

    def __init__(self, inner: _RustSubstrate | None = None) -> None:
        # The Rust-bound substrate that holds the actual graph state.
        # When `inner is None`, we mint a fresh one (the common case
        # for tests + the standalone agent constructor). Callers that
        # need to SHARE state across multiple facilities (audio +
        # speech + agent) pass the same `inner` to every TypedGraph
        # they construct — same underlying store, multiple Python
        # views.
        self._inner = inner if inner is not None else _RustSubstrate()
        # Preserve mutable attribute dictionaries for legacy callers. All
        # membership and enumeration comes from the shared native graph.
        self._index_edges: dict[EdgeKey, Edge] = {}
        # Per-node shadow (keyed by id value) for attr values substrate_rs can't
        # serialise — Python functions/closures the agent stores in node.attrs.
        self._py_attrs: dict[int, dict] = {}
        # Optional cache populated by Substrate.step_cache() — used by
        # DSL evaluators to memoize neighbour-set lookups across
        # multiple admissibility probes that share an immutable G
        # snapshot (e.g., during a Conway step).
        self._eval_cache: dict | None = None

    # --- queries ---

    def node(self, nid: NodeID) -> Node:
        """Wrap the inner substrate's dict-shaped node record in the
        Node dataclass the agent code uses.

        Transparent page-in: if the node isn't resident (paged out to the disk
        tier), a recall-on-miss hook (installed by the daemon's paged memory)
        pages its cluster back — recall_by_shape restores the SAME node ids — and
        we retry once. Without the hook, behaviour is unchanged (KeyError)."""
        try:
            n = self._inner.node(nid)
        except KeyError:
            n = None
        if n is None:
            hook = getattr(self, "_recall_on_miss", None)
            if hook is not None:
                try:
                    hook(nid)
                except Exception:  # noqa: BLE001 — recall is best-effort
                    pass
                try:
                    n = self._inner.node(nid)
                except KeyError:
                    n = None
        if n is None:
            raise KeyError(nid)
        py = self._py_attrs.setdefault(nid.value, {})
        merged = dict(n.get("attrs", {}))
        merged.update(py)  # Python-only attrs (functions/closures) shadow the substrate
        return Node(id=nid, type=n["type"],
                    attrs=_WriteThroughAttrs(self._inner, nid, merged, py))

    def edge(self, key: EdgeKey) -> Edge:
        """Return an edge from the shared store, including its attributes."""
        if not self.has_edge(key.src, key.edge_type, key.tgt):
            raise KeyError(key)
        return Edge(key=key, attrs=self._edge_attrs(key))

    def has_node(self, nid: NodeID) -> bool:
        return self._inner.has_node(nid)

    def has_edge(self, src: NodeID, edge_type: str, tgt: NodeID) -> bool:
        return self._inner.has_edge(src, edge_type, tgt)

    # Iterators below snapshot the underlying index set before yielding,
    # mirroring the Python TypedGraph's tuple-then-yield pattern so the
    # graph stays REAL-TIME EDITABLE under iteration (an `add_edge`
    # during a walk doesn't disturb the in-flight iterator). The Rust
    # substrate is internally consistent under mutation; this layer
    # adds the snapshot semantics callers depend on.

    def nodes(self, type: str | None = None) -> Iterator[Node]:
        for nid in tuple(self._inner.nodes(type)):
            n = self._inner.node(nid)
            if n is not None:
                yield Node(id=nid, type=n["type"],
                           attrs=dict(n.get("attrs", {})))

    def out_edges(self, nid: NodeID,
                  edge_type: str | None = None) -> Iterator[Edge]:
        if edge_type is None:
            yield from self._incident(nid, "src")
        else:
            for tgt in self._inner.neighbours(nid, edge_type):
                key = EdgeKey(nid, edge_type, tgt)
                yield Edge(key=key, attrs=self._edge_attrs(key))

    def in_edges(self, nid: NodeID,
                 edge_type: str | None = None) -> Iterator[Edge]:
        if edge_type is None:
            yield from self._incident(nid, "tgt")
        else:
            for src in self._inner.in_neighbours(nid, edge_type):
                key = EdgeKey(src, edge_type, nid)
                yield Edge(key=key, attrs=self._edge_attrs(key))

    def _incident(self, nid: NodeID, end: str) -> Iterator[Edge]:
        for row in self._inner.incident_edges(nid):
            if row[end] == nid.value:
                key = EdgeKey(NodeID(row["src"]), row["type"], NodeID(row["tgt"]))
                yield Edge(key=key, attrs=self._edge_attrs(key, row["attrs"]))

    def _edge_attrs(self, key: EdgeKey, snapshot: dict | None = None) -> dict:
        """Keep legacy in-place edits visible in this view. Read attributes
        written by another adapter from the native edge snapshot."""
        indexed = self._index_edges.get(key)
        if indexed is not None:
            return indexed.attrs
        if snapshot is not None:
            return snapshot
        return self._inner.edge_attrs(key.src, key.edge_type, key.tgt) or {}

    def edge_pairs(self, edge_type: str) -> list[tuple[NodeID, NodeID]]:
        return self._inner.edge_pairs(edge_type)

    def neighbours(self, nid: NodeID,
                   edge_type: str | None = None) -> Iterator[NodeID]:
        for tgt in tuple(self._inner.neighbours(nid, edge_type)):
            yield tgt

    # --- internal mutation (callers: Π in primitives.py, reflection
    # in dsl.py — both bypass admissibility, gated externally) ---

    def _alloc_id(self) -> NodeID:
        """Kept for parity with the old API; the inner substrate now
        owns ID allocation. Callers that imported this method were
        all wrappers around `_insert_node` — left here as a stub that
        mints + immediately deletes a sentinel node to mimic
        "I want a fresh NodeID without committing data" semantics
        is more confusing than just using _insert_node directly,
        so we raise to force callers to do the right thing."""
        raise NotImplementedError(
            "_alloc_id is no longer separately exposed — call _insert_node "
            "with a real type and attrs instead.")

    def _insert_node(self, type: str,
                     attrs: dict[str, Any] | None = None) -> NodeID:
        return self._inner.add_node(type, attrs)

    def _insert_edge(self, src: NodeID, edge_type: str, tgt: NodeID,
                     attrs: dict[str, Any] | None = None) -> EdgeKey:
        # The agent code uses `_insert_edge` to bypass admissibility —
        # it's the reflection / engine-internal write path. The Rust
        # substrate's `add_edge` is admissibility-checked; the bypass
        # is `add_edge_unchecked` on the inner ._inner.
        inner = self._inner._inner if hasattr(self._inner, "_inner") \
            else self._inner
        inner.add_edge_unchecked(src, edge_type, tgt, attrs)
        key = EdgeKey(src, edge_type, tgt)
        self._index_edges[key] = Edge(key=key, attrs=dict(attrs or {}))
        return key

    def _delete_edge(self, key: EdgeKey) -> None:
        self._inner.remove_edge(key.src, key.edge_type, key.tgt)
        self._index_edges.pop(key, None)

    def _delete_node(self, nid: NodeID) -> None:
        for row in self._inner.incident_edges(nid):
            key = EdgeKey(NodeID(row["src"]), row["type"], NodeID(row["tgt"]))
            self._index_edges.pop(key, None)
        self._inner.remove_node(nid)
        self._py_attrs.pop(nid.value, None)

    def _set_attr(self, nid: NodeID, key: str, value: Any) -> None:
        self._inner.set_attr(nid, key, value)

    def _set_type(self, nid: NodeID, new_type: str) -> None:
        self._inner.set_type(nid, new_type)

    # --- diagnostics ---

    def node_count(self) -> int:
        return self._inner.node_count()

    def edge_count(self) -> int:
        return self._inner.edge_count()

    # --- compat hooks for code that pokes at internals -----------------

    @property
    def _nodes(self) -> dict[NodeID, Node]:
        """Materialised dict of every node, built on demand. The Rust
        substrate stores nodes internally; agent code that iterates
        `self._nodes.items()` gets a live snapshot. Don't mutate via
        this dict — go through `_insert_node` / `_delete_node`."""
        out: dict[NodeID, Node] = {}
        for nid in tuple(self._inner.nodes(None)):
            n = self._inner.node(nid)
            if n is not None:
                out[nid] = Node(id=nid, type=n["type"],
                                attrs=dict(n.get("attrs", {})))
        return out

    @property
    def _edges(self) -> dict[EdgeKey, Edge]:
        """Mutable compatibility records for writes made through this view."""
        return self._index_edges

    def edges_of_type(self, edge_type: str) -> Iterator[Edge]:
        """Iterate a complete relation even when another view wrote it."""
        for src, tgt in self.edge_pairs(edge_type):
            key = EdgeKey(src, edge_type, tgt)
            yield Edge(key=key, attrs=self._edge_attrs(key))
