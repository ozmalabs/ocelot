"""Seal first answers and grade stored diffs in separate processes."""
import argparse
from collections import Counter
import json
from pathlib import Path
import subprocess

from domains import repository_coding as coding
from domains.repository_checks import sha
from ..repair.fixtures import write
from ..run import require
from . import grade, sibling_history as history, updates
from .inputs import digest, version

BUDGET = 32
TIMEOUT = 300
CONDITIONS = ("subject", "files")


def cases(selection):
    data = json.loads(selection.read_bytes())
    require(data["order"] == history.ORDER and set(data["projects"]) == set(history.PROJECTS),
            "expected the five sibling histories")
    seen = set()
    for name, project in data["projects"].items():
        require(project["tip"] == history.TIPS[name] and len(project["cases"]) <= 3, "unexpected case list")
        for row in project["cases"]:
            require(row["project"] == name and row["id"] not in seen, "unexpected project or repeated revision")
            seen.add(row["id"])
            yield row


def load(siblings, row):
    repo = siblings / row["project"]
    files, tests, mode, root = history.load(repo, row)
    ticket = updates.subject(repo, row["id"])
    pins = history.identity(files, tests, mode, root, ticket)
    require(all(row[k] == v for k, v in pins.items()), "input changed since selection")
    return ticket, files, (files, tests, mode, root)


def attempt(engine, ticket, files, checks):
    try:
        return coding._repair(engine, ticket, files, checks=checks, budget=BUDGET, timeout=TIMEOUT)
    except (TimeoutError, subprocess.TimeoutExpired):
        return {"status": "timeout"}
    except (OSError, ValueError, subprocess.SubprocessError) as exc:
        return {"status": "error", "error": str(exc)[:512]}


def record(row, mode, response):
    return dict(id=row["id"], condition=mode, ticket_sha256=row["ticket_sha256"],
                corpus_sha256=row["corpus_sha256"], suite_sha256=row["suite_sha256"] if mode != "subject" else None,
                answer=response)


def summary(answer):
    return dict(status=answer["status"], trials=answer.get("trials", 0),
                patch_sha256=sha(answer["patch"].encode()) if answer.get("patch") else None)


def submit(siblings, selection, engine, output, *, cohort=cases, conditions=CONDITIONS):
    private = output.with_suffix(".private")
    require(not output.exists(), "use a new submission path")
    private.mkdir(mode=0o700, parents=True, exist_ok=False)
    revision = sha(engine.read_bytes())
    source = sha(selection.read_bytes())
    entries = {}
    for row in cohort(selection):
        ticket, files, args = load(siblings, row)
        results = {}
        for mode in conditions:
            if mode == "subject":
                response = attempt(engine, ticket, files, None)
            else:
                with history.observe(*args, records=mode == "records") as checks:
                    require(checks.suite_sha256 == row["suite_sha256"], "suite changed since selection")
                    response = attempt(engine, ticket, files, checks)
            item = record(row, mode, response)
            seal = write(private / f"{row['id']}-{mode}.json", item)
            results[mode] = dict(answer_sha256=seal, **summary(response))
        entries[row["id"]] = results
        print(row["project"], len(entries), [d["status"] for d in results.values()], flush=True)
    require(sha(engine.read_bytes()) == revision and sha(selection.read_bytes()) == source, "inputs changed")
    return write(output, dict(schema="ocelot.sibling_history.answers.v1", engine_sha256=revision,
                              selection_sha256=source, budget=BUDGET, timeout=TIMEOUT, entries=entries))


def sealed(submission, entry, row, mode):
    name = f"{row['id']}-{mode}.json"
    raw = (submission.with_suffix(".private") / name).read_bytes()
    require(sha(raw) == entry["answer_sha256"], "response bytes changed")
    item = json.loads(raw)
    answer = item["answer"]
    require(item == record(row, mode, answer), "mismatched response")
    require(entry == dict(answer_sha256=sha(raw), **summary(answer)), "incorrect submission summary")
    require(answer.get("corpus_sha256", row["corpus_sha256"]) == row["corpus_sha256"]
            and 0 <= entry["trials"] <= BUDGET, "wrong corpus or trial count")
    return answer


def assess(row, args, answer):
    files = args[0]
    leads = [item["path"] for item in answer.get("leads", [])[:10]]
    rank = leads.index(row["source"]) + 1 if row["source"] in leads else None
    trials = [n["attrs"] for n in answer.get("native_graph", {}).get("nodes", [])
              if n["type"] == "CodeRepairObservation"]
    report = dict(**summary(answer), rank=rank, observations=dict(Counter(t["status"] for t in trials)))
    if trials:
        require(trials[0]["phase"] == "parent" and trials[0]["suite_sha256"] == row["suite_sha256"]
                and int(trials[0]["failed"]) == row["failures"]
                and int(trials[0]["passed"]) + row["failures"] == row["methods"], "unexpected baseline")
    change = grade.patch(files, answer)
    if change is None:
        return report
    report["same_file"] = change["path"] == row["source"]
    report["exact"] = report["same_file"] and change["after"] == row["reference_sha256"]
    with history.observe(*args) as observer:
        require(observer.suite_sha256 == row["suite_sha256"], "review suite changed")
        parent = history.results(observer.measure())
        require(digest(parent) == row["outcomes_sha256"], "parent outcome changed")
        measured = observer.measure(change)
        if "invalid" in measured:
            report["incomplete"] = True
        else:
            result = history.results(measured)
            report["review"] = grade.outcome(parent, result, list(parent) if trials else [])
    return report


def score(siblings, selection, submission, output, *, cohort=cases, conditions=CONDITIONS):
    require(not output.exists(), "use a new evaluation file")
    raw = submission.read_bytes()
    data = json.loads(raw)
    require(data["selection_sha256"] == sha(selection.read_bytes()) and data["budget"] == BUDGET
            and data["timeout"] == TIMEOUT, "changed comparison")
    inputs = list(cohort(selection))
    require({row["id"] for row in inputs} == set(data["entries"]), "missing or additional task")
    saved = {}
    for row in inputs:
        entries = data["entries"][row["id"]]
        require(set(entries) == set(conditions), "expected every requested run")
        saved[row["id"]] = {mode: sealed(submission, entries[mode], row, mode) for mode in conditions}
    scores = {}
    for row in inputs:
        _, _, args = load(siblings, row)
        reference = version(siblings / row["project"], row["id"], row["source"])
        require(sha(reference.encode()) == row["reference_sha256"], "reference changed")
        scores[row["id"]] = {k: assess(row, args, v) for k, v in saved[row["id"]].items()}
    for key in conditions:
        print(key, dict(Counter(r[key]["status"] for r in scores.values())),
              "exact", sum(bool(r[key].get("exact")) for r in scores.values()), flush=True)
    return write(output, dict(schema="ocelot.sibling_history.assessment.v1", selection_sha256=data["selection_sha256"],
                              submission_sha256=sha(raw), engine_sha256=data["engine_sha256"], scores=scores))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--siblings", required=True, type=Path)
    parser.add_argument("--selection", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--editor", type=Path)
    mode.add_argument("--submission", type=Path)
    args = parser.parse_args()
    if args.editor:
        print(submit(args.siblings, args.selection, args.editor, args.output))
    else:
        print(score(args.siblings, args.selection, args.submission, args.output))
