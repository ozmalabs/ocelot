"""Author the binding_transfer seed. All learning and prediction run in the graph."""
from __future__ import annotations

import json
from pathlib import Path

from scripts.track_i_seed_lib import (
    A, And, Count, Covers, Eq, Exists, FilterList, Gt, IfThenElse, IndexAt,
    IndexedMap, L, Let, MapList, MapSet, N, Not, PAntiUnifyWitness, Pick, Sort,
    SetT, T, ToJsonString, V, Vec, productions,
)

SEED = "binding_transfer"
OUT = Path(__file__).resolve().parents[1] / "seeds" / f"{SEED}.json"
WILD = Vec(L("·?·"))
PRACTICE = ["agent", "practises_binding", "practice"]
MEMORY = ["practice", "has_binding_pattern", "pattern"]
EXAMPLES = N("practice", "binding_example")
OWNER = Eq(A("practice", "owner"), V("agent"))


def proof():
    # An edge may be removed or an observation amended while the lesson
    # stays live. A count cannot identify the evidence for a prediction.
    return MapSet(EXAMPLES, "ex",
                  Vec(V("ex"), ToJsonString(Vec(A("ex", "before"), A("ex", "after")))))


CURRENT = Eq(proof(), A("pattern", "evidence"))


def at(seq, index):
    return IndexAt(seq, L(index) if isinstance(index, int) else index)


def record(**fields):
    return {"type": "MkDict", "items": [part for key, value in fields.items()
                                         for part in (L(key), value)]}


def choose(*branches, default):
    term = default
    for condition, value in reversed(branches):
        term = IfThenElse(condition, value, term)
    return term


def layout(fields):
    return MapList(fields, "field", at(V("field"), 0))


def signature(fields):
    return Vec(Vec(L("field_order"), layout(fields)))


def values(fields):
    return MapList(fields, "field", at(V("field"), 1))


def constant(field):
    return Not(Eq(at(field, 1), WILD))


def uniform(side):
    return Eq(Count(MapSet(EXAMPLES, "ex", layout(A("ex", side)))), L(1))


def columns(side):
    # A witness maps each varying path (field index, value index) to the
    # original filler. Project only the varying fields. Do not store the
    # ephemeral path-keyed dictionaries or assume any traversal order.
    paths = {"type": "DictItems", "seq": at(at(V(side), 1), 0)}
    return MapList(paths, "kv", at(at(V("kv"), 0), 0))


def sources(inputs, index, side):
    """Positions with the same typed value in every demonstration."""
    return FilterList(inputs, "src", Not(Exists(EXAMPLES, "ex",
        Not(Eq(at(A("ex", "before"), V("src")), at(A("ex", side), index))))))


def induce():
    # A map entry is a set of possible sources, never a tie broken by order.
    # Preserve equality constraints on inputs even when a value disappears.
    groups = MapSet(V("ids"), "pos", sources(V("ids"), V("pos"), "before"))
    aliases = Let("ids", columns("left"), Sort(FilterList(
        groups, "related", Gt(Count(V("related")), L(1)))))
    routes = Let("ids", columns("left"),
                 IndexedMap(at(V("right"), 0), "dest", "pos",
                     IfThenElse(constant(V("dest")), Vec(),
                                sources(V("ids"), V("pos"), "after"))))
    return Let("left", PAntiUnifyWitness(MapList(EXAMPLES, "ex", A("ex", "before"))),
               Let("right", PAntiUnifyWitness(MapList(EXAMPLES, "ex", A("ex", "after"))),
                   record(before=at(V("left"), 0), after=at(V("right"), 0),
                          aliases=aliases, routes=routes)))


def learned(key):
    return {"type": "DictGet", "dict": A("pattern", "relation"), "key": L(key)}


def render(fields):
    return IndexedMap(learned("after"), "cell", "pos",
        IfThenElse(constant(V("cell")), V("cell"),
                   at(fields, at(at(learned("routes"), V("pos")), 0))))


def disagreements(fields):
    return FilterList(learned("aliases"), "group",
        Gt(Count(MapSet(V("group"), "pos", at(fields, V("pos")))), L(1)))


def replay():
    # Refuse a relation that cannot reconstruct every demonstration.
    missing = Exists(IndexedMap(learned("after"), "cell", "pos",
                         And(Not(constant(V("cell"))),
                             Eq(Count(at(learned("routes"), V("pos"))), L(0)))),
                     "absent", V("absent"))
    return choose(
        (Exists(EXAMPLES, "ex", Exists(EXAMPLES, "other",
            And(Eq(A("ex", "before"), A("other", "before")),
                Not(Eq(A("ex", "after"), A("other", "after")))))),
         L("contradictory_examples")),
        (Not(Gt(Count(MapSet(EXAMPLES, "ex", A("ex", "before"))), L(1))),
         L("need_distinct_examples")),
        (Not(And(uniform("before"), uniform("after"))), L("inconsistent_layout")),
        (missing, L("unbound_output")),
        (Exists(EXAMPLES, "ex", Not(And(Covers(learned("before"), A("ex", "before")),
                       Eq(render(A("ex", "before")), A("ex", "after"))))),
         L("replay_failed")), default=L("supported"))


