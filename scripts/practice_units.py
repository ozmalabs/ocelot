"""Select a record type for repeated edits or a question about one example."""
from scripts.practice_seed_lib import at, bind, choose, concat, get, record
from scripts.track_i_seed_lib import (
    A, And, AntiUnify, Append, Argmax, Count, Eq, Exists, FilterList, Gt, IfThenElse, In, IndexedMap, L, Let, Lte,
    MapList, MapSet, Minus, N, Not, Or, Pick, Plus, SetT, Slice, Sort, StringConcat, Sum, T, V, Vec, ZipWith,
)

NEED = record(status=L("need_unit"), alternatives=Vec())


def qualified(route, *, canonical=False):
    slot = 2 if canonical else 1
    name = StringConcat(at(at(route, 1), slot), L("."), at(at(route, 0), slot))
    return IfThenElse(Eq(Count(route), L(2)), name, L(None))


def distinct(route):
    return And(Eq(Count(route), L(2)), *(Eq(at(at(route, i), 3), L(1)) for i in (0, 1)))


def address(route):
    return Vec(at(at(route, 0), 0), qualified(route), at(at(route, 1), 0))


def declaration():
    # Pair by the requested identity, never by ordinal or nearest line.
    # See all equal spellings, including nested and wrapped declarations.
    def matches(key):
        route = get(V("entry"), "body_route")
        target = A("view", "canonical")
        return FilterList(A("view", key), "entry", Or(Eq(get(V("entry"), "canonical"), target),
                                                     Eq(qualified(route, canonical=True), target)))

    old, new = V("left"), V("right")
    repeated = Or(Gt(Count(old), L(1)), Gt(Count(new), L(1)))
    missing = Or(Eq(Count(old), L(0)), Eq(Count(new), L(0)))
    first, second = at(old, 0), at(new, 0)
    kind = get(first, "kind")
    # An unqualified name cannot select a method. A qualified name
    # must account for both declarations, including a duplicate
    # owner with no method of the requested name.
    routes = [get(item, "body_route") for item in (first, second)]
    conflict = [And(Eq(qualified(r, canonical=True), A("view", "canonical")), Not(distinct(r))) for r in routes]
    repeated = Or(repeated, *conflict)
    pair = And(Eq(*routes), distinct(routes[0]), Eq(qualified(routes[0]), A("view", "declaration")))
    # Compare the complete outer context on each side of an export.
    direct = And(*(Eq(get(item, "direct"), L(True)) for item in (first, second)))
    outer = get(first, "container")
    wrapped = And(Eq(at(outer, 1), L("declaration")), Eq(outer, get(second, "container")))
    plain = And(Or(direct, wrapped),
                *(Eq(get(item, "name"), A("view", "declaration")) for item in (first, second)))
    valid = And(Eq(kind, get(second, "kind")), Or(plain, pair))
    same = Eq(get(first, "sha256"), get(second, "sha256"))
    choice = choose((repeated, L("ambiguous_declaration")), (missing, L("missing_declaration")),
                    (Not(valid), L("different_scope")), (same, L("unchanged")), default=L("selected"))
    selected = record(status=V("status"), unit=StringConcat(kind, L("/*")), original=first, revised=second)
    return bind(("left", matches("original")), ("right", matches("revised")), ("status", choice),
                IfThenElse(Eq(V("status"), L("selected")), selected,
                           record(status=V("status"), original_count=Count(old), revised_count=Count(new))))


