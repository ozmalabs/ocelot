"""Offline rules for missing words in an otherwise understood edit."""
from scripts import practice_reached as reached
from scripts.practice_checks import EFFECT, RECEIPT, RENDER, present
from scripts.practice_seed_lib import at, bind, choose, concat, get, record
from scripts.track_i_seed_lib import (
    A, And, AntiUnify, Count, Eq, Exists, FilterList, Gt, IfThenElse, In, IndexedMap, L, Let,
    Lte, MapList, MapSet, Minus, N, Not, Or, Pick, Plus, Slice, Sort, Sum, T, Times, V, Vec, ZipWith,
)


WORDS = A("utterance", "instruction")
MATCHES = A("utterance", "matches")
SOURCE = A("utterance", "source")
PLAN = A("utterance", "word_plan")
ORDER = get(PLAN, "order")
ATTEMPTS = A("utterance", "attempts")
BUDGET = A("utterance", "word_budget")
SAME_CONTEXT = A("utterance", "word_context")
COMPARE_BINDINGS = Eq(A("utterance", "word_bindings"), L(True))
EXTENTS = A("utterance", "word_extents")


def substitute(index, text, *, words=WORDS):
    return IndexedMap(words, "part", "i", IfThenElse(Eq(V("i"), index), Vec(L("word"), text), V("part")))


def plain_word(value, characters):
    alphabet = L("abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ_0123456789")
    allowed = Gt({"type": "StrCount", "text": alphabet, "sub": V("character")}, L(0))

    return And(Gt(Count(value), L(0)), Lte(Count(value), L(128)),
               Not(Exists(characters(value), "character", Not(allowed))))


def vocabulary(fits, characters):
    # Read the same role on other instances of the input shape. When
    # a second input is unknown, test both bindings against one record.
    fields = get(V("reading"), "fields")
    donor = at(at(V("case"), V("column")), 1)
    extra = present(V("copy"))
    other = at(at(V("case"), at(get(V("copy"), "inputs"), 0)), 1)
    phrase = IfThenElse(extra, substitute(get(V("copy"), "index"), V("other")), WORDS)
    combined = concat(substitute(V("carrier"), V("value"), words=phrase), V("case"))
    aligned = Let("combined", combined, fits(get(V("reading"), "groups"), get(V("reading"), "subject")))
    original = And(Not(V("seek")), Eq(V("value"), at(at(WORDS, V("carrier")), 1)))
    valid = And(Or(original, plain_word(V("value"), characters)),
                Or(Not(extra), plain_word(V("other"), characters)), aligned)
    words = IfThenElse(extra, Vec(V("other"), V("value")), V("value"))
    inspect = bind(("case", fields), ("value", donor), ("other", IfThenElse(extra, other, L(None))),
                   IfThenElse(valid, words, L(None)))
    return MapList(A("utterance", "readings"), "reading", inspect)


def twice(items):
    return Let("forward", items, concat(V("forward"), {"type": "Reverse", "seq": V("forward")}))


def expense(sites):
    # Both passes. Each includes one baseline, every single site
    # and at most every pair. No division or rounding is needed.
    return Let("k", Count(sites), Plus(L(2), V("k"), Times(V("k"), V("k"))))


def over(cost):
    return And(present(BUDGET), Gt(cost, BUDGET))


