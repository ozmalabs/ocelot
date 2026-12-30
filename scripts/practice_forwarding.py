"""Graph terms for a demonstrated addition at two connected syntax groups."""
from scripts import practice_parameters
from scripts.practice_checks import present
from scripts.practice_seed_lib import at, bind, get, record
from scripts.practice_surround import end, kind, start
from scripts.practice_two_changes import combine
from scripts.track_i_seed_lib import (
    A, And, AntiUnify, Append, Count, Covers, Eq, Exists, FilterList, Gt, IfThenElse, In, IndexedMap, L, Let, Lte,
    MapList, MapSet, Minus, N, Not, Or, Pick, Plus, Slice, Sort, V, Vec,
)


FIELDS, GROUPS, KEY = V("flow_fields"), V("flow_groups"), V("new_name")
FORMAL, USE = V("formal"), V("forwarded")
IDENTIFIER = L("python/function_definition/*/identifier")


def token(i):
    return at(at(FIELDS, i), 1)


def last(items):
    return at(items, Minus(Count(items), L(1)))


def separator(parent, child, example):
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
    # A solitary argument has no preceding separator to copy.
    return IfThenElse(valid, selected, IfThenElse(Eq(stop, Plus(start(parent), L(1))), example, L(None)))


def insert_groups(shift):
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

    def insert(key, offset):
        return shift(get(get(V("recipe"), key), "groups"), Plus(offset, L(2)))

    return combine(original(Gt(a, start(span))), insert("declaration", a),
                   original(And(Lte(a, start(span)), Gt(b, start(span)))), insert("argument", Plus(b, first)),
                   original(Lte(b, start(span))))


def literal_default(fields, groups, mark):
    # Only a single immutable literal can travel. If annotated,
    # the type must already occur in the same role at the target.
    typed = L("typed_default_parameter")
    slots = Slice(fields, start(mark), end(mark))
    values = ("none", "true", "false", "integer", "float")
    atom = V("decl_token")
    atoms = FilterList(slots, "decl_token", Not(Eq(at(atom, 0), L("python/function_definition/*/gap"))))
    equals = Vec(L("python/function_definition/*/="), L("="))
    untyped = And(Eq(kind(mark), L("default_parameter")), Eq(Count(V("atoms")), L(3)))
    # Reject calls inside a copied annotation, even when it has
    # identical spelling across the examples.
    sub = V("subgroup")
    nested = And(Gt(start(sub), start(mark)), Lte(end(sub), end(mark)), Eq(kind(sub), L("call")))
    repeat = And(Eq(kind(mark), typed), Eq(kind(FORMAL), typed), Not(Exists(groups, "subgroup", nested)),
                 Eq(Slice(slots, L(1), L(None)), Slice(FIELDS, Plus(start(FORMAL), L(1)), end(FORMAL))))
    tail = at(last(V("atoms")), 0)
    return Let("atoms", atoms, And(Or(untyped, repeat),
                                   Eq(at(V("atoms"), Minus(Count(V("atoms")), L(2))), equals),
                                   In(tail, Vec(*(L("python/function_definition/*/" + k) for k in values)))))