def history_live(examples):
    # A missing record must not turn limited historical evidence
    # into an unrestricted working example on the next induction.
    selected = A("history", "field_choice")
    scope = A("sample", "compiler_scope")
    views = N("sample", "reads_definition")
    ordinary = And(Eq(scope, L(None)), Eq(Count(views), L(0)))
    linked = And(Eq(Count(views), L(1)), In(V("history"), N("practice", "uses_ranges")),
                 In(V("history"), N("agent", "compares_ranges")), Eq(A("history", "owner"), V("agent")),
                 Eq(get(selected, "status"), L("selected")), Eq(get(selected, "unit"), A("practice", "unit")),
                 Eq(A("history", "instruction"), A("sample", "instruction")),
                 Eq(get(A("history", "snapshot"), "path"), A("sample", "source")),
                 Not(Eq(scope, L(None))), Eq(get(selected, "compiler_scope"), scope))
    return Not(Exists(examples, "sample", IfThenElse(ordinary, L(False), Let("history", Pick(views), Not(linked)))))


def compiler_scope(observations, selection, choice):
    # A field in an old snapshot can still have a complete enclosing
    # definition even when the module no longer compiles. Only accept
    # diagnostics strictly outside that definition, on both sides.
    parts = ("original", "revised")
    scopes = {side: get(get(observations, side), "scope") for side in parts}

    def valid(side):
        item, picked = scopes[side], get(selection, side)
        problem = get(item, "error")
        start, last = get(item, "line"), get(item, "last")
        outside = And(Gt(at(problem, 0), L(0)), Lte(at(problem, 0), at(problem, 1)),
                      Or(Gt(start, at(problem, 1)), Gt(at(problem, 0), last)))
        kind, name = get(item, "kind"), get(item, "name")
        span, extent = get(item, "extent"), get(picked, "extent")
        direct = And(Eq(get(picked, "direct"), L(True)), Eq(span, extent),
                     Eq(kind, get(picked, "kind")), Eq(name, get(picked, "name")),
                     Eq(get(item, "sha256"), get(picked, "sha256")))
        route = get(picked, "body_route")
        member = And(distinct(route), Eq(at(at(route, 1), 0), kind), Eq(at(at(route, 1), 1), name),
                     Gt(at(extent, 0), at(span, 0)), Lte(at(extent, 1), at(span, 1)))
        return And(In(kind, Vec(L("class_definition"), L("function_definition"))), Eq(get(item, "column"), L(1)),
                   Or(direct, member), Or(Eq(problem, L(None)), outside))

    error = Or(*(Not(Eq(get(scopes[s], "error"), L(None))) for s in parts))
    agree = And(*(Eq(get(scopes["original"], k), get(scopes["revised"], k)) for k in ("name", "kind")))
    scoped = {"type": "DictMerge", "a": V("choice"), "b": record(compiler_scope=record(**scopes))}
    verified = And(agree, *(valid(s) for s in parts))
    limited = IfThenElse(verified, scoped, record(status=L("unreadable_declaration")))
    needed = And(error, Eq(get(V("choice"), "status"), L("selected")))
    return Let("choice", choice, IfThenElse(needed, limited, V("choice")))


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
        "effects": [["set_attr", "view", "field_choice", T(compiler_scope(observations, selection, find))],
                    ["set_attr", "view", "field_readings", T(L(None))]],
    }


def declaration_word(examples, ordinary):
    """Keep every position that names the same kind of declaration in all examples."""
    paths, words = A("ex", "declarations"), A("ex", "instruction")
    routes = A("ex", "body_routes")
    route = at(routes, 0)
    pair = And(distinct(route), Eq(route, at(routes, 1)))
    places = FilterList(at(paths, 0), "place", In(V("place"), at(paths, 1)))
    options = Let("plain", places, IfThenElse(pair, Append(V("plain"), address(route)), V("plain")))

    # A word can be a verb in one position and a name in another.
    # Retain both positions until the other examples can distinguish
    # them. A spelling with competing owners has no unique reading.
    same = Eq(at(V("place"), 1), at(V("word"), 1))
    matches = FilterList(V("places"), "place", same)
    role = dict(kind=at(V("hit"), 0), index=V("slot"), declaration=L(True))
    entry = IfThenElse(Eq(Count(V("hit")), L(3)), record(**role, outer=at(V("hit"), 2)), record(**role))
    each = bind(("matches", matches), ("hit", at(V("matches"), 0)),
                IfThenElse(Eq(Count(V("matches")), L(1)), entry, L(None)))
    readings = IndexedMap(words, "word", "slot", each)
    supported = Let("places", options, MapSet(FilterList(readings, "r", Not(Eq(V("r"), L(None)))), "r", V("r")))

    # Anti-unification of sets is their intersection. A role survives
    # only if every demonstration names it and its values vary.
    facts = IfThenElse(Eq(paths, L(None)), SetT(), supported)
    shared = AntiUnify(MapList(examples, "ex", facts))
    values = MapSet(examples, "ex", at(words, get(V("role"), "index")))
    varied = FilterList(shared, "role", Gt(Count(values), L(1)))
    size = Count(V("roles"))
    return Let("roles", varied, choose((Eq(size, L(1)), at(V("roles"), 0)),
                                       (Gt(size, L(1)), L(None)), default=ordinary))


