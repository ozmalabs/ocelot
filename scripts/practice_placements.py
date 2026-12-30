"""Offline rules for comparing the effects of single edits and pairs."""
from scripts import practice_completion, practice_joint
from scripts.practice_checks import ANSWER, APPROVED, CONFIRMING, MARKED, RECEIPT, REPLY, files, names
from scripts.practice_effects import DOC, EFFECT, READINGS, alternatives, present, question
from scripts.practice_seed_lib import at, bind, choose, concat, get, record
from scripts.track_i_seed_lib import (
    A, And, Count, Eq, Exists, FilterList, Gt, IfThenElse, In, IndexedMap, L, Let, Lt, Lte,
    MapList, MapSet, Minus, Not, Or, SetT, T, Union, V, Vec, ZipWith,
)


PARENT = A("trial", "original")
OPTIONS = A("trial", "options")
GROUPS = A("trial", "groups")
PREVIOUS = A("trial", "singles")
PHASE = A("trial", "phase")
SEQUENCE = A("trial", "sequence")
PROOF = Vec(V("trial"), V("practice"), V("request"), V("pattern"), PARENT, DOC,
            A("request", "instruction"), ANSWER, SEQUENCE, OPTIONS, GROUPS, PREVIOUS, PHASE, practice_completion.CUE)


def offered():
    # Re-derive the prediction after learning from the accepted example.
    # A changed generalisation might not reproduce the example itself.
    exact = And(Eq(get(V("option"), "index"), MARKED),
                Eq(get(get(V("option"), "proposal"), "output"), get(APPROVED, "output")))
    return And(Not(present(SEQUENCE)), Eq(Count(REPLY), L(1)), Eq(A("request", "choice"), L("use")),
               Eq(A("request", "answered"), L(True)), Eq(A("request", "answered_index"), MARKED),
               present(MARKED), Exists(OPTIONS, "option", exact))


def pairs():
    index = get(V("first"), "index")
    other = get(V("second"), "index")
    later = FilterList(OPTIONS, "second", Gt(other, index))
    return {"type": "Fold", "source": OPTIONS, "var_name": "first", "acc_name": "groups",
            "init": Vec(), "body": concat(V("groups"), MapList(later, "second", Vec(index, other)))}


def complete(request_path):
    # Check the independently rendered tree and measured tree against
    # each other, including all of the files outside the chosen group.
    candidate = get(V("read"), "report")
    sources = get(candidate, "sources")
    parent = get(PARENT, "sources")
    path = get(V("file"), "path")
    changed = FilterList(sources, "file", Not(In(V("file"), parent)))
    expected = MapSet(V("group"), "index", request_path(V("index")))
    same = And(Eq(V("group"), get(V("read"), "group")),
               Eq(get(PARENT, "suite_sha256"), get(candidate, "suite_sha256")),
               Eq(sources, get(V("read"), "sources")),
               Eq(MapSet(sources, "file", path), MapSet(parent, "file", path)),
               Eq(MapSet(changed, "file", path), expected),
               Or(present(get(DOC, "files")), Eq(get(at(sources, 0), "sha256"), get(V("read"), "sha256"))),
               Eq(names(PARENT), names(candidate)))
    return And(Eq(Count(READINGS), Count(GROUPS)),
               Not(In(L(False), ZipWith(GROUPS, READINGS, "group", "read", same))))


def progress():
    # Only an explicitly staged preview can use partial results. A
    # larger count of fixed checks never outweighs a different gain.
    passed = get(get(V("read"), "report"), "passed")
    failed = get(get(V("read"), "report"), "failed")
    reduced = Lt(Count(failed), Count(get(PARENT, "failed")))
    kept = Not(Exists(get(PARENT, "passed"), "name", Not(In(V("name"), passed))))
    gains = FilterList(V("all_trials"), "read", And(reduced, kept))
    coverage = MapSet(passed, "p", V("p"))
    possible = {"type": "Fold", "source": V("gains"), "var_name": "read", "acc_name": "observed",
                "init": SetT(), "body": Union(V("observed"), coverage)}
    best = FilterList(V("gains"), "read", Eq(coverage, V("possible")))
    singles = FilterList(V("best"), "read", Eq(Count(get(V("read"), "group")), L(1)))
    return bind(("gains", gains), ("possible", possible), ("best", best), ("one", singles),
                record(winners=IfThenElse(Gt(Count(V("one")), L(0)), V("one"), V("best")),
                       missing=IfThenElse(Gt(Count(V("gains")), L(0)), L("incompatible"), L("no_progress"))))


