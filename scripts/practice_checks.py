"""Offline rules for comparing observed outcomes and remembering disproved changes."""
from scripts.practice_seed_lib import at, bind, choose, get, record
from scripts.practice_effects import EFFECT, TESTING
from scripts.track_i_seed_lib import (
    A, And, Count, Eq, Exists, FilterList, Gt, IfThenElse, In, L, MapList, MapSet, N,
    Not, Or, Pick, SetT, Sort, T, Union, V, Vec,
)


def present(value):
    return Not(Eq(value, L(None)))


def files():
    doc = A("request", "document")
    many = get(doc, "files")
    rows = IfThenElse(present(many), many, Vec(doc))
    return MapSet(rows, "f", record(path=get(V("f"), "path"), sha256=get(V("f"), "sha256")))


def failing_parent(name):
    """Only a fresh observation on the entire document can support an exact-copy question."""
    tests = N(name, "checks_effect")
    parent = A("test", "original")
    live = And(Eq(Count(tests), L(1)), Eq(A(name, "testing"), L(True)),
               Eq(A("test", "owner"), V("agent")), Not(present(A("test", "sequence"))),
               Not(present(A("test", "site_root"))), Gt(Count(get(parent, "failed")), L(0)),
               Eq(MapSet(get(parent, "sources"), "f", V("f")), files()))
    return bind(("test", Pick(tests)), IfThenElse(live, record(test=V("test"), parent=parent), L(None)))


def same_parent():
    # A changed outcome on the parent can invalidate a question even
    # if the test file, code and names still have the same digests.
    check = get(A("previous", "question"), "check")
    return Or(Not(present(check)), And(
        Eq(check, failing_parent("previous")),
        Or(Eq(A("request", "choice"), L("keep")),
           Eq(get(check, "parent"), get(failing_parent("request"), "parent")))))


RENDER = A("request", "rendered")
OFFER = A("request", "reported")
PARENT, CANDIDATE = (get(OFFER, k) for k in ("parent", "candidate"))
APPROVED = A("request", "approved_example")
MARKED = get(APPROVED, "index")
REPLY = N("request", "answers_binding")
CONFIRMING = Or(present(APPROVED), Gt(Count(REPLY), L(0)), present(A("request", "choice")))
ANSWER = Vec(APPROVED, REPLY, A("request", "choice"), A("request", "answered"), A("request", "answered_index"))
_RENDERED = Vec(V("request"), V("practice"), V("pattern"), V("agent"), RENDER,
                A("request", "instruction"), A("request", "runs"), A("request", "finding"), EFFECT)
RECEIPT = IfThenElse(present(APPROVED), Vec(_RENDERED, ANSWER), _RENDERED)
BEFORE = get(RENDER, "before")
AFTER = get(RENDER, "after")


def names(report):
    return Union(MapSet(get(report, "passed"), "n", V("n")), MapSet(get(report, "failed"), "n", V("n")))


def compatible():
    # The original observations must account for every run used in
    # choosing the edit, even if all the remaining checks now pass.
    run = get(V("run"), "name")
    failed = get(A("request", "finding"), "failed")
    expected = IfThenElse(In(run, failed), get(PARENT, "failed"), get(PARENT, "passed"))
    return And(Eq(get(PARENT, "sources"), BEFORE), Eq(get(CANDIDATE, "sources"), AFTER),
               Eq(get(PARENT, "suite_sha256"), get(CANDIDATE, "suite_sha256")),
               Eq(names(PARENT), names(CANDIDATE)),
               Not(Exists(A("request", "runs"), "run", Not(In(run, expected)))))


def compare(parent=PARENT, candidate=CANDIDATE):
    def retain(original, observed):
        return FilterList(get(parent, original), "n", In(V("n"), get(candidate, observed)))

    return bind(
        ("fixed", retain("failed", "passed")), ("lost", retain("passed", "failed")),
        ("remaining", retain("failed", "failed")),
        record(status=choose((Gt(Count(V("lost")), L(0)), L("regressed")),
                             (Gt(Count(V("remaining")), L(0)), L("incomplete")),
                             (Gt(Count(V("fixed")), L(0)), L("improved")), default=L("preservation_only")),
               fixed=V("fixed"), regressed=V("lost"), still_failing=V("remaining"),
               preserved=Count(retain("passed", "passed"))))


def refutations(memory=None, same=None):
    # An earlier failure can withhold only the same change on the
    # same files with the same lesson and intent. It cannot teach a
    # replacement or make another proposal valid by elimination.
    result = A("prior", "result")
    bad = Or(Eq(get(result, "status"), L("regressed")), Eq(get(result, "status"), L("incomplete")))
    if memory is None:
        memory = N("practice", "remembers_check")
        same = And(Eq(A("prior", "lesson"), V("practice")),
                   Eq(A("prior", "instruction"), A("request", "instruction")))
    relevant = And(Eq(A("prior", "owner"), V("agent")), same,
                   Eq(get(A("prior", "rendered"), "before"), BEFORE),
                   Eq(get(A("prior", "rendered"), "after"), AFTER), bad)
    known = FilterList(memory, "prior", relevant)
    return MapList(Sort(known), "prior", record(comparison=V("prior"), result=result))


