"""Terms for choosing one record type from multiple replacements."""
from scripts.practice_seed_lib import at, bind, get, record
from scripts.track_i_seed_lib import (
    A, And, Append, Argmax, Count, Eq, Exists, FilterList, Gt, IfThenElse, IndexedMap, L, Let, Lte,
    MapList, MapSet, Minus, Not, Plus, Slice, Sort, Sum, V, Vec, ZipWith,
)

NEED = record(status=L("need_unit"), alternatives=Vec())


def gaps(fields, spans):
    # Keep the prefix, each separator, and the suffix in order. This
    # includes document boundaries even when two records are adjacent.
    end = Count(fields)
    previous = at(spans, Minus(V("i"), L(1)))
    start = IfThenElse(Eq(V("i"), L(0)), L(0), at(previous, 1))
    return IndexedMap(Append(spans, Vec(end, end)), "span", "i", Slice(fields, start, at(V("span"), 0)))


def inspect(entries, *, structures=False):
    before, after = V("before"), V("after")
    old, new = V("prior"), V("current")
    size = Count(old)
    aligned = And(Gt(size, L(1)), Lte(size, L(8192)), Eq(size, Count(new)),
                  Eq(gaps(before, old), gaps(after, new)))
    same = Eq(Slice(before, at(V("a"), 0), at(V("a"), 1)), Slice(after, at(V("b"), 0), at(V("b"), 1)))
    matches = ZipWith(old, new, "a", "b", same)
    changed = IndexedMap(matches, "same", "i", IfThenElse(V("same"), L(None), V("i")))
    indices = FilterList(changed, "i", Not(Eq(V("i"), L(None))))
    enough = And(Gt(Count(V("indices")), L(1)), Lte(Count(V("indices")), L(64)))
    option = record(unit=V("name"), size=size, indices=V("indices"), occurrences=Vec(old, new))
    compare = Let("indices", indices, IfThenElse(enough, option, L(None)))
    candidate = bind(
        ("name", at(V("entry"), 0)), ("prior", at(V("entry"), 1)),
        ("current", {"type": "DictGet", "dict": A("view", "revised"), "key": V("name")}),
        IfThenElse(aligned, compare, L(None)))
    options = FilterList(MapList(entries, "entry", candidate), "candidate", Not(Eq(V("candidate"), L(None))))
    extra = {"structures": L(True)} if structures else {}
    request = record(status=L("inspect"), options=V("options"), **extra)
    return Let("options", options, IfThenElse(Gt(Count(V("options")), L(0)), request, NEED))


def select(edit_frame, best):
    # An omitted or duplicated observation can change the choice.
    # Require the complete reply, including the less useful alternatives.
    options = get(A("view", "selection"), "options")
    readings = A("view", "observations")
    unit = get(V("option"), "unit")
    pairs = get(V("reading"), "pairs")
    indices = MapList(pairs, "pair", get(V("pair"), "index"))
    received = And(Eq(unit, get(V("reading"), "unit")), Eq(indices, get(V("option"), "indices")))
    checks = ZipWith(options, readings, "option", "reading", received)
    complete = And(Eq(Count(options), Count(readings)), Not(Exists(checks, "ok", Not(V("ok")))))

    # Count the changes that can be observed separately. Among equally
    # complete covers, prefer the one that needs less surrounding text.
    pair = V("pair")
    roots = MapSet(pairs, "pair", at(at(get(pair, "groups"), 0), 2))
    invalid = Not(get(edit_frame(pair), "valid"))
    useful = And(Eq(Count(roots), L(1)), Not(Exists(pairs, "pair", invalid)))
    width = Sum(pairs, "pair", Plus(Count(get(pair, "before")), Count(get(pair, "after"))))
    groups = MapList(pairs, "pair", Vec(get(pair, "groups"), get(pair, "result_groups")))
    rating = record(unit=unit, width=width, size=get(V("option"), "size"), examples=Count(pairs),
                    role=IfThenElse(Eq(get(V("reading"), "parent_field"), L(True)), L(1), L(0)),
                    evidence=Vec(get(V("option"), "occurrences"), groups))
    ratings = ZipWith(options, readings, "option", "reading", IfThenElse(useful, rating, L(None)))
    distinct = MapSet(V("finalists"), "item", get(V("item"), "evidence"))
    names = Sort(MapList(V("finalists"), "item", get(V("item"), "unit")))
    # Only within an equivalence class, preserve the named role in
    # the parent. An enclosing record may have the same kind as its
    # contents but a different role in a future example.
    preferred = Sort(MapList(best(V("finalists"), "role", Argmax), "item", get(V("item"), "unit")))
    selected = record(status=L("selected"), unit=at(preferred, 0), alternatives=V("names"),
                      within=L(True), width=get(V("top"), "width"), size=get(V("top"), "size"),
                      examples=get(V("top"), "examples"))
    ranked = bind(
        ("many", best(V("rated"), "examples", Argmax)), ("finalists", best(V("many"), "width")),
        ("names", names), ("top", at(V("finalists"), 0)),
        IfThenElse(Eq(Count(distinct), L(1)), selected, record(status=L("ambiguous_unit"), alternatives=V("names"))))
    rated = FilterList(ratings, "item", Not(Eq(V("item"), L(None))))
    return IfThenElse(complete, Let("rated", rated, IfThenElse(Gt(Count(V("rated")), L(0)), ranked, NEED)), NEED)