def predict():
    # Scope the decoder to this practice. A different activity in the same
    # agent may have the very same field order and a different response.
    recognized = Eq({"type": "ShapeDecode", "goal": signature(V("case")),
                     "codebook_type": "BindingPattern",
                     "codebook_scope": SetT(A("pattern", "name")),
                     "max_steps": 1, "field": "covered_count"}, L(1))
    candidate = Let("output", render(V("case")),
                    IfThenElse(Eq(V("case"), V("output")), record(status=L("unchanged")),
                               record(status=L("prediction"), output=V("output"))))
    return IfThenElse(
        And(recognized, Covers(values(learned("before")), values(V("case")))),
        Let("divergent", disagreements(V("case")),
            IfThenElse(Gt(Count(V("divergent")), L(0)),
                       record(status=L("need_contrast"), positions=V("divergent")),
                       candidate)),
        record(status=L("outside_pattern")))


def messages(status, field):
    answer = V("answer")
    indexed = IndexedMap(A("request", "answers"), "answer", "i",
        IfThenElse(Eq({"type": "DictGet", "dict": answer, "key": L("status")}, L(status)),
                   record(index=V("i"), **{field: {"type": "DictGet", "dict": answer,
                                                   "key": L(field)}}), L(None)))
    return FilterList(indexed, "message", Not(Eq(V("message"), L(None))))


def rules():
    observed = signature(A("ex", "before"))
    example = IfThenElse(uniform("before"), Let("ex", Pick(EXAMPLES), observed), Vec())
    yield {
        "name": "binding_induce", "match": [PRACTICE],
        "where": And(OWNER, Not(Exists(N("practice", "has_binding_pattern"), "pattern", CURRENT))),
        "effects": [
            ["add_node", "new", "BindingPattern", {
                "status": "pending", "evidence": T(proof()), "owner": T(V("agent")),
                "signature": T(example),
                "name": T(ToJsonString(Vec({"type": "Str", "value": V("practice")}, example))),
                "relation": T(induce())}],
            ["add_edge", "practice", "has_binding_pattern", "new", {}],
        ],
    }
    yield {
        "name": "binding_replay", "match": [PRACTICE, MEMORY],
        "where": And(OWNER, Eq(A("pattern", "status"), L("pending")), CURRENT),
        "effects": [["set_attr", "pattern", "status", T(replay())]],
    }
    yield {
        "name": "binding_predict",
        "match": [PRACTICE, MEMORY, ["practice", "binding_request", "request"]],
        "where": And(OWNER, Eq(A("request", "status"), L("pending")), CURRENT,
                     Not(Eq(A("pattern", "status"), L("pending")))),
        "effects": [
            ["set_attr", "request", "answers",
             T(IfThenElse(Eq(A("pattern", "status"), L("supported")),
                          MapList(A("request", "cases"), "case", predict()), Vec()))],
            ["set_attr", "request", "status", T(A("pattern", "status"))],
            ["add_edge", "request", "used_binding_pattern", "pattern", {}],
        ],
    }
    yield {
        "name": "binding_report", "match": [["request", "used_binding_pattern", "pattern"]],
        "where": Eq(A("request", "outcome"), L(None)),
        "effects": [
            ["set_attr", "request", "predictions", T(messages("prediction", "output"))],
            ["set_attr", "request", "contrasts", T(messages("need_contrast", "positions"))],
            ["set_attr", "request", "outcome", T(choose(
                (Gt(Count(A("request", "predictions")), L(0)), L("preview")),
                (Gt(Count(A("request", "contrasts")), L(0)), L("needs_clarification")),
                (Eq(A("request", "status"), L("supported")), L("no_change")),
                default=L("needs_clarification")))],
        ],
    }


def build_seed():
    grammar = productions(SEED, [
        ("Agent", "practises_binding", "BindingPractice"),
        ("BindingPractice", "binding_example", "BindingExample"),
        ("BindingPractice", "has_binding_pattern", "BindingPattern"),
        ("BindingPractice", "binding_request", "BindingRequest"),
        ("BindingRequest", "used_binding_pattern", "BindingPattern"),
    ])
    for edge in grammar:
        owner = V("src") if edge["src"]["type"] == "Agent" else A("src", "owner")
        edge["where"] = Eq(owner, A("tgt", "owner"))
    return {
        "id": SEED, "version": "1.0.0", "depends_on": [], "self_load_only": True,
        "description": "Infer shared bindings across paired observations and request contrasts when roles diverge.",
        "productions": grammar,
        "rules": list(rules()),
    }


if __name__ == "__main__":
    OUT.write_text(json.dumps(build_seed(), ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
