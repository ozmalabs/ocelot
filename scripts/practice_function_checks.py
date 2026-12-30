"""Offline graph terms for comparing every compatible collection program on a supplied suite."""
from scripts import practice_collections as collections
from scripts.practice_seed_lib import at, bind, choose, compare_outcomes, concat, get, outcome_names, record
from scripts.track_i_seed_lib import (
    A, And, Count, Eq, FilterList, Gt, IfThenElse, In, IndexedMap, L, Let, MapList,
    Minus, Not, Or, Plus, Slice, T, V, Vec, ZipWith,
)


REQUESTED = Eq(A("trial", "test_requested"), L(True))
EXPERIMENTS = get(A("trial", "selection"), "experiments")
ITEMS = get(EXPERIMENTS, "items")
RUNS = A("trial", "runs")
SITE = A("trial", "site")
CHECKS = A("trial", "checks")
REASON = get(CHECKS, "status")


def plan():
    # Begin and end on the unmodified source. A repeat with a changed
    # result invalidates the comparison, even if another candidate wins.
    forward = concat(Vec(L(None)), MapList(ITEMS, "item", get(V("item"), "inline")))
    backward = IndexedMap(V("forward"), "p", "i", at(V("forward"), Minus(Count(V("forward")), Plus(V("i"), L(1)))))
    return Let("forward", forward, concat(V("forward"), backward))


def evidence():
    return Vec(*(A("trial", key) for key in (
        "study", "previous", "name", "parameters", "examples", "collection", "site", "baseline",
        "selection", "search", "input_status", "test_requested", "plan")))


def consistent(*, grouped):
    row = at(RUNS, V("i"))
    other = at(RUNS, Minus(Count(RUNS), Plus(V("i"), L(1))))
    source = record(path=get(SITE, "path"), sha256=get(V("row"), "sha256"))
    report = get(V("row"), "report")
    files = get(report, "sources")
    parent = V("parent")
    # Check the digests of the actual bytes supplied for each run and
    # every named outcome. Identical source must have identical results.
    actual = get(V("row"), "inline")
    same = Eq(actual, V("inline"))
    if grouped:
        # Compare each text value directly. The same Python spelling
        # can be represented by a native slice or a whole string.
        aligned = ZipWith(actual, V("inline"), "left", "right", Eq(V("left"), V("right")))
        same = IfThenElse(Eq(V("inline"), L(None)), same,
                          And(Eq(Count(actual), Count(V("inline"))), Not(In(L(False), aligned))))
    valid = And(Eq(V("row"), other), same,
                Eq(Count(files), L(1)), Eq(at(files, 0), source),
                Eq(get(report, "suite_sha256"), get(parent, "suite_sha256")),
                Eq(outcome_names(report), outcome_names(parent)),
                Or(Not(Eq(get(V("row"), "sha256"), get(SITE, "sha256"))), Eq(report, parent)))
    agreements = IndexedMap(A("trial", "plan"), "inline", "i", Let("row", row, valid))
    return And(Eq(A("trial", "plan"), plan()), Eq(Count(RUNS), Count(A("trial", "plan"))),
               Eq(get(at(RUNS, 0), "sha256"), get(SITE, "sha256")), Not(In(L(False), agreements)))


def assess(*, grouped=False):
    diff = compare_outcomes(V("parent"), get(V("run"), "report"))
    outcomes = IndexedMap(Slice(RUNS, L(1), Plus(L(1), Count(ITEMS))), "run", "i",
                          record(index=V("i"), inline=get(V("run"), "inline"), sha256=get(V("run"), "sha256"), change=diff))
    passed = In(get(get(V("outcome"), "change"), "status"), Vec(L("improved"), L("preservation_only")))
    admitted = FilterList(V("outcomes"), "outcome", passed)
    status = choose((Eq(Count(V("passed")), L(0)), L("conflict")),
                    (Eq(Count(V("passed")), L(1)), L("selected")), default=L("ambiguous"))
    decision = bind(
        ("outcomes", outcomes), ("passed", admitted),
        record(status=status, suite_sha256=get(V("parent"), "suite_sha256"), runs=Count(RUNS),
               tests=Count(outcome_names(V("parent"))), outcomes=V("outcomes"),
               surviving=MapList(V("passed"), "match", get(V("match"), "index"))))
    return Let("parent", get(at(RUNS, 0), "report"),
               IfThenElse(consistent(grouped=grouped), decision, record(status=L("inconsistent"), runs=Count(RUNS))))


def resolve(menu):
    # Preserve the original match count. Only surviving programs may vote
    # on the next question. A passing check never manufactures a label.
    fits = MapList(get(CHECKS, "surviving"), "position", at(ITEMS, V("position")))
    unique = Eq(REASON, L("selected"))
    term = get(V("winner"), "term")
    old = A("trial", "search")
    return bind(
        ("fits", fits), ("inputs", get(EXPERIMENTS, "inputs")),
        ("winner", IfThenElse(unique, at(V("fits"), 0), L(None))),
        record(search=record(tested=get(old, "tested"), matches=get(old, "matches"), found=unique,
                             halt_reason=REASON, term=term, term_str=term),
               projection=get(V("winner"), "projection"), inline=get(V("winner"), "inline"),
               question=IfThenElse(Eq(REASON, L("ambiguous")), collections.question(menu, L(0)), L(None))))


def comparison_rule(rule, menu, current):
    intact = And(REQUESTED, Eq(A("trial", "check_evidence"), evidence()), Eq(A("trial", "previous"), current))
    return rule("function_compare", "measured", "searched", [
        ("trial", "checks", IfThenElse(intact, assess(), record(status=L("stale")))),
        ("trial", "input_status", choose(
            (Eq(REASON, L("stale")), L("stale_trial")),
            (Eq(REASON, L("inconsistent")), L("inconsistent_checks")),
            (Eq(REASON, L("conflict")), L("failed_checks")), default=A("trial", "input_status"))),
        ("trial", "selection", resolve(menu)),
        ("trial", "search", get(A("trial", "selection"), "search")),
        *(("trial", key, L(None)) for key in ("runs", "plan", "check_evidence")),
    ])


def route(grouped):
    return T(choose((grouped, L("grouped")), (Gt(Count(ITEMS), L(0)), L("checking")), default=L("searched")))


def improved():
    change = get(get(V("candidate"), "change"), "status")
    statuses = MapList(get(CHECKS, "outcomes"), "candidate", change)
    return And(Eq(REASON, L("selected")), In(L("improved"), statuses))
