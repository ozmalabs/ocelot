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
    # Check the last complete parameter and remember how it ended.
    # Other nested scopes must stay entirely outside both edits.
    mark = V("part")
    nested = In(kind(mark), Vec(*(L(k) for k in (
        "lambda", "class_definition", "function_definition", "list_comprehension",
        "dictionary_comprehension", "set_comprehension", "generator_expression"))))
    final = Minus(CUT, L(1))
    parameters = at(GROUPS, 1)
    covered = And(Gt(start(mark), start(parameters)), Lte(start(mark), final), Gt(end(mark), final))
    plain = And(Eq(Count(V("ends")), L(0)), Eq(at(at(FIELDS, final), 0), IDENTIFIER))
    tail = at(V("ends"), 0)
    optional = And(Eq(Count(V("ends")), L(1)), Eq(kind(tail), L("default_parameter")),
                   Eq(Plus(start(tail), L(3)), CUT), Eq(at(at(FIELDS, start(tail)), 0), IDENTIFIER),
                   Eq(at(at(FIELDS, Minus(final, L(1))), 1), L("=")), In(at(at(FIELDS, final), 0), ATOMS))
    star = In(at(V("atom"), 0), Vec(L(PREFIX + "*"), L(PREFIX + "**"), L(PREFIX + "/")))
    valid = And(Eq(kind(at(GROUPS, 0)), L("function_definition")), Eq(kind(parameters), L("parameters")),
                Gt(final, start(parameters)), Or(plain, optional),
                Not(In(NAME, FIELDS)), Not(Exists(Slice(FIELDS, start(parameters), CUT), "atom", star)))
    layout = Vec(IfThenElse(plain, L(None), at(FIELDS, final)), Gt(Count(V("scopes")), L(0)))
    return bind(("original_fields", fields), ("original_groups", groups), ("new_identifier", Vec(IDENTIFIER, name)),
                ("parameter_cut", Minus(end(parameters), L(1))), ("ends", FilterList(GROUPS, "part", covered)),
                ("scopes", FilterList(Slice(GROUPS, L(1), L(None)), "part", nested)),
                IfThenElse(valid, Let("layout", layout, body), L(None)))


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
    # Two uses of the fresh name locate the declaration and the read.
    # An additional three terminals can be a simple call around the read.
    revised, groups = A("ex", "after"), A("ex", "result_groups")
    occurrence = IndexedMap(revised, "atom", "j", IfThenElse(Eq(V("atom"), NAME), V("j"), L(None)))
    left = at(V("occurrences"), 0)
    right = Plus(left, L(3))
    prefix = Slice(revised, CUT, left)
    extra = Minus(Minus(Count(revised), Count(FIELDS)), Minus(right, CUT))
    call = Eq(V("extra"), L(3))
    read = last(V("occurrences"))
    begin = IfThenElse(call, Minus(read, L(2)), read)
    position = Minus(begin, Minus(right, CUT))
    old = at(FIELDS, V("pos"))
    comma = Vec(L(PREFIX + ","), L(","))
    star = Vec(L(PREFIX + "*"), L("*"))
    space = Vec(GAP, L(" "))
    plain = MapList(Vec(comma, space), "part", V("part"))
    keyword = MapList(Vec(comma, space, star, comma, space), "part", V("part"))
    helper = at(revised, begin)
    finish = Plus(read, L(2))
    parens = And(Eq(at(helper, 0), IDENTIFIER), Eq(at(at(revised, Minus(read, L(1))), 1), L("(")),
                 Eq(at(at(revised, Plus(read, L(1))), 1), L(")")),
                 In(Vec(begin, finish, L("call")), groups),
                 In(Vec(Plus(begin, L(1)), finish, L("argument_list")), groups))
    valid = And(Eq(Count(V("occurrences")), L(2)), In(V("prefix"), Vec(plain, keyword)),
                Or(Eq(V("extra"), L(0)), And(call, parens)),
                Eq(at(revised, Plus(left, L(1))), Vec(L(PREFIX + "="), L("="))),
                Gt(V("pos"), CUT), In(at(old, 0), ATOMS), Eq(old, at(revised, Minus(right, L(1)))))
    inserted = FilterList(groups, "part", And(Lte(CUT, start(V("part"))), Lte(end(V("part")), right)))
    recipe = record(prefix=V("prefix"), groups=shift(inserted, Minus(L(0), CUT)), role=role(V("pos")),
                    helper=IfThenElse(call, helper, L(None)), layout=V("layout"))
    result = record(rule=recipe, value=old)
    observed = bind(("occurrences", FilterList(occurrence, "j", present(V("j")))), ("prefix", prefix),
                    ("extra", extra), ("pos", position), IfThenElse(valid, result, L(None)))
    key = at(at(A("ex", "instruction"), index), 1)
    return signature(A("ex", "before"), A("ex", "groups"), key, observed)


