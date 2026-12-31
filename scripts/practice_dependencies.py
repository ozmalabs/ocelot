"""Graph terms for following one rejection into a measured forwarding target."""
from scripts import practice_completion as words, practice_keywords as calls
from scripts.practice_checks import present
from scripts.practice_seed_lib import at, bind, get, record
from scripts.track_i_seed_lib import (
    A, And, Count, Eq, Exists, FilterList, Gt, IfThenElse, In, L, Let, Minus,
    N, Not, Or, Plus, Sort, T, V, Vec,
)


PROBE = A("comparison", "probe")
READINGS = A("comparison", "intermediate_readings")
REVISED = A("comparison", "intermediate_declarations")
LINK = A("comparison", "dependency")
BUDGET = A("comparison", "budget")
COST = get(A("comparison", "reservation"), "cost")
FAILED = Eq(get(A("comparison", "outcome"), "status"), L("no_match"))
FIRST = calls.FIRST


def attempt():
    # The first comparison has already checked the measurement and
    # its repetition. Ask to inspect only a single unsuccessful version.
    tried = FilterList(A("comparison", "results"), "utterance", Gt(Count(words.ATTEMPTS), L(0)))
    location = get(words.PLAN, "location")
    receiver = get(get(location, "forwarding"), "receiver")
    entry = A("comparison", "argument")
    original = get(at(A("comparison", "coverage_readings"), 0), "parent")
    tested = get(A("request", "effect"), "tested")
    sha = get(at(tested, 0), "sha256")
    failed = get(at(tested, 0), "failed")
    # Forwarding the default can expose the same rejection for an
    # old caller too. Never exchange a resolved failure for another.
    remains = Not(Exists(get(original, "failed"), "label", Not(In(V("label"), failed))))
    unique = And(Eq(Count(V("tried")), L(1)), Eq(Count(words.ATTEMPTS), L(2)),
                 Eq(Count(tested), L(1)), Eq(Count(get(at(tested, 0), "group")), L(1)),
                 remains,
                 present(sha), Not(Eq(sha, get(A("comparison", "source"), "sha256"))),
                 Eq(get(location, "owner"), Vec(get(entry, "name"), get(entry, "line"))),
                 present(receiver), Not(Eq(receiver, get(entry, "name"))))
    command = record(sha256=sha, receiver=receiver, entry=entry, failed=failed, cost=Plus(COST, L(2)), order=Vec(sha, sha),
                     lesson=A("request", "lesson"), instruction=A("request", "instruction"), cue=V("utterance"))
    return bind(("tried", tried), ("utterance", at(V("tried"), 0)), ("request", at(words.ATTEMPTS, 0)),
                IfThenElse(unique, command, L(None)))


def dependency():
    # A change in the first function may move a later declaration.
    # Check the live code object at its revised line, then join back
    # to exactly one identical signature in the original module.
    entry, name = get(PROBE, "entry"), get(PROBE, "receiver")
    path, key = get(entry, "path"), get(entry, "keyword")
    source = record(path=path, sha256=get(PROBE, "sha256"))
    before = get(at(A("comparison", "coverage_readings"), 0), "parent")
    named = Eq(get(V("defn"), "name"), name)
    members = FilterList(calls.DECLARATIONS, "defn", named)
    updated = at(FilterList(REVISED, "defn", named), 0)
    same = And(*(Eq(get(V("member"), k), get(V("updated"), k)) for k in (*calls.SIGNATURE, "decorated")))
    # Every extra failure needs a full rejection, with the original
    # suite, the same failing methods as the actual attempted version
    # and all remaining methods still passing.
    failed = get(PROBE, "failed")
    passed = FilterList(get(before, "passed"), "label", Not(In(V("label"), failed)))
    known = Or(In(V("label"), get(before, "failed")), In(V("label"), get(before, "passed")))
    stable = And(Eq(get(V("parent"), "failed"), failed), Eq(get(V("parent"), "passed"), passed),
                 Eq(get(V("parent"), "suite_sha256"), get(before, "suite_sha256")),
                 Not(Exists(failed, "label", Not(known))),
                 Or(Eq(failed, get(before, "failed")), Not(present(get(V("next_call"), "unpacked")))))
    right = And(Eq(get(V("next_call"), "name"), name), Eq(get(V("next_call"), "path"), path),
                Eq(get(V("next_call"), "keyword"), key), Eq(Count(V("members")), L(1)), same, stable)
    owners = Sort(Vec(Vec(get(entry, "name"), get(entry, "line")), Vec(name, get(V("member"), "line"))))
    pair = record(path=path, keyword=key, owners=owners)
    link = record(argument=pair, observed=V("next_call"), evidence=PROBE)
    answer = bind(("next_call", calls.agreed(REVISED)), ("members", members), ("member", at(V("members"), 0)),
                  ("updated", updated), IfThenElse(right, link, L(None)))
    return words.with_traces(source, READINGS, answer)


