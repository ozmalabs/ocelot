"""Replay the released command on different commits. Seal suggestions before grading."""
import argparse
from collections import Counter
import json
from pathlib import Path
import subprocess
import tempfile

from domains import repository_coding as coding
from domains.repository_checks import sha
from ..repair.fixtures import write
from ..run import require
from . import rollback, sibling_history, supervision, worked, worked_grade as grade, worked_inputs as inputs, working
from .inputs import digest, version

BASE = "547c588e4c07c55b39ff56807d6d39382be5af57"
TIPS = inputs.TIPS | {"ozma-sdk": rollback.END}
GROUPS = {"multiple": inputs.REPEATED, "single": (1,)}
WINDOW, LIMIT = 2000, 50


def previous():
    files, pairs, paths = set(), set(), set()
    for label, expected in [("selection", worked.SELECTION), ("controls", worked.CONTROLS)]:
        raw = (supervision.REPORTS / "worked" / f"{label}.json").read_bytes()
        require(sha(raw) == expected, "earlier examples changed")
        for name, group in json.loads(raw)["projects"].items():
            for part in (*worked.PARTS, "controls"):
                for row in group.get(part, []):
                    files.add(row["source_sha256"])
                    pairs.add(row["pair_sha256"])
                    paths.add((name, row["path"]))
    return files, pairs, paths


def select(siblings, folder):
    folder.mkdir(mode=0o700, exist_ok=False)
    files, pairs, paths = previous()
    seen = sibling_history.prior(BASE)
    cases, counts = [], {}
    for group, sizes in GROUPS.items():
        counts[group] = {}
        for name, tip in sorted(TIPS.items()):
            repo = siblings / name
            rows, _ = inputs.inventory(repo, tip, seen, sizes, window=WINDOW)
            used = Counter()
            for row in rows:
                path = row["path"]
                if used.total() == LIMIT:
                    break
                if row["id"] in seen or used[path] >= 2:
                    continue
                result = inputs.load(repo, row, sizes, adjacent=True)
                if isinstance(result, str):
                    continue
                case, target = result
                source = sha(case["source"].encode())
                pair = digest([case["old"], case["new"]])
                if source in files or pair in pairs:
                    continue
                files.add(source)
                pairs.add(pair)
                used[path] += 1
                seen.add(row["id"])
                key = write(folder / (row["id"] + ".json"), case)
                cases.append(dict(**row, group=group, project=name, previous_path=(name, path) in paths,
                                  input_sha256=key, source_sha256=source, reference_sha256=target))
            counts[group][name] = used.total()
            print(group, name, used.total(), flush=True)
    require(all(sum(c.values()) for c in counts.values()), "empty group")
    write(folder / "selection.json", cases)
    return write(folder / "inputs.json", dict(base=BASE, tips=TIPS, selection_sha256=digest(cases), counts=counts))


def load(folder):
    cases = json.loads((folder / "selection.json").read_bytes())
    require(digest(cases) == json.loads((folder / "inputs.json").read_bytes())["selection_sha256"],
            "selection changed")
    for row in cases:
        raw = (folder / (row["id"] + ".json")).read_bytes()
        require(sha(raw) == row["input_sha256"], "input changed")
        yield row, json.loads(raw)


def submit(siblings, folder):
    engine = sha(coding._ENGINE.read_bytes())
    answers = []
    private = folder / "answers"
    private.mkdir(mode=0o700, exist_ok=False)
    with tempfile.TemporaryDirectory() as tmp:
        for row, case in load(folder):
            repo = Path(tmp) / row["project"]
            if not repo.exists():
                subprocess.run(["git", "clone", "--shared", "--no-checkout", "--no-tags", "-q", "--",
                                (siblings / row["project"]).resolve(), repo], timeout=90, check=True)
            try:
                revised, record = working.preview(repo, row, case)
            except (RuntimeError, ValueError, subprocess.TimeoutExpired) as exc:
                record = dict(id=row["id"], status="timeout" if isinstance(exc, subprocess.TimeoutExpired)
                              else "error", reason_sha256=sha(str(exc).encode()))
                (private / (row["id"] + ".error")).write_text(str(exc))
            else:
                (private / row["id"]).write_bytes(revised.encode())
            answers.append(record)
    require(sha(coding._ENGINE.read_bytes()) == engine, "editor changed")
    write(private / "answers.json", answers)
    return write(folder / "seal.json", dict(schema="ocelot.transfer.working_check.v1",
                 **json.loads((folder / "inputs.json").read_bytes()), engine_sha256=engine,
                 answers_sha256=digest(answers), statuses=dict(Counter(r["status"] for r in answers))))