def alternatives(lines):
    # All observed positions keep their original addresses, including
    # those outside a requested context. A peer may exist at any of them.
    explicit = at(at(WORDS, V("carrier")), 1)

    def unique(values):
        wanted = FilterList(values, "w", And(present(V("w")), Not(Eq(V("w"), explicit))))
        return MapSet(wanted, "w", V("w"))

    def positions(word, values=V("observed")):
        indices = IndexedMap(values, "name", "i", IfThenElse(Eq(V("name"), word), V("i"), L(None)))
        return FilterList(indices, "i", present(V("i")))

    donors = MapList(V("offered"), "value", positions(V("value"), V("all_words")))
    sources = MapList(V("offered"), "value", positions(V("value")))
    count = Count(V("options"))
    absent = And(SAME_CONTEXT, Not(V("seek")), Eq(Count(V("original")), L(0)))
    status = choose((Or(absent, Lte(count, IfThenElse(V("seek"), L(1), L(0)))), L("no_word")),
                    (Gt(count, IfThenElse(V("seek"), L(5), L(4))), L("too_many_words")),
                    (V("seek"), L("locate")), (over(V("cost")), L("over_budget")), default=L("compare"))
    compare = Eq(V("state"), L("compare"))
    locate = Eq(V("state"), L("locate"))
    return bind(
        ("options", Sort(MapList(unique(V("observed")), "w", V("w")))),
        ("original", positions(explicit)), ("cost", Times(count, expense(V("original")))),
        ("state", status), ("offered", IfThenElse(Or(compare, locate), V("options"), Vec())),
        record(status=V("state"), index=V("gap"), input=V("carrier"), count=count, words=V("offered"),
               pool=IfThenElse(SAME_CONTEXT, record(available=Count(unique(V("all_words"))), eligible=count), L(None)),
               donors=donors, sources=IfThenElse(And(locate, SAME_CONTEXT), sources, L(None)),
               lines=IfThenElse(locate, lines, Vec()),
               cost=IfThenElse(V("seek"), L(None), V("cost")),
               origins=Vec(record(word=explicit, positions=V("original"))),
               coverage=IfThenElse(locate, Vec(SOURCE, SOURCE), Vec()),
               order=IfThenElse(compare, twice(MapList(V("offered"), "w", substitute(V("gap"), V("w")))), Vec())))


def displacement(marker):
    # A single output position must have displaced one input. Infer
    # both roles from the learned bindings, never the word order.
    inputs, outputs = get(V("role"), "inputs"), get(V("role"), "outputs")
    hole = And(marker, Eq(Count(inputs), L(0)), Eq(Count(outputs), L(1)))
    source = And(Eq(inputs, get(V("hole"), "outputs")), Eq(Count(outputs), L(0)))
    carried = And(marker, Eq(Count(inputs), L(1)), Eq(inputs, outputs))
    return hole, source, carried


def plan(roles, learned, fits, characters, missing_roles):
    hole, source, carried = displacement(Eq(at(at(WORDS, get(V("role"), "index")), 1), L("?")))
    markers = Count(FilterList(WORDS, "word", Eq(at(V("word"), 1), L("?"))))
    expected = IfThenElse(present(V("copy")), L(3), IfThenElse(V("seek"), L(2), L(1)))
    aligned = And(Eq(Count(V("holes")), L(1)), Eq(Count(V("sources")), L(1)),
                  Eq(markers, expected), Or(Not(present(V("copy"))), V("seek")),
                  Not(present(learned("span"))), Not(present(learned("enclosing"))))
    inside = Eq(Count(missing_roles(get(V("reading"), "context"))), L(0))
    scoped = ZipWith(V("all_words"), A("utterance", "readings"), "word", "reading",
                     IfThenElse(And(present(V("word")), inside), V("word"), L(None)))
    lines = MapList(A("utterance", "readings"), "reading", get(V("reading"), "line"))
    # Defer counting the vocabulary until the copied role is known.
    locate = record(status=L("locate"), copy=get(V("copy"), "index"), input=V("carrier"), index=V("gap"),
                    pairs=V("all_words"), eligible=IfThenElse(SAME_CONTEXT, V("observed"), L(None)),
                    lines=lines, coverage=Vec(SOURCE, SOURCE))
    paired = IfThenElse(Exists(V("observed"), "row", present(V("row"))), locate, record(status=L("no_word")))
    scan = bind(
        ("column", at(get(V("hole"), "outputs"), 0)), ("gap", get(V("hole"), "index")),
        ("all_words", vocabulary(fits, characters)), ("observed", IfThenElse(SAME_CONTEXT, scoped, V("all_words"))),
        IfThenElse(present(V("copy")), paired, alternatives(lines)))
    return bind(("roles", roles()), ("holes", FilterList(V("roles"), "role", hole)),
                ("hole", at(V("holes"), 0)), ("sources", FilterList(V("roles"), "role", source)),
                ("copy", at(FilterList(V("roles"), "role", carried), 0)),
                ("carrier", get(at(V("sources"), 0), "index")), ("seek", Eq(at(at(WORDS, V("carrier")), 1), L("?"))),
                IfThenElse(aligned, scan, record(status=L("unsupported_word"))))


