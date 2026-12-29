"""Offline rule for asking about direct callers absent from parent observations."""
from scripts import practice_checks as feedback, practice_sequences as series
from scripts.practice_effects import present
from scripts.practice_seed_lib import at, bind, get, record
from scripts.track_i_seed_lib import (
    A, And, Count, Eq, Exists, FilterList, IfThenElse, In, L, MapList, N, Not, Pick, T, V, Vec,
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
    ran = Exists(A("review", "traces"), "trace", And(
        Eq(get(V("trace"), "path"), get(at(feedback.BEFORE, 0), "path")),
        In(get(V("trace"), "check"), V("checks")), In(line, get(V("trace"), "lines"))))
    wanted = And(Eq(get(V("call"), "local"), L(False)), Not(Eq(caller, target)),
                 present(V("old")), present(V("new")), Not(Eq(V("old"), V("new"))),
                 present(V("user")), Eq(V("user"), declaration("revised", caller)), Not(ran))
    relevant = bind(("old", declaration("original", target)), ("new", declaration("revised", target)),
                    ("user", declaration("original", caller)), wanted)
    sites = FilterList(A("review", "calls"), "call", relevant)
    return MapList(sites, "call", record(caller=caller, target=target, line=line, column=get(V("call"), "column")))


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
                   Eq(A("review", "before"), feedback.BEFORE), Eq(A("review", "after"), feedback.AFTER))
    report = IfThenElse(verified, record(status=L("observed"), sites=questions()),
                        record(status=L("stale"), sites=Vec()))
    return {
        "name": "binding_check_callers", "match": [["agent", "inspects_calls", "review"]],
        "where": And(Eq(A("review", "owner"), V("agent")), Not(present(A("review", "result")))),
        "effects": [["set_attr", "review", "result", T(bind(
            ("request", A("review", "request")), ("series", V("request")),
            ("practice", A("request", "lesson")), ("pattern", Pick(N("request", "used_binding_pattern"))),
            ("first", IfThenElse(multiple, earliest, V("request"))),
            ("trial", Pick(N("first", "checks_effect"))), ("parent", A("trial", "original")),
            ("checks", feedback.names(V("parent"))), report))]],
    }