def additions(shift):
    # Cut both inserted fragments out of a demonstration. The first
    # keyword declaration ends the first cut. The final occurrence
    # of the new name ends the second one. A complete replay below
    # must account for every other token, separator and syntax group.
    fields, groups = A("ex", "after"), A("ex", "result_groups")
    mark = V("mark")
    name = Vec(IDENTIFIER, KEY)
    added = And(In(kind(mark), Vec(L("default_parameter"), L("typed_default_parameter"))),
                Eq(at(fields, start(mark)), name))
    stop, first = end(V("added")), end(FORMAL)
    second = Plus(end(USE), Minus(stop, first))
    occurrences = IndexedMap(fields, "cell", "pos", IfThenElse(Eq(V("cell"), name), V("pos"), L(None)))
    last_read = last(FilterList(occurrences, "pos", present(V("pos"))))
    comma = Vec(L("python/function_definition/*/,"), L(","))
    gap = L("python/function_definition/*/gap")
    offset = Plus(first, L(2))
    star = Vec(L("python/function_definition/*/*"), L("*"))
    separator = And(Eq(at(fields, offset), star), Eq(at(fields, Plus(offset, L(1))), comma),
                    Eq(at(at(fields, Plus(offset, L(2))), 0), gap), Eq(start(V("added")), Plus(offset, L(3))))
    # The read must be the direct argument or the entire value of a
    # keyword. A call or attribute around a name is a different lesson.
    use = Plus(second, L(2))
    named = And(Eq(V("read_index"), Plus(use, L(2))), Eq(at(at(fields, use), 0), IDENTIFIER),
                Eq(at(at(fields, Plus(use, L(1))), 1), L("=")),
                In(Vec(use, Plus(V("read_index"), L(1)), L("keyword_argument")), groups))
    valid = And(Eq(Count(V("declarations_added")), L(1)), literal_default(fields, groups, V("added")),
                Or(Eq(start(V("added")), offset), separator), Or(Eq(use, V("read_index")), named))

    def part(left, right):
        begin = Plus(left, L(2))
        inside = And(Lte(begin, start(mark)), Lte(end(mark), right))
        subtree = shift(FilterList(groups, "mark", inside), Minus(L(0), begin))
        cells = Slice(fields, begin, right)
        template = MapList(cells, "cell", IfThenElse(Eq(V("cell"), name), L(None), V("cell")))
        return record(groups=subtree, tokens=template, separator=Slice(fields, left, begin))

    recipe = record(declaration=part(first, stop), argument=part(second, Plus(V("read_index"), L(1))))
    return bind(("declarations_added", FilterList(groups, "mark", added)), ("added", at(V("declarations_added"), 0)),
                ("read_index", last_read), IfThenElse(valid, recipe, L(None)))


def copy_pair(shift):
    # A repeatable relation is stronger than a match on two examples.
    # Compare the entire proposed insertion with the old groups,
    # including all children and the locations of the name slots.
    span = V("subgroup")
    comma = Vec(L("python/function_definition/*/,"), L(","))
    fallback = Vec(comma, Vec(L("python/function_definition/*/gap"), L(" ")))

    def mirror(mark, slots):
        inside = And(Lte(start(mark), start(span)), Lte(end(span), end(mark)))
        groups = shift(FilterList(GROUPS, "subgroup", inside), Minus(L(0), start(mark)))
        fields = Slice(FIELDS, start(mark), end(mark))
        values = IndexedMap(fields, "atom", "column",
                            IfThenElse(In(V("column"), slots), L(None), V("atom")))
        return record(tokens=values, groups=groups, separator=fallback)

    prior = record(declaration=mirror(FORMAL, Vec(L(0))), argument=mirror(USE, Vec(L(0), L(2))))
    simple = And(In(kind(FORMAL), Vec(L("default_parameter"), L("typed_default_parameter"))),
                 Eq(kind(USE), L("keyword_argument")), Eq(token(start(USE)), V("previous_name")),
                 literal_default(FIELDS, GROUPS, FORMAL))
    return IfThenElse(simple, prior, L(None))


def repeats_previous(shift):
    def same(part, key):
        return Eq(get(get(V("original"), part), key), get(get(V("recipe"), part), key))

    return Let("original", copy_pair(shift),
               And(present(V("original")), *(same(k, prop) for k in ("declaration", "argument")
                                              for prop in ("tokens", "groups"))))


def argument_order():
    # A new keyword can follow a positional argument only when
    # its other positional siblings have already been supplied.
    # Inspect the next child at this depth, never a nested label.
    part = get(V("recipe"), "argument")
    label = Eq(kind(V("piece")), L("keyword_argument"))
    needed = And(Eq(kind(USE), L("positional")), Exists(get(part, "groups"), "piece", label))
    left, right = end(USE), Minus(end(V("call_args")), L(1))
    skip = Vec(*(L("python/function_definition/*/" + s) for s in (",", "gap", "relative_gap")))
    offset = IfThenElse(In(at(V("token"), 0), skip), L(None), Plus(left, V("offset")))
    positions = IndexedMap(Slice(FIELDS, left, right), "token", "offset", offset)
    start_at = FilterList(positions, "i", present(V("i")))
    child = V("sibling")
    named = And(Eq(kind(child), L("keyword_argument")), Eq(start(child), at(V("starts"), 0)),
                Lte(end(child), right))
    allowed = Or(Eq(Count(V("starts")), L(0)), Exists(GROUPS, "sibling", named))
    # An unpacking at this level can already supply the new argument.
    # Do not count one inside a different call or collection.
    args, splat, other = V("call_args"), V("splat"), V("inner")
    nested = And(Gt(start(other), start(args)), Gt(start(splat), start(other)), Gt(end(other), start(splat)))
    direct = And(In(kind(splat), Vec(L("list_splat"), L("dictionary_splat"))),
                 Gt(start(splat), start(args)), Gt(end(args), end(splat)), Not(Exists(GROUPS, "inner", nested)))
    return And(Not(Exists(GROUPS, "splat", direct)), Or(Not(needed), Let("starts", start_at, allowed)))


