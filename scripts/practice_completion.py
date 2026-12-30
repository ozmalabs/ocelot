"""Offline rules for one missing word in an otherwise understood edit."""
from scripts.practice_checks import EFFECT, RECEIPT, RENDER, present
from scripts.practice_seed_lib import at, bind, choose, concat, get, record
from scripts.track_i_seed_lib import (
    A, And, Count, Eq, Exists, FilterList, Gt, IfThenElse, In, IndexedMap, L, Let,
    Lte, MapList, MapSet, N, Not, Or, Pick, Slice, Sort, T, V, Vec, ZipWith,
)


WORDS = A("utterance", "instruction")
MATCHES = A("utterance", "matches")
SOURCE = A("utterance", "source")
PLAN = A("utterance", "word_plan")
ORDER = get(PLAN, "order")
ATTEMPTS = A("utterance", "attempts")


def substitute(index, text):
    return IndexedMap(WORDS, "part", "i", IfThenElse(Eq(V("i"), index), Vec(L("word"), text), V("part")))


def vocabulary(fits, characters):
    # Read the same role on other instances of the input shape. In a
    # phrase like "copy A from B to C", vary B while retaining A. A
    # different receiver with the same syntactic shape cannot supply C.
    fields = get(V("reading"), "fields")
    donor = at(at(V("case"), V("column")), 1)
    alphabet = L("abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ_0123456789")
    allowed = Gt({"type": "StrCount", "text": alphabet, "sub": V("character")}, L(0))
    plain = And(Gt(Count(V("value")), L(0)), Lte(Count(V("value")), L(128)),
                Not(Exists(characters(V("value")), "character", Not(allowed))))
    combined = concat(substitute(V("carrier"), V("value")), V("case"))
    aligned = Let("combined", combined, fits(get(V("reading"), "groups"), get(V("reading"), "subject")))
    wanted = Not(Eq(V("value"), at(at(WORDS, V("carrier")), 1)))
    inspect = bind(("case", fields), ("value", donor),
                   IfThenElse(And(wanted, plain, aligned), V("value"), L(None)))
    return MapList(A("utterance", "readings"), "reading", inspect)


def plan(roles, learned, fits, characters):
    # A single output position must have displaced one known input.
    # Infer both roles from the learned bindings, never the word order.
    inputs, outputs = get(V("role"), "inputs"), get(V("role"), "outputs")
    index = get(V("role"), "index")
    hole = And(Eq(at(at(WORDS, index), 1), L("?")), Eq(Count(inputs), L(0)), Eq(Count(outputs), L(1)))
    source = And(Eq(inputs, get(V("hole"), "outputs")), Eq(Count(outputs), L(0)))
    aligned = And(Eq(Count(V("holes")), L(1)), Eq(Count(V("sources")), L(1)),
                  Not(present(learned("span"))), Not(present(learned("enclosing"))))
    phrases = MapList(V("options"), "value", substitute(V("gap"), V("value")))
    forward = V("forward")
    order = concat(forward, {"type": "Reverse", "seq": forward})
    status = choose((Eq(Count(V("options")), L(0)), L("no_word")),
                    (Gt(Count(V("options")), L(4)), L("too_many_words")), default=L("compare"))
    unique = MapSet(FilterList(V("observed"), "w", present(V("w"))), "w", V("w"))
    locations = IndexedMap(V("observed"), "name", "i", IfThenElse(Eq(V("name"), V("value")), V("i"), L(None)))
    donors = MapList(V("forward"), "phrase", Let("value", at(at(V("phrase"), V("gap")), 1),
                     FilterList(locations, "i", present(V("i")))))
    scan = bind(
        ("column", at(get(V("hole"), "outputs"), 0)), ("gap", get(V("hole"), "index")),
        ("carrier", get(at(V("sources"), 0), "index")), ("observed", vocabulary(fits, characters)),
        ("options", Sort(MapList(unique, "w", V("w")))),
        ("state", status), ("forward", IfThenElse(Eq(V("state"), L("compare")), phrases, Vec())),
        record(status=V("state"), index=V("gap"), input=V("carrier"), count=Count(V("options")),
               words=IfThenElse(Eq(V("state"), L("compare")), V("options"), Vec()), donors=donors, order=order))
    return bind(("roles", roles()), ("holes", FilterList(V("roles"), "role", hole)),
                ("hole", at(V("holes"), 0)), ("sources", FilterList(V("roles"), "role", source)),
                IfThenElse(aligned, scan, record(status=L("unsupported_word"))))


