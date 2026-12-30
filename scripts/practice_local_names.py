"""Offline graph terms for a reviewed exchange of one local binding."""
from scripts.practice_seed_lib import at, bind, get, record
from scripts.track_i_seed_lib import (
    A, And, Count, Eq, FilterList, Gt, IfThenElse, In, IndexedMap, L, Let, Lte, MapSet, Minus,
    Not, Or, Pick, SetT, Slice, Sum, V,
)


def difference(left, right):
    return {"type": "Difference", "a": left, "b": right}


def occurrences(fields, name):
    # Count spelling inside longer fields too. The complete count
    # must equal the number of changed fields in the smaller region.
    return Sum(fields, "piece", {"type": "StrCount", "text": at(V("piece"), 1), "sub": name})


def positions(fields, name):
    matches = IndexedMap(fields, "field", "i", IfThenElse(Eq(at(V("field"), 1), name), V("i"), L(None)))
    return FilterList(matches, "position", Not(Eq(V("position"), L(None))))


def capture(frame, word_for):
    """Use the full example before isolation discards the surrounding fields."""
    names, final = A("ex", "reserved"), A("ex", "result_reserved")
    owner = A("ex", "subject")
    before, after = A("ex", "before"), A("ex", "after")
    old, new = V("old_name"), V("new_name")
    region = Slice(before, get(V("window"), "left"),
                   Minus(Count(before), get(V("window"), "right")))
    distinct = And(Eq(Count(V("removed")), L(1)), Eq(Count(V("added")), L(1)))
    count = Count(V("sites"))
    verify = And(Not(Eq(V("from"), L(None))), Not(Eq(V("to"), L(None))), Gt(count, L(1)),
                 Eq(count, occurrences(before, old)), Eq(count, occurrences(after, new)),
                 Eq(occurrences(before, new), L(0)), Eq(occurrences(after, old), L(0)))
    evidence = record(kind=at(owner, 0), old=V("from"), new=V("to"), sites=V("sites"))
    compare = bind(("old_name", Pick(V("removed"))), ("new_name", Pick(V("added"))),
                   ("from", word_for(old)), ("to", word_for(new)), ("sites", positions(region, old)),
                   IfThenElse(verify, evidence, L(None)))
    exchange = bind(("removed", difference(names, final)), ("added", difference(final, names)),
                    IfThenElse(distinct, compare, L(None)))
    candidate = And(get(V("window"), "valid"), Not(Eq(owner, L(None))),
                    Eq(owner, A("ex", "result_subject")), Not(Eq(final, L(None))),
                    Eq(Count(before), Count(after)), Lte(Count(before), L(512)))
    extra = {"type": "DictMerge", "a": V("window"), "b": record(exchange=exchange)}
    return Let("window", frame, IfThenElse(candidate, extra, V("window")))


def learn(examples, payload, scope_fields):
    # Every named occurrence must travel to the same position and
    # stay a name. A matching attribute or literal cannot take its place.
    detail = V("binding")
    before, after = A("ex", "before"), A("ex", "after")
    old = payload(A("ex", "instruction"), get(detail, "old"))
    new = payload(A("ex", "instruction"), get(detail, "new"))
    sites = get(detail, "sites")

    def holds(fields, groups, word):
        live = scope_fields(fields, groups)
        return And(Eq(positions(fields, word), sites), Eq(Count(positions(live, word)), Count(sites)))

    agree = And(holds(before, A("ex", "groups"), old), holds(after, A("ex", "result_groups"), new))
    one = Let("binding", get(A("ex", "frame"), "exchange"),
              IfThenElse(And(Not(Eq(detail, L(None))), agree), detail, L(None)))
    shared = MapSet(examples, "ex", one)
    # A name repeated across demonstrations could just be a literal.
    def varies(key):
        fields = MapSet(examples, "ex", payload(A("ex", "instruction"), get(V("change"), key)))
        return Gt(Count(fields), L(1))

    valid = And(Eq(Count(V("choices")), L(1)), Not(Eq(V("change"), L(None))), varies("old"), varies("new"))
    return bind(("choices", shared), ("change", Pick(V("choices"))), IfThenElse(valid, V("change"), L(None)))


def visible_occurrences(old_idx, new_idx, expected):
    # Require the same counts under the compiler's spelling conventions
    # if the world reports an additional reading.
    counts = A("request", "counts")
    normalized = get(A("request", "document"), "normalized_counts")

    def exact(reading):
        return And(Eq(Count(reading), Count(A("request", "instruction"))),
                   Eq(at(reading, old_idx), expected), Eq(at(reading, new_idx), L(0)))

    canonical = get(A("request", "document"), "normalized_words")

    def same(index):
        return Eq(at(at(A("request", "instruction"), index), 1), at(canonical, index))

    return And(exact(counts), Or(Eq(normalized, L(None)), And(same(old_idx), same(new_idx), exact(normalized))))


def check(binding, reserved, output, payload, local_changes, scope_fields):
    """Hold a candidate until its whole visible naming effect has been explained."""
    words = A("request", "instruction")
    pos = V("case_index")
    owner = at(A("request", "subjects"), pos)
    scope = at(get(A("request", "document"), "local_scopes"), pos)
    sites = get(binding, "sites")
    old_idx, new_idx = get(binding, "old"), get(binding, "new")
    old, new = V("old_name"), V("new_name")
    # Compare the local symbol table with the union of visible names.
    # The former rules out an enclosing binding or a parameter here.
    local = And(Eq(Count(scope), L(2)), In(old, at(scope, 0)), Not(In(old, at(scope, 1))))
    unique = visible_occurrences(old_idx, new_idx, Count(sites))
    left = scope_fields(V("case"), get(A("request", "template"), "before"))
    right = scope_fields(output, get(A("request", "template"), "after"))
    other = local_changes(difference(reserved, SetT(old)), left, right, words)
    valid = And(local, unique, In(old, reserved), Not(In(new, reserved)), Eq(at(owner, 0), get(binding, "kind")),
                Eq(positions(V("case"), old), sites), Eq(positions(output, new), sites),
                Eq(Count(positions(left, old)), Count(sites)), Eq(Count(positions(right, new)), Count(sites)),
                Eq(occurrences(output, old), L(0)), Eq(occurrences(output, new), Count(sites)),
                Let("other", other, And(Not(Eq(V("other"), L(None))), Eq(Count(V("other")), L(0)))))
    return bind(("old_name", payload(words, old_idx)), ("new_name", payload(words, new_idx)), valid)


def question(binding, reserved, proposal, payload, replacement_names):
    # Use the declaration review path. A reparse must show the same
    # subject, the exchanged set of names and the proposed fields.
    words = A("request", "instruction")
    old = payload(words, get(binding, "old"))
    new = payload(words, get(binding, "new"))
    expected = record(subject=at(A("request", "subjects"), V("case_index")),
                      groups=get(V("offer"), "result_groups"), reserved=replacement_names(reserved, old, new))
    return Let("offer", proposal, record(status=L("select_site"), proposal=V("offer"), rename=expected,
                                        window=get(V("offer"), "window")))
