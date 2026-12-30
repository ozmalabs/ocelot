"""Offline authoring for the graph's example-driven function library."""
from __future__ import annotations

from pathlib import Path

from scripts import practice_collections as collections
from scripts import practice_function_checks as testing
from scripts import practice_function_groups as groups
from scripts.practice_seed_lib import at, bind, choose, concat, get, record, seed_text
from scripts.track_i_seed_lib import (
    A, And, Append, Argmin, Count, Covers, Eq, Exists, FilterList, Gt, IfThenElse, In, L, Let, MapList, MapSet,
    IndexedMap, Gte, Lt, Lte, Max, Min, Minus, Mod, N, Not, Or, Plus, SetT, Slice, Sort, StringConcat, T, Times,
    Sum, ToJsonString, Union, V, Vec, ZipWith, productions,
)

SEED = "function_practice"
OUT = Path(__file__).resolve().parents[1] / "seeds" / f"{SEED}.json"
ARITHMETIC = (Plus, Minus, Times, Min, Max)
OPS = tuple(f.__name__ for f in ARITHMETIC)
STUDIES = N("agent", "practises_function")
MATCH = [["agent", "practises_function", "study"], ["study", "function_trial", "trial"]]
ACTIVE = A("study", "current")
PREDICATE = Eq(A("trial", "predicate"), L(True))
THRESHOLD = Eq(A("trial", "threshold"), L(True))
RECALL = Eq(A("trial", "recall"), L(True))


def present(term):
    return Not(Eq(term, L(None)))


def distinct(rows):
    return Count(MapSet(rows, "row", get(V("row"), "inputs")))


def descendants(root):
    return {"type": "ReachableFrom", "node": root}


def body_identity(root):
    # Changing a child value or reattaching a subexpression changes
    # the program even if the reference to the root stays the same.
    terms = Union(SetT(root), descendants(root))
    return IfThenElse(present(root), MapSet(terms, "part", Vec(
        V("part"), A("part", "name"), A("part", "value"),
        *(N("part", "child." + field) for field in ("a", "b", "items", "arg", "cond", "then", "other")))), L(None))


def seal(var):
    # A restored or amended node has to justify its current expression,
    # labels, spelling and admission status together.
    # Keep native identities. JSON coerces node references to null.
    return Vec(body_identity(A(var, "read_root")), *(A(var, key) for key in (
        "name", "parameters", "examples", "status", "search", "used", "definition", "source",
        "dependencies", "read_root", "expanded", "verification", "validation", "reusable",
        "site", "baseline", "file_status", "replacement", "question", "probes", "choices", "predicate",
        "comparison", "location", "location_proof", "threshold", "cuts", "anchor")))


def bound(study, trial):
    return And(In(V(trial), N(study, "function_trial")),
               Eq(A(trial, "study"), V(study)),
               Eq(A(trial, "owner"), V("agent")),
               Eq(A(study, "name"), A(trial, "name")),
               Eq(A(study, "parameters"), A(trial, "parameters")),
               Eq(A(study, "probes"), A(trial, "probes")),
               Eq(A(study, "choices"), A(trial, "choices")),
               Eq(A(study, "predicate"), A(trial, "predicate")),
               Eq(A(study, "threshold"), A(trial, "threshold")),
               Eq(A(study, "comparison"), A(trial, "comparison")),
               Eq(A(trial, "location_proof"), location_proof(trial)),
               Eq(A(trial, "seal"), seal(trial)))


def live(trial, *, check_shadowing=True):
    # A changed or withdrawn prerequisite retires dependent operators too.
    use = Not(In(A(trial, "name"), A("study", "parameters")))
    return Let("origin", A(trial, "study"),
               And(In(V("origin"), STUDIES), Eq(A("origin", "owner"), V("agent")),
                   Eq(A("origin", "current"), V(trial)), Eq(A(trial, "reusable"), L(True)),
                   use if check_shadowing else L(True),
                   bound("origin", trial)))


def registrations():
    # Pool membership is local to this agent. Reject names shadowed by
    # the new signature. Stable order makes search independent of set order.
    admitted = Let("prior", A("other", "current"),
                   And(present(V("prior")), Eq(A("prior", "study"), V("other")), live("prior"),
                       Not(Exists(A("prior", "dependencies"), "dep", Not(live("dep"))))))
    eligible = FilterList(STUDIES, "other",
        And(Not(Eq(V("other"), V("study"))), Eq(A("other", "owner"), V("agent")),
            admitted))
    return Sort(MapList(eligible, "other", A("other", "current")))


def available_inputs():
    # For an explicitly addressed condition we can introduce a local
    # on compiler evidence alone. Every read at that byte span must
    # agree, including the read on the back edge of a while loop.
    addressed = And(PREDICATE, Not(THRESHOLD), Not(present(A("trial", "comparison"))),
                    present(get(A("trial", "site"), "column")))
    inputs = get(A("trial", "site"), "inputs")
    names = MapList(inputs, "item", get(V("item"), "name"))
    reads = get(V("item"), "reads")
    fast = In(V("op"), Vec(L("LOAD_FAST"), L("LOAD_FAST_BORROW")))
    local = And(Gt(Count(reads), L(0)), Not(Exists(reads, "op", Not(fast))))
    available = And(Not(In(L("LOAD_FAST_CHECK"), reads)),
                    Or(Eq(get(V("item"), "lexical"), L(True)), local))
    return choose((collections.MARKED, collections.available()),
                  (addressed, And(Eq(names, A("trial", "parameters")),
                                  Not(Exists(inputs, "item", Not(available))))), default=L(True))


def current():
    return And(bound("study", "previous"), Eq(A("study", "collection"), A("previous", "collection")),
               Eq(A("previous", "collection_stamp"), collections.stamp("previous")))


def name_in_use():
    return Exists(STUDIES, "peer", And(
        Not(Eq(V("peer"), V("study"))), present(A("peer", "current")),
        Eq(A("peer", "name"), A("study", "name"))))


def recall_allowed():
    # A draft can be inspected after one lesson. Reuse without new
    # labels needs a later matching confirmation on fresh inputs.
    return And(Eq(A("previous", "status"), L("confirmed")),
               passed(A("previous", "verification")), passed(A("previous", "validation")),
               Not(present(A("previous", "question"))),
               Eq(A("previous", "source"), A("previous", "read_source")),
               Or(Not(collections.ACTIVE), present(A("previous", "projection"))),
               Not(Exists(A("previous", "dependencies"), "dep", Not(live("dep", check_shadowing=False)))))


def collect():
    previous = V("previous")
    # An example with a previously seen input can contradict, but
    # repeating the same pair must never qualify as a fresh check.
    conflict = Gt(Count(MapSet(V("all"), "row", V("row"))), V("distinct"))
    answering = present(A("trial", "reply_to"))
    moved = And(Or(PREDICATE, collections.ACTIVE), Not(Eq(A("previous", "site"), A("trial", "site"))))
    expired = And(answering, Or(Not(Eq(previous, A("trial", "reply_to"))), moved))
    absent = And(answering, Not(present(A("previous", "question"))))
    label = record(inputs=get(A("previous", "question"), "inputs"), output=A("trial", "answer"))
    locating = present(A("trial", "comparison"))
    location = get(A("trial", "location"), "status")
    invalid = choose(
        (expired, L("stale_question")),
        (absent, L("no_question")),
        (name_in_use(), L("name_in_use")),
        (And(present(previous), Not(current())), L("stale_trial")),
        (And(RECALL, Or(THRESHOLD, present(A("study", "comparison")))), L("need_fresh_observations")),
        (Not(location_valid()), L("stale_observation")),
        (And(locating, Not(present(previous)), Not(Eq(A("trial", "new"), get(A("trial", "comparison"), "desired")))),
         L("stale_observation")),
        (And(locating, present(previous), moved), L("stale_condition")),
        (And(locating, Not(Eq(location, L("matched")))), location),
        (Not(available_inputs()), L("unavailable_input")),
        (And(collections.ACTIVE, Gt(Count(V("all")), L(32))), L("too_many_examples")),
        (conflict, L("contradictory_examples")),
        (Not(Gt(V("distinct"), L(1))), L("need_distinct_examples")),
        (And(THRESHOLD, Lt(Count(MapSet(V("all"), "row", get(V("row"), "output"))), L(2))),
         L("need_both_outputs")),
        (RECALL, IfThenElse(And(recall_allowed(), Not(answering), Eq(Count(V("new")), L(0))),
                            L("ready"), L("need_confirmation"))),
        (And(present(previous), Not(Gt(V("distinct"), distinct(A("previous", "examples"))))),
         L("need_new_input")),
        default=L("ready"))
    return bind(
        ("previous", ACTIVE),
        ("new", IfThenElse(answering, IfThenElse(Or(expired, absent), Vec(), Vec(label)), A("trial", "new"))),
        ("all", IfThenElse(present(previous), concat(A("previous", "examples"), V("new")), V("new"))),
        ("distinct", distinct(V("all"))),
        record(examples=V("all"), status=invalid))


