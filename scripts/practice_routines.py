"""Author graph rules for naming a recurring sequence of checked edits."""
from scripts import practice_sequences as sequence
from scripts.practice_effects import present
from scripts.practice_seed_lib import at, bind, choose, concat, get, record
from scripts.track_i_seed_lib import (
    A, And, Append, Count, Covers, Eq, Exists, FilterList, Gt, IfThenElse, In,
    IndexedMap, L, Let, MapList, MapSet, N, Not, Or, Plus, Slice, Sort, Sum, T, V, Vec,
)


OFFER = A("routine", "offer")
EXAMPLES = A("routine", "examples")
RELATION = A("routine", "relation")
STATUS = A("routine", "status")
ACCEPTED = Eq(A("routine", "response"), L("accepted"))
SEAL = Vec(V("routine"), V("agent"), EXAMPLES, RELATION, STATUS)
WORDS = get(sequence.QUERY, "instruction")
NAMED = get(sequence.QUERY, "routine")


def demonstration(instruction):
    # Keep the successful order, including when a retry changed it.
    steps = MapList(get(sequence.COMMAND, "order"), "position", at(sequence.STEPS, V("position")))
    words = get(V("action"), "instruction")
    layout = MapList(V("actions"), "action", record(lesson=get(V("action"), "lesson"),
                     width=IfThenElse(present(words), Count(words), L(0))))
    all_words = {"type": "Fold", "source": V("actions"), "var_name": "action", "acc_name": "seen",
                 "init": Vec(), "body": IfThenElse(present(words), concat(V("seen"), words), V("seen"))}
    # Renames, duplicates and untouched context are not new demonstrations.
    # A change in only one file still has the original single-file identity.
    changed = FilterList(sequence.BEFORE, "file", Not(In(V("file"), get(sequence.FINAL, "sources"))))
    contents = Sort(MapSet(changed, "file", get(V("file"), "sha256")))
    identity = Let("contents", contents, IfThenElse(Eq(Count(V("contents")), L(1)),
                                                   at(V("contents"), 0), V("contents")))
    source = IfThenElse(sequence.joint.MULTI, identity, sequence.BEFORE)
    return Let("actions", steps, record(request=V("series"), source=source,
               layout=record(together=sequence.joint.TOGETHER, steps=layout, width=Count(instruction)),
               before=instruction, after=all_words))


def stale(live, samples):
    # A failed review invalidates the demonstration. A later offer
    # must not make obsolete evidence appear current again.
    _, rejected = sequence.reviews_of_sequence()
    valid = And(In(V("request"), N("agent", "checks_sequence")), Not(present(sequence.QUERY)),
                sequence.supported(live, rejected), Eq(V("sample"), demonstration(get(V("sample"), "before"))))
    current = bind(("request", get(V("sample"), "request")), ("series", V("request")), valid)
    tampered = And(Or(Gt(Count(EXAMPLES), L(0)), present(A("routine", "seal"))),
                   Not(Eq(SEAL, A("routine", "seal"))))
    return Or(tampered, Exists(samples, "sample", Not(current)))


def fit(induced):
    sources = MapSet(EXAMPLES, "sample", get(V("sample"), "source"))
    layouts = MapSet(EXAMPLES, "sample", get(V("sample"), "layout"))
    return choose(
        (Gt(Count(layouts), L(1)), record(reason=L("inconsistent_layout"))),
        (Not(Gt(Count(sources), L(1))), record(reason=L("need_examples"))),
        default=Let("training", EXAMPLES, induced))


def matches(words, disagreements):
    before = get(RELATION, "before")
    return And(Eq(Count(before), Count(words)), Covers(before, words),
               Eq(Count(disagreements(words)), L(0)))


def replay(constant, unbound, render, disagreements, same_fields):
    words = get(V("sample"), "before")
    copied = Exists(get(RELATION, "routes"), "route", In(V("index"), V("route")))
    unused = IndexedMap(get(RELATION, "before"), "word", "index",
                        And(Not(constant(V("word"))), Not(copied)))
    correct = And(matches(words, disagreements), same_fields(render(words), get(V("sample"), "after")))
    return Let("pattern", V("routine"), choose(
        (present(get(RELATION, "reason")), get(RELATION, "reason")),
        (unbound(RELATION), L("unbound_output")),
        (In(L(True), unused), L("unexplained_word")),
        (Exists(EXAMPLES, "sample", Not(correct)), L("replay_failed")),
        default=L("supported")))


