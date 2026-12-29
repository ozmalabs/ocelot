"""Offline authoring for the graph's example-driven function library."""
from __future__ import annotations

import json
from pathlib import Path

from scripts.gen_binding_transfer_seed import bind, choose, concat, get, record
from scripts.track_i_seed_lib import (
    A, And, Count, Eq, Exists, FilterList, Gt, IfThenElse, In, L, Let, MapList, MapSet,
    IndexedMap, N, Not, Or, SetT, Sort, StringConcat, T, ToJsonString, Union, V, Vec, productions,
)

SEED = "function_practice"
OUT = Path(__file__).resolve().parents[1] / "seeds" / f"{SEED}.json"
OPS = ("Plus", "Minus", "Times", "Min", "Max")
STUDIES = N("agent", "practises_function")
MATCH = [["agent", "practises_function", "study"], ["study", "function_trial", "trial"]]
ACTIVE = A("study", "current")


def present(term):
    return Not(Eq(term, L(None)))


def distinct(rows):
    return Count(MapSet(rows, "row", get(V("row"), "inputs")))


def seal(var):
    # A restored or amended node has to justify its current expression,
    # labels, spelling and admission status together.
    return ToJsonString(Vec(*(A(var, key) for key in (
        "name", "parameters", "examples", "status", "search", "used", "definition", "source",
        "dependencies", "expanded", "verification", "reusable"))))


def bound(study, trial):
    return And(In(V(trial), N(study, "function_trial")),
               Eq(A(trial, "study"), V(study)),
               Eq(A(trial, "owner"), V("agent")),
               Eq(A(study, "name"), A(trial, "name")),
               Eq(A(study, "parameters"), A(trial, "parameters")),
               Eq(A(trial, "seal"), seal(trial)))


def live(trial):
    # A changed or withdrawn prerequisite retires dependent operators too.
    return Let("origin", A(trial, "study"),
               And(In(V("origin"), STUDIES), Eq(A("origin", "owner"), V("agent")),
                   Eq(A("origin", "current"), V(trial)), Eq(A(trial, "reusable"), L(True)),
                   Not(In(A(trial, "name"), A("study", "parameters"))),
                   bound("origin", trial)))


def registrations():
    # Pool membership is local to this agent. Reject names shadowed by
    # the new signature. Stable order makes search independent of set order.
    admitted = Let("prior", A("other", "current"),
                   And(present(V("prior")), Eq(A("prior", "study"), V("other")), live("prior"),
                       Not(Exists(A("prior", "dependencies"), "dep", Not(live("dep"))))))
    eligible = FilterList(STUDIES, "other",
        And(Not(Eq(V("other"), V("study"))), Eq(A("other", "owner"), V("agent")),
            admitted))
    return Sort(MapList(eligible, "other", A("other", "current")))


def collect():
    previous = V("previous")
    duplicate = Exists(STUDIES, "peer", And(
        Not(Eq(V("peer"), V("study"))), present(A("peer", "current")),
        Eq(A("peer", "name"), A("study", "name"))))
    # An example with a previously seen input can contradict, but
    # repeating the same pair must never qualify as a fresh check.
    conflict = Gt(Count(MapSet(V("all"), "row", V("row"))), V("distinct"))
    invalid = choose(
        (duplicate, L("name_in_use")),
        (And(present(previous), Not(bound("study", "previous"))), L("stale_trial")),
        (conflict, L("contradictory_examples")),
        (Not(Gt(V("distinct"), L(1))), L("need_distinct_examples")),
        (And(present(previous), Not(Gt(V("distinct"), distinct(A("previous", "examples"))))),
         L("need_new_input")),
        default=L("ready"))
    return bind(
        ("previous", ACTIVE),
        ("all", IfThenElse(present(previous), concat(A("previous", "examples"), A("trial", "new")),
                           A("trial", "new"))),
        ("distinct", distinct(V("all"))),
        record(examples=V("all"), status=invalid))


