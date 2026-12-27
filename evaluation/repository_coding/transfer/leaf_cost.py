"""Compare the two SDK plans with the reference on additional geometry and peak allocation."""
import argparse
import json
from pathlib import Path
import subprocess

from domains import repository_coding as coding
from domains.repository_checks import sha
from ..repair.fixtures import write
from ..run import require
from . import grade, leaf_summary as trial, sibling_history as history, updates
from .inputs import version

INTERVALS = trial.PLAN.with_name("leaf-intervals.txt")
PROBE = trial.PLAN.with_name("leaf_probe.py")
REVIEW = "9451c7bf8c7b94e4dfd402e9d37fd15fd44c5cb246ddc31ab608d64453f71643"


def measure(siblings, output):
    raw = trial.PROTOCOL.with_name("leaf-reference.json").read_bytes()
    require(sha(raw) == REVIEW and not output.exists(), "use the original review and a new output")
    recorded = json.loads(raw)
    project = siblings / "ozma-sdk"
    row = trial.selection()
    path, = row["source"]
    files = updates.snapshot(project, row)
    ticket = updates.subject(project, row["id"])
    engine = sha(coding._ENGINE.read_bytes())
    compact = INTERVALS.read_text()
    require(compact == trial.PLAN.read_text().replace("Summarize ", "Summarize intervals of "),
            "only the interval constraint can change")
    changes = {}
    for key, plan in (("original", trial.PLAN.read_text()), ("intervals", compact)):
        answer = coding.discover(ticket, files, instructions=plan)
        change = changes[key] = grade.patch(files, answer)
        require(change and change["path"] == path and answer["corpus_sha256"] == recorded["corpus_sha256"],
                "missing proposal or changed input files")
        if key == "original":
            require(sha(answer["patch"].encode()) == recorded["patch_sha256"], "original patch changed")
        else:
            again = coding.discover(ticket, {**files, path: change["updated"]}, instructions=plan)
            require(again["status"] == "already_satisfied" and not again["patch"], "unstable proposal")
            saved = trial.verify(project, row, ticket, answer, plan=INTERVALS)
            evaluated = trial.observe(project, row, files, change)
            require(evaluated == recorded["reference"], "different outcomes on the earlier suite")
            result = dict(verified=saved, candidate=evaluated, production_sha256=change["after"],
                          patch_sha256=sha(answer["patch"].encode()), second_pass=again["status"])
    text = version(project, row["id"], path)
    require(sha(text.encode()) == recorded["reference_sha256"], "different upstream file")
    changes["upstream"] = dict(path=path, before=changes["original"]["before"], after=recorded["reference_sha256"],
                               updated=text)
    samples = {}
    tests = {trial.LAYOUTS: version(project, row["parent"], trial.SDK_ROOT + trial.LAYOUTS)}
    program = PROBE.read_text()
    with history.observe(files, tests, "unittest", "python") as observer:
        for name, change in changes.items():
            command = [*observer.command(change), "/usr/bin/python3", "-IBS", "-c", program]
            proc = subprocess.run(command, stdin=subprocess.DEVNULL, capture_output=True, timeout=10, check=True)
            data = samples[name] = json.loads(proc.stdout)
            print(name, data["geometries"], "geometries, peak bytes", [r["median_peak"] for r in data["costs"]])
    require(len({(v["geometries"], v["results_sha256"]) for v in samples.values()}) == 1
            and all([r["reads"] for r in v["costs"]] == [1, 17, 257, 2049] for v in samples.values())
            and engine == sha(coding._ENGINE.read_bytes()), "inconsistent comparison or changed editor")
    return write(output, dict(schema="ocelot.transfer.leaf_cost.v1", review_sha256=REVIEW,
                              engine_sha256=engine, instruction_sha256=sha(compact.encode()),
                              instruction_bytes=len(compact.encode()), probe_sha256=sha(program.encode()),
                              samples=samples, **result))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--siblings", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    print(measure(args.siblings, args.output))
