"""Offline graph terms for an introduced field and a later use in one record."""
from scripts.practice_seed_lib import at, bind, choose, concat, get, record
from scripts.practice_surround import children, end, kind, start
from scripts.track_i_seed_lib import (
    A, And, Argmax, Count, Eq, Exists, FilterList, Gt, IfThenElse, In, IndexedMap, L, Let,
    Lte, MapList, MapSet, MinOver, Minus, Not, Or, Plus, Slice, V, Vec,
)


def prior(fields, groups, point):
    # The enclosing window is trimmed before induction. Retain one
    # preceding sibling and its separator to identify the later site.
    g = V("g")
    earlier = FilterList(children(groups), "g", Lte(end(g), point))
    first = MinOver(FilterList(V("earlier"), "g", Eq(end(g), V("last"))), "g", start(g), point)
    return bind(
        ("earlier", earlier), ("last", end(Argmax(V("earlier"), "g", end(g), L(None)))), ("first", first),
        choose((Eq(point, L(0)), Vec()),
               (And(Gt(point, V("first")), Lte(Minus(point, V("first")), L(64))),
                Slice(fields, V("first"), point)), default=L(None)))


def observe():
    frame = A("ex", "frame")
    growing = And(get(frame, "valid"), Gt(Count(A("ex", "after")), Count(A("ex", "before"))))
    return IfThenElse(growing, prior(A("ex", "before"), A("ex", "groups"), get(frame, "left")), L(None))


def selected(groups, a, b):
    g = V("g")
    return FilterList(children(groups), "g", And(Lte(a, start(g)), Gt(b, start(g))))


def opening(groups, a, b):
    # A group beginning in the replacement may enclose a later,
    # variable-width argument. Retain its end in the unchanged suffix.
    g = V("g")
    relative = Vec(Minus(start(g), a), IfThenElse(Gt(end(g), b), L(None), Minus(end(g), a)), kind(g))
    return MapList(selected(groups, a, b), "g", relative)


def surroundings(groups, a, b):
    g = V("g")
    enclosing = FilterList(children(groups), "g", And(Gt(a, start(g)), Gt(end(g), a)))
    return MapList(enclosing, "g", Vec(kind(g), Lte(b, end(g))))


def bridge(addition, use, original):
    # A single new value of an already observed kind must connect
    # the introduction to the use. Punctuation shared with the input
    # cannot supply that evidence.
    x, y = V("x"), V("y")

    def once(row):
        return Eq(Count(FilterList(row, "y", Eq(x, y))), L(1))

    fresh = And(once(addition), once(use), Not(In(x, original)),
                Exists(original, "y", Eq(at(x, 0), at(y, 0))))
    return FilterList(addition, "x", fresh)


def spelling(text, aliases):
    mapped = {"type": "DictGet", "dict": aliases, "key": text}
    return Let("alias", mapped, IfThenElse(Eq(V("alias"), L(None)), text, V("alias")))


def shape():
    before, after = A("ex", "groups"), A("ex", "result_groups")
    a, b = V("a"), V("b")
    delta, width = V("delta"), V("width")
    begin = Plus(a, width)
    new = get(delta, "new")
    return record(
        previous=A("ex", "predecessor"), root=kind(at(before, 0)), following=kind(at(before, 1)),
        introduce=Slice(A("ex", "after"), L(0), width), remove=get(delta, "old"), use=new,
        introduced=selected(after, L(0), width),
        enclosing=surroundings(before, a, b), old=opening(before, a, b),
        replacement=opening(after, begin, Plus(begin, Count(new))))


