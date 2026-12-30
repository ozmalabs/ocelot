"""Replay first answers and assess the entire frozen inventory. No learner is loaded."""
from collections import Counter
import json

from ..binding_transfer import apply
from ..repair.fixtures import write
from . import grade, inputs, native_library as study, prepare


def unseal(folder, rows):
    raw = (folder / "sealed.json").read_bytes()
    seal = json.loads(raw)
    answers = seal.pop("answers")
    if seal != study.manifest(rows) or len(answers) != len(rows) * len(study.CONDITIONS):
        raise ValueError("incomplete or changed seal")
    pairs = []
    for i, row in enumerate(rows):
        pair = {}
        for mode in study.CONDITIONS:
            data = (folder / study.filename(i, mode)).read_bytes()
            if inputs.sha(data) != answers[len(pair) + i * len(study.CONDITIONS)]:
                raise ValueError("changed first answer")
            rec = json.loads(data)
            if rec["task"] != inputs.digest(row) or rec["mode"] != mode or len(rec["observations"]) > study.BUDGET:
                raise ValueError("wrong task, condition or budget")
            pair[mode] = rec
        pairs.append(pair)
    return inputs.sha(raw), pairs


def controls(case, row):
    parent = case.measure(case.source)
    reference = case.measure(case.reference)
    if (inputs.digest(parent) != row["parent_sha256"] or inputs.digest(reference) != row["reference_sha256"]
            or list(reference) != list(parent) or not all(reference.values()) or all(parent.values())
            or prepare.expose(parent)[0] != row["public"]):
        raise ValueError("the control observations changed")
    return parent


def candidate(record, path, original):
    answer = record["answer"]
    if answer["decision"] == "error":
        return original
    proposal = apply(dict(path=path, working=original), answer)
    if (proposal != original) != (answer["decision"] == "selected"):
        raise ValueError("unannounced change or empty proposal")
    if proposal != original:
        witnessed = [obs for obs in record["observations"] if obs["source"] == answer["after"]]
        if len(witnessed) < 2 or any(obs["trace"] or obs["failed"] != 0 for obs in witnessed):
            raise ValueError("proposal lacked two passing measurements")
    return proposal


def assess(case, row, baseline, record):
    answer, observations = record["answer"], record["observations"]
    path = row["module"]
    original = case.source[path]
    code = candidate(record, path, original)
    submitted = code != original
    files = dict(case.source, **{path: code})
    summary = {k: v for k, v in answer.items() if k != "patch"}
    summary.update(submitted=submitted, runs=len(observations), observations=inputs.digest(observations),
                   patch_sha256=inputs.sha(answer.get("patch", "").encode()))
    try:
        actual = case.measure(files) if submitted else baseline
        measured = grade.outcome(baseline, actual, row["public"])
        match = grade.agreement(files, case.reference)
    except (ValueError, SyntaxError, OSError) as exc:
        return dict(**summary, error=type(exc).__name__, credit=False)
    accepted = submitted and measured["all_passed"] and match in ("identical", "same_executable_syntax")
    return dict(**summary, **measured, agreement=match, credit=accepted)


def totals(cases, mode):
    ratings = [case[mode] for case in cases]
    return dict(n=len(ratings), decisions=dict(Counter(r["decision"] for r in ratings)),
                runs=sum(r["runs"] for r in ratings), proposals=sum(r["submitted"] for r in ratings),
                observer_errors=sum(r["decision"] == "error" for r in ratings),
                grading_errors=sum("error" in r for r in ratings),
                full_pass=sum(r.get("all_passed", False) for r in ratings),
                agreement=dict(Counter(r.get("agreement", "ungraded") for r in ratings if r["submitted"])),
                credit=sum(r["credit"] for r in ratings),
                **{k: sum(r.get(k, 0) for r in ratings) for k in ("fixed", "preserved", "regressed", "unresolved")})


def evaluate(repo, six, selection, private, output):
    rows = study.cohort(selection)
    seal, pairs = unseal(private, rows)
    cases = []
    for row, pair in zip(rows, pairs, strict=True):
        case = study.load_case(repo, row, six, reference=True)
        parent = controls(case, row)
        grades = {mode: assess(case, row, parent, first) for mode, first in pair.items()}
        cases.append(dict(id=row["id"], module=row["module"], methods=len(parent), failures=row["failing"],
                          public=len(row["public"]), **grades))
        print(f"{len(cases)}/{len(rows)} graded", flush=True)
    summary = {mode: totals(cases, mode) for mode in study.CONDITIONS}
    controls_report = dict(methods=sum(r["methods"] for r in cases), failures=sum(r["failures"] for r in cases),
                           unchanged_pass=0, reference_pass=len(cases))
    print(write(output, dict(schema="ocelot.library.grade.v1", inventory=inputs.digest(rows), seal=seal,
                             controls=controls_report, totals=summary, cases=cases)))
    print(summary)


if __name__ == "__main__":
    args = study.options(grade=True)
    evaluate(args.repo, args.six, args.selection, args.private, args.output)