def edited_groups(i, width, call, shift):
    # Keep the ordering of ancestors which start at the replaced
    # literal. Insert the two call groups after those ancestors.
    part = V("part")
    extra = IfThenElse(call, L(3), L(0))

    def end_after(position):
        return Plus(Plus(position, IfThenElse(Gt(position, CUT), width, L(0))),
                    IfThenElse(Gt(position, i), extra, L(0)))

    def preceding(test):
        span = Vec(Plus(start(part), IfThenElse(Lte(CUT, start(part)), width, L(0))),
                   end_after(end(part)), kind(part))
        return MapList(FilterList(GROUPS, "part", test), "part", span)

    new = Plus(i, width)
    finish = Plus(new, L(4))
    inserted = Vec(Vec(new, finish, L("call")), Vec(Plus(new, L(1)), finish, L("argument_list")))
    following = FilterList(GROUPS, "part", Gt(start(part), i))
    return combine(preceding(Gt(CUT, start(part))), shift(get(RULE, "groups"), CUT),
                   preceding(And(Lte(CUT, start(part)), Lte(start(part), i))),
                   IfThenElse(call, inserted, Vec()), shift(following, Plus(width, extra)))


def insert(shift):
    i = V("i")
    atom = at(FIELDS, i)
    fixed, helper = get(MODEL, "fixed"), get(RULE, "helper")
    call = present(helper)
    # A new local cannot capture an existing use. Likewise, do not
    # introduce a call to a helper name already present in this scope.
    external = Or(Not(call), And(Not(Eq(helper, NAME)), Not(In(helper, FIELDS))))
    inside = And(Lte(start(V("part")), i), Gt(end(V("part")), i))
    eligible = And(Gt(i, CUT), In(at(atom, 0), ATOMS), Or(Not(present(fixed)), Eq(fixed, atom)),
                   Not(Exists(V("scopes"), "part", inside)), Eq(get(RULE, "role"), role(i)))
    sites = IndexedMap(FIELDS, "atom", "i", IfThenElse(eligible, i, L(None)))
    added = combine(get(RULE, "prefix"), Vec(NAME, Vec(L(PREFIX + "="), L("=")), atom))
    checked = Vec(helper, Vec(L(PREFIX + "("), L("(")), NAME, Vec(L(PREFIX + ")"), L(")")))
    replacement = IfThenElse(call, checked, Vec(NAME))
    fields = combine(Slice(FIELDS, L(0), CUT), V("inserted"), Slice(FIELDS, CUT, i), replacement,
                     Slice(FIELDS, Plus(i, L(1)), L(None)))
    details = record(default=at(atom, 1), role=get(RULE, "role"), copied=Not(present(fixed)), helper=at(helper, 1))
    result = record(output=fields, groups=edited_groups(i, Count(V("inserted")), call, shift), parameter=details)
    use = bind(("i", at(V("sites"), 0)), ("inserted", added), result)
    found = Let("sites", FilterList(sites, "site", present(V("site"))),
                IfThenElse(Eq(Count(V("sites")), L(1)), use, L(None)))
    return IfThenElse(And(Eq(V("layout"), get(RULE, "layout")), external), found, L(None))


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