def unchanged_outcomes(winner):
    # Only compare measured versions differing by one site. An omitted
    # change can have no effect alone and still matter in a pair.
    def failed(report):
        return MapSet(get(report, "failed"), "name", V("name"))

    site, group = V("site"), get(V("run"), "group")
    trials = V("all_trials")
    singles = FilterList(trials, "run", Eq(Count(group), L(1)))
    neighbours = FilterList(trials, "run", In(site, group))
    index = at(get(V("other"), "group"), 0)
    matching = FilterList(V("alone"), "other", And(In(index, group), Not(Eq(index, site))))
    prior = IfThenElse(Eq(Count(group), L(1)), PARENT, get(at(matching, 0), "report"))
    changed = Not(Eq(failed(get(V("run"), "report")), failed(prior)))
    unresolved = And(Not(In(site, get(winner, "group"))), Gt(Count(V("runs")), L(0)),
                     Not(Exists(V("runs"), "run", changed)))
    question = bind(("site", get(V("option"), "index")), ("runs", neighbours),
                    IfThenElse(unresolved, record(index=site, comparisons=Count(V("runs"))), L(None)))
    return Let("alone", singles, FilterList(MapList(OPTIONS, "option", question), "q", present(V("q"))))


def tested(rows):
    row = dict(group=get(V("r"), "group"), failed=get(get(V("r"), "report"), "failed"))
    summary = IfThenElse(present(get(DOC, "files")), record(**row, sources=get(V("r"), "sources")),
                         record(**row, sha256=get(V("r"), "sha256")))
    return MapList(rows, "r", summary)


def decline_changed_lesson(match, invalid, request_path):
    # The checker may be between the baseline and candidate, or
    # returning a measured group when its lesson ceases to be current.
    # Count the observations and finish with no proposal in either
    # case. Do not excuse malformed readings or a changed test suite.
    cue = practice_completion.CUE
    # A comparison must return a receipt. A direct completion
    # interrupted by withdrawing its evidence must stay interrupted.
    comparing = Let("utterance", cue, And(Eq(A("utterance", "owner"), V("agent")),
                                           present(A("utterance", "comparison")),
                                           Eq(A("utterance", "word_phase"), L("planned"))))
    starting = And(Not(present(PHASE)), Not(present(READINGS)), Eq(A("request", "status"), L("stale_pattern")))
    changed = And(In(PHASE, Vec(L("single"), L("pair"))), present(READINGS),
                  Eq(A("trial", "proof"), PROOF), complete(request_path))
    rows = IfThenElse(present(PHASE), tested(concat(PREVIOUS, READINGS)), Vec())
    declined = record(status=L("stale"), count=L(0), tested=rows, matches=Vec(), selected=Vec(),
                      unchanged_outcomes=Vec())
    return {
        "name": "binding_decline_changed_lesson", "match": match,
        "where": And(Not(present(EFFECT)), present(cue), Not(present(SEQUENCE)), present(PARENT),
                     Not(present(A("trial", "site_root"))), comparing, invalid,
                     Eq(MapSet(get(PARENT, "sources"), "f", V("f")), files()), Or(starting, changed)),
        "effects": [
            ["set_attr", "request", "effect", T(declined)],
            ["set_attr", "request", "answers", T(Vec())],
            ["set_attr", "request", "status", "stale_pattern"],
            ["set_attr", "trial", "phase", "done"],
            *(["set_attr", "trial", key, T(L(None))] for key in ("options", "groups", "proof", "singles", "readings")),
        ],
    }


def conclude():
    passed = Eq(Count(get(get(V("read"), "report"), "failed")), L(0))
    allowed = Or(Not(present(APPROVED)), In(MARKED, get(V("read"), "group")))
    passing = FilterList(READINGS, "read", And(passed, allowed))
    n = Count(V("winners"))
    first = at(V("winners"), 0)
    more = And(Eq(PHASE, L("single")), Gt(Count(OPTIONS), L(1)), Eq(Count(V("passing")), L(0)))
    partial = And(present(SEQUENCE), Not(more), Eq(Count(V("passing")), L(0)))
    cue = practice_completion.CUE
    required = Let("utterance", cue, present(get(get(practice_completion.PLAN, "region"), "members")))
    unnecessary = And(Eq(PHASE, L("single")), Gt(Count(V("passing")), L(0)), present(cue), required)
    choice = choose((unnecessary, record(winners=Vec(), missing=L("single_suffices"))),
                    (partial, progress()), default=record(winners=V("passing"), missing=L("no_match")))
    outcome = choose((Not(In(PHASE, Vec(L("single"), L("pair")))), PHASE),
                     (more, L("expand")),
                     (Eq(n, L(1)), L("selected")), (Gt(n, L(1)), L("ambiguous")),
                     default=get(V("choice"), "missing"))
    return bind(("all_trials", concat(PREVIOUS, READINGS)), ("passing", passing),
                ("choice", choice),
                ("winners", get(V("choice"), "winners")),
                record(status=outcome, count=Count(OPTIONS),
                       tested=tested(V("all_trials")),
                       unchanged_outcomes=IfThenElse(And(Eq(n, L(1)), Not(present(SEQUENCE))),
                                                     unchanged_outcomes(first), Vec()),
                       matches=MapList(V("winners"), "win", get(V("win"), "group")),
                       selected=IfThenElse(Eq(n, L(1)), get(first, "group"), Vec()),
                       candidate=IfThenElse(Eq(n, L(1)), get(first, "report"), L(None)),
                       sha256=IfThenElse(Eq(n, L(1)), get(first, "sha256"), L(None))))


