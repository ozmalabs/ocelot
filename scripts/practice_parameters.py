"""Graph terms for a demonstrated parameter whose default comes from the body."""
from scripts.practice_checks import present
from scripts.practice_seed_lib import at, bind, get, record
from scripts.practice_surround import end, kind, start
from scripts.practice_two_changes import combine
from scripts.track_i_seed_lib import (
    A, And, Count, Eq, Exists, FilterList, Gt, IfThenElse, In, IndexedMap, L, Let, Lte,
    MapList, MapSet, Minus, Not, Or, Pick, Plus, Slice, V, Vec,
)


FIELDS, GROUPS = V("original_fields"), V("original_groups")
CUT, NAME = V("parameter_cut"), V("new_identifier")
MODEL = V("parameter_model")
RULE = get(MODEL, "rule")
PREFIX = "python/function_definition/*/"
IDENTIFIER = L(PREFIX + "identifier")
GAP = L(PREFIX + "gap")
ATOMS = Vec(*(L(PREFIX + k) for k in ("integer", "float", "none", "false", "true")))


def last(values):
    return at(values, Minus(Count(values), L(1)))


def signature(fields, groups, name, body):
    # The first form accepts an ordinary final name. A trailing comma,
    # star, annotation or compound final parameter needs separate teaching.
    mark = V("part")
    nested = In(kind(mark), Vec(*(L(k) for k in (
        "lambda", "class_definition", "function_definition", "list_comprehension",
        "dictionary_comprehension", "set_comprehension", "generator_expression"))))
    final = Minus(CUT, L(1))
    # Examples can omit the fixed declaration prefix. A live function
    # includes it. Measure offsets from the list in the current tree.
    parameters = at(GROUPS, 1)
    covered = And(Gt(start(mark), start(parameters)), Lte(start(mark), final), Gt(end(mark), final))
    star = In(at(V("atom"), 0), Vec(L(PREFIX + "*"), L(PREFIX + "**"), L(PREFIX + "/")))
    valid = And(Eq(kind(at(GROUPS, 0)), L("function_definition")), Eq(kind(parameters), L("parameters")),
                Gt(final, start(parameters)), Eq(at(at(FIELDS, final), 0), IDENTIFIER),
                Not(In(NAME, FIELDS)), Not(Exists(Slice(FIELDS, start(parameters), CUT), "atom", star)),
                Not(Exists(Slice(GROUPS, L(1), L(None)), "part", Or(nested, covered))))
    return bind(("original_fields", fields), ("original_groups", groups), ("new_identifier", Vec(IDENTIFIER, name)),
                ("parameter_cut", Minus(end(parameters), L(1))), IfThenElse(valid, body, L(None)))


def role(i):
    # Look at the immediate expression, not the enclosing statement.
    # In a comparison, for instance, the left operand may be a call
    # of any width. The operator and operand position still matter.
    part = V("part")
    contains = And(Lte(start(part), i), Gt(end(part), i))
    parent = last(FilterList(GROUPS, "part", contains))
    gap = In(at(V("token"), 0), Vec(GAP, L(PREFIX + "relative_gap")))

    def adjacent(left, right, previous):
        visible = FilterList(Slice(FIELDS, left, right), "token", Not(gap))
        cell = last(visible) if previous else at(visible, 0)
        return at(cell, 0)

    box = V("box")
    return Let("box", parent, Vec(kind(box), adjacent(start(box), i, True),
                                  at(at(FIELDS, i), 0), adjacent(Plus(i, L(1)), end(box), False)))