def basis():
    return Vec(A("comparison", "evidence"), A("comparison", "coverage_readings"), A("comparison", "scope"),
               A("comparison", "reservation"), A("comparison", "results"), A("comparison", "outcome"),
               A("comparison", "argument"), PROBE, REVISED, READINGS, LINK)


def authorized():
    # A second comparison can use the shared original readings only
    # for the named pair, on the original file and with the unspent budget.
    parent = V("first")
    current = Let("comparison", parent, basis())
    equal = And(*(Eq(A("comparison", k), A("first", k))
                  for k in ("owner", "source", "language", "declarations", "catalog", "coverage_readings")))
    previous = And(In(parent, N("agent", "compares_lessons")), Eq(A("first", "next_comparison"), V("comparison")),
                   Eq(A("comparison", "basis"), current), equal, calls.REQUESTED, Not(calls.JOINT), Not(calls.FOLLOW),
                   present(A("first", "dependency")),
                   Eq(BUDGET, Let("comparison", parent, Minus(BUDGET, COST))))
    return Or(Not(present(FIRST)), Let("first", FIRST, previous))


def repeats_intermediate(outcome, first_still_valid):
    # Keep the first lesson or carry its exact approved region into
    # the second plan. Each pass must reproduce the earlier failure
    # at the same bytes, even when the second instruction differs.
    chosen = at(A("comparison", "results"), get(V("decision"), "chosen"))
    target = get(V("proof"), "sha256")
    trial = And(Eq(get(V("row"), "sha256"), target), Eq(Count(get(V("row"), "group")), L(1)),
                Eq(get(V("row"), "failed"), get(V("proof"), "failed")))
    same = And(Eq(A("request", "lesson"), get(V("proof"), "lesson")),
               Eq(A("request", "instruction"), get(V("proof"), "instruction")))
    bundle = get(words.PLAN, "region")
    carried = get(A("earlier", "word_plan"), "region")
    mixed = And(Not(Eq(A("request", "lesson"), get(V("proof"), "lesson"))),
                Eq(get(bundle, "phrase"), A("request", "instruction")),
                Eq(get(carried, "phrase"), get(V("proof"), "instruction")),
                In(carried, get(bundle, "members")))
    repeated = And(Or(same, mixed), Exists(get(A("request", "effect"), "tested"), "row", trial))
    current = And(first_still_valid, Eq(PROBE, attempt()))
    check = bind(("first", FIRST), ("proof", A("first", "probe")), ("earlier", get(V("proof"), "cue")),
                 ("utterance", chosen),
                 And(Let("comparison", V("first"), current), Eq(Count(words.ATTEMPTS), L(2)),
                     Not(Exists(words.ATTEMPTS, "request", Not(repeated)))))
    needed = And(present(FIRST), present(get(V("decision"), "chosen")))
    return Let("decision", outcome, IfThenElse(And(needed, Not(check)), record(status=L("inconsistent")), V("decision")))


def rules(match, owner, intact):
    phase = A("comparison", "phase")
    allowed = And(calls.FOLLOW, calls.REQUESTED, Not(calls.JOINT), Not(present(FIRST)))
    short = Gt(get(PROBE, "cost"), BUDGET)
    yield {
        "name": "binding_inspect_failed_version", "match": match,
        "where": And(owner, allowed, Eq(phase, L("consider_call"))),
        "effects": [
            ["set_attr", "comparison", "probe", T(IfThenElse(FAILED, attempt(), L(None)))],
            ["set_attr", "comparison", "phase",
             T(IfThenElse(And(present(PROBE), Not(short)), L("inspect"), L("complete")))],
            ["set_attr", "comparison", "outcome", T(IfThenElse(And(present(PROBE), short),
                record(status=L("over_budget")), A("comparison", "outcome")))],
        ],
    }
    yield {
        "name": "binding_identify_next_call", "match": match,
        "where": And(owner, allowed, Eq(phase, L("traced"))),
        "effects": [
            ["set_attr", "comparison", "dependency", T(IfThenElse(
                And(intact, FAILED, present(PROBE), Eq(PROBE, attempt()), Not(short)), dependency(), L(None)))],
            ["set_attr", "comparison", "phase", T(IfThenElse(present(LINK), L("follow"), L("complete")))],
        ],
    }
    yield {
        "name": "binding_compare_dependent_edits", "match": match,
        "where": And(owner, allowed, Eq(phase, L("follow")), present(LINK)),
        "effects": [
            ["add_node", "next", "BindingComparison", {
                "owner": T(V("agent")), "previous_comparison": T(V("comparison")), "phase": "requested",
                "basis": T(basis()), "budget": T(Minus(BUDGET, COST)), "rejected_keyword": True,
                **{k: T(A("comparison", k)) for k in ("language", "source", "declarations", "coverage_readings")}}],
            ["add_edge", "agent", "compares_lessons", "next", {}],
            ["set_attr", "comparison", "next_comparison", T(V("next"))],
            ["set_attr", "comparison", "phase", "complete"],
        ],
    }