def teach(live, ready, induced, check):
    request = get(OFFER, "request")
    proposed = Append(EXAMPLES, Let("series", request, demonstration(get(OFFER, "instruction"))))
    duplicate = Exists(EXAMPLES, "sample", Eq(get(V("sample"), "request"), request))
    response = choose((duplicate, L("duplicate")), (Gt(Count(EXAMPLES), L(63)), L("full")),
                      (stale(live, proposed), L("unconfirmed")), default=L("accepted"))
    return {
        "name": "binding_teach_routine", "match": [["agent", "practises_sequence", "routine"]],
        "where": And(present(OFFER), Eq(A("routine", "owner"), V("agent")), ready),
        "effects": [
            ["set_attr", "routine", "response", T(response)],
            ["set_attr", "routine", "examples", T(IfThenElse(ACCEPTED, proposed, EXAMPLES))],
            ["set_attr", "routine", "relation", T(IfThenElse(ACCEPTED, fit(induced), RELATION))],
            ["set_attr", "routine", "status", T(IfThenElse(ACCEPTED, check, STATUS))],
            ["set_attr", "routine", "seal", T(IfThenElse(ACCEPTED, SEAL, A("routine", "seal")))],
            ["set_attr", "routine", "offer", T(L(None))],
        ],
    }


def instructions(render):
    steps = get(V("layout"), "steps")
    offset = Sum(Slice(steps, L(0), V("i")), "previous_step", get(V("previous_step"), "width"))
    width = get(V("action"), "width")
    part = Let("offset", offset, Slice(V("words"), V("offset"), Plus(V("offset"), width)))
    inputs = IndexedMap(steps, "action", "i", record(lesson=get(V("action"), "lesson"),
                        instruction=IfThenElse(Gt(width, L(0)), part, L(None))))
    return Let("words", render(WORDS), inputs)


def matching(words, disagreements, named=None):
    requested = L(True) if named is None else Or(Not(present(named)), Eq(named, V("routine")))
    candidate = And(Eq(A("routine", "owner"), V("agent")), requested,
                    Eq(STATUS, L("supported")), Let("pattern", V("routine"), matches(words, disagreements)))
    return FilterList(Sort(N("agent", "practises_sequence")), "routine", candidate)


def recall(live, render, disagreements):
    choices = matching(WORDS, disagreements, NAMED)
    text = get(V("input"), "instruction")
    size = Sum(text, "word", Plus(Count(at(V("word"), 1)), L(1)))
    too_long = Exists(V("inputs"), "input", And(present(text), Gt(size, L(1025))))
    learned = bind(("pattern", V("routine")), ("layout", get(at(EXAMPLES, 0), "layout")),
                   ("inputs", instructions(render)), IfThenElse(too_long, record(status=L("instruction_too_long")),
                   record(status=L("selected"), routine=V("routine"), evidence=SEAL, inputs=V("inputs"),
                          together=get(V("layout"), "together"))))
    selected = Let("routine", at(V("choices"), 0), IfThenElse(stale(live, EXAMPLES), record(status=L("stale")), learned))
    return Let("choices", choices, choose(
        (Eq(Count(V("choices")), L(0)), record(status=L("unknown_instruction"))),
        (Gt(Count(V("choices")), L(1)), record(status=L("ambiguous_instruction"), choices=V("choices"))),
        default=selected))


def rules(live, ready, induced, constant, unbound, render, disagreements, same_fields):
    yield teach(live, ready, induced, replay(constant, unbound, render, disagreements, same_fields))
    query, expansion, found = sequence.QUERY, sequence.EXPANSION, sequence.RECALLED_ROUTINE
    active = And(sequence.PENDING, present(query), Not(sequence.REORDER))
    yield {
        "name": "binding_recall_routine", "match": sequence.MATCH,
        "where": And(active, ready, Not(present(found)), Or(Not(present(expansion)), present(sequence.FINAL))),
        "effects": [["set_attr", "series", "recalled_routine", T(recall(live, render, disagreements))]],
    }
    success = Eq(get(expansion, "status"), L("selected"))
    yield {
        "name": "binding_expand_routine", "match": sequence.MATCH,
        "where": And(active, present(found), Not(present(expansion)), Not(present(sequence.COMMAND))),
        "effects": [
            ["set_attr", "series", "expansion", T(found)],
            ["set_attr", "series", "recalled_routine", T(L(None))],
            ["set_attr", "series", "inputs", T(IfThenElse(success, get(expansion, "inputs"), Vec()))],
            ["set_attr", "series", "together", T(Eq(get(expansion, "together"), L(True)))],
            ["set_attr", "series", "steps", T(Vec())],
            ["set_attr", "series", "command", T(IfThenElse(success, L(None), record(op=get(expansion, "status"))))],
            ["set_attr", "series", "pending", T(success)],
        ],
    }
