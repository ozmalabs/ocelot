"""Offline graph rules to compare learned changes on one observed failure."""
from scripts import practice_completion as words
from scripts.practice_checks import present
from scripts.practice_seed_lib import at, bind, choose, get, record
from scripts.track_i_seed_lib import (
    A, And, Count, Eq, Exists, FilterList, Gt, IfThenElse, In, IndexedMap, L, Let, MapList,
    MapSet, N, Not, Or, Pick, Plus, Slice, Sort, T, Times, V, Vec, ZipWith,
)


SOURCE = A("comparison", "source")
PLAN = A("comparison", "plan")
ORDER = get(PLAN, "order")
MEASURED = A("comparison", "results")
SAMPLES = A("comparison", "coverage_readings")
CATALOG = A("comparison", "catalog")
REQUIRE_FRAME = Eq(A("comparison", "require_frame"), L(True))


def catalog(practices, verified, roles, learned, constant):
    # Compare only complete instructed regions. Every variable word
    # needs an observed input position. Local renames require review.
    examples = N("practice", "binding_example")
    width = learned("length")
    head = Slice(learned("before"), L(0), width)
    named = MapList(head, "field", IfThenElse(constant(V("field")), V("field"), Vec(L("word"), L("?"))))
    count = Count(V("roles"))
    language = at({"type": "Split", "text": at(at(learned("before"), width), 0), "sep": L("/")}, 0)
    problem = choose(
        (Not(Eq(language, A("comparison", "language"))), L("other_language")),
        (Exists(examples, "ex", Not(Eq(A("ex", "isolate"), L(True)))), L("whole_record")),
        (present(learned("exchange")), L("review_required")),
        (Or(present(learned("span")), Not(present(learned("local_words")))), L("different_scope")),
        (Or(Eq(count, L(0)), Gt(count, L(3))), L("word_count")),
        (Exists(V("roles"), "role", Eq(Count(get(V("role"), "inputs")), L(0))), L("missing_input")),
        default=L(None))
    eligible = record(lesson=V("practice"), pattern=V("pattern"), seal=A("pattern", "seal"), words=named)
    skip = record(lesson=V("practice"), reason=V("problem"))
    active = bind(("roles", roles()), ("problem", problem), IfThenElse(present(V("problem")), skip, eligible))
    unavailable = record(lesson=V("practice"), reason=L("unsupported"))
    live = FilterList(N("practice", "has_binding_pattern"), "pattern", verified())
    one = bind(("patterns", live), ("pattern", Pick(V("patterns"))),
               IfThenElse(Eq(Count(V("patterns")), L(1)), active, unavailable))
    return MapList(Sort(practices()), "practice", one)


def offer():
    # Two shared coverage readings. Reserve enough for all original
    # and revised runs in both repetitions before asking for any.
    candidates = FilterList(CATALOG, "row", present(get(V("row"), "words")))
    phrases = MapSet(V("candidates"), "row", get(V("row"), "words"))
    n = Count(V("candidates"))
    cost = IfThenElse(Gt(n, L(0)), Plus(L(2), Times(L(4), n)), L(0))
    status = choose((Eq(n, L(0)), L("no_lessons")),
                    (Not(Eq(n, Count(V("phrases")))), L("ambiguous_instruction")),
                    (Gt(V("cost"), A("comparison", "budget")), L("over_budget")), default=L("compare"))
    ready = Eq(V("status"), L("compare"))
    order = Sort(MapList(V("phrases"), "phrase", V("phrase")))
    return bind(("candidates", candidates), ("phrases", phrases), ("cost", cost), ("status", status),
                record(status=V("status"), eligible=n, total=Count(CATALOG), cost=V("cost"),
                       order=IfThenElse(ready, order, Vec()), coverage=IfThenElse(ready, Vec(SOURCE, SOURCE), Vec())))


def identity():
    return Vec(V("comparison"), V("agent"), SOURCE, A("comparison", "budget"), A("comparison", "language"),
               REQUIRE_FRAME, CATALOG, PLAN)


def scope():
    # Every failing test must visit a file before we ask to read it.
    path = get(V("pin"), "path")
    reached = And(Eq(get(V("visit"), "path"), path), Gt(Count(get(V("visit"), "lines")), L(0)))
    common = Eq(Count(FilterList(V("failures"), "visit", reached)), Count(V("failed")))
    frame = And(Eq(get(V("visit"), "path"), path), Gt(Count(get(V("visit"), "frames")), L(0)))
    eligible = And(common, Or(Not(REQUIRE_FRAME), Exists(V("failures"), "visit", frame)))
    candidates = FilterList(words.sources(SOURCE), "pin", eligible)
    paths = MapList(candidates, "pin", path)
    status = choose((Not(V("stable")), L("inconsistent")),
                    (Eq(Count(V("failed")), L(0)), L("already_satisfied")),
                    (And(REQUIRE_FRAME, Not(words.has_frame())), L("no_frame")),
                    (Or(Not(V("complete")), Eq(Count(V("paths")), L(0))), L("no_coverage")),
                    default=L("compare"))
    active = Eq(V("state"), L("compare"))
    result = record(status=V("state"), paths=IfThenElse(active, V("paths"), Vec()),
                    order=IfThenElse(active, ORDER, Vec()))
    return words.with_traces(SOURCE, SAMPLES, bind(("paths", paths), ("state", status), result))


