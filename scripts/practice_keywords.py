"""Graph terms for learning from a direct Python call that did not enter its target."""
from scripts.practice_checks import present
from scripts.practice_seed_lib import at, bind, get, record
from scripts.track_i_seed_lib import (
    A, And, Count, Eq, Exists, FilterList, Gt, IfThenElse, In, IndexedMap, L, Let, Lte, MapList, MapSet, Minus,
    Not, Or, Slice, Sort, V, Vec,
)


REQUESTED = Eq(A("comparison", "rejected_keyword"), L(True))
JOINT = Eq(A("comparison", "joint_keyword"), L(True))
FOLLOW = Eq(A("comparison", "follow_keyword"), L(True))
FIRST = A("comparison", "previous_comparison")
DECLARATIONS = A("comparison", "declarations")
ARGUMENT = Let("survey", A("utterance", "comparison"),
               IfThenElse(present(V("survey")), get(A("survey", "scope"), "argument"), L(None)))


SIGNATURE = ("formal", "positional", "defaults", "positional_only", "named_defaults", "variadic")


def rejection(declarations, observation):
    # Join the runtime object with a unique unwrapped module definition.
    call = V("call")
    name, line = get(call, "name"), get(call, "line")
    definitions = FilterList(declarations, "definition", Eq(get(V("definition"), "name"), name))
    keys = ("line", *SIGNATURE)
    exact = And(Eq(Count(V("definitions")), L(1)), Eq(get(call, "qualified"), name),
                Not(get(V("declaration"), "decorated")),
                *(Eq(get(V("declaration"), k), get(call, k)) for k in keys))
    # Only the unknown keyword may be out of place. Every required
    # parameter must already be bound exactly once by the other arguments.
    formal, keywords = get(call, "formal"), get(call, "keywords")
    n, provided = get(call, "positional"), get(call, "supplied")
    mandatory = Slice(formal, provided, Minus(n, get(call, "defaults")))
    assigned = Slice(formal, L(0), provided)
    named = Slice(formal, n, L(None))
    missing = Not(In(V("key"), keywords))
    acceptable = And(Eq(get(call, "error"), L("TypeError")), Eq(get(call, "positional_only"), L(0)),
                     Not(get(call, "variadic")), Lte(provided, n),
                     Eq(Count(keywords), Count(MapSet(keywords, "key", V("key")))),
                     Not(Exists(keywords, "key", In(V("key"), assigned))),
                     Not(Exists(mandatory, "key", missing)),
                     Not(Exists(named, "key", And(missing, Not(In(V("key"), get(call, "named_defaults")))))))
    extra = FilterList(keywords, "key", Not(In(V("key"), formal)))
    answer = record(path=get(V("failure"), "path"), name=name, line=line, keyword=at(V("extra"), 0))
    # An expanded call can constrain the function, never the argument.
    # It is inadmissible without a separate complete rejection.
    partial = And(FOLLOW, Eq(get(call, "error"), L("TypeError")), Eq(get(call, "positional_only"), L(0)),
                  Not(get(call, "variadic")))
    site = record(path=get(V("failure"), "path"), name=name, line=line, unpacked=get(V("failure"), "check"))
    full = Let("extra", extra, IfThenElse(And(acceptable, Eq(Count(V("extra")), L(1))), answer, L(None)))
    result = IfThenElse(Eq(get(call, "unpacked"), L(True)), IfThenElse(partial, site, L(None)), full)
    verified = bind(("definitions", definitions), ("declaration", at(V("definitions"), 0)),
                    IfThenElse(exact, result, L(None)))
    return Let("call", observation, IfThenElse(present(call), verified, L(None)))


def method_rejection(declarations):
    # An assertion after several subtests is still an obligation for
    # the final version. Only the preceding verified calls can identify
    # a target. Require them all to point to the same declaration.
    events = get(V("failure"), "events")
    event = V("event")
    trace = get(event, "call")
    verified = rejection(declarations, trace)
    final = And(Eq(V("index"), Minus(Count(events), L(1))), Not(get(event, "subtest")),
                Eq(get(event, "error"), L("AssertionError")), Not(present(trace)))
    same = And(Eq(get(event, "subtest"), L(True)), Eq(get(event, "error"), L("TypeError")),
               Eq(verified, V("initial")))
    consistent = And(Not(get(event, "foreign")), Or(final, same))
    readings = IndexedMap(events, "event", "index", consistent)
    initial = rejection(declarations, get(at(events, 0), "call"))
    multi = Let("initial", initial, IfThenElse(And(present(V("initial")), Not(In(L(False), readings))),
                                              V("initial"), L(None)))
    return IfThenElse(present(events), multi, rejection(declarations, get(V("failure"), "call")))


