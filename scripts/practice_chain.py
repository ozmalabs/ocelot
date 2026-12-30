"""Terms for finding a taught child through more copies of the same enclosing operation."""
from scripts.practice_seed_lib import at, bind, concat, get, record
from scripts.practice_surround import children, end, kind, start
from scripts.track_i_seed_lib import (
    A, And, Append, Argmax, Count, Covers, Eq, Exists, FilterList, Gt, IfThenElse, In,
    L, Let, Lte, MapList, MapSet, MinOver, Minus, Not, Or, Pick, Plus, Slice, V, Vec, ZipWith,
)


def covers(outer, inner):
    return And(Lte(start(outer), start(inner)), Lte(end(inner), end(outer)))


def overlaps(a, b):
    return And(Gt(end(a), start(b)), Gt(end(b), start(a)))


def ordered(groups):
    # In preorder a later group either starts beyond an earlier one
    # or is contained by it. Forget closed groups as we advance.
    active, part, earlier = V("open_groups"), V("piece"), V("prior")
    remaining = FilterList(active, "prior", Gt(end(earlier), start(part)))
    valid = Not(Exists(V("ancestors"), "prior", Not(covers(earlier, part))))
    push = Let("ancestors", remaining, IfThenElse(valid, Append(V("ancestors"), part), L(None)))
    stack = {"type": "Fold", "source": groups, "init": Vec(), "acc_name": "open_groups", "var_name": "piece",
             "body": IfThenElse(Eq(active, L(None)), L(None), push)}
    return Not(Eq(stack, L(None)))


def measure(fields, groups, parent, child, *, operand=False):
    # The other operand is a whole group at the far end, or a single
    # field there. Measure exactly one visible marker between them.
    g, leading = V("sibling"), V("leading")
    right = FilterList(groups, "sibling", And(Lte(end(child), start(g)), Eq(end(g), end(parent))))
    left = FilterList(groups, "sibling", And(Lte(end(g), start(child)), Eq(start(g), start(parent))))
    next_start = MinOver(right, "sibling", start(g), Minus(end(parent), L(1)))
    ends = MapSet(left, "sibling", end(g))
    prior_end = Argmax(ends, "boundary", V("boundary"), Plus(start(parent), L(1)))
    between = IfThenElse(leading, Vec(end(child), next_start), Vec(prior_end, start(child)))
    mark = V("between")
    hidden = Exists(groups, "sibling", And(overlaps(g, mark), Not(covers(g, parent))))
    text = at(V("token"), 1)
    for space in (" ", "\t", "\r", "\n"):
        text = {"type": "Replace", "text": text, "old": L(space), "new": L("")}
    tokens = FilterList(Slice(fields, start(mark), end(mark)), "token", Not(Eq(text, L(""))))
    one_side = And(covers(parent, child), Not(Eq(leading, Eq(end(parent), end(child)))))
    valid = And(Eq(Count(V("tokens")), L(1)), Not(hidden))
    result = record(parent=kind(parent), leading=leading, marker=at(V("tokens"), 0))
    if operand:
        result = record(link=result, first=IfThenElse(leading, end(mark), start(parent)),
                        last=IfThenElse(leading, end(parent), start(mark)))
    read = bind(("between", between), ("tokens", tokens), IfThenElse(valid, result, L(None)))
    return Let("leading", Eq(start(parent), start(child)), IfThenElse(one_side, read, L(None)))


def observe():
    # Read both original trees before the isolation rule trims them.
    # The changed part must itself have the enclosing kind on input.
    frame = A("ex", "frame")
    old, new = A("ex", "groups"), A("ex", "result_groups")

    def segment(fields, groups):
        g = V("part")
        length = Minus(Count(fields), get(frame, "right"))
        return FilterList(children(groups), "part", And(Eq(start(g), get(frame, "left")), Eq(end(g), length)))

    source, target = at(V("sources"), 0), at(V("targets"), 0)
    complete = And(Eq(Count(V("sources")), L(1)), Eq(Count(V("targets")), L(1)),
                   Eq(kind(source), kind(at(old, 0))))
    same = Let("link", measure(A("ex", "before"), old, at(old, 0), source),
               IfThenElse(Eq(V("link"), measure(A("ex", "after"), new, at(new, 0), target)), V("link"), L(None)))
    opening = bind(("sources", segment(A("ex", "before"), old)), ("targets", segment(A("ex", "after"), new)),
                   IfThenElse(complete, same, L(None)))
    return IfThenElse(get(frame, "valid"), opening, L(None))


def common(examples):
    same = And(Gt(Count(examples), L(1)), Eq(A("pattern", "method"), L("record")), Eq(Count(V("links")), L(1)))
    return Let("links", MapSet(examples, "example", A("example", "chain")),
               IfThenElse(same, Pick(V("links")), L(None)))


def sites(fields, groups, before, expected, shift, accepts):
    # Ambiguity still blocks a confirmation. A segment matching the
    # text alone cannot establish that it is a complete child.
    common_link = get(A("request", "template"), "chain")
    g, hit = V("span"), V("hit")
    part = Slice(fields, start(g), end(g))
    matches = And(Eq(kind(g), get(common_link, "parent")), Eq(Minus(end(g), start(g)), Count(before)),
                  Let("part", part, And(Covers(before, V("part")), accepts)))
    row = FilterList(groups, "span", covers(hit, g))
    interior = Eq(shift(row, Minus(L(0), start(hit))), shift(children(expected), L(0)))
    parents = FilterList(groups, "span", And(covers(g, hit), Not(covers(hit, g))))
    crossing = Exists(groups, "span", And(overlaps(g, hit), Not(covers(hit, g)), Not(covers(g, hit))))
    spine = V("ancestors")
    below = Slice(Append(spine, hit), L(1), L(None))
    links = ZipWith(spine, below, "outer", "inner",
                    Eq(measure(fields, groups, V("outer"), V("inner")), common_link))
    agreed = And(Gt(Count(spine), L(0)), Lte(Count(spine), L(32)), interior, Not(crossing),
                 Not(In(L(False), links)), ordered(groups), ordered(expected))
    proof = bind(("hit", at(V("candidates"), 0)), ("ancestors", parents),
                 IfThenElse(agreed, Vec(start(hit)), Vec()))
    candidates = FilterList(children(groups), "span", matches)
    return Let("candidates", candidates, IfThenElse(Eq(Count(V("candidates")), L(1)), proof, Vec()))


def prefix(groups, first, last, move):
    # Include enclosing groups in preorder, interleaved with left
    # siblings. Only their right boundaries move.
    g = V("ancestor")
    window = Vec(first, last)
    outside = Lte(end(g), first)
    encloses = And(covers(g, window), Not(covers(window, g)))
    keep = FilterList(groups, "ancestor", Or(outside, encloses))
    items = MapList(keep, "ancestor", Vec(start(g), IfThenElse(outside, end(g), Plus(end(g), move)), kind(g)))
    return concat(Vec(), items)
