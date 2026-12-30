"""Offline graph rules to compare learned changes on one observed failure."""
from scripts import practice_completion as words, practice_keywords as calls
from scripts import practice_dependencies as dependencies
from scripts.practice_checks import present
from scripts.practice_seed_lib import at, bind, choose, get, record
from scripts.track_i_seed_lib import (
    A, And, Count, Eq, Exists, FilterList, Gt, IfThenElse, In, IndexedMap, L, Let, MapList,
    MapSet, Minus, N, Not, Or, Pick, Plus, Slice, Sort, Sum, T, Times, V, Vec, ZipWith,
)


SOURCE = A("comparison", "source")
PLAN = A("comparison", "plan")
ORDER = get(PLAN, "order")
MEASURED = A("comparison", "results")
SAMPLES = A("comparison", "coverage_readings")
CATALOG = A("comparison", "catalog")
REQUIRE_FRAME = Eq(A("comparison", "require_frame"), L(True))
EXPANDED = Eq(A("comparison", "compare_bindings"), L(True))
SCOPE = A("comparison", "scope")
DYNAMIC = Or(EXPANDED, calls.REQUESTED)
PREPARED = A("comparison", "prepared")
RESERVATION = A("comparison", "reservation")


def replaceable():
    # With no words supplied, one input must be replaced at its
    # original position. At most one other word may pass through.
    roles = V("roles")
    hole, source, carried = words.displacement(L(True))
    return bind(("holes", FilterList(roles, "role", hole)), ("hole", at(V("holes"), 0)),
                And(In(Count(roles), Vec(L(2), L(3))), Eq(Count(V("holes")), L(1)),
                    Eq(Count(FilterList(roles, "role", source)), L(1)),
                    Eq(Count(FilterList(roles, "role", carried)), Minus(Count(roles), L(2)))))


def catalog(practices, verified, roles, learned, constant):
    # By default, compare complete regions with all inputs in sight.
    # Whole records need separate approval to try missing values.
    examples = N("practice", "binding_example")
    width = learned("length")
    head = Slice(learned("before"), L(0), width)
    named = MapList(head, "field", IfThenElse(constant(V("field")), V("field"), Vec(L("word"), L("?"))))
    count = Count(V("roles"))
    isolated = Eq(A("ex", "isolate"), L(True))
    whole = Exists(examples, "ex", Not(isolated))
    language = at({"type": "Split", "text": at(at(learned("before"), width), 0), "sep": L("/")}, 0)
    language = IfThenElse(present(learned("forwarding")), learned("language"), language)
    problem = choose(
        (Not(Eq(language, A("comparison", "language"))), L("other_language")),
        (And(calls.REQUESTED, Or(V("whole"), Not(calls.supplies_argument(learned)))), L("different_argument")),
        (And(V("whole"), Not(EXPANDED)), L("whole_record")),
        (present(learned("exchange")), L("review_required")),
        (And(V("whole"), Or(Exists(examples, "ex", isolated), present(learned("span")),
                            present(learned("enclosing")))), L("different_scope")),
        (V("whole"), IfThenElse(replaceable(), L(None), L("different_roles"))),
        (Or(present(learned("span")), Not(present(learned("local_words")))), L("different_scope")),
        (Or(Eq(count, L(0)), Gt(count, L(3))), L("word_count")),
        (And(Not(calls.REQUESTED), Gt(Count(calls.output_only()), L(0))), L("missing_input")),
        default=L(None))
    mode = record(within=Not(V("whole")), context=V("whole"), bindings=IfThenElse(V("whole"), Eq(count, L(3)), DYNAMIC),
                  budget=IfThenElse(DYNAMIC, L(256), L(6)))
    eligible = record(lesson=V("practice"), pattern=V("pattern"), seal=A("pattern", "seal"), words=named, mode=mode)
    skip = record(lesson=V("practice"), reason=V("problem"))
    active = bind(("roles", roles()), ("whole", whole), ("problem", problem),
                  IfThenElse(present(V("problem")), skip, eligible))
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
    # Expanded comparisons cannot know the number of directions until
    # they see the original visits. At this stage authorize only those.
    cost = IfThenElse(DYNAMIC, IfThenElse(Or(calls.REQUESTED, Gt(n, L(0))), L(2), L(0)),
                      IfThenElse(Gt(n, L(0)), Plus(L(2), Times(L(4), n)), L(0)))
    status = choose((And(Not(calls.REQUESTED), Eq(n, L(0))), L("no_lessons")),
                    (Not(Eq(n, Count(V("phrases")))), L("ambiguous_instruction")),
                    (Gt(V("cost"), A("comparison", "budget")), L("over_budget")), default=L("compare"))
    ready = Eq(V("status"), L("compare"))
    order = Sort(MapList(V("phrases"), "phrase", V("phrase")))
    return bind(("candidates", candidates), ("phrases", phrases), ("cost", cost), ("status", status),
                record(status=V("status"), eligible=n, total=Count(CATALOG), cost=V("cost"),
                       order=IfThenElse(ready, order, Vec()), coverage=IfThenElse(ready, Vec(SOURCE, SOURCE), Vec())))


