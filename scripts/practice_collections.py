"""Graph terms for inducing projections and mappings from complete collection examples."""
from scripts.practice_seed_lib import at, bind, choose, concat, get, record
from scripts.track_i_seed_lib import (
    A, And, Append, Argmin, Count, Eq, Exists, FilterList, Gt, IfThenElse, In, IndexedMap, L, Let,
    MapList, MapSet, N, Not, Or, Plus, SetT, Slice, Sort, StringConcat, Sum, ToJsonString, Union, V, Vec, ZipWith,
)


CONFIG = A("trial", "collection")
ACTIVE = Not(Eq(CONFIG, L(None)))
FIELDS = get(CONFIG, "fields")
RECORD = get(CONFIG, "record")
KEYED = Not(Eq(RECORD, L(None)))
ZIPPED = Eq(get(CONFIG, "zipped"), L(True))
TUPLE = Eq(get(CONFIG, "tuple"), L(True))
ARGS = A("trial", "parameters")
WIDTH = IfThenElse(ZIPPED, L(2), L(1))
PARAMS = Slice(ARGS, WIDTH, L(None))
EXAMPLES = A("trial", "examples")
SAMPLES = Count(EXAMPLES)


APPLICATION = get(A("trial", "site"), "application")
MARKED = And(ACTIVE, Not(Eq(APPLICATION, L(None))))
ARGUMENTS = get(APPLICATION, "arguments")
ACTUAL = MapList(ARGUMENTS, "arg", get(V("arg"), "text"))


def record_shape():
    # The adapter supplies a dictionary of observed types per row.
    # Unify only equal dictionaries. Order within a record is irrelevant.
    # An empty set of rows supplies no evidence, even if the instructor
    # supplies a nonempty output or a hypothetical question.
    rows = A("sample", "rows")
    distinct = MapSet(rows, "row", V("row"))
    items = {"type": "DictItems", "seq": at(rows, 0)}
    return choose((Eq(Count(rows), L(0)), record(error=L("need at least one observed record"))),
                  (Eq(Count(distinct), L(1)), record(fields=Sort(items))),
                  default=record(error=L("observed records disagree on their keys or types")))


def available():
    # The caller explicitly marks one missing expression. Require
    # evidence for local reads and unshadowed global lookups here.
    def reads(ops):
        observed = get(V("arg"), "reads")
        return And(Gt(Count(observed), L(0)), Not(Exists(observed, "op", Not(In(V("op"), ops)))))

    local = reads(Vec(L("LOAD_FAST"), L("LOAD_FAST_BORROW")))
    lookups = get(APPLICATION, "lookups")
    names = MapList(lookups, "arg", get(V("arg"), "name"))
    expected = Vec(A("trial", "name"), L("tuple"), L("zip"))
    binders = IfThenElse(KEYED, SetT(RECORD), MapSet(FIELDS, "field", at(V("field"), 0)))
    # A sequence expression is evaluated once, including either side
    # of zip. A scalar in the filter can be read once per item.
    scalar_path = Not(Eq(get(V("arg"), "text"), get(V("arg"), "root")))
    return And(Eq(concat(Vec(), names), expected), Not(Exists(lookups, "arg", Not(reads(Vec(L("LOAD_GLOBAL")))))),
               Eq(Count(ARGUMENTS), Count(ARGS)), Eq(Count(MapSet(ACTUAL, "arg", V("arg"))), Count(ARGS)),
               Not(Exists(ARGUMENTS, "arg", Or(Not(local), In(get(V("arg"), "text"), binders)))),
               Not(Exists(Slice(ARGUMENTS, WIDTH, L(None)), "arg", scalar_path)))


def comparison(a, symbol, b):
    # A left operand is always an item field. Keep a right operand's
    # formal position so another call need not share the spelling.
    return record(left=get(a, "name"), symbol=L(symbol), right=get(b, "name"), parameter=get(b, "parameter"))


def stamp(trial):
    # Include binders and field positions, which scalar arithmetic lacks.
    root = A(trial, "read_root")
    nodes = Union(SetT(root), {"type": "ReachableFrom", "node": root})
    binders = MapSet(nodes, "part", Vec(V("part"), *(A("part", key) for key in (
        "var_name", "acc_name", "a_name", "b_name")), *(N("part", "child." + key) for key in (
        "source", "value", "predicate", "seq", "index", "init", "body", "item", "dict", "key"))))
    proof = Vec(A(trial, "collection"), A(trial, "projection"),
                IfThenElse(Eq(root, L(None)), L(None), binders))
    checks = A(trial, "checks")
    stored = Let("proof", proof, IfThenElse(Eq(checks, L(None)), V("proof"), Vec(V("proof"), checks)))
    return IfThenElse(Eq(A(trial, "collection"), L(None)), L(None), stored)


