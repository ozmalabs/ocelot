"""Canonical comparison of typed code-graph snapshots.

A snapshot is a strict JSON-shaped dict::

    {
        "nodes": [{"id": int, "type": str, "attrs": dict}, ...],
        "edges": [{"src": int, "type": str, "tgt": int, "attrs": dict}, ...],
    }

Node ids are ephemeral.  A node's identity is its ``(type, attrs)``
descriptor, where attrs are strict JSON values and list order is significant
(so ordered structural positions encoded in attrs are part of the descriptor).
Every node must have a unique descriptor.  Edges are compared as a typed
multiset of ``(source descriptor, edge type, target descriptor, edge attrs)``
records, preserving duplicate edge multiplicity and direction.

This module is deliberately standalone and pure stdlib so it can be loaded
directly with ``importlib`` without importing the native substrate.
"""
from __future__ import annotations

import hashlib
import json
import math
from typing import Any

__all__ = ["equivalent", "fingerprint"]

_FORMAT = "ocelot.component_match.v1"


def _canonical_json(value: Any) -> str:
    return json.dumps(
        value,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=True,
        allow_nan=False,
    )


def _validate_json(value: Any, path: str, active: set[int]) -> None:
    """Validate an exact, finite JSON value; reject cycles and Python-only types."""
    if value is None or type(value) is bool or type(value) is str:
        return
    if type(value) is int:
        return
    if type(value) is float:
        if not math.isfinite(value):
            raise ValueError(f"{path}: non-finite float is not strict JSON")
        return
    if type(value) is list:
        marker = id(value)
        if marker in active:
            raise ValueError(f"{path}: cyclic container is not strict JSON")
        active.add(marker)
        try:
            for index, item in enumerate(value):
                _validate_json(item, f"{path}[{index}]", active)
        finally:
            active.remove(marker)
        return
    if type(value) is dict:
        marker = id(value)
        if marker in active:
            raise ValueError(f"{path}: cyclic container is not strict JSON")
        active.add(marker)
        try:
            for key, item in value.items():
                if type(key) is not str:
                    raise ValueError(
                        f"{path}: object keys must be str, got {type(key).__name__}"
                    )
                _validate_json(item, f"{path}[{key!r}]", active)
        finally:
            active.remove(marker)
        return
    raise ValueError(
        f"{path}: unsupported non-JSON value type {type(value).__name__}"
    )


def _require_object(value: Any, path: str) -> dict[Any, Any]:
    if type(value) is not dict:
        raise ValueError(f"{path}: expected object, got {type(value).__name__}")
    return value


def _require_dict(value: Any, path: str, keys: set[str]) -> dict[str, Any]:
    value = _require_object(value, path)
    actual = set(value)
    if actual != keys:
        missing = sorted(keys - actual)
        extra = sorted(repr(k) for k in actual - keys)
        raise ValueError(
            f"{path}: expected keys {sorted(keys)!r}; "
            f"missing={missing!r}, extra={extra!r}"
        )
    return value


def _require_list(value: Any, path: str) -> list[Any]:
    if type(value) is not list:
        raise ValueError(f"{path}: expected list, got {type(value).__name__}")
    return value


def _require_nonempty_str(value: Any, path: str) -> str:
    if type(value) is not str or not value:
        raise ValueError(f"{path}: expected non-empty str")
    return value


def _require_int(value: Any, path: str) -> int:
    if type(value) is not int:
        raise ValueError(f"{path}: expected int, got {type(value).__name__}")
    return value


def _descriptor(node_type: str, attrs: dict[str, Any]) -> str:
    # json.dumps sorts object keys, but preserves list order, so ordered
    # structural positions in attrs remain significant.
    return _canonical_json([node_type, attrs])


def _canonical_graph(graph: Any) -> str:
    root = _require_dict(graph, "graph", {"nodes", "edges"})
    nodes = _require_list(root["nodes"], "graph.nodes")
    edges = _require_list(root["edges"], "graph.edges")
    if not nodes:
        raise ValueError("graph.nodes: empty graph is not comparable")

    id_to_descriptor: dict[int, str] = {}
    descriptors: set[str] = set()
    for index, raw_node in enumerate(nodes):
        path = f"graph.nodes[{index}]"
        node = _require_dict(raw_node, path, {"id", "type", "attrs"})
        node_id = _require_int(node["id"], f"{path}.id")
        node_type = _require_nonempty_str(node["type"], f"{path}.type")
        attrs = _require_object(node["attrs"], f"{path}.attrs")
        active: set[int] = set()
        _validate_json(attrs, f"{path}.attrs", active)

        if node_id in id_to_descriptor:
            raise ValueError(f"{path}.id: duplicate node id {node_id}")
        desc = _descriptor(node_type, attrs)
        if desc in descriptors:
            raise ValueError(
                f"{path}: ambiguous duplicate node descriptor for id {node_id}"
            )
        descriptors.add(desc)
        id_to_descriptor[node_id] = desc

    edge_records: list[list[Any]] = []
    for index, raw_edge in enumerate(edges):
        path = f"graph.edges[{index}]"
        edge = _require_dict(raw_edge, path, {"src", "type", "tgt", "attrs"})
        src = _require_int(edge["src"], f"{path}.src")
        tgt = _require_int(edge["tgt"], f"{path}.tgt")
        edge_type = _require_nonempty_str(edge["type"], f"{path}.type")
        attrs = _require_object(edge["attrs"], f"{path}.attrs")
        active = set()
        _validate_json(attrs, f"{path}.attrs", active)

        if src not in id_to_descriptor:
            raise ValueError(f"{path}.src: dangling edge endpoint {src}")
        if tgt not in id_to_descriptor:
            raise ValueError(f"{path}.tgt: dangling edge endpoint {tgt}")
        edge_records.append(
            [id_to_descriptor[src], edge_type, id_to_descriptor[tgt], attrs]
        )

    payload = {
        "format": _FORMAT,
        "nodes": sorted(descriptors),
        "edges": sorted(_canonical_json(record) for record in edge_records),
    }
    return _canonical_json(payload)


def fingerprint(graph: dict[str, Any]) -> str:
    """Return a stable lowercase SHA-256 hex digest of ``graph``.

    Raises ``ValueError`` if the graph is malformed, empty, has dangling
    edges, contains non-strict JSON values, or has duplicate node descriptors.
    """
    return hashlib.sha256(_canonical_graph(graph).encode("utf-8")).hexdigest()


def equivalent(left: dict[str, Any], right: dict[str, Any]) -> bool:
    """Return whether two snapshots have identical canonical structure.

    Both inputs are validated even when the first is malformed; invalid input
    raises ``ValueError`` rather than returning ``False``.
    """
    left_canonical = _canonical_graph(left)
    right_canonical = _canonical_graph(right)
    return left_canonical == right_canonical
