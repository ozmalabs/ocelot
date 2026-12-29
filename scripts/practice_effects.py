"""Offline graph rules for choosing a taught change by its computed effect."""
from scripts import gen_function_practice_seed as functions
from scripts.practice_seed_lib import at, bind, choose, get, record
from scripts.track_i_seed_lib import (
    A, And, Argmax, Count, Eq, Exists, FilterList, Gt, IfThenElse, In, IndexedMap, L,
    Let, Lte, MapList, MapSet, N, Not, Or, SetT, Sort, T, V, Vec, ZipWith,
)


present = functions.present
TRIALS = N("request", "checks_effect")
TESTING = Or(Eq(A("request", "testing"), L(True)), Gt(Count(TRIALS), L(0)))
EFFECT = A("request", "effect")
READY = Or(Not(TESTING), present(EFFECT))
SITE = A("trial", "site")
PLAN = A("trial", "plan")
CHANGES = get(PLAN, "changes")
READINGS = A("trial", "readings")
DOC = A("request", "document")


def alternatives(*, inside=True):
    # A proposal must stand alone. A declaration always needs a
    # review. Function examples also restrict the measured span.
    answer = V("answer")
    proposed = IfThenElse(Eq(get(answer, "status"), L("select_site")), get(answer, "proposal"), answer)
    span = at(get(DOC, "extents"), V("i"))
    eligible = And(Eq(get(V("chosen"), "status"), L("prediction")), Not(present(get(answer, "rename"))))
    if inside:
        eligible = And(eligible, present(span), Lte(get(SITE, "start"), at(span, 0)), Lte(at(span, 1), get(SITE, "end")))
    row = Let("chosen", proposed, IfThenElse(eligible, record(index=V("i"), proposal=V("chosen")), L(None)))
    return FilterList(IndexedMap(A("request", "answers"), "answer", "i", row), "row", present(V("row")))


def plan():
    base = V("base")
    candidates = V("options")
    status = choose(
        (Not(Eq(A("request", "status"), L("supported"))), L("unsupported")),
        (Gt(Count(get(base, "outside_range")), L(0)), L("outside_range")),
        (functions.passed(base), L("already_satisfied")),
        (Or(A("request", "overlap"), Gt(Count(A("request", "possible_results")), L(0))), L("review_scope")),
        (Eq(Count(candidates), L(0)), L("no_alternative")),
        (Gt(Count(candidates), L(16)), L("too_many")), default=L("inspect"))
    return bind(("base", functions.verify_source(A("trial", "site_root"), bounded_result=True)),
                ("options", alternatives()),
                ("state", status), record(status=V("state"), baseline=base, count=Count(candidates),
                changes=IfThenElse(Eq(V("state"), L("inspect")), candidates, Vec())))


def question():
    # Prefer a fresh input giving the most distinct answers. If even
    # one survivor cannot be evaluated safely, skip that input.
    root = get(V("choice"), "root")
    result = Let("parts", get(V("choice"), "parts"), functions.probe_outcome(root))
    outputs = MapList(V("choices"), "choice", result)
    unique = MapSet(V("values"), "result", get(V("result"), "draft"))
    alternatives = Sort(MapList(unique, "n", V("n")))
    prompt = Let("values", outputs, IfThenElse(In(L(None), V("values")), L(None),
                 record(inputs=V("point"), outputs=alternatives)))
    probes = A("trial", "probes")
    allowed = IfThenElse(present(probes), probes, functions.probe_grid())
    fresh = FilterList(allowed, "point", Not(In(V("point"), V("labelled"))))
    distinct = Gt(Count(get(V("q"), "outputs")), L(1))
    useful = FilterList(MapList(fresh, "point", prompt), "q", And(present(V("q")), distinct))
    choices = MapList(V("winners"), "choice", record(root=root, parts=functions.descendants(root)))
    return bind(("labelled", MapSet(A("trial", "examples"), "row", get(V("row"), "inputs"))),
                ("choices", choices), Argmax(useful, "q", Count(get(V("q"), "outputs")), L(None)))


