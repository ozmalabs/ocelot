"""Author a graph experiment over a supplied order of lessons and one suite."""
from scripts import practice_checks as feedback, practice_joint as joint, practice_order
from scripts.practice_effects import DOC, EFFECT, present
from scripts.practice_order import PREFERENCES, RECALLED
from scripts.practice_placements import PARENT, SEQUENCE
from scripts.practice_seed_lib import at, bind, choose, get, record
from scripts.track_i_seed_lib import (
    A, And, Append, Count, Eq, Exists, FilterList, Gt, IfThenElse, In, IndexedMap, L,
    Let, Lt, MapList, MapSet, Minus, N, Not, Or, Pick, Slice, T, V, Vec,
)


PATH = A("series", "path")
BEFORE = A("series", "before")
INPUTS = A("series", "inputs")
STEPS = A("series", "steps")
HISTORY = A("series", "history")
TOTAL = Count(HISTORY)
COMMAND = A("series", "command")
REPLY = A("series", "reply")
FINAL = A("series", "confirmation")
REORDER = Eq(A("series", "reorder"), L(True))
QUERY = A("series", "query")
EXPANSION = A("series", "expansion")
RECALLED_ROUTINE = A("series", "recalled_routine")
VIEWS = A("series", "views")
REQUEST = Vec(V("series"), V("agent"), PATH, BEFORE, INPUTS, STEPS, REORDER, PREFERENCES, joint.TOGETHER)
BASE = IfThenElse(present(joint.TARGETS), Append(REQUEST, joint.TARGETS), REQUEST)
ORDERED = IfThenElse(present(VIEWS), Append(BASE, VIEWS), BASE)
SPEC = IfThenElse(present(QUERY), Vec(ORDERED, QUERY, EXPANSION), ORDERED)
CONFIRMED = Vec(SPEC, HISTORY, FINAL, COMMAND, joint.evidence())
MATCH = [["agent", "checks_sequence", "series"]]
PENDING = And(Eq(A("series", "owner"), V("agent")), Eq(A("series", "pending"), L(True)))


def reading(examples):
    # One file may offer several grammars. Compare the observed role
    # paths, not the words in the lesson or the name of the section.
    role = {"type": "Split", "text": at(V("cell"), 0), "sep": L("/")}
    match = Let("role", role, And(Gt(Count(V("role")), L(1)), Eq(at(V("role"), 0), at(V("view"), 0))))

    def typed(key):
        cells = A("example", key)
        return And(Gt(Count(cells), L(0)), Not(Exists(cells, "cell", Not(match))))

    complete = And(Gt(Count(examples), L(0)),
                   Not(Exists(examples, "example", Not(And(typed("before"), typed("after"))))))
    return Let("fits", FilterList(VIEWS, "view", complete),
               IfThenElse(Eq(Count(V("fits")), L(1)), at(V("fits"), 0), L(None)))


def resolve(understood):
    step = V("supplied")
    explicit, words = get(step, "lesson"), get(step, "instruction")
    alternatives = IfThenElse(present(explicit), Vec(explicit), understood(words))
    count = Count(V("choices"))
    # A reviewed site confirms the local change. Only the original
    # demonstrations say how to find such a site in another document.
    examples = V("examples")
    isolated = Eq(A("ex", "isolate"), L(True))
    scope = choose(
        (Exists(examples, "ex", And(isolated, Not(Eq(get(A("ex", "frame"), "valid"), L(True))))),
         L("invalid_frame")),
        (And(V("within"), Exists(examples, "ex", Eq(A("ex", "isolate"), L(False)))),
         L("ambiguous_scope")),
        (And(present(VIEWS), Not(present(V("view")))), L("unresolved_reading")), default=L("selected"))
    decision = bind(("examples", N("chosen", "binding_example")),
                    ("within", Exists(examples, "ex", isolated)),
                    ("view", IfThenElse(present(VIEWS), reading(examples), L(None))),
                    record(within=V("within"), status=scope, view=V("view")))
    status = choose((Eq(count, L(0)), L("unknown_instruction")),
                    (Gt(count, L(1)), L("ambiguous_instruction")), default=get(V("scope"), "status"))
    fields = dict(index=V("i"), status=V("status"), choices=V("choices"), instruction=words,
                  within=Eq(get(V("scope"), "within"), L(True)),
                  lesson=IfThenElse(Eq(V("status"), L("selected")), V("chosen"), L(None)))
    return IndexedMap(INPUTS, "supplied", "i", bind(
        ("choices", alternatives), ("chosen", IfThenElse(Eq(count, L(1)), at(V("choices"), 0), L(None))),
        ("scope", IfThenElse(present(V("chosen")), decision, L(None))), ("status", status),
        IfThenElse(present(VIEWS), record(**fields, view=get(V("scope"), "view")), record(**fields))))


