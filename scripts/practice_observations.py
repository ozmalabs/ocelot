"""Offline rule definitions for locating a persistent loss in ordered observations."""
from scripts.practice_seed_lib import at, bind, choose, get, record
from scripts.track_i_seed_lib import (
    A, And, Count, Div, Eq, Exists, FilterList, Gt, IfThenElse, IndexedMap, L, Let,
    MapList, MapSet, Minus, Not, Or, Plus, Slice, T, V, Vec,
)


def present(value):
    return Not(Eq(value, L(None)))


RUNS = A("request", "runs")
FINDING = A("request", "finding")
TRACED = Eq(A("request", "traced"), L(True))
OBSERVING = Or(TRACED, present(RUNS), present(FINDING))
EVIDENCE = Vec(RUNS, FINDING, *(A("request", k) for k in (
    "lesson", "owner", "document", "cases", "instruction", "contexts", "subjects",
    "groups", "reservations", "environments", "counts")))
READY = Or(Not(OBSERVING), And(TRACED, present(RUNS), present(FINDING), Eq(A("request", "basis"), EVIDENCE)))


def inspect_run():
    # One persistent loss between the last known match and the first
    # known mismatch. A later recovery would violate this assumption.
    expected = get(V("step"), "expected")
    match = Eq(expected, get(V("step"), "actual"))
    points = IndexedMap(get(V("run"), "steps"), "step", "i",
                        record(index=get(V("step"), "index"), order=V("i"),
                               seen=present(expected), match=match))
    seen, same = get(V("p"), "seen"), get(V("p"), "match")
    good = FilterList(V("points"), "p", And(seen, same))
    bad = FilterList(V("points"), "p", And(seen, Not(same)))
    first = get(at(V("bad"), 0), "order")
    last = get(at(V("good"), Minus(Count(V("good")), L(1))), "order")
    site = get(V("p"), "index")
    repeated = Not(Eq(Count(V("points")), Count(MapSet(V("points"), "p", site))))
    window = Slice(V("points"), V("start"), Plus(V("end"), L(1)))
    return bind(
        ("points", points), ("good", good), ("bad", bad),
        ("start", IfThenElse(Gt(Count(V("good")), L(0)), Plus(last, L(1)), L(0))),
        ("end", first), ("failed", Gt(Count(V("bad")), L(0))),
        record(name=get(V("run"), "name"), failed=V("failed"), revisit=repeated,
               recovered=And(V("failed"), Gt(V("start"), V("end"))),
               interval=IfThenElse(V("failed"), window, V("points"))))


def locate():
    # Intersect the windows before looking at proposed edits. Ignoring
    # locations the agent cannot edit would bias the diagnosis.
    failed = get(V("r"), "failed")
    window = get(V("r"), "interval")
    index = get(V("p"), "index")
    common = Not(Exists(V("failures"), "r", Not(Exists(window, "other",
                        Eq(get(V("other"), "index"), index)))))
    first = at(V("failures"), 0)
    possible = FilterList(get(first, "interval"), "p", common)
    protected = Exists(V("observed"), "r", And(Not(failed),
                       Exists(window, "p", Eq(index, at(V("sites"), 0)))))
    middle = at(V("candidates"), Div(Minus(Count(V("candidates")), L(1)), L(2)))
    ask = record(run=get(first, "name"), step=Plus(get(middle, "order"), L(1)), index=get(middle, "index"))

    def result(status, **fields):
        return record(status=L(status), failed=MapList(V("failures"), "r", get(V("r"), "name")),
                      sites=V("sites"), **fields)

    return bind(
        ("observed", MapList(RUNS, "run", inspect_run())),
        ("failures", FilterList(V("observed"), "r", failed)),
        ("candidates", possible), ("sites", MapList(V("candidates"), "p", index)),
        choose((Exists(V("observed"), "r", get(V("r"), "revisit")), result("repeated_site")),
               (Exists(V("observed"), "r", get(V("r"), "recovered")), result("recovered")),
               (Eq(Count(V("failures")), L(0)), result("all_pass")),
               (Eq(Count(V("sites")), L(0)), result("incompatible_runs")),
               (Gt(Count(V("sites")), L(1)), result("need_reading", question=ask)),
               (protected, result("protected_site")), default=result("located")))


def rule():
    return {
        "name": "binding_locate_loss",
        "match": [["agent", "practises_binding", "practice"], ["practice", "binding_request", "request"]],
        "where": And(TRACED, present(RUNS), Eq(A("request", "status"), L("pending")),
                     Eq(A("request", "owner"), V("agent")), Eq(A("practice", "owner"), V("agent")),
                     Eq(A("request", "lesson"), V("practice")), Not(present(FINDING)),
                     Not(present(A("request", "basis")))),
        "effects": [["set_attr", "request", "finding", T(locate())],
                    ["set_attr", "request", "basis", T(EVIDENCE)]],
    }


def select():
    # Only a normal prediction or a supported proposal waiting for a
    # location can be used. Never grant a rename or bypass a conflict.
    target = at(get(FINDING, "sites"), 0)
    answer = V("a")
    status = get(answer, "status")
    offered = get(answer, "proposal")
    choice = IfThenElse(Eq(status, L("select_site")), offered, answer)
    allow = And(Eq(get(FINDING, "status"), L("located")),
                Eq(A("request", "status"), L("supported")), Eq(A("pattern", "method"), L("instruction")),
                Eq(A("request", "overlap"), L(False)), Eq(Count(A("request", "possible_results")), L(0)),
                Eq(V("i"), target), Not(present(get(answer, "rename"))),
                Eq(get(V("chosen"), "status"), L("prediction")))
    return IndexedMap(A("request", "answers"), "a", "i", Let("chosen", choice,
                      IfThenElse(allow, V("chosen"), record(status=L("outside_pattern")))))
