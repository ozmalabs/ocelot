"""Graph terms for learning insertions beside an intact, variable-width record."""
from scripts.practice_seed_lib import at, bind, choose, concat, get, record
from scripts.track_i_seed_lib import (
    A, And, AntiUnify, Argmax, Count, Covers, Eq, Exists, FilterList, Gt, IfThenElse, In, IndexedMap,
    L, Let, Lte, MapList, MapSet, Minus, Not, Or, Pick, Plus, Slice, V, Vec, ZipWith,
)


def start(g):
    return at(g, 0)


def end(g):
    return at(g, 1)


def kind(g):
    return at(g, 2)


def children(groups):
    return Slice(groups, L(1), L(None))


def surround(wrap, middle, n, shift):
    # Preserve all observed groups inside the copied item, including
    # descendants of the variable group. The caller reparses this tree.
    left, right = get(wrap, "left"), get(wrap, "right")
    move = Count(left)
    root = Vec(L(0), Plus(Plus(move, n), Count(right)), get(wrap, "kind"))
    prefix = concat(Vec(root), get(wrap, "prefix"))
    tail = shift(get(wrap, "suffix"), Plus(move, n))
    return concat(concat(prefix, shift(middle, move)), tail)


def additions(located, root_span, shift, before, after, old, new):
    i, j = V("i"), V("j")
    whole = And(root_span(old, Count(before)), root_span(new, Count(after)),
                Eq(start(at(old, 1)), L(0)), Eq(end(at(old, 1)), Count(before)),
                Eq(Count(V("hits")), L(1)), Gt(Count(after), Count(before)))
    prefix = FilterList(children(new), "g", Lte(end(V("g")), i))
    tail = FilterList(children(new), "g", Lte(j, start(V("g"))))
    wrapper = record(kind=kind(at(old, 0)), left=Slice(after, L(0), i), right=Slice(after, j, L(None)),
                     prefix=prefix, suffix=shift(tail, Minus(L(0), j)))
    # Permit either side to be empty. Every nonempty addition must
    # contain a complete group and replay the whole revised tree.
    replay = And(Or(Eq(i, L(0)), Gt(Count(prefix), L(0))),
                 Or(Eq(j, Count(after)), Gt(Count(tail), L(0))),
                 Eq(new, surround(V("wrap"), children(old), Count(before), shift)))
    checked = Let("wrap", wrapper, IfThenElse(replay, V("wrap"), L(None)))
    return bind(("hits", located(after, before, free=True)), ("i", at(V("hits"), 0)),
                ("j", Plus(i, Count(before))), IfThenElse(whole, checked, L(None)))


def single_child(ordinary, located, root_span, shift, example=None):
    # A bare field beside a new sibling (for example a comment)
    # can move the first group past the old delimiter. The old
    # single child defines a second possible reading. Preserve
    # both exterior slices and check every boundary by replay.
    def field(key):
        return A("ex", key) if example is None else get(example, key)

    before, after = field("before"), field("after")
    old, new = field("groups"), field("result_groups")
    first = at(old, 1)
    a, b = start(first), end(first)
    c = Plus(b, Minus(Count(after), Count(before)))

    def inside(groups, stop):
        return Not(Exists(children(groups), "g", Or(Gt(a, start(V("g"))), Gt(end(V("g")), stop))))

    compatible = And(Gt(Count(after), Count(before)), Lte(Count(after), L(128)),
                     root_span(old, Count(before)), root_span(new, Count(after)),
                     inside(old, b), inside(new, c), Eq(Slice(before, L(0), a), Slice(after, L(0), a)),
                     Eq(Slice(before, b, L(None)), Slice(after, c, L(None))))
    candidate = record(valid=L(True), left=a, right=Minus(Count(before), b))
    replay = additions(located, root_span, shift, V("part"), V("changed"), V("source"), V("result"))
    check = bind(("part", Slice(before, a, b)), ("changed", Slice(after, a, c)),
                 ("source", portion(old, a, b, shift)), ("result", portion(new, a, c, shift)),
                 IfThenElse(Eq(replay, L(None)), V("usual"), candidate))
    return Let("usual", ordinary, IfThenElse(get(V("usual"), "valid"), V("usual"),
                                             IfThenElse(compatible, check, V("usual"))))