def contrast(match, ready, request_path):
    # Bind both parsed expressions to a measured comparison. Treat each
    # reading as a fresh function trial, without any labelled answers.
    index = A("reading", "index")
    before, after = A("reading", "before"), A("reading", "after")
    path = A("reading", "path")
    original = record(path=path, sha256=get(before, "sha256"))
    revised = record(path=path, sha256=get(after, "sha256"))
    measured = And(Eq(get(V("run"), "group"), Vec(index)),
                   IfThenElse(present(get(DOC, "files")), In(revised, get(V("run"), "sources")),
                              Eq(get(V("run"), "sha256"), get(after, "sha256"))))
    eligible = And(ready, Not(present(SEQUENCE)), Eq(PHASE, L("done")),
                   Eq(A("request", "outcome"), L("preview")), Eq(get(EFFECT, "status"), L("selected")),
                   Eq(A("request", "receipt"), RECEIPT), Eq(A("reading", "owner"), V("agent")),
                   Exists(get(EFFECT, "unchanged_outcomes"), "m", Eq(get(V("m"), "index"), index)),
                   Eq(request_path(index), path), Eq(at(get(DOC, "lines"), index), A("reading", "line")),
                   In(original, files()), Exists(get(EFFECT, "tested"), "run", measured),
                   present(get(before, "frame")), Eq(get(before, "frame"), get(after, "frame")))
    ask = bind(("winners", Vec(before, after)), ("trial", V("reading")), ("q", question()),
               IfThenElse(present(V("q")),
                          record(probe=record(function=A("reading", "name"), inputs=get(V("q"), "inputs"),
                                              outputs=get(V("q"), "outputs"))), L(None)))
    return {
        "name": "binding_question_site",
        "match": [*match, ["request", "inspect_binding_site", "reading"]],
        "where": And(Not(present(A("reading", "inspected"))), eligible),
        "effects": [["set_attr", "reading", "question", T(ask)],
                    ["set_attr", "reading", "inspected", T(L(True))]],
    }


def reserved(answer):
    return And(Eq(get(answer, "status"), L("uncertain_exception")), Eq(get(answer, "reasons"), L("reserved")))


JOINT = And(present(SEQUENCE), Let("series", SEQUENCE, practice_joint.TOGETHER))


def confirmation_sites(request_path, possible):
    # A blocked occurrence can be the intended one even if another
    # occurrence passes every test. Require an explicit address within
    # this step's eligible alternatives. A blocked site is never offered.
    i = V("position")
    line, column = (at(get(DOC, key), i) for key in ("lines", "columns"))
    point = record(path=IfThenElse(practice_joint.MULTI, request_path(i), L(None)),
                   line=Minus(line, L(1)), column=Minus(column, L(1)))
    exact = And(present(at(get(DOC, "extents"), i)), present(line), present(column))
    option = Let("position", get(V("choice"), "index"), IfThenElse(exact,
                 record(index=i, confirmed=In(point, practice_joint.TARGETS)), L(None)))
    sites = FilterList(MapList(OPTIONS, "choice", option), "site", present(V("site")))
    candidate = at(A("request", "answers"), get(at(OPTIONS, 0), "index"))
    single = And(Eq(Count(OPTIONS), L(1)), Eq(get(candidate, "possible"), L(True)))
    protected = And(Gt(Count(OPTIONS), L(0)), Lte(Count(OPTIONS), L(10)),
                    Exists(A("request", "answers"), "answer", reserved(V("answer"))))
    needed = And(JOINT, Not(A("request", "overlap")), IfThenElse(possible, single, protected))
    return IfThenElse(needed, Let("series", SEQUENCE, sites), L(None))