def verify(root):
    # EvalSubgraph runs the re-read program. A native list and tuple can
    # print the same way in JSON. Compare them before crossing that boundary.
    expected = get(V("row"), "output")
    want = IfThenElse(TUPLE, concat(Vec(), expected), expected)
    inputs = get(V("row"), "inputs")
    env = record(**{f"__arg{i}": {"type": "DictGet", "dict": inputs, "key": at(ARGS, i)} for i in range(3)})
    same = Eq({"type": "EvalSubgraph", "node": V("__body")}, V("__expected"))
    check = Let("__expected", want, {"type": "Verify", "env": env, "expected": L(True), "term": same})
    failures = IndexedMap(EXAMPLES, "row", "i", IfThenElse(check, L(None), V("i")))
    failed = FilterList(failures, "index", Not(Eq(V("index"), L(None))))
    return Let("__body", root, IfThenElse(Eq(V("__body"), L(None)), L(None),
               record(count=SAMPLES, failed=failed, outside_range=Vec())))


def arg(point, index):
    return {"type": "DictGet", "dict": point, "key": at(ARGS, index)}


def table(point):
    single = MapList(V("source"), "x", Vec(V("x")))
    zipped = ZipWith(V("source"), arg(point, 1), "x", "y", Vec(V("x"), V("y")))
    # Project by name even when the same keys arrived in a different
    # order. Keep the original dictionaries for independent readback.
    lookup = {"type": "DictGet", "dict": V("entry"), "key": at(V("column"), 0)}
    keyed = MapList(V("source"), "entry", MapList(FIELDS, "column", lookup))
    return Let("source", arg(point, 0),
               choose((ZIPPED, zipped), (KEYED, keyed), (Eq(Count(FIELDS), L(1)), single), default=V("source")))


def witness_inputs():
    # One guard compares two integers. A single row using two ordered
    # values can distinguish different guards. Field names distinguish
    # projected text. These are questions only, never demonstrations.
    schema = concat(FIELDS, MapList(PARAMS, "p", Vec(V("p"), L("integer"))))
    name, kind = at(V("column"), 0), at(V("column"), 1)
    strings = MapList(Vec(name), "s", V("s"))
    choices = choose((Eq(kind, L("integer")), Vec(L(0), L(1))),
                     (Eq(kind, L("strings")), Vec(strings)), default=Vec(name))
    extensions = MapList(choices, "value", Append(V("prefix"), V("value")))
    step = {"type": "Fold", "source": V("grid"), "init": Vec(), "acc_name": "next",
            "var_name": "prefix", "body": concat(V("next"), extensions)}
    grid = {"type": "Fold", "source": schema, "init": Vec(Vec()), "acc_name": "grid",
            "var_name": "column", "body": step}

    def singleton(value):
        return MapList(Vec(value), "member", V("member"))

    items = MapList(Slice(V("point"), L(0), Count(FIELDS)), "element", V("element"))
    pairs = ZipWith(FIELDS, items, "column", "value",
                    {"type": "MkDict", "items": [at(V("column"), 0), V("value")]})
    keyed = {"type": "Fold", "source": pairs, "var_name": "pair", "acc_name": "item", "init": record(),
             "body": {"type": "DictMerge", "a": V("item"), "b": V("pair")}}
    single = choose((KEYED, singleton(keyed)), (Eq(Count(FIELDS), L(1)), items), default=singleton(items))
    rows = {"type": "MkDict", "items": [at(ARGS, 0), single]}
    zipped = {"type": "MkDict", "items": [at(ARGS, i) if j == 0 else singleton(at(V("point"), i))
                                          for i in (0, 1) for j in (0, 1)]}
    index = Plus(Count(FIELDS), V("n"))
    scalar = IndexedMap(PARAMS, "param", "n",
                        {"type": "MkDict", "items": [V("param"), at(V("point"), index)]})
    entry = {"type": "Fold", "source": scalar, "var_name": "next", "acc_name": "record",
             "init": IfThenElse(ZIPPED, zipped, rows),
             "body": {"type": "DictMerge", "a": V("record"), "b": V("next")}}
    return MapList(grid, "point", entry)


