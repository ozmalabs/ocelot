"""Compare a local working edit with a typed example, including single-change controls."""
import argparse
from collections import Counter
from pathlib import Path
import json
import subprocess
import sys
import tempfile

from domains import repository_coding as coding
from domains.repository_checks import sha
from ..repair.fixtures import write
from ..run import require
from . import worked, worked_grade as grade
from .inputs import digest, version
from .worked_followup import ANSWERS


def start(case):
    rows = case["source"].split("\n")
    index = case["line"] - 1
    line = rows[index]
    require(line.lstrip(" ") == case["old"], "the example no longer matches")
    rows[index] = line.replace(case["old"], case["new"], 1)
    return "\n".join(rows)


def preview(repo, row, case, answer=None):
    path = repo / case["path"]
    path.parent.mkdir(parents=True, exist_ok=True)
    working = start(case)
    path.write_bytes(working.encode())
    command = [sys.executable, "-m", "scripts.ocelot_code", "--root", str(repo), "--revision", row["parent"],
               "--file", case["path"], "--repeat-edit", "--json"]
    plan = worked.instruction(case)
    if answer is not None:
        command.extend(["--instruction", answer])
        plan = plan[:-1] + " " + answer.lower()
    proc = subprocess.run(command, stdin=subprocess.DEVNULL, capture_output=True, timeout=90)
    require(proc.returncode in (0, 2) and proc.stdout, "working preview failed")
    result = json.loads(proc.stdout)
    require(path.read_bytes() == working.encode() and result["instructions"] == plan, "working edit changed")
    require(result["example"] == dict(engine="ocelot:code/1", path=case["path"], commit=row["parent"],
                                      original_sha256=row["source_sha256"], working_sha256=sha(working.encode()),
                                      line=case["line"]), "wrong example")
    current = dict(case, source=working)
    direct = worked.run(coding._ENGINE, current, plan=plan)
    require(proc.returncode == (2 if result["status"] == "needs_clarification" else 0)
            and all(result[k] == direct[k] for k in ("status", "reason", "revisions", "patch")),
            "inferred and explicit proposals disagree")
    if result["status"] == "already_satisfied":
        require(not result["patch"] and not any("updated" in r for r in result["revisions"]), "unexpected edit")
        revised = working
    else:
        revised = grade.applied(coding._ENGINE, current, result, plan=plan) or working
    lines = [i for i, (a, b) in enumerate(zip(working.split("\n"), revised.split("\n"), strict=True), 1)
             if a != b]
    require(case["line"] not in lines and bool(lines) == (result["status"] == "proposed"), "changed user edit")
    return revised, dict(id=row["id"], status=result["status"], further_lines=lines,
                         production_sha256=sha(revised.encode()), patch_sha256=sha(result["patch"].encode()))


def summary(records):
    return dict(files=len(records), responses_sha256=digest(records),
                statuses=dict(Counter(r["status"] for r in records)),
                further_lines=sum(len(r["further_lines"]) for r in records),
                example_bytes=sum(r["example_bytes"] for r in records))


def measure(siblings, selection, controls, output):
    require(not output.exists(), "use a fresh destination")
    engine = sha(coding._ENGINE.read_bytes())
    results, confirmed = {}, {}
    with tempfile.TemporaryDirectory() as folder:
        for part in (*worked.PARTS, "controls"):
            single = part == "controls"
            records = []
            for project, row, case in worked.inputs(controls if single else selection, part):
                # Borrow Git objects locally. No tracked sibling file is checked out or run.
                repo = Path(folder) / project
                if not repo.exists():
                    subprocess.run(["git", "clone", "--shared", "--no-checkout", "--no-tags", "-q", "--",
                                    (siblings / project).resolve(), repo], check=True, timeout=90)
                revised, record = preview(repo, row, case)
                target = version(repo, row["id"], case["path"])
                require(sha(target.encode()) == row["reference_sha256"], "reference changed")
                record["example_bytes"] = len(worked.instruction(case).encode())
                if single:
                    require(start(case) == target, "control has additional changes")
                    literal = grade.literal(case, True)
                    record["literal_extra"] = sum(a != b for a, b in zip(
                        target.split("\n"), literal.split("\n"), strict=True))
                else:
                    record["editor"] = grade.compare(case, target, revised)
                    if row["id"] in ANSWERS:
                        resolved, receipt = preview(repo, row, case, ANSWERS[row["id"]])
                        require(record["status"] == "needs_clarification" and resolved == target, "scope mismatch")
                        confirmed[row["id"]] = receipt
                records.append(record)
            result = results[part] = summary(records)
            if single:
                result["suggestions"] = [r for r in records if r["further_lines"]]
                result["literal_files"] = sum(bool(r["literal_extra"]) for r in records)
                result["literal_lines"] = sum(r["literal_extra"] for r in records)
            else:
                result["totals"] = grade.totals(records, "editor")
            print(part, len(records), result["statuses"], result["further_lines"], flush=True)
    require(confirmed.keys() == ANSWERS.keys() and sha(coding._ENGINE.read_bytes()) == engine,
            "missing confirmation or changed editor")
    return write(output, dict(schema="ocelot.transfer.working.v1", selection_sha256=worked.SELECTION,
                              controls_sha256=worked.CONTROLS, engine_sha256=engine,
                              confirmed=confirmed, results=results))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("siblings", "selection", "controls", "output"):
        parser.add_argument("--" + name, type=Path, required=True)
    args = parser.parse_args()
    print(measure(args.siblings, args.selection, args.controls, args.output))
