"""Seed terms for asking whether a complete operand travels with an edit."""
from scripts.practice_chain import covers, measure, ordered
from scripts.practice_seed_lib import at, bind, choose, concat, get, record
from scripts.practice_subtree import restore, separate
from scripts.practice_surround import children, end, kind, start
from scripts.track_i_seed_lib import (
    A, And, Count, Eq, FilterList, Gt, IfThenElse, In, L, Let, Lte, MapList,
    MapSet, Minus, Not, Or, Pick, Slice, V, Vec, ZipWith,
)


def fields(body):
    return get(body, "fields")


def spans(body):
    return get(body, "groups")


def cut(body, slot, shift):
    return separate(fields(body), spans(body), slot, shift)


def complete(part, original, shift, *, atom=False):
    # A cut cannot lose a crossing group, split a named child or rely
    # on the traversal order to choose between coextensive children.
    body = get(part, "body")
    size = Count(fields(body))
    entire = FilterList(spans(body), "span", And(Eq(start(V("span")), L(0)), Eq(end(V("span")), size)))
    whole = Eq(Count(entire), L(1))
    if atom:
        whole = Or(whole, And(Eq(Count(spans(body)), L(0)), Eq(size, L(1))))
    return And(Gt(size, L(0)), whole, Eq(restore(get(part, "frame"), body, shift), shift(original, L(0))))


def outside(part):
    return Vec(get(part, "outside"), get(part, "frame"))


def source(row, groups, link, shift, located, root_span):
    # Descend one edge to the innermost repetition. Its two operands
    # must be a structured holder and one adjacent, intact item.
    span, ladder, base, arm = V("span"), V("ladder"), V("base"), V("arm")
    leading, parent = get(link, "leading"), get(link, "parent")
    edge = IfThenElse(leading, Eq(start(span), L(0)), Eq(end(span), Count(row)))
    steps = FilterList(groups, "span", And(edge, Eq(kind(span), parent)))
    arms = FilterList(groups, "span", And(edge, covers(base, span), Not(Eq(kind(span), parent))))
    ancestors = FilterList(groups, "span", And(covers(span, arm), Not(Eq(span, arm))))
    proofs = ZipWith(ladder, children(ladder), "upper", "lower",
                     Eq(measure(row, groups, V("upper"), V("lower")), link))
    join = V("join")
    valid = And(Eq(ancestors, ladder), Not(In(L(False), proofs)), Eq(get(join, "link"), link))
    region = record(left=start(base), right=Minus(Count(row), end(base)))
    inner = record(left=Minus(get(join, "first"), start(base)), right=Minus(end(base), get(join, "last")))
    holder = record(left=Minus(start(arm), start(base)), right=Minus(end(base), end(arm)))
    core, content = V("core"), V("content")
    item = get(content, "body")
    unique = Eq(Count(located(fields(core), fields(item), free=True)), L(1))
    exact = And(complete(V("outer"), groups, shift), complete(content, spans(core), shift, atom=True),
                complete(V("holder"), spans(core), shift), unique, ordered(groups))
    ans = record(bounds=V("region"), outer=outside(V("outer")), source=outside(content), item=item,
                 holder=get(V("holder"), "body"), core=core)
    split = bind(("region", region), ("outer", separate(row, groups, V("region"), shift)),
                 ("core", get(V("outer"), "body")), ("content", cut(core, inner, shift)),
                 ("holder", cut(core, holder, shift)), IfThenElse(exact, ans, L(None)))
    check = bind(("base", at(ladder, Minus(Count(ladder), L(1)))), ("arm", at(arms, 0)),
                 ("join", measure(row, groups, base, arm, operand=True)), IfThenElse(valid, split, L(None)))
    allowed = And(root_span(groups, Count(row)), Eq(kind(at(groups, 0)), parent),
                  Lte(Count(row), L(256)), Lte(Count(groups), L(128)), Lte(Count(ladder), L(33)))
    return Let("ladder", steps, IfThenElse(allowed, check, L(None)))


