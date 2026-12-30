"""Select a record type for repeated edits or a question about one example."""
from scripts.practice_seed_lib import at, bind, choose, concat, get, record
from scripts.track_i_seed_lib import (
    A, And, Append, Argmax, Count, Eq, Exists, FilterList, Gt, IfThenElse, IndexedMap, L, Let, Lte,
    MapList, MapSet, Minus, Not, Or, Plus, Slice, Sort, StringConcat, Sum, T, V, Vec, ZipWith,
)

NEED = record(status=L("need_unit"), alternatives=Vec())


def declaration():
    # Pair by the requested identity, never by ordinal or nearest line.
    # See all equal spellings, including nested and wrapped declarations.
    def matches(key):
        return FilterList(A("view", key), "entry",
                          Eq(get(V("entry"), "canonical"), A("view", "canonical")))

    old, new = V("left"), V("right")
    repeated = Or(Gt(Count(old), L(1)), Gt(Count(new), L(1)))
    missing = Or(Eq(Count(old), L(0)), Eq(Count(new), L(0)))
    first, second = at(old, 0), at(new, 0)
    kind = get(first, "kind")
    valid = And(Eq(kind, get(second, "kind")),
                *(And(Eq(get(item, "direct"), L(True)), Eq(get(item, "name"), A("view", "declaration")))
                  for item in (first, second)))
    same = Eq(get(first, "sha256"), get(second, "sha256"))
    choice = choose((repeated, L("ambiguous_declaration")), (missing, L("missing_declaration")),
                    (Not(valid), L("different_scope")), (same, L("unchanged")), default=L("selected"))
    selected = record(status=V("status"), unit=StringConcat(kind, L("/*")), original=first, revised=second)
    return bind(("left", matches("original")), ("right", matches("revised")), ("status", choice),
                IfThenElse(Eq(V("status"), L("selected")), selected,
                           record(status=V("status"), original_count=Count(old), revised_count=Count(new))))


def field_rule():
    # Each requested declaration has already been identified independently.
    # Use the phrase to select complete named children. Compare the entire
    # rest of both declarations, including whitespace outside their parents.
    observations = A("view", "field_readings")
    selection = A("view", "selection")

    def matches(key):
        reading = get(observations, key)
        row = V("candidate")
        same = Eq(at(V("word"), 1), get(row, "text"))
        unique = Eq(Count(FilterList(A("view", "instruction"), "word", same)), L(1))
        return FilterList(get(reading, "fields"), "candidate", unique)

    old, new = V("former"), V("latter")
    before = get(get(observations, "original"), "source")
    after = get(get(observations, "revised"), "source")

    def parts(source, item):
        start, end = get(item, "start"), get(item, "end")
        return Slice(source, L(0), start), Slice(source, start, end), Slice(source, end, L(None))

    prefix, remove, suffix = parts(before, old)
    left, add, right = parts(after, new)
    same = And(Eq(get(old, "context"), get(new, "context")),
               Eq(get(old, "start"), get(new, "start")), Not(Eq(get(old, "text"), get(new, "text"))),
               Eq(remove, get(old, "text")), Eq(add, get(new, "text")), Eq(prefix, left), Eq(suffix, right))
    context = get(old, "context")
    choice = record(status=L("selected"), unit=at(context, 0), field=at(context, 1),
                    original=get(old, "parent"), revised=get(new, "parent"))
    options = MapList(FilterList(V("targets"), "latter", same), "latter", choice)
    pairs = {"type": "Fold", "source": V("origins"), "var_name": "former", "acc_name": "pairs",
             "init": Vec(), "body": concat(V("pairs"), options)}
    result = choose((Eq(Count(V("pairs")), L(0)), record(status=L("no_matching_field"))),
                    (Eq(Count(V("pairs")), L(1)), at(V("pairs"), 0)),
                    default=record(status=L("ambiguous_field")))
    bounded = And(Lte(Count(V("origins")), L(64)), Lte(Count(V("targets")), L(64)))
    find = bind(("origins", matches("original")), ("targets", matches("revised")),
                IfThenElse(bounded, Let("pairs", pairs, result), record(status=L("too_many_fields"))))
    # Bind each source reading to the requested declaration. A graph
    # record can cross the I/O boundary in a different entry order.
    identities = [Eq(get(get(observations, side), key), get(get(selection, side), key))
                  for side in ("original", "revised") for key in ("extent", "sha256")]
    return {
        "name": "binding_choose_field", "match": [["agent", "compares_ranges", "view"]],
        "where": And(Eq(A("view", "owner"), V("agent")), Eq(get(selection, "status"), L("selected")),
                     Not(Eq(A("view", "declaration"), L(None))), Eq(A("view", "field_choice"), L(None)),
                     Not(Eq(observations, L(None))), *identities),
        "effects": [["set_attr", "view", "field_choice", T(find)],
                    ["set_attr", "view", "field_readings", T(L(None))]],
    }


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
    # Keep multi-file and structural readings on their existing threshold.
    minimum = L(1) if structures else IfThenElse(A("view", "separate"), L(1), L(0))
    aligned = And(Gt(size, minimum), Lte(size, L(8192)), Eq(size, Count(new)),
                  Eq(gaps(before, old), gaps(after, new)))
    same = Eq(Slice(before, at(V("a"), 0), at(V("a"), 1)), Slice(after, at(V("b"), 0), at(V("b"), 1)))
    matches = ZipWith(old, new, "a", "b", same)
    changed = IndexedMap(matches, "same", "i", IfThenElse(V("same"), L(None), V("i")))
    indices = FilterList(changed, "i", Not(Eq(V("i"), L(None))))
    enough = And(Gt(Count(V("indices")), minimum), Lte(Count(V("indices")), L(64)))
    option = record(unit=V("name"), size=size, indices=V("indices"), occurrences=Vec(old, new))
    compare = Let("indices", indices, IfThenElse(enough, option, L(None)))
    candidate = bind(
        ("name", at(V("entry"), 0)), ("prior", at(V("entry"), 1)),
        ("current", {"type": "DictGet", "dict": A("view", "revised"), "key": V("name")}),
        IfThenElse(aligned, compare, L(None)))
    options = FilterList(MapList(entries, "entry", candidate), "candidate", Not(Eq(V("candidate"), L(None))))
    if not structures:
        repeated = FilterList(V("aligned"), "candidate", Gt(Count(get(V("candidate"), "indices")), L(1)))
        options = bind(("aligned", options), ("repeated", repeated),
                       IfThenElse(Gt(Count(V("repeated")), L(0)), V("repeated"), V("aligned")))
    extra = {"structures": L(True)} if structures else {}
    request = record(status=L("inspect"), options=V("options"), **extra)
    return Let("options", options, IfThenElse(Gt(Count(V("options")), L(0)), request, NEED))