COMPARISON = A("utterance", "comparison")


def shared_observations():
    return Let("survey", COMPARISON, IfThenElse(present(V("survey")), A("survey", "coverage_readings"), L(None)))


def certificate():
    # Recheck each original, proposed version and render receipt at
    # the end, after any later lessons have issued their own tests.
    proof = IfThenElse(Eq(get(PLAN, "status"), L("compare")), observed(), L(None))
    return Vec(EVIDENCE, A("utterance", "completion"), ATTEMPTS, proof)


EVIDENCE = Vec(V("practice"), V("pattern"), A("pattern", "seal"), WORDS, SOURCE, BUDGET, SAME_CONTEXT,
               COMPARE_BINDINGS, reached.WITHIN, reached.REQUIRE_FRAME, COMPARISON, A("utterance", "read_paths"),
               shared_observations(), reached.calls.ARGUMENT, EXTENTS, reached.TABLES, PLAN)
CUE = A("trial", "word_cue")


def proposed_peer(options, same_fields):
    # The same spelling elsewhere normally raises a scope question.
    # Here that occurrence is the evidence for a possible missing word.
    # Permit testing a single placement only when *every* such peer
    # supplied this exact word and is the entire predicted result.
    words = A("request", "instruction")
    matches = IndexedMap(ORDER, "phrase", "i", IfThenElse(Eq(words, V("phrase")), V("i"), L(None)))
    i = at(FilterList(matches, "i", present(V("i"))), 0)
    output = get(get(at(options, 0), "proposal"), "output")
    peers = A("request", "possible_results")
    peer = And(In(V("p"), V("locations")), same_fields(at(A("request", "cases"), V("p")), output))
    approval = And(In(V("utterance"), N("agent", "issues_instruction")), Eq(A("utterance", "owner"), V("agent")),
                   Eq(A("utterance", "word_phase"), L("planned")), Eq(A("utterance", "word_evidence"), EVIDENCE),
                   Eq(Count(options), L(1)), Gt(Count(peers), L(0)), In(words, ORDER),
                   Eq(at(get(A("trial", "original"), "sources"), 0), SOURCE),
                   Let("locations", at(get(PLAN, "donors"), i), Not(Exists(peers, "p", Not(peer)))))
    return And(present(CUE), Let("utterance", CUE, approval))


def has_frame():
    return Exists(V("failures"), "visit", Gt(Count(get(V("visit"), "frames")), L(0)))


def on_stack(lines):
    # A whole-record comparison has one source. When positions are
    # available require containment of the entire grammatical unit.
    # Missing coordinates in a positioned trace cannot grant a match.
    ranges = get(V("visit"), "ranges")
    unit, span = at(EXTENTS, V("site")), V("span")
    inside = And(present(span), present(unit), Lte(at(span, 0), at(unit, 0)), Lte(at(unit, 1), at(span, 1)))
    return IfThenElse(And(present(EXTENTS), present(ranges)), Exists(ranges, "span", inside),
                      In(at(lines, V("site")), get(V("visit"), "frames")))


def framed(sites, lines, failures):
    return Exists(failures, "visit", Exists(sites, "site", on_stack(lines)))


def groups_to_test(groups):
    # A pair may include a companion site but must still change a
    # traceback line. Inside a region the exact window is checked instead.
    restricted = And(reached.REQUIRE_FRAME, Not(reached.WITHIN))
    hit = framed(V("group"), get(PLAN, "lines"), get(PLAN, "failures"))
    selected = Let("utterance", CUE, FilterList(V("offered"), "group", hit))
    return Let("offered", groups, IfThenElse(And(present(CUE), Let("utterance", CUE, restricted)),
                                             selected, V("offered")))


def witnessed(sites, lines, failures):
    # Different occurrences may account for different checks. Even
    # after testing, each failure needs a witness in the selected group.
    reaches = Exists(sites, "site", In(at(lines, V("site")), get(V("failure"), "lines")))
    return And(Not(Exists(failures, "failure", Not(reaches))),
               Or(Not(reached.REQUIRE_FRAME), framed(sites, lines, failures)))