def shape(groups, a, b):
    # Close one complete child into a slot. Compare the remaining
    # ancestor and sibling boundaries independently of that child's size.
    def close(i):
        return IfThenElse(Lte(b, i), Minus(i, Minus(b, a)), i)

    g = V("g")
    outside = FilterList(children(groups), "g", Not(And(Lte(a, start(g)), Lte(end(g), b))))
    return MapList(outside, "g", Vec(close(start(g)), close(end(g)), kind(g)))


def outer(fields, a, b):
    return concat(Slice(fields, L(0), a), Slice(fields, b, L(None)))


def slots(layout, result):
    fields = A("ex", "after" if result else "before")
    groups = A("ex", "result_groups" if result else "groups")
    a, b = start(V("slot")), end(V("slot"))
    proper = FilterList(children(groups), "slot", Gt(Count(fields), Minus(b, a)))
    return MapSet(proper, "slot", record(left=a, right=Minus(Count(fields), b), kind=kind(V("slot")),
                                          shape=shape(groups, a, b), layout=layout(outer(fields, a, b))))


def unique_slot(layout, found, *, result=False):
    # Use the unique common slot that leaves the most fields exposed.
    # Never choose a different shape by the order of the demonstrations.
    a, b = get(V("slot"), "left"), get(V("slot"), "right")
    common = FilterList(at(V("sets"), 0), "slot", Not(Exists(V("sets"), "s", Not(In(V("slot"), V("s"))))))
    width = Plus(a, b)
    return bind(("sets", MapList(V("training"), "ex", slots(layout, result))), ("common", common),
                ("first", Argmax(V("common"), "slot", width, L(None))),
                ("size", IfThenElse(Eq(V("first"), L(None)), L(0), Let("slot", V("first"), width))),
                ("best", FilterList(V("common"), "slot", Eq(width, V("size")))),
                IfThenElse(Eq(Count(V("best")), L(1)), Let("slot", at(V("best"), 0), found), L(None)))


def learn(located, root_span, shift, layout, scope, constant):
    examples = V("training")
    a, b = get(V("slot"), "left"), get(V("slot"), "right")
    fields = A("ex", "before")
    shell = outer(fields, a, Minus(Count(fields), b))
    sample = MapList(examples, "ex", shell)
    # At least one fixed name of a varying kind must remain visible.
    # Punctuation alone cannot distinguish the operation being shown.
    varying = MapSet(FilterList(V("mask"), "f", Not(constant(V("f")))), "f", at(V("f"), 0))
    anchor = And(Eq(Count(FilterList(V("mask"), "f", Not(constant(V("f"))))), L(1)),
                 Exists(V("mask"), "f", And(constant(V("f")), In(at(V("f"), 0), V("variable")))))
    result = record(method=L("surround"), wrap=V("wrap"), slot=V("slot"), before=V("mask"), scope=scope)
    taught = bind(("mask", AntiUnify(sample)), ("variable", varying),
                  IfThenElse(anchor, result, L(None)))
    identify = unique_slot(layout, taught)
    change = additions(located, root_span, shift, A("ex", "before"), A("ex", "after"),
                       A("ex", "groups"), A("ex", "result_groups"))
    wrappers = MapSet(examples, "ex", change)
    consistent = And(Eq(Count(V("wrappers")), L(1)), Not(In(L(None), V("wrappers"))))
    valid = And(Lte(Count(examples), L(16)), Gt(Count(MapSet(examples, "ex", Count(fields))), L(1)),
                Not(Exists(examples, "ex", Or(Gt(Count(A("ex", "after")), L(128)),
                                             Gt(Count(A("ex", "groups")), L(64))))))
    try_wrap = Let("wrappers", wrappers, IfThenElse(consistent, Let("wrap", Pick(V("wrappers")), identify), L(None)))
    return IfThenElse(valid, try_wrap, L(None))


def portion(groups, first, last, shift):
    touching = FilterList(children(groups), "g", And(Gt(end(V("g")), first), Gt(last, start(V("g")))))
    body = shift(touching, Minus(L(0), first))
    return concat(Vec(Vec(L(0), Minus(last, first), kind(at(groups, 0)))), body)


def windows(fields, groups, slot, mask, shift):
    # Recover the boundaries of the whole demonstrated item from a
    # possible slot. A crossing group would change the exterior shape.
    g = V("slot")
    a, b = get(slot, "left"), get(slot, "right")
    i, j = Minus(start(g), a), Plus(end(g), b)
    possible = FilterList(children(groups), "slot", And(Eq(kind(g), get(slot, "kind")),
                           Lte(a, start(g)), Lte(j, Count(fields))))
    outside = concat(Slice(fields, i, start(g)), Slice(fields, end(g), j))
    outline = shape(portion(groups, i, j, shift), a, Minus(end(g), i))
    fit = And(Covers(mask, outside), Eq(outline, get(slot, "shape")))
    return MapList(FilterList(possible, "slot", fit), "slot", Vec(i, j))