def most_specific(options):
    # In a single example two readings can describe the same change
    # but observe a different set of other places. Keep a narrower
    # reading only if every one of its paired spans is shared.
    def evidence(name):
        return get(V(name), "evidence")

    common = Eq(at(evidence("choice"), 1), at(evidence("peer"), 1))
    absent = {"type": "Difference", "a": at(evidence("choice"), 0), "b": at(evidence("peer"), 0)}
    agrees = And(common, Eq(Count(absent), L(0)))
    candidates = FilterList(options, "choice", Not(Exists(options, "peer", Not(agrees))))
    return Let("narrow", candidates, IfThenElse(Gt(Count(V("narrow")), L(0)), V("narrow"), options))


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
    # A single change may support a question about one intact child.
    # A replacement spanning several children could conflate unrelated work.
    frame = V("frame")
    start = get(frame, "left")
    end = Minus(Count(get(pair, "before")), get(frame, "right"))
    exact = Exists(Slice(get(pair, "groups"), L(1), L(None)), "child",
                   And(Eq(at(V("child"), 0), start), Eq(at(V("child"), 1), end)))
    # Replacing the document's only complete child is a whole-file
    # example, with no sibling to anchor an edit inside that document.
    outside = Exists(Slice(get(pair, "groups"), L(1), L(None)), "child",
                     Or(Lte(at(V("child"), 1), start), Lte(end, at(V("child"), 0))))
    unanchored = And(Eq(get(pair, "whole_document"), L(True)), Not(outside))
    invalid = Let("frame", edit_frame(pair), IfThenElse(get(frame, "valid"),
                  And(Eq(Count(pairs), L(1)), Or(Not(exact), unanchored)), L(True)))
    useful = And(Eq(Count(roots), L(1)), Not(Exists(pairs, "pair", invalid)))
    width = Sum(pairs, "pair", Plus(Count(get(pair, "before")), Count(get(pair, "after"))))
    groups = MapList(pairs, "pair", Vec(get(pair, "groups"), get(pair, "result_groups")))
    places = get(V("option"), "occurrences")
    intervals = ZipWith(at(places, 0), at(places, 1), "a", "b", Vec(V("a"), V("b")))
    changed = MapList(indices, "i", Vec(at(at(places, 0), V("i")), at(at(places, 1), V("i"))))
    single = Vec(MapSet(intervals, "bounds", V("bounds")), Vec(changed, groups))
    evidence = IfThenElse(Eq(Count(pairs), L(1)), single, Vec(places, groups))
    rating = record(unit=unit, width=width, size=get(V("option"), "size"), examples=Count(pairs),
                    role=IfThenElse(Eq(get(V("reading"), "parent_field"), L(True)), L(1), L(0)),
                    evidence=evidence)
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
        ("many", best(V("rated"), "examples", Argmax)), ("equal", best(V("many"), "width")),
        ("finalists", IfThenElse(Eq(get(at(V("equal"), 0), "examples"), L(1)), most_specific(V("equal")), V("equal"))),
        ("names", names), ("top", at(V("finalists"), 0)),
        IfThenElse(Eq(Count(distinct), L(1)), selected, record(status=L("ambiguous_unit"), alternatives=V("names"))))
    rated = FilterList(ratings, "item", Not(Eq(V("item"), L(None))))
    return IfThenElse(complete, Let("rated", rated, IfThenElse(Gt(Count(V("rated")), L(0)), ranked, NEED)), NEED)
