#!/usr/bin/env python3
"""Generate graph-native quantity/operator grounding for synthesis.

The graph decides which held operator shape a request evokes and which held
number words it grounds.  ``domains.prog_synthesis`` only transcribes those
facts into the already-existing ``SynthEnumerate{ops,consts}`` interface.
"""
from __future__ import annotations

import json
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "seeds" / "program_synthesis_grounding.json"


def V(name):
    return {"type": "Var", "name": name}


def L(value):
    return {"type": "Lit", "value": value}


def A(node, key):
    return {"type": "Attr", "node": V(node), "key": key}


def neighbours(node, edge):
    return {
        "type": "Neighbours",
        "node": V(node),
        "edge_type": edge,
        "any_type": False,
    }


def filter_(source, var, predicate):
    return {
        "type": "Filter",
        "source": source,
        "var_name": var,
        "predicate": predicate,
    }


def count(source):
    return {"type": "Count", "source": source}


def in_(member, container):
    return {"type": "In", "member": member, "container": container}


def eq(a, b):
    return {"type": "Eq", "a": a, "b": b}


def gte(a, b):
    return {"type": "Gte", "a": a, "b": b}


def not_(arg):
    return {"type": "Not", "arg": arg}


def and_(*items):
    return {"type": "And", "items": list(items)}


def exists(source, var, predicate):
    return {
        "type": "Exists",
        "source": source,
        "var_name": var,
        "predicate": predicate,
    }


def term(value):
    return {"__term__": value}


def trigger_score(shape, token):
    return count(filter_(
        A(shape, "trigger_tokens"),
        token,
        in_(V(token), A("message", "ps_tokens")),
    ))


def eligible_shapes():
    return filter_(
        neighbours("agent", "has_synthesis_operator_shape"),
        "shape",
        gte(
            trigger_score("shape", "shape_token"),
            A("shape", "minimum_trigger_matches"),
        ),
    )


def selected_shape():
    return {
        "type": "ArgminUnique",
        "source": eligible_shapes(),
        "var_name": "candidate_shape",
        "value": {"type": "Neg",
                  "arg": trigger_score("candidate_shape", "candidate_token")},
        "default": None,
    }


NUMBER_WORDS = (
    "zero", "one", "two", "three", "four", "five", "six", "seven",
    "eight", "nine", "ten", "eleven", "twelve",
)

# Counts implied by arithmetic words. These enter a scalar search only
# when the request also binds a compatible operator inventory.
IMPLIED_QUANTITIES = {
    "successor": 1, "predecessor": 1,
    "twice": 2, "double": 2, "doubles": 2, "half": 2,
    "triple": 3, "triples": 3, "thrice": 3,
}


OPERATOR_SHAPES = (
    {
        "name": "thresholded_greater_branch",
        "trigger_tokens": [
            "MORE", "GREATER", "EXCEEDS", "ABOVE", "THAN", "TIMES",
            "THRESHOLD", "WHEN", "OTHERWISE", "ELSE",
        ],
        "minimum_trigger_matches": 5,
        "ops": ["Times", "Gt", "IfThenElse"],
        "description": "scaled or direct greater-than gate with two outcomes",
    },
    {
        "name": "thresholded_lower_branch",
        "trigger_tokens": [
            "LESS", "BELOW", "UNDER", "THAN", "TIMES", "THRESHOLD",
            "WHEN", "OTHERWISE", "ELSE",
        ],
        "minimum_trigger_matches": 5,
        "ops": ["Times", "Lt", "IfThenElse"],
        "description": "scaled or direct less-than gate with two outcomes",
    },
)


# An operation can have several names. Count the matching operations once
# each, never the mentions. The order of the nodes is the search order.
ARITHMETIC_LEXEMES = {
    "Plus": ["ADD", "ADDS", "ADDED", "ADDING", "PLUS", "SUM", "SUCCESSOR"],
    "Minus": ["SUBTRACT", "SUBTRACTS", "SUBTRACTED", "SUBTRACTING", "MINUS",
              "DIFFERENCE", "PREDECESSOR"],
    "Times": ["MULTIPLY", "MULTIPLIES", "MULTIPLIED", "PRODUCT", "TIMES",
              "TWICE", "DOUBLE", "DOUBLES", "TRIPLE", "TRIPLES", "THRICE", "SQUARE",
              "SQUARES", "SQUARED", "SQUARING", "CUBE", "CUBED"],
    "Div": ["DIVIDE", "DIVIDES", "DIVIDED", "QUOTIENT", "HALF"],
    "Abs": ["ABSOLUTE", "MAGNITUDE"],
}

