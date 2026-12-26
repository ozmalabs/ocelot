"""Graph-native quantity and operator-shape grounding for synthesis."""
from __future__ import annotations

import json
import math
from pathlib import Path

import pytest
import substrate_rs as srs

from domains import prog_synthesis as ps
from scripts.gen_program_synthesis_grounding_seed import manifest as build_grounding


ROOT = Path(__file__).resolve().parents[1]
SEED = ROOT / "seeds" / "program_synthesis_grounding.json"


def boot():
    substrate = srs.Substrate()
    agent = substrate.add_node("Agent", {})
    ps.ensure_program_synthesis(substrate, substrate._inner, agent)
    return substrate, agent


def solve(text, rows):
    substrate, agent = boot()
    message = ps.ingest_spec(substrate, agent, text, rows)
    ps.pump(substrate, agent)
    goal = substrate.in_neighbours(message, "about_message")[0]
    return substrate, message, goal, ps.read_goal(substrate, goal)


def eval_accepted(substrate, result, inputs):
    root = substrate.neighbours(result["program"], "ir_subgraph")[0]
    outcome = substrate._inner.evaluate({
        "type": "ProgEval",
        "prog": {"type": "Var", "name": "program"},
        "env": {"type": "Var", "name": "inputs"},
        "oracles": None,
        "fuel": 10000,
        "field": "",
    }, {"program": root, "inputs": inputs})
    assert outcome["halted"] is True and outcome["trap"] is None
    return outcome["result"]


def test_grounding_seed_is_integer_graph_data_and_loads_cleanly():
    manifest = json.loads(SEED.read_text(encoding="utf-8"))
    assert manifest == build_grounding()

    def assert_no_float(value):
        assert not isinstance(value, float)
        if isinstance(value, dict):
            for child in value.values():
                assert_no_float(child)
        elif isinstance(value, list):
            for child in value:
                assert_no_float(child)

    assert_no_float(manifest)
    substrate = srs.Substrate()
    agent = substrate.add_node("Agent", {})
    summary = substrate._inner.load_seed_manifest(manifest, agent)
    assert summary["rules_skipped"] == []
    assert summary["reflexes_skipped"] == []


def test_words_ground_quantity_and_shape_build_threshold_classifier():
    text = (
        "write a function cost_excess that returns micros when processed "
        "is more than ten times progress otherwise zero"
    )
    rows = [
        ({"processed": 100, "progress": 20, "micros": 300}, 0),
        ({"processed": 201, "progress": 20, "micros": 300}, 300),
        ({"processed": 1000, "progress": 99, "micros": 7}, 7),
        ({"processed": 100, "progress": 10, "micros": 11}, 0),
    ]
    substrate, message, goal, result = solve(text, rows)

    assert result["status"] == "accepted"
    enumeration = result["enumerate"]
    assert enumeration["operator_shape"] == "thresholded_greater_branch"
    assert enumeration["ops"] == ["Times", "Gt", "IfThenElse"]
    assert enumeration["grounded_constants"] == [0, 10]
    assert enumeration["tested"] < 20000
    assert enumeration["solution_size"] == 7
    quantities = {
        substrate.node(node)["attrs"]["value"]
        for node in substrate.neighbours(message, "ps_grounds_quantity")
    }
    assert quantities == {0, 10}
    assert substrate.node(goal)["attrs"]["ps_enumerate_note"] == (
        "(micros * (processed > (progress * 10)))"
    )
    assert eval_accepted(substrate, result, {
        "processed": 501, "progress": 50, "micros": 19,
    }) == 19


def test_threshold_is_a_variable_not_a_magic_constant():
    text = (
        "write a function cost_excess that returns micros when processed "
        "is more than threshold times progress otherwise zero"
    )
    rows = [
        ({"processed": 100, "progress": 20, "micros": 300,
          "threshold": 10}, 0),
        ({"processed": 201, "progress": 20, "micros": 300,
          "threshold": 10}, 300),
        ({"processed": 61, "progress": 20, "micros": 7,
          "threshold": 3}, 7),
        ({"processed": 60, "progress": 20, "micros": 11,
          "threshold": 3}, 0),
    ]
    substrate, _message, goal, result = solve(text, rows)

    assert result["status"] == "accepted"
    assert result["enumerate"]["operator_shape"] == (
        "thresholded_greater_branch"
    )
    assert 10 not in result["enumerate"]["grounded_constants"]
    assert "threshold" in substrate.node(goal)["attrs"]["ps_enumerate_note"]
    assert eval_accepted(substrate, result, {
        "processed": 9, "progress": 4, "micros": 23, "threshold": 2,
    }) == 23
    assert eval_accepted(substrate, result, {
        "processed": 8, "progress": 4, "micros": 23, "threshold": 2,
    }) == 0


