"""Tests for standalone canonical typed-code-graph comparison."""
from __future__ import annotations

import copy
import importlib.util
import math
from pathlib import Path

import pytest

_MODULE_PATH = Path(__file__).resolve().parents[1] / "substrate" / "component_match.py"


def _load_module():
    spec = importlib.util.spec_from_file_location("_component_match_under_test", _MODULE_PATH)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


component_match = _load_module()


def _graph() -> dict:
    return {
        "nodes": [
            {"id": 10, "type": "Module", "attrs": {"name": "m", "position": [0]}},
            {
                "id": 20,
                "type": "Function",
                "attrs": {"name": "f", "flags": ["async", "public"]},
            },
            {"id": 30, "type": "Identifier", "attrs": {"text": "x"}},
            {"id": 40, "type": "Identifier", "attrs": {"text": "y"}},
        ],
        "edges": [
            {"src": 10, "type": "defines", "tgt": 20, "attrs": {"slot": 0}},
            {"src": 20, "type": "param", "tgt": 30, "attrs": {"position": [0, 1]}},
            {"src": 20, "type": "param", "tgt": 40, "attrs": {"position": [0, 2]}},
        ],
    }


def _remapped_reordered(graph: dict) -> dict:
    """Rename every node id, reverse list order, and reorder object keys."""
    mapping = {node["id"]: node["id"] * 7 + 3 for node in graph["nodes"]}

    def reorder(value):
        if isinstance(value, dict):
            return {k: reorder(value[k]) for k in reversed(list(value))}
        if isinstance(value, list):
            return [reorder(item) for item in value]
        return value

    nodes = []
    for node in reversed(graph["nodes"]):
        nodes.append(
            {
                "attrs": reorder(node["attrs"]),
                "type": node["type"],
                "id": mapping[node["id"]],
            }
        )
    edges = []
    for edge in reversed(graph["edges"]):
        edges.append(
            {
                "tgt": mapping[edge["tgt"]],
                "attrs": reorder(edge["attrs"]),
                "src": mapping[edge["src"]],
                "type": edge["type"],
            }
        )
    return {"edges": edges, "nodes": nodes}


def test_fingerprint_is_hex_sha256_and_stable():
    value = component_match.fingerprint(_graph())
    assert isinstance(value, str)
    assert len(value) == 64
    assert value == value.lower()
    int(value, 16)
    assert value == component_match.fingerprint(_graph())


def test_equivalent_ignores_ids_list_order_and_object_key_order():
    left = _graph()
    right = _remapped_reordered(left)
    assert component_match.equivalent(left, right)
    assert component_match.fingerprint(left) == component_match.fingerprint(right)


def test_ordered_structural_position_in_node_attrs_matters():
    left = _graph()
    right = copy.deepcopy(left)
    right["nodes"][0]["attrs"]["position"] = [1]
    assert not component_match.equivalent(left, right)
    assert component_match.fingerprint(left) != component_match.fingerprint(right)

    nested_a = copy.deepcopy(left)
    nested_b = copy.deepcopy(left)
    nested_a["nodes"][1]["attrs"]["flags"] = ["async", "public"]
    nested_b["nodes"][1]["attrs"]["flags"] = ["public", "async"]
    assert not component_match.equivalent(nested_a, nested_b)


def test_ordered_structural_position_in_edge_attrs_matters():
    left = _graph()
    right = copy.deepcopy(left)
    right["edges"][1]["attrs"]["position"] = [1, 0]
    assert not component_match.equivalent(left, right)


def test_edge_type_direction_attrs_and_multiplicity_matter():
    base = _graph()

    retyped = copy.deepcopy(base)
    retyped["edges"][0]["type"] = "contains"
    assert not component_match.equivalent(base, retyped)

    reversed_edge = copy.deepcopy(base)
    reversed_edge["edges"][0]["src"], reversed_edge["edges"][0]["tgt"] = (
        reversed_edge["edges"][0]["tgt"],
        reversed_edge["edges"][0]["src"],
    )
    assert not component_match.equivalent(base, reversed_edge)

    changed_attrs = copy.deepcopy(base)
    changed_attrs["edges"][0]["attrs"]["slot"] = 1
    assert not component_match.equivalent(base, changed_attrs)

    duplicated = copy.deepcopy(base)
    duplicated["edges"].append(copy.deepcopy(duplicated["edges"][0]))
    assert not component_match.equivalent(base, duplicated)