EVIDENCE = Vec(V("practice"), V("pattern"), A("pattern", "seal"), WORDS, SOURCE, PLAN)
CUE = A("trial", "word_cue")


def proposed_peer(options, same_fields):
    # The same spelling elsewhere normally raises a scope question.
    # Here that occurrence is the evidence for a possible missing word.
    # Permit testing a single placement only when *every* such peer
    # supplied this exact word and is the entire predicted result.
    words = A("request", "instruction")
    i = at(FilterList(IndexedMap(get(PLAN, "words"), "word", "i",
                  IfThenElse(Eq(at(at(words, get(PLAN, "index")), 1), V("word")), V("i"), L(None))),
                  "i", present(V("i"))), 0)
    output = get(get(at(options, 0), "proposal"), "output")
    peers = A("request", "possible_results")
    peer = And(In(V("p"), V("locations")), same_fields(at(A("request", "cases"), V("p")), output))
    approval = And(In(V("utterance"), N("agent", "issues_instruction")), Eq(A("utterance", "owner"), V("agent")),
                   Eq(A("utterance", "word_phase"), L("planned")), Eq(A("utterance", "word_evidence"), EVIDENCE),
                   Eq(Count(options), L(1)), Gt(Count(peers), L(0)), In(words, ORDER),
                   Eq(at(get(A("trial", "original"), "sources"), 0), SOURCE),
                   Let("locations", at(get(PLAN, "donors"), i), Not(Exists(peers, "p", Not(peer)))))
    return And(present(CUE), Let("utterance", CUE, approval))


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
                Eq(Count(get(original, "sources")), L(1)),
                Eq(at(get(original, "sources"), 0), SOURCE),
                present(state),
                Or(Not(Eq(state, L("selected"))),
                   And(Eq(A("request", "outcome"), L("preview")), Eq(A("request", "receipt"), RECEIPT),
                       Eq(Count(N("request", "used_binding_pattern")), L(1)),
                       In(V("pattern"), N("request", "used_binding_pattern")),
                       Eq(get(at(get(RENDER, "after"), 0), "sha256"), get(EFFECT, "sha256")))))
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
                    (Gt(Count(blocked), L(0)), L("incomplete")),
                    (Or(ambiguous, Gt(Count(V("indices")), L(1))), L("ambiguous")),
                    (Eq(Count(V("indices")), L(0)), L("no_match")), default=L("selected"))
    return bind(("all", observed()), ("first", Slice(V("all"), L(0), Count(get(PLAN, "words")))),
                ("indices", FilterList(winners, "i", present(V("i")))), ("status", status),
                record(status=V("status"), outcomes=MapList(V("first"), "row", get(V("row"), "state")),
                       chosen=IfThenElse(Eq(V("status"), L("selected")), at(V("indices"), 0), L(None))))


def rules(verified, roles, learned, fits, characters, understood):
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
    predict = IfThenElse(intact, plan(roles, learned, fits, characters), stale)
    yield rule("binding_find_words", "observed", "planned",
               ("word_plan", with_pattern(predict)), ("word_evidence", with_pattern(EVIDENCE)), ("readings", L(None)))
    current = And(intact, Eq(EVIDENCE, A("utterance", "word_evidence")))
    decision = IfThenElse(Eq(get(PLAN, "status"), L("compare")), choose_word(), record(status=get(PLAN, "status")))
    yield rule("binding_check_words", "measured", "complete",
               ("completion", with_pattern(IfThenElse(current, decision, stale))), ("word_evidence", L(None)))