def contrast(residual, root_span):
    # Use the next *whole sibling* in the revised tree to align the
    # original. The common middle can have any length. Both changes
    # must be bounded and the preserved sibling must stay intact.
    before, after = A("ex", "before"), A("ex", "after")
    old, new = A("ex", "groups"), A("ex", "result_groups")
    g, row, width, delta = V("g"), V("row"), V("width"), V("delta")
    following = FilterList(children(new), "g", Lte(end(at(new, 1)), start(g)))
    aligned = And(root_span(old, Count(before)), root_span(new, Count(after)),
                  Eq(start(at(old, 1)), L(0)), Eq(start(at(new, 1)), L(0)),
                  Gt(width, L(0)), Lte(width, L(64)))
    ready = And(Lte(end(at(old, 1)), V("a")), Gt(V("b"), V("a")),
                Lte(Count(get(delta, "old")), L(64)), Gt(Count(get(delta, "new")), L(0)),
                Lte(Count(get(delta, "new")), L(64)))
    connected = And(Gt(Count(get(row, "old")), L(0)), Gt(Count(get(row, "replacement")), L(0)),
                    Not(Exists(get(row, "enclosing"), "item", Not(at(V("item"), 1)))),
                    Eq(Count(V("links")), L(1)))
    link = at(V("links"), 0)
    outcome = record(row=row, link=link, name=spelling(at(link, 1), A("ex", "spellings")), left=get(delta, "left"),
                     right=get(delta, "right"), middle=Slice(before, L(0), V("a")))
    evidence = bind(("row", shape()), ("links", bridge(get(row, "introduce"), get(row, "use"), before)),
                    IfThenElse(connected, outcome, L(None)))
    compare = bind(
        ("delta", residual(before, Slice(after, width, L(None)))),
        ("a", Count(get(delta, "left"))), ("b", Minus(Count(before), Count(get(delta, "right")))),
        IfThenElse(ready, evidence, L(None)))
    return Let("width", start(at(following, 0)), IfThenElse(aligned, compare, L(None)))


def combine(*parts):
    row = parts[0]
    for part in parts[1:]:
        row = concat(row, part)
    return row


def piece(key):
    return get(get(V("pair"), "change"), key)


def splice(fields):
    return combine(
        Slice(fields, L(0), V("insert")), piece("introduce"), Slice(fields, V("insert"), V("a")),
        piece("use"), Slice(fields, V("b"), L(None)))


def tree(groups, shift):
    # Keep the original tree before and between the edits. An enclosing
    # group gets the new end of the same child in the untouched suffix.
    index, a, b = V("insert"), V("a"), V("b")
    width, move = Count(piece("introduce")), V("move")
    g, h = V("g"), V("h")
    root = at(groups, 0)
    head = Vec(Vec(L(0), Plus(end(root), move), kind(root)))
    left = FilterList(children(groups), "g", Lte(end(g), index))
    between = MapList(selected(groups, index, a), "g",
                      Vec(Plus(start(g), width), Plus(end(g), IfThenElse(Gt(end(g), a), move, width)), kind(g)))
    right = FilterList(children(groups), "g", Lte(b, start(g)))

    def extended(group):
        return Eq(end(group), L(None))

    pending = FilterList(selected(groups, a, b), "g", Gt(end(g), b))
    use = piece("replacement")
    old_end = at(V("ends"), Count(FilterList(Slice(use, L(0), V("j")), "h", extended(h))))
    new_start = Plus(a, width)
    stop = IfThenElse(extended(g), Plus(end(old_end), move), Plus(new_start, end(g)))
    changed = IndexedMap(use, "g", "j", Vec(Plus(new_start, start(g)), stop, kind(g)))
    shape = combine(head, left, shift(piece("introduced"), index), between, changed, shift(right, move))

    def kinds(spans):
        return MapList(spans, "h", kind(h))

    matched = Eq(kinds(V("ends")), kinds(FilterList(use, "h", extended(h))))
    return bind(("move", Plus(width, Minus(Count(piece("use")), Count(piece("remove"))))),
                ("ends", pending), IfThenElse(matched, shape, L(None)))