def apply(shift, *, training):
    def gap(key, parent, previous):
        return separator(parent, previous, get(get(V("recipe"), key), "separator"))

    def insert(key, prefix):
        part = get(V("recipe"), key)
        filled = MapList(get(part, "tokens"), "atom",
                         IfThenElse(present(V("atom")), V("atom"), Vec(IDENTIFIER, KEY)))
        return combine(prefix, filled)

    a, b = end(FORMAL), end(USE)
    after = combine(Slice(FIELDS, L(0), a), V("introduce"), Slice(FIELDS, a, b), V("pass_on"),
                    Slice(FIELDS, b, L(None)))
    evidence = dict(rule=V("recipe"), source=V("anchor"), copied=repeats_previous(shift)) if training else {}
    built = bind(("introduce", insert("declaration", V("left_gap"))), ("pass_on", insert("argument", V("right_gap"))),
                 record(output=after, groups=insert_groups(shift), previous=V("previous_name"),
                        receiver=token(Minus(start(V("call_args")), L(1))), capture=V("capture"), **evidence))
    return bind(("left_gap", gap("declaration", V("params"), FORMAL)),
                ("right_gap", gap("argument", V("call_args"), USE)),
                IfThenElse(And(present(V("left_gap")), present(V("right_gap")), argument_order()), built, L(None)))


def argument_sites():
    # Pick only direct arguments. A name in an expression nested
    # inside that argument must not be interpreted as a forwarding edge.
    position = V("at_name")
    mark = V("containing")
    inside = And(Lte(start(mark), position), Gt(end(mark), position))
    local = last(FilterList(GROUPS, "containing", inside))
    raw = Vec(position, Plus(position, L(1)), L("positional"))
    argument = V("parent_group")
    keyword = And(Eq(kind(argument), L("keyword_argument")), Eq(end(argument), Plus(position, L(1))),
                  Eq(Plus(start(argument), L(2)), position), Eq(token(Minus(position, L(1))), L("=")))
    use = IfThenElse(Eq(kind(argument), L("argument_list")), raw, IfThenElse(keyword, argument, L(None)))
    old = Vec(IDENTIFIER, V("previous_name"))
    candidate = And(Gt(position, end(V("params"))), Eq(V("term"), old))
    sites = IndexedMap(FIELDS, "term", "at_name",
                       IfThenElse(candidate, Let("parent_group", local, use), L(None)))
    return FilterList(sites, "argument", present(V("argument")))


def capture():
    # An inner call may use exactly one outer parameter as its
    # model. Verify its lexical source and account for the entire
    # change to the compiler's observations before any trial.
    scope, child, nested = V("lexical"), V("child"), at(V("barriers"), 0)
    earlier = V("previous_name")
    params, free = get(scope, "parameters"), get(child, "free")
    inner_args, call = at(V("signatures"), 1), V("call_args")
    body = V("body")
    inside = And(Eq(kind(body), L("block")), Gt(start(body), end(inner_args)),
                 Lte(end(body), end(nested)), Gt(start(call), start(body)), Lte(end(call), end(body)))
    name = get(child, "name")
    consistent = And(Eq(Count(V("barriers")), L(1)), Eq(kind(nested), L("function_definition")),
                     Eq(Count(V("signatures")), L(2)), Gt(start(nested), end(V("params"))),
                     Gt(start(inner_args), start(nested)), Eq(name, token(Minus(start(inner_args), L(1)))),
                     Exists(GROUPS, "body", inside), Eq(Count(get(scope, "children")), L(1)),
                     Eq(get(child, "kind"), L("function")), Eq(Count(get(child, "nonlocals")), L(0)),
                     In(earlier, params), In(earlier, free), Not(In(earlier, get(scope, "assigned"))),
                     Not(In(earlier, get(scope, "imported"))), Not(In(KEY, params)), Not(In(KEY, free)))
    result = record(name=name, kind=get(child, "kind"), free=Sort(Append(free, KEY)), nonlocals=get(child, "nonlocals"))
    revised = record(parameters=Sort(Append(params, KEY)), assigned=get(scope, "assigned"),
                     imported=get(scope, "imported"), children=MapList(get(scope, "children"), "inner", result))
    return Let("child", at(get(scope, "children"), 0),
               IfThenElse(consistent, record(before=scope, after=revised, span=nested), L(None)))