def declaration_match(scope, expected, index, direct):
    document = A("request", "document")
    paths = get(document, "declarations")
    route = at(get(document, "body_routes"), index)
    owner = get(scope, "outer")
    # Compare the assembled text with the instruction word directly.
    # Inside a tuple a text surface and a stored word remain distinct.
    here = V("here")
    member = Let("here", route,
                 And(distinct(here), Eq(at(at(here, 0), 0), at(expected, 0)),
                     Eq(at(at(here, 1), 0), owner), Eq(qualified(here), at(expected, 1))))
    # A duplicate at file scope may have no calls at all. Count
    # declarations independently of the candidate occurrences.
    one = Or(Not(Eq(Count(route), L(1))), Eq(at(at(route, 0), 3), L(1)))
    simple = And(one, In(expected, at(paths, index)))
    matches = IfThenElse(Eq(owner, L(None)), simple, member)
    return IfThenElse(Eq(get(scope, "declaration"), L(True)), matches, direct)


def indirect_scope(scope):
    # Both an inner use and a direct use can be described by the
    # same outer name. Never silently pick the remaining nested use.
    paths = get(A("request", "document"), "declarations")
    name = at(at(A("request", "instruction"), get(scope, "index")), 1)
    owner = Vec(get(scope, "kind"), name)
    path = at(paths, V("i"))
    nested = In(owner, Slice(path, L(1), L(None)))
    uncertain = And(Eq(get(V("answer"), "status"), L("prediction")), nested)
    flags = IndexedMap(V("candidates"), "answer", "i", uncertain)
    return And(Eq(get(scope, "declaration"), L(True)), In(L(True), flags))


def field_role(roles, side, absent):
    places = get(V("role"), side)
    test = And(Eq(Count(places), L(1)), Eq(Count(get(V("role"), absent)), L(0)))
    return FilterList(roles, "role", test)


def explains(before, after, words):
    position = V("position")
    # Bind each whole field to its explicit word. Position equality
    # alone would also cover unrelated replacements and renames.
    def named(fields, key):
        word = get(at(V(key), 0), "index")
        return Eq(at(at(fields, position), 1), at(at(words, word), 1))

    earlier, later = at(before, position), at(after, position)
    return And(Eq(Count(before), Count(after)), Eq(at(earlier, 0), at(later, 0)),
               Not(Eq(earlier, later)), named(before, "removed"), named(after, "added"),
               Eq(Slice(before, L(0), position), Slice(after, L(0), position)),
               Eq(Slice(before, Plus(position, L(1)), L(None)),
                  Slice(after, Plus(position, L(1)), L(None))))


def protect_context(candidate, check):
    # Run every binding check on the proposed output before the
    # instructor can see it. A failed check cannot become a choice.
    gap = get(V("raw"), "pending_context")
    ask = record(status=L("uncertain_scope"), missing=gap, proposal=V("checked"))
    keep = record(status=L("uncertain_scope"), missing=gap)
    return bind(("raw", candidate), ("checked", check(V("raw"))),
                IfThenElse(Eq(gap, L(None)), V("checked"),
                           IfThenElse(Eq(V("raw"), V("checked")), ask, keep)))