def identity():
    return Vec(V("comparison"), V("agent"), SOURCE, A("comparison", "budget"), A("comparison", "language"),
               REQUIRE_FRAME, EXPANDED, calls.REQUESTED, calls.JOINT, calls.DECLARATIONS, CATALOG, PLAN,
               calls.FOLLOW, calls.FIRST, A("comparison", "basis"))


def scope():
    # A failed binding is separate evidence for one specific declaration.
    path = get(V("pin"), "path")
    reached = And(Eq(get(V("visit"), "path"), path), Gt(Count(get(V("visit"), "lines")), L(0)))
    visited = Eq(Count(FilterList(V("failures"), "visit", reached)), Count(V("failed")))
    common = IfThenElse(calls.REQUESTED, Eq(get(V("argument"), "path"), path), visited)
    frame = And(Eq(get(V("visit"), "path"), path), Gt(Count(get(V("visit"), "frames")), L(0)))
    eligible = And(common, Or(Not(REQUIRE_FRAME), Exists(V("failures"), "visit", frame)))
    candidates = FilterList(words.sources(SOURCE), "pin", eligible)
    paths = MapList(candidates, "pin", path)
    status = choose((Not(V("stable")), L("inconsistent")),
                    (Eq(Count(V("failed")), L(0)), L("already_satisfied")),
                    (And(calls.REQUESTED, Not(present(V("argument")))), L("no_rejected_keyword")),
                    (And(calls.REQUESTED, Eq(Count(ORDER), L(0))), L("no_lessons")),
                    (And(REQUIRE_FRAME, Not(words.has_frame())), L("no_frame")),
                    (Or(Not(V("complete")), Eq(Count(V("paths")), L(0))), L("no_coverage")),
                    default=L("compare"))
    active = Eq(V("state"), L("compare"))
    entries = FilterList(CATALOG, "entry", Eq(get(V("entry"), "words"), V("phrase")))
    modes = MapList(ORDER, "phrase", get(at(entries, 0), "mode"))
    result = record(status=V("state"), paths=IfThenElse(active, V("paths"), Vec()), argument=V("argument"),
                    modes=IfThenElse(active, modes, Vec()),
                    order=IfThenElse(active, ORDER, Vec()))
    prior = Let("first", calls.FIRST, get(A("first", "dependency"), "argument"))
    direct = IfThenElse(calls.REQUESTED, calls.agreed(), L(None))
    evidence = IfThenElse(present(calls.FIRST), prior, direct)
    return words.with_traces(SOURCE, SAMPLES, bind(("argument", evidence), ("paths", paths), ("state", status), result))


def matches_request():
    mode = get(V("entry"), "mode")
    return And(Eq(get(V("entry"), "words"), V("phrase")),
               Eq(get(V("entry"), "lesson"), at(words.MATCHES, 0)),
               Eq(words.BUDGET, get(mode, "budget")), Eq(words.reached.WITHIN, get(mode, "within")),
               Eq(words.SAME_CONTEXT, get(mode, "context")), Eq(words.COMPARE_BINDINGS, get(mode, "bindings")))