def extend(fields, groups, name, shift, scope, *, training=False):
    mark, signature = V("mark"), V("params")
    stop = Minus(end(signature), L(1))
    form = And(In(kind(mark), Vec(L("default_parameter"), L("typed_default_parameter"))),
               Gt(start(mark), start(signature)), Eq(end(mark), stop))
    bare = Vec(Minus(stop, L(1)), stop, L("required_parameter"))
    old = V("previous_name")
    star = And(Eq(kind(mark), L("keyword_separator")), Gt(start(mark), start(signature)),
               Lte(end(mark), start(FORMAL)))
    contains = And(Eq(kind(mark), L("argument_list")), Gt(start(USE), start(mark)), Gt(end(mark), end(USE)))
    shadow = In(kind(mark), Vec(L("lambda"), L("class_definition"), L("function_definition"),
                                L("list_comprehension"), L("dictionary_comprehension"),
                                L("set_comprehension"), L("generator_expression")))
    fresh = Not(Exists(FIELDS, "field", Eq(V("field"), Vec(IDENTIFIER, KEY))))
    direct = And(Eq(Count(V("signatures")), L(1)), Eq(Count(V("barriers")), L(0)))
    through = present(V("capture"))
    if training:
        approved = Or(direct, And(through, Not(present(A("ex", "spellings"))),
                                  Eq(get(V("capture"), "after"), at(A("ex", "child_scopes"), 1))))
    else:
        approved = IfThenElse(Eq(get(V("example"), "nested"), L(True)), through, direct)
    valid = And(approved, Eq(Count(V("uses")), L(1)), present(V("call_args")),
                Eq(at(at(FIELDS, start(FORMAL)), 0), IDENTIFIER),
                Eq(at(at(FIELDS, start(USE)), 0), IDENTIFIER),
                Eq(at(at(FIELDS, Minus(start(V("call_args")), L(1))), 0), IDENTIFIER),
                fresh)
    label = token(start(USE))
    # Keep the old type, default and way the call receives the value.
    # A label that varied between examples may vary again.
    anchor = Vec(kind(FORMAL), Slice(FIELDS, Plus(start(FORMAL), L(1)), end(FORMAL)), Exists(GROUPS, "mark", star),
                 kind(USE), Eq(label, old), label)
    if training:
        recipe = additions(shift)
    else:
        ready = Eq(Slice(V("anchor"), L(2), L(5)), get(V("example"), "repeat"))
        literal = IfThenElse(Covers(get(V("example"), "shape"), V("anchor")), get(V("example"), "rule"), L(None))
        recipe = IfThenElse(present(get(V("example"), "repeat")), IfThenElse(ready, copy_pair(shift), L(None)), literal)
    ready = bind(("anchor", anchor), ("recipe", recipe),
                 IfThenElse(present(V("recipe")), apply(shift, training=training), L(None)))
    formal = IfThenElse(Eq(Count(V("params_at_end")), L(1)), at(V("params_at_end"), 0), bare)
    return bind(("flow_fields", fields), ("flow_groups", groups), ("new_name", name),
                ("signatures", FilterList(GROUPS, "mark", Eq(kind(mark), L("parameters")))),
                ("params", at(V("signatures"), 0)), ("params_at_end", FilterList(GROUPS, "mark", form)),
                ("formal", formal), ("previous_name", token(start(FORMAL))),
                ("uses", argument_sites()), ("forwarded", at(V("uses"), 0)),
                ("call_args", last(FilterList(GROUPS, "mark", contains))),
                ("barriers", FilterList(Slice(GROUPS, L(1), L(None)), "mark", shadow)),
                ("lexical", scope), ("capture", IfThenElse(present(V("lexical")), capture(), L(None))),
                IfThenElse(valid, ready, L(None)))


