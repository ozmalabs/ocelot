"""Observe an insertion and ask about a corresponding run elsewhere. Offline graph terms."""
from scripts.practice_seed_lib import at, bind, choose, get, record
from scripts.track_i_seed_lib import (
    A, And, Append, Count, Covers, Eq, Exists, FilterList, Gt, IfThenElse, In, IndexedMap, L, Let,
    Lte, MapList, MapSet, Minus, Not, Or, Plus, Slice, T, V, Vec, ZipWith,
)

OLD, NEW = A("rows", "original"), A("rows", "working")
TRIGGER = V("insert")
BOUND = V("from_run")
PAIR = V("to_run")
EMPTY = L(None)


def read(key):
    return get(V("binding"), key)


def fields(row):
    return at(row, 1)


def shape(row):
    kinds = MapList(fields(row), "field", at(V("field"), 0))
    return Vec(at(row, 0), kinds)


def runs():
    # Maximal intervals of equal form. An intervening row of any other
    # form ends a run, even when the two sides would agree if it were absent.
    i = V("i")
    sizes = V("shapes")
    boundary = Or(Eq(i, L(0)), Not(Eq(at(sizes, Minus(i, L(1))), V("shape"))))
    starts = IndexedMap(sizes, "shape", "i", IfThenElse(boundary, i, EMPTY))
    limits = Append(Slice(V("starts"), L(1), L(None)), Count(OLD))
    intervals = ZipWith(V("starts"), limits, "a", "b", Vec(V("a"), V("b")))
    return Let("starts", FilterList(starts, "p", Not(Eq(V("p"), EMPTY))), intervals)


def width(run):
    return Minus(at(run, 1), at(run, 0))


def members(run):
    return MapList(Slice(OLD, at(run, 0), at(run, 1)), "row", fields(V("row")))


def counterpart(induced, constant, unbound, render, disagreements, same_fields):
    # Both ends can use different kinds and different numbers of fields.
    # Learn as in a demonstration, but allow no unexplained variable on
    # either side of the correspondence.
    source = get(V("example"), "before")
    destination = get(V("example"), "after")
    used = Exists(read("routes"), "route", In(V("position"), V("route")))
    dropped = IndexedMap(read("before"), "slot", "position",
                         And(Not(constant(V("slot"))), Not(used)))
    replay = same_fields(render(source, across_kinds=True, read=read), destination)
    item = V("addition")
    fits = And(Covers(read("before"), item), Eq(Count(disagreements(item, read=read, across_kinds=True)), L(0)))
    tests = And(Not(unbound(V("binding"))), Not(In(L(True), dropped)),
                Not(Exists(V("training"), "example", Not(replay))),
                Not(Exists(V("additions"), "addition", Not(fits))))
    translated = MapList(V("additions"), "addition", render(item, across_kinds=True, read=read))
    # Both positions are in the working document, after the teacher's edit.
    shift = IfThenElse(Gt(at(PAIR, 0), at(BOUND, 0)), Count(V("additions")), L(0))
    start = Plus(at(PAIR, 0), shift)
    index = Plus(start, Minus(TRIGGER, at(BOUND, 0)))
    result = record(start=start, index=index, output=V("output"), relation=V("binding"))
    different = And(Eq(Count(MapSet(V("output"), "o", V("o"))), Count(V("output"))),
                    Not(Exists(V("output"), "o", In(V("o"), V("destinations")))))
    proposed = Let("output", translated, IfThenElse(different, result, EMPTY))
    trial = Let("binding", induced, IfThenElse(tests, proposed, EMPTY))
    examples = ZipWith(V("sources"), V("destinations"), "in", "out", record(before=V("in"), after=V("out")))
    return bind(("destinations", members(PAIR)), ("training", examples), trial)


