"""Author graph terms for retaining a subtree and routing fields around it."""
from scripts.practice_seed_lib import at, bind, choose, concat, get, record
from scripts.practice_surround import end, kind, outer, portion, start, unique_slot, windows
from scripts.track_i_seed_lib import (
    A, And, AntiUnify, Count, Eq, Exists, FilterList, Gt, IfThenElse, In, IndexedMap,
    L, Let, Lte, MapList, MapSet, Minus, Not, Or, Pick, Plus, Slice, V, Vec,
)


def separate(fields, groups, slot, shift):
    # Keep the full subtree, including the order and kinds of its descendants.
    # Normalise the rest so the same bounds fit independent subtree lengths.
    a, b = get(slot, "left"), Minus(Count(fields), get(slot, "right"))
    g = V("g")
    inside = And(Lte(a, start(g)), Lte(end(g), b))
    part = FilterList(groups, "g", inside)
    tail = FilterList(groups, "g", Lte(b, start(g)))
    encloses = And(Lte(start(g), a), Lte(b, end(g)), Not(inside))
    head = FilterList(groups, "g", Or(Lte(end(g), a), encloses))
    prefix = MapList(head, "g", Vec(start(g), IfThenElse(encloses, Minus(end(g), b), end(g)),
                                    kind(g), encloses))
    body = record(fields=Slice(fields, a, b), groups=shift(part, Minus(L(0), a)))
    frame = record(prefix=prefix, suffix=shift(tail, Minus(L(0), b)), left=a)
    return record(outside=outer(fields, a, b), body=body, frame=frame)


def restore(frame, body, shift):
    left = get(frame, "left")
    right = Plus(left, Count(get(body, "fields")))
    g = V("g")
    prefix = MapList(get(frame, "prefix"), "g", Vec(
        start(g), IfThenElse(at(g, 3), Plus(right, end(g)), end(g)), kind(g)))
    return concat(concat(prefix, shift(get(body, "groups"), left)), shift(get(frame, "suffix"), right))


def valid(part, slot, groups, shift):
    body = get(part, "body")
    size = Count(get(body, "fields"))
    whole = FilterList(get(body, "groups"), "g", And(Eq(start(V("g")), L(0)), Eq(end(V("g")), size)))
    return And(Eq(Count(whole), L(1)), Eq(at(whole, 0), Vec(L(0), size, get(slot, "kind"))),
               Eq(restore(get(part, "frame"), body, shift), shift(groups, L(0))))


def substitute(outside, index, mask, constant):
    return MapList(mask, "f", IfThenElse(constant(V("f")), V("f"), at(outside, index)))