def verify_source():
    # Verify evaluates the previous Python expression as read back into
    # the graph, including expanded helper bodies, on every old and new
    # observation. Reserve the root name outside the input vocabulary.
    check = {"type": "Verify", "term": {"type": "EvalSubgraph", "node": V("__body")},
             "env": get(V("row"), "inputs"), "expected": get(V("row"), "output")}
    outcomes = IndexedMap(A("trial", "examples"), "row", "i", IfThenElse(check, L(None), V("i")))
    failed = FilterList(outcomes, "failure", present(V("failure")))
    return Let("old", A("trial", "previous"), IfThenElse(
        And(present(A("trial", "read_root")), Eq(A("old", "source"), A("trial", "read_source"))),
        Let("__body", A("trial", "read_root"),
            record(count=Count(A("trial", "examples")), failed=failed)), L(None)))


def operator():
    # A derived operator accepts primitive trees. The read-back holds
    # that tree even when the emitted source itself called other helpers.
    params = MapList(A("prior", "parameters"), "p", record(name=V("p"), pool=L("general")))
    tree = {"type": "FromJsonString", "text": A("prior", "expanded")}
    return ToJsonString(record(name=A("prior", "name"), params=params, extra_cost=L(0), template=tree))


def search():
    pool = A("trial", "pool")
    return {
        "type": "SynthEnumerate", "examples": A("trial", "examples"),
        "ops": concat(MapList(pool, "prior", A("prior", "name")), Vec(*(L(op) for op in OPS))),
        "derived_ops": MapList(pool, "prior", operator()),
        # Keep zero and the two signs. Every extra leaf multiplies the
        # search cost in higher arities. The engine may add observed constants.
        "consts": Vec(L(-1), L(0), L(1)),
        "max_size": 5, "max_candidates": 8000, "saturate_k": 3, "field": "",
    }


def solve():
    # A verified implementation is a better witness than an attempted
    # rediscovery. The reviewed code must still have all its dependencies.
    checks = A("trial", "verification")
    unchanged = And(present(checks), Eq(Count(get(checks, "failed")), L(0)),
                    Not(Exists(A("old", "used"), "helper", Not(In(V("helper"), A("trial", "pool"))))))
    retained = record(found=L(True), halt_reason=L("verified"), tested=L(0),
                      size=get(V("prior"), "size"), term=get(V("prior"), "term"),
                      term_str=get(V("prior"), "term_str"))
    return Let("old", A("trial", "previous"), IfThenElse(
        unchanged, Let("prior", A("old", "search"), retained), search()))


def result(key):
    return get(A("trial", "search"), key)


def used_helpers():
    # Check structural dependence. A coincidentally matching substring
    # in the name of another function is not a reference.
    tree = {"type": "FromJsonString", "text": result("term")}
    mapping = {"type": "MkDict", "items": [A("prior", "name"), L("")]}
    altered = {"type": "RewriteTreeNodes", "tree": V("tree"), "type_filter": L("Call"),
               "field": L("name"), "value_map": mapping}
    return Let("tree", tree, FilterList(A("trial", "pool"), "prior", Not(Eq(V("tree"), altered))))


def dependencies():
    inherited = MapSet(A("helper", "dependencies"), "dep", V("dep"))
    all_used = {"type": "Fold", "source": A("trial", "used"), "init": SetT(),
                "acc_name": "needed", "var_name": "helper",
                "body": Union(V("needed"), Union(SetT(V("helper")), inherited))}
    return Sort(MapList(all_used, "dep", V("dep")))


def join(items, separator):
    return {"type": "Fold", "source": items, "init": L(""), "var_name": "item",
            "acc_name": "text", "body": IfThenElse(Eq(V("text"), L("")), V("item"),
                StringConcat(V("text"), L(separator), V("item")))}


