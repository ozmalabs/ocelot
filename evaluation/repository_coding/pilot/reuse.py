"""Compare a stored request with explicit lesson IDs on the same ten renamed single-file inputs."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from domains import repository_coding as coding
from evaluation.repository_coding.pilot import development as d, goals, remaining, remaining_matrix
from evaluation.repository_coding.run import ROOT, digest, git, require


def samples(siblings):
    steps = json.loads(goals.GOALS.read_bytes())
    original = {r["id"]: r for r in json.loads(goals.EVIDENCE.read_bytes())["cases"] if "supervised" in r}
    additional = {r["id"]: r for r in json.loads(remaining_matrix.CHECKED.read_bytes())["cases"]}
    parents = {r["id"]: r["parent"] for r in json.loads(d.BASE.read_bytes())["cases"]}
    require(not original.keys() & additional.keys() and original.keys() | additional.keys() == parents.keys(),
            "unexpected plans")
    for case in json.loads(d.CONTRACTS.read_bytes())["cases"]:
        name, path = case["id"], case["paths"][0]
        if name in original:
            record, directory = original[name], goals.LINKED
        else:
            record, directory = additional[name], remaining.PLANS
        source = git(siblings / case["repo"], "show", f"{case['parent']}:{path}").decode()
        raw = (directory / f"{name}.json").read_bytes()
        require(digest(raw) == record["plan_sha256"], "unsealed plan")
        plan = json.loads(raw)
        if name in original:
            plan["steps"] = steps[name]
            renamed, missing = d.variations(name, source)
        else:
            renamed, missing = remaining.variants(name, source)
        yield name, path, source, renamed, missing, plan, record, parents[name]


def assessment(world, proposal, path, prior, result):
    # The Studio suite includes an unchanged HTML file. Check the extra
    # inputs before passing observations for the one source in this preview.
    require({**prior["sources"], path: result["sources"][path]} == result["sources"], "changed support")
    def observation(checks):
        return {"sources": {path: checks["sources"][path]},
                **{k: checks[k] for k in ("suite_sha256", "passed", "failed")}}
    review = world.record_code_checks(proposal["request_id"], parent=observation(prior), candidate=observation(result))
    require(review["status"] == "improved", "failed behavior comparison")
    return len(review["fixed"]), review["preserved"]


def run(siblings, folder):
    from substrate.world_adapter import WorldAdapter

    checkpoint = folder / "taught"
    snapshot = folder / "repeat"
    cases = list(samples(siblings))
    requests, lessons, rows = {}, {}, {}
    world = WorldAdapter(seeds=())
    try:
        world.save(checkpoint)
        empty = checkpoint.stat().st_size
        for name, path, source, _, _, plan, record, prior in cases:
            full = coding.plan_text(plan)
            taught = world.propose_code_change(full, {path: source})
            require(taught["patch"] == record["supervised"]["patch"], "changed original proposal")
            requests[name], lessons[name] = taught["request_id"], taught["lesson_ids"]
            require(len(lessons[name]) == len(plan["lessons"]), "missing demonstrated edits")
            fixed, kept = assessment(world, taught, path, prior, record["supervised"]["checks"])
            rows[name] = {"instruction_bytes": len(full.encode()), "steps_bytes": len("\n".join(plan["steps"]).encode()),
                          "patches": {}, "lessons": len(lessons[name]), "fixed": fixed, "preserved": kept,
                          "plan_sha256": digest(full.encode())}
        world.save(checkpoint)
    finally:
        world.close()
    growth = {}
    for method in ("lessons", "request"):
        world = WorldAdapter.load(checkpoint)
        try:
            for name, path, _, renamed, _, plan, record, _ in cases:
                if method == "lessons":
                    replay = world.propose_code_change("\n".join(plan["steps"]), {path: renamed}, lessons=lessons[name])
                else:
                    replay = world.replay_code_change(requests[name], {path: renamed})
                    require(replay["replayed_from"] == requests[name], "incorrect origin")
                require(replay["patch"] == record["renamed"]["patch"], f"{name} changed renamed patch")
                require(set(replay["lesson_ids"]) == set(lessons[name]), "cloned or missing lesson")
                _, proposal = coding._request_proposal(world, replay["request_id"])
                require(not list(world.inner.neighbours(proposal, "assessed_by")), "inherited assessment")
                checks = record["renamed"]
                fixed, kept = assessment(world, replay, path, checks["parent"], checks["checks"])
                require((fixed, kept) == (rows[name]["fixed"], rows[name]["preserved"]), "different checks")
                rows[name]["patches"][method] = digest(replay["patch"].encode())
            require(len(list(world.s.nodes("CodeBehaviorComparison"))) == 2 * len(cases), "merged comparisons")
            require(len(list(world.s.nodes("CodeDemonstration"))) == sum(map(len, lessons.values())), "cloned lesson")
            world.save(snapshot)
            growth[method] = snapshot.stat().st_size - checkpoint.stat().st_size
            if method == "request":
                for name, path, _, _, missing, _, _, _ in cases:
                    stopped = world.replay_code_change(requests[name], {path: missing})
                    require(not stopped["patch"] and not stopped["revisions"]
                            and stopped["status"] == "needs_clarification", f"{name} drift accepted")
                    rows[name]["drift"] = stopped["status"]
        finally:
            world.close()
    inputs = (Path(__file__), Path(coding.__file__), ROOT / "substrate/world_adapter.py", goals.GOALS, goals.EVIDENCE,
              remaining_matrix.CHECKED, d.BASE, Path(remaining.__file__), Path(d.__file__), d.CONTRACTS)
    return {"schema": "ocelot.reuse_requests.v1", "revision": git(ROOT, "rev-parse", "HEAD").decode().strip(),
            "scope": "One explicit file per plan. Same empty world, saved once and restored twice. Uses earlier "
                     "verified results for byte-identical patches. No sibling programs run. Checkpoint growth "
                     "includes ten new proposals and ten comparisons per method, excluding negative cases.",
            "inputs": {str(p.relative_to(ROOT)): digest(p.read_bytes()) for p in inputs},
            "engine_sha256": digest(coding._ENGINE.read_bytes()), "taught_growth": checkpoint.stat().st_size - empty,
            "repeated_growth": growth, "cases": rows}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--siblings", type=Path, default=ROOT.parent)
    parser.add_argument("--report", type=Path, required=True)
    args = parser.parse_args()
    with TemporaryDirectory() as temp:
        result = run(args.siblings.resolve(), Path(temp))
    args.report.write_text(json.dumps(result, indent=2) + "\n")