def context_review(indexes, item, plain):
    # One explicit change to a whole field in a named declaration.
    # More than one possible input, or an existing result at any
    # position in this scope, is a question this reply cannot answer.
    doc, words = A("request", "document"), A("request", "instruction")
    cases, answers = A("request", "cases"), A("request", "answers")
    roles, relation = A("request", "word_roles"), A("pattern", "relation")
    scope = get(relation, "enclosing")
    expected = Vec(get(scope, "kind"), at(at(words, get(scope, "index")), 1))
    index, pos = at(indexes, 0), V("position")
    source, response = at(cases, index), at(answers, index)
    result = get(get(response, "proposal"), "output")
    old, new = at(source, pos), at(result, pos)
    route = at(get(doc, "body_routes"), index)
    top = And(Eq(Count(route), L(1)), Eq(at(at(route, 0), 3), L(1)),
              Eq(Slice(at(route, 0), L(0), L(2)), expected))
    owner = IfThenElse(Eq(get(scope, "outer"), L(None)), top,
                       declaration_match(scope, expected, index, L(False)))
    conflict = And(Not(Eq(V("j"), index)),
                   Or(In(old, V("other")), In(new, V("other"))),
                   declaration_match(scope, expected, V("j"), L(False)))
    competing = IndexedMap(cases, "other", "j", conflict)
    one = And(Eq(Count(V("removed")), L(1)), Eq(Count(V("added")), L(1)),
              Eq(pos, at(get(at(V("added"), 0), "outputs"), 0)), explains(source, result, words),
              plain(at(old, 1)), plain(at(new, 1)), owner, Not(In(L(True), competing)))
    choice = record(choice=L("use"), covers=indexes)
    offer = record(described=L(True), instruction=words, index=index, context_review=L(True),
                   site_items=MapList(indexes, "i", item), site_sets=Vec(choice))
    decide = bind(("removed", field_role(roles, "inputs", "outputs")),
                  ("added", field_role(roles, "outputs", "inputs")),
                  ("position", at(get(at(V("removed"), 0), "inputs"), 0)),
                  IfThenElse(one, offer, L(None)))
    # Do not present a competing choice alongside another question,
    # permit a partial answer, or extend this review to a batch.
    quiet = In(get(V("a"), "status"), Vec(L("outside_pattern"), L("unchanged"), L("target_present"),
                                          L("preserved"), L("uncertain_scope")))
    clear = And(Eq(Count(indexes), L(1)), Eq(Count(roles), L(3)),
                Eq(get(scope, "declaration"), L(True)), Eq(get(relation, "span"), L(None)),
                Eq(get(relation, "rename"), L(None)), Eq(get(relation, "exchange"), L(None)),
                Eq(A("request", "within"), L(False)), Eq(A("request", "answer_scope"), L(None)),
                Eq(get(doc, "targets"), L(None)), Not(Eq(get(doc, "path"), L(None))),
                Eq(Count(get(doc, "kept")), L(0)), Eq(Count(A("pattern", "exclusions")), L(0)),
                Not(Eq(get(response, "proposal"), L(None))), Not(Exists(answers, "a", Not(quiet))))
    return IfThenElse(clear, decide, L(None))