def ask(candidate):
    # Count explanations, never rank unrelated destinations by their order.
    size = Count(fields(at(OLD, at(PAIR, 0))))
    same = And(Not(Eq(PAIR, BOUND)), Eq(width(PAIR), width(BOUND)), Gt(size, L(0)))
    peers = FilterList(V("runs"), "to_run", same)
    guesses = MapList(V("peers"), "to_run", candidate)
    valid = FilterList(guesses, "option", Not(Eq(V("option"), EMPTY)))
    offered = record(status=L("review"), source=at(BOUND, 0), position=TRIGGER, count=width(BOUND),
                     proposal=at(V("answers"), 0))
    places = MapList(V("answers"), "option", get(V("option"), "start"))
    decide = choose(
        (Eq(Count(V("answers")), L(0)), record(status=L("no_correspondence"))),
        (Gt(Count(V("answers")), L(1)), record(status=L("multiple_destinations"), starts=places)),
        default=offered)
    fresh = And(Eq(Count(MapSet(V("sources"), "row", V("row"))), width(BOUND)),
                Eq(Count(MapSet(V("additions"), "row", V("row"))), Count(V("additions"))),
                Not(Exists(V("additions"), "row", In(V("row"), V("sources")))))
    return bind(
        ("sources", members(BOUND)), ("peers", peers),
        choose((Not(fresh), record(status=L("duplicate"))),
               (Gt(Count(V("peers")), L(64)), record(status=L("too_many_runs"))),
               (Exists(V("peers"), "to_run", Gt(size, L(64))), record(status=L("too_many_fields"))),
               default=Let("answers", valid, decide)))


def inspect(residual, candidate):
    incoming = get(V("edit"), "new")
    one_kind = Eq(Count(MapSet(incoming, "row", shape(V("row")))), L(1))
    inserted = And(Eq(Count(get(V("edit"), "old")), L(0)), Gt(Count(incoming), L(0)),
                   Lte(Count(incoming), L(64)), one_kind, Gt(Count(fields(at(incoming, 0))), L(0)))
    here = V("group")
    spans = And(Lte(at(here, 0), TRIGGER), Lte(TRIGGER, at(here, 1)),
                Eq(at(V("shapes"), at(here, 0)), shape(at(incoming, 0))))
    nearby = FilterList(V("runs"), "group", spans)
    enough = And(Eq(Count(V("nearby")), L(1)), Gt(width(BOUND), L(1)), Lte(width(BOUND), L(64)),
                 Lte(Count(fields(at(incoming, 0))), L(64)))
    decision = bind(
        ("shapes", MapList(OLD, "row", shape(V("row")))), ("runs", runs()),
        ("insert", Count(get(V("edit"), "left"))), ("additions", MapList(incoming, "row", fields(V("row")))),
        ("nearby", nearby), ("from_run", at(V("nearby"), 0)),
        IfThenElse(enough, ask(candidate), record(status=L("need_examples"))))
    return Let("edit", residual(OLD, NEW), IfThenElse(inserted, decision, record(status=L("need_insertion"))))


def seal(node):
    return Vec(V(node), V("agent"), A(node, "snapshot"), A(node, "decision"))


def rules(residual, *fitting):
    edge = ["agent", "compares_rows", "rows"]
    pending = And(Eq(A("rows", "owner"), V("agent")), Eq(A("rows", "decision"), EMPTY))
    yield {
        "name": "binding_compare_rows", "match": [edge],
        "where": And(pending, Eq(A("rows", "answer"), EMPTY)),
        "effects": [
            ["set_attr", "rows", "decision", T(inspect(residual, counterpart(*fitting)))],
            ["set_attr", "rows", "original", T(EMPTY)],
            ["set_attr", "rows", "working", T(EMPTY)],
            ["set_attr", "rows", "seal", T(seal("rows"))]],
    }
    previous = A("earlier", "decision")
    approved = record(status=L("prediction"), proposal=get(previous, "proposal"))
    current = And(Eq(A("earlier", "owner"), V("agent")), Eq(A("earlier", "snapshot"), A("rows", "snapshot")),
                  Eq(get(previous, "status"), L("review")), Eq(A("earlier", "seal"), seal("earlier")),
                  Eq(A("earlier", "answered_by"), EMPTY))
    response = choose(
        (Eq(A("rows", "answer"), L("use")), approved),
        (Eq(A("rows", "answer"), L("keep")), record(status=L("declined"))),
        default=record(status=L("invalid_answer")))
    yield {
        "name": "binding_answer_rows",
        "match": [edge, ["rows", "answers_rows", "earlier"], ["agent", "compares_rows", "earlier"]],
        "where": And(pending, Not(Eq(A("rows", "answer"), EMPTY))),
        "effects": [
            ["set_attr", "rows", "decision", T(IfThenElse(current, response, record(status=L("stale"))))],
            ["set_attr", "earlier", "answered_by", T(IfThenElse(
                In(get(A("rows", "decision"), "status"), Vec(L("prediction"), L("declined"))),
                V("rows"), A("earlier", "answered_by")))]],
    }