def learn(layout, scope, constant, root_span, shift):
    # Compare the two sides independently. A changing value must remain
    # visible outside the copied part. Require a literal of the same kind
    # in both masks so punctuation alone cannot identify the operation.
    training, row = V("training"), V("row")
    old, new = V("old"), V("new")
    before, after = V("before"), V("after")
    left, right = get(row, "left"), get(row, "right")
    positions = IndexedMap(before, "f", "i", IfThenElse(constant(V("f")), L(None), V("i")))
    variable = FilterList(positions, "i", Not(Eq(V("i"), L(None))))
    anchor = Exists(before, "f", And(constant(V("f")), In(V("f"), after),
                                     Eq(at(V("f"), 0), at(at(before, V("index")), 0))))
    source = get(left, "outside")
    value = at(source, V("index"))
    exact = And(get(row, "valid"), Eq(get(left, "body"), get(right, "body")),
                Not(In(value, before)), Not(In(value, after)),
                Eq(source, substitute(source, V("index"), before, constant)),
                Eq(get(right, "outside"), substitute(source, V("index"), after, constant)))
    # If the other field always appears inside the retained group, a
    # demonstration using a different value must establish which to copy.
    distinct_source = Exists(V("rows"), "row", Not(In(value, get(get(left, "body"), "fields"))))
    templates = MapSet(V("rows"), "row", Vec(get(left, "frame"), get(right, "frame")))
    proven = And(Eq(Count(V("variable")), L(1)), Exists(after, "f", Not(constant(V("f")))),
                 anchor, distinct_source, Eq(Count(V("templates")), L(1)),
                 Not(Exists(V("rows"), "row", Not(exact))))
    result = record(method=L("subtree"), slot=old, target=new, scope=scope, before=before, after=after,
                    index=V("index"), frames=Pick(V("templates")), root=V("root"))

    def side(fields, groups, slot):
        return separate(A("ex", fields), A("ex", groups), slot, shift)

    pair = bind(("source", side("before", "groups", old)), ("dest", side("after", "result_groups", new)),
                record(left=V("source"), right=V("dest"), valid=And(
                    valid(V("source"), old, A("ex", "groups"), shift),
                    valid(V("dest"), new, A("ex", "result_groups"), shift))))
    learn_masks = bind(
        ("rows", MapList(training, "ex", pair)),
        ("before", AntiUnify(MapList(V("rows"), "row", get(left, "outside")))),
        ("after", AntiUnify(MapList(V("rows"), "row", get(right, "outside")))),
        ("variable", variable), ("index", at(V("variable"), 0)), ("templates", templates),
        IfThenElse(proven, result, L(None)))
    distinct = And(Not(Eq(old, L(None))), Not(Eq(new, L(None))), Eq(get(old, "kind"), get(new, "kind")),
                   Not(Eq(get(old, "layout"), get(new, "layout"))))
    infer = bind(("old", unique_slot(layout, V("slot"))), ("new", unique_slot(layout, V("slot"), result=True)),
                 IfThenElse(distinct, learn_masks, L(None)))

    def eligible(side, spans):
        n, groups = Count(A("ex", side)), A("ex", spans)
        return And(Lte(n, L(128)), Lte(Count(groups), L(64)), root_span(groups, n),
                   Eq(kind(at(groups, 0)), V("root")))

    shown = And(Eq(A("ex", "isolate"), L(True)), get(A("ex", "frame"), "valid"),
                eligible("before", "groups"), eligible("after", "result_groups"))
    ready = And(Lte(Count(training), L(16)), Gt(Count(MapSet(training, "ex", Count(A("ex", "before")))), L(1)),
                Not(Exists(training, "ex", Not(shown))))
    return bind(("sample", Pick(training)), ("root", kind(at(A("sample", "groups"), 0))),
                IfThenElse(ready, infer, L(None)))


def apply(fields, groups, learned, context, shift, root_span, constant, recognized):
    # Reattach the actual observed subtree, never one from the examples.
    slot, part = learned("slot"), V("part")
    a, b = start(at(V("hits"), 0)), end(at(V("hits"), 0))
    outside, body = get(part, "outside"), get(part, "body")
    value = at(outside, learned("index"))
    allowed = And(valid(part, slot, V("portion"), shift), Eq(get(part, "frame"), at(learned("frames"), 0)),
                  recognized(outside), Not(In(value, learned("before"))), Not(In(value, learned("after"))))
    pos = get(learned("target"), "left")
    output = concat(concat(Slice(V("new"), L(0), pos), get(body, "fields")), Slice(V("new"), pos, L(None)))
    bounds = record(before=V("portion"), after=restore(at(learned("frames"), 1), body, shift))
    offer = record(start=a, end=b, bounds=bounds, inner=record(status=L("prediction"), output=output))
    miss = record(status=L("outside_pattern"))
    preview = bind(("portion", portion(groups, a, b, shift)),
                   ("part", separate(Slice(fields, a, b), V("portion"), slot, shift)),
                   ("new", substitute(outside, learned("index"), learned("after"), constant)),
                   IfThenElse(allowed, offer, miss))
    lost = {"type": "Difference", "a": learned("scope"), "b": context}
    compatible = And(root_span(groups, Count(fields)), Eq(kind(at(groups, 0)), learned("root")))
    hits = windows(fields, groups, slot, learned("before"), shift)
    decision = choose(
        (Eq(Count(V("hits")), L(0)), miss),
        (Gt(Count(V("hits")), L(1)), record(status=L("multiple_sites"), positions=MapList(V("hits"), "h", start(V("h"))))),
        (Gt(Count(lost), L(0)), record(status=L("uncertain_scope"), missing=Vec(lost))),
        default=preview)
    return IfThenElse(compatible, Let("hits", hits, decision), miss)