def test_quantity_vocabulary_is_teachable_graph_data():
    substrate, agent = boot()
    thirteen = substrate.add_node("SynthesisQuantityLexeme", {
        "token": "THIRTEEN",
        "value": 13,
        "source": "learned_number_lexicon",
    })
    substrate.add_edge_unchecked(
        agent, "has_synthesis_quantity_lexeme", thirteen
    )
    message = ps.ingest_spec(
        substrate,
        agent,
        "write a function threshold that returns thirteen",
        [({}, 13)],
    )
    substrate._inner.run_rules(400000)

    assert thirteen in substrate.neighbours(message, "ps_grounds_quantity")


def test_arbitrary_integer_literal_is_grounded_at_the_boundary():
    substrate, agent = boot()
    message = ps.ingest_spec(
        substrate,
        agent,
        "write a function scale that returns thirty seven times x using 37",
        [({"x": 2}, 74)],
    )
    values = [
        substrate.node(node)["attrs"]["value"]
        for node in substrate.neighbours(message, "ps_grounds_quantity")
    ]
    assert values == [37]


@pytest.mark.parametrize(("phrase", "ops", "formula"), [
    ("squares the sum of width and height", ["Plus", "Times"],
     lambda x, y: (x + y) ** 2),
    ("returns the sum of the squares of width and height", ["Plus", "Times"],
     lambda x, y: x ** 2 + y ** 2),
    ("returns the square of width minus the square of height", ["Minus", "Times"],
     lambda x, y: x ** 2 - y ** 2),
    ("squares the difference of width and height", ["Minus", "Times"],
     lambda x, y: (x - y) ** 2),
    ("returns twice the width plus four times the height", ["Plus", "Times"],
     lambda x, y: 2 * x + 4 * y),
    ("returns the absolute value of the difference of width and height", ["Minus", "Abs"],
     lambda x, y: abs(x - y)),
])
def test_scalar_compositions_use_examples_to_disambiguate_order(phrase, ops, formula):
    rows = [({"width": x, "height": y}, formula(x, y))
            for x, y in [(1, 4), (2, 0), (-2, 3), (7, 2), (-4, -1)]]
    sub, message, goal, result = solve("Write a function shape that " + phrase, rows)
    assert result["status"] == "accepted"
    assert result["enumerate"]["operator_shape"] == "scalar_arithmetic"
    assert result["enumerate"]["ops"] == ops
    assert result["enumerate"]["requested_candidate_budget"] is None
    if "Minus" in ops:
        assert sub.node(message)["attrs"]["ps_orbit_policy"] == "preserve_argument_order"
        assert not sub.node(goal)["attrs"].get("ps_move_rows_added")
    for x, y in [(-7, 8), (9, 5), (2, 2), (1, 0), (0, 2), (0, 0)]:
        assert eval_accepted(sub, result, {"width": x, "height": y}) == formula(x, y)


def test_positional_coefficients_do_not_license_invented_permutations():
    sub, message, goal, result = solve(
        "Write a function price that returns three times the first number "
        "plus twice the second.",
        [({"a": 2, "b": 1}, 8), ({"a": 4, "b": 3}, 18), ({"a": 0, "b": -2}, -4)],
    )
    assert sub.node(message)["attrs"]["ps_orbit_policy"] == "preserve_argument_order"
    assert not sub.node(goal)["attrs"].get("ps_move_rows_added")
    assert set(result["enumerate"]["grounded_constants"]) == {2, 3}
    assert eval_accepted(sub, result, {"a": 1, "b": 2}) == 7