def requested(step, before):
    return And(Eq(get(step, "lesson"), V("practice")), Eq(get(step, "instruction"), A("request", "instruction")),
               Eq(get(step, "within"), Eq(A("request", "within"), L(True))),
               Eq(get(step, "within"), Eq(get(DOC, "within"), L(True))),
               Eq(get(step, "view"), get(DOC, "view")),
               IfThenElse(joint.MULTI,
                          And(Gt(Count(before), L(1)), Eq(Count(get(DOC, "files")), Count(before)),
                              Eq(feedback.files(), MapSet(before, "file", V("file"))),
                              Eq(get(PARENT, "sources"), before)),
                          And(Eq(get(DOC, "path"), PATH), Eq(get(DOC, "sha256"), before))))


def completed(history):
    return FilterList(history, "entry", Eq(get(V("entry"), "status"), L("selected")))


def schedule(history, current):
    # A successful change starts a new round. A postponed instruction
    # cannot be tried twice on the same bytes. Keep the teacher's priority.
    used = MapSet(completed(history), "entry", get(V("entry"), "index"))
    tried = FilterList(history, "entry", Eq(get(V("entry"), "after"), current))
    blocked = MapSet(tried, "entry", get(V("entry"), "index"))
    index = get(V("item"), "index")
    remaining = FilterList(STEPS, "item", Not(In(index, V("used"))))
    ready = FilterList(V("remaining"), "item", Not(In(index, V("blocked"))))
    return bind(("used", used), ("blocked", blocked), ("remaining", remaining),
                record(step=practice_order.prefer(ready), more=Gt(Count(V("remaining")), L(0))))


def next_step(history, current):
    return IfThenElse(REORDER, get(schedule(history, current), "step"), at(STEPS, Count(history)))


def authorised():
    # Ordinary requests can never use the partial selection criterion.
    return Let("series", SEQUENCE, And(
        In(V("series"), N("agent", "checks_sequence")), Eq(A("series", "owner"), V("agent")),
        Eq(A("series", "spec"), SPEC), Eq(get(COMMAND, "op"), L("measure")),
        Eq(get(COMMAND, "index"), TOTAL), Eq(get(COMMAND, "step"), next_step(HISTORY, get(COMMAND, "before"))),
        requested(get(COMMAND, "step"), get(COMMAND, "before"))))


def previous():
    return at(HISTORY, Minus(V("ordinal"), L(1)))


def inspect(live):
    # Validate the entire chain again, including at confirmation time.
    first = Eq(V("ordinal"), L(0))
    before = IfThenElse(first, BEFORE, get(previous(), "after"))
    step = at(STEPS, get(V("row"), "index"))
    prior_result = get(A("prior", "effect"), "candidate")
    previous_tests = IfThenElse(present(prior_result), prior_result,
                                Let("last_trial", Pick(N("prior", "checks_effect")), A("last_trial", "original")))
    same = IfThenElse(first, L(True), Eq(PARENT, previous_tests))
    status = get(EFFECT, "status")
    relevant = And(In(V("practice"), N("agent", "practises_binding")),
                   In(V("request"), N("practice", "binding_request")), Eq(SEQUENCE, V("series")),
                   Eq(status, get(V("row"), "status")),
                   Eq(step, next_step(Slice(HISTORY, L(0), V("ordinal")), before)),
                   requested(step, before), live)
    candidate = get(EFFECT, "candidate")
    valid = And(Eq(A("request", "outcome"), L("preview")),
                Eq(A("request", "receipt"), feedback.RECEIPT),
                Eq(feedback.BEFORE, get(PARENT, "sources")), Eq(feedback.AFTER, get(candidate, "sources")),
                IfThenElse(joint.MULTI, Eq(feedback.AFTER, get(V("row"), "after")),
                           And(Eq(get(EFFECT, "sha256"), get(V("row"), "after")),
                               Eq(get(at(feedback.AFTER, 0), "sha256"), get(V("row"), "after")))),
                Lt(Count(get(candidate, "failed")), Count(get(PARENT, "failed"))),
                Eq(Count(get(feedback.compare(PARENT, candidate), "regressed")), L(0)))
    postponed = And(REORDER, In(status, Vec(L("no_progress"), L("no_alternative"), L("ambiguous"), L("incompatible"))),
                    Eq(before, get(V("row"), "after")), Not(present(A("request", "receipt"))),
                    Eq(Count(A("request", "predictions")), L(0)))
    sampled = And(Eq(status, L("sampled")), Eq(get(V("row"), "sample"), EFFECT), Eq(before, BEFORE),
                  Eq(before, get(V("row"), "after")), Not(present(A("request", "receipt"))),
                  Eq(Count(A("request", "predictions")), L(0)))
    result = choose((Not(relevant), L("stale")), (Not(same), L("changed_observations")),
                    (And(joint.TOGETHER, sampled), L("ok")),
                    (And(joint.TOGETHER, In(status, Vec(L("sampled"), L("selected")))), L("stale")),
                    (postponed, L("ok")), (Not(Eq(status, L("selected"))), status),
                    (Gt(Count(feedback.refutations()), L(0)), L("refuted")),
                    (Not(valid), L("unconfirmed")), default=L("ok"))
    return bind(("request", get(V("row"), "request")), ("practice", A("request", "lesson")),
                ("pattern", Pick(N("request", "used_binding_pattern"))),
                ("trial", Pick(N("request", "checks_effect"))),
                ("prior", IfThenElse(first, L(None), get(previous(), "request"))), result)