def copied_word():
    # Intersect pairs before taking the copied word. Otherwise two
    # failing tests reaching unrelated uses of the same object would
    # both appear to support a common edit.
    pairs = IfThenElse(SAME_CONTEXT, get(PLAN, "eligible"), get(PLAN, "pairs"))
    here = In(V("line"), get(V("failure"), "lines"))
    visits = ZipWith(pairs, get(PLAN, "lines"), "row", "line",
                      IfThenElse(And(present(V("row")), here), V("row"), L(None)))
    evidence = MapSet(FilterList(visits, "r", present(V("r"))), "r", V("r"))
    common = AntiUnify(MapList(V("failures"), "failure", evidence))
    hit = Exists(V("failures"), "visit", on_stack(get(PLAN, "lines")))
    stack = IndexedMap(pairs, "row", "site", IfThenElse(hit, V("row"), L(None)))
    shared = {"type": "Intersect", "a": V("common"), "b": MapSet(stack, "row", V("row"))}
    choices = Let("common", common, MapSet(IfThenElse(reached.REQUIRE_FRAME, shared, V("common")),
                                          "r", at(V("r"), 0)))
    count = Count(V("choices"))
    return Let("choices", choices,
               record(index=get(PLAN, "copy"), count=count,
                      candidates=Slice(Sort(MapList(V("choices"), "w", V("w"))), L(0), L(8)),
                      selected=IfThenElse(Eq(count, L(1)), Pick(V("choices")), L(None))))


def on_object():
    # The shared word is fixed before looking for a replacement.
    def project(rows):
        same = And(present(V("row")), Eq(at(V("row"), 0), get(V("shared"), "selected")))
        return MapList(rows, "row", IfThenElse(same, at(V("row"), 1), L(None)))

    return bind(("gap", get(PLAN, "index")), ("carrier", get(PLAN, "input")), ("seek", L(True)),
                ("all_words", project(get(PLAN, "pairs"))),
                ("observed", IfThenElse(SAME_CONTEXT, project(get(PLAN, "eligible")), V("all_words"))),
                alternatives(get(PLAN, "lines")))


def sources(source):
    items = get(source, "files")
    return IfThenElse(present(items), items, MapList(Vec(source), "pin", V("pin")))


def agreement(source, observations):
    # A coverage record is addressed by BOTH the check and the path.
    # An empty visit differs from a missing measurement for a package.
    name = get(V("trace"), "check")
    path = get(V("trace"), "path")
    pins = sources(source)
    paths = MapSet(pins, "pin", get(V("pin"), "path"))
    frames = get(V("trace"), "frames")
    unobserved = Exists(frames, "frame", Not(In(V("frame"), get(V("trace"), "lines"))))
    foreign = Or(Not(In(path, paths)), And(present(frames), unobserved),
                 Not(Or(In(name, V("failed")), In(name, get(V("parent"), "passed")))))
    unique = MapSet(V("traces"), "trace", Vec(name, path))
    return And(Eq(Count(observations), L(2)), Eq(V("reading"), at(observations, 1)),
               Eq(get(V("parent"), "sources"), pins),
               Eq(Count(unique), Count(V("traces"))), Not(Exists(V("traces"), "trace", foreign)))


def with_traces(source, observations, decision):
    name = get(V("trace"), "check")
    complete = Eq(Count(V("failures")), Times(Count(V("failed")), Count(sources(source))))
    return bind(
        ("reading", at(observations, 0)), ("parent", get(V("reading"), "parent")),
        ("failed", get(V("parent"), "failed")), ("traces", get(V("reading"), "traces")),
        ("stable", agreement(source, observations)),
        ("failures", FilterList(V("traces"), "trace", In(name, V("failed")))),
        ("complete", complete), decision)