def reserve():
    # Each ordered plan already includes two observations of the
    # original. Share just those, never an edited test result.
    slot = V("slot")
    state = get(words.PLAN, "status")
    active = In(state, Vec(L("compare"), L("over_budget")))
    known = Or(active, In(state, Vec(L("no_word"), L("no_coverage"))))
    exact = And(Eq(words.WORDS, V("phrase")), Eq(words.COMPARISON, V("comparison")),
                Eq(words.reached.REQUIRE_FRAME, REQUIRE_FRAME), Eq(words.SOURCE, SOURCE),
                Eq(A("utterance", "read_paths"), get(SCOPE, "paths")),
                Exists(CATALOG, "entry", matches_request()))
    charge = IfThenElse(active, Minus(get(words.PLAN, "cost"), L(2)), L(0))
    quote = record(cue=V("utterance"), status=state, valid=exact, known=known, charge=charge)
    slots = ZipWith(ORDER, PREPARED, "phrase", "utterance", quote)
    total = Plus(L(2), Sum(V("slots"), "slot", get(slot, "charge")))
    cost = IfThenElse(DYNAMIC, total, get(PLAN, "cost"))
    missing = Or(Not(Eq(Count(PREPARED), Count(ORDER))),
                 Not(Eq(Count(MapSet(PREPARED, "u", V("u"))), Count(ORDER))),
                 Exists(V("slots"), "slot", Not(get(slot, "valid"))))
    problem = choose((missing, L("inconsistent")),
                     (And(DYNAMIC, Exists(V("slots"), "slot", Not(get(slot, "known")))), L("incomplete")),
                     (Gt(V("cost"), A("comparison", "budget")), L("over_budget")),
                     default=L("compare"))
    order = IndexedMap(V("slots"), "slot", "i", V("i"))
    return bind(("slots", slots), ("cost", cost), ("state", problem),
                record(status=V("state"), slots=V("slots"),
                       cost=IfThenElse(In(V("state"), Vec(L("compare"), L("over_budget"))), V("cost"), L(None)),
                       order=IfThenElse(Eq(V("state"), L("compare")), order, Vec())))


def assess():
    result = A("utterance", "completion")
    selected = get(result, "chosen")
    chosen = at(words.ATTEMPTS, selected)
    after = Let("change", chosen, get(A("change", "rendered"), "after"))
    belongs = matches_request()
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
    intact = And(Eq(MEASURED, PREPARED), Eq(Count(MEASURED), Count(ORDER)),
                 Eq(Count(SAMPLES), L(2)), Eq(at(SAMPLES, 0), at(SAMPLES, 1)),
                 Eq(get(parent, "sources"), words.sources(SOURCE)),
                 Not(Exists(rows, "result", invalid)))
    reason = choose((Not(intact), L("inconsistent")),
                    (Exists(rows, "result", Eq(state, L("single_suffices"))), L("single_suffices")),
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
            ["set_attr", "comparison", "can_follow", T(calls.FOLLOW)],
            ["set_attr", "comparison", "phase", T(IfThenElse(present(calls.FIRST), L("sampled"), L("planned")))],
        ],
    }
    valid = And(ready(), Eq(current, CATALOG), Eq(A("comparison", "evidence"), identity()),
                dependencies.authorized())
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
            ["set_attr", "comparison", "phase", "scoped"],
        ],
    }
    scoped = get(SCOPE, "status")
    reservation = choose(
        (Not(Eq(SCOPE, scope_now)), record(status=L("stale"), order=Vec(), slots=Vec(), cost=L(None))),
        (Not(Eq(scoped, L("compare"))), record(status=scoped, order=Vec(), slots=Vec(), cost=get(PLAN, "cost"))),
        default=reserve())
    yield {
        "name": "binding_reserve_lesson_checks", "match": match,
        "where": And(owner, Eq(phase, L("prepared"))),
        "effects": [
            ["set_attr", "comparison", "reservation", T(reservation)],
            ["set_attr", "comparison", "phase", "located"],
        ],
    }
    status = get(RESERVATION, "status")
    outcome = choose((Not(Eq(RESERVATION, reservation)), record(status=L("stale"))),
                     (Not(Eq(status, L("compare"))), record(status=status)), default=decide())
    first_still_valid = And(Eq(A("comparison", "evidence"), identity()), Eq(RESERVATION, reserve()),
                            Eq(A("comparison", "outcome"), decide()))
    yield {
        "name": "binding_compare_lessons", "match": match,
        "where": And(owner, Eq(phase, L("measured"))),
        "effects": [
            ["set_attr", "comparison", "outcome", T(dependencies.repeats_intermediate(outcome, first_still_valid))],
            ["set_attr", "comparison", "argument", T(IfThenElse(Eq(SCOPE, scope_now), get(SCOPE, "argument"), L(None)))],
            ["set_attr", "comparison", "phase", T(IfThenElse(calls.FOLLOW, L("consider_call"), L("complete")))],
        ],
    }
    intact = And(Eq(outcome, A("comparison", "outcome")), Eq(A("comparison", "argument"), get(SCOPE, "argument")))
    yield from dependencies.rules(match, owner, intact)
