"""Use a failed and a successful attempt as weak evidence for order in a new experiment."""
from scripts.practice_effects import present
from scripts.practice_seed_lib import at, bind, concat, get, record
from scripts.track_i_seed_lib import (
    A, And, Count, Eq, Exists, FilterList, Gt, IfThenElse, In, IndexedMap, L, Let, MapSet,
    Minus, N, Not, Or, Sort, T, V, Vec,
)


OBSERVED = A("series", "observed_order")
RECALLED = A("series", "recalled_order")
PREFERENCES = A("series", "preferences")


def observations():
    # X was blocked. Y changed the file. X then worked. Only a
    # consecutive triple isolates exactly one intervening change.
    history, steps = A("series", "history"), A("series", "steps")
    blocked = at(history, Minus(V("i"), L(2)))
    enabled = at(history, Minus(V("i"), L(1)))
    succeeded = V("completed")
    first = get(at(steps, get(enabled, "index")), "lesson")
    second = get(at(steps, get(succeeded, "index")), "lesson")
    reason = get(blocked, "status")
    witnessed = And(Gt(V("i"), L(1)), Eq(get(blocked, "index"), get(succeeded, "index")),
                    In(reason, Vec(L("no_progress"), L("no_alternative"))),
                    Eq(get(enabled, "status"), L("selected")), Eq(get(succeeded, "status"), L("selected")),
                    Not(Eq(first, second)))
    claim = record(first=first, second=second, outcome=reason, attempt=V("i"), sequence=V("series"))
    triples = IndexedMap(history, "completed", "i", IfThenElse(witnessed, claim, L(None)))
    return FilterList(triples, "triple", present(V("triple")))


def recall(confirmed, prior_command, rejected):
    # A valid historical receipt alone cannot show that the examples
    # still support the same actions. Recheck the previous trajectory.
    valid = And(Eq(A("series", "owner"), V("agent")), Eq(A("series", "outcome"), L("preview")),
                Eq(A("series", "confirmed"), confirmed), Eq(OBSERVED, observations()),
                Eq(A("series", "receipt"), Vec(confirmed, A("series", "rendered"))),
                Eq(Count(rejected), L(0)), Eq(get(prior_command, "op"), L("confirm")))
    usable = And(Gt(Count(A("request", "observed_order")), L(0)), Let("series", V("request"), valid))
    candidates = FilterList(Sort(N("agent", "checks_sequence")), "request", usable)
    all_cues = {"type": "Fold", "source": candidates, "var_name": "past", "acc_name": "observations",
                "init": Vec(), "body": concat(V("observations"), A("past", "observed_order"))}
    first, second = get(V("cue"), "first"), get(V("cue"), "second")

    def once(lesson):
        occurrences = FilterList(A("series", "steps"), "s", Eq(get(V("s"), "lesson"), lesson))
        return Eq(Count(occurrences), L(1))

    opposite = Exists(V("available"), "other", And(Eq(first, get(V("other"), "second")),
                                                    Eq(second, get(V("other"), "first"))))
    return bind(("available", FilterList(all_cues, "cue", And(once(first), once(second)))),
                FilterList(V("available"), "cue", Not(opposite)))


def prefer(ready):
    # A preference cannot remove a choice. With conflicting or cyclic
    # evidence fall back to the supplied order of still available steps.
    ids = MapSet(V("options"), "s", get(V("s"), "lesson"))
    wait = Exists(PREFERENCES, "cue", And(Eq(get(V("cue"), "second"), get(V("s"), "lesson")),
                                          In(get(V("cue"), "first"), V("ids"))))
    early = FilterList(V("options"), "s", Not(wait))
    return bind(("options", ready), ("ids", ids), ("first", at(early, 0)),
                IfThenElse(present(V("first")), V("first"), at(V("options"), 0)))


def rules(match, pending, ready, resolved, confirmed, prior_command, rejected):
    yield {
        "name": "binding_observe_order", "match": match,
        "where": And(Not(present(OBSERVED)), Eq(A("series", "owner"), V("agent")),
                     Eq(A("series", "reorder"), L(True)), Eq(A("series", "outcome"), L("preview")),
                     present(A("series", "receipt")), Eq(A("series", "confirmed"), confirmed)),
        "effects": [["set_attr", "series", "observed_order", T(observations())]],
    }
    # Consult live evidence on entry and again when the final run arrives.
    yield {
        "name": "binding_recall_order", "match": match,
        "where": And(pending, Eq(A("series", "reorder"), L(True)), Not(present(RECALLED)), ready,
                     Or(Not(present(A("series", "command"))), present(A("series", "confirmation")))),
        "effects": [
            ["set_attr", "series", "steps", T(resolved)],
            ["set_attr", "series", "recalled_order", T(recall(confirmed, prior_command, rejected))],
        ],
    }
