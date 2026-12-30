"""Observe an insertion and ask about a corresponding run elsewhere. Offline graph terms."""
from scripts.practice_seed_lib import at, bind, choose, concat, get, record
from scripts.track_i_seed_lib import (
    A, And, Append, Count, Covers, Eq, Exists, FilterList, Gt, IfThenElse, In, IndexedMap, L, Let,
    Lt, Lte, MapList, MapSet, Minus, N, Not, Or, Plus, SetT, Slice, Sort, T, V, Vec, ZipWith,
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


def value(row, index):
    return at(at(row, index), 1)


def column(rows, index):
    return MapList(rows, "row", value(V("row"), index))


def present(sequence):
    return FilterList(sequence, "entry", Not(Eq(V("entry"), EMPTY)))


def distinct(sequence):
    return Eq(Count(MapSet(sequence, "one", V("one"))), Count(sequence))


def varying(rows):
    # A candidate key distinguishes every record, including the first two.
    positions = IndexedMap(at(rows, 0), "field", "i",
                           IfThenElse(Eq(at(V("field"), 1), value(at(rows, 1), V("i"))), EMPTY, V("i")))
    return present(positions)


def alignment():
    # In a longer table we support one key, possibly repeated in several
    # fields. Verify this on every destination, not just the matched rows.
    # If so, any varying field indexes exactly the same rows.
    keys = V("keys")
    source_keys = column(V("sources"), V("slot"))
    complete = And(distinct(V("values")), Not(Exists(V("values"), "v", Not(In(V("v"), keys)))))
    viable = Let("values", source_keys, IfThenElse(complete, V("values"), EMPTY))
    projections = MapSet(present(MapList(varying(V("sources")), "slot", viable)), "seq", V("seq"))
    found = IndexedMap(keys, "key", "i", IfThenElse(Eq(V("key"), V("needle")), V("i"), EMPTY))
    matches = MapList(at(V("projections"), 0), "needle", at(present(found), 0))
    return bind(
        ("index", at(varying(V("destinations")), 0)),
        ("keys", column(V("destinations"), V("index"))),
        ("projections", IfThenElse(And(Not(Eq(V("index"), EMPTY)), distinct(keys)), projections, Vec())),
        IfThenElse(Eq(Count(V("projections")), L(1)),
                   record(field=V("index"), matches=matches, keys=keys), EMPTY))


def projected_replay(constant, same_fields):
    target = V("destination")
    key = value(target, get(V("alignment"), "field"))
    cell = V("cell")
    expected = MapList(read("after"), "cell", IfThenElse(constant(cell), cell, Vec(at(cell, 0), key)))
    return Not(Exists(V("destinations"), "destination", Not(same_fields(expected, target))))


def gap(offset):
    # The prior order can constrain the gap between neighbours, or the
    # target can impose a sorted order. If both hold they must agree.
    matched = get(V("alignment"), "matches")
    keys = get(V("alignment"), "keys")
    incoming = column(V("output"), get(V("alignment"), "field"))
    left = IfThenElse(Eq(offset, L(0)), L(0), Plus(at(matched, Minus(offset, L(1))), L(1)))
    right = IfThenElse(Eq(offset, Count(matched)), Count(keys), at(matched, offset))
    rank = Count(FilterList(keys, "v", Lt(V("v"), at(V("incoming"), 0))))
    combined = concat(concat(Slice(keys, L(0), V("rank")), V("incoming")), Slice(keys, V("rank"), L(None)))
    agrees = Or(Not(V("in_order")), And(Lte(V("left"), V("rank")), Lte(V("rank"), V("right"))))
    adjacent = And(V("in_order"), Eq(V("left"), V("right")))
    sorted_gap = bind(
        ("incoming", incoming), ("rank", rank), ("combined", combined),
        IfThenElse(And(agrees, Eq(Sort(V("combined")), V("combined"))),
                   record(offset=V("rank"), basis=IfThenElse(adjacent, L("both"), L("ascending"))), EMPTY))
    return bind(
        ("in_order", Eq(Sort(matched), matched)), ("left", left), ("right", right),
        choose((Eq(Sort(keys), keys), sorted_gap),
               (adjacent, record(offset=V("left"), basis=L("neighbours"))), default=EMPTY))


def counterpart(induced, constant, unbound, render, disagreements, same_fields):
    source = get(V("example"), "before")
    destination = get(V("example"), "after")
    used = Exists(read("routes"), "route", In(V("position"), V("route")))
    dropped = present(IndexedMap(read("before"), "slot", "position",
                                IfThenElse(Or(constant(V("slot")), used), EMPTY, V("position"))))
    # Direct correspondences must account for every varying field. A
    # projection onto a longer list must reproduce even its extra rows.
    coverage = IfThenElse(V("longer"), projected_replay(constant, same_fields), Eq(Count(V("dropped")), L(0)))
    replay = same_fields(render(source, across_kinds=True, read=read), destination)
    item = V("addition")
    fits = And(Covers(read("before"), item), Eq(Count(disagreements(item, read=read, across_kinds=True)), L(0)))
    tests = And(Not(unbound(V("binding"))), coverage, Not(Exists(V("training"), "example", Not(replay))),
                Not(Exists(V("additions"), "addition", Not(fits))))
    translated = MapList(V("additions"), "addition", render(item, across_kinds=True, read=read))
    # Both positions are in the working document, after the teacher's edit.
    shift = IfThenElse(Gt(at(PAIR, 0), at(BOUND, 0)), Count(V("additions")), L(0))
    start = Plus(at(PAIR, 0), shift)
    offset = Minus(TRIGGER, at(BOUND, 0))
    placement = IfThenElse(V("longer"), gap(offset), record(offset=offset, basis=L("position")))
    result = record(start=start, index=Plus(start, get(V("place"), "offset")), output=V("output"),
                    basis=get(V("place"), "basis"), omitted=V("dropped"), length=width(PAIR), relation=V("binding"))
    different = And(distinct(V("output")), Not(Exists(V("output"), "o", In(V("o"), V("destinations")))))
    proposed = bind(("output", translated), ("place", placement),
                    IfThenElse(And(different, Not(Eq(V("place"), EMPTY))), result, EMPTY))
    selected = MapList(get(V("alignment"), "matches"), "i", at(V("destinations"), V("i")))
    examples = ZipWith(V("sources"), IfThenElse(V("longer"), selected, V("destinations")),
                       "in", "out", record(before=V("in"), after=V("out")))
    trial = bind(("training", examples), ("binding", induced), ("dropped", dropped),
                 IfThenElse(tests, proposed, EMPTY))
    return bind(("destinations", members(PAIR)), ("longer", Gt(width(PAIR), width(BOUND))),
                ("alignment", IfThenElse(V("longer"), alignment(), Vec())),
                IfThenElse(Eq(V("alignment"), EMPTY), EMPTY, trial))


def ask(candidate):
    # Count explanations, never rank unrelated destinations by their order.
    size = Count(fields(at(OLD, at(PAIR, 0))))
    longer = And(Gt(width(BOUND), L(2)), Gt(width(PAIR), width(BOUND)), Lte(width(PAIR), L(256)))
    compatible = And(Not(Eq(PAIR, BOUND)), Gt(size, L(0)), Or(Eq(width(PAIR), width(BOUND)), longer))
    peers = FilterList(V("runs"), "to_run", compatible)
    guesses = MapList(V("peers"), "to_run", candidate)
    valid = FilterList(guesses, "option", Not(Eq(V("option"), EMPTY)))
    offered = record(status=L("review"), source=at(BOUND, 0), position=TRIGGER, count=width(BOUND),
                     proposal=at(V("answers"), 0))
    places = MapList(V("answers"), "option", get(V("option"), "start"))
    decide = choose(
        (Eq(Count(V("answers")), L(0)), record(status=L("no_correspondence"))),
        (Gt(Count(V("answers")), L(1)), record(status=L("multiple_destinations"), starts=places)),
        default=offered)
    fresh = And(distinct(V("sources")), distinct(V("additions")),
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
                  Not(Gt(Count(A("earlier", "refutations")), L(0))), Eq(A("earlier", "answered_by"), EMPTY))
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


def feedback():
    from scripts import practice_checks as checks

    def reviewed(node):
        return Vec(V(node), V("agent"), A(node, "rendered"))

    # A pending question has a rendering that can be contradicted, but
    # only an approved preview gets a receipt for reporting test results.
    match = [["agent", "compares_rows", "request"]]
    render = checks.RENDER
    before, after = checks.BEFORE, checks.AFTER
    current = A("request", "decision")
    facts = And(Eq(A("request", "owner"), V("agent")), checks.present(render),
                Eq(Count(before), L(1)), Eq(Count(after), L(1)), Not(Eq(before, after)),
                Eq(at(before, 0), A("request", "snapshot")),
                Eq(get(at(before, 0), "path"), get(at(after, 0), "path")),
                checks.present(get(render, "patch_sha256")))
    rejected = checks.refutations(N("agent", "remembers_rows"), Eq(A("prior", "rendered"), render))
    yield {
        "name": "binding_rows_review", "match": match,
        "where": And(facts, Eq(A("request", "reviewed"), EMPTY), Eq(A("request", "answer"), EMPTY),
                     Eq(A("request", "answered_by"), EMPTY),
                     Eq(get(current, "status"), L("review")), Eq(A("request", "seal"), seal("request"))),
        "effects": [
            ["set_attr", "request", "reviewed", T(reviewed("request"))],
            ["set_attr", "request", "refutations", T(rejected)]],
    }
    match = [*match, ["request", "answers_rows", "earlier"], ["agent", "compares_rows", "earlier"]]
    earlier = A("earlier", "decision")
    receipt = Vec(V("request"), V("earlier"), V("agent"), render)
    approved = And(facts, Eq(A("earlier", "owner"), V("agent")), Eq(A("request", "answer"), L("use")),
                   Eq(A("earlier", "answered_by"), V("request")), Eq(A("earlier", "seal"), seal("earlier")),
                   Eq(A("earlier", "reviewed"), reviewed("earlier")), Eq(A("earlier", "rendered"), render),
                   Eq(A("earlier", "snapshot"), A("request", "snapshot")),
                   Eq(N("request", "answers_rows"), SetT(V("earlier"))),
                   Eq(get(earlier, "status"), L("review")), Eq(get(current, "status"), L("prediction")),
                   Eq(get(earlier, "proposal"), get(current, "proposal")))
    yield {
        "name": "binding_rows_readback", "match": match,
        "where": And(approved, Eq(A("request", "receipt"), EMPTY), Eq(A("request", "outcome"), EMPTY)),
        "effects": checks.readback(receipt, rejected),
    }
    issued = And(approved, Eq(A("request", "outcome"), L("preview")))
    yield from checks.assessment("binding_rows", match, issued, receipt,
                                 dict(row_question=T(V("earlier"))), "agent", "remembers_rows")
