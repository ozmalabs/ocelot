"""Terms for asking about one observation that separates two equally good scopes."""
from scripts.practice_seed_lib import at, bind, concat, get, record
from scripts.track_i_seed_lib import (
    A, And, Argmin, Count, Covers, Eq, Exists, FilterList, Gt, IfThenElse, In, IndexedMap, L, Let,
    Lte, MapList, MapSet, Minus, Not, Or, Plus, T, V, Vec, ZipWith,
)


def present(item):
    return Not(Eq(item, L(None)))


def spans(candidate, side):
    return at(at(get(candidate, "evidence"), 0), side)


def examples(candidate):
    # Equal widths alone do not establish that the same examples
    # appeared at the same positions or gave the same bindings.
    locations = MapList(get(candidate, "indices"), "i",
                        Vec(*(at(spans(candidate, side), V("i")) for side in (0, 1))))
    return Vec(locations, at(get(candidate, "evidence"), 1))


def inspect():
    item = V("candidate")
    other = at(V("finalists"), Minus(L(1), V("which")))
    # Ask for only the readings whose starts belong to just one
    # interpretation. An address with two possible ends is ambiguous.
    starts = MapSet(spans(other, 1), "span", at(V("span"), 0))
    start = at(V("span"), 0)
    positions = IndexedMap(spans(item, 1), "span", "i",
                           IfThenElse(In(start, V("starts")), L(None), Vec(V("i"), start)))
    unique = Let("starts", starts, FilterList(positions, "point", present(V("point"))))
    summary = record(unit=get(item, "unit"), size=get(item, "size"), examples=get(item, "examples"),
                     width=get(item, "width"), fields=get(item, "fields"))
    scopes = IndexedMap(V("finalists"), "candidate", "which",
                        record(summary=summary, root=get(item, "root"), positions=unique))
    tie = record(status=L("ambiguous_unit"), alternatives=V("names"))
    pair = And(present(A("view", "scope_revision")), Eq(Count(V("finalists")), L(2)),
               Eq(Count(MapSet(V("finalists"), "candidate", examples(item))), L(1)))
    size = Plus(*(Count(get(at(V("scopes"), i), "positions")) for i in (0, 1)))
    request = record(status=L("inspect_scope"), alternatives=V("names"), scopes=V("scopes"),
                     pattern=get(V("top"), "pattern"), routes=get(V("top"), "routes"))
    return IfThenElse(pair, bind(("scopes", scopes), ("size", size),
                      IfThenElse(And(Gt(V("size"), L(0)), Lte(V("size"), L(2048))), request, tie)), tie)


def ask():
    selection, rows = A("view", "selection"), A("view", "observations")
    scopes = get(selection, "scopes")
    names = get(selection, "alternatives")
    tie = record(status=L("ambiguous_unit"), alternatives=names)
    group, reply = V("group"), V("reading")
    offered, received = get(group, "positions"), get(reply, "rows")
    missing = Not(And(present(get(V("row"), "point")), present(get(V("row"), "fields"))))
    valid = And(Eq(get(get(group, "summary"), "unit"), get(reply, "unit")), Not(Exists(received, "row", missing)),
                Eq(offered, MapList(received, "row", get(V("row"), "position"))))
    checks = ZipWith(scopes, rows, "group", "reading", valid)
    complete = And(Eq(Count(scopes), Count(rows)), Not(Exists(checks, "ok", Not(V("ok")))))

    # A differing range with an unrelated value cannot distinguish
    # these lessons. Preserve repeated input identities as well.
    fields = get(V("row"), "fields")
    split = Gt(Count(MapSet(V("route"), "i", at(fields, V("i")))), L(1))
    fits = And(Covers(get(selection, "pattern"), fields), Not(Exists(get(selection, "routes"), "route", split)))
    viable = FilterList(received, "row", fits)
    yes = get(at(scopes, V("which")), "summary")
    no = get(at(scopes, Minus(L(1), V("which"))), "summary")
    points = IndexedMap(rows, "reading", "which",
                        MapList(viable, "row", record(point=get(V("row"), "point"),
                                order=at(get(V("row"), "position"), 1), yes=yes, no=no)))
    question = record(status=L("ambiguous_unit"), alternatives=names, contrast=V("first"))
    choose = Let("first", Argmin(V("options"), "option", get(V("option"), "order")), question)
    decide = bind(("points", points), ("options", concat(at(V("points"), 0), at(V("points"), 1))),
                  IfThenElse(Gt(Count(V("options")), L(0)), choose, tie))
    return IfThenElse(complete, decide, tie)


def rules():
    current = A("view", "selection")
    owner = Eq(A("view", "owner"), V("agent"))
    yield {
        "name": "binding_ask_scope", "match": [["agent", "compares_ranges", "view"]],
        "where": And(owner, Eq(get(current, "status"), L("inspect_scope")), present(A("view", "observations"))),
        "effects": [["set_attr", "view", "selection", T(ask())],
                    ["set_attr", "view", "observations", T(L(None))]],
    }
    # Re-derive the question in the answering view. Neither a number
    # nor a reference to an earlier graph state can authorise a choice.
    choice, contrast = A("view", "scope_choice"), get(current, "contrast")
    selected = record(status=L("selected"), unit=get(V("selected"), "unit"),
                      alternatives=get(current, "alternatives"), structures=L(True), answered=choice,
                      size=get(V("selected"), "size"), width=get(V("selected"), "width"),
                      fields=get(V("selected"), "fields"), examples=get(V("selected"), "examples"))
    chosen = IfThenElse(Eq(choice, L("yes")), get(contrast, "yes"), get(contrast, "no"))
    yield {
        "name": "binding_answer_scope",
        "match": [["agent", "compares_ranges", "view"], ["view", "answers_scope", "earlier"],
                  ["agent", "compares_ranges", "earlier"]],
        "where": And(owner, Eq(A("earlier", "owner"), V("agent")), Not(Eq(V("earlier"), V("view"))),
                     Eq(A("earlier", "scope_choice"), L(None)), Eq(A("earlier", "answered_by"), L(None)),
                     Or(Eq(choice, L("yes")), Eq(choice, L("no"))),
                     present(A("view", "scope_revision")), Eq(A("view", "scope_revision"), A("earlier", "scope_revision")),
                     Eq(get(current, "status"), L("ambiguous_unit")), present(contrast),
                     Eq(A("earlier", "selection"), current)),
        "effects": [["set_attr", "view", "selection", T(Let("selected", chosen, selected))],
                    ["set_attr", "earlier", "answered_by", T(V("view"))]],
    }
