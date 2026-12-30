"""Graph terms for binding values apart from a record's original separators."""
from scripts.practice_seed_lib import at, bind, get, record
from scripts.track_i_seed_lib import (
    A, And, Append, Count, Eq, Exists, Gt, IfThenElse, In, IndexedMap, L, Let, Lte,
    MapList, MapSet, Minus, N, Not, Or, Pick, Plus, Slice, Sort, T, V, Vec, ZipWith,
)


def contents(fields, indices):
    return MapList(indices, "slot", at(fields, V("slot")))


def observe(pair):
    # A gap, comment, operator or intervening token the teacher changed
    # is part of the edit. Never discard it by reading only the values.
    indices = get(pair, "named")
    old, new = get(pair, "before"), get(pair, "after")
    same = Or(In(V("i"), indices), Eq(V("field"), at(new, V("i"))))
    fixed = IndexedMap(old, "field", "i", same)
    named = IndexedMap(indices, "slot", "i", V("i"))
    valid = And(Eq(Count(old), Count(new)), Lte(Count(old), L(128)),
                Gt(Count(indices), L(1)), Eq(indices, get(pair, "result_named")),
                Eq(indices, Sort(indices)), Eq(Count(indices), Count(MapSet(indices, "j", V("j")))),
                Not(Exists(indices, "j", Or(Gt(L(0), V("j")), Lte(Count(old), V("j"))))),
                Eq(get(pair, "separators"), get(pair, "result_separators")),
                Not(In(L(False), fixed)))
    reading = record(index=get(pair, "index"), before=contents(old, indices), after=contents(new, indices), named=named)
    return IfThenElse(valid, reading, L(None))


def alternatives(values, marks):
    # A sequence of identical roles can follow a label or begin
    # immediately. Observe its opening, separator and closing. Allow
    # one more copy of that separator just before the closing token.
    n, start = V("n"), V("start")
    items = Slice(values, start, n)
    opening = at(marks, start)
    middle = Slice(marks, Plus(start, L(1)), n)
    last = at(marks, n)
    end = at(last, Minus(Count(last), L(1)))
    token = V("token")
    simple = And(Gt(Minus(n, start), L(1)), Eq(Count(marks), Plus(n, L(1))),
                 Eq(Count(opening), L(1)), Eq(Count(V("separator")), L(1)),
                 Gt(Count(last), L(0)), Lte(Count(last), L(2)),
                 Eq(Count(MapSet(items, "item", at(V("item"), 0))), L(1)),
                 Not(Exists(middle, "between", Not(Eq(V("between"), V("separator"))))),
                 Not(Eq(token, at(opening, 0))), Not(Eq(token, end)))
    # The second component reports extra material such as comments.
    # Accept neither form with any such material between these values.
    prefix = Slice(marks, L(0), n)
    plain = Vec(Append(prefix, Vec(end)), Vec())
    separated = Vec(Append(prefix, Vec(token, end)), Vec())
    return bind(("n", Count(values)), ("start", IfThenElse(Eq(at(marks, 0), Vec()), L(1), L(0))),
                ("separator", at(middle, 0)), ("token", at(V("separator"), 0)),
                IfThenElse(simple, Vec(plain, separated), L(None)))


def inspect(pairs):
    pair = V("sample")
    readings = MapList(pairs, "sample", observe(pair))
    first = at(V("readings"), 0)
    marks = at(get(at(pairs, 0), "separators"), 0)
    valid = And(Not(Eq(V("variants"), L(None))),
                Not(Exists(pairs, "sample", Not(In(get(pair, "separators"), V("variants"))))))
    roles = MapList(get(pair, "before"), "f", at(V("f"), 0))
    same = Eq(roles, MapList(get(pair, "after"), "f", at(V("f"), 0)))
    complete = And(Not(In(L(None), V("readings"))),
                   Not(Exists(V("readings"), "sample", Not(same))),
                   Eq(Count(MapSet(V("readings"), "sample", roles)), L(1)))
    classes = MapList(pairs, "sample", get(pair, "value_kinds"))
    kinds = IfThenElse(Exists(classes, "entry", Not(Eq(V("entry"), L(None)))), classes, L(None))
    result = record(pairs=V("readings"), separators=V("variants"), value_kinds=kinds)
    compare = Let("variants", alternatives(get(first, "before"), marks), IfThenElse(valid, result, L(None)))
    return IfThenElse(Eq(get(at(pairs, 0), "separators"), L(None)), L(None),
                      Let("readings", readings, IfThenElse(complete, compare, L(None))))