def input_at(arguments, i):
    return {"type": "DictGet", "dict": get(V("row"), "inputs"), "key": at(arguments, i)}


def truth_value(value):
    return Let("json", ToJsonString(value), Or(Eq(V("json"), L("true")), Eq(V("json"), L("false"))))


def valid_operand(node):
    value = {"type": "EvalSubgraph", "node": node}
    predicate = In({"type": "TypeOf", "node": node},
                   Vec(*(L("Term." + op) for op in ("Eq", "Gt", "Lt", "Gte", "Lte", "And", "Or", "Not"))))
    return IfThenElse(predicate, truth_value(value), valid_integer(value))


def verify_source(root, examples=None, *, bounded_result=False):
    # Check the emitted Python as read back into the graph. Inputs are
    # signed 31-bit magnitudes. Require each interior operand to fit that
    # same range before trusting the result of a binary integer operation.
    # An out-of-range product can otherwise wrap into an apparent match.
    if examples is None:
        examples = A("trial", "examples")
    invalid = Not(valid_operand(V("__part")))
    env = record(**{f"__arg{i}": input_at(A("trial", "parameters"), i) for i in range(3)})
    valid = {"type": "Verify", "env": env, "expected": L(False),
             "term": Exists(V("__parts"), "__part", invalid)}
    # Verify's numeric equality accepts true for 1 and false for 0.
    # The scalar JSON forms preserve the result type as well as the value.
    check = {"type": "Verify", "env": env, "expected": ToJsonString(get(V("row"), "output")),
             "term": ToJsonString({"type": "EvalSubgraph", "node": V("__body")})}
    outcomes = IndexedMap(examples, "row", "i", Let("safe", valid,
        IfThenElse(And(V("safe"), check), L(None), record(index=V("i"), unsafe=Not(V("safe"))))))
    failed = FilterList(outcomes, "failure", present(V("failure")))
    unsafe = FilterList(V("failed"), "failure", get(V("failure"), "unsafe"))
    parts = descendants(V("__body"))
    if bounded_result:
        parts = Union(parts, SetT(V("__body")))
    return Let("__body", root, IfThenElse(present(V("__body")), bind(
        ("__parts", parts),
        ("failed", failed),
        record(count=Count(examples),
               failed=MapList(V("failed"), "case", get(V("case"), "index")),
               outside_range=MapList(unsafe, "case", get(V("case"), "index")))), L(None)))


def verify_trial(root):
    return IfThenElse(collections.ACTIVE, collections.verify(root), verify_source(root))


def passed(checks):
    return And(present(checks), Eq(Count(get(checks, "failed")), L(0)))


def order_signature(point):
    # The rank of each operand in the combined list determines every
    # comparison, including ties and comparisons against a literal.
    read = {"type": "DictGet", "dict": point, "key": V("p")}
    values = concat(MapList(A("trial", "parameters"), "p", read), A("trial", "choices"))
    rank = Count(FilterList(V("values"), "y", Lt(V("y"), V("x"))))
    return Let("values", values, MapList(V("values"), "x", rank))


def observed_coverage(observed, desired):
    # Include the old expression's actual literal operands. A negative
    # literal has a Neg root. Its unsigned child is not a second bound.
    item = at(A("trial", "readings"), get(V("first"), "index"))
    root = get(item, "site_root")
    terms = Union(SetT(root), descendants(root))
    operands = {"type": "Fold", "source": terms, "var_name": "op", "acc_name": "bound", "init": SetT(),
                "body": Union(V("bound"), Union(N("op", "child.a"), N("op", "child.b")))}
    literal = In({"type": "TypeOf", "node": V("arg")}, Vec(L("Term.Lit"), L("Term.Neg")))
    known = In({"type": "EvalSubgraph", "node": V("arg")}, A("trial", "choices"))
    outside = Exists(operands, "arg", And(literal, Not(known)))
    seen = MapSet(observed, "row", get(V("row"), "inputs"))
    paired = FilterList(desired, "row", In(get(V("row"), "inputs"), V("seen")))
    supplied = MapSet(paired, "row", order_signature(get(V("row"), "inputs")))
    full = MapSet(probe_grid(), "point", order_signature(V("point")))
    missing = Exists(V("full"), "order", Not(In(V("order"), V("supplied"))))
    return bind(("seen", seen), ("supplied", supplied), ("full", full), ("outside", outside),
                record(covered=Count(V("supplied")), required=Count(V("full")), extra_literal=V("outside"),
                       complete=And(Gt(Count(V("full")), L(0)), Not(V("outside")), Not(missing))))


def condition_location():
    # A reversal has no preserved example. Require complete coverage
    # before accepting one instead of weakening the evidence threshold.
    # The observations identify the old behaviour. Only the desired rows
    # are allowed to train its replacement.
    observed = get(A("trial", "comparison"), "observed")
    desired = get(A("trial", "comparison"), "desired")
    inputs = MapSet(A("trial", "parameters"), "p", V("p"))
    same = Eq(get(V("seen"), "inputs"), get(V("wanted"), "inputs"))
    equal = Eq(get(V("seen"), "output"), get(V("wanted"), "output"))

    def evidence(condition):
        return Exists(observed, "seen", Exists(desired, "wanted", And(same, condition)))

    def conflict(rows):
        return Gt(Count(MapSet(rows, "row", V("row"))), distinct(rows))

    root = get(V("part"), "site_root")
    site = get(V("part"), "site")
    check = record(index=V("i"), line=get(site, "line"), column=get(site, "column"),
                   observed=passed(verify_source(root, observed)),
                   intended=passed(verify_source(root, desired)), protected=get(V("part"), "protected"))
    tests = IndexedMap(A("trial", "readings"), "part", "i",
                       IfThenElse(Eq(get(V("part"), "names"), inputs), check, L(None)))
    matched = FilterList(V("results"), "m", get(V("m"), "observed"))
    existing = FilterList(V("results"), "m", get(V("m"), "intended"))

    def sites(items):
        return MapList(items, "m", record(line=get(V("m"), "line"), column=get(V("m"), "column")))

    unique = Eq(Count(V("matched")), L(1))
    coverage = IfThenElse(And(unique, Not(V("agreement"))), observed_coverage(observed, desired), L(None))
    result = choose(
        (conflict(observed), L("contradictory_observations")),
        (conflict(desired), L("contradictory_examples")),
        (Not(evidence(Not(equal))), L("need_failure")),
        (Eq(Count(V("matched")), L(0)), L("no_matching_condition")),
        (Not(unique), L("ambiguous_condition")),
        (Gt(Count(V("existing")), L(0)), L("possible_current_result")),
        (get(V("first"), "protected"), L("protected_condition")),
        (Not(Or(V("agreement"), Eq(get(V("coverage"), "complete"), L(True)))), L("need_agreement")),
        default=L("matched"))
    return bind(("results", FilterList(tests, "test", present(V("test")))),
                ("matched", matched), ("existing", existing),
                ("first", at(V("matched"), 0)), ("agreement", evidence(equal)),
                ("coverage", coverage), ("decision", result),
                record(status=V("decision"), candidates=sites(V("results")), matches=sites(V("matched")),
                       existing=sites(V("existing")), coverage=V("coverage"),
                       index=IfThenElse(Eq(V("decision"), L("matched")), get(V("first"), "index"), L(None))))


