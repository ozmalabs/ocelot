"""Offline graph rules for jointly testing collection functions in one file."""
from scripts import practice_function_checks as testing
from scripts.practice_seed_lib import at, choose, get, record
from scripts.track_i_seed_lib import (
    A, And, Append, Count, Eq, Exists, Gt, IfThenElse, In, IndexedMap, L, Let, MapList, MapSet, N,
    Not, Sort, T, Times, V, Vec,
)


GROUPED = Not(Eq(A("trial", "group"), L(None)))
GROUP = [["agent", "checks_functions", "group"]]
MEMBERS = A("group", "members")
ATTACHED = N("group", "checks_member")
ORIGINAL = A("group", "site")
CHECKS = A("group", "checks")
STATUS = get(CHECKS, "status")


def all_members(condition):
    return Not(Exists(MEMBERS, "member", Not(condition)))


def owned():
    here = A("member", "site")
    registered = And(Eq(A("owner", "owner"), V("agent")), In(V("owner"), N("agent", "practises_function")),
                     In(V("member"), N("owner", "function_trial")), Eq(A("owner", "current"), L(None)))
    return And(Gt(Count(MEMBERS), L(1)), Not(Gt(Count(MEMBERS), L(4))),
               Eq(Count(MEMBERS), Count(ATTACHED)), Eq(MapSet(MEMBERS, "member", V("member")), ATTACHED),
               all_members(And(Eq(A("member", "group"), V("group")), Eq(A("member", "owner"), V("agent")),
                               Eq(at(MEMBERS, A("member", "position")), V("member")),
                               Eq(get(here, "sha256"), get(ORIGINAL, "sha256")),
                               Eq(get(here, "path"), get(ORIGINAL, "path")),
                               Let("owner", A("member", "study"), registered))))


def combinations(collect_all):
    # Keep full vectors of expressions. A change may have no visible
    # effect until one of its companions also changes.
    items = get(get(A("member", "selection"), "experiments"), "items")
    longer = record(inline=Append(get(V("prefix"), "inline"), get(V("item"), "inline")),
                    positions=Append(get(V("prefix"), "positions"), V("n")))
    step = collect_all(V("vectors"), "prefix", IndexedMap(items, "item", "n", longer))
    return {"type": "Fold", "source": MEMBERS, "var_name": "member", "acc_name": "vectors",
            "init": Vec(record(inline=Vec(), positions=Vec())), "body": step}


def evidence():
    return Vec(MEMBERS, ORIGINAL, A("group", "selection"), A("group", "plan"),
               MapList(MEMBERS, "trial", testing.evidence()))


def proposed():
    return get(get(A("group", "selection"), "experiments"), "items")


def surviving():
    # More than one combination can retain the same expression here.
    position = at(get(at(proposed(), V("index")), "positions"), A("trial", "position"))
    values = MapSet(get(CHECKS, "surviving"), "index", position)
    return Sort(MapList(values, "value", V("value")))


def member_checks():
    return record(group=V("group"), status=STATUS, surviving=surviving(),
                  suite_sha256=get(CHECKS, "suite_sha256"), runs=get(CHECKS, "runs"),
                  outcomes=get(CHECKS, "outcomes"))


def group_rule(name, phase, following, assignments, *extra):
    return {
        "name": name, "match": GROUP,
        "where": And(Eq(A("group", "owner"), V("agent")), Eq(A("group", "phase"), L(phase)), *extra),
        "effects": [["set_attr", "group", k, T(v)] for k, v in assignments] + [["set_attr", "group", "phase", following]],
    }


