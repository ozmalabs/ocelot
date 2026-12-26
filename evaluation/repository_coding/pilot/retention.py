"""Compare graph and checkpoint cost for the same five linked plans with two local Rust builds."""
from __future__ import annotations

import argparse
from collections import Counter
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from domains import repository_coding as coding
from evaluation.repository_coding.pilot.dependencies import LINKED
from evaluation.repository_coding.pilot.development import CONTRACTS, variations
from evaluation.repository_coding.run import ROOT, digest, git, require

BASELINE = "97a65483ed1a077f0508dac74417ad567c4e8425"
EVIDENCE = ROOT / "evaluation/reports/ocelot_coding_dependencies_20261226.json"


def samples(siblings):
    results = {r["id"]: r for r in json.loads(EVIDENCE.read_bytes())["cases"]}
    for case in json.loads(CONTRACTS.read_bytes())["cases"]:
        name = case["id"]
        if "supervised" not in results[name]:
            continue
        path, = case["paths"]
        source = git(siblings / case["repo"], "show", f"{case['parent']}:{path}").decode()
        definition = (LINKED / f"{name}.json").read_bytes()
        require(digest(definition) == results[name]["plan_sha256"], "changed lesson")
        plan = json.loads(definition)
        yield name, path, source, plan, results[name]


def teach(cases, snapshot):
    from substrate.world_adapter import WorldAdapter

    agent = WorldAdapter(seeds=())
    ids, cost = {}, Counter()
    try:
        agent.save(snapshot)
        empty = snapshot.stat().st_size
        for name, path, source, plan, evidence in cases:
            result = agent.propose_code_change(coding.plan_text(plan), {path: source})
            require(result["patch"] == evidence["supervised"]["patch"], "changed proposal")
            ids[name] = result["lesson_ids"]
            require(len(ids[name]) == len(plan["lessons"]), "lost demonstration")
            graph = result["native_graph"]
            exported = {n["id"] for n in graph["nodes"] if n["type"] == "CodeIdentifier"}
            used = {e["tgt"] for e in graph["edges"] if e["type"] == "uses_identifier"}
            require(used <= exported, "missing input")
            cost.update(nodes=len(graph["nodes"]), edges=len(graph["edges"]),
                        identifiers=len(exported), consumed=len(used), lessons=len(ids[name]))
        agent.save(snapshot)
        cost.update(added_checkpoint_bytes=snapshot.stat().st_size - empty)
        return {"engine_sha256": digest(coding._ENGINE.read_bytes()), **cost}, ids
    finally:
        agent.close()


def reload(cases, snapshot, ids):
    from substrate.world_adapter import WorldAdapter

    agent = WorldAdapter.load(snapshot)
    try:
        passes = []
        for name, path, source, plan, evidence in cases:
            renamed, _ = variations(name, source)
            result = agent.propose_code_change("\n".join(plan["steps"]), {path: renamed}, lessons=ids[name])
            require(result["patch"] == evidence["renamed"]["patch"], "changed transfer after reload")
            require(set(result["lesson_ids"]) == set(ids[name]), "did not reuse the original lessons")
            passes.append(name)
        require(len(list(agent.s.nodes("CodeDemonstration"))) == sum(map(len, ids.values())), "cloned lessons")
        return passes
    finally:
        agent.close()


def run(siblings, baseline):
    cases = list(samples(siblings))
    require(len(cases) == 5, "incomplete development set")
    require(digest(baseline.read_bytes()) != digest(coding._ENGINE.read_bytes()),
            "supply distinct builds for the comparison")
    supplied = Counter()
    for _, _, _, plan, row in cases:
        supplied.update(full_bytes=len(coding.plan_text(plan).encode()),
                        steps_bytes=len("\n".join(plan["steps"]).encode()),
                        added_source_bytes=sum(len(line[1:].encode())
                                               for line in row["supervised"]["patch"].splitlines(keepends=True)
                                               if line.startswith("+") and not line.startswith("+++ ")))
    with TemporaryDirectory() as folder:
        old = Path(folder) / "before.save"
        new = Path(folder) / "after.save"
        with patch.object(coding, "_ENGINE", baseline):
            before, old_ids = teach(cases, old)
        after, ids = teach(cases, new)
        return {"schema": "ocelot.coding_retention.v1", "declared_baseline_revision": BASELINE,
                "current_revision": git(ROOT, "rev-parse", "HEAD").decode().strip(),
                "scope": "Five independent one-file plans in one empty world. Same host adapter. "
                         "Counts include structural rechecks. Checkpoint growth relative to an empty world. "
                         "Each reload uses only the saved lessons and the steps on renamed sources. "
                         "Instruction bytes exclude lesson IDs and the external source selection.",
                "evidence_sha256": digest(EVIDENCE.read_bytes()), "supplied": supplied,
                "driver_sha256": digest(Path(__file__).read_bytes()), "before": before, "after": after,
                "from_old": reload(cases, old, old_ids), "from_new": reload(cases, new, ids)}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--siblings", type=Path, default=ROOT.parent)
    parser.add_argument("--baseline-engine", required=True, type=Path,
                        help=f"trusted ocelot-code executable you built from {BASELINE}")
    parser.add_argument("--report", type=Path, required=True)
    args = parser.parse_args()
    result = run(args.siblings.resolve(), args.baseline_engine.resolve())
    args.report.write_text(json.dumps(result, indent=2) + "\n")
