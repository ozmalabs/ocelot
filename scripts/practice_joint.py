"""Offline graph rules for combining two taught edits at separately measured sites."""
from scripts import practice_checks as feedback, practice_evidence
from scripts.practice_effects import DOC, present
from scripts.practice_seed_lib import at, bind, choose, concat, get, record
from scripts.track_i_seed_lib import (
    A, And, Append, Count, Eq, Exists, FilterList, Gt, IfThenElse, In, L, Let, Lt, Lte, MapList, MapSet, N, Not, Or,
    Pick, Plus, SetT, Sort, T, Union, V, Vec, ZipWith,
)


TOGETHER = Eq(A("series", "together"), L(True))
TARGETS = A("series", "required_sites")
READINGS = A("series", "joint_readings")
MORE = A("series", "additional_readings")
REQUESTED = A("series", "additional_request")
HISTORY = A("series", "history")
COMMAND = A("series", "command")
MULTI = Not(present(A("series", "path")))


def evidence():
    # Preserve the identity of two-site previews from older sessions.
    return IfThenElse(present(MORE), Vec(READINGS, REQUESTED, MORE), READINGS)


def sample():
    # One row per measured placement. This step cannot emit any patch.
    readings = A("trial", "readings")
    fields = dict(group=get(V("r"), "group"), failed=get(get(V("r"), "report"), "failed"), span=get(V("r"), "span"))
    # A sampled group changes exactly one file. Recover its path from
    # the complete snapshots validated by the placement rule.
    parent = get(A("trial", "original"), "sources")
    altered = FilterList(get(V("r"), "sources"), "entry", Not(In(V("entry"), parent)))
    item = V("altered")
    measured = IfThenElse(present(get(DOC, "files")),
                          Let("altered", at(altered, 0), record(**fields, path=get(item, "path"), sha256=get(item, "sha256"))),
                          record(**fields, sha256=get(V("r"), "sha256")))
    return record(status=L("sampled"), count=Count(readings), tested=MapList(readings, "r", measured),
                  matches=Vec(), selected=Vec(), candidate=L(None), sha256=L(None))


def part(item, index, step=None):
    fields = dict(sha256=get(item, "sha256"), span=get(item, "span"), index=index)
    if step is not None:
        fields["step"] = step
    return IfThenElse(MULTI, record(**fields, path=get(item, "path")), record(**fields))


def placement(item, step=None):
    return part(item, at(get(item, "group"), 0), step)


def pair(left, right):
    return record(left=placement(left), right=placement(right))


def locations(pair):
    old = FilterList(Vec(get(pair, "left"), get(pair, "right"), get(pair, "extra")), "part", present(V("part")))
    return IfThenElse(present(get(pair, "sites")), get(pair, "sites"), old)


def disjoint(left, right):
    # All measurements in a request share the original coordinate
    # system (bytes, lines on older receipts). Later fields are for
    # display. Two insertions at the same boundary still conflict.
    a, b = get(left, "span"), get(right, "span")
    separate = And(Not(Eq(at(a, 0), at(b, 0))), Or(Lte(at(a, 1), at(b, 0)), Lte(at(b, 1), at(a, 0))))
    return And(present(a), present(b), Or(Not(Eq(get(left, "path"), get(right, "path"))), separate))


def combinations():
    left, right = V("a"), V("b")
    partners = FilterList(V("second_set"), "b", disjoint(left, right))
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


def version(row):
    return IfThenElse(MULTI, get(row, "sources"), get(row, "sha256"))


def failures(row):
    return get(get(row, "report"), "failed")


def interaction():
    # A failure that never changed in any measured version cannot be
    # explained by complementary pairs. Index the individual observations
    # only in this case, and only for small sets of placements.
    single = V("sample")
    key = Vec(placement(single), get(single, "failed"))
    indexed = Vec(*(MapSet(trial_set(i), "sample", key) for i in range(2)))
    singles = concat(trial_set(0), trial_set(1))
    problem = V("problem")
    persisted = And(Not(Exists(V("samples"), "sample", Not(In(problem, get(single, "failed"))))),
                    Not(Exists(READINGS, "row", Not(In(problem, failures(V("row")))))))
    missed = FilterList(V("original"), "problem", persisted)
    witnesses = record(missed=V("missed"), observations=indexed)
    return Let("samples", singles, IfThenElse(Lte(Count(V("samples")), L(6)),
               Let("missed", missed, IfThenElse(Gt(Count(V("missed")), L(0)), witnesses, L(None))), L(None)))


