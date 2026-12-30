"""Graph terms for a demonstrated addition at two connected syntax groups."""
from scripts.practice_checks import present
from scripts.practice_seed_lib import at, bind, get, record
from scripts.practice_surround import end, kind, start
from scripts.practice_two_changes import combine
from scripts.track_i_seed_lib import (
    A, And, Count, Eq, Exists, FilterList, Gt, IfThenElse, In, IndexedMap, L, Let, Lte,
    MapList, MapSet, Minus, N, Not, Or, Pick, Plus, Slice, V, Vec,
)


FIELDS, GROUPS, KEY = V("flow_fields"), V("flow_groups"), V("new_name")
FORMAL, USE = V("formal"), V("forwarded")
IDENTIFIER = L("python/function_definition/*/identifier")


def token(i):
    return at(at(FIELDS, i), 1)


def last(items):
    return at(items, Minus(Count(items), L(1)))


def separator(parent, child):
    # Prefer the preceding line break at this list depth. An annotation
    # or argument can itself contain a comma and start a new line.
    stop = start(child)
    index = V("gap_index")
    span = V("nested")
    nested = And(Gt(start(span), start(parent)), Gt(index, start(span)), Gt(end(span), index))
    gap = V("gap")
    comma = Vec(L("python/function_definition/*/,"), L(","))
    split = And(Gt(index, start(parent)), Eq(at(gap, 0), L("python/function_definition/*/relative_gap")),
                Eq(at(FIELDS, Minus(index, L(1))), comma), Not(Exists(GROUPS, "nested", nested)))
    breaks = IndexedMap(Slice(FIELDS, L(0), stop), "gap", "gap_index", IfThenElse(split, index, L(None)))
    previous = Minus(stop, L(1))
    valid = And(Gt(stop, Plus(start(parent), L(2))), Eq(at(FIELDS, Minus(stop, L(2))), comma),
                In(at(at(FIELDS, previous), 0), Vec(L("python/function_definition/*/gap"),
                                                    L("python/function_definition/*/relative_gap"))))
    i = IfThenElse(Gt(Count(V("breaks")), L(0)), last(V("breaks")), previous)
    selected = Let("breaks", FilterList(breaks, "k", present(V("k"))), Vec(at(FIELDS, Minus(stop, L(2))), at(FIELDS, i)))
    return IfThenElse(valid, selected, L(None))


def duplicate_groups(shift):
    # Move an enclosing range's end past the new item. The existing
    # item itself, and every child in it, stops before the insertion.
    span = V("span")
    a, b = end(FORMAL), end(USE)
    first, second = Count(V("introduce")), Count(V("pass_on"))

    def move(i, left):
        past = (lambda p: Lte(p, i)) if left else (lambda p: Gt(i, p))
        return Plus(Plus(i, IfThenElse(past(a), first, L(0))), IfThenElse(past(b), second, L(0)))

    def original(region):
        return MapList(FilterList(GROUPS, "span", region), "span",
                       Vec(move(start(span), True), move(end(span), False), kind(span)))

    def copy(item, extra):
        inside = And(Lte(start(item), start(span)), Lte(end(span), end(item)))
        offset = Plus(Minus(end(item), start(item)), Plus(extra, L(2)))
        return shift(FilterList(GROUPS, "span", inside), offset)

    return combine(original(Gt(a, start(span))), copy(FORMAL, L(0)),
                   original(And(Lte(a, start(span)), Gt(b, start(span)))), copy(USE, first),
                   original(Lte(b, start(span))))


def changed(shift):
    name = Vec(IDENTIFIER, KEY)
    header = Slice(FIELDS, Plus(start(FORMAL), L(1)), end(FORMAL))
    join = Slice(FIELDS, Plus(start(USE), L(1)), Minus(end(USE), L(1)))
    a, b = end(FORMAL), end(USE)
    declaration = combine(V("head_sep"), Vec(name), header)
    forwarding = combine(V("arg_sep"), Vec(name), join, Vec(name))
    after = combine(Slice(FIELDS, L(0), a), V("introduce"), Slice(FIELDS, a, b), V("pass_on"),
                    Slice(FIELDS, b, L(None)))
    # Only the two names and the location of the sites can vary.
    # Keep the declaration type, default and use of the old parameter.
    pattern = record(signature=header, use=join, formal=kind(FORMAL))
    return bind(("introduce", declaration), ("pass_on", forwarding),
                record(output=after, groups=duplicate_groups(shift), template=pattern,
                       previous=V("previous_name"), receiver=token(Minus(start(V("call_args")), L(1))),
                       sites=Vec(a, b)))