def rules(match, ready, authorised, request_path, same_fields):
    yield contrast(match, ready, request_path)
    sources = get(PARENT, "sources")
    eligible = And(present(PARENT), Not(present(A("trial", "site_root"))), ready,
                   IfThenElse(present(SEQUENCE), authorised, L(True)),
                   Eq(MapSet(sources, "f", V("f")), files()))
    # An exact copy can earn a question on the failing parent. It
    # cannot enter the set of proposed versions until confirmed.
    offer = And(Eq(get(V("answer"), "status"), L("review_site")),
                Eq(get(get(V("answer"), "option"), "check"), record(test=V("trial"), parent=PARENT)))
    ask = And(Eq(A("request", "status"), L("need_distinct_examples")),
              Eq(Count(FilterList(A("request", "answers"), "answer", offer)), L(1)))
    sites = A("trial", "confirmation_sites")
    confirmed = Or(Exists(sites, "site", Eq(get(V("site"), "confirmed"), L(True))),
                   practice_completion.proposed_peer(OPTIONS, same_fields))
    possible = Gt(Count(A("request", "possible_results")), L(0))
    phase = choose(
        (Eq(Count(get(PARENT, "failed")), L(0)), L("already_satisfied")),
        (ask, L("needs_confirmation")),
        (Not(Eq(A("request", "status"), L("supported"))), L("unsupported")),
        (Or(A("request", "overlap"), And(Or(possible, present(sites)), Not(confirmed))), L("review_scope")),
        (And(CONFIRMING, Not(offered())), L("approval_unavailable")),
        (Not(practice_completion.within_estimate(OPTIONS)), L("changed_evidence")),
        (Eq(Count(OPTIONS), L(0)), L("no_alternative")),
        (Gt(Count(OPTIONS), L(10)), L("too_many")),
        (JOINT, L("sample")),
        default=L("single"))
    singles = practice_completion.groups_to_test(MapList(OPTIONS, "o", Vec(get(V("o"), "index"))))
    yield {
        "name": "binding_plan_placements", "match": match,
        "where": And(Not(present(PHASE)), eligible, Not(present(READINGS))),
        "effects": [
            ["set_attr", "trial", "options", T(practice_completion.regional_options(alternatives(inside=False)))],
            ["set_attr", "trial", "confirmation_sites", T(confirmation_sites(request_path, possible))],
            ["set_attr", "trial", "phase", T(phase)],
            ["set_attr", "trial", "groups", T(IfThenElse(In(PHASE, Vec(L("single"), L("sample"))), singles, Vec()))],
            ["set_attr", "trial", "singles", T(Vec())],
            ["set_attr", "trial", "proof", T(PROOF)],
            ["set_attr", "trial", "readings", T(IfThenElse(Gt(Count(GROUPS), L(0)), L(None), Vec()))],
        ],
    }
    # No pair inherits the successes of either member. Request real
    # results for all pairs, including those with no useful singleton.
    expand = Eq(get(EFFECT, "status"), L("expand"))
    chosen = Eq(get(V("option"), "index"), V("i"))
    proposal = get(at(FilterList(OPTIONS, "option", chosen), 0), "proposal")
    # If a contained change could not even be tested, keep the reasons
    # for the instructor. A checked question carries no prediction.
    explain = And(Eq(get(DOC, "within"), L(True)), Eq(PHASE, L("no_alternative")),
                  In(get(V("answer"), "status"),
                     SetT(L("uncertain_scope"), L("multiple_sites"), L("uncertain_exception"))))
    selected = IndexedMap(A("request", "answers"), "answer", "i", choose(
        (In(V("i"), get(EFFECT, "selected")), proposal),
        (And(Eq(PHASE, L("review_scope")), Exists(sites, "site", Eq(get(V("site"), "index"), V("i")))),
         record(status=L("select_site"))),
        (And(JOINT, reserved(V("answer"))), V("answer")),
        (And(Eq(PHASE, L("needs_confirmation")), offer), V("answer")), (explain, V("answer")),
        default=record(status=L("outside_pattern"))))
    yield {
        "name": "binding_check_placements", "match": match,
        "where": And(Not(present(EFFECT)), present(READINGS), eligible, Eq(A("trial", "proof"), PROOF),
                     complete(request_path)),
        "effects": [
            ["set_attr", "request", "effect", T(IfThenElse(Eq(PHASE, L("sample")), practice_joint.sample(), conclude()))],
            ["set_attr", "request", "answers", T(IfThenElse(expand, A("request", "answers"), selected))],
            ["set_attr", "trial", "singles", T(IfThenElse(expand, READINGS, L(None)))],
            ["set_attr", "trial", "phase", T(IfThenElse(expand, L("pair"), L("done")))],
            ["set_attr", "trial", "groups", T(IfThenElse(expand, practice_completion.groups_to_test(pairs()), Vec()))],
            ["set_attr", "trial", "options", T(IfThenElse(expand, OPTIONS, L(None)))],
            ["set_attr", "trial", "proof", T(IfThenElse(expand, PROOF, L(None)))],
            ["set_attr", "trial", "readings", T(L(None))],
            ["set_attr", "request", "effect", T(IfThenElse(expand, L(None), EFFECT))],
        ],
    }
