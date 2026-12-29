"""Offline authoring for the graph's example-driven function library."""
from __future__ import annotations

import json
from pathlib import Path

from scripts.gen_binding_transfer_seed import at, bind, choose, concat, get, record
from scripts.track_i_seed_lib import (
    A, And, Append, Count, Eq, Exists, FilterList, Gt, IfThenElse, In, L, Let, MapList, MapSet,
    IndexedMap, Max, Min, Minus, N, Not, Or, Plus, SetT, Slice, Sort, StringConcat, T, Times,
    ToJsonString, Union, V, Vec, productions,
)

SEED = "function_practice"
OUT = Path(__file__).resolve().parents[1] / "seeds" / f"{SEED}.json"
ARITHMETIC = (Plus, Minus, Times, Min, Max)
OPS = tuple(f.__name__ for f in ARITHMETIC)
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
    # Keep native identities. JSON coerces node references to null.
    return Vec(*(A(var, key) for key in (
        "name", "parameters", "examples", "status", "search", "used", "definition", "source",
        "dependencies", "read_root", "expanded", "verification", "reusable")))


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


def input_at(arguments, i):
    return {"type": "DictGet", "dict": get(V("row"), "inputs"), "key": at(arguments, i)}


def verify_source():
    # Verify evaluates the previous Python expression as read back into
    # the graph, including expanded helper bodies, on every old and new
    # observation. Reserve the root name outside the input vocabulary.
    check = {"type": "Verify", "term": {"type": "EvalSubgraph", "node": V("__body")},
             "env": record(**{f"__arg{i}": input_at(A("trial", "parameters"), i) for i in range(3)}),
             "expected": get(V("row"), "output")}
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


# Each projection names one complete call. Keeping source identifiers
# separate from call syntax makes the two namespaces disjoint.
COLUMN_LIMIT = 64
PROBE_LIMIT = 5000
BUDGET = 8000


def arguments(formals):
    # Enumerate positional applications of each prior function to the
    # new arguments. Order and repetitions matter for noncommutative code.
    extensions = MapList(A("trial", "parameters"), "arg", Append(V("args"), V("arg")))
    step = {"type": "Fold", "source": V("prefixes"), "init": Vec(),
            "acc_name": "extended", "var_name": "args",
            "body": concat(V("extended"), extensions)}
    return {"type": "Fold", "source": formals, "init": Vec(Vec()),
            "acc_name": "prefixes", "var_name": "formal", "body": step}


def arithmetic():
    left, right = at(V("args"), 0), at(V("args"), 1)
    symbols = {"Plus": " + ", "Minus": " - ", "Times": " * "}
    cols = []
    for op in OPS:
        if op in symbols:
            expr = StringConcat(L("("), left, L(symbols[op]), right, L(")"))
        else:
            expr = StringConcat(L(op.lower() + "("), left, L(", "), right, L(")"))
        cols.append(record(name=expr, args=V("args"), op=L(op)))
    return {"type": "Fold", "source": arguments(Vec(L(0), L(1))), "init": Vec(),
            "acc_name": "parts", "var_name": "args", "body": concat(V("parts"), Vec(*cols))}


def columns():
    tuples = arguments(A("prior", "parameters"))
    call = StringConcat(A("prior", "name"), L("("), join(V("args"), ", "), L(")"))
    descriptors = MapList(tuples, "args", record(name=call, args=V("args"),
        helper=A("prior", "name"), root=A("prior", "read_root")))
    return {"type": "Fold", "source": A("trial", "pool"), "init": arithmetic(),
            "acc_name": "calls", "var_name": "prior",
            "body": Slice(concat(V("calls"), descriptors), L(0), L(COLUMN_LIMIT))}


def projected():
    # All calls and comparisons happen in the native graph. The search
    # sees a call's result on each example as an additional input column.
    op = get(V("column"), "op")
    apply = {"type": "EvalSubgraph", "node": get(V("column"), "root")}
    primitive = choose(*((Eq(op, L(f.__name__)), f(V("__arg0"), V("__arg1")))
                         for f in ARITHMETIC), default=apply)
    value = bind(("args", get(V("column"), "args")),
                 *((f"__arg{i}", input_at(V("args"), i)) for i in range(3)), primitive)
    pair = {"type": "MkDict", "items": [get(V("column"), "name"), value]}
    inputs = {"type": "Fold", "source": V("columns"), "init": get(V("row"), "inputs"),
              "acc_name": "cells", "var_name": "column",
              "body": {"type": "DictMerge", "a": V("cells"), "b": pair}}
    return MapList(A("trial", "examples"), "row", record(inputs=inputs, output=get(V("row"), "output")))