def location_proof(trial="trial"):
    # Recheck the input trees too. Swapping a child after the location
    # rule must invalidate the selection before a draft is released.
    roots = MapList(A(trial, "readings"), "r", body_identity(get(V("r"), "site_root")))
    scan = Vec(roots, *(A(trial, key) for key in (
        "comparison", "parameters", "choices", "predicate", "readings", "location", "site", "site_root",
        "site_term", "new")))
    explicit = Vec(A(trial, "site"), A(trial, "parameters"), A(trial, "predicate"), A(trial, "threshold"),
                   A(trial, "site_term"), body_identity(A(trial, "site_root")))
    return IfThenElse(present(A(trial, "comparison")), scan,
                      IfThenElse(present(A(trial, "site")), explicit, L(None)))


def location_valid():
    measured = present(get(A("trial", "site"), "measurement"))
    return And(Eq(A("trial", "comparison"), A("study", "comparison")),
               Eq(A("trial", "collection"), A("study", "collection")),
               Eq(A("trial", "threshold"), A("study", "threshold")),
               Or(Not(THRESHOLD), And(PREDICATE, Eq(Count(A("trial", "parameters")), L(1)))),
               Or(Not(present(A("trial", "site"))), Eq(THRESHOLD, measured)),
               Eq(A("trial", "location_proof"), location_proof()),
               IfThenElse(present(A("trial", "comparison")),
                          And(PREDICATE, Eq(A("trial", "parameters"), A("study", "parameters"))),
                          Not(present(A("trial", "location")))))


def operator():
    # A derived operator accepts primitive trees. The read-back holds
    # that tree even when the emitted source itself called other helpers.
    params = MapList(A("prior", "parameters"), "p", record(name=V("p"), pool=L("general")))
    tree = {"type": "FromJsonString", "text": A("prior", "expanded")}
    return ToJsonString(record(name=A("prior", "name"), params=params, extra_cost=L(0), template=tree))


# Each projection names one complete call. Keeping source identifiers
# separate from call syntax makes the two namespaces disjoint.
COLUMN_LIMIT = 64
CALL_LIMIT = 1000
PAIR_LIMIT = 3500
BUDGET = 8000


def arguments(formals):
    # Enumerate positional applications of each prior function to the
    # new arguments. Order and repetitions matter for noncommutative code.
    extensions = MapList(A("trial", "parameters"), "arg", Append(V("args"), V("arg")))
    step = {"type": "Fold", "source": V("prefixes"), "init": Vec(),
            "acc_name": "extended", "var_name": "args",
            "body": concat(V("extended"), extensions)}
    return {"type": "Fold", "source": formals, "init": Vec(Vec()),
            "acc_name": "prefixes", "var_name": "formal", "body": step}


def arithmetic():
    left, right = at(V("args"), 0), at(V("args"), 1)
    symbols = {"Plus": " + ", "Minus": " - ", "Times": " * "}
    cols = []
    for op in OPS:
        if op in symbols:
            expr = StringConcat(L("("), left, L(symbols[op]), right, L(")"))
        else:
            expr = StringConcat(L(op.lower() + "("), left, L(", "), right, L(")"))
        cols.append(record(name=expr, args=V("args"), op=L(op)))
    # One ordering suffices for commutative operators. min(x,x) and
    # max(x,x) add no information, and every x-x gives the same zero.
    same = Eq(left, right)
    op = get(V("item"), "op")
    keep = IfThenElse(Eq(op, L("Minus")),
        Or(Not(same), Eq(left, at(A("trial", "parameters"), 0))),
        And(Eq(V("args"), Sort(V("args"))),
            Or(Not(same), Eq(op, L("Plus")), Eq(op, L("Times")))))
    unique = FilterList(Vec(*cols), "item", keep)
    return {"type": "Fold", "source": arguments(Vec(L(0), L(1))), "init": Vec(),
            "acc_name": "parts", "var_name": "args", "body": concat(V("parts"), unique)}


def columns():
    tuples = arguments(A("prior", "parameters"))
    call = StringConcat(A("prior", "name"), L("("), join(V("args"), ", "), L(")"))
    descriptors = MapList(tuples, "args", record(name=call, args=V("args"),
        helper=A("prior", "name"), root=A("prior", "read_root")))
    return {"type": "Fold", "source": A("trial", "pool"), "init": arithmetic(),
            "acc_name": "calls", "var_name": "prior",
            "body": Slice(concat(V("calls"), descriptors), L(0), L(COLUMN_LIMIT))}


def evaluated_columns():
    # Materialise each vector exactly once. It remains local to this rule.
    op = get(V("column"), "op")
    apply = {"type": "EvalSubgraph", "node": get(V("column"), "root")}
    primitive = choose(*((Eq(op, L(f.__name__)), f(V("__arg0"), V("__arg1")))
                         for f in ARITHMETIC), default=apply)
    value = bind(("args", get(V("column"), "args")),
                 *((f"__arg{i}", input_at(V("args"), i)) for i in range(3)), primitive)
    values = MapList(A("trial", "examples"), "row", value)
    return MapList(columns(), "column", record(name=get(V("column"), "name"),
        helper=get(V("column"), "helper"), values=values))


def threshold_cuts():
    # With both outcomes present, every consistent monotone comparison
    # switches between two opposing observations. Test the extreme cuts
    # and bisect the interval. A possible equality (or exclusion) must
    # use the only positive (or negative), also one of these endpoints.
    def values(output):
        rows = FilterList(A("trial", "examples"), "row", Eq(get(V("row"), "output"), L(output)))
        return Sort(MapList(rows, "row", input_at(A("trial", "parameters"), 0)))

    def last(name):
        return at(V(name), Minus(Count(V(name)), L(1)))

    middle = {"type": "FloorDiv", "a": Plus(V("left"), V("right")), "b": L(2)}
    return bind(
        ("yes", values(True)), ("no", values(False)),
        ("rising", Lt(last("no"), at(V("yes"), 0))),
        ("left", IfThenElse(V("rising"), last("no"), last("yes"))),
        ("right", IfThenElse(V("rising"), at(V("yes"), 0), at(V("no"), 0))),
        Sort(MapList(SetT(V("left"), V("right"), middle), "v", V("v"))))


def literals():
    return IfThenElse(THRESHOLD, A("trial", "cuts"), A("trial", "choices"))


def previous_boundary():
    # The typed old comparison has one literal on the right, possibly
    # negated. Inequality wraps equality. No part of the file is run.
    def child(node, field):
        return at(MapList(N(node, "child." + field), "part", V("part")), 0)
    unequal = Eq({"type": "TypeOf", "node": V("root")}, L("Term.Not"))
    return bind(("root", A("trial", "site_root")),
                ("op", IfThenElse(unequal, child("root", "arg"), V("root"))),
                {"type": "EvalSubgraph", "node": child("op", "b")})


def representatives():
    # Within this language only order and equality matter. Keep every
    # boundary and up to arity distinct values per intervening interval,
    # including both tails. This covers strict orders and ties among
    # arguments without sampling literal magnitudes as a continuous range.
    offsets = IndexedMap(A("trial", "parameters"), "p", "i", Plus(V("i"), L(1)))
    below = MapList(V("offsets"), "d", Minus(V("first"), V("d")))
    above = collect_all(V("literals"), "bound", MapList(V("offsets"), "d", Plus(V("bound"), V("d"))))
    # With no literal boundaries, the actual input values can represent
    # every ordering if there are enough distinct values. Ask about those
    # before introducing unfamiliar magnitudes in a predicate question.
    witnessed = MapList(A("trial", "examples"), "row",
                        MapList(A("trial", "parameters"), "p",
                                {"type": "DictGet", "dict": get(V("row"), "inputs"), "key": V("p")}))
    seen = {"type": "Fold", "source": witnessed, "init": SetT(), "acc_name": "seen", "var_name": "row",
            "body": Union(V("seen"), MapSet(V("row"), "x", V("x")))}
    ordered = Sort(MapList(V("seen"), "v", V("v")))
    arity = Count(A("trial", "parameters"))
    enough = And(PREDICATE, Eq(Count(V("literals")), L(0)), Lte(arity, Count(V("seen"))))
    anchor = A("trial", "anchor")
    nearby = IfThenElse(present(anchor), Vec(*(Plus(anchor, L(i)) for i in range(-2, 3))), Vec())
    return bind(
        ("literals", Sort(literals())), ("offsets", offsets),
        ("seen", IfThenElse(PREDICATE, seen, SetT())),
        ("first", IfThenElse(Gt(Count(V("literals")), L(0)), at(V("literals"), 0), L(0))),
        ("samples", concat(nearby, concat(V("literals"), concat(below, above)))),
        IfThenElse(enough, Slice(ordered, L(0), arity),
                   Sort(MapList(FilterList(MapSet(V("samples"), "x", V("x")), "v", valid_integer(V("v"))),
                                "v", V("v")))))