def nested_edit(predictions, verified):
    # An old spelling may contain another occurrence of this same
    # grammatical unit. Permit a *specific* removal only for a named
    # replacement at an explicit address with a matching demonstration.
    # A whole qualified name is an address only with a unique owner
    # and member verified against the instruction in this document.
    position, readings = V("position"), A("ex", "field_shape")
    roles, target = A("request", "word_roles"), get(A("request", "document"), "targets")
    index = get(at(V("rows"), 0), "index")
    source, result = at(A("request", "cases"), index), get(at(V("rows"), 0), "output")

    example = A("ex", "before")
    original, revised = (at(at(at(readings, side), position), 1) for side in (0, 1))
    same = And(Eq(at(original, 1), L(1)),
               Eq(at(at(example, position), 0), at(at(source, position), 0)),
               explains(example, A("ex", "after"), A("ex", "instruction")))
    witnesses = FilterList(N("practice", "binding_example"), "ex", And(Not(Eq(readings, L(None))), same))
    signatures = MapSet(witnesses, "ex", Vec(position, original, revised))
    # The prior tree must match the example. The new tree will be
    # measured independently on readback. Resolve the disappearing
    # occurrence here, including coincident outer and inner starts.
    document = A("request", "document")
    enclosing = get(A("pattern", "relation"), "enclosing")
    member = at(at(A("request", "instruction"), get(enclosing, "index")), 1)
    label = Vec(get(enclosing, "kind"), member)
    untargeted = Eq(target, L(None))
    owner = And(untargeted, Eq(Count(roles), L(3)), Not(Eq(get(enclosing, "outer"), L(None))),
                declaration_match(enclosing, label, index, L(False)))
    observations = IfThenElse(untargeted, get(document, "member_fields"), get(document, "target_fields"))
    evidence = V("reading")
    field = at(evidence, 2)
    qualifies = And(Eq(at(evidence, 0), index), Eq(at(evidence, 1), at(V("form"), 0)),
                    Eq(at(evidence, 3), at(V("form"), 1)))
    candidates = FilterList(observations, "reading", qualifies)
    matches = FilterList(V("forms"), "form", Eq(Count(candidates), L(1)))
    inside = And(Gt(V("j"), index), Lte(at(field, 0), at(V("span"), 0)),
                 Lte(at(V("span"), 1), at(field, 1)))
    ranges = IndexedMap(get(document, "extents"), "span", "j", IfThenElse(inside, V("j"), L(None)))
    contained = FilterList(ranges, "j", Not(Eq(V("j"), L(None))))
    receipt = record(index=index, field=field, column=at(evidence, 1),
                     removed=at(V("inside"), 0), original=at(V("form"), 1), result=at(V("form"), 2))
    resolve = bind(("form", at(V("matches"), 0)), ("reading", at(candidates, 0)), ("inside", contained),
                   IfThenElse(And(Eq(Count(V("inside")), L(1)), Eq(at(at(V("form"), 2), 1), L(0))),
                              receipt, L(None)))
    offered = bind(("forms", signatures), ("matches", matches),
                   IfThenElse(Eq(Count(V("matches")), L(1)), resolve, L(None)))
    allowed = And(Eq(Count(V("rows")), L(1)), Or(In(index, target), owner), verified,
                  Eq(Count(A("pattern", "exclusions")), L(0)),
                  Eq(Count(V("removed")), L(1)), Eq(Count(V("added")), L(1)),
                  Eq(position, at(get(at(V("added"), 0), "outputs"), 0)),
                  explains(source, result, A("request", "instruction")))
    current = bind(("agent", A("request", "owner")), ("practice", A("request", "lesson")), ("rows", predictions),
                   ("removed", field_role(roles, "inputs", "outputs")), ("added", field_role(roles, "outputs", "inputs")),
                   ("position", at(get(at(V("removed"), 0), "inputs"), 0)),
                   IfThenElse(allowed, offered, L(None)))
    owners = FilterList(roles, "part", And(Not(Eq(get(V("part"), "subject"), L(None))),
                        Eq(Count(get(V("part"), "inputs")), L(0)), Eq(Count(get(V("part"), "outputs")), L(0))))
    direct = And(Eq(A("pattern", "method"), L("instruction")), Eq(A("request", "within"), L(False)),
                 Not(Eq(observations, L(None))), Eq(Count(get(document, "kept")), L(0)),
                 Eq(A("request", "testing"), L(None)),
                 Or(Eq(Count(roles), L(2)), And(Eq(Count(roles), L(3)), Eq(Count(owners), L(1)))))
    return IfThenElse(direct, current, L(None))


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