@pytest.mark.parametrize(("phrase", "inputs", "expected"), [
    ("sums the squares of a list", {"items": [3, 4]}, 25),
    ("returns the sum of squares", {"left": 2, "right": 4}, True),
    ("adds a value to a sum", {"left": 2, "right": 4}, 6),
    ("returns the square root of a sum", {"left": 2, "right": 7}, 3),
    ("doubles the sum when positive", {"left": 2, "right": 7}, 18),
])
def test_composition_preserves_other_grammars(phrase, inputs, expected):
    sub, agent = boot()
    message = ps.ingest_spec(sub, agent, "Write a function measure that " + phrase,
                             [{"inputs": inputs, "expected": expected}])
    sub._inner.run_rules(400000)
    assert not sub.node(message)["attrs"].get("ps_enum_ops")
    assert not sub.node(message)["attrs"].get("ps_orbit_policy")


def test_explicit_inventory_precedes_scalar_composition():
    sub, agent = boot()
    message = ps.ingest_spec(
        sub, agent, "Write a function measure that doubles the sum.",
        [({"left": 2, "right": 4}, 12)])
    sub.set_attr(message, "ps_enum_ops", ["Plus"])
    sub._inner.run_rules(400000)
    assert list(sub.node(message)["attrs"]["ps_enum_ops"]) == ["Plus"]
    assert not sub.node(message)["attrs"].get("ps_orbit_policy")


@pytest.mark.parametrize(("phrase", "op", "expected"), [
    ("first entry", "First", lambda xs: xs[0]),
    ("last number", "LastElem", lambda xs: xs[-1]),
    ("position of the greatest number", "IndexOfMax", lambda xs: xs.index(max(xs))),
    ("index of the lowest value", "IndexOfMin", lambda xs: xs.index(min(xs))),
])
def test_order_sensitive_list_requests_survive_permutations_and_ties(phrase, op, expected):
    from itertools import product
    from domains import render_python

    rows = [({"samples": xs}, expected(xs)) for xs in ([3, 4, 8], [5], [2, -3, 7])]
    sub, _, _, result = solve(f"Write a function locate that returns the {phrase} in a list.", rows)
    assert result["status"] == "accepted"
    assert result["enumerate"]["operator_shape"] == "sequence_position"
    assert result["enumerate"]["ops"] == [op]
    render_python.install_python_statement_renderer(sub)
    outcome = render_python.render_program(sub, result["program"])
    assert outcome["ok"], outcome
    scope = {"__builtins__": {"min": min, "max": max, "enumerate": enumerate, "len": len}}
    exec(outcome["source"], scope)
    emitted = scope[outcome["name"]]
    for n in range(5):
        for values in product((-2, 0, 5), repeat=n):
            xs = list(values)
            answer = expected(xs) if xs else None
            assert eval_accepted(sub, result, {"samples": xs}) == answer
            assert emitted(xs) == answer


@pytest.mark.parametrize("phrase", [
    "sum of the first two numbers",
    "last position of the maximum number",
    "first positive item",
    "first and last number",
    "index of the smallest number counting from one",
    "difference between the index of the lowest and the index of the highest value",
])
def test_compound_sequence_queries_do_not_select_simple_projections(phrase):
    sub, agent = boot()
    message = ps.ingest_spec(sub, agent, "Write a function find that returns the " + phrase,
                             [({"values": [7, 2, 4]}, 2)])
    sub._inner.run_rules(400000)
    assert not sub.node(message)["attrs"].get("ps_enum_ops")


@pytest.mark.parametrize("operator, samples, new_input, unseen", [
    ("Min", [(-2, -2), (5, 5), (22, 7)], 53, 13),
    ("Max", [(9, 9), (14, 14), (-2, 7)], 1, 5),
])
def test_single_answer_cannot_supply_its_own_bound(operator, samples, new_input, unseen):
    text = "write a function adjust that transforms a number"
    rows = [({"x": x}, value) for x, value in samples]
    for evidence in (rows, rows + [rows[-1]]):
        sub, _, goal, result = solve(text, evidence)
        assert result["status"] == "gapped"
        assert result["gap_reason"] == "unconfirmed_output_bound"
        assert result["program"] is None
        assert result["enumerate"]["root_operator"] == operator
        assert result["enumerate"]["literal_operands"] == [7]
        assert 7 not in result["enumerate"]["supplied_constants"]
        assert sub.in_neighbours(goal, "about_goal")

    for cue, examples in ((" at seven", rows), (" at 7", rows),
                          ("", rows + [({"x": new_input}, 7)])):
        sub, _, _, result = solve(text + cue, examples)
        assert result["status"] == "accepted"
        assert result["enumerate"]["root_operator"] == operator
        assert eval_accepted(sub, result, {"x": unseen}) == 7