def order_links():
    # Consecutive representatives in one open interval are interchangeable
    # up to rank. A value other than its first representative requires its
    # predecessor in the same point. Literal boundaries reset the chain.
    previous = at(V("available"), Minus(V("i"), L(1)))
    interior = And(Gt(V("i"), L(0)), Not(In(V("x"), literals())), Not(In(previous, literals())))
    links = IndexedMap(V("available"), "x", "i", IfThenElse(interior, Vec(previous, V("x")), L(None)))
    return FilterList(links, "pair", present(V("pair")))


def order_extensions():
    # Keep the lexicographically first witness for each weak order.
    # A later argument can still fill a gap, so test at the last step.
    seen = MapSet(A("trial", "parameters"), "p",
                  {"type": "DictGet", "dict": V("point"), "key": V("p")})
    gap = And(In(at(V("pair"), 1), V("used")), Not(In(at(V("pair"), 0), V("used"))))
    valid = Let("used", Union(V("seen"), SetT(V("value"))), Not(Exists(V("links"), "pair", gap)))
    return Let("seen", seen, FilterList(V("available"), "value", valid))


def probe_grid():
    # No compression for arithmetic. Actual magnitudes matter there.
    cell = {"type": "MkDict", "items": [V("parameter"), V("value")]}
    extended = {"type": "DictMerge", "a": V("point"), "b": cell}
    last = at(A("trial", "parameters"), Minus(Count(A("trial", "parameters")), L(1)))
    restrict = And(Gt(Count(V("links")), L(0)), Eq(V("parameter"), last))
    values = IfThenElse(restrict, order_extensions(), V("available"))
    choices = MapList(values, "value", extended)
    step = {"type": "Fold", "source": V("grid"), "init": Vec(), "acc_name": "next",
            "var_name": "point", "body": concat(V("next"), choices)}
    default = Vec(*(L(i) for i in (0, -1, 1, -2, 2, -4, 4)))
    grid = {"type": "Fold", "source": A("trial", "parameters"), "init": Vec(record()),
            "acc_name": "grid", "var_name": "parameter", "body": step}
    ordered = present(A("trial", "choices"))
    return bind(("available", IfThenElse(ordered, representatives(), default)),
                ("links", IfThenElse(And(ordered, Not(THRESHOLD)), order_links(), Vec())), grid)


def valid_integer(value):
    return Let("__value", value, And(present(V("__value")),
               Not(Gt(V("__value"), L(2**31 - 1))), Not(Gt(L(1 - 2**31), V("__value")))))


def probe_outcome(root):
    # Evaluate the checked draft on fresh inputs. Never count a wrapped
    # intermediate as an alternative answer to the question.
    def argument(i):
        return {"type": "DictGet", "dict": V("point"), "key": at(A("trial", "parameters"), i)}

    bad = Exists(V("parts"), "part", Not(valid_operand(V("part"))))
    valid = IfThenElse(PREDICATE, truth_value(V("value")), valid_integer(V("value")))
    return bind(
        *((f"__arg{i}", argument(i)) for i in range(3)),
        IfThenElse(bad, L(None), Let("value", {"type": "EvalSubgraph", "node": root},
            IfThenElse(valid, record(inputs=V("point"), draft=V("value")), L(None)))))


def trial_probes():
    outcome = probe_outcome(A("trial", "read_root"))
    allowed = IfThenElse(present(A("trial", "probes")), A("trial", "probes"), probe_grid())
    fresh = FilterList(allowed, "point", Not(In(V("point"), V("labelled"))))
    return Let("parts", descendants(A("trial", "read_root")),
               FilterList(MapList(fresh, "point", outcome), "item", present(V("item"))))


def binary_vectors(lefts, rights, *, screened=False):
    # A second application must also consider the other subtraction
    # order. Materialise its full vector only when it fits every label.
    def pair(operator, reverse=False):
        x, y = V("left"), V("right")
        if reverse:
            x, y = y, x
        expr = operator(V("x"), V("y"))
        output = ZipWith(x, y, "x", "y", expr)
        if not screened:
            return output
        prefix = ZipWith(Slice(x, L(0), Count(V("labels"))), y, "x", "y", expr)
        return IfThenElse(Eq(prefix, V("labels")), output, L(None))

    items = [pair(f) for f in ARITHMETIC]
    if screened:
        items.append(pair(Minus, True))
    inner = {"type": "Fold", "source": rights, "var_name": "right",
             "init": V("all"), "acc_name": "so_far", "body": Union(V("so_far"), SetT(*items))}
    return {"type": "Fold", "source": lefts, "var_name": "left",
            "init": SetT(), "acc_name": "all", "body": inner}


def safe_vectors(vectors):
    return FilterList(vectors, "values", And(present(V("values")),
                      Not(Exists(V("values"), "v", Not(valid_integer(V("v")))))))


def further_behaviours():
    # With up to six leaves this adds at most 180 inner expressions
    # and 6,480 outer applications. No unchecked intermediate is an operand.
    return bind(
        ("base", concat(V("args"), V("literals"))),
        ("first", safe_vectors(binary_vectors(V("base"), V("base")))),
        ("larger", binary_vectors(V("first"), V("base"), screened=True)),
        Union(V("simple"), MapSet(safe_vectors(V("larger")), "values",
                                   Slice(V("values"), Count(V("labels")), L(None)))))


def competing_behaviours():
    # At most nine operand vectors and 405 binary combinations. Compare
    # vectors directly to avoid giving equivalent expressions extra votes.
    args = MapList(A("trial", "parameters"), "parameter",
                   MapList(V("points"), "point",
                           {"type": "DictGet", "dict": V("point"), "key": V("parameter")}))
    negatives = MapList(V("args"), "values", MapList(V("values"), "x", Minus(L(0), V("x"))))
    literals = MapList(Vec(L(-1), L(0), L(1)), "n", MapList(V("points"), "point", V("n")))
    expressions = Union(MapSet(V("leaves"), "x", V("x")), binary_vectors(V("leaves"), V("leaves")))
    correct = Eq(Slice(V("values"), L(0), Count(V("labels"))), V("labels"))
    consistent = FilterList(expressions, "values", correct)
    fresh = MapSet(consistent, "values", Slice(V("values"), Count(V("labels")), L(None)))
    direct = Union(MapSet(safe_vectors(fresh), "v", V("v")),
                   SetT(MapList(V("probes"), "probe", get(V("probe"), "draft"))))
    return bind(
        ("points", concat(V("labelled"), MapList(V("probes"), "probe", get(V("probe"), "inputs")))),
        ("labels", MapList(A("trial", "examples"), "row", get(V("row"), "output"))),
        ("args", args), ("literals", literals), ("leaves", concat(concat(V("args"), negatives), V("literals"))),
        ("simple", direct),
        IfThenElse(And(Eq(Count(V("simple")), L(1)), Gt(Count(V("probes")), L(0))),
                   further_behaviours(), V("simple")))


def question_menu(*, collection=False):
    # Minimise the sum of squared bucket sizes, or equivalently maximise
    # the number of disagreeing pairs. Keep only the selected question.
    votes = MapList(V("behaviours"), "values", at(V("values"), V("i")))
    distinct_values = Sort(MapList(MapSet(V("votes"), "v", V("v")), "v", V("v")))
    bucket = Count(FilterList(V("votes"), "v", Eq(V("v"), V("answer"))))
    counts = MapList(distinct_values, "answer", Vec(V("answer"), bucket))
    cost = Sum(V("counts"), "pair", Times(at(V("pair"), 1), at(V("pair"), 1)))
    choice = bind(
        ("votes", votes), ("counts", counts),
        record(inputs=get(V("probe"), "inputs"), draft=get(V("probe"), "draft"),
               answers=V("counts"), behaviours=Count(V("behaviours")),
               probes=Count(V("probes")), agreeing_pairs=cost, **({"collection": L(True)} if collection else {})))
    return IndexedMap(V("probes"), "probe", "i", choice)