def probes(collect_all):
    # When one scalar accompanies a table, try using observed integer
    # values as that limit. Do not invent an expected result.
    observed = at(V("labelled"), 0)
    integers = FilterList(V("fields"), "field", Eq(get(V("field"), "kind"), L("integer")))
    edges = collect_all(table(observed), "cells", MapList(integers, "field", at(V("cells"), get(V("field"), "index"))))
    limits = Sort(MapList(MapSet(edges, "n", V("n")), "n", V("n")))
    one = {"type": "MkDict", "items": [at(ARGS, 0), arg(observed, 0), at(ARGS, 1), V("limit")]}
    two = {"type": "MkDict", "items": [at(ARGS, 0), arg(observed, 0), at(ARGS, 1), arg(observed, 1),
                                      at(ARGS, 2), V("limit")]}
    generated = MapList(Slice(limits, L(0), L(16)), "limit", IfThenElse(ZIPPED, two, one))
    provided = A("trial", "probes")
    natural = IfThenElse(Eq(Count(PARAMS), L(1)), generated, Vec())
    allowed = IfThenElse(Eq(provided, L(None)), concat(natural, witness_inputs()), provided)
    return FilterList(allowed, "point", Not(In(V("point"), V("labelled"))))


def tables():
    # Flatten once for the shared guard search. Keep the row boundaries
    # for comparing observations, including duplicates and empty results.
    constants = MapList(PARAMS, "key", {"type": "DictGet", "dict": V("point"), "key": V("key")})
    cells = MapList(table(V("point")), "fields_in_row", concat(V("fields_in_row"), V("constants")))
    return MapList(V("points"), "point", Let("constants", constants, cells))


def values():
    numbers = FilterList(V("fields"), "field", Eq(get(V("field"), "kind"), L("integer")))
    parameter = record(index=Plus(Count(FIELDS), V("i")), name=V("p"),
                       parameter=Plus(WIDTH, V("i")))
    params = IndexedMap(PARAMS, "p", "i", parameter)
    name = get(V("field"), "name")
    vector = MapList(V("flat"), "row", at(V("row"), get(V("field"), "index")))
    columns = IndexedMap(concat(numbers, params), "field", "i",
                         record(index=V("i"), name=name, parameter=get(V("field"), "parameter"), vector=vector,
                                term=record(type=L("Var"), name=name)))
    return columns


def candidates(collect_all):
    # Membership in a comparison mask is indexed by occurrence. Selecting
    # by membership in the desired list would conflate equal observations.
    start = Sum(Slice(V("tables"), L(0), V("group")), "previous", Count(V("previous")))
    entry = IfThenElse(KEYED, at(V("entries"), V("i")), L(None))
    indexed = IndexedMap(V("rows"), "cells", "i",
                         record(id=Plus(V("start"), V("i")), cells=V("cells"), entry=entry))
    group = bind(("start", start), ("entries", arg(at(V("points"), V("group")), 0)), indexed)
    groups = IndexedMap(V("tables"), "rows", "group", group)
    mask = get(V("guard"), "mask")
    retained = FilterList(V("rows"), "row", Or(Eq(mask, L(None)), In(get(V("row"), "id"), mask)))
    # The same schema can explain both a list and a lookup table.
    # A missing key denotes a list. A missing field denotes the whole
    # record. Fold in input order so later values replace earlier ones.
    def cell(column):
        return at(get(V("row"), "cells"), get(V(column), "index"))

    selected = MapList(retained, "row", cell("field"))
    value = IfThenElse(Eq(V("field"), L(None)), get(V("row"), "entry"), cell("field"))
    pair = {"type": "MkDict", "items": [cell("key"), value]}
    mapping = {"type": "Fold", "source": retained, "var_name": "row", "acc_name": "result",
               "init": record(), "body": {"type": "DictMerge", "a": V("result"), "b": pair}}
    results = MapList(V("groups"), "rows", IfThenElse(Eq(V("key"), L(None)), selected, mapping))
    # Returning the right column of an equality is identical to
    # returning its left column. The left is always an item field.
    term = get(V("guard"), "term")
    alias = And(Eq(get(term, "type"), L("Eq")), Eq(get(get(term, "b"), "name"), get(V("field"), "name")))
    candidate = record(key=get(V("key"), "name"), field=get(V("field"), "name"),
                       guard=get(V("guard"), "expression"), outputs=results, equivalent=alias)
    keys = FilterList(V("fields"), "field", Eq(get(V("field"), "kind"), L("text")))
    choices = IfThenElse(And(KEYED, Not(TUPLE)), Append(keys, L(None)), Vec(L(None)))
    values = IfThenElse(Eq(V("key"), L(None)), V("fields"), Append(V("fields"), L(None)))
    options = collect_all(values, "field", MapList(V("guards"), "guard", candidate))
    return Let("groups", groups, collect_all(choices, "key", options))