def unchanged_beside(shared_left, first, x, y):
    # The common placement made a clean partial repair. Each other
    # placement left the original outcomes unchanged both on its own
    # and next to that repair. Neither comparison tested x and y together.
    remaining = failures(V("item"))
    shared = IfThenElse(shared_left, get(first, "left"), get(first, "right"))
    samples = get(V("interaction"), "observations")
    anchor = at(samples, IfThenElse(shared_left, L(0), L(1)))
    partners = at(samples, IfThenElse(shared_left, L(1), L(0)))
    return And(present(V("interaction")), Eq(remaining, failures(V("other"))),
               Not(Exists(remaining, "loss", Not(In(V("loss"), V("original"))))),
               In(Vec(shared, remaining), anchor), In(Vec(x, V("original")), partners),
               In(Vec(y, V("original")), partners))


def repetitions():
    # Two partial repairs must share one placement. Compare either
    # complementary gains or two silent partners of the same gain.
    item, other = V("item"), V("other")
    first, second = get(item, "pair"), get(other, "pair")
    same_left = Eq(get(first, "left"), get(second, "left"))
    x = IfThenElse(same_left, get(first, "right"), get(first, "left"))
    y = IfThenElse(same_left, get(second, "right"), get(second, "left"))
    eligible = And(Or(same_left, Eq(get(first, "right"), get(second, "right"))),
                   Lt(get(x, "index"), get(y, "index")), disjoint(x, y),
                   Or(Not(Exists(failures(item), "loss", In(V("loss"), failures(other)))),
                      unchanged_beside(same_left, first, x, y)))
    joined = record(left=get(first, "left"), right=get(first, "right"), extra=y,
                    repeated=IfThenElse(same_left, L(1), L(0)),
                    basis=Vec(version(item), version(other)))
    annotated = {"type": "DictMerge", "a": joined, "b": record(persisted=get(V("interaction"), "missed"))}
    joined = IfThenElse(present(V("interaction")), annotated, joined)
    partners = FilterList(V("partials"), "other", eligible)
    triples = {"type": "Fold", "source": V("partials"), "var_name": "item", "acc_name": "found",
               "init": Vec(), "body": concat(V("found"), MapList(partners, "other", joined))}
    gains = Exists(V("original"), "loss", Not(In(V("loss"), failures(item))))
    partials = FilterList(READINGS, "item", And(Gt(Count(failures(item)), L(0)), gains))
    # The two nonshared sites have not yet been tried on their own.
    # Test that subset once even if several triples depend on it.
    triple = V("triple")
    repeated = get(triple, "repeated")
    site = IfThenElse(Eq(repeated, L(1)), get(triple, "right"), get(triple, "left"))
    omitted = record(left=site, right=get(triple, "extra"), repeated=repeated)
    controls = Sort(MapSet(V("triples"), "triple", omitted))
    return bind(("original", get(A("trial", "original"), "failed")), ("partials", partials),
                ("interaction", interaction()), ("triples", triples), concat(controls, V("triples")))


def complete_snapshot(pair, after, original):
    # Compare the ordered path lists, including the untouched files.
    # A file used once must match its measured single edit exactly.
    parts = locations(pair)
    path = get(V("file"), "path")
    selected = FilterList(V("parts"), "part", Eq(get(V("part"), "path"), path))
    pins = MapSet(selected, "part", get(V("part"), "sha256"))
    changed = FilterList(after, "file", Not(In(V("file"), original)))
    agrees = Let("pins", pins, Eq(Eq(Count(V("pins")), L(1)), In(get(V("file"), "sha256"), V("pins"))))
    return Let("parts", parts, And(
        Eq(MapList(after, "file", path), MapList(original, "file", path)),
        Eq(MapSet(changed, "file", path), MapSet(V("parts"), "part", get(V("part"), "path"))),
        Not(Exists(changed, "file", Not(agrees)))))


def address(site):
    span = get(site, "span")
    # Older sessions display whole lines. A missing column is distinct
    # from a measured syntax unit starting at byte zero.
    line = IfThenElse(Gt(Count(span), L(2)), at(span, 2), at(span, 0))
    return record(path=get(site, "path"), line=line, column=at(span, 4))