def literal_default():
    # An expression could construct a new object or run code when
    # the function is defined. Transfer only one immutable literal.
    slots = Slice(FIELDS, start(FORMAL), end(FORMAL))
    token = V("decl_token")
    values = ("none", "true", "false", "integer", "float")
    atoms = FilterList(slots, "decl_token", Not(Eq(at(token, 0), L("python/function_definition/*/gap"))))
    equals = Vec(L("python/function_definition/*/="), L("="))
    tail = at(last(V("atoms")), 0)
    return Let("atoms", atoms, And(Eq(at(V("atoms"), Minus(Count(V("atoms")), L(2))), equals),
                                   In(tail, Vec(*(L("python/function_definition/*/" + kind) for kind in values)))))


def extend(fields, groups, name, shift):
    # Locate the last optional keyword-only parameter and its sole
    # same-name forwarding use. Other parameters and calls are untouched.
    mark = V("mark")
    signature = V("params")
    form = And(In(kind(mark), Vec(L("default_parameter"), L("typed_default_parameter"))),
               Gt(start(mark), start(signature)), Eq(end(mark), Minus(end(signature), L(1))))
    star = And(Eq(kind(mark), L("keyword_separator")), Gt(start(mark), start(signature)),
               Lte(end(mark), start(FORMAL)))
    old = V("previous_name")
    edge = And(Eq(kind(mark), L("keyword_argument")), Gt(start(mark), end(signature)),
               Eq(token(start(mark)), old), Eq(token(Minus(end(mark), L(1))), old),
               Eq(end(mark), Plus(start(mark), L(3))), Eq(token(Plus(start(mark), L(1))), L("=")))
    contains = And(Eq(kind(mark), L("argument_list")), Gt(start(USE), start(mark)), Gt(end(mark), end(USE)))
    shadow = In(kind(mark), Vec(L("lambda"), L("class_definition"), L("function_definition"),
                                L("list_comprehension"), L("dictionary_comprehension"),
                                L("set_comprehension"), L("generator_expression")))
    fresh = Not(Exists(FIELDS, "field", And(Eq(at(V("field"), 0), IDENTIFIER), Eq(at(V("field"), 1), KEY))))
    # The copied call and template must use a plain parameter name.
    valid = And(Eq(Count(V("signatures")), L(1)), Eq(Count(V("params_at_end")), L(1)),
                Exists(GROUPS, "mark", star), Eq(Count(V("uses")), L(1)), present(V("call_args")),
                Eq(at(at(FIELDS, start(FORMAL)), 0), IDENTIFIER),
                Eq(at(at(FIELDS, start(USE)), 0), IDENTIFIER),
                Eq(at(at(FIELDS, Minus(end(USE), L(1))), 0), IDENTIFIER),
                Eq(at(at(FIELDS, Minus(start(V("call_args")), L(1))), 0), IDENTIFIER),
                fresh, literal_default(), Not(Exists(Slice(GROUPS, L(1), L(None)), "mark", shadow)))
    ready = bind(("head_sep", separator(signature, FORMAL)), ("arg_sep", separator(V("call_args"), USE)),
                 IfThenElse(And(present(V("head_sep")), present(V("arg_sep"))), changed(shift), L(None)))
    return bind(("flow_fields", fields), ("flow_groups", groups), ("new_name", name),
                ("signatures", FilterList(GROUPS, "mark", Eq(kind(mark), L("parameters")))),
                ("params", at(V("signatures"), 0)), ("params_at_end", FilterList(GROUPS, "mark", form)),
                ("formal", at(V("params_at_end"), 0)), ("previous_name", token(start(FORMAL))),
                ("uses", FilterList(GROUPS, "mark", edge)), ("forwarded", at(V("uses"), 0)),
                ("call_args", last(FilterList(GROUPS, "mark", contains))),
                IfThenElse(valid, ready, L(None)))


def examples(lessons, index, shift):
    # The instruction, signature and keyword use must reproduce both
    # the terminals and the complete tree for every demonstration.
    name = at(at(A("ex", "instruction"), index), 1)
    result = extend(A("ex", "before"), A("ex", "groups"), name, shift)
    correct = And(present(V("edit")), Eq(get(V("edit"), "output"), A("ex", "after")),
                  Eq(get(V("edit"), "groups"), shift(A("ex", "result_groups"), L(0))))
    replay = Let("edit", result, IfThenElse(correct, V("edit"), L(None)))

    def values(key):
        return MapSet(V("replays"), "row", get(V("row"), key))

    common = And(Not(In(L(None), V("replays"))), Eq(Count(values("template")), L(1)),
                 Gt(Count(values("previous")), L(1)), Gt(Count(values("receiver")), L(1)))
    return Let("replays", MapList(lessons, "ex", replay), IfThenElse(common, Pick(values("template")), L(None)))


