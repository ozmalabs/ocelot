"""Author a graph experiment over a supplied order of lessons and one suite."""
from scripts import practice_checks as feedback
from scripts.practice_effects import DOC, EFFECT, present
from scripts.practice_placements import PARENT, SEQUENCE
from scripts.practice_seed_lib import at, bind, choose, get, record
from scripts.track_i_seed_lib import (
    A, And, Append, Count, Eq, FilterList, Gt, IfThenElse, In, IndexedMap, L,
    Let, Lt, MapList, Minus, N, Not, Pick, T, V, Vec,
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
SPEC = Vec(V("series"), V("agent"), PATH, BEFORE, INPUTS, STEPS)
CONFIRMED = Vec(SPEC, HISTORY, FINAL, COMMAND)
MATCH = [["agent", "checks_sequence", "series"]]
PENDING = And(Eq(A("series", "owner"), V("agent")), Eq(A("series", "pending"), L(True)))


def resolve(understood):
    step = V("supplied")
    explicit, words = get(step, "lesson"), get(step, "instruction")
    alternatives = IfThenElse(present(explicit), Vec(explicit), understood(words))
    count = Count(V("choices"))
    status = choose((Eq(count, L(0)), L("unknown_instruction")),
                    (Gt(count, L(1)), L("ambiguous_instruction")), default=L("selected"))
    return IndexedMap(INPUTS, "supplied", "i", Let("choices", alternatives,
        record(index=V("i"), status=status, choices=V("choices"), instruction=words,
               lesson=IfThenElse(Eq(count, L(1)), at(V("choices"), 0), L(None)))))


def requested(step, before):
    return And(Eq(get(step, "lesson"), V("practice")), Eq(get(step, "instruction"), A("request", "instruction")),
               Eq(get(DOC, "path"), PATH), Eq(get(DOC, "sha256"), before))


def authorised():
    # Ordinary requests can never use the partial selection criterion.
    return Let("series", SEQUENCE, And(
        In(V("series"), N("agent", "checks_sequence")), Eq(A("series", "owner"), V("agent")),
        Eq(A("series", "spec"), SPEC), Eq(get(COMMAND, "op"), L("measure")),
        Eq(get(COMMAND, "index"), TOTAL), Eq(get(COMMAND, "step"), at(STEPS, TOTAL)),
        requested(get(COMMAND, "step"), get(COMMAND, "before"))))


def previous():
    return get(at(HISTORY, Minus(V("ordinal"), L(1))), "request")


def inspect(live):
    # Validate the entire chain again, including at confirmation time.
    step = at(STEPS, V("ordinal"))
    first = Eq(V("ordinal"), L(0))
    before = IfThenElse(first, BEFORE, get(A("prior", "effect"), "sha256"))
    same = IfThenElse(first, L(True), Eq(PARENT, get(A("prior", "effect"), "candidate")))
    relevant = And(In(V("practice"), N("agent", "practises_binding")),
                   In(V("request"), N("practice", "binding_request")), Eq(SEQUENCE, V("series")),
                   requested(step, before), live)
    candidate = get(EFFECT, "candidate")
    valid = And(Eq(A("request", "outcome"), L("preview")),
                Eq(A("request", "receipt"), feedback.RECEIPT),
                Eq(feedback.BEFORE, get(PARENT, "sources")), Eq(feedback.AFTER, get(candidate, "sources")),
                Eq(get(EFFECT, "sha256"), get(V("row"), "after")),
                Eq(get(at(feedback.AFTER, 0), "sha256"), get(V("row"), "after")),
                Lt(Count(get(candidate, "failed")), Count(get(PARENT, "failed"))),
                Eq(Count(get(feedback.compare(PARENT, candidate), "regressed")), L(0)))
    result = choose((Not(relevant), L("stale")), (Not(same), L("changed_observations")),
                    (Not(Eq(get(EFFECT, "status"), L("selected"))), get(EFFECT, "status")),
                    (Gt(Count(feedback.refutations()), L(0)), L("refuted")),
                    (Not(valid), L("unconfirmed")), default=L("ok"))
    return bind(("request", get(V("row"), "request")), ("practice", A("request", "lesson")),
                ("pattern", Pick(N("request", "used_binding_pattern"))),
                ("trial", Pick(N("request", "checks_effect"))),
                ("prior", IfThenElse(first, L(None), previous())), result)


def op(name, **fields):
    return record(op=L(name), **fields)


def next_command(live):
    last = get(at(HISTORY, Minus(TOTAL, L(1))), "request")
    tested = IndexedMap(HISTORY, "row", "ordinal", inspect(live))
    start = Eq(TOTAL, L(0))
    more = Lt(TOTAL, Count(STEPS))
    current = IfThenElse(start, BEFORE, get(A("last", "effect"), "sha256"))
    done = And(Not(start), Eq(Count(get(get(A("last", "effect"), "candidate"), "failed")), L(0)))
    measure = op("measure", step=at(STEPS, TOTAL), index=TOTAL, before=current)
    unresolved = FilterList(STEPS, "s", Not(present(get(V("s"), "lesson"))))
    return bind(("last", IfThenElse(start, L(None), last)),
                ("unknown", at(unresolved, 0)),
                ("errors", FilterList(tested, "state", Not(Eq(V("state"), L("ok"))))),
                choose((Not(Eq(A("series", "spec"), SPEC)), op("stale")),
                       (present(V("unknown")), record(op=get(V("unknown"), "status"), step=V("unknown"))),
                       (Gt(Count(V("errors")), L(0)), record(op=at(V("errors"), 0))),
                       (And(done, more), op("unused_lessons")), (more, measure),
                       (Not(done), op("incomplete")), (Eq(current, BEFORE), op("unchanged")),
                       default=op("confirm", after=current)))


def rules(live, understood, ready):
    # Commands are graph data. The adapter sends back only version
    # observations and request references, never scores or choices.
    yield {
        "name": "binding_advance_sequence", "match": MATCH,
        "where": And(PENDING, ready, Not(present(FINAL)), IfThenElse(present(COMMAND),
                     And(Eq(get(COMMAND, "op"), L("measure")), present(REPLY)),
                     And(Not(present(REPLY)), Eq(TOTAL, L(0)), Not(present(A("series", "spec")))))),
        "effects": [
            ["set_attr", "series", "steps", T(resolve(understood))],
            ["set_attr", "series", "spec", T(IfThenElse(present(COMMAND), A("series", "spec"), SPEC))],
            ["set_attr", "series", "history", T(IfThenElse(present(REPLY), Append(HISTORY, REPLY), HISTORY))],
            ["set_attr", "series", "reply", T(L(None))],
            ["set_attr", "series", "command", T(next_command(live))],
            ["set_attr", "series", "pending", False],
        ],
    }
    valid = And(Eq(COMMAND, next_command(live)), Eq(STEPS, resolve(understood)),
                Eq(FINAL, get(A("last", "effect"), "candidate")),
                Eq(Count(get(FINAL, "failed")), L(0)))
    confirmed = op("preview", after=get(COMMAND, "after"), comparison=feedback.compare(PARENT, FINAL))
    verdict = bind(("first", get(at(HISTORY, 0), "request")), ("trial", Pick(N("first", "checks_effect"))),
                   ("last", get(at(HISTORY, Minus(TOTAL, L(1))), "request")),
                   IfThenElse(valid, confirmed, op("unconfirmed")))
    yield {
        "name": "binding_confirm_sequence", "match": MATCH,
        "where": And(PENDING, present(FINAL), Eq(get(COMMAND, "op"), L("confirm")), Not(present(REPLY))),
        "effects": [
            ["set_attr", "series", "command", T(verdict)],
            ["set_attr", "series", "confirmed", T(IfThenElse(Eq(get(COMMAND, "op"), L("preview")),
                                                            CONFIRMED, L(None)))],
            ["set_attr", "series", "pending", False],
        ],
    }
    yield from review()


def review():
    # A check of the combined file need not identify the faulty step.
    # Keep this memory separate from judgements about each lesson.
    match = [["agent", "checks_sequence", "request"]]

    def matches(rows, pin):
        return And(Eq(Count(rows), L(1)), Eq(at(rows, 0), record(path=PATH, sha256=pin)))

    actual = And(Eq(A("series", "owner"), V("agent")), Eq(get(COMMAND, "op"), L("preview")),
                 Eq(A("series", "confirmed"), CONFIRMED), matches(feedback.BEFORE, BEFORE),
                 matches(feedback.AFTER, get(COMMAND, "after")))
    current = Let("series", V("request"), actual)
    receipt = Vec(A("request", "confirmed"), feedback.RENDER)
    step = V("meaning")
    meanings = MapList(A("request", "steps"), "meaning",
                       Vec(get(step, "lesson"), get(step, "instruction")))
    memory = N("agent", "remembers_sequence")
    known = feedback.refutations(memory, Eq(A("prior", "meanings"), meanings))
    yield {
        "name": "binding_sequence_readback", "match": match,
        "where": And(present(feedback.RENDER), Not(present(A("request", "receipt"))), current,
                     present(get(feedback.RENDER, "patch_sha256"))),
        "effects": feedback.readback(receipt, known),
    }
    issued = And(current, Eq(A("request", "outcome"), L("preview")))
    yield from feedback.assessment("binding_sequence", match, issued, receipt, dict(meanings=T(meanings)),
                                   "agent", "remembers_sequence")