def search(pool, rows, limit, size=5, constants=(-1, 0, 1)):
    return {
        "type": "SynthEnumerate", "examples": rows,
        "ops": concat(MapList(pool, "prior", A("prior", "name")), Vec(*(L(op) for op in OPS))),
        "derived_ops": MapList(pool, "prior", operator()),
        "consts": Vec(*(L(c) for c in constants)),
        "max_size": size, "max_candidates": limit, "saturate_k": 3, "field": "",
    }


def mentions(kind, name):
    mapping = {"type": "MkDict", "items": [name, L("")]}
    altered = {"type": "RewriteTreeNodes", "tree": V("tree"), "type_filter": L(kind),
               "field": L("name"), "value_map": mapping}
    return Not(Eq(V("tree"), altered))


def mixed():
    # Keep a separate reserve for plain arithmetic. A library can be
    # irrelevant even when all its entries have passed their own checks.
    pool, rows = A("trial", "pool"), A("trial", "examples")
    refs = FilterList(V("columns"), "col", mentions("Var", get(V("col"), "name")))
    referenced = MapList(refs, "col", record(name=get(V("col"), "name"), helper=get(V("col"), "helper")))
    result = record(
        **{k: get(V("attempt"), k) for k in ("found", "halt_reason", "term", "size", "term_str")},
        columns=IfThenElse(V("success"), referenced, Vec()), projected=Count(V("columns")),
        probe=get(V("probe"), "tested"), reserve=V("additional"),
        tested=Plus(get(V("probe"), "tested"), V("additional")))
    # The engine accepts static limits. When the smaller grammar ran
    # to completion early, allow three quarters, less the projection cost.
    backup = IfThenElse(Gt(get(V("probe"), "tested"), L(BUDGET // 4)),
                        search(Vec(), rows, BUDGET - PROBE_LIMIT - COLUMN_LIMIT),
                        search(Vec(), rows, BUDGET * 3 // 4 - COLUMN_LIMIT))
    first = search(pool, projected(), PROBE_LIMIT, size=3, constants=())
    return bind(
        ("columns", columns()),
        ("probe", first),
        ("success", Eq(get(V("probe"), "found"), L(True))),
        ("attempt", IfThenElse(V("success"), V("probe"), backup)),
        ("additional", IfThenElse(V("success"), L(0), get(V("attempt"), "tested"))),
        ("tree", {"type": "FromJsonString", "text": get(V("attempt"), "term")}), result)


def solve():
    # A verified implementation is a better witness than an attempted
    # rediscovery. The reviewed code must still have all its dependencies.
    checks = A("trial", "verification")
    unchanged = And(present(checks), Eq(Count(get(checks, "failed")), L(0)),
                    Not(Exists(A("old", "used"), "helper", Not(In(V("helper"), A("trial", "pool"))))))
    retained = record(found=L(True), halt_reason=L("verified"), tested=L(0),
                      projected=L(0), probe=L(0), reserve=L(0), columns=get(V("prior"), "columns"),
                      size=get(V("prior"), "size"), term=get(V("prior"), "term"),
                      term_str=get(V("prior"), "term_str"))
    return Let("old", A("trial", "previous"), IfThenElse(
        unchanged, Let("prior", A("old", "search"), retained), mixed()))


def result(key):
    return get(A("trial", "search"), key)


def used_helpers():
    # Check structural dependence. A coincidentally matching substring
    # in the name of another function is not a reference.
    tree = {"type": "FromJsonString", "text": result("term")}
    projected_use = Exists(result("columns"), "col",
                           Eq(get(V("col"), "helper"), A("prior", "name")))
    used = Or(mentions("Call", A("prior", "name")), projected_use)
    return IfThenElse(Eq(result("halt_reason"), L("verified")),
        Let("old", A("trial", "previous"), A("old", "used")),
        Let("tree", tree, FilterList(A("trial", "pool"), "prior", used)))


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
    body = {"type": "FromJsonString", "text": A("trial", "expanded")}
    reusable = And(Eq(A("trial", "status"), L("confirmed")),
                   Let("op", get(body, "type"), Or(*(Eq(V("op"), L(op)) for op in OPS))))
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
    return {"id": SEED, "version": "1.3.0", "depends_on": [],
            "description": "Learn arithmetic expressions from examples and use stable solutions in new searches.",
            "productions": grammar, "rules": list(rules())}


if __name__ == "__main__":
    OUT.write_text(json.dumps(build_seed(), ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
