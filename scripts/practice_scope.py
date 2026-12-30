"""Terms for asking about one observation that separates two equally good scopes."""
from scripts import practice_layout
from scripts.practice_seed_lib import at, bind, concat, get, record
from scripts.track_i_seed_lib import (
    A, And, Argmin, Count, Covers, Eq, Exists, FilterList, Gt, IfThenElse, In, IndexedMap, L, Let,
    Lte, MapList, MapSet, Minus, N, Not, Or, Pick, Plus, T, V, Vec, ZipWith,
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
    return Vec(locations, at(get(candidate, "evidence"), 1),
               get(candidate, "separators"), get(candidate, "value_kinds"))


def pair():
    return And(Eq(Count(V("finalists")), L(2)), present(A("view", "scope_revision")),
               Eq(Count(MapSet(V("finalists"), "candidate", get(V("candidate"), "unit"))), L(2)))


def can_share():
    # A common range does not make two different ways of reading
    # its children interchangeable. Require the same projection.
    item = V("candidate")
    return And(pair(), Eq(Count(MapSet(V("finalists"), "candidate", get(item, "root"))), L(2)),
               present(get(V("top"), "opened")),
               Eq(Count(MapSet(V("finalists"), "candidate", get(item, "opened"))), L(1)))


def coincident(choice, whole):
    # Even if all ranges coincide today, a later record might only
    # belong to one of them. Keep both on the saved lesson.
    joined = {"type": "DictMerge", "a": choice, "b": record(shared_units=V("names"))}
    multiple = And(whole, present(A("view", "scope_revision")), Gt(Count(V("finalists")), L(1)))
    tie = record(status=L("ambiguous_unit"), alternatives=V("names"))
    return IfThenElse(multiple, IfThenElse(can_share(), joined, tie), choice)


def together(scopes, names):
    # Pick an encoding for rendering only. Both roles are required
    # by the graph on every prediction, whichever name comes first.
    first, second = (get(at(scopes, i), "summary") for i in (0, 1))
    selected = IfThenElse(Eq(get(first, "unit"), at(names, 0)), first, second)
    details = record(status=L("selected"), alternatives=names, structures=L(True), shared_units=names)
    return {"type": "DictMerge", "a": selected, "b": details}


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
    summary = practice_layout.include(summary, item)
    scopes = IndexedMap(V("finalists"), "candidate", "which",
                        record(summary=summary, root=get(item, "root"), positions=unique))
    tie = record(status=L("ambiguous_unit"), alternatives=V("names"))
    comparable = And(pair(), Eq(Count(MapSet(V("finalists"), "candidate", examples(item))), L(1)))
    size = Plus(*(Count(get(at(V("scopes"), i), "positions")) for i in (0, 1)))
    request = record(status=L("inspect_scope"), alternatives=V("names"), scopes=V("scopes"), shared=can_share(),
                     pattern=get(V("top"), "pattern"), routes=get(V("top"), "routes"))
    return IfThenElse(comparable, bind(("scopes", scopes), ("size", size),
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
    fields = V("parts")
    raw = get(V("row"), "fields")
    forms = get(get(group, "summary"), "separators")
    split = Gt(Count(MapSet(V("route"), "i", at(fields, V("i")))), L(1))
    fits = And(Covers(get(selection, "pattern"), fields), Not(Exists(get(selection, "routes"), "route", split)))
    visible = IfThenElse(Eq(forms, L(None)), raw, practice_layout.contents(raw, get(V("row"), "named")))
    kinds = get(get(group, "summary"), "value_kinds")
    similar = practice_layout.compatible(kinds, get(V("row"), "value_kinds"))
    allowed = Or(Eq(forms, L(None)), And(In(get(V("row"), "separators"), forms), similar))
    viable = FilterList(received, "row", And(allowed, Let("parts", visible, fits)))
    yes = get(at(scopes, V("which")), "summary")
    no = get(at(scopes, Minus(L(1), V("which"))), "summary")
    point = record(point=get(V("row"), "point"), order=at(get(V("row"), "position"), 1), yes=yes, no=no)
    points = IndexedMap(rows, "reading", "which", Let("group", at(scopes, V("which")), MapList(viable, "row", point)))
    question = record(status=L("ambiguous_unit"), alternatives=names, contrast=V("first"))
    choose = Let("first", Argmin(V("options"), "option", get(V("option"), "order")), question)
    common = IfThenElse(Eq(get(selection, "shared"), L(True)), together(scopes, names), tie)
    decide = bind(("points", points), ("options", concat(at(V("points"), 0), at(V("points"), 1))),
                  IfThenElse(Gt(Count(V("options")), L(0)), choose, common))
    return IfThenElse(complete, decide, tie)


SHARED = A("practice", "shared_units")


def eligible(context):
    return Or(Not(present(SHARED)),
              Not(Exists(SHARED, "role", Not(In(Vec(L("outermost"), V("role")), context)))))


def current():
    views = N("practice", "uses_ranges")
    selection = A("origin", "selection")
    live = And(Eq(Count(views), L(1)), Eq(Count(SHARED), L(2)),
               In(V("origin"), N("agent", "compares_ranges")), Eq(A("origin", "owner"), V("agent")),
               Eq(get(selection, "status"), L("selected")), Eq(get(selection, "unit"), A("practice", "unit")),
               Eq(get(selection, "shared_units"), SHARED), Eq(get(selection, "alternatives"), SHARED),
               Gt(Count(N("practice", "binding_example")), L(1)),
               Not(Exists(N("practice", "binding_example"), "example", Not(eligible(A("example", "context"))))))
    return IfThenElse(present(SHARED), Let("origin", Pick(views), live),
                      Not(Exists(views, "origin", present(get(selection, "shared_units")))))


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
    selected = practice_layout.include(selected, V("selected"))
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
    yield {
        "name": "binding_retain_scope",
        "match": [["agent", "practises_binding", "practice"], ["practice", "uses_ranges", "view"],
                  ["agent", "compares_ranges", "view"]],
        "where": And(owner, Eq(A("practice", "owner"), V("agent")), Eq(SHARED, L(None)),
                     Eq(Count(N("practice", "uses_ranges")), L(1)), Eq(get(current, "status"), L("selected")),
                     Eq(get(current, "unit"), A("practice", "unit")), present(get(current, "shared_units"))),
        "effects": [["set_attr", "practice", "shared_units", T(get(current, "shared_units"))]],
    }