def narrow():
    # Require every supplied location in the same successful version.
    # Guidance cannot change the experiments or suppress a smaller fix.
    asked, point = V("asked"), V("point")
    covers = And(Eq(get(asked, "path"), get(point, "path")), Eq(get(asked, "line"), get(point, "line")),
                 Or(Not(present(get(asked, "column"))), Eq(get(asked, "column"), get(point, "column"))))
    sites = MapSet(locations(get(V("r"), "pair")), "site", address(V("site")))
    agrees = Let("sites", sites, Not(Exists(TARGETS, "asked", Not(Exists(V("sites"), "point", covers)))))
    return IfThenElse(present(TARGETS), FilterList(V("passing"), "r", agrees), V("passing"))


def question(options):
    groups = MapList(options, "combo", MapSet(locations(V("combo")), "site", address(V("site"))))
    points = {"type": "Fold", "source": V("groups"), "var_name": "group", "acc_name": "points",
              "init": SetT(), "body": Union(V("points"), V("group"))}
    support = Count(FilterList(V("groups"), "group", In(V("point"), V("group"))))
    votes = MapList(Sort(points), "point", record(point=V("point"), support=support))
    total = Count(V("groups"))
    return Let("groups", groups, record(total=total, sites=FilterList(votes, "vote", Lt(get(V("vote"), "support"), total))))


def select(requested, observations, *, extended):
    row, pair = V("reading"), V("pair")
    report = get(row, "report")
    after, parent = version(row), A("trial", "original")
    single_file = And(Eq(Count(get(report, "sources")), L(1)),
                      Eq(at(get(report, "sources"), 0), record(path=A("series", "path"), sha256=after)),
                      present(after), Not(Eq(after, A("series", "before"))),
                      Not(In(after, MapSet(locations(pair), "site", get(V("site"), "sha256")))))
    snapshot = And(Eq(get(report, "sources"), after), complete_snapshot(pair, after, get(parent, "sources")))
    valid = And(Eq(get(row, "pair"), pair), IfThenElse(MULTI, snapshot, single_file),
                Eq(get(report, "suite_sha256"), get(parent, "suite_sha256")),
                Eq(feedback.names(report), feedback.names(parent)))
    complete = And(Eq(Count(requested), Count(observations)),
                   Not(In(L(False), ZipWith(requested, observations, "pair", "reading", valid))))
    wins = FilterList(observations, "reading", Eq(Count(failures(row)), L(0)))
    single = record(op=L("confirm"), pair=get(V("winner"), "pair"), after=version(V("winner")),
                    candidate=get(V("winner"), "report"))
    choice = get(V("r"), "pair")
    full = Or(present(get(choice, "extra")), present(get(choice, "reasons")))
    redundant = Exists(V("passing"), "r", Not(full)) if extended else L(False)
    tied = record(op=L("ambiguous"), options=MapList(V("matches"), "r", choice))
    return bind(("passing", wins), ("matches", narrow()), ("winner", at(V("matches"), 0)),
                choose((Not(complete), record(op=L("changed_observations"))),
                       (redundant, record(op=L("unnecessary"))),
                       (Gt(Count(V("matches")), L(1)), tied),
                       (present(V("winner")), single),
                       (Gt(Count(V("passing")), L(0)), record(op=L("target_mismatch"))),
                       default=record(op=L("no_match")) if extended else follow_up()))


def single_results():
    def singles(step):
        r = V("sample")
        site = placement(r, L(step))
        return MapList(trial_set(step), "sample", record(sites=Vec(site), failed=get(r, "failed")))

    return concat(singles(0), singles(1))


def tagged(pair):
    # The original two- and three-site records carry step identity
    # in their field names. A control pair repeats just one step.
    def tag(name, step):
        item = get(pair, name)
        return part(item, get(item, "index"), step)

    repeated = get(pair, "repeated")
    control = And(present(repeated), Not(present(get(pair, "extra"))))
    two = Vec(tag("left", IfThenElse(control, repeated, L(0))), tag("right", IfThenElse(control, repeated, L(1))))
    return choose((present(get(pair, "sites")), get(pair, "sites")),
                  (present(get(pair, "extra")), Append(two, tag("extra", repeated))), default=two)