def regions(words, readings, lessons, path, owner, declaration, inside, plain, shift):
    # Broaden a window only in the failed-call comparison, and only
    # when the complete demonstrations prove the same two insertions.
    role = at(V("roles"), 0)
    key, name = get(role, "index"), get(V("argument"), "keyword")
    supported = And(present(V("argument")), Eq(Count(V("roles")), L(1)), Eq(Count(V("gaps")), L(1)),
                    Eq(Count(get(role, "outputs")), L(3)), Eq(Count(get(role, "inputs")), L(0)),
                    Eq(Count(A("pattern", "exclusions")), L(0)), plain(name))
    row = V("reading")
    fields, groups = get(row, "fields"), get(row, "groups")
    phrase = IndexedMap(words, "item", "position",
                        IfThenElse(Eq(V("position"), key), Vec(L("word"), name), V("item")))
    proposal = extend(fields, groups, name, shift)
    window = record(start=L(0), end=Count(fields), groups=get(V("edit"), "groups"))
    application = record(status=L("prediction"), output=get(V("edit"), "output"), window=window,
                         result_groups=get(V("edit"), "groups"))
    step = record(fields=fields, groups=groups, proposal=application, previous=get(V("edit"), "previous"),
                  receiver=get(V("edit"), "receiver"))
    candidate = record(path=path, line=get(row, "line"), index=V("row_index"), owner=owner, origin=get(row, "origin"),
                       start=L(0), end=Count(fields), phrase=phrase, forwarding=step)
    use = Let("edit", proposal, IfThenElse(Eq(get(V("edit"), "template"), V("example")), candidate, L(None)))
    rows = IndexedMap(readings, "reading", "row_index", IfThenElse(And(declaration, inside), use, L(None)))
    learned = Let("example", examples(lessons, key, shift),
                  IfThenElse(present(V("example")), FilterList(rows, "match", present(V("match"))), Vec()))
    return IfThenElse(supported, learned, Vec())


def approved_region():
    experiments = N("request", "checks_effect")
    cue = A("experiment", "word_cue")
    region = get(A("utterance", "word_plan"), "region")
    ready = And(Eq(A("request", "testing"), L(True)), Eq(Count(experiments), L(1)),
                Eq(A("request", "within"), L(True)))
    members = get(region, "members")
    plan = And(present(V("utterance")), Eq(A("utterance", "owner"), V("agent")),
               Eq(A("utterance", "word_phase"), L("planned")), present(A("utterance", "comparison")),
               Eq(get(region, "phrase"), A("request", "instruction")),
               Or(present(members), present(get(region, "forwarding"))))
    targets = IfThenElse(present(members), members, Vec(region))
    link = bind(("experiment", Pick(experiments)), ("utterance", cue), IfThenElse(plan, targets, L(None)))
    return IfThenElse(ready, link, L(None))


def at_approved_site(ordinary, reserved, identifier):
    # A shared instruction is addressed to two measured declarations.
    # Keep the original prediction for exact matches in either one.
    sites = V("forwarding")
    found = FilterList(sites, "place", Eq(get(V("place"), "index"), V("case_index")))
    missing = And(present(sites), Not(present(V("address"))))
    edit = IfThenElse(present(get(V("address"), "forwarding")), checked(reserved, identifier), ordinary)
    return Let("address", IfThenElse(present(sites), at(found, 0), L(None)),
               IfThenElse(missing, record(status=L("outside_pattern")), edit))


def checked(reserved, identifier):
    # Do not relocate an approved splice if the source, parse or
    # symbol table changes before the placement and effect checks.
    region = V("address")
    step = get(region, "forwarding")
    i = V("case_index")
    normalized = Not(Exists(V("case"), "field",
                            And(Eq(at(V("field"), 0), IDENTIFIER),
                                Not(Eq(identifier(V("field")), at(V("field"), 1))))))
    valid = And(normalized, Eq(get(region, "index"), i), Eq(V("case"), get(step, "fields")),
                Eq(at(A("request", "groups"), i), get(step, "groups")),
                Not(Exists(A("request", "word_roles"), "role",
                           In(at(at(A("request", "instruction"), get(V("role"), "index")), 1), reserved))))
    return IfThenElse(valid, get(step, "proposal"), record(status=L("outside_pattern")))