def compare(siblings, folder):
    seal = json.loads((folder / "seal.json").read_bytes())
    private = folder / "answers"
    answers = json.loads((private / "answers.json").read_bytes())
    require(digest(answers) == seal["answers_sha256"] and seal["base"] == BASE and seal["tips"] == TIPS
            and seal["selection_sha256"] == digest(json.loads((folder / "selection.json").read_bytes())),
            "unbound responses")
    scores, suggestions = [], []
    singles = {method: Counter() for method in grade.METHODS}
    counts = {label: Counter() for label in GROUPS}
    failures = []
    for (row, case), reply in zip(load(folder), answers, strict=True):
        require(row["id"] == reply["id"], "wrong response")
        group = row["group"]
        counts[group]["files"] += 1
        counts[group]["previous_path"] += int(row["previous_path"])
        target = version(siblings / row["project"], row["id"], row["path"])
        edits = inputs.pairs(case["source"], target, GROUPS[group], adjacent=True)
        require(sha(target.encode()) == row["reference_sha256"] and edits
                and edits[0] == (case["line"], case["old"], case["new"]), "changed target")
        adjacent = any(b[0] == a[0] + 1 for a, b in zip(edits, edits[1:]))
        counts[group]["adjacent"] += int(adjacent)
        if reply["status"] in {"error", "timeout"}:
            failures.append(reply)
            continue
        data = (private / row["id"]).read_bytes()
        require(sha(data) == reply["production_sha256"], "changed proposed file")
        outputs = dict(editor=data.decode(), line=grade.literal(case, True), literal=grade.literal(case, False))
        if group == "single":
            require(working.start(case) == target, "control changed more than one line")
            for method, text in outputs.items():
                extra = sum(a != b for a, b in zip(target.split("\n"), (text or target).split("\n"), strict=True))
                singles[method].update(files=int(extra > 0), lines=extra)
            result = "unwanted" if reply["further_lines"] else "none"
        else:
            scores.append({k: grade.compare(case, target, v) for k, v in outputs.items()})
            result = scores[-1]["editor"]["grade"]
        if reply["further_lines"]:
            suggestions.append(dict(project=row["project"], id=row["id"], group=group, result=result,
                                    previous_path=row["previous_path"], adjacent=adjacent, lines=reply["further_lines"]))
    return write(folder / "grades.json", dict(schema="ocelot.transfer.working_check_grades.v1",
                 answers_sha256=seal["answers_sha256"], selection_sha256=seal["selection_sha256"],
                 groups=counts, errors=failures, suggestions=suggestions, unwanted=singles,
                 multiple={name: grade.totals(scores, name) for name in grade.METHODS}))


def confirm(siblings, folder, original):
    """Two scoped answers chosen *after* inspecting the references."""
    result = json.loads((folder / "grades.json").read_bytes())
    seal = json.loads((folder / "seal.json").read_bytes())
    earlier = json.loads((folder / "working.json").read_bytes())
    engine = sha(coding._ENGINE.read_bytes())
    prior = json.loads((supervision.REPORTS / "worked" / "release-seal.json").read_bytes())
    require(seal["selection_sha256"] == prior["selection_sha256"] == result["selection_sha256"]
            and result["answers_sha256"] == seal["answers_sha256"] and not result["errors"]
            and earlier["selection_sha256"] == worked.SELECTION and earlier["controls_sha256"] == worked.CONTROLS
            and engine == seal["engine_sha256"] == earlier["engine_sha256"], "inconsistent replay inputs")
    answers = {
        "a0d3d7befdee3ac04759801dc88318a7d41ad034": "At 4 matches.",
        "97bb6f4dd647f6b1a29b0ddb202428ddfecdb3be": "At lines 1296, 1455, 1576.",
    }
    confirmed = {}
    cases = [(row, case) for project, row, case in worked.inputs(original, "review") if project == "ozma"]
    cases.extend((row, case) for row, case in load(folder) if row["project"] == "ozma")
    with tempfile.TemporaryDirectory() as tmp:
        repo = Path(tmp) / "ozma"
        subprocess.run(["git", "clone", "--shared", "--no-checkout", "--no-tags", "-q", "--",
                        (siblings / "ozma").resolve(), repo], timeout=90, check=True)
        for row, case in cases:
            if row["id"] not in answers:
                continue
            answer = answers[row["id"]]
            _, first = working.preview(repo, row, case)
            updated, receipt = working.preview(repo, row, case, answer)
            require(first["status"] == "needs_clarification" and receipt["status"] == "proposed"
                    and receipt["production_sha256"] == row["reference_sha256"]
                    and updated == version(repo, row["id"], row["path"]), "expected a confirmed file")
            confirmed[row["id"]] = dict(answer=answer, example=case["line"], **receipt)
    require(answers.keys() == confirmed.keys() and sha(coding._ENGINE.read_bytes()) == engine, "incomplete replay")
    return write(folder / "followup.json", dict(schema="ocelot.transfer.working_check_followup.v1",
                 earlier=earlier, replay=seal, grades=result, confirmed=confirmed))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stage", choices=["select", "submit", "compare", "confirm"])
    parser.add_argument("--siblings", type=Path, required=True)
    parser.add_argument("--folder", type=Path, required=True)
    parser.add_argument("--original", type=Path, help="earlier selection.json, only for confirm")
    args = parser.parse_args()
    if args.stage == "confirm" and args.original is not None:
        print(confirm(args.siblings, args.folder, args.original))
    elif args.stage == "confirm" or args.original is not None:
        parser.error("use --original with confirm only")
    else:
        print({"select": select, "submit": submit, "compare": compare}[args.stage](args.siblings, args.folder))