def informative_question():
    menu = question_menu()
    # A representative near a huge gap can cast the same number of
    # votes as a midpoint. Split the interval before breaking such ties.
    value = {"type": "DictGet", "dict": get(V("choice"), "inputs"),
             "key": at(A("trial", "parameters"), 0)}
    anchor = A("trial", "anchor")
    distance = Max(Minus(value, anchor), Minus(anchor, value))
    differs = And(THRESHOLD, Gt(Count(get(V("choice"), "answers")), L(1)))
    near = And(differs, present(anchor), Lte(distance, L(2)))
    midpoint = And(differs, Eq(Count(A("trial", "cuts")), L(3)), Eq(value, at(A("trial", "cuts"), 1)))
    score = choose((near, Minus(distance, L(4))), (midpoint, L(-1)),
                   default=get(V("choice"), "agreeing_pairs"))
    return bind(
        ("labelled", MapList(A("trial", "examples"), "row", get(V("row"), "inputs"))),
        ("probes", trial_probes()),
        ("behaviours", IfThenElse(present(A("trial", "choices")),
                                  get(A("trial", "selection"), "behaviours"), competing_behaviours())),
        IfThenElse(Gt(Count(V("behaviours")), L(1)),
                   Argmin(menu, "choice", score), L(None)))


# An instructor can constrain a function to selecting an input or a
# literal. Represent observations by their positions, including ties.
def collect_all(source, name, items):
    return {"type": "Fold", "source": source, "var_name": name, "init": Vec(),
            "acc_name": "collected", "body": concat(V("collected"), items)}


def positions(source, item, test):
    indices = IndexedMap(source, item, "i", IfThenElse(test, V("i"), L(None)))
    return MapSet(FilterList(indices, "index", present(V("index"))), "index", V("index"))


def selection_values():
    names = A("trial", "parameters")
    params = MapList(names, "key", record(name=V("key"), term=record(type=L("Var"), name=V("key"))))
    constants = MapList(literals(), "n",
        record(name=ToJsonString(V("n")), term=record(type=L("Lit"), value=V("n"))))
    cell = IfThenElse(Eq(get(V("term"), "type"), L("Lit")), get(V("term"), "value"),
                      {"type": "DictGet", "dict": V("point"), "key": get(V("term"), "name")})
    return IndexedMap(concat(params, constants), "value", "index", bind(
        ("term", get(V("value"), "term")),
        ("vector", MapList(V("points"), "point", cell)),
        record(index=V("index"), name=get(V("value"), "name"), term=V("term"), vector=V("vector"),
               fits=positions(V("labels"), "label", Eq(V("label"), at(V("vector"), V("i")))))))


def selection_guards(*, arity=None, predicate=PREDICATE, spell=None):
    a, b = V("a"), V("b")

    def expression(symbol):
        if spell is not None:
            return spell(a, symbol, b)
        return StringConcat(get(a, "name"), L(symbol), get(b, "name"))

    ops = ((Eq, " == "), (Gt, " > "), (Lt, " < "), (Gte, " >= "), (Lte, " <= "))
    tests = Vec(*(record(
        expression=expression(symbol),
        term=record(type=L(op.__name__), a=get(a, "term"), b=get(b, "term")),
        mask=positions(get(a, "vector"), "left", op(V("left"), at(get(b, "vector"), V("i")))))
        for op, symbol in ops))
    unequal = record(
        expression=expression(" != "),
        term=record(type=L("Not"), arg=record(type=L("Eq"), a=get(a, "term"), b=get(b, "term"))),
        mask=positions(get(a, "vector"), "left", Not(Eq(V("left"), at(get(b, "vector"), V("i"))))))
    tests = Let("simple", tests, IfThenElse(predicate, Append(V("simple"), unequal), V("simple")))
    left = Slice(V("values"), L(0), Count(A("trial", "parameters")) if arity is None else arity)
    right = Slice(V("values"), Plus(get(a, "index"), L(1)), L(None))
    comparisons = collect_all(left, "a", collect_all(right, "b", tests))
    size = IfThenElse(Eq(get(get(V("predicate"), "term"), "type"), L("Not")), L(4), L(3))
    return IndexedMap(comparisons, "predicate", "number", record(
        number=V("number"), size=IfThenElse(predicate, size, L(6)),
        **{k: get(V("predicate"), k) for k in ("term", "expression", "mask")}))


def selection_pairs():
    # Neither arm alone should explain the entire demonstration. A row
    # explained by both arms cannot constrain the guard.
    choices = FilterList(V("values"), "v", Lt(Count(get(V("v"), "fits")), Count(V("labels"))))
    yes, no = get(V("yes"), "fits"), get(V("no"), "fits")
    covers = Eq(Count(Union(yes, no)), Count(V("labels")))
    pair = record(yes=V("yes"), no=V("no"), need={"type": "Difference", "a": yes, "b": no},
                  avoid={"type": "Difference", "a": no, "b": yes})
    alternatives = Let("partial", choices, collect_all(V("partial"), "yes",
        MapList(FilterList(V("partial"), "no", covers), "no", pair)))
    # A boolean observation constrains the guard directly. It has no
    # choice of integer return values and no ties between branches.
    explicit = record(need=positions(V("labels"), "answer", V("answer")),
                      avoid=positions(V("labels"), "answer", Not(V("answer"))))
    return IfThenElse(PREDICATE, Vec(explicit), alternatives)


def selection_matches():
    # Compare whole sets of labelled positions. Either connective may
    # still be necessary on unseen inputs even when one test fits alone.
    required, avoid = get(V("pair"), "need"), get(V("pair"), "avoid")

    def intersection(a, b):
        return {"type": "Intersect", "a": a, "b": b}

    def mask(name):
        return get(V(name), "mask")

    def excludes(a, b):
        return Eq(Count(intersection(a, b)), L(0))

    def pairs(either):
        # Intersection requires each guard to include every positive.
        # Union requires each guard to exclude every negative. The
        # partner then has to settle just the outstanding observations.
        if either:
            eligible = excludes(avoid, mask("guard"))
            remaining = {"type": "Difference", "a": required, "b": mask("one")}
            finishes = Covers(V("outstanding"), mask("two"))
        else:
            eligible = Covers(required, mask("guard"))
            remaining = intersection(avoid, mask("one"))
            finishes = excludes(V("outstanding"), mask("two"))
        partners = FilterList(V("eligible"), "two", And(
            Lt(get(V("one"), "number"), get(V("two"), "number")), finishes))
        size = Plus(L(1), Plus(get(V("one"), "size"), get(V("two"), "size")))
        joined = record(
            size=IfThenElse(PREDICATE, size, L(10)),
            expression=StringConcat(get(V("one"), "expression"), L(" or " if either else " and "),
                                    get(V("two"), "expression")),
            term=record(type=L("Or" if either else "And"), items=Vec(get(V("one"), "term"), get(V("two"), "term"))),
            mask=(Union if either else intersection)(mask("one"), mask("two")))
        both = collect_all(V("eligible"), "one",
                           Let("outstanding", remaining, MapList(partners, "two", joined)))
        if not either:
            single = FilterList(V("eligible"), "one", excludes(avoid, mask("one")))
            both = concat(single, both)
        return Let("eligible", FilterList(V("guards"), "guard", eligible), both)

    single = FilterList(V("guards"), "guard",
                        And(Covers(required, mask("guard")), excludes(avoid, mask("guard"))))
    candidates = IfThenElse(THRESHOLD, single, concat(pairs(False), IfThenElse(PREDICATE, pairs(True), Vec())))
    return collect_all(V("pairs"), "pair", MapList(candidates, "guard",
                       record(pair=V("pair"), guard=V("guard"))))