def assess():
    result = A("utterance", "completion")
    selected = get(result, "chosen")
    chosen = at(words.ATTEMPTS, selected)
    after = Let("change", chosen, get(A("change", "rendered"), "after"))
    belongs = And(Eq(get(V("entry"), "words"), V("phrase")),
                  Eq(get(V("entry"), "lesson"), at(words.MATCHES, 0)))
    live = bind(("practice", get(V("entry"), "lesson")), ("pattern", get(V("entry"), "pattern")),
                Eq(A("utterance", "certificate"), words.certificate()))
    valid = And(In(V("utterance"), N("agent", "issues_instruction")),
                Eq(A("utterance", "owner"), V("agent")), Eq(words.COMPARISON, V("comparison")),
                Eq(A("utterance", "word_phase"), L("complete")), Eq(words.WORDS, V("phrase")),
                Eq(A("utterance", "read_paths"), get(A("comparison", "scope"), "paths")),
                Eq(words.reached.REQUIRE_FRAME, REQUIRE_FRAME),
                Eq(words.SOURCE, SOURCE), Eq(Count(words.MATCHES), L(1)), Exists(CATALOG, "entry", And(belongs, live)))
    entry = record(valid=valid, status=get(result, "status"), after=IfThenElse(present(selected), after, L(None)))
    return ZipWith(ORDER, MEASURED, "phrase", "utterance", entry)


def decide():
    rows = V("rows")
    state = get(V("result"), "status")
    winner = Eq(state, L("selected"))
    supported = In(state, Vec(L("no_word"), L("no_coverage"), L("no_match"), L("already_satisfied"), L("selected")))
    invalid = Or(Not(get(V("result"), "valid")), Not(Eq(winner, present(get(V("result"), "after")))))
    successes = MapSet(FilterList(rows, "result", winner), "result", get(V("result"), "after"))
    first = at(FilterList(IndexedMap(rows, "result", "i", IfThenElse(winner, V("i"), L(None))), "i", present(V("i"))), 0)
    parent = get(at(SAMPLES, 0), "parent")
    intact = And(Eq(Count(MEASURED), Count(ORDER)), Eq(Count(MEASURED), Count(MapSet(MEASURED, "m", V("m")))),
                 Eq(Count(SAMPLES), L(2)), Eq(at(SAMPLES, 0), at(SAMPLES, 1)),
                 Eq(get(parent, "sources"), words.sources(SOURCE)),
                 Not(Exists(rows, "result", invalid)))
    reason = choose((Not(intact), L("inconsistent")),
                    (Exists(rows, "result", Not(supported)), L("incomplete")),
                    (Eq(Count(get(parent, "failed")), L(0)), L("already_satisfied")),
                    (Eq(Count(V("outputs")), L(0)), L("no_match")),
                    (Gt(Count(V("outputs")), L(1)), L("ambiguous")), default=L("selected"))
    return bind(("rows", assess()), ("outputs", successes), ("decision", reason),
                record(status=V("decision"), distinct=Count(V("outputs")),
                       chosen=IfThenElse(Eq(V("decision"), L("selected")), first, L(None))))


def rules(ready, practices, verified, roles, learned, constant):
    match = [["agent", "compares_lessons", "comparison"]]
    owner = Eq(A("comparison", "owner"), V("agent"))
    phase = A("comparison", "phase")
    current = catalog(practices, verified, roles, learned, constant)
    yield {
        "name": "binding_offer_lessons", "match": match,
        "where": And(owner, Eq(phase, L("requested")), ready()),
        "effects": [
            ["set_attr", "comparison", "catalog", T(current)],
            ["set_attr", "comparison", "plan", T(offer())],
            ["set_attr", "comparison", "evidence", T(identity())],
            ["set_attr", "comparison", "phase", "planned"],
        ],
    }
    valid = And(ready(), Eq(current, CATALOG), Eq(A("comparison", "evidence"), identity()))
    stale = record(status=L("stale"), paths=Vec(), order=Vec())
    plan_status = get(PLAN, "status")
    scope_now = choose((Not(valid), stale),
                       (Not(Eq(plan_status, L("compare"))), record(status=plan_status, paths=Vec(), order=Vec())),
                       default=scope())
    yield {
        "name": "binding_locate_lesson_files", "match": match,
        "where": And(owner, Eq(phase, L("sampled"))),
        "effects": [
            ["set_attr", "comparison", "scope", T(scope_now)],
            ["set_attr", "comparison", "phase", "located"],
        ],
    }
    recorded = A("comparison", "scope")
    status = get(recorded, "status")
    outcome = choose((Not(Eq(recorded, scope_now)), record(status=L("stale"))),
                     (Not(Eq(status, L("compare"))), record(status=status)), default=decide())
    yield {
        "name": "binding_compare_lessons", "match": match,
        "where": And(owner, Eq(phase, L("measured"))),
        "effects": [
            ["set_attr", "comparison", "outcome", T(outcome)],
            ["set_attr", "comparison", "phase", "complete"],
        ],
    }