def localize():
    observations = IfThenElse(present(COMPARISON), shared_observations(), A("utterance", "coverage_readings"))
    count = Count(V("failed"))
    enough = And(V("stable"), V("complete"), Gt(count, L(0)))
    copied = present(get(PLAN, "copy"))
    selected = present(get(V("shared"), "selected"))
    status = choose((Not(V("stable")), L("inconsistent_trace")),
                    (Eq(count, L(0)), L("already_satisfied")),
                    (Not(V("complete")), L("no_coverage")),
                    (And(reached.REQUIRE_FRAME, Not(has_frame())), L("no_frame")),
                    (And(copied, Gt(get(V("shared"), "count"), L(1))), L("ambiguous_context")),
                    (And(copied, Not(selected)), L("no_coverage")),
                    default=get(V("scan"), "status"))
    blocked = record(status=V("reason"), location=record(candidates=Vec(), failed=count), cost=L(2),
                     shared=V("shared"), pool=get(V("scan"), "pool"), count=get(V("scan"), "count"))
    located = IfThenElse(reached.WITHIN, reached.locate(PLAN, over, twice, expense, COMPARE_BINDINGS), directions_for_input())
    compare = And(COMPARE_BINDINGS, Eq(V("reason"), L("ambiguous_context")))
    decision = bind(
        ("shared", IfThenElse(And(enough, copied), copied_word(), L(None))),
        ("scan", IfThenElse(selected, on_object(), PLAN)), ("reason", status),
        choose((compare, compare_bindings()), (Eq(V("reason"), L("locate")), located), default=blocked))
    return with_traces(SOURCE, observations, decision)


def directions_for_input():
    words, donors, lines = (get(V("scan"), key) for key in ("words", "donors", "lines"))
    sources = IfThenElse(SAME_CONTEXT, get(V("scan"), "sources"), donors)
    sites = IndexedMap(words, "word", "i", V("i"))
    accounts = witnessed(at(sources, V("i")), lines, V("failures"))
    possible = FilterList(V("indices"), "i", accounts)
    candidates = MapList(V("possible"), "i", at(words, V("i")))
    failures = Count(V("failed"))
    ambiguous = Gt(Count(V("possible")), L(1))
    status = choose((Eq(Count(V("possible")), L(0)), L("no_coverage")),
                    (And(ambiguous, Not(present(BUDGET))), L("ambiguous_input")),
                    (over(V("cost")), L("over_budget")), default=L("compare"))
    subtotal = {"type": "Fold", "source": V("possible"), "var_name": "i", "acc_name": "cost",
                "init": L(0), "body": Plus(V("cost"), expense(at(sources, V("i"))))}
    cost = Plus(L(2), Times(Minus(Count(words), L(1)), subtotal))
    # Evidence describes an input word. Keep every occurrence eligible
    # for testing, including an unreached companion to a failing read.
    carrier, gap = get(PLAN, "input"), get(PLAN, "index")
    seen = Exists(V("failures"), "failure", In(at(lines, V("site")), get(V("failure"), "lines")))
    used = MapSet(FilterList(V("positions"), "site", seen), "site", at(lines, V("site")))
    detail = record(word=at(words, V("i")), failed=failures, lines=Sort(MapList(used, "line", V("line"))))
    origin = Let("positions", at(sources, V("i")),
                 record(word=at(words, V("i")), positions=V("positions"), location=detail,
                        carried=get(V("shared"), "selected")))
    # Keep each direction distinct, including a -> b and b -> a.
    others = FilterList(V("indices"), "j", Not(Eq(V("i"), V("j"))))
    direction = record(input=at(words, V("i")), output=at(words, V("j")), donors=at(donors, V("j")))
    directions = {"type": "Fold", "source": V("possible"), "var_name": "i", "acc_name": "pairs",
                  "init": Vec(), "body": concat(V("pairs"), MapList(others, "j", direction))}
    filled = substitute(get(V("shared"), "index"), get(V("shared"), "selected"))
    partial = IfThenElse(present(V("shared")), filled, WORDS)
    first = substitute(carrier, get(V("pair"), "input"), words=partial)
    phrase = substitute(gap, get(V("pair"), "output"), words=first)
    summary = record(candidates=candidates, failed=failures)
    compare = bind(
        ("origins", MapList(V("possible"), "i", origin)), ("pairs", directions),
        record(status=V("status"), input=carrier, index=gap, count=Count(V("pairs")), cost=V("cost"),
               shared=V("shared"), pool=get(V("scan"), "pool"),
               inputs=MapList(V("pairs"), "pair", get(V("pair"), "input")),
               words=MapList(V("pairs"), "pair", get(V("pair"), "output")),
               donors=MapList(V("pairs"), "pair", get(V("pair"), "donors")),
               parent=V("parent"), failures=V("failures"), origins=V("origins"), lines=lines,
               order=twice(MapList(V("pairs"), "pair", phrase)),
               location=IfThenElse(ambiguous, summary, get(at(V("origins"), 0), "location"))))
    return bind(
        ("indices", sites), ("possible", possible), ("cost", cost), ("status", status),
        IfThenElse(Eq(V("status"), L("compare")), compare,
                   record(status=V("status"), location=summary, cost=V("cost"),
                          shared=V("shared"), pool=get(V("scan"), "pool"))))