@pytest.mark.parametrize(("phrase", "names", "expected"), [
    ("maximum absolute product of the numbers in each pair",
     {"MaxList", "Abs", "ProdList", "MapList"},
     lambda groups: max((abs(x * y) for x, y in groups), default=0)),
    ("minimum sum of each row", {"MinList", "SumList", "MapList"},
     lambda groups: min(map(sum, groups), default=0)),
    ("largest of the group totals", {"MaxList", "SumList", "MapList"},
     lambda groups: max(map(sum, groups), default=0)),
    ("least product across the pairs", {"MinList", "ProdList", "MapList"},
     lambda groups: min((x * y for x, y in groups), default=0)),
    ("product of the unique numbers in a list", {"SetMap", "ProdList"},
     lambda xs: math.prod(set(xs))),
    ("sum of the distinct numbers in a list", {"SetMap", "SumList"},
     lambda xs: sum(set(xs))),
])
def test_collection_operations_survive_ambiguous_positive_examples(phrase, names, expected):
    from evaluation.repository_coding.synthesis import python_check

    # The training rows alone cannot distinguish taking an absolute value
    # or removing duplicates. Both requirements come from the request.
    if "MapList" in names:
        train = [[(2, 3), (3, 4)], [(3, 8), (1, 2)], [(1, 1), (2, 9)]]
        probes = [[(-2, 3), (1, 4)], [(3, -4), (2, -5)], [(0, -2)], []]
    else:
        train = [[2, 3], [4, 5, 6], [1, 3, 4]]
        probes = [[2, 3, 2], [-5, -3, -3, 2], [0, 0], [1, 1, 1], []]
    sub, _, goal, result = solve(
        "Write a function combine that returns the " + phrase,
        [({"data": xs}, expected(xs)) for xs in train])
    assert result["status"] == "accepted"
    assert result["enumerate"]["operator_shape"] == "collection_reduction"
    assert set(result["enumerate"]["ops"]) == names
    assert sub.node(goal)["attrs"]["ps_enum_composition"] == "map_reduce"
    assert result["enumerate"]["tested"] == 1
    for xs in probes:
        assert eval_accepted(sub, result, {"data": xs}) == expected(xs)
    assert python_check(sub, result, [
        {"inputs": {"data": xs}, "expected": expected(xs)} for xs in probes
    ]) == "passed"


@pytest.mark.parametrize(("phrase", "values"), [
    ("sum and product of unique numbers", [1, 2, 3]),
    ("sum of unique positive numbers", [-2, 3]),
    ("sum of squares of distinct values", [2, 3]),
    ("sum of numbers appearing once", [2, 2, 3]),
    ("sum of distinct numbers", [True, 2]),
    ("maximum and minimum sum of each row", [[1, 2]]),
    ("sum of the minimum in each row", [[1, 2]]),
    ("maximum sum of absolute values in each row", [[1, -2]]),
    ("maximum product of each pair", [[1, "2"]]),
    ("maximum product of each pair", [1, 2, 3]),
])
def test_unsupported_requests_keep_their_existing_grammar(phrase, values):
    sub, agent = boot()
    message = ps.ingest_spec(sub, agent, "Write a function combine that returns the " + phrase,
                             [({"data": values}, 3)])
    sub._inner.run_rules(400000)
    assert not sub.node(message)["attrs"].get("ps_enum_composition")


def test_explicit_inventory_precedes_collection_composition():
    sub, agent = boot()
    message = ps.ingest_spec(
        sub, agent, "Write a function combine that sums distinct numbers.",
        [({"data": [1, 2, 3]}, 6)])
    sub.set_attr(message, "ps_enum_ops", ["SumList"])
    sub._inner.run_rules(400000)
    assert list(sub.node(message)["attrs"]["ps_enum_ops"]) == ["SumList"]
    assert not sub.node(message)["attrs"].get("ps_enum_composition")


def test_a_contradictory_example_cannot_remove_the_distinctness_requirement():
    _, _, _, result = solve(
        "Write a function combine that returns the product of distinct numbers.",
        [({"xs": [1, 2, 2]}, 4), ({"xs": [2, 3, 2]}, 12)])
    assert result["status"] == "gapped"
    assert result["program"] is None
    assert result["enumerate"]["operator_shape"] == "collection_reduction"