def combined_results(rows, *, pairs_only=False):
    row = V("outcome")
    pair = get(row, "pair")
    if pairs_only:
        left, right = get(pair, "left"), get(pair, "right")
        sites = Vec(part(left, get(left, "index"), L(0)), part(right, get(right, "index"), L(1)))
    else:
        sites = tagged(pair)
    return MapList(rows, "outcome", record(sites=sites, failed=failures(row)))


def unchanged(parent, winner):
    rows = IfThenElse(present(MORE), concat(READINGS, MORE), READINGS)
    return practice_evidence.unchanged(get(parent, "failed"), single_results(), combined_results(rows), tagged(winner))


def explained_set():
    # Relate every observation to the step and placement that made it.
    pairs = combined_results(READINGS, pairs_only=True)
    reasons = practice_evidence.explain(get(A("trial", "original"), "failed"), V("singles"), pairs)
    selected = V("selected_sites")
    both = Eq(Count(MapSet(selected, "part", get(V("part"), "step"))), L(2))
    conflict = And(Not(Eq(V("x"), V("y"))), Not(disjoint(V("x"), V("y"))))
    overlap = Exists(selected, "x", Exists(selected, "y", conflict))
    group = V("subset")
    # Each group is a subset by construction. Only the full set has this size.
    version = IfThenElse(Eq(Count(group), Count(selected)),
                         record(sites=group, reasons=V("reasons")), record(sites=group))
    batch = MapList(practice_evidence.remaining(selected), "subset", version)
    stop = record(op=L("no_match"))
    return bind(("singles", single_results()), ("reasons", reasons),
                IfThenElse(In(L(None), V("reasons")), stop,
                           Let("selected_sites", practice_evidence.required(V("singles"), V("reasons")),
                               choose((Or(Lt(Count(selected), L(3)), Not(both)), stop),
                                      (Gt(Count(selected), L(6)), record(op=L("combination_limit"))),
                                      (overlap, record(op=L("overlap"))),
                                      default=record(op=L("extend"), pairs=batch)))))


def follow_up():
    # Preserve the earlier shared-site procedure. Try a larger set only
    # if no such comparison was possible. Never use a partial batch.
    plan = IfThenElse(Gt(Count(V("triples")), L(0)), record(op=L("extend"), pairs=V("triples")), explained_set())
    command = V("extension")
    requested = get(command, "pairs")
    return bind(("triples", repetitions()), ("extension", plan), choose(
        (Not(Eq(get(command, "op"), L("extend"))), command),
        (Gt(Plus(Count(READINGS), Count(requested)), L(100)), record(op=L("combination_limit"))),
        (Not(present(MORE)), command),
        (Not(Eq(REQUESTED, command)), record(op=L("changed_observations"))),
        default=select(requested, MORE, extended=True)))


def command():
    judge = bind(("first", get(at(HISTORY, 0), "request")), ("trial", Pick(N("first", "checks_effect"))),
                 IfThenElse(Eq(get(V("plan"), "op"), L("combine")),
                            select(get(V("plan"), "pairs"), READINGS, extended=False), record(op=L("stale"))))
    return Let("plan", plan(), IfThenElse(present(READINGS), judge, V("plan")))


def rule(match, pending, next_command):
    # Seal the first round before requesting any further observations.
    # On confirmation the plan, both full batches and the answer must agree.
    checked = A("series", "checked_together")
    initial = And(Eq(get(COMMAND, "op"), L("combine")), Not(present(checked)), Not(present(MORE)))
    later = And(Eq(get(COMMAND, "op"), L("extend")), present(checked), present(MORE))
    same = IfThenElse(present(MORE), Eq(READINGS, checked), Eq(COMMAND, plan()))
    return {
        "name": "binding_test_joint", "match": match,
        "where": And(pending, TOGETHER, present(READINGS), Not(present(A("series", "confirmation"))),
                     Not(present(REQUESTED)), Or(initial, later)),
        "effects": [
            ["set_attr", "series", "additional_request", T(IfThenElse(present(MORE), COMMAND, L(None)))],
            ["set_attr", "series", "command", T(IfThenElse(same, next_command, record(op=L("stale"))))],
            ["set_attr", "series", "joint_question", T(IfThenElse(Eq(get(COMMAND, "op"), L("ambiguous")),
                                                                 question(get(COMMAND, "options")), L(None)))],
            ["set_attr", "series", "checked_together", T(evidence())],
            ["set_attr", "series", "pending", False],
        ],
    }