def compare_bindings():
    """Compare every supported value of a shared word within one budget."""
    shared = V("shared")
    choices = get(shared, "candidates")
    # Scope the original two-word plan to EACH value. An object that
    # supplies no second spelling has no direction to try. Other limits
    # block the entire comparison, including already affordable groups.
    context = record(index=get(PLAN, "copy"), selected=V("binding"))
    one = bind(("shared", context), ("scan", on_object()),
               IfThenElse(Eq(get(V("scan"), "status"), L("locate")), directions_for_input(), V("scan")))
    plans = MapList(choices, "binding", one)
    part = V("part")
    status = get(part, "status")
    active = Eq(status, L("compare"))
    groups = FilterList(V("plans"), "part", active)
    charged = In(status, Vec(L("compare"), L("over_budget")))
    cost = IfThenElse(charged, Minus(get(part, "cost"), L(2)), L(0))
    amount = Plus(L(2), Sum(V("plans"), "part", cost))
    details = ZipWith(choices, V("plans"), "binding", "part",
                      record(word=V("binding"), status=status, count=get(part, "count"),
                             pool=get(part, "pool"), cost=IfThenElse(charged, cost, L(None))))
    reason = choose(
        (Exists(V("plans"), "part", Eq(status, L("too_many_words"))), L("too_many_words")),
        (Exists(V("plans"), "part", Not(Or(charged, Eq(status, L("no_word"))))), L("incomplete")),
        (over(V("amount")), L("over_budget")),
        (Eq(Count(V("groups")), L(0)), L("no_word")),
        default=L("compare"))

    def combine(items):
        flat = {"type": "Fold", "source": V("groups"), "var_name": "part", "acc_name": "combined_parts",
                "init": Vec(), "body": concat(V("combined_parts"), items)}
        return MapList(flat, "entry", V("entry"))

    # Keep each donor and source address aligned with its whole phrase
    # even when two objects use precisely the same field names.
    words = get(part, "words")
    forward = combine(Slice(get(part, "order"), L(0), Count(words)))
    values = combine(MapList(words, "field", get(get(part, "shared"), "selected")))
    brief = dict(shared=shared, bindings=details, status=V("reason"))
    ready = record(**brief, index=get(PLAN, "index"), input=get(PLAN, "input"), cost=V("amount"),
                   count=Count(V("forward")), words=combine(words), carried=values,
                   inputs=combine(get(part, "inputs")), donors=combine(get(part, "donors")),
                   origins=combine(get(part, "origins")), lines=get(PLAN, "lines"),
                   parent=V("parent"), failures=V("failures"), order=twice(V("forward")),
                   location=record(candidates=Vec(), failed=Count(V("failed"))))
    blocked = record(**brief, cost=IfThenElse(In(V("reason"), Vec(L("over_budget"), L("no_word"))),
                                               V("amount"), L(None)))
    complete = bind(("plans", plans), ("groups", groups), ("amount", amount), ("reason", reason),
                    IfThenElse(Eq(V("reason"), L("compare")), Let("forward", forward, ready), blocked))
    return choose((Not(present(BUDGET)), record(status=L("ambiguous_context"), shared=shared)),
                  (Not(Eq(get(shared, "count"), Count(choices))),
                   record(status=L("too_many_bindings"), shared=shared)), default=complete)


def origin(phrase):
    word = at(at(phrase, get(PLAN, "input")), 1)
    carried = at(at(phrase, get(get(PLAN, "shared"), "index")), 1)
    matches = And(Eq(get(V("o"), "word"), word),
                  Or(Not(present(get(PLAN, "bindings"))), Eq(get(V("o"), "carried"), carried)))
    matches = IfThenElse(reached.WITHIN, Eq(get(get(V("o"), "region"), "phrase"), phrase), matches)
    return at(FilterList(get(PLAN, "origins"), "o", matches), 0)