def decide():
    root = get(V("read"), "root")
    assessment = record(index=get(V("read"), "index"), sha256=get(V("read"), "sha256"),
                        root=root, checks=functions.verify_source(root, bounded_result=True))
    check = get(V("a"), "checks")
    unsafe = Or(Not(present(check)), Gt(Count(get(check, "outside_range")), L(0)))
    count = Count(V("winners"))
    status = choose((Not(Eq(get(PLAN, "status"), L("inspect"))), get(PLAN, "status")),
                    (Exists(V("results"), "a", unsafe), L("outside_range")),
                    (Eq(count, L(0)), L("no_match")), (Eq(count, L(1)), L("selected")),
                    default=L("ambiguous"))
    first = at(V("winners"), 0)
    selected = Eq(V("state"), L("selected"))
    return bind(
        ("results", MapList(READINGS, "read", assessment)),
        ("winners", FilterList(V("results"), "a", functions.passed(check))), ("state", status),
        record(status=V("state"), baseline=get(PLAN, "baseline"), count=get(PLAN, "count"),
               tested=MapList(V("results"), "a", record(index=get(V("a"), "index"), checks=check)),
               matches=MapList(V("winners"), "a", get(V("a"), "index")),
               index=IfThenElse(selected, get(first, "index"), L(None)),
               sha256=IfThenElse(selected, get(first, "sha256"), L(None)),
               question=IfThenElse(Eq(V("state"), L("ambiguous")), question(), L(None))))


def requirements(ready):
    match = [["agent", "practises_binding", "practice"], ["practice", "binding_request", "request"],
             ["request", "used_binding_pattern", "pattern"], ["request", "checks_effect", "trial"]]
    eligible = And(Eq(A("request", "testing"), L(True)), Eq(TRIALS, SetT(V("trial"))),
                   Eq(A("request", "lesson"), V("practice")), Eq(A("trial", "owner"), V("agent")),
                   Eq(A("practice", "owner"), V("agent")), Eq(A("request", "owner"), V("agent")),
                   Eq(N("request", "used_binding_pattern"), SetT(V("pattern"))),
                   In(V("pattern"), N("practice", "has_binding_pattern")), ready,
                   Not(present(get(DOC, "targets"))), Not(present(A("request", "runs"))))
    return match, eligible


def rules(match, eligible):
    eligible = And(eligible, Eq(get(DOC, "sha256"), get(SITE, "sha256")), present(A("trial", "site_root")))
    proof = Vec(V("request"), V("trial"), V("practice"), V("pattern"), DOC, PLAN, SITE,
                A("request", "instruction"), A("trial", "examples"), A("trial", "parameters"),
                A("trial", "probes"), functions.body_identity(A("trial", "site_root")))
    yield {
        "name": "binding_plan_effect", "match": match,
        "where": And(Not(present(PLAN)), Not(present(READINGS)), eligible),
        "effects": [
            ["set_attr", "trial", "plan", T(plan())],
            ["set_attr", "trial", "proof", T(proof)],
            ["set_attr", "trial", "readings", T(IfThenElse(Gt(Count(CHANGES), L(0)), L(None), Vec()))],
        ],
    }
    complete = And(Eq(Count(CHANGES), Count(READINGS)),
                   Not(In(L(False), ZipWith(CHANGES, READINGS, "change", "read",
                       And(Eq(get(V("change"), "index"), get(V("read"), "index")),
                           present(get(V("read"), "root")), present(get(V("read"), "sha256")))))))
    use = Eq(get(V("change"), "index"), get(EFFECT, "index"))
    answers = IndexedMap(A("request", "answers"), "unused", "i", IfThenElse(
        Eq(V("i"), get(EFFECT, "index")), get(at(FilterList(CHANGES, "change", use), 0), "proposal"),
        record(status=L("outside_pattern"))))
    yield {
        "name": "binding_test_effect", "match": match,
        "where": And(Not(present(EFFECT)), present(READINGS), eligible, Eq(A("trial", "proof"), proof), complete),
        "effects": [
            ["set_attr", "request", "effect", T(decide())],
            ["set_attr", "request", "answers", T(answers)],
            ["set_attr", "trial", "proof", T(L(None))],
        ],
    }