def agreed(declarations=DECLARATIONS):
    # Even in follow mode, one verified keyword is indispensable.
    # A failure without metadata, or a call at another declaration,
    # must block the comparison. Retain the names of all partial checks.
    report = V("report")
    known = FilterList(V("reports"), "report", present(get(report, "keyword")))
    first = V("witness")
    partial = present(get(report, "unpacked"))
    same = And(FOLLOW, partial, *(Eq(get(report, k), get(first, k)) for k in ("path", "name", "line")))
    equal = Not(Exists(V("reports"), "report", Not(Or(Eq(report, first), same))))
    path, key = get(first, "path"), get(first, "keyword")
    targets = MapSet(V("reports"), "report", Vec(get(report, "name"), get(report, "line")))
    related = And(Eq(get(report, "path"), path), Eq(get(report, "keyword"), key))
    # A second rejection is the only evidence for adding a site.
    # Repeated failures of one function do not identify another one.
    multiple = And(Eq(Count(V("targets")), L(2)), Not(Exists(V("reports"), "report", Not(related))))
    both = record(path=path, keyword=key, owners=Sort(MapList(V("targets"), "target", V("target"))))
    paired = Let("targets", targets, IfThenElse(multiple, both, L(None)))
    labels = MapList(FilterList(V("reports"), "report", partial), "report", get(report, "unpacked"))
    constrained = record(path=path, name=get(first, "name"), line=get(first, "line"), keyword=key, unpacked=labels)
    direct = IfThenElse(Exists(V("reports"), "report", partial), constrained, first)
    answer = IfThenElse(JOINT, paired, IfThenElse(equal, direct, L(None)))
    ready = And(Gt(Count(V("failed")), L(0)), V("stable"), V("complete"), present(first))
    return bind(("reports", MapList(V("failures"), "failure", method_rejection(declarations))),
                ("witness", at(known, 0)), IfThenElse(ready, answer, L(None)))


def output_only():
    return FilterList(V("roles"), "role", Eq(Count(get(V("role"), "inputs")), L(0)))


def supplies_argument(learned):
    # One new instruction word must name a parameter with a default
    # AND occur in the body. Merely accepting a keyword is insufficient.
    marks = learned("result_groups")
    index = V("position")
    start, end, kind = (at(V("mark"), i) for i in range(3))
    parameter = And(In(kind, Vec(L("default_parameter"), L("typed_default_parameter"))), Eq(start, index))
    # A keyword label or an attribute suffix can have the requested
    # spelling without referring to the newly declared local.
    label = Or(And(Eq(kind, L("keyword_argument")), Eq(start, index)),
               And(Eq(kind, L("attribute")), Eq(Minus(end, L(1)), index)))
    body = And(Eq(kind, L("block")), Lte(start, index), Gt(end, index))
    consumes = And(Eq(at(at(learned("after"), index), 0), L("python/function_definition/*/identifier")),
                   Exists(marks, "mark", body), Not(Exists(marks, "mark", label)))
    uses = get(at(V("fresh"), 0), "outputs")
    return Let("fresh", output_only(),
               And(Eq(A("practice", "unit"), L("function_definition/*")), Eq(Count(V("fresh")), L(1)),
                   Or(present(learned("forwarding")),
                      And(Exists(uses, "position", Exists(marks, "mark", parameter)),
                          Exists(uses, "position", consumes)))))


def owns(owner):
    targets = get(V("argument"), "owners")
    expected = Vec(get(V("argument"), "name"), get(V("argument"), "line"))
    return IfThenElse(present(targets), In(owner, targets), Eq(owner, expected))


def declared_here(region):
    return Let("argument", ARGUMENT, And(Eq(get(V("argument"), "path"), get(region, "path")),
                                         owns(get(region, "owner"))))