def op(name, **fields):
    return record(op=L(name), **fields)


def next_command(live):
    last = get(at(HISTORY, Minus(TOTAL, L(1))), "request")
    tested = IndexedMap(HISTORY, "row", "ordinal", inspect(live))
    start = Eq(TOTAL, L(0))
    current = IfThenElse(start, BEFORE, get(at(HISTORY, Minus(TOTAL, L(1))), "after"))
    candidate = get(A("last", "effect"), "candidate")
    done = And(present(candidate), Eq(Count(get(candidate, "failed")), L(0)))
    step, more = get(V("schedule"), "step"), get(V("schedule"), "more")
    measure = op("measure", step=step, index=TOTAL, before=current)
    unresolved = FilterList(STEPS, "s", Not(present(get(V("s"), "lesson"))))
    return bind(("last", IfThenElse(start, L(None), last)),
                ("schedule", IfThenElse(REORDER, schedule(HISTORY, current),
                                         record(step=at(STEPS, TOTAL), more=Lt(TOTAL, Count(STEPS))))),
                ("unknown", at(unresolved, 0)),
                ("errors", FilterList(tested, "state", Not(Eq(V("state"), L("ok"))))),
                choose((Not(Eq(A("series", "spec"), SPEC)), op("stale")),
                       (And(present(joint.TARGETS), Not(joint.TOGETHER)), op("joint_required")),
                       (present(V("unknown")), record(op=get(V("unknown"), "status"), step=V("unknown"))),
                       (Gt(Count(V("errors")), L(0)), record(op=at(V("errors"), 0))),
                       (And(done, more), op("unused_lessons")), (present(step), measure),
                       (more, op("blocked")),
                       (joint.TOGETHER, joint.command()),
                       (Not(done), op("incomplete")), (Eq(current, BEFORE), op("unchanged")),
                       default=op("confirm", after=current)))


def applied_order():
    return MapList(IfThenElse(joint.TOGETHER, HISTORY, completed(HISTORY)), "entry", get(V("entry"), "index"))


def supported(live, rejected):
    # Share the evidence check between learning an order and naming a routine.
    return And(Not(present(joint.TARGETS)), Eq(A("series", "owner"), V("agent")),
               Eq(A("series", "outcome"), L("preview")),
               Eq(A("series", "confirmed"), CONFIRMED), Eq(get(COMMAND, "order"), applied_order()),
               Eq(A("series", "receipt"), Vec(CONFIRMED, A("series", "rendered"))),
               Eq(Count(rejected), L(0)), Eq(get(next_command(live), "op"), L("confirm")))


