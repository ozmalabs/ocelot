"""Offline rules for checking two independently taught placements as one edit."""
from scripts import practice_checks as feedback
from scripts.practice_effects import present
from scripts.practice_seed_lib import at, bind, choose, concat, get, record
from scripts.track_i_seed_lib import (
    A, And, Count, Eq, Exists, FilterList, Gt, IfThenElse, In, L, Let, Lte, MapList, N, Not, Or,
    Pick, T, V, Vec, ZipWith,
)


TOGETHER = Eq(A("series", "together"), L(True))
READINGS = A("series", "joint_readings")
HISTORY = A("series", "history")
COMMAND = A("series", "command")


def sample():
    # One row per measured placement. This step cannot emit any patch.
    readings = A("trial", "readings")
    measured = record(group=get(V("r"), "group"), sha256=get(V("r"), "sha256"),
                      failed=get(get(V("r"), "report"), "failed"), span=get(V("r"), "span"))
    return record(status=L("sampled"), count=Count(readings), tested=MapList(readings, "r", measured),
                  matches=Vec(), selected=Vec(), candidate=L(None), sha256=L(None))


def pair(left, right):
    def part(item):
        return record(sha256=get(item, "sha256"), span=get(item, "span"), index=at(get(item, "group"), 0))

    return record(left=part(left), right=part(right))


def combinations():
    # The intervals cover complete original lines. Do not resolve
    # overlap, including two insertions at the same boundary.
    left, right = V("a"), V("b")
    a, b = get(left, "span"), get(right, "span")
    disjoint = And(present(a), present(b), Not(Eq(at(a, 0), at(b, 0))),
                   Or(Lte(at(a, 1), at(b, 0)), Lte(at(b, 1), at(a, 0))))
    partners = FilterList(V("second_set"), "b", disjoint)
    pairs = MapList(partners, "b", pair(left, right))
    return {"type": "Fold", "source": V("first_set"), "var_name": "a", "acc_name": "joined_pairs",
            "init": Vec(), "body": concat(V("joined_pairs"), pairs)}


def trial_set(i):
    return get(get(at(HISTORY, i), "sample"), "tested")


def plan():
    solved = Exists(concat(V("first_set"), V("second_set")), "r", Eq(Count(get(V("r"), "failed")), L(0)))
    return bind(("first_set", trial_set(0)), ("second_set", trial_set(1)), ("pairs", combinations()),
                choose((Not(Eq(Count(HISTORY), L(2))), record(op=L("stale"))),
                       (solved, record(op=L("unnecessary"))),
                       (Eq(Count(V("pairs")), L(0)), record(op=L("overlap"))),
                       default=record(op=L("combine"), pairs=V("pairs"))))


def judge():
    row, pair = V("reading"), V("pair")
    report = get(row, "report")
    after, parent = get(row, "sha256"), A("trial", "original")
    valid = And(Eq(get(row, "pair"), pair),
                Eq(Count(get(report, "sources")), L(1)),
                Eq(at(get(report, "sources"), 0), record(path=A("series", "path"), sha256=after)),
                Not(In(after, Vec(A("series", "before"), get(get(pair, "left"), "sha256"),
                                  get(get(pair, "right"), "sha256")))),
                Eq(get(report, "suite_sha256"), get(parent, "suite_sha256")),
                Eq(feedback.names(report), feedback.names(parent)))
    requested = get(V("plan"), "pairs")
    complete = And(Eq(get(V("plan"), "op"), L("combine")), Eq(Count(requested), Count(READINGS)),
                   Not(In(L(False), ZipWith(requested, READINGS, "pair", "reading", valid))))
    wins = FilterList(READINGS, "reading", Eq(Count(get(report, "failed")), L(0)))
    single = record(op=L("confirm"), pair=get(V("winner"), "pair"), after=get(V("winner"), "sha256"),
                    candidate=get(V("winner"), "report"))
    return bind(("first", get(at(HISTORY, 0), "request")), ("trial", Pick(N("first", "checks_effect"))),
                ("matches", wins), ("winner", at(V("matches"), 0)),
                choose((Not(complete), record(op=L("changed_observations"))),
                       (Gt(Count(V("matches")), L(1)), record(op=L("ambiguous"))),
                       (present(V("winner")), single), default=record(op=L("no_match"))))


def command():
    return Let("plan", plan(), IfThenElse(present(READINGS), judge(), V("plan")))


def rule(match, pending, next_command):
    # As with individual placements, require the exact requested set.
    # Keep all observations so a changed losing trial also invalidates
    # the final confirmation.
    return {
        "name": "binding_test_joint", "match": match,
        "where": And(pending, TOGETHER, Eq(get(COMMAND, "op"), L("combine")), present(READINGS),
                     Not(present(A("series", "confirmation"))), Not(present(A("series", "checked_together")))),
        "effects": [
            ["set_attr", "series", "checked_together", T(READINGS)],
            ["set_attr", "series", "command", T(IfThenElse(Eq(COMMAND, plan()), next_command, record(op=L("stale"))))],
            ["set_attr", "series", "pending", False],
        ],
    }
