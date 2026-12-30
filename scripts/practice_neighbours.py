"""Offline terms for a repeated edit between two independently varying children."""
from scripts.practice_effects import present
from scripts.practice_seed_lib import at, bind, get, record
from scripts.track_i_seed_lib import (
    A, And, Append, Count, Eq, Exists, FilterList, Gt, IfThenElse, In, L, Lte, MapList, MapSet,
    Minus, Not, Pick, Slice, V, Vec, ZipWith,
)


def neighbours(fields, groups, left, end):
    """Keep one whole variable child and its next neighbour on either side."""
    # Groups are in tree order. An outer child hides every descendant,
    # even if they start at the same token. Ignore parents of the edit.
    group, seen = V("child"), V("visible")
    start, stop = at(group, 0), at(group, 1)
    outside = FilterList(groups, "child", And(Gt(stop, start),
                         IfThenElse(Lte(stop, left), L(True), Lte(end, start))))
    include = Lte(at(seen, 0), start)
    add = Vec(stop, Append(at(seen, 1), group))
    siblings = {"type": "Fold", "source": outside, "init": Vec(L(0), Vec()),
                "acc_name": "visible", "var_name": "child", "body": IfThenElse(include, add, seen)}
    earlier = FilterList(at(V("row"), 1), "child", Lte(stop, left))
    later = FilterList(at(V("row"), 1), "child", Lte(end, start))
    n = Count(V("earlier"))
    # Retain the separators too. A different operator is not a new value.
    a, b, c, d = V("a"), V("b"), V("c"), V("d")
    fixed = Vec(Slice(fields, at(a, 0), at(b, 0)), Slice(fields, at(b, 1), left),
                Slice(fields, end, at(c, 0)), Slice(fields, at(c, 1), at(d, 1)))
    evidence = bind(("a", at(V("earlier"), Minus(n, L(2)))), ("b", at(V("earlier"), Minus(n, L(1)))),
                    ("c", at(V("later"), 0)), ("d", at(V("later"), 1)),
                    record(fixed=fixed, left=Slice(fields, at(b, 0), at(b, 1)),
                           right=Slice(fields, at(c, 0), at(c, 1))))
    enough = And(Gt(n, L(1)), Gt(Count(V("later")), L(1)))
    return bind(("row", siblings), ("earlier", earlier), ("later", later),
                IfThenElse(enough, evidence, L(None)))


def observe():
    frame = A("ex", "frame")
    before, after = A("ex", "before"), A("ex", "after")
    end = Minus(Count(before), get(frame, "right"))
    grew = And(get(frame, "valid"), Gt(Count(after), Count(before)))
    return IfThenElse(grew, neighbours(before, A("ex", "groups"), get(frame, "left"), end), L(None))


def common(examples):
    return fit(MapSet(examples, "ex", A("ex", "neighbours")))


def across_rows(examples, deltas, left, right):
    # The ordinary span lesson has intact rows. Strip only the shared
    # part of the edit. Lengths can vary on both sides of that span.
    before = A("ex", "before")
    delta = V("delta")
    first = Minus(Count(get(delta, "left")), Count(left))
    last = Minus(Count(before), Minus(Count(get(delta, "right")), Count(right)))
    pairs = ZipWith(MapList(examples, "ex", V("ex")), deltas, "ex", "delta",
                    neighbours(before, A("ex", "groups"), first, last))
    return fit(pairs)


def introduced(examples, addition):
    # A named field introduced at the start of the new material may
    # already be present elsewhere with a different value after it.
    head = at(addition, 0)
    seen = Exists(examples, "ex", In(head, A("ex", "before")))
    return IfThenElse(seen, L(None), head)


def fit(observations):
    # Every complete demonstration must agree. One copied context
    # repeated twice cannot tell us which of its neighbours may vary.
    def column(name):
        return MapSet(V("sides"), "side", get(V("side"), name))

    consistent = And(Gt(Count(column("left")), L(1)), Gt(Count(column("right")), L(1)),
                     Eq(Count(V("fixed")), L(1)))
    available = And(Gt(Count(V("sides")), L(1)), Not(Exists(V("sides"), "side", Not(present(V("side"))))))
    learned = bind(("fixed", column("fixed")), IfThenElse(consistent, Pick(V("fixed")), L(None)))
    return bind(("sides", observations),
                IfThenElse(available, learned, L(None)))


def matches(fields, groups, start, end, expected):
    return Eq(get(neighbours(fields, groups, start, end), "fixed"), expected)
