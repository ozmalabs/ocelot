"""Compare sealed private responses to the fixed inventory. Never invoke the editor."""
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import subprocess
import tempfile

from domains.repository_checks import RUNNER, corpus_id, sha
from ..repair.fixtures import apply, write
from ..repair.grade import rank
from .inputs import digest, executable, git
from .prepare import expose
from .seal import (BUDGET, SECONDS, SELECTION, conditions, load_case, read_private, selected, sibling, sibling_rows)


def patch(files, answer):
    if answer["status"] != "proposed":
        if answer.get("patch") or answer.get("revisions"):
            raise ValueError("nonempty refusal")
        return None
    revision, = answer["revisions"]
    path = revision["path"]
    if (path not in files or not path.endswith(".py") or revision["before"] == revision["after"]
            or sha(files[path].encode()) != revision["before"]
            or sha(revision["updated"].encode()) != revision["after"]):
        raise ValueError("invalid source binding")
    text = answer["patch"]
    if not text.startswith(f"--- a/{path}\n+++ b/{path}\n") or "\ndiff --git " in text:
        raise ValueError("invalid diff header")
    if answer.get("trials", 0) and answer["public_checks"] != "improved_twice":
        raise ValueError("proposal lacks public confirmation")
    with tempfile.TemporaryDirectory() as tmp:
        folder = Path(tmp)
        target = folder / path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(files[path].encode())
        apply(folder, f"diff --git a/{path} b/{path}\n" + text, path.split("/")[0])
        if (target.read_bytes() != revision["updated"].encode()
                or [f for f in folder.rglob("*") if f.is_file()] != [target]):
            raise ValueError("applied bytes differ from measured revision")
    return revision


def outcome(parent, candidate, exposed):
    if list(parent) != list(candidate) or not set(exposed) <= parent.keys():
        raise ValueError("assessment inventory changed")
    fixed = sum(ok and not parent[k] for k, ok in candidate.items())
    lost = sum(not ok and parent[k] for k, ok in candidate.items())
    return dict(fixed=fixed, preserved=sum(parent.values()) - lost, regressed=lost,
                unresolved=len(parent) - sum(parent.values()) - fixed,
                unseen=len(parent) - len(exposed),
                public_failures=sum(not candidate[k] for k in exposed),
                outcomes_sha256=digest(candidate), all_passed=all(candidate.values()))


def agreement(files, reference):
    if files == reference:
        return "identical"
    if (files.keys() == reference.keys()
            and all(executable(code) == executable(reference[path]) for path, code in files.items())):
        return "same_executable_syntax"
    return "different"


def runs(entry, group, folder, ticket, files, conditions_for=conditions):
    keys = [mode + "_" + editor for mode, editor in conditions_for(group)]
    if sorted(entry["runs"]) != sorted(keys):
        raise ValueError("expected one submission per condition")
    for mode, label in conditions_for(group):
        key = mode + "_" + label
        record = read_private(folder, entry, key)
        answer = record["answer"]
        if (record["mode"] != mode or record["engine"] != label or record["id"] != entry["id"]
                or record["ticket_sha256"] != sha(ticket.encode()) or record["corpus_sha256"] != corpus_id(files)
                or answer.get("corpus_sha256", corpus_id(files)) != corpus_id(files)
                or not 0 <= answer.get("trials", 0) <= BUDGET):
            raise ValueError("sealed submission has different inputs")
        yield mode, key, answer