def definition():
    # The existing native display for this finite operator vocabulary
    # is also Python expression syntax. All names come from validated I/O.
    return StringConcat(L("def "), A("trial", "name"), L("("), join(A("trial", "parameters"), ", "),
                        L("):\n    return "), result("term_str"), L("\n"))


def status():
    previous = A("trial", "previous")
    same = And(Eq(result("term"), get(A("old", "search"), "term")),
               Eq(A("trial", "used"), A("old", "used")))
    return choose(
        (Not(Eq(A("trial", "input_status"), L("ready"))), A("trial", "input_status")),
        (Not(Eq(result("found"), L(True))), L("unresolved")),
        (Not(present(previous)), L("draft")),
        default=Let("old", previous, choose(
            (Not(present(get(A("old", "search"), "term"))), L("draft")),
            (Not(present(A("trial", "verification"))), L("unverified")),
            (Gt(Count(get(A("trial", "verification"), "failed")), L(0)), L("revised")),
            (same, L("confirmed")), default=L("revised"))))


def rule(name, phase, following, assignments):
    return {
        "name": name, "match": MATCH,
        "where": And(Eq(A("study", "owner"), V("agent")), Eq(A("trial", "owner"), V("agent")),
                     Eq(A("trial", "phase"), L(phase))),
        "effects": [["set_attr", node, attr, T(term)] for node, attr, term in assignments]
                   + [["set_attr", "trial", "phase", following]],
    }


def rules():
    yield rule("function_collect", "supplied", "collected", [
        ("trial", "study", V("study")),
        ("trial", "name", A("study", "name")),
        ("trial", "parameters", A("study", "parameters")),
        ("trial", "previous", ACTIVE),
        ("trial", "specification", collect()),
        ("trial", "input_status", get(A("trial", "specification"), "status")),
        ("trial", "examples", get(A("trial", "specification"), "examples")),
        ("trial", "specification", L(None)),
        ("trial", "verification", verify_source()),
    ])
    ready = Eq(A("trial", "input_status"), L("ready"))
    found = Eq(result("found"), L(True))
    yield rule("function_search", "collected", "searched", [
        ("trial", "pool", IfThenElse(ready, registrations(), Vec())),
        ("trial", "offered", MapList(A("trial", "pool"), "prior", A("prior", "name"))),
        ("trial", "search", IfThenElse(ready, solve(), L(None))),
        ("trial", "used", IfThenElse(found, used_helpers(), Vec())),
        ("trial", "dependencies", dependencies()),
        ("trial", "called", MapList(A("trial", "used"), "prior", A("prior", "name"))),
    ])
    definitions = MapList(A("trial", "dependencies"), "prior", A("prior", "definition"))
    reusable = And(Eq(A("trial", "status"), L("confirmed")), Gt(result("size"), L(1)))
    adopt = Or(ready, In(A("trial", "input_status"), Vec(L("need_distinct_examples"),
                                                          L("contradictory_examples"))))
    yield rule("function_release", "searched", "complete", [
        ("trial", "status", status()),
        ("trial", "reusable", reusable),
        ("trial", "definition", IfThenElse(found, definition(), L(""))),
        ("trial", "source", join(concat(definitions, Vec(A("trial", "definition"))), "\n")),
        ("trial", "seal", seal("trial")),
        ("study", "current", IfThenElse(adopt, V("trial"), ACTIVE)),
    ])


def build_seed():
    grammar = productions(SEED, [
        ("Agent", "practises_function", "FunctionPractice"),
        ("FunctionPractice", "function_trial", "FunctionTrial"),
    ])
    for edge in grammar:
        owner = V("src") if edge["src"]["type"] == "Agent" else A("src", "owner")
        edge["where"] = Eq(owner, A("tgt", "owner"))
    return {"id": SEED, "version": "1.2.0", "depends_on": [],
            "description": "Learn arithmetic expressions from examples and use stable solutions in new searches.",
            "productions": grammar, "rules": list(rules())}


if __name__ == "__main__":
    OUT.write_text(json.dumps(build_seed(), ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