def render(join, arguments=ARGS):
    def access(name):
        lookup = StringConcat(RECORD, L("["), ToJsonString(name), L("]"))
        return IfThenElse(KEYED, lookup, name)

    row = IfThenElse(KEYED, RECORD, join(MapList(FIELDS, "field", at(V("field"), 0)), ", "))
    zipped = StringConcat(L("zip("), at(arguments, 0), L(", "), at(arguments, 1), L(")"))
    guard = get(V("fit"), "guard")
    index = get(guard, "parameter")
    right = IfThenElse(Eq(index, L(None)), access(get(guard, "right")), at(arguments, index))
    condition = StringConcat(L(" if "), access(get(guard, "left")), get(guard, "symbol"), right)
    key, field = get(V("fit"), "key"), get(V("fit"), "field")
    mapping = Not(Eq(key, L(None)))
    value = IfThenElse(Eq(field, L(None)), RECORD, access(field))
    pair = StringConcat(access(key), L(": "), value)
    return StringConcat(choose((mapping, L("{")), (TUPLE, L("tuple(")), default=L("[")),
                        IfThenElse(mapping, pair, value),
                        L(" for "), row, L(" in "), IfThenElse(ZIPPED, zipped, at(arguments, 0)),
                        IfThenElse(Eq(guard, L(None)), L(""), condition),
                        choose((mapping, L("}")), (TUPLE, L(")")), default=L("]")))


def question(menu, offset=SAMPLES):
    results = Slice(get(V("fit"), "outputs"), offset, L(None))
    votes = MapSet(V("fits"), "fit", results)
    probes = IndexedMap(V("inputs"), "input", "i", record(inputs=V("input"), draft=at(at(V("behaviours"), 0), V("i"))))
    best = Argmin(menu, "choice", get(V("choice"), "agreeing_pairs"))
    return bind(("behaviours", Sort(MapList(votes, "v", V("v")))), ("probes", probes),
                IfThenElse(Gt(Count(V("behaviours")), L(1)), best, L(None)))


def projection(fit):
    columns = record(field=get(fit, "field"), guard=get(fit, "guard"))
    return IfThenElse(Eq(get(fit, "key"), L(None)), columns,
                      {"type": "DictMerge", "a": columns, "b": record(key=get(fit, "key"))})


def experiments(join):
    # The whole set travels to the comparison rule, or none of it.
    # Keep predictions only for unlabelled probes so a tie after testing
    # can still lead to a question about the surviving programs.
    enabled = Eq(A("trial", "test_requested"), L(True))
    small = Not(Gt(Count(V("fits")), L(8)))
    arguments = IfThenElse(MARKED, ACTUAL, ARGS)
    item = record(projection=projection(V("fit")), term=render(join), inline=render(join, arguments),
                  outputs=Slice(get(V("fit"), "outputs"), SAMPLES, L(None)))
    return IfThenElse(And(enabled, small), record(items=MapList(V("fits"), "fit", item), inputs=V("inputs")), L(None))


def search(guards, menu, collect_all, join):
    fields = IndexedMap(FIELDS, "item", "i", record(name=at(V("item"), 0), kind=at(V("item"), 1), index=V("i")))
    # A scalar-only comparison cannot select a row by its contents.
    arity = Count(FilterList(V("fields"), "field", Eq(get(V("field"), "kind"), L("integer"))))
    options = concat(Vec(record(mask=L(None), expression=L(None))), guards(arity=arity, predicate=L(True), spell=comparison))
    correct = And(Not(get(V("option"), "equivalent")),
                  Eq(Slice(get(V("option"), "outputs"), L(0), SAMPLES), V("expected")))
    count = Count(V("fits"))
    unique = Eq(count, L(1))
    reason = choose((unique, L("unique")), (Gt(count, L(1)), L("ambiguous")), default=L("unresolved"))
    # Carry only the selected columns and guard to the new call.
    return bind(
        ("fields", fields), ("labelled", MapList(EXAMPLES, "row", get(V("row"), "inputs"))),
        ("inputs", probes(collect_all)), ("points", concat(V("labelled"), V("inputs"))), ("tables", tables()),
        ("flat", collect_all(V("tables"), "group", V("group"))),
        ("values", values()), ("guards", options), ("options", candidates(collect_all)),
        ("expected", MapList(EXAMPLES, "row", get(V("row"), "output"))),
        ("fits", FilterList(V("options"), "option", correct)),
        ("fit", IfThenElse(unique, projection(at(V("fits"), 0)), L(None))),
        ("expression", IfThenElse(unique, render(join), L(None))),
        record(search=record(tested=Count(V("options")), matches=count, found=unique, halt_reason=reason,
                             term=V("expression"), term_str=V("expression")),
               experiments=experiments(join), projection=V("fit"),
               inline=IfThenElse(And(unique, MARKED), render(join, ACTUAL), V("expression")),
               question=IfThenElse(Gt(count, L(1)), question(menu), L(None))))