def examples(lessons, index, shift):
    # The instruction, signature and keyword use must reproduce both
    # the terminals and the complete tree for every demonstration.
    name = at(at(A("ex", "instruction"), index), 1)
    result = extend(A("ex", "before"), A("ex", "groups"), name, shift, at(A("ex", "child_scopes"), 0), training=True)
    correct = And(present(V("edit")), Eq(get(V("edit"), "output"), A("ex", "after")),
                  Eq(get(V("edit"), "groups"), shift(A("ex", "result_groups"), L(0))))
    replay = Let("edit", result, IfThenElse(correct, V("edit"), L(None)))

    def values(key):
        return MapSet(V("replays"), "row", get(V("row"), key))

    fixed = MapSet(V("replays"), "row", Slice(get(V("row"), "source"), L(0), L(5)))
    sites = MapSet(V("replays"), "row", Slice(get(V("row"), "source"), L(2), L(5)))
    modes = MapSet(V("replays"), "row", present(get(V("row"), "capture")))
    common = And(Not(In(L(None), V("replays"))), Eq(Count(V("modes")), L(1)), Gt(Count(values("previous")), L(1)),
                 Gt(Count(values("receiver")), L(1)))
    features = MapList(V("replays"), "row", get(V("row"), "source"))
    literal = And(Eq(Count(values("rule")), L(1)), Eq(Count(fixed), L(1)))
    nested = Pick(V("modes"))
    result = record(shape=AntiUnify(features), rule=Pick(values("rule")), nested=nested)
    # A variable type or default can be repeated only when every
    # input and output pair proves the same two copies.
    copy = And(Eq(Count(sites), L(1)), Gt(Count(fixed), L(1)), Not(In(L(False), values("copied"))))
    model = IfThenElse(literal, result, IfThenElse(copy, record(repeat=Pick(sites), nested=nested), L(None)))
    flow = bind(("replays", MapList(lessons, "ex", replay)), ("modes", modes), IfThenElse(common, model, L(None)))
    return Let("flow", flow, IfThenElse(present(V("flow")), V("flow"), practice_parameters.examples(lessons, index, shift)))


def proposal_for(fields, groups, name, shift, scope):
    parameter = get(V("example"), "parameter")
    return IfThenElse(present(parameter), practice_parameters.apply(fields, groups, name, parameter, shift),
                      extend(fields, groups, name, shift, scope))


def acquire(lessons, width, constant, scope, plain, shift):
    # A whole-function pair can be much larger than a uniform
    # instruction. Never align those fields against one another.
    words = A("ex", "instruction")
    ctx = A("ex", "context")
    valid = And(Eq(A("ex", "isolate"), L(True)), Not(present(A("ex", "follow"))),
                Eq(at(ctx, 0), L("function_definition")), Eq(at(ctx, 1), L("module")),
                Eq(A("ex", "subject"), A("ex", "result_subject")),
                Lte(Count(A("ex", "before")), L(2048)), Lte(Count(A("ex", "after")), L(2048)))
    possible = And(Eq(A("practice", "unit"), L("function_definition/*")), Eq(Count(width), L(1)),
                   Gt(Pick(width), L(1)), Lte(Count(lessons), L(64)),
                   Eq(Count(A("pattern", "exclusions")), L(0)), Not(Exists(lessons, "ex", Not(valid))))
    head = AntiUnify(MapList(lessons, "ex", words))
    slots = IndexedMap(V("head"), "word", "i", IfThenElse(constant(V("word")), L(None), V("i")))
    word = at(at(words, V("slot")), 1)
    named = And(Eq(Count(V("vary")), L(1)), Not(Exists(lessons, "ex", Not(plain(word)))))
    relation = record(method=L("instruction"), before=V("head"), length=Pick(width), scope=scope,
                      language=L("python"), forwarding=V("model"), slot=V("slot"), local_words=Vec())
    learned = Let("model", examples(lessons, V("slot"), shift),
                  IfThenElse(present(V("model")), relation, L(None)))
    fit = bind(("head", head), ("vary", FilterList(slots, "i", present(V("i")))), ("slot", at(V("vary"), 0)),
               IfThenElse(named, learned, L(None)))
    more = Lte(Count(MapSet(lessons, "ex", words)), L(1))
    pending = record(method=L("instruction"), reason=L("need_distinct_instructions"))
    return IfThenElse(possible, IfThenElse(more, pending, fit), L(None))