def test_node_type_and_attr_values_matter():
    base = _graph()
    changed_type = copy.deepcopy(base)
    changed_type["nodes"][2]["type"] = "Literal"
    assert not component_match.equivalent(base, changed_type)

    changed_attr = copy.deepcopy(base)
    changed_attr["nodes"][2]["attrs"]["text"] = "z"
    assert not component_match.equivalent(base, changed_attr)


@pytest.mark.parametrize(
    "bad",
    [
        None,
        [],
        {},
        {"nodes": []},
        {"nodes": [], "edges": []},
        {"nodes": [], "edges": [], "extra": 1},
        {"nodes": {}, "edges": []},
        {"nodes": [{"id": 1, "type": "T", "attrs": {}}], "edges": {}},
    ],
)
def test_rejects_malformed_or_empty_graph(bad):
    with pytest.raises(ValueError):
        component_match.fingerprint(bad)


@pytest.mark.parametrize(
    "node",
    [
        {"id": 1, "type": "T"},
        {"id": 1, "type": "T", "attrs": {}, "extra": 0},
        {"id": True, "type": "T", "attrs": {}},
        {"id": 1.0, "type": "T", "attrs": {}},
        {"id": "1", "type": "T", "attrs": {}},
        {"id": 1, "type": "", "attrs": {}},
        {"id": 1, "type": 3, "attrs": {}},
        {"id": 1, "type": "T", "attrs": []},
    ],
)
def test_rejects_malformed_node(node):
    graph = {"nodes": [node], "edges": []}
    with pytest.raises(ValueError):
        component_match.fingerprint(graph)


def test_rejects_duplicate_ids_and_ambiguous_descriptors():
    duplicate_id = {
        "nodes": [
            {"id": 1, "type": "A", "attrs": {"x": 1}},
            {"id": 1, "type": "B", "attrs": {"x": 2}},
        ],
        "edges": [],
    }
    with pytest.raises(ValueError):
        component_match.fingerprint(duplicate_id)

    ambiguous = {
        "nodes": [
            {"id": 1, "type": "A", "attrs": {"x": 1, "y": [2, 3]}},
            {"id": 2, "type": "A", "attrs": {"y": [2, 3], "x": 1}},
        ],
        "edges": [],
    }
    with pytest.raises(ValueError):
        component_match.fingerprint(ambiguous)


@pytest.mark.parametrize(
    "edge",
    [
        {"src": 1, "type": "e", "tgt": 2},
        {"src": 1, "type": "e", "tgt": 2, "attrs": {}, "extra": 0},
        {"src": True, "type": "e", "tgt": 2, "attrs": {}},
        {"src": 1, "type": "", "tgt": 2, "attrs": {}},
        {"src": 1, "type": "e", "tgt": 2.0, "attrs": {}},
        {"src": 1, "type": "e", "tgt": 2, "attrs": []},
        {"src": 1, "type": "e", "tgt": 999, "attrs": {}},
        {"src": 999, "type": "e", "tgt": 2, "attrs": {}},
    ],
)
def test_rejects_malformed_or_dangling_edge(edge):
    graph = {
        "nodes": [
            {"id": 1, "type": "A", "attrs": {}},
            {"id": 2, "type": "B", "attrs": {}},
        ],
        "edges": [edge],
    }
    with pytest.raises(ValueError):
        component_match.fingerprint(graph)


@pytest.mark.parametrize(
    "bad_value",
    [
        ("tuple", (1, 2)),
        ("set", {1, 2}),
        ("bytes", b"x"),
        ("nan", math.nan),
        ("inf", math.inf),
        ("neg_inf", -math.inf),
        ("object", object()),
        ("non_string_key", {1: "v"}),
        ("nested_tuple", {"x": [1, ("y",)]}),
    ],
)
def test_rejects_non_strict_json_attr_values(bad_value):
    _, value = bad_value
    graph = {
        "nodes": [{"id": 1, "type": "A", "attrs": {"bad": value}}],
        "edges": [],
    }
    with pytest.raises(ValueError):
        component_match.fingerprint(graph)


def test_rejects_cycles_and_validates_both_sides():
    cyclic = []
    cyclic.append(cyclic)
    graph = {
        "nodes": [{"id": 1, "type": "A", "attrs": {"loop": cyclic}}],
        "edges": [],
    }
    with pytest.raises(ValueError):
        component_match.fingerprint(graph)

    with pytest.raises(ValueError):
        component_match.equivalent(_graph(), {"nodes": [], "edges": []})
    with pytest.raises(ValueError):
        component_match.equivalent({"nodes": [], "edges": []}, _graph())
