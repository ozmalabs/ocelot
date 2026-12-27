"""Measure the five frozen terminal requests on the same parent and renamed snapshots."""
from __future__ import annotations

import argparse
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path

from domains import repository_coding as coding
from domains.repository_snapshot import read_commit
from evaluation.repository_coding.pilot import development as d
from evaluation.repository_coding.pilot.dependencies import LINKED
from evaluation.repository_coding.pilot.retention import EVIDENCE
from evaluation.repository_coding.run import digest, git, require, ROOT

GOALS = Path(__file__).with_name("goals.json")


def omissions(plan):
    lessons, steps = plan["lessons"], plan["steps"]
    required = {ref.split(".")[0] for lesson in lessons.values() for ref in lesson.get("inputs", {}).values()}
    for name in sorted(required & lessons.keys()):
        yield name, {"steps": steps, "lessons": {k: v for k, v in lessons.items() if k != name}}
    for line in steps:
        if line.startswith("Add "):
            yield line, {"steps": [s for s in steps if s != line], "lessons": lessons}


def trace(result):
    graph = result["native_graph"]
    nodes = {n["id"]: n for n in graph["nodes"]}
    queue = {e["src"]: e["tgt"] for e in graph["edges"] if e["type"] == "next_obligation"}
    current, = (key for key, node in nodes.items() if node["type"] == "CodeChangeRequest")
    order = []
    while current in queue:
        current = queue.pop(current)
        order.append(nodes[current]["attrs"]["instruction"])
    require(not queue, "orphaned steps")
    return {"order": order, "goals": sum(n["type"] == "CodeEditGoal" for n in nodes.values()),
            "requested": sum(e["type"] == "requests_step" for e in graph["edges"]),
            "dependencies": sum(e["type"] == "depends_on_step" for e in graph["edges"]),
            "retries": sum(n["type"] == "CodeReschedule" for n in nodes.values())}


def trial(task, steps, reference, siblings):
    name = task["id"]
    revision, files, _ = read_commit(siblings / task["repo"], task["parent"], include_html=False)
    require(revision == reference["parent"] == task["parent"], "parent mismatch")
    raw = (LINKED / f"{name}.json").read_bytes()
    require(digest(raw) == reference["plan_sha256"], "changed lessons")
    plan = {"lessons": json.loads(raw)["lessons"], "steps": steps}
    path, = task["paths"]
    source = files[path]
    renamed, missing = d.variations(name, source)
    row = {"id": name, "steps_bytes": len("\n".join(steps).encode()),
           "instruction_bytes": len(coding.plan_text(plan).encode()), "withheld": {}}
    for tag, text in (("supervised", source), ("renamed", renamed)):
        scope = {**files, path: text}
        result = coding.discover(task["ticket"], scope, instructions=coding.plan_text(plan))
        require(result["corpus_sha256"] == d.snapshot_id(scope) == reference[tag]["corpus_sha256"],
                "input mismatch")
        reverse = {**plan, "lessons": dict(reversed(plan["lessons"].items()))}
        again, _, patch = d.generate(task, scope, reverse)
        require((result["patch"], result.get("reason")) == (patch, again["reason"]),
                "sensitive to lesson ordering")
        attempt = {"status": result["status"], "exact": result["patch"] == reference[tag]["patch"],
                   "reverse_same": True, **trace(result)}
        if result["patch"]:
            rev, = result["revisions"]
            require(rev["path"] == path and rev["before"] == digest(text.encode()), "wrong file")
            attempt["after"] = digest(rev["updated"].encode())
            require(attempt["after"] == rev["after"], "wrong digest")
            attempt["patch_sha256"] = digest(result["patch"].encode())
            repeated, _, _ = d.generate(task, {**scope, path: rev["updated"]}, plan)
            attempt["repeated"] = repeated["status"]
        else:
            require(not result["revisions"], "partial proposal")
            attempt["reason"] = result["reason"]
        row[tag] = attempt
    for tag, scope in (("collision", {**files, "collision/" + path: source}), ("drift", {**files, path: missing})):
        r, _, _ = d.generate(task, scope, plan)
        row[tag] = r["status"]
    for omitted, partial in omissions(plan):
        r, _, _ = d.generate(task, files, partial)
        row["withheld"][omitted] = r["status"]
    print(name, row["supervised"]["status"], row["renamed"]["status"], flush=True)
    return row


def run(siblings):
    goals = json.loads(GOALS.read_bytes())
    tasks = json.loads(d.CONTRACTS.read_bytes())["cases"]
    evidence = {r["id"]: r for r in json.loads(EVIDENCE.read_bytes())["cases"] if "supervised" in r}
    require(set(goals) == set(evidence), "expected all five linked plans")
    with ThreadPoolExecutor(max_workers=2) as pool:
        jobs = [pool.submit(trial, task, goals[task["id"]], evidence[task["id"]], siblings) for task in tasks
                if task["id"] in goals]
        rows = [job.result() for job in jobs]
    return {"schema": "ocelot.coding_goals.v1", "revision": git(ROOT, "rev-parse", "HEAD").decode().strip(),
            "scope": "Development with the original examples, file selectors and explicit parameters. "
                     "Compare generated bytes with the previously checked sources. No test execution in this run.",
            "engine_sha256": digest(coding._ENGINE.read_bytes()),
            "driver_sha256": digest(Path(__file__).read_bytes()), "evidence_sha256": digest(EVIDENCE.read_bytes()),
            "requests_sha256": digest(GOALS.read_bytes()), "cases": rows}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--siblings", type=Path, default=ROOT.parent)
    parser.add_argument("--report", required=True, type=Path)
    args = parser.parse_args()
    args.report.write_text(json.dumps(run(args.siblings.resolve()), indent=2) + "\n")