def selection():
    # At most six operands and 72 comparisons. Count the full space
    # for admitted pairs before pruning on observations.
    allowed = IfThenElse(present(A("trial", "probes")), A("trial", "probes"), probe_grid())
    probes = FilterList(allowed, "point", Not(In(V("point"), V("labelled"))))
    mask = get(get(V("fit"), "guard"), "mask")
    def branch(name):
        return get(get(V("fit"), "pair"), name)
    vector = ZipWith(get(branch("yes"), "vector"), get(branch("no"), "vector"),
                     "yes", "no", Vec(V("yes"), V("no")))
    output = IndexedMap(vector, "out", "j", IfThenElse(In(V("j"), mask), at(V("out"), 0), at(V("out"), 1)))
    output = IfThenElse(PREDICATE, IndexedMap(V("points"), "point", "j", In(V("j"), mask)), output)
    forecasts = MapSet(V("matches"), "fit", Slice(output, Count(V("labels")), L(None)))
    program = record(type=L("IfThenElse"), cond=get(V("guard"), "term"),
                     then=get(branch("yes"), "term"), other=get(branch("no"), "term"))
    expr = StringConcat(L("("), get(branch("yes"), "name"), L(" if "), get(V("guard"), "expression"),
                        L(" else "), get(branch("no"), "name"), L(")"))
    program = IfThenElse(PREDICATE, get(V("guard"), "term"), program)
    expr = IfThenElse(PREDICATE, get(V("guard"), "expression"), expr)
    # One singleton per guard plus one pair per earlier guard and
    # connective. Predicate search admits at most 72^2 possibilities.
    pair_count = Times(get(V("g"), "number"), IfThenElse(THRESHOLD, L(0), IfThenElse(PREDICATE, L(2), L(1))))
    old = {"type": "TypeOf", "node": A("trial", "site_root")}
    new = get(get(get(V("m"), "guard"), "term"), "type")
    keep = And(THRESHOLD, present(A("trial", "site_root")), Eq(old, StringConcat(L("Term."), new)))
    size = IfThenElse(keep, L(0), get(get(V("m"), "guard"), "size"))
    receipt = record(found=V("ok"), halt_reason=IfThenElse(V("ok"), L("selected"), L("no_selection")),
                     tested=Plus(IfThenElse(PREDICATE, L(0), Times(Count(V("values")), Count(V("values")))),
                                 Times(Count(V("pairs")), Sum(V("guards"), "g", Plus(pair_count, L(1))))),
                     pairs=Count(V("pairs")), guards=Count(V("guards")), matches=Count(V("matches")),
                     term=IfThenElse(V("ok"), ToJsonString(program), L(None)),
                     term_str=IfThenElse(V("ok"), expr, L(None)),
                     size=IfThenElse(V("ok"), get(V("guard"), "size"), L(0)), columns=Vec())
    return bind(
        ("labelled", MapList(A("trial", "examples"), "row", get(V("row"), "inputs"))),
        ("labels", MapList(A("trial", "examples"), "row", get(V("row"), "output"))),
        ("points", concat(V("labelled"), probes)),
        ("values", selection_values()), ("pairs", selection_pairs()), ("guards", selection_guards()),
        ("matches", selection_matches()), ("ok", Gt(Count(V("matches")), L(0))),
        ("fit", Argmin(V("matches"), "m", size)),
        ("guard", get(V("fit"), "guard")),
        record(search=receipt, behaviours=MapList(forecasts, "forecast", V("forecast"))))


def projected(selected):
    # Present a computed column to the native search under its expression.
    pair = {"type": "MkDict", "items": [get(V("col"), "name"), at(get(V("col"), "values"), V("i"))]}
    inputs = {"type": "Fold", "source": selected, "init": get(V("row"), "inputs"),
              "acc_name": "cells", "var_name": "col",
              "body": {"type": "DictMerge", "a": V("cells"), "b": pair}}
    return IndexedMap(A("trial", "examples"), "row", "i",
                      record(inputs=inputs, output=get(V("row"), "output")))


def compatible():
    # After testing individual calls, ask which computed operands could
    # participate in a binary expression for the requested output vector.
    # Addition/subtraction require an available complement across ALL
    # examples. Multiplication requires divisibility (and 0 * x = 0).
    # A minimum or maximum bounds the operand and agrees somewhere,
    # otherwise its other argument alone would already have solved it.
    def each(expr):
        return ZipWith(V("values"), V("targets"), "x", "y", expr)

    x, y = V("x"), V("y")
    additive = Or(*(In(each(expr), V("available"))
                    for expr in (Minus(y, x), Minus(x, y), Plus(y, x))))
    factor = IfThenElse(Eq(x, L(0)), Eq(y, L(0)), Eq(Mod(y, x), L(0)))
    product = Not(In(L(False), each(factor)))
    extrema = And(In(L(True), each(Eq(x, y))),
                  Or(Not(In(L(True), each(Gt(x, y)))), Not(In(L(True), each(Gt(y, x))))))
    keep = Let("values", get(V("candidate"), "values"), Or(additive, product, extrema))
    args = MapSet(A("trial", "parameters"), "param",
                  MapList(A("trial", "examples"), "row",
                          {"type": "DictGet", "dict": get(V("row"), "inputs"), "key": V("param")}))
    literals = MapSet(MapSet(V("targets"), "y", V("y")), "n", MapList(V("targets"), "y", V("n")))
    calls = MapSet(V("columns"), "c", get(V("c"), "values"))
    return bind(("targets", MapList(A("trial", "examples"), "row", get(V("row"), "output"))),
                ("available", Union(args, Union(calls, literals))),
                FilterList(V("columns"), "candidate", keep))


def search(pool, rows, limit, size=5, constants=(-1, 0, 1)):
    return {
        "type": "SynthEnumerate", "examples": rows,
        "ops": concat(MapList(pool, "prior", A("prior", "name")), Vec(*(L(op) for op in OPS))),
        "derived_ops": MapList(pool, "prior", operator()),
        "consts": Vec(*(L(c) for c in constants)),
        "max_size": size, "max_candidates": limit, "saturate_k": 3, "field": "",
    }


def mentions(kind, name):
    mapping = {"type": "MkDict", "items": [name, L("")]}
    altered = {"type": "RewriteTreeNodes", "tree": V("tree"), "type_filter": L(kind),
               "field": L("name"), "value_map": mapping}
    return Not(Eq(V("tree"), altered))