def readback(receipt, rejected):
    return [
        ["set_attr", "request", "receipt", T(receipt)],
        ["set_attr", "request", "refutations", T(rejected)],
        *[["set_attr", "request", k, T(L(None))] for k in ("reported", "assessment", "comparison")],
        ["set_attr", "request", "outcome", T(IfThenElse(Gt(Count(A("request", "refutations")), L(0)),
                                                      L("needs_clarification"), L("preview")))],
    ]


def rules(ready, question_identity):
    match = [["agent", "practises_binding", "practice"], ["practice", "binding_request", "request"],
             ["request", "used_binding_pattern", "pattern"]]
    owner = And(Eq(A("practice", "owner"), V("agent")), Eq(A("request", "owner"), V("agent")),
                Eq(A("request", "lesson"), V("practice")), Eq(A("pattern", "owner"), V("agent")),
                In(V("pattern"), N("practice", "has_binding_pattern")),
                Eq(N("request", "used_binding_pattern"), SetT(V("pattern"))))
    issued = And(owner, Eq(A("request", "status"), L("supported")), Eq(A("request", "outcome"), L("preview")),
                 Gt(Count(A("request", "predictions")), L(0)), Eq(files(), MapSet(BEFORE, "f", V("f"))))
    # A test can narrow the scope of a demonstration. It cannot
    # substitute a different change for the one the instructor saw.
    question = A("previous", "question")
    unchanged = And(Eq(question_identity("previous"), A("previous", "question_proof")), same_parent(),
                    Eq(A("previous", "lesson"), V("practice")), Eq(A("previous", "owner"), V("agent")),
                    Eq(get(question, "index"), MARKED), Eq(get(question, "use"), get(APPROVED, "output")))
    confirmed = And(Eq(Count(REPLY), L(1)), Exists(REPLY, "previous", unchanged),
                    Eq(get(EFFECT, "status"), L("selected")), In(MARKED, get(EFFECT, "selected")),
                    In(APPROVED, A("request", "predictions")), present(get(EFFECT, "candidate")),
                    Eq(Count(get(get(EFFECT, "candidate"), "failed")), L(0)))
    yield {
        "name": "binding_readback", "match": match,
        "where": And(present(RENDER), Not(present(A("request", "receipt"))), issued, ready,
                     Or(Not(TESTING), Not(CONFIRMING), confirmed),
                     Or(Not(TESTING), IfThenElse(present(get(EFFECT, "candidate")),
                         Eq(AFTER, get(get(EFFECT, "candidate"), "sources")),
                         And(Eq(Count(AFTER), L(1)),
                             Eq(get(at(AFTER, 0), "path"), get(A("request", "document"), "path")),
                             Eq(get(at(AFTER, 0), "sha256"), get(EFFECT, "sha256"))))),
                     Not(Eq(BEFORE, AFTER)), present(get(RENDER, "patch_sha256"))),
        "effects": readback(RECEIPT, refutations()),
    }
    # Independently reported checks on the same patch remain possible.
    # Only the observations made for this confirmation can certify it.
    measured = And(present(APPROVED), Eq(CANDIDATE, get(EFFECT, "candidate")),
                   Exists(N("request", "checks_effect"), "test", Eq(A("test", "original"), PARENT)))
    fields = dict(lesson=T(V("practice")), instruction=T(A("request", "instruction")),
                  approved_question=T(IfThenElse(measured, Pick(REPLY), L(None))))
    yield from assessment("binding", match, issued, RECEIPT, fields, "practice", "remembers_check")


def assessment(prefix, match, issued, receipt, fields, holder, edge):
    existing = FilterList(N("request", "assessed_by"), "old", And(
        Eq(A("old", "owner"), V("agent")), Eq(A("old", "reported"), OFFER),
        Eq(A("old", "rendered"), RENDER)))
    # Compare against the historical receipt. No current teaching or
    # decision about the validity of a future lesson is involved.
    eligible = And(present(OFFER), issued, Eq(A("request", "receipt"), receipt), compatible())
    yield {
        "name": prefix + "_assess", "match": match,
        "where": And(present(OFFER), Not(present(A("request", "assessment"))), eligible),
        "effects": [
            ["set_attr", "request", "comparison", T(Pick(existing))],
            ["set_attr", "request", "assessment", T(IfThenElse(present(A("request", "comparison")),
                                                              L(None), compare()))],
            ["set_attr", "request", "reported", T(IfThenElse(present(A("request", "comparison")), L(None), OFFER))],
        ],
    }
    yield {
        "name": prefix + "_remember", "match": match,
        "where": And(present(A("request", "assessment")), eligible,
                     Eq(A("request", "assessment"), compare()), Eq(Count(existing), L(0))),
        "effects": [
            ["add_node", "check", "BindingCheck", {
                "owner": T(V("agent")), **fields,
                "rendered": T(RENDER), "reported": T(OFFER), "result": T(A("request", "assessment")),
                "source": "reported_observations"}],
            ["add_edge", "request", "assessed_by", "check", {}],
            ["add_edge", holder, edge, "check", {}],
            ["set_attr", "request", "comparison", T(V("check"))],
            ["set_attr", "request", "assessment", T(L(None))],
            ["set_attr", "request", "reported", T(L(None))],
        ],
    }