def score(args, group, row, entry, conditions_for=conditions):
    folder = args.submissions.with_suffix(".private")
    held = {}
    if group == "siblings":
        ticket, files = sibling(args.siblings, row)
        paths = git(args.siblings / row["project"], "diff", "--name-only", "--no-renames",
                    row["parent"], row["id"]).splitlines()
        eligible = sorted(files.keys() & set(paths))
        details = dict(project=row["project"], existing_tracked=len(eligible), files_changed=len(paths))
    elif not row.get("unavailable"):
        case = load_case(args, group, row, reference=True)
        ticket, files = case.ticket, case.source
        eligible = [k for k in files if files[k] != case.reference[k]]
        parent = case.measure(files)
        reference = case.measure(case.reference)
        if (digest(parent) != row["parent_sha256"] or digest(reference) != row["reference_sha256"]
                or list(parent) != list(reference) or expose(parent) != (row["public"], row["extended"])):
            raise ValueError("parent, reference or exposed controls changed")
        details = dict(methods=len(parent), failures=len(parent) - sum(parent.values()),
                       reference_failures=len(reference) - sum(reference.values()))
    else:
        ticket, files, eligible, details = "", {}, [], dict(unavailable=row["unavailable"])
    results = {}
    for mode, key, answer in runs(entry, group, folder, ticket, files, conditions_for):
        result = dict(status=answer["status"], rank=rank(answer, eligible))
        results[key] = result
        revision = patch(files, answer)
        if not revision:
            continue
        if group == "siblings":
            result["scope"] = "requires_review"
            continue
        exposed = (row["extended"] if mode in ("extended", "staged")
                   else row["public"] if mode != "ticket" else [])
        candidate = {**files, revision["path"]: revision["updated"]}
        label = agreement(candidate, case.reference)
        result.update(agreement=label, same_file=revision["path"] in eligible)
        try:
            # A repeated patch has one assessment shared by all matching conditions.
            slot = corpus_id(candidate)
            if slot not in held:
                held[slot] = case.measure(candidate)
            result.update(outcome(parent, held[slot], exposed))
        except (ValueError, subprocess.TimeoutExpired):
            result["grade_unavailable"] = True
        result["credited"] = bool(result.get("all_passed") and result["same_file"]
                                  and details["failures"] and not details["reference_failures"]
                                  and result["unseen"] and label in ("identical", "same_executable_syntax"))
    return dict(id=row["id"], **details, runs=results)


def totals(entries, grades):
    metrics = {}
    for key in entries[0]["runs"]:
        trials = [e["runs"][key]["result"] for e in entries]
        answers = [g["runs"][key] for g in grades]
        stats = dict(Counter(a["status"] for a in answers))
        stats["cases"] = len(answers)
        stats["first_rank"] = sum(a["rank"] == 1 for a in answers)
        stats["first_ten"] = sum(a["rank"] is not None and a["rank"] <= 10 for a in answers)
        for field in ("all_passed", "regressed", "credited", "grade_unavailable"):
            stats[field] = sum(1 for a in answers if a.get(field))
        stats["questions"] = sum("question_sha256" in t for t in trials)
        for field in ("trials", "labelled_calls", "question_calls", "milliseconds"):
            stats[field] = sum(t.get(field, 0) for t in trials)
        metrics[key] = stats
    return metrics


def grade(args):
    inputs = selected(args.selection)
    rows = dict(siblings=list(sibling_rows(args.siblings)), library=inputs["library"],
                exercises=inputs["exercises"])
    return evaluate(args, rows, SELECTION, conditions)


def evaluate(args, inventory, selection_sha256, conditions_for, revisions=None):
    raw = args.submissions.read_bytes()
    manifest = json.loads(raw)
    if (manifest["schema"] != "ocelot.transfer.submissions.v1" or manifest["selection_sha256"] != selection_sha256
            or manifest["runner_sha256"] != sha(RUNNER.read_bytes()) or manifest["budget"] != BUDGET
            or manifest["seconds"] != SECONDS or manifest["groups"].keys() != inventory.keys()):
        raise ValueError("unexpected evaluation configuration")
    if revisions and {name: d["revision"] for name, d in manifest["editors"].items()} != revisions:
        raise ValueError("unexpected editor revisions")
    groups = {}
    for group, entries in manifest["groups"].items():
        rows = inventory[group]
        if [e["id"] for e in entries] != [r["id"] for r in rows]:
            raise ValueError("submitted the wrong tasks")
        with ThreadPoolExecutor(max_workers=args.jobs) as pool:
            grades = list(pool.map(lambda row, entry: score(args, group, row, entry, conditions_for), rows, entries))
        groups[group] = dict(cases=grades, totals=totals(entries, grades))
        print("Measured", group, flush=True)
    return write(args.output, dict(schema="ocelot.transfer.grade.v1",
                                   submissions_sha256=sha(raw), groups=groups))