def already(fields, groups, addition, expected, shift, located):
    # A comment or another item may separate an earlier insertion from
    # the target. Require a complete sibling with the learned structure.
    # For example, a method definition can contain the same fields.
    i = V("offset")
    got = portion(groups, i, Plus(i, Count(addition)), shift)
    return Exists(located(fields, addition, free=True), "offset",
                  Eq(shift(children(got), L(0)), shift(expected, L(0))))


def partial(fields, groups, wrap, shift, outer_limits):
    # One sibling or an isolated annotation is enough to withhold
    # a second insertion. Compare sibling contents independently of
    # the length of the copied child. Never ignore layout to *apply*.
    left, right = get(wrap, "left"), get(wrap, "right")
    data = concat(left, right)
    prefix, suffix = get(wrap, "prefix"), get(wrap, "suffix")
    pieces = concat(prefix, shift(suffix, Count(left)))
    body = Vec(L(0), Count(V("extra")), get(wrap, "kind"))

    def visible(cell, annotation=False):
        parts = {"type": "Split", "text": at(cell, 0), "sep": L("/")}
        last = at(V("path"), Minus(Count(V("path")), L(1)))
        role = V("role")
        keep = And(Not(Eq(role, L("gap"))), Not(Eq(role, L("relative_gap"))), Not(Eq(role, L("relative_tail"))))
        if annotation:
            keep = And(keep, Not(Eq(role, at(cell, 1))))
        return bind(("path", parts), ("role", last), keep)

    def siblings(items, tree):
        n = Count(items)
        part = Slice(items, V("a"), Minus(n, V("b")))
        tokens = FilterList(part, "token", visible(V("token")))
        spans = ZipWith(at(V("edges"), 1), at(V("edges"), 2), "a", "b", tokens)
        return Let("edges", outer_limits(tree, n), spans)

    added = siblings(V("extra"), concat(Vec(body), V("pieces")))
    outside = Not(Exists(V("pieces"), "g", And(Lte(start(V("g")), V("i")), Gt(end(V("g")), V("i")))))
    note = And(outside, visible(V("cell"), annotation=True), In(V("cell"), fields))
    found = In(L(True), IndexedMap(V("extra"), "cell", "i", note))
    return bind(("extra", data), ("pieces", pieces), ("added", added),
                Or(found, Exists(siblings(fields, groups), "part", In(V("part"), V("added")))))


def apply(fields, groups, learned, context, shift, root_span, outer_limits):
    wrap = learned("wrap")
    start_at, end_at = V("start"), V("end")
    left, right = get(wrap, "left"), get(wrap, "right")
    before = portion(groups, start_at, end_at, shift)
    after = surround(wrap, children(V("portion")), Minus(end_at, start_at), shift)
    template = record(before=V("portion"), after=after, trial=L(False), surround=L(True))
    fragment = Slice(fields, start_at, end_at)
    output = concat(concat(left, fragment), right)
    present = partial(fields, groups, wrap, shift, outer_limits)
    preview = bind(("start", start(at(V("hits"), 0))), ("end", end(at(V("hits"), 0))),
                   ("portion", before),
                   IfThenElse(present, record(status=L("target_present")),
                              record(start=start_at, end=end_at, bounds=template,
                                     inner=record(status=L("prediction"), output=output))))
    hits = windows(fields, groups, learned("slot"), learned("before"), shift)
    lost = {"type": "Difference", "a": learned("scope"), "b": context}
    ambiguous = record(status=L("multiple_sites"), positions=MapList(V("hits"), "hit", start(V("hit"))))
    outside = record(status=L("outside_pattern"))
    result = Let("hits", hits, choose(
        (Eq(Count(V("hits")), L(0)), outside), (Gt(Count(V("hits")), L(1)), ambiguous),
        (Gt(Count(lost), L(0)), record(status=L("uncertain_scope"), missing=Vec(lost))),
        default=preview))
    compatible = And(root_span(groups, Count(fields)), Eq(kind(at(groups, 0)), get(wrap, "kind")))
    return IfThenElse(compatible, result, outside)