def regional_options(options):
    # A completed instruction may also fit an unvisited function.
    # Compare only the exact window from which we read the words.
    narrow = And(present(CUE), Let("utterance", CUE, And(reached.WITHIN, COMPARE_BINDINGS)))
    same = reached.same_region(V("entry"), V("opt"), get(get(V("opt"), "proposal"), "window"))
    scoped = bind(("utterance", CUE), ("entry", origin(A("request", "instruction"))),
                  FilterList(V("offered"), "opt", same))
    return Let("offered", options, IfThenElse(narrow, scoped, V("offered")))


def within_estimate(options):
    # Bound the observations at the point where the graph orders them.
    # A change in the eligible sites must not increase the authorised work.
    words = A("request", "instruction")
    invalid = Exists(options, "o", Not(In(get(V("o"), "index"), V("positions"))))
    valid = And(In(words, ORDER), Eq(EVIDENCE, A("utterance", "word_evidence")),
                Let("positions", get(origin(words), "positions"),
                    And(Lte(Count(options), Count(V("positions"))), Not(invalid))))
    offered = MapList(options, "o", get(V("o"), "index"))
    frame = framed(offered, get(PLAN, "lines"), get(PLAN, "failures"))
    ordinary = IfThenElse(reached.REQUIRE_FRAME, And(valid, same_extents(), frame), Or(Not(present(BUDGET)), valid))
    permitted = IfThenElse(reached.WITHIN, And(valid, reached.permitted(origin(words), options)), ordinary)
    return Or(Not(present(CUE)), Let("utterance", CUE, permitted))


def same_extents():
    return Or(Not(present(EXTENTS)), Eq(EXTENTS, get(A("request", "document"), "extents")))


def grounded():
    selected = get(EFFECT, "selected")
    return Let("positions", get(origin(V("phrase")), "positions"),
               And(Eq(get(A("request", "document"), "lines"), get(PLAN, "lines")), same_extents(),
                   Not(Exists(selected, "i", Not(In(V("i"), V("positions"))))),
                   IfThenElse(reached.WITHIN, reached.grounded(PLAN, selected, origin(V("phrase"))),
                              witnessed(selected, get(PLAN, "lines"), get(PLAN, "failures")))))


def observed():
    trials = N("request", "checks_effect")
    original = A("test", "original")
    state = get(EFFECT, "status")
    # The placement rules have already checked the source of every
    # run. A success also needs the independent parse and render receipt.
    valid = And(In(V("request"), N("practice", "binding_request")),
                Eq(A("request", "owner"), V("agent")), Eq(A("request", "lesson"), V("practice")),
                Eq(A("request", "instruction"), V("phrase")), Eq(A("request", "testing"), L(True)),
                Eq(Count(trials), L(1)), Eq(A("test", "owner"), V("agent")),
                Eq(A("test", "phase"), L("done")), Eq(A("test", "word_cue"), V("utterance")),
                Eq(get(original, "sources"), sources(SOURCE)),
                Or(Not(present(get(PLAN, "parent"))), Eq(original, get(PLAN, "parent"))),
                present(state), Eq(present(A("request", "receipt")), Eq(state, L("selected"))),
                Or(Not(Eq(state, L("selected"))),
                   And(Or(Not(present(get(PLAN, "parent"))), grounded()),
                       Eq(A("request", "outcome"), L("preview")), Eq(A("request", "receipt"), RECEIPT),
                       Eq(Count(N("request", "used_binding_pattern")), L(1)),
                       In(V("pattern"), N("request", "used_binding_pattern")),
                       Eq(get(RENDER, "before"), sources(SOURCE)),
                       Eq(get(RENDER, "after"), get(get(EFFECT, "candidate"), "sources")),
                       Or(present(get(SOURCE, "files")),
                          Eq(get(at(get(RENDER, "after"), 0), "sha256"), get(EFFECT, "sha256"))))))
    reading = record(valid=valid, parent=original, effect=EFFECT, render=RENDER, state=state)
    return ZipWith(ORDER, ATTEMPTS, "phrase", "request", Let("test", Pick(trials), reading))


