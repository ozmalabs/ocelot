"""Offline rule for asking about direct callers with missing or uninformative test evidence."""
from scripts import practice_checks as feedback, practice_sequences as series
from scripts.practice_effects import present
from scripts.practice_seed_lib import at, bind, get, record
from scripts.track_i_seed_lib import (
    A, And, Count, Eq, Exists, FilterList, IfThenElse, In, L, MapList, MapSet, N, Not, Pick, Sort, T, V, Vec,
)


def questions():
    # The parser reports each declaration separately. Only compare
    # names with one plain definition in each version.
    def declaration(version, name):
        rows = {"type": "DictGet", "dict": A("review", version), "key": name}
        return bind(("rows", rows), ("row", at(V("rows"), 0)),
                    IfThenElse(And(Eq(Count(V("rows")), L(1)), Eq(get(V("row"), "plain"), L(True))),
                               get(V("row"), "body"), L(None)))

    caller, target = (get(V("call"), key) for key in ("caller", "target"))
    line = get(V("call"), "line")
    wanted = And(Eq(get(V("call"), "local"), L(False)), Not(Eq(caller, target)),
                 present(V("old")), present(V("new")), Not(Eq(V("old"), V("new"))),
                 present(V("user")), Eq(V("user"), declaration("revised", caller)))
    relevant = bind(("old", declaration("original", target)), ("new", declaration("revised", target)),
                    ("user", declaration("original", caller)), wanted)

    # Only the parent is traced. A method that hit this line and was
    # green in both versions provides no outcome contrast for the call.
    check = get(V("trace"), "check")
    observed = FilterList(A("review", "traces"), "trace", And(
        Eq(get(V("trace"), "path"), get(at(feedback.BEFORE, 0), "path")),
        In(check, V("checks")), In(line, get(V("trace"), "lines"))))
    covered = Sort(MapList(MapSet(observed, "trace", check), "name", V("name")))
    point = record(caller=caller, target=target, line=line, column=get(V("call"), "column"))
    locations = MapList(FilterList(A("review", "calls"), "call", relevant),
                        "call", record(point=point, checks=covered))
    checks = get(V("place"), "checks")
    point = get(V("place"), "point")
    missed = Eq(Count(checks), L(0))
    unchanged = And(In(V("test"), get(V("parent"), "passed")), In(V("test"), get(V("final"), "passed")))
    passing = And(Not(missed), Not(Exists(checks, "test", Not(unchanged))))
    advice = {"type": "DictMerge", "a": point, "b": record(checks=checks)}
    return bind(("locations", locations), record(status=L("observed"),
        sites=MapList(FilterList(V("locations"), "place", missed), "place", point),
        passing_only=MapList(FilterList(V("locations"), "place", passing), "place", advice)))


def rule():
    multiple = In(V("request"), N("agent", "checks_sequence"))
    earliest = get(at(series.HISTORY, 0), "request")
    receipt = A("request", "receipt")
    whole = And(Eq(A("series", "confirmed"), series.CONFIRMED),
                Eq(receipt, Vec(series.CONFIRMED, feedback.RENDER)))
    single = And(In(V("practice"), N("agent", "practises_binding")),
                 In(V("request"), N("practice", "binding_request")), Eq(receipt, feedback.RECEIPT))
    verified = And(Eq(A("request", "owner"), V("agent")), Eq(A("request", "outcome"), L("preview")),
                   IfThenElse(multiple, whole, single), present(V("parent")),
                   Eq(V("parent"), A("review", "observation")),
                   Eq(get(V("parent"), "sources"), feedback.BEFORE),
                   Eq(get(V("final"), "sources"), feedback.AFTER),
                   Eq(get(V("parent"), "suite_sha256"), get(V("final"), "suite_sha256")),
                   Eq(V("checks"), feedback.names(V("final"))),
                   Eq(Count(get(V("final"), "failed")), L(0)),
                   Eq(A("review", "before"), feedback.BEFORE), Eq(A("review", "after"), feedback.AFTER))
    report = IfThenElse(verified, questions(), record(status=L("stale"), sites=Vec(), passing_only=Vec()))
    return {
        "name": "binding_check_callers", "match": [["agent", "inspects_calls", "review"]],
        "where": And(Eq(A("review", "owner"), V("agent")), Not(present(A("review", "result")))),
        "effects": [["set_attr", "review", "result", T(bind(
            ("request", A("review", "request")), ("series", V("request")),
            ("practice", A("request", "lesson")), ("pattern", Pick(N("request", "used_binding_pattern"))),
            ("first", IfThenElse(multiple, earliest, V("request"))),
            ("trial", Pick(N("first", "checks_effect"))), ("parent", A("trial", "original")),
            ("checks", feedback.names(V("parent"))),
            ("final", IfThenElse(multiple, series.FINAL, get(feedback.EFFECT, "candidate"))), report))]],
    }
