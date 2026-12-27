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
from . import rollback, worked, worked_grade as grade, worked_inputs as inputs, working
from .inputs import digest, version

BASE = "547c588e4c07c55b39ff56807d6d39382be5af57"
TIPS = inputs.TIPS | {"ozma-sdk": rollback.END}
GROUPS = {"multiple": inputs.REPEATED, "single": (1,)}
WINDOW, LIMIT = 2000, 50


def previous():
    files, pairs, paths = set(), set(), set()
    for label, expected in [("selection", worked.SELECTION), ("controls", worked.CONTROLS)]:
        raw = (inputs.supervision.REPORTS / "worked" / f"{label}.json").read_bytes()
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
    seen = inputs.history.prior(BASE)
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