def rules(live, understood, ready):
    # Commands are graph data. The adapter sends back only version
    # observations and request references, never scores or choices.
    meanings, rejected = reviews_of_sequence()
    yield from practice_order.rules(MATCH, PENDING, ready, resolve(understood), CONFIRMED, supported(live, rejected))
    yield joint.rule(MATCH, PENDING, next_command(live))
    observation = Let("attempt", get(REPLY, "request"),
                      record(request=V("attempt"), index=get(get(COMMAND, "step"), "index"),
                             sample=IfThenElse(joint.TOGETHER, A("attempt", "effect"), L(None)),
                             status=get(A("attempt", "effect"), "status"), after=get(REPLY, "after")))
    yield {
        "name": "binding_advance_sequence", "match": MATCH,
        "where": And(PENDING, ready, Not(present(FINAL)), Or(Not(present(QUERY)), present(EXPANSION)),
                     Or(Not(REORDER), present(COMMAND), present(RECALLED)),
                     Or(Not(joint.TOGETHER), And(Not(REORDER), Eq(Count(INPUTS), L(2)),
                                              Not(present(joint.READINGS)), Not(present(joint.MORE)),
                                              Not(present(joint.REQUESTED)))),
                     IfThenElse(present(COMMAND),
                     And(Eq(get(COMMAND, "op"), L("measure")), present(REPLY)),
                     And(Not(present(REPLY)), Eq(TOTAL, L(0)), Not(present(A("series", "spec")))))),
        "effects": [
            ["set_attr", "series", "steps", T(resolve(understood))],
            ["set_attr", "series", "received_sites", T(joint.TARGETS)],
            ["set_attr", "series", "preferences", T(IfThenElse(present(COMMAND), PREFERENCES, RECALLED))],
            ["set_attr", "series", "recalled_order", T(L(None))],
            ["set_attr", "series", "spec", T(IfThenElse(present(COMMAND), A("series", "spec"), SPEC))],
            ["set_attr", "series", "history", T(IfThenElse(present(REPLY), Append(HISTORY, observation), HISTORY))],
            ["set_attr", "series", "reply", T(L(None))],
            ["set_attr", "series", "command", T(next_command(live))],
            ["set_attr", "series", "pending", False],
        ],
    }
    valid = And(Eq(RECALLED_ROUTINE, EXPANSION),
                Eq(COMMAND, next_command(live)), Eq(STEPS, resolve(understood)), Eq(PREFERENCES, RECALLED),
                Eq(FINAL, IfThenElse(joint.TOGETHER, get(COMMAND, "candidate"), get(A("last", "effect"), "candidate"))),
                Eq(joint.evidence(), A("series", "checked_together")),
                Eq(Count(get(FINAL, "failed")), L(0)))
    confirmed = op("preview", after=get(COMMAND, "after"), order=applied_order(), comparison=feedback.compare(PARENT, FINAL),
                   pair=get(COMMAND, "pair"), unchanged_outcomes=IfThenElse(
                       joint.TOGETHER, joint.unchanged(PARENT, get(COMMAND, "pair")), Vec()))
    verdict = bind(("first", get(at(HISTORY, 0), "request")), ("trial", Pick(N("first", "checks_effect"))),
                   ("last", get(at(HISTORY, Minus(TOTAL, L(1))), "request")),
                   IfThenElse(valid, confirmed, op("unconfirmed")))
    yield {
        "name": "binding_confirm_sequence", "match": MATCH,
        "where": And(PENDING, present(FINAL), Eq(get(COMMAND, "op"), L("confirm")), Not(present(REPLY)),
                     Or(Not(REORDER), present(RECALLED)), Or(Not(present(QUERY)), present(RECALLED_ROUTINE))),
        "effects": [
            ["set_attr", "series", "command", T(verdict)],
            ["set_attr", "series", "confirmed", T(IfThenElse(Eq(get(COMMAND, "op"), L("preview")),
                                                            CONFIRMED, L(None)))],
            ["set_attr", "series", "pending", False],
        ],
    }
    yield from review(meanings, rejected)


def reviews_of_sequence():
    step = at(A("request", "steps"), V("position"))
    meanings = MapList(get(A("request", "command"), "order"), "position",
                       Vec(get(step, "lesson"), get(step, "instruction")))
    memory = N("agent", "remembers_sequence")
    # Swapping the two inputs to a joint measurement leaves the
    # reviewed behaviour unchanged when both versions still match.
    prior = A("prior", "meanings")
    reverse = And(Eq(Count(meanings), L(2)), Eq(Count(prior), L(2)),
                  Or(Eq(A("request", "together"), L(True)), Eq(A("prior", "together"), L(True))),
                  Eq(at(prior, 0), at(meanings, 1)), Eq(at(prior, 1), at(meanings, 0)))
    return meanings, feedback.refutations(memory, Or(Eq(prior, meanings), reverse))


def review(meanings, known):
    # A check of the combined file need not identify the faulty step.
    # Keep this memory separate from judgements about each lesson.
    match = [["agent", "checks_sequence", "request"]]

    def matches(rows, pin):
        return IfThenElse(joint.MULTI, Eq(rows, pin),
                          And(Eq(Count(rows), L(1)), Eq(at(rows, 0), record(path=PATH, sha256=pin))))

    actual = And(Eq(A("series", "owner"), V("agent")), Eq(get(COMMAND, "op"), L("preview")),
                 Eq(A("series", "confirmed"), CONFIRMED), matches(feedback.BEFORE, BEFORE),
                 matches(feedback.AFTER, get(COMMAND, "after")))
    current = Let("series", V("request"), actual)
    receipt = Vec(A("request", "confirmed"), feedback.RENDER)
    yield {
        "name": "binding_sequence_readback", "match": match,
        "where": And(present(feedback.RENDER), Not(present(A("request", "receipt"))), current,
                     present(get(feedback.RENDER, "patch_sha256"))),
        "effects": feedback.readback(receipt, known),
    }
    issued = And(current, Eq(A("request", "outcome"), L("preview")))
    evidence = dict(meanings=T(meanings), together=T(A("request", "together")))
    yield from feedback.assessment("binding_sequence", match, issued, receipt, evidence, "agent", "remembers_sequence")