COLLECTION_LEXEMES = {
    "SetMap": ["UNIQUE", "DISTINCT", "DEDUPLICATED"],
    "MapList": ["PAIR", "PAIRS", "ROW", "ROWS", "GROUP", "GROUPS", "TUPLE",
                "TUPLES", "SUBLIST", "SUBLISTS", "LISTS"],
    "SumList": ["SUM", "SUMS", "TOTAL", "TOTALS", "ADD"],
    "ProdList": ["PRODUCT", "PRODUCTS", "MULTIPLY"],
    "Abs": ["ABSOLUTE", "MAGNITUDE", "MAGNITUDES"],
    "MaxList": ["MAXIMUM", "MAX", "LARGEST", "GREATEST", "HIGHEST", "BIGGEST"],
    "MinList": ["MINIMUM", "MIN", "SMALLEST", "LEAST", "LOWEST"],
}


def collection_rule():
    """Select one reduction after deduplication or two across nested sequences."""
    operations = filter_(
        neighbours("agent", "has_synthesis_collection_lexeme"), "op",
        exists(A("op", "trigger_tokens"), "cue",
               in_(V("cue"), A("message", "ps_surface_tokens"))),
    )
    names = {"type": "MapList", "source": operations,
             "var_name": "op", "value": A("op", "name")}

    def has(name):
        return in_(L(name), V("operators"))

    # Preserve the scope of "minimum sum" versus "sum of minima".
    # Recover cue order from the surface, independently of seed node IDs.
    def cue_for(*op_names):
        return exists(operations, "lexeme", and_(
            in_(A("lexeme", "name"), L(list(op_names))),
            in_(V("word"), A("lexeme", "trigger_tokens")),
        ))

    ordered = {"type": "FilterList", "source": A("message", "ps_surface_tokens"),
               "var_name": "word",
               "predicate": cue_for("MinList", "MaxList", "Abs", "SumList", "ProdList")}

    def cue_at(index, *op_names):
        return {"type": "Let", "name": "word",
                "value": {"type": "IndexAt", "seq": ordered, "index": L(index)},
                "body": cue_for(*op_names)}

    # Require a single aggregate. Extra operations, including references
    # to both extremes, keep the ordinary grammar available.
    distinct = and_(eq(A("message", "ps_numeric_sequence_rows"), L(1)),
                    has("SetMap"), eq(count(V("operators")), L(2)))
    grouped = and_(eq(A("message", "ps_numeric_group_rows"), L(1)),
                   has("MapList"), not_(has("SetMap")),
                   not_(eq(has("MaxList"), has("MinList"))),
                   cue_at(0, "MaxList", "MinList"),
                   eq(has("Abs"), cue_at(1, "Abs")))
    shape = {"type": "Let", "name": "operators", "value": names,
             "body": and_(not_(eq(has("SumList"), has("ProdList"))),
                          {"type": "Or", "items": [distinct, grouped]})}
    outside = ["AVERAGE", "MEAN", "DIFFERENCE", "SUBTRACT", "DIVIDE", "QUOTIENT",
               "SQUARE", "SQUARES", "SQUARED", "ROOT", "MODULO",
               "ODD", "EVEN", "NEGATIVE", "POSITIVE",
               "FIRST", "LAST", "EXCEPT", "EXCLUDING", "IF", "WHEN", "INDEX",
               "POSITION", "ONCE", "FREQUENCY", "REPEATED", "SUBARRAY", "SUBSEQUENCE"]
    return {
        "name": "ps_compose_collection_operators",
        "area": "program_synthesis", "latency_class": "background",
        "match": [["agent", "received", "message"]],
        "where": and_(
            eq(A("message", "ps_write_request"), L(1)),
            not_(eq(A("message", "ps_operator_shape_selected"), L(1))),
            eq(A("message", "ps_enum_ops"), L(None)),
            eq(count(eligible_shapes()), L(0)),
            not_(exists(A("message", "ps_surface_tokens"), "word",
                        in_(V("word"), L(outside)))),
            shape,
        ),
        "effects": [
            ["set_attr", "message", "ps_enum_ops", term(names)],
            ["set_attr", "message", "ps_enum_operator_shape", "collection_reduction"],
            ["set_attr", "message", "ps_enum_composition", "map_reduce"],
            ["set_attr", "message", "ps_enum_base_constants", term(L([]))],
            ["set_attr", "message", "ps_operator_shape_selected", 1],
        ],
    }