def rules(rule, match, menu, collect_all, bound, valid_stamp, passed):
    size = {"type": "Fold", "source": MEMBERS, "var_name": "member", "acc_name": "size", "init": L(1),
            "body": Times(V("size"), get(A("member", "search"), "matches"))}
    count = A("group", "count")
    ready = all_members(And(Eq(A("member", "input_status"), L("ready")),
                            Gt(get(A("member", "search"), "matches"), L(0))))
    within = And(Gt(count, L(0)), Not(Gt(count, L(8))))
    yield group_rule("function_group_plan", "supplied", "checking", [
        ("count", IfThenElse(And(owned(), ready), size, L(0))),
        ("selection", IfThenElse(within, record(experiments=record(items=combinations(collect_all))), L(None))),
        ("plan", IfThenElse(within, Let("trial", V("group"), testing.plan()), Vec())),
        ("check_evidence", evidence()),
    ], all_members(Eq(A("member", "phase"), L("grouped"))))

    unchanged = And(owned(), Eq(A("group", "check_evidence"), evidence()))
    decision = choose(
        (Not(unchanged), record(status=L("stale"), runs=L(0))),
        (Eq(count, L(0)), record(status=L("unresolved"), runs=L(0))),
        (Not(within), record(status=L("too_many"), runs=L(0))),
        default=Let("trial", V("group"), testing.assess(grouped=True)))
    winner = at(proposed(), at(get(CHECKS, "surviving"), 0))
    reading = Vec(MEMBERS, ORIGINAL, count, CHECKS, A("group", "winner"))
    yield group_rule("function_group_compare", "measured", "decided", [
        ("checks", decision),
        ("winner", IfThenElse(Eq(STATUS, L("selected")), get(winner, "inline"), L(None))),
        ("reading", reading), ("runs", L(None)), ("plan", L(None)), ("check_evidence", L(None)),
    ])

    edges = [*match, *GROUP, ["group", "checks_member", "trial"]]
    attached = And(Eq(A("group", "owner"), V("agent")), Eq(A("trial", "group"), V("group")))
    member = rule("function_group_choose", "grouped", "searched", [
        ("trial", "checks", member_checks()),
        ("trial", "input_status", IfThenElse(In(STATUS, Vec(L("selected"), L("ambiguous"))),
                                             A("trial", "input_status"), L("failed_checks"))),
        ("trial", "selection", testing.resolve(menu)),
        ("trial", "search", get(A("trial", "selection"), "search")),
    ], attached, Eq(A("group", "phase"), L("decided")))
    member["match"] = edges
    yield member

    # The ordinary reader must verify every component, including a
    # companion that will not change. Delay adoption until all are done.
    expression = at(A("group", "winner"), A("member", "position"))
    checked = And(Eq(A("member", "status"), L("draft")), Eq(A("member", "file_status"), L("preview")),
                  Eq(A("member", "replacement"), expression), Eq(A("member", "inline"), expression),
                  Eq(A("member", "collection_stamp"), valid_stamp("member")),
                  Let("owner", A("member", "study"), bound("owner", "member")))
    selected = Eq(STATUS, L("selected"))
    accepted = And(selected, owned(), Eq(A("group", "reading"), reading), all_members(checked))
    # Do not rewrite a module that already satisfies both the examples
    # and the suite, even when the sole match uses a different spelling.
    satisfied = And(all_members(passed(A("member", "baseline"))), Not(Let("trial", V("group"), testing.improved())))
    published = A("group", "accepted")
    yield group_rule("function_group_release", "decided", "complete", [
        ("accepted", accepted),
        ("status", choose((published, L("draft")), (selected, L("unverified")), default=STATUS)),
        ("file_status", choose((Not(published), L("withheld")), (satisfied, L("unchanged")), default=L("preview"))),
        ("replacements", IfThenElse(Eq(A("group", "file_status"), L("preview")), A("group", "winner"), L(None))),
        ("lessons", IfThenElse(published, MapList(MEMBERS, "member", A("member", "study")), Vec())),
        ("questions", MapList(MEMBERS, "member", A("member", "question"))),
        ("selection", L(None)), ("winner", L(None)), ("reading", L(None)),
    ], all_members(Eq(A("member", "phase"), L("complete"))))

    publish = rule("function_group_remember", "complete", "complete", [
        ("study", "current", V("trial")),
        ("trial", "adopted", L(True)),
    ], attached, Eq(A("group", "phase"), L("complete")), published,
       In(V("study"), A("group", "lessons")), Eq(A("trial", "adopted"), L(None)),
       Eq(A("study", "current"), L(None)))
    publish["match"] = edges
    yield publish
