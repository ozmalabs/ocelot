"""Offline graph terms for learning a new member of an ordered record."""
from scripts.practice_seed_lib import at, bind, choose, concat, get, record
from scripts.track_i_seed_lib import (
    A, And, Count, Eq, Exists, FilterList, Gt, IfThenElse, In, L, Let, MapList, MapSet, Minus, Not, Or,
    Pick, Plus, Slice, V, ZipWith,
)


def observed(index, item="ex"):
    return at(A(item, "members"), index)


def added():
    return And(Not(Eq(observed(0), L(None))), Not(Eq(observed(1), L(None))),
               Eq(Count(get(observed(1), "keys")), Plus(Count(get(observed(0), "keys")), L(1))))


def eligible():
    return And(Gt(Count(V("training")), L(1)), Exists(V("training"), "ex", added()))


def part(fields, span):
    return Slice(fields, at(span, 0), at(span, 1))


def relation(prefix_size, scope):
    # Propose the first difference. Only exact replay of *all* observations
    # can establish that no old member or separator needs to change.
    before, after = V("initial"), V("revised")
    keys, revised = get(before, "keys"), get(after, "keys")
    span = at(get(after, "ranges"), V("position"))
    return bind(
        ("sample", Pick(FilterList(V("training"), "ex", added()))),
        ("initial", observed(0, "sample")), ("revised", observed(1, "sample")),
        ("position", prefix_size(keys, revised)),
        record(method=L("member"), owner=get(before, "owner"), keys=keys, revised=revised, position=V("position"),
               scope=scope, names=at(get(after, "names"), V("position")),
               before=A("sample", "before"), after=A("sample", "after"), addition=part(A("sample", "after"), span)))


def learned(key):
    return get(A("pattern", "relation"), key)


def insert(fields, members):
    # Copy the recipient's separator. Neither the width of a member nor
    # the spelling of a value has to agree with the one in the examples.
    ranges = get(members, "ranges")
    gaps = ZipWith(ranges, Slice(ranges, L(1), L(None)), "one", "two",
                   Slice(fields, at(V("one"), 1), at(V("two"), 0)))
    present = And(Eq(get(members, "owner"), learned("owner")), Eq(get(members, "keys"), learned("keys")))
    uniform = And(Gt(Count(V("separator")), L(0)), Not(Exists(V("gaps"), "gap",
                                                                 Not(Eq(V("gap"), V("separator"))))))
    pos = learned("position")
    last = Eq(pos, Count(ranges))
    offset = IfThenElse(last, at(at(ranges, Minus(pos, L(1))), 1), at(at(ranges, pos), 0))
    new = IfThenElse(last, concat(V("separator"), learned("addition")), concat(learned("addition"), V("separator")))
    result = Let("offset", offset, concat(concat(Slice(fields, L(0), V("offset")), new),
                                           Slice(fields, V("offset"), L(None))))
    return IfThenElse(present, bind(("gaps", gaps), ("separator", at(V("gaps"), 0)),
                                    IfThenElse(uniform, result, L(None))), L(None))


def replay():
    keys, revised, pos = learned("keys"), learned("revised"), learned("position")

    def distinct(names):
        return Eq(Count(MapSet(names, "key", V("key"))), Count(names))

    preserved = concat(Slice(revised, L(0), pos), Slice(revised, Plus(pos, L(1)), L(None)))
    coherent = And(Gt(Count(keys), L(1)), distinct(keys), distinct(revised), Eq(preserved, keys),
                   Eq(Count(revised), Plus(Count(keys), L(1))), Gt(Count(learned("addition")), L(0)))
    old, new = observed(0), observed(1)
    matches = And(Eq(get(new, "owner"), learned("owner")), Eq(get(new, "keys"), revised),
                  Eq(at(get(new, "names"), pos), learned("names")),
                  Eq(part(A("ex", "after"), at(get(new, "ranges"), pos)), learned("addition")),
                  Eq(insert(A("ex", "before"), old), A("ex", "after")))
    values = MapList(get(old, "ranges"), "span", part(A("ex", "before"), V("span")))
    return choose(
        (Not(coherent), L("need_common_member")),
        (Exists(V("training"), "ex", Not(matches)), L("need_common_member")),
        (Eq(Count(MapSet(V("training"), "ex", values)), L(1)), L("need_distinct_records")),
        default=L("supported"))


def predict(visible, observations, within_scope):
    index = V("case_index")
    members = at(get(A("request", "document"), "members"), index)
    # Introducing a use of a local name can change the meaning even when
    # the inserted field is a single opaque value in this reading.
    inner = at(get(A("request", "document"), "enclosed"), index)
    different = Not(Eq(In(V("name"), visible), In(V("name"), A("ex", "reserved"))))
    capture = Exists(learned("names"), "name", Or(In(V("name"), inner), Exists(observations, "ex", different)))
    return Let("expanded", insert(V("case"), members), choose(
        (Eq(V("expanded"), L(None)), record(status=L("outside_pattern"))),
        (capture, record(status=L("uncertain_exception"), reasons=L("reserved"))),
        default=within_scope(V("expanded"))))