def sequence_rules():
    """Keep order-sensitive projections distinct from reductions on values."""
    def has(words):
        return exists(A("message", "ps_surface_tokens"), "cue", in_(V("cue"), L(words)))

    # Lists may be operands in a more complex computation. Keep the general
    # grammar in that case. Index requests use first-witness, zero-based order.
    outside = ["SUM", "PRODUCT", "AVERAGE", "DIFFERENCE", "TOTAL", "SQUARE", "SQUARED",
               "SECOND", "THIRD", "TWO", "THREE", "N", "EVEN", "ODD", "POSITIVE",
               "NEGATIVE", "GREATER", "LESS", "ABOVE", "BELOW", "IF", "WHEN",
               "SORT", "SORTED", "REVERSE", "REVERSED", "DISTINCT", "UNIQUE",
               "OCCURRENCE", "MATCHING", "EXCEPT", "REMOVE", "ONE", "1", "ONE-BASED"]
    largest = ["MAXIMUM", "MAX", "LARGEST", "GREATEST", "HIGHEST", "BIGGEST"]
    smallest = ["MINIMUM", "MIN", "SMALLEST", "LEAST", "LOWEST"]
    position = ["POSITION", "INDEX", "OFFSET"]
    endpoint = ["ITEM", "ELEMENT", "NUMBER", "VALUE", "ENTRY"]
    for op, first, second, exclude in (
        ("First", ["FIRST"], endpoint, ["LAST"] + position + largest + smallest),
        ("LastElem", ["LAST"], endpoint, ["FIRST"] + position + largest + smallest),
        ("IndexOfMax", position, largest, ["LAST"] + smallest),
        ("IndexOfMin", position, smallest, ["LAST"] + largest),
    ):
        yield {
            "name": "ps_sequence_" + op.lower(),
            "area": "program_synthesis",
            "latency_class": "background",
            "match": [["agent", "received", "message"]],
            "where": and_(
                eq(A("message", "ps_write_request"), L(1)),
                eq(A("message", "ps_numeric_sequence_rows"), L(1)),
                not_(eq(A("message", "ps_operator_shape_selected"), L(1))),
                eq(A("message", "ps_enum_ops"), L(None)),
                has(first), has(second), not_(has(outside + exclude)),
            ),
            "effects": [
                ["set_attr", "message", "ps_enum_ops", term(L([op]))],
                ["set_attr", "message", "ps_enum_operator_shape", "sequence_position"],
                ["set_attr", "message", "ps_operator_shape_selected", 1],
            ],
        }


