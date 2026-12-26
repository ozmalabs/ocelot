"""Post-hoc test of the continuity instruction missed by the original endurance suite."""
from __future__ import annotations

import argparse
import asyncio
import json
from pathlib import Path
import runpy
import subprocess
import sys
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))

from evaluation.repository_coding.pilot import development as d
from evaluation.repository_coding.pilot.dependencies import LINKED
from evaluation.repository_coding.pilot.checks import configure
from evaluation.repository_coding.pilot.verify import archive, prepare
from evaluation.repository_coding.run import digest, environment, git, require


def probe():
    """Run the real disposable workers with a single change to their observed projection."""
    exercise = runpy.run_path("scripts/qualify_studio_fleet.py")["exercise"]
    publish = exercise.__globals__["events"]
    outcomes = {}
    for gap in (False, True):
        observed = []

        def project(*args, **kwargs):
            path = publish(*args, **kwargs)
            data = json.loads(path.read_bytes())
            nodes = data["graph"]["nodes"]
            require(len(nodes) >= 2, "need two adjacent events")
            observed.append(len(nodes))
            # Shift a contiguous sequence as if 37 additional nodes had
            # been clipped. In the second trial skip just the final number.
            data["aperture"]["omittedNodes"] += 37
            for node in nodes:
                node["seq"] += 37
            if gap:
                nodes[-1]["seq"] += 1
            path.write_text(json.dumps(data))
            return path

        exercise.__globals__["events"] = project
        with TemporaryDirectory() as temp:
            try:
                result = asyncio.run(asyncio.wait_for(exercise(Path(temp), 8), 30))
            except RuntimeError as exc:
                if not gap or not any(part in str(exc) for part in ("sequence", "noncontiguous")):
                    raise
                status = "rejected"
            else:
                require(result["finished"]["running"] == 0, "unfinished workers")
                status = "accepted"
        require(observed, "no projection exercised")
        outcomes["gap" if gap else "clipped"] = status
    return outcomes


def run(siblings):
    name = "projection-metrics"
    case, = [c for c in json.loads(d.CONTRACTS.read_bytes())["cases"] if c["id"] == name]
    direct, = [c for c in json.loads((d.PILOT / "direct.json").read_bytes())["cases"] if c["id"] == name]
    plan = json.loads((LINKED / f"{name}.json").read_bytes())
    path, = case["paths"]
    source = git(siblings / case["repo"], "show", f"{case['parent']}:{path}").decode()
    cases = {"parent": None, "reference": None, "direct": direct}
    index = plan["steps"].index("Apply continuity in check_events.")
    for variant, steps in (("complete", plan), ("without_continuity", d.without(plan, index))):
        _, changes, patch = d.generate(case, {path: source}, steps)
        cases[variant] = d.materialize(path, source, changes[path], patch)
    result = {"schema": "ocelot.coding_continuity.v1",
              "scope": "Supplement after seeing all solutions. Separate from the original suite.",
              "driver_sha256": digest(Path(__file__).read_bytes()), "id": name, "cases": {}}
    for variant, patch in cases.items():
        with TemporaryDirectory() as folder:
            temp = Path(folder)
            repo = temp / "repo"
            repo.mkdir()
            env = environment(temp)
            sibling = archive(case, siblings, repo)
            hashes = prepare(case, repo, sibling, variant, patch)
            configure(case, repo, env, temp)
            output = subprocess.check_output([sys.executable, __file__, "--probe"], cwd=repo,
                                             env=env, timeout=80)
            require(hashes[path] == digest((repo / path).read_bytes()), "source changed")
            result["cases"][variant] = {"source_sha256": hashes[path], **json.loads(output)}
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--probe", action="store_true", help=argparse.SUPPRESS)
    parser.add_argument("--siblings", type=Path, default=ROOT.parent)
    parser.add_argument("--report", type=Path)
    args = parser.parse_args()
    if args.probe:
        print(json.dumps(probe()))
    elif args.report:
        args.report.write_text(json.dumps(run(args.siblings.resolve()), indent=2) + "\n")
    else:
        parser.error("supply --report")