def mixed():
    # Check unary applications before trimming the library for binary
    # search. Keep an independent reserve for ordinary arithmetic.
    pool, rows = A("trial", "pool"), A("trial", "examples")
    refs = FilterList(V("columns"), "col", mentions("Var", get(V("col"), "name")))
    referenced = MapList(refs, "col", record(name=get(V("col"), "name"), helper=get(V("col"), "helper")))
    result = record(
        **{k: get(V("attempt"), k) for k in ("found", "halt_reason", "term", "size", "term_str")},
        columns=IfThenElse(V("success"), referenced, Vec()), projected=Count(V("columns")),
        compatible=Count(V("selected")), screened=IfThenElse(V("direct"), L(0), Count(V("columns"))),
        probe=V("spent"), reserve=V("additional"), tested=Plus(V("spent"), V("additional")))
    # The engine accepts static limits. Account for a column evaluation
    # and up to six constraint checks per computed vector.
    remaining = BUDGET - 7 * COLUMN_LIMIT
    backup = IfThenElse(Gt(V("spent"), L(BUDGET // 4)),
                        search(Vec(), rows, remaining - CALL_LIMIT - PAIR_LIMIT),
                        search(Vec(), rows, remaining - BUDGET // 4))
    direct = search(pool, projected(V("columns")), CALL_LIMIT, size=2, constants=())
    paired = search(Vec(), projected(V("selected")), PAIR_LIMIT, size=3, constants=())
    return bind(
        ("columns", evaluated_columns()),
        ("call", direct),
        ("direct", Eq(get(V("call"), "found"), L(True))),
        ("selected", IfThenElse(V("direct"), Vec(), compatible())),
        ("probe", IfThenElse(V("direct"), V("call"), paired)),
        ("spent", Plus(get(V("call"), "tested"),
                       IfThenElse(V("direct"), L(0), get(V("probe"), "tested")))),
        ("success", Eq(get(V("probe"), "found"), L(True))),
        ("attempt", IfThenElse(V("success"), V("probe"), backup)),
        ("additional", IfThenElse(V("success"), L(0), get(V("attempt"), "tested"))),
        ("tree", {"type": "FromJsonString", "text": get(V("attempt"), "term")}), result)


def solve():
    # A verified implementation is a better witness than an attempted
    # rediscovery. The reviewed code must still have all its dependencies.
    checks = A("trial", "verification")
    unchanged = And(passed(checks),
                    Not(Exists(A("old", "used"), "helper", Not(In(V("helper"), A("trial", "pool"))))))
    retained = record(found=L(True), halt_reason=L("verified"), tested=L(0),
                      projected=L(0), probe=L(0), reserve=L(0), screened=L(0),
                      compatible=L(0), columns=get(V("prior"), "columns"),
                      size=get(V("prior"), "size"), term=get(V("prior"), "term"),
                      term_str=get(V("prior"), "term_str"))
    observed = record(found=L(True), halt_reason=L("observed"), tested=L(0),
                      projected=L(0), probe=L(0), reserve=L(0), screened=L(0),
                      compatible=L(0), columns=Vec(),
                      size=Plus(L(1), Count(descendants(A("trial", "site_root")))),
                      term=A("trial", "site_term"), term_str=get(A("trial", "site"), "expression"))
    return Let("old", A("trial", "previous"), choose(
        (unchanged, Let("prior", A("old", "search"), retained)),
        (passed(A("trial", "baseline")), observed), default=mixed()))


def result(key):
    return get(A("trial", "search"), key)


def used_helpers():
    # Check structural dependence. A coincidentally matching substring
    # in the name of another function is not a reference.
    tree = {"type": "FromJsonString", "text": result("term")}
    projected_use = Exists(result("columns"), "col",
                           Eq(get(V("col"), "helper"), A("prior", "name")))
    used = Or(mentions("Call", A("prior", "name")), projected_use)
    return IfThenElse(Eq(result("halt_reason"), L("verified")),
        Let("old", A("trial", "previous"), A("old", "used")),
        Let("tree", tree, FilterList(A("trial", "pool"), "prior", used)))


def dependencies():
    inherited = MapSet(A("helper", "dependencies"), "dep", V("dep"))
    all_used = {"type": "Fold", "source": A("trial", "used"), "init": SetT(),
                "acc_name": "needed", "var_name": "helper",
                "body": Union(V("needed"), Union(SetT(V("helper")), inherited))}
    return Sort(MapList(all_used, "dep", V("dep")))


def join(items, separator):
    return {"type": "Fold", "source": items, "init": L(""), "var_name": "item",
            "acc_name": "text", "body": IfThenElse(Eq(V("text"), L("")), V("item"),
                StringConcat(V("text"), L(separator), V("item")))}


def definition():
    # The existing native display for this finite operator vocabulary
    # is also Python expression syntax. All names come from validated I/O.
    return StringConcat(L("def "), A("trial", "name"), L("("), join(A("trial", "parameters"), ", "),
                        L("):\n    return "), result("term_str"), L("\n"))


def status():
    previous = A("trial", "previous")
    same = And(Eq(result("term"), get(A("old", "search"), "term")),
               Eq(A("trial", "used"), A("old", "used")))
    return choose(
        (Not(Eq(A("trial", "input_status"), L("ready"))), A("trial", "input_status")),
        (And(collections.ACTIVE, Not(result("found")), Gt(result("matches"), L(1))), L("ambiguous")),
        (Not(Eq(result("found"), L(True))), L("unresolved")),
        (Not(passed(A("trial", "validation"))), L("unverified")),
        (Not(present(previous)), L("draft")),
        default=Let("old", previous, choose(
            (Not(present(get(A("old", "search"), "term"))), L("draft")),
            (Not(present(A("trial", "verification"))), L("draft")),
            (Gt(Count(get(A("trial", "verification"), "failed")), L(0)), L("revised")),
            (same, L("confirmed")), default=L("revised"))))


def file_status():
    # Keep the original bytes when they already satisfy the observations.
    # An edit needs a checked candidate and an exact round trip between
    # the expanded program and the inline Python expression.
    return choose(
        (And(present(A("trial", "comparison")), Not(present(A("trial", "site")))), L("withheld")),
        (Not(present(A("trial", "site"))), L(None)),
        (Not(Eq(A("trial", "input_status"), L("ready"))), L("withheld")),
        (And(Not(collections.MARKED), Not(present(A("trial", "baseline")))), L("withheld")),
        (Gt(Count(get(A("trial", "baseline"), "outside_range")), L(0)), L("outside_range")),
        (And(passed(A("trial", "baseline")), Not(Or(groups.GROUPED, testing.improved()))), L("unchanged")),
        (Not(passed(A("trial", "validation"))), L("withheld")),
        (Or(Not(Eq(A("trial", "expanded"), A("trial", "inline_term"))),
            And(Or(PREDICATE, collections.ACTIVE), Not(Eq(A("trial", "inline"), A("trial", "rendered"))))), L("render_mismatch")),
        (present(A("trial", "question")), L("needs_clarification")),
        default=L("preview"))


def rule(name, phase, following, assignments, *extra):
    return {
        "name": name, "match": MATCH,
        "where": And(Eq(A("study", "owner"), V("agent")), Eq(A("trial", "owner"), V("agent")),
                     Eq(A("trial", "phase"), L(phase)), *extra),
        "effects": [["set_attr", node, attr, T(term)] for node, attr, term in assignments]
                   + [["set_attr", "trial", "phase", following]],
    }


def recalled_selection():
    # Render the same formal program using this caller's argument
    # expressions. Its structure and all labels stay with the teacher.
    projection = A("prior", "projection")
    args = IfThenElse(collections.MARKED, collections.ACTUAL, collections.ARGS)
    inline = Let("fit", projection, collections.render(join, args))
    return Let("prior", A("trial", "previous"), record(projection=projection, inline=inline))


def recall_valid():
    # The learner might have received a counterexample while the reader
    # was translating the draft. Also require the very same expansion,
    # even when another program would agree on every supplied example.
    return Let("previous", A("trial", "previous"), And(
        Eq(V("previous"), ACTIVE), current(), Not(name_in_use()), recall_allowed(),
        passed(A("trial", "verification")),
        Eq(A("trial", "draft"), A("previous", "source")),
        Eq(A("trial", "expanded"), A("previous", "expanded"))))


def reuse_rule(ready):
    # No enumeration, registration or additional observations.
    def prior(field):
        return Let("prior", A("trial", "previous"), A("prior", field))

    program = record(found=L(True), halt_reason=L("recalled"), tested=L(0),
                     term=get(V("old"), "term"), term_str=get(V("old"), "term_str"))
    return rule("function_recall", "collected", "searched", [
        ("trial", "selection", IfThenElse(And(ready, collections.ACTIVE), recalled_selection(), L(None))),
        ("trial", "search", IfThenElse(ready, Let("old", prior("search"), program), L(None))),
        ("trial", "offered", Vec()),
        *(("trial", field, IfThenElse(ready, prior(field), Vec())) for field in ("used", "dependencies", "called")),
    ], RECALL)


def rules():
    yield {
        "name": "function_record_shape", "match": [["agent", "observes_records", "sample"]],
        "where": And(Eq(A("sample", "owner"), V("agent")), Eq(A("sample", "phase"), L("observed"))),
        "effects": [["set_attr", "sample", "shape", T(collections.record_shape())],
                    ["set_attr", "sample", "phase", "read"]],
    }
    index = get(A("trial", "location"), "index")
    selected = at(A("trial", "readings"), index)
    yield rule("function_locate", "observing", "supplied", [
        ("trial", "parameters", A("study", "parameters")),
        ("trial", "comparison", A("study", "comparison")),
        ("trial", "predicate", A("study", "predicate")),
        ("trial", "choices", A("study", "choices")),
        ("trial", "examples", get(A("trial", "comparison"), "desired")),
        ("trial", "location", condition_location()),
        *(("trial", field, IfThenElse(present(index), get(selected, field), L(None)))
          for field in ("site", "site_root", "site_term")),
        ("trial", "location_proof", location_proof()),
    ])
    yield rule("function_collect", "supplied", "collected", [
        ("trial", "study", V("study")),
        ("trial", "name", A("study", "name")),
        ("trial", "parameters", A("study", "parameters")),
        ("trial", "probes", A("study", "probes")),
        ("trial", "collection", A("study", "collection")),
        ("trial", "choices", A("study", "choices")),
        ("trial", "predicate", A("study", "predicate")),
        ("trial", "threshold", A("study", "threshold")),
        ("trial", "previous", ACTIVE),
        ("trial", "location_proof", IfThenElse(present(A("trial", "comparison")),
                                               A("trial", "location_proof"), location_proof())),
        ("trial", "specification", collect()),
        ("trial", "input_status", get(A("trial", "specification"), "status")),
        ("trial", "examples", get(A("trial", "specification"), "examples")),
        ("trial", "specification", L(None)),
        ("trial", "baseline", verify_trial(A("trial", "site_root"))),
        ("trial", "verification", Let("prior", ACTIVE, IfThenElse(
            And(present(V("prior")), Eq(A("prior", "source"), A("prior", "read_source"))),
            verify_trial(A("prior", "read_root")), L(None)))),
    ])
    ready = Eq(A("trial", "input_status"), L("ready"))
    found = Eq(result("found"), L(True))
    selecting = present(A("trial", "choices"))
    yield reuse_rule(ready)
    yield rule("function_search", "collected", "searched", [
        ("trial", "anchor", IfThenElse(And(ready, THRESHOLD, present(A("trial", "site_root"))),
                                       previous_boundary(), L(None))),
        ("trial", "cuts", IfThenElse(And(ready, THRESHOLD), threshold_cuts(), L(None))),
        ("trial", "pool", IfThenElse(And(ready, Not(selecting)), registrations(), Vec())),
        ("trial", "selection", IfThenElse(And(ready, selecting), selection(), L(None))),
        ("trial", "offered", MapList(A("trial", "pool"), "prior", A("prior", "name"))),
        ("trial", "search", IfThenElse(selecting, get(A("trial", "selection"), "search"),
                                       IfThenElse(ready, solve(), L(None)))),
        ("trial", "used", IfThenElse(found, used_helpers(), Vec())),
        ("trial", "dependencies", dependencies()),
        ("trial", "called", MapList(A("trial", "used"), "prior", A("prior", "name"))),
    ], Not(RECALL), Not(collections.ACTIVE))
    projections = collections.search(selection_guards, question_menu(collection=True), collect_all, join)
    yield rule("function_project", "collected", testing.route(groups.GROUPED), [
        ("trial", "selection", IfThenElse(ready, projections, L(None))),
        ("trial", "search", get(A("trial", "selection"), "search")),
        *(("trial", field, Vec()) for field in ("offered", "used", "called", "dependencies")),
        ("trial", "checks", IfThenElse(And(testing.REQUESTED, ready, Gt(result("matches"), L(8))),
                                       record(status=L("too_many"), runs=L(0)), L(None))),
        ("trial", "plan", IfThenElse(And(Not(groups.GROUPED), Gt(Count(testing.ITEMS), L(0))), testing.plan(), L(None))),
        ("trial", "check_evidence", IfThenElse(present(A("trial", "plan")), testing.evidence(), L(None))),
    ], Not(RECALL), collections.ACTIVE)
    yield testing.comparison_rule(rule, question_menu(collection=True), ACTIVE)
    definitions = MapList(A("trial", "dependencies"), "prior", A("prior", "definition"))
    body = {"type": "FromJsonString", "text": A("trial", "expanded")}
    reusable = And(Not(Or(PREDICATE, collections.ACTIVE)), Eq(A("trial", "status"), L("confirmed")),
                   Not(present(A("trial", "question"))),
                   Let("op", get(body, "type"), Or(*(Eq(V("op"), L(op)) for op in (*OPS, "IfThenElse")))))
    adopt = Or(ready, In(A("trial", "input_status"), Vec(L("need_distinct_examples"),
                                                          L("need_both_outputs"),
                                                          L("contradictory_examples"))))
    # The observations, candidates and probe vocabulary must still
    # belong together when the renderer supplies the draft for checking.
    evidence = IfThenElse(Or(RECALL, present(A("trial", "selection"))), Vec(*(A("trial", key) for key in (
        "recall", "previous", "used", "dependencies",
        "name", "parameters", "examples", "choices", "cuts", "anchor", "probes", "predicate", "threshold", "collection",
        "selection", "search", "site", "baseline", "inline", "render_inline", "draft", "checks", "test_requested", "group", "position"))), L(None))
    yield rule("function_write", "searched", "written", [
        ("trial", "definition", IfThenElse(found, definition(), L(""))),
        ("trial", "draft", join(concat(definitions, Vec(A("trial", "definition"))), "\n")),
        # Predicates and comprehensions are already complete expressions.
        ("trial", "inline", choose(
            (And(found, collections.ACTIVE), get(A("trial", "selection"), "inline")),
            (And(found, PREDICATE), result("term_str")), default=L(None))),
        ("trial", "render_inline", And(present(A("trial", "site")), found,
                                      Or(groups.GROUPED, Not(passed(A("trial", "baseline"))), testing.improved()))),
        ("trial", "evidence", evidence),
    ])
    intact = And(location_valid(), Eq(A("trial", "evidence"), evidence))
    # Only the graph may reattach a previously confirmed body. The reader
    # supplies two fresh translations, one formal and one for the new site.
    readable = And(ready, Eq(A("trial", "draft"), A("trial", "read_source")))
    retained = Let("prior", A("trial", "previous"), A("prior", "read_root"))
    release = rule("function_release", "read", "complete", [
        ("trial", "input_status", choose(
            (And(RECALL, ready, Not(recall_valid())), L("stale_trial")),
            (And(RECALL, Eq(A("trial", "input_status"), L("need_fresh_observations"))), A("trial", "input_status")),
            (Not(intact), L("stale_observation")), default=A("trial", "input_status"))),
        ("trial", "evidence", L(None)),
        ("trial", "read_root", IfThenElse(RECALL, IfThenElse(readable, retained, L(None)), A("trial", "read_root"))),
        ("trial", "validation", IfThenElse(readable, verify_trial(A("trial", "read_root")), L(None))),
        ("trial", "status", IfThenElse(And(RECALL, ready, passed(A("trial", "validation"))), L("recalled"), status())),
        ("trial", "projection", get(A("trial", "selection"), "projection")),
        ("trial", "question", choose(
            (RECALL, L(None)),
            (And(ready, collections.ACTIVE), get(A("trial", "selection"), "question")),
            (passed(A("trial", "validation")), informative_question()), default=L(None))),
        ("trial", "selection", L(None)),
        ("trial", "reusable", reusable),
        ("trial", "source", IfThenElse(passed(A("trial", "validation")), A("trial", "draft"), L(""))),
        ("trial", "file_status", file_status()),
        ("trial", "replacement", IfThenElse(Eq(A("trial", "file_status"), L("preview")),
                                            A("trial", "rendered"), L(None))),
        # A use records its site, outcome and originating trial. It can
        # never become a new teacher, even if a current pointer is moved.
        ("trial", "collection_stamp", IfThenElse(RECALL, L(None), collections.stamp("trial"))),
        ("trial", "seal", IfThenElse(RECALL, L(None), seal("trial"))),
        ("study", "current", IfThenElse(And(Not(RECALL), Not(groups.GROUPED), adopt), V("trial"), ACTIVE)),
    ])
    # Successful uses refer to their original evidence. Keep the caller,
    # the patch, the public result and the link to the original trial.
    # A failed read retains both translations for diagnosis.
    compact = And(Eq(A("trial", "status"), L("recalled")),
                  Not(Eq(A("trial", "file_status"), L("render_mismatch"))))
    copies = ("examples", "probes", "projection", "location_proof", "definition", "draft",
              "read_source", "expanded", "inline", "inline_term", "rendered")
    release["effects"][-1:-1] = [
        ["set_attr_if_different", "trial", key, T(IfThenElse(compact, L(None), A("trial", key)))]
        for key in copies]
    yield release
    yield from groups.rules(rule, MATCH, question_menu(collection=True), collect_all, bound, collections.stamp, passed)


def build_seed():
    grammar = productions(SEED, [
        ("Agent", "observes_records", "FunctionRecords"),
        ("Agent", "checks_functions", "FunctionGroup"),
        ("FunctionGroup", "checks_member", "FunctionTrial"),
        ("Agent", "practises_function", "FunctionPractice"),
        ("FunctionPractice", "function_trial", "FunctionTrial"),
    ])
    for edge in grammar:
        owner = V("src") if edge["src"]["type"] == "Agent" else A("src", "owner")
        edge["where"] = Eq(owner, A("tgt", "owner"))
    return {"id": SEED, "version": "1.33.0", "depends_on": [],
            "description": "Learn arithmetic and conditional functions, clarify choices and reuse verified expressions.",
            "productions": grammar, "rules": list(rules())}


if __name__ == "__main__":
    OUT.write_text(seed_text(build_seed()), encoding="utf-8")