def arithmetic_rule():
    operations = filter_(
        neighbours("agent", "has_synthesis_operator_lexeme"), "op",
        exists(A("op", "trigger_tokens"), "cue",
               in_(V("cue"), A("message", "ps_tokens"))),
    )
    # A scalar subexpression can occur inside a larger operation. Keep
    # the ordinary typed grammar for branches, roots and rounding.
    outside = ["IF", "WHEN", "UNLESS", "OTHERWISE", "ELSE", "ROOT", "ROOTS",
               "ROUND", "ROUNDED", "FLOOR", "CEILING", "REMAINDER", "MODULO",
               "MINIMUM", "MAXIMUM", "SMALLER", "LARGER", "LEAST", "MOST"]
    return {
        "name": "ps_compose_arithmetic_operators",
        "area": "program_synthesis",
        "latency_class": "background",
        "comment": "Use a composite scalar request to constrain enumeration. "
        "Whole-request shapes and explicitly supplied operators take precedence.",
        "match": [["agent", "received", "message"]],
        "where": and_(
            eq(A("message", "ps_write_request"), L(1)),
            eq(A("message", "ps_numeric_rows"), L(1)),
            not_(eq(A("message", "ps_operator_shape_selected"), L(1))),
            eq(A("message", "ps_enum_ops"), L(None)),
            not_(exists(A("message", "ps_surface_tokens"), "word",
                        in_(V("word"), L(outside)))),
            gte(count(operations), L(2)),
            eq(count(eligible_shapes()), L(0)),
        ),
        "effects": [
            ["set_attr", "message", "ps_enum_ops", term({
                "type": "MapList", "source": operations,
                "var_name": "operator", "value": A("operator", "name"),
            })],
            ["set_attr", "message", "ps_enum_operator_shape", "scalar_arithmetic"],
            # No gratuitous constants for a composition of named operations.
            # The enumerator still contributes integral example outputs.
            ["set_attr", "message", "ps_enum_base_constants", term(L([]))],
            # A minus, division or positional qualifier supplies evidence
            # against freely swapping arguments, even when no pair of rows
            # directly contradicts the permutation. Do not manufacture labels.
            ["set_attr", "message", "ps_orbit_policy", term({
                "type": "IfThenElse",
                "cond": {"type": "Or", "items": [
                    exists(operations, "bound_op",
                           eq(A("bound_op", "ordered"), L(1))),
                    exists(A("message", "ps_surface_tokens"), "ordinal",
                           in_(V("ordinal"), L(["FIRST", "SECOND", "THIRD", "FOURTH"]))),
                ]},
                "then": L("preserve_argument_order"),
                "other": L("probe"),
            })],
            ["set_attr", "message", "ps_operator_shape_selected", 1],
        ],
    }