def include(summary, source):
    forms = get(source, "separators")
    facts = record(separators=forms, value_kinds=get(source, "value_kinds"))
    return Let("summary", summary, IfThenElse(Eq(forms, L(None)), V("summary"),
               {"type": "DictMerge", "a": V("summary"), "b": facts}))


SAVED = A("practice", "separators")


def reading(index):
    return at(get(A("request", "document"), "separators"), index)


KINDS = A("practice", "value_kinds")


def compatible(known, actual):
    # Compare all columns to the same observed record. An operand
    # with a marker on just one side can behave differently even
    # when it belongs to the same broad class as an ordinary value.
    def one_sided(item):
        return And(Eq(at(item, 2), L(1)), Not(Eq(at(item, 3), at(item, 4))))

    x, y = V("shown"), V("seen")
    related = Exists(at(x, 1), "family", In(V("family"), at(y, 1)))
    agrees = And(Eq(Count(x), L(5)), Eq(Count(y), L(5)),
                 Or(Eq(at(x, 0), at(y, 0)), And(Not(one_sided(x)), Not(one_sided(y)), related)))
    tests = ZipWith(V("witness"), V("reading"), "shown", "seen", agrees)
    fits = And(Eq(Count(V("witness")), Count(V("reading"))), Not(In(L(False), tests)))
    observed = And(Gt(Count(V("reading")), L(1)), Exists(known, "witness", fits))
    return IfThenElse(Eq(known, L(None)), Eq(actual, L(None)), Let("reading", actual, observed))


def eligible(index, examples):
    # A comparison decided how to read a row. Only examples that
    # still support this pattern can license a particular form.
    kinds = at(get(A("request", "document"), "value_kinds"), index)
    witnesses = MapSet(examples, "example", A("example", "value_kinds"))
    live = IfThenElse(Eq(KINDS, L(None)), L(None), witnesses)
    return Or(Eq(SAVED, L(None)), And(In(reading(index), SAVED),
              Let("live_kinds", live, compatible(V("live_kinds"), kinds))))


def current():
    views = N("practice", "uses_ranges")
    origin = A("source_view", "selection")
    forms = get(origin, "separators")
    evidence = N("practice", "binding_example")
    kinds = A("ex", "value_kinds")
    typed = IfThenElse(Eq(KINDS, L(None)), Eq(kinds, L(None)), Eq(Count(kinds), Count(A("ex", "before"))))
    live = And(In(A("ex", "separators"), SAVED), typed)
    supported = And(Eq(Count(views), L(1)), Eq(Count(SAVED), L(2)),
                    In(V("source_view"), N("agent", "compares_ranges")), Eq(A("source_view", "owner"), V("agent")),
                    Eq(get(origin, "status"), L("selected")), Eq(get(origin, "unit"), A("practice", "unit")),
                    Eq(forms, SAVED), Eq(get(origin, "value_kinds"), KINDS), Gt(Count(evidence), L(1)),
                    Not(Exists(evidence, "ex", Not(live))))
    return IfThenElse(Eq(SAVED, L(None)),
                      Not(Exists(views, "source_view", Not(Eq(forms, L(None))))),
                      Let("source_view", Pick(views), supported))


def rule():
    selection = A("view", "selection")
    return {
        "name": "binding_retain_layout",
        "match": [["agent", "practises_binding", "practice"], ["practice", "uses_ranges", "view"],
                  ["agent", "compares_ranges", "view"]],
        "where": And(Eq(A("view", "owner"), V("agent")), Eq(A("practice", "owner"), V("agent")),
                     Eq(SAVED, L(None)), Eq(Count(N("practice", "uses_ranges")), L(1)),
                     Eq(get(selection, "status"), L("selected")), Eq(get(selection, "unit"), A("practice", "unit")),
                     Not(Eq(get(selection, "separators"), L(None)))),
        "effects": [["set_attr", "practice", "separators", T(get(selection, "separators"))],
                    ["set_attr", "practice", "value_kinds", T(get(selection, "value_kinds"))]],
    }