def find(fields, groups, located, shift, *, replay=False, reserved=None):
    # Both places must be unique in this record. Refuse a second
    # interpretation even if one place would yield a better context.
    index, a, b = V("insert"), V("a"), V("b")
    first, left, right = (get(V("pair"), key) for key in ("first", "left", "right"))
    previous, name = piece("previous"), get(V("pair"), "name")
    if replay:
        # The input has been cut at a whole sibling for this observation.
        # Its predecessor was measured before that cut.
        positions = Vec(L(0))
        spellings = A("ex", "spellings")
        taken = In(name, A("ex", "reserved"))
        prior_matches = Eq(previous, A("ex", "predecessor"))
    else:
        document = A("request", "document")
        spellings = at(get(document, "spellings"), V("case_index"))
        inner = at(get(document, "enclosed"), V("case_index"))
        taken = Or(In(name, reserved), In(name, inner))
        cue = concat(previous, first)
        starts = located(fields, cue, free=True)
        positions = IfThenElse(Eq(Count(previous), L(0)), Vec(L(0)),
                               MapList(starts, "offset", Plus(V("offset"), Count(previous))))
        prior_matches = Eq(previous, prior(fields, groups, index))
    g = V("g")
    sibling = at(FilterList(children(groups), "g", Eq(start(g), index)), 0)
    separate = Not(Exists(children(groups), "g", And(Gt(index, start(g)), Gt(end(g), index))))
    matches = And(
        Eq(kind(at(groups, 0)), piece("root")), separate, prior_matches,
        Eq(kind(sibling), piece("following")), Lte(end(sibling), a),
        Eq(Slice(fields, index, Plus(index, Count(first))), first),
        Lte(Plus(index, Count(left)), a), Eq(Slice(fields, Minus(a, Count(left)), a), left),
        Eq(Slice(fields, b, Plus(b, Count(right))), right),
        Eq(opening(groups, a, b), piece("old")), Eq(surroundings(groups, a, b), piece("enclosing")))
    proposed = record(status=L("prediction"), output=splice(fields),
                      window=record(start=index, end=b, groups=V("rebuilt")))
    outside = record(status=L("outside_pattern"))
    result = Let("rebuilt", tree(groups, shift), IfThenElse(Eq(V("rebuilt"), L(None)), outside, proposed))
    attempt = bind(
        ("insert", at(V("positions"), 0)), ("a", at(V("uses"), 0)),
        ("b", Plus(a, Count(piece("remove")))), IfThenElse(matches, result, outside))
    ambiguous = record(status=L("multiple_sites"), positions=V("uses"))
    value = at(V("item"), 1)
    observed = IfThenElse(Gt(Count(V("aliases")), L(0)), spelling(value, V("aliases")), value)
    unavailable = Or(taken, Exists(fields, "item", Eq(observed, name)))
    return bind(
        ("uses", located(fields, piece("remove"), free=True)), ("positions", positions), ("aliases", spellings),
        choose((Or(unavailable, Not(Eq(Count(V("positions")), L(1)))), outside),
               (Gt(Count(V("uses")), L(1)), ambiguous), (Eq(Count(V("uses")), L(1)), attempt),
               default=outside))


def learn(residual, root_span, common_prefix, reverse, located, shift, scope):
    examples = V("training")
    prepared = And(Eq(A("ex", "isolate"), L(True)), get(A("ex", "frame"), "valid"),
                   Not(Eq(A("ex", "predecessor"), L(None))))
    eligible = And(Gt(Count(examples), L(1)), Lte(Count(examples), L(64)),
                   Not(Exists(examples, "ex", Not(prepared))))
    rows = V("contrasts")

    def unique(key):
        return Eq(Count(MapSet(rows, "row", get(V("row"), key))), L(1))

    def common(key):
        return common_prefix(MapList(rows, "row", Slice(get(V("row"), key), L(0), L(16))))

    same = And(Not(In(L(None), rows)), unique("row"), unique("link"), unique("name"), Not(unique("middle")))
    first = at(rows, 0)
    pair = record(method=L("paired_span"), change=get(first, "row"), name=get(first, "name"), scope=scope,
                  first=common("middle"), left=reverse(common("left")), right=common("right"))
    anchored = And(*(Gt(Count(get(V("pair"), side)), L(0)) for side in ("first", "left", "right")))
    # Replay with the same splice and group reconstruction as for new
    # inputs. Differences outside either change invalidate the whole pair.
    replay = find(A("ex", "before"), A("ex", "groups"), located, shift, replay=True)
    passes = Let("result", replay, And(Eq(get(V("result"), "output"), A("ex", "after")),
                 Eq(get(get(V("result"), "window"), "groups"), A("ex", "result_groups"))))
    proof = And(anchored, Not(Exists(examples, "ex", Not(passes))))
    proposal = Let("pair", pair, IfThenElse(proof, V("pair"), L(None)))
    fit = Let("contrasts", MapList(examples, "ex", contrast(residual, root_span)),
              IfThenElse(same, proposal, L(None)))
    return IfThenElse(eligible, fit, L(None))


def predict(located, shift, context, reserved):
    groups = at(A("request", "groups"), V("case_index"))
    absent = {"type": "Difference", "a": get(V("pair"), "scope"), "b": context}
    return Let("pair", A("pattern", "relation"),
               IfThenElse(Gt(Count(absent), L(0)), record(status=L("outside_pattern")),
                          find(V("case"), groups, located, shift, reserved=reserved)))