def manifest():
    nodes = []
    edges = []
    local_id = 1
    for shape in OPERATOR_SHAPES:
        nodes.append({
            "local_id": local_id,
            "type": "SynthesisOperatorShape",
            "attrs": shape,
        })
        edges.append({
            "src": {"role": "agent_root"},
            "type": "has_synthesis_operator_shape",
            "tgt": {"local": local_id},
            "attrs": {},
        })
        local_id += 1
    quantities = [(word, value) for value, word in enumerate(NUMBER_WORDS)]
    for word, value in quantities + list(IMPLIED_QUANTITIES.items()):
        nodes.append({
            "local_id": local_id,
            "type": "SynthesisQuantityLexeme",
            "attrs": {
                "token": word.upper(),
                "value": value,
                "source": ("held_number_lexicon" if word in NUMBER_WORDS
                           else "arithmetic_quantity"),
            },
        })
        edges.append({
            "src": {"role": "agent_root"},
            "type": "has_synthesis_quantity_lexeme",
            "tgt": {"local": local_id},
            "attrs": {},
        })
        local_id += 1

    for name, words in ARITHMETIC_LEXEMES.items():
        nodes.append({
            "local_id": local_id,
            "type": "SynthesisOperatorLexeme",
            "attrs": {"name": name, "trigger_tokens": words,
                      "ordered": int(name in {"Minus", "Div"})},
        })
        edges.append({
            "src": {"role": "agent_root"},
            "type": "has_synthesis_operator_lexeme",
            "tgt": {"local": local_id},
            "attrs": {},
        })
        local_id += 1

    for name, words in COLLECTION_LEXEMES.items():
        nodes.append({
            "local_id": local_id,
            "type": "SynthesisOperatorLexeme",
            "attrs": {"name": name, "trigger_tokens": words},
        })
        edges.append({
            "src": {"role": "agent_root"},
            "type": "has_synthesis_collection_lexeme",
            "tgt": {"local": local_id},
            "attrs": {},
        })
        local_id += 1

    quantity_rule = {
        "name": "ps_ground_held_quantity_lexeme",
        "area": "program_synthesis",
        "latency_class": "background",
        "batch": True,
        "comment": "Exact surface-token equality grounds every matching "
        "held number lexeme onto the request. The vocabulary is graph data "
        "and can be taught without changing this rule.",
        "match": [
            ["agent", "received", "message"],
            ["agent", "has_synthesis_quantity_lexeme", "quantity"],
        ],
        "where": and_(
            eq(A("message", "ps_write_request"), L(1)),
            in_(A("quantity", "token"), A("message", "ps_surface_tokens")),
            not_(exists(
                neighbours("message", "ps_grounds_quantity"),
                "held_quantity",
                eq(V("held_quantity"), V("quantity")),
            )),
        ),
        "effects": [[
            "add_edge", "message", "ps_grounds_quantity", "quantity",
        ]],
    }

    shape_rule = {
        "name": "ps_select_synthesis_operator_shape",
        "area": "program_synthesis",
        "latency_class": "background",
        "comment": "Collapse matching held meta-shapes by trigger coverage. "
        "The winning graph node supplies the enumerator's operator inventory; "
        "the adapter only transcribes the decided fact.",
        "match": [["agent", "received", "message"]],
        "where": and_(
            eq(A("message", "ps_write_request"), L(1)),
            not_(eq(A("message", "ps_operator_shape_selected"), L(1))),
            gte(count(eligible_shapes()), L(1)),
        ),
        "effects": [
            ["set_attr", "message", "ps_enum_ops", term({
                "type": "Attr", "node": selected_shape(), "key": "ops",
            })],
            ["set_attr", "message", "ps_enum_operator_shape", term({
                "type": "Attr", "node": selected_shape(), "key": "name",
            })],
            ["set_attr", "message", "ps_operator_shape_selected", 1],
        ],
    }

    return {
        "id": "program_synthesis_grounding",
        "version": "1.3.0",
        "depends_on": ["program_synthesis"],
        "capability_keys": [
            "synthesis_quantity_grounding",
            "synthesis_shape_directed_operator_retrieval",
        ],
        "description": "Graph-native grounding for program synthesis. Held "
        "number lexemes become request quantities; request meta-shape "
        "collapses onto a held operator inventory before SynthEnumerate. "
        "All values and scores are integers.",
        "microtheory": {
            "name": "program_synthesis_grounding",
            "description": "quantity and operator-shape proposal grounding",
        },
        "nodes": nodes,
        "edges": edges,
        "productions": [
            {
                "src": {"type": "Agent", "var": "s"},
                "edge_type": "has_synthesis_operator_shape",
                "tgt": {"type": "SynthesisOperatorShape", "var": "t"},
                "provenance": "seed:program_synthesis_grounding:operator-shape",
            },
            {
                "src": {"type": "Agent", "var": "s"},
                "edge_type": "has_synthesis_operator_lexeme",
                "tgt": {"type": "SynthesisOperatorLexeme", "var": "t"},
                "provenance": "seed:program_synthesis_grounding:operator-lexeme",
            },
            {
                "src": {"type": "Agent", "var": "s"},
                "edge_type": "has_synthesis_collection_lexeme",
                "tgt": {"type": "SynthesisOperatorLexeme", "var": "t"},
                "provenance": "seed:program_synthesis_grounding:collection-lexeme",
            },
            {
                "src": {"type": "Agent", "var": "s"},
                "edge_type": "has_synthesis_quantity_lexeme",
                "tgt": {"type": "SynthesisQuantityLexeme", "var": "t"},
                "provenance": "seed:program_synthesis_grounding:quantity-lexeme",
            },
            {
                "src": {"type": "Message", "var": "s"},
                "edge_type": "ps_grounds_quantity",
                "tgt": {"type": "SynthesisQuantityLexeme", "var": "t"},
                "provenance": "seed:program_synthesis_grounding:grounds-quantity",
            },
            {
                "src": {"type": "Message", "var": "s"},
                "edge_type": "ps_grounds_quantity",
                "tgt": {"type": "SynthesisQuantity", "var": "t"},
                "provenance": "seed:program_synthesis_grounding:explicit-quantity",
            },
        ],
        "rules": [quantity_rule, shape_rule, arithmetic_rule(), *sequence_rules(),
                  collection_rule()],
        "reflexes": [],
    }


if __name__ == "__main__":
    OUT.write_text(json.dumps(manifest(), indent=2) + "\n", encoding="utf-8")
    print(f"wrote {OUT}")