def application(fields):
    window = record(start=L(0), end=Count(fields), groups=get(V("edit"), "groups"), capture=get(V("edit"), "capture"))
    return record(status=L("prediction"), output=get(V("edit"), "output"), window=window,
                  result_groups=get(V("edit"), "groups"))


def regions(words, readings, lessons, stored, path, owner, declaration, inside, plain, shift):
    # Broaden a window only in the failed-call comparison, and only
    # when the complete demonstrations prove the same two insertions.
    role = at(V("roles"), 0)
    key, name = get(role, "index"), get(V("argument"), "keyword")
    supported = And(present(V("argument")), Eq(Count(V("roles")), L(1)), Eq(Count(V("gaps")), L(1)),
                    Or(present(stored), In(Count(get(role, "outputs")), Vec(L(2), L(3)))),
                    Eq(Count(get(role, "inputs")), L(0)),
                    Eq(Count(A("pattern", "exclusions")), L(0)), plain(name))
    row = V("reading")
    fields, groups = get(row, "fields"), get(row, "groups")
    phrase = IndexedMap(words, "item", "position",
                        IfThenElse(Eq(V("position"), key), Vec(L("word"), name), V("item")))
    proposal = proposal_for(fields, groups, name, shift, get(row, "child_scope"))
    step = record(fields=fields, groups=groups, proposal=application(fields), previous=get(V("edit"), "previous"),
                  receiver=get(V("edit"), "receiver"), parameter=get(V("edit"), "parameter"))
    candidate = record(path=path, line=get(row, "line"), index=V("row_index"), owner=owner, origin=get(row, "origin"),
                       start=L(0), end=Count(fields), phrase=phrase, forwarding=step)
    use = Let("edit", proposal, IfThenElse(present(V("edit")), candidate, L(None)))
    rows = IndexedMap(readings, "reading", "row_index", IfThenElse(And(declaration, inside), use, L(None)))
    model = IfThenElse(present(stored), stored, examples(lessons, key, shift))
    learned = Let("example", model,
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


def safe_to_bind(reserved, identifier):
    normalized = Not(Exists(V("case"), "field",
                            And(Eq(at(V("field"), 0), IDENTIFIER),
                                Not(Eq(identifier(V("field")), at(V("field"), 1))))))
    return And(normalized, Not(Exists(A("request", "word_roles"), "role",
                                     In(at(at(A("request", "instruction"), get(V("role"), "index")), 1), reserved))))


def instructed(learned, reserved, identifier, plain, shift):
    # Reuse the stored relation at an explicitly instructed region.
    # A rejected call, if supplied, must still go through its own
    # evidence check and may never fall back to a broader prediction.
    i, fields = V("case_index"), V("case")
    context = at(A("request", "contexts"), i)
    keyword = at(at(A("request", "instruction"), learned("slot")), 1)
    allowed = And(Not(present(V("forwarding"))), Eq(at(context, 0), L("function_definition")),
                  Eq(at(context, 1), L("module")), plain(keyword), safe_to_bind(reserved, identifier))
    scope = at(get(A("request", "document"), "child_scopes"), i)
    proposal = proposal_for(fields, at(A("request", "groups"), i), keyword, shift, scope)
    outside = record(status=L("outside_pattern"))
    test = bind(("example", learned("forwarding")), ("edit", proposal),
                IfThenElse(present(V("edit")), application(fields), outside))
    return IfThenElse(allowed, test, outside)


def checked(reserved, identifier):
    # Do not relocate an approved splice if the source, parse or
    # symbol table changes before the placement and effect checks.
    region = V("address")
    step = get(region, "forwarding")
    i = V("case_index")
    capture = get(get(get(step, "proposal"), "window"), "capture")
    same = Eq(at(get(A("request", "document"), "child_scopes"), i), get(capture, "before"))
    valid = And(safe_to_bind(reserved, identifier), Or(Not(present(capture)), same),
                Eq(get(region, "index"), i), Eq(V("case"), get(step, "fields")),
                Eq(at(A("request", "groups"), i), get(step, "groups")))
    return IfThenElse(valid, get(step, "proposal"), record(status=L("outside_pattern")))