def choose_word():
    parent = get(at(V("all"), 0), "parent")
    winners = IndexedMap(V("first"), "row", "i", IfThenElse(Eq(get(V("row"), "state"), L("selected")), V("i"), L(None)))
    consistent = And(Eq(Count(ATTEMPTS), Count(ORDER)),
                     Eq(Count(MapSet(ATTEMPTS, "r", V("r"))), Count(ORDER)),
                     Eq(V("all"), {"type": "Reverse", "seq": V("all")}),
                     Not(Exists(V("all"), "row", Or(Not(get(V("row"), "valid")),
                                                    Not(Eq(get(V("row"), "parent"), parent))))))
    state = get(V("row"), "state")
    complete = In(state, Vec(L("selected"), L("ambiguous"), L("no_match"), L("already_satisfied")))
    blocked = FilterList(V("first"), "row", Not(complete))
    ambiguous = Exists(V("first"), "row", Eq(state, L("ambiguous")))
    status = choose((Not(consistent), L("inconsistent")),
                    (Eq(Count(get(parent, "failed")), L(0)), L("already_satisfied")),
                    (Exists(blocked, "row", Eq(state, L("single_suffices"))), L("single_suffices")),
                    (Gt(Count(blocked), L(0)), L("incomplete")),
                    (Or(ambiguous, Gt(Count(V("indices")), L(1))), L("ambiguous")),
                    (Eq(Count(V("indices")), L(0)), L("no_match")), default=L("selected"))
    selected = Eq(V("status"), L("selected"))
    index = at(V("indices"), 0)
    location = get(origin(at(ORDER, index)), "location")
    return bind(("all", observed()), ("first", Slice(V("all"), L(0), Count(get(PLAN, "words")))),
                ("indices", FilterList(winners, "i", present(V("i")))), ("status", status),
                record(status=V("status"), outcomes=MapList(V("first"), "row", get(V("row"), "state")),
                       chosen=IfThenElse(selected, index, L(None)),
                       location=IfThenElse(selected, location, get(PLAN, "location"))))


def rules(verified, roles, learned, fits, characters, understood, missing_roles, contained_layout, shift):
    match = [["agent", "issues_instruction", "utterance"]]
    patterns = FilterList(N("practice", "has_binding_pattern"), "pattern", verified())
    intact = And(Eq(A("utterance", "checker"), L(True)), Eq(A("utterance", "status"), L("selected")),
                 Eq(Count(MATCHES), L(1)), Eq(MATCHES, understood(WORDS)), Eq(Count(V("patterns")), L(1)),
                 Eq(A("utterance", "unit"), A("practice", "unit")))

    def rule(name, phase, result, *effects):
        where = And(Eq(A("utterance", "owner"), V("agent")), Eq(A("utterance", "word_phase"), L(phase)))
        return {"name": name, "match": match, "where": where,
                "effects": [["set_attr", "utterance", key, T(value)] for key, value in effects]
                           + [["set_attr", "utterance", "word_phase", result]]}

    def with_pattern(result):
        return bind(("practice", at(MATCHES, 0)), ("patterns", patterns), ("pattern", Pick(V("patterns"))), result)

    stale = record(status=L("stale"))
    inner = reached.read(WORDS, SOURCE, roles, learned, fits, lambda value: plain_word(value, characters),
                         missing_roles, contained_layout, shift)
    ordinary = plan(roles, learned, fits, characters, missing_roles)
    predict = IfThenElse(intact, IfThenElse(reached.WITHIN, inner, ordinary), stale)
    yield rule("binding_find_words", "observed", "planned",
               ("word_plan", with_pattern(predict)), ("word_evidence", with_pattern(EVIDENCE)), ("readings", L(None)))
    current = And(intact, Eq(EVIDENCE, A("utterance", "word_evidence")))
    locate = IfThenElse(And(current, Eq(get(PLAN, "status"), L("locate"))), localize(), stale)
    yield rule("binding_locate_word", "traced", "planned",
               ("word_plan", with_pattern(locate)), ("word_evidence", with_pattern(EVIDENCE)),
               ("coverage_readings", L(None)))
    decision = IfThenElse(Eq(get(PLAN, "status"), L("compare")), choose_word(), record(status=get(PLAN, "status")))
    yield rule("binding_check_words", "measured", "complete",
               ("completion", with_pattern(IfThenElse(current, decision, stale))),
               ("certificate", IfThenElse(present(COMPARISON), with_pattern(certificate()), L(None))), ("word_evidence", L(None)))