def demonstration(index, shift):
    # The insertion and the one replaced terminal are the only
    # permitted differences. Keep the observed punctuation and groups.
    revised, groups = A("ex", "after"), A("ex", "result_groups")
    width = Minus(Count(revised), Count(FIELDS))
    right = Plus(CUT, V("growth"))
    prefix = Slice(revised, CUT, Minus(right, L(3)))
    occurrence = IndexedMap(revised, "atom", "j", IfThenElse(Eq(V("atom"), NAME), V("j"), L(None)))
    pos = Minus(last(V("occurrences")), V("growth"))
    old = at(FIELDS, V("pos"))
    comma = Vec(L(PREFIX + ","), L(","))
    star = Vec(L(PREFIX + "*"), L("*"))
    space = Vec(GAP, L(" "))
    # Slice of the observed fields is a list. Keep the tuples inside
    # the list intact, including each separator's token kind.
    plain = MapList(Vec(comma, space), "part", V("part"))
    keyword = MapList(Vec(comma, space, star, comma, space), "part", V("part"))
    valid = And(Eq(Count(V("occurrences")), L(2)), In(V("prefix"), Vec(plain, keyword)),
                Eq(at(revised, Minus(right, L(3))), NAME),
                Eq(at(revised, Minus(right, L(2))), Vec(L(PREFIX + "="), L("="))),
                Gt(V("pos"), CUT), In(at(old, 0), ATOMS), Eq(old, at(revised, Minus(right, L(1)))))
    inserted = FilterList(groups, "part", And(Lte(CUT, start(V("part"))), Lte(end(V("part")), right)))
    recipe = record(prefix=V("prefix"), groups=shift(inserted, Minus(L(0), CUT)), role=role(V("pos")))
    result = record(rule=recipe, value=old)
    read = bind(("growth", width), ("prefix", prefix), ("occurrences", FilterList(occurrence, "j", present(V("j")))),
                ("pos", pos), IfThenElse(valid, result, L(None)))
    key = at(at(A("ex", "instruction"), index), 1)
    return signature(A("ex", "before"), A("ex", "groups"), key, read)


def insert(shift):
    i = V("i")
    atom = at(FIELDS, i)
    # Only a changing default in the demonstration set authorizes a
    # different literal. Repeated uses of the same role are ambiguous.
    fixed = get(MODEL, "fixed")
    eligible = And(Gt(i, CUT), In(at(atom, 0), ATOMS), Or(Not(present(fixed)), Eq(fixed, atom)),
                   Eq(get(RULE, "role"), role(i)))
    sites = IndexedMap(FIELDS, "atom", "i", IfThenElse(eligible, i, L(None)))
    added = combine(get(RULE, "prefix"), Vec(NAME, Vec(L(PREFIX + "="), L("=")), atom))
    fields = combine(Slice(FIELDS, L(0), CUT), V("inserted"), Slice(FIELDS, CUT, i), Vec(NAME),
                     Slice(FIELDS, Plus(i, L(1)), L(None)))
    width = Count(V("inserted"))
    part = V("part")
    left = FilterList(GROUPS, "part", Gt(CUT, start(part)))
    right = FilterList(GROUPS, "part", Lte(CUT, start(part)))
    later = IfThenElse(Gt(end(part), CUT), Plus(end(part), width), end(part))
    resized = MapList(left, "part", Vec(start(part), later, kind(part)))
    groups = combine(resized, shift(get(RULE, "groups"), CUT), shift(right, width))
    details = record(default=at(atom, 1), role=get(RULE, "role"), copied=Not(present(fixed)))
    result = record(output=fields, groups=groups, parameter=details)
    use = bind(("i", at(V("sites"), 0)), ("inserted", added), result)
    return Let("sites", FilterList(sites, "site", present(V("site"))),
               IfThenElse(Eq(Count(V("sites")), L(1)), use, L(None)))


def apply(fields, groups, name, model, shift):
    return Let("parameter_model", model, signature(fields, groups, name, insert(shift)))


def examples(lessons, index, shift):
    rows = MapList(lessons, "ex", demonstration(index, shift))
    rules = MapSet(V("pairs"), "pair", get(V("pair"), "rule"))
    values = MapSet(V("pairs"), "pair", get(V("pair"), "value"))
    fixed = IfThenElse(Eq(Count(V("values")), L(1)), Pick(V("values")), L(None))
    model = record(rule=Pick(V("rules")), fixed=fixed)
    key = at(at(A("ex", "instruction"), index), 1)
    prediction = apply(A("ex", "before"), A("ex", "groups"), key, V("candidate"), shift)
    matches = And(present(V("change")), Eq(get(V("change"), "output"), A("ex", "after")),
                  Eq(get(V("change"), "groups"), shift(A("ex", "result_groups"), L(0))))
    mismatch = Let("change", prediction, Not(matches))
    different = Gt(Count(MapSet(lessons, "ex", A("ex", "subject"))), L(1))
    valid = And(different, Not(In(L(None), V("pairs"))), Eq(Count(V("rules")), L(1)),
                Not(Exists(lessons, "ex", mismatch)))
    return bind(("pairs", rows), ("rules", rules), ("values", values), ("candidate", model),
                IfThenElse(valid, record(parameter=V("candidate")), L(None)))