def demonstration(shift, located, root_span):
    # The original holder and the resulting holder must be identical
    # around the item. The change outside the repeated group is empty.
    row, groups = A("ex", "after"), children(A("ex", "result_groups"))
    src, dest, target, slot = V("src"), V("dest"), V("target"), V("slot")
    item, arm = get(src, "item"), get(src, "holder")
    index = at(V("positions"), 0)
    right = Minus(Minus(Count(fields(target)), index), Count(fields(item)))
    fits = And(Eq(outside(dest), get(src, "outer")), complete(dest, groups, shift),
               Eq(Count(V("positions")), L(1)), Gt(index, L(0)), Gt(right, L(0)), ordered(groups))
    old, new = V("removed"), V("moved")
    same = And(complete(old, spans(arm), shift, atom=True), complete(new, spans(target), shift, atom=True),
               Eq(outside(old), outside(new)), Eq(get(new, "body"), item), Not(Eq(item, get(old, "body"))))
    example = record(form=Vec(get(src, "source"), outside(new), slot), item=item)
    compare = bind(("slot", record(left=index, right=right)), ("removed", cut(arm, slot, shift)),
                   ("moved", cut(target, slot, shift)), IfThenElse(same, example, L(None)))
    verify = bind(("dest", separate(row, groups, get(src, "bounds"), shift)), ("target", get(dest, "body")),
                  ("positions", located(fields(target), fields(item), free=True)), IfThenElse(fits, compare, L(None)))
    before = source(A("ex", "before"), children(A("ex", "groups")), V("link"), shift, located, root_span)
    return Let("src", before, IfThenElse(Eq(src, L(None)), L(None), verify))


def learn(shift, located, root_span, scope):
    # A reply does not count as one of the independent demonstrations.
    training, rows = V("training"), V("rows")
    examples = FilterList(training, "ex", Eq(A("ex", "isolate"), L(True)))
    independent = MapSet(examples, "ex", Vec(A("ex", "site"), A("ex", "source")))
    compatible = And(Gt(Count(independent), L(1)), Lte(Count(training), L(16)),
                     Eq(Count(V("links")), L(1)), Not(In(L(None), V("links"))))
    source_side, target_side = at(V("form"), 0), at(V("form"), 1)
    result = record(method=L("relocate"), link=V("link"), scope=scope, slot=at(V("form"), 2),
                    before=at(source_side, 0), after=at(target_side, 0),
                    source_frame=at(source_side, 1), target_frame=at(target_side, 1),
                    items=MapList(rows, "row", get(V("row"), "item")))
    agree = Let("forms", MapSet(rows, "row", get(V("row"), "form")),
                IfThenElse(Eq(Count(V("forms")), L(1)), Let("form", Pick(V("forms")), result), L(None)))
    replay = bind(("link", Pick(V("links"))), ("rows", MapList(training, "ex", demonstration(shift, located, root_span))),
                  IfThenElse(In(L(None), rows), L(None), agree))
    return Let("links", MapSet(training, "ex", A("ex", "chain")), IfThenElse(compatible, replay, L(None)))


def apply(row, groups, learned, context, shift, located, root_span, recognized):
    src, item = V("src"), V("item")
    bounds, original = get(src, "bounds"), get(src, "core")
    link, target, after = learned("link"), learned("target_frame"), learned("after")
    left = get(learned("slot"), "left")
    replacement = concat(concat(Slice(after, L(0), left), fields(item)), Slice(after, left, L(None)))

    def framed(body, tree):
        # Mirror the synthetic container used by binding_isolate. Keep
        # the true root of the changed group as its first child.
        return concat(Vec(Vec(L(0), Count(body), get(link, "parent"))), tree)

    window = record(before=framed(fields(original), spans(original)),
                    after=framed(V("output"), restore(target, item, shift)), chain=link,
                    trial=Not(In(item, learned("items"))), relocation=link)
    choice = record(start=get(bounds, "left"), end=Minus(Count(row), get(bounds, "right")), bounds=window,
                    inner=record(status=L("prediction"), output=V("output")))
    lost = {"type": "Difference", "a": learned("scope"), "b": context}
    allowed = And(Eq(get(src, "source"), Vec(learned("before"), learned("source_frame"))),
                  recognized(at(get(src, "source"), 0)))
    return Let("src", source(row, groups, link, shift, located, root_span), choose(
        (Or(Eq(src, L(None)), Not(allowed)), record(status=L("outside_pattern"))),
        (Gt(Count(lost), L(0)), record(status=L("uncertain_scope"), missing=Vec(lost))),
        default=bind(("item", get(src, "item")), ("output", replacement), choice)))
