"""Repeat the original development protocol after specifying identifier dependencies."""
from __future__ import annotations

import argparse
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))

from domains import repository_coding as coding
from evaluation.repository_coding.pilot import development as d
from evaluation.repository_coding.run import digest, git, require

EDITOR = "36b05faf9aa4ec9b58cf1146a999d1e5564ea208"
LINKED = d.PILOT / "linked"
PRIOR = ROOT / "evaluation/reports/ocelot_coding_development_20261226.json"


def count_links(original, linked):
    """Fail if a step or a line of demonstrated code changed."""
    plain, revised = json.loads(original), json.loads(linked)
    count = 0
    for name, item in revised["lessons"].items():
        links = item.pop("inputs", {})
        count += len(links)
        prior = plain["lessons"][name]
        if "vary" in prior:
            prior["vary"] = [s for s in prior["vary"] if s not in links]
    require(plain == revised and count, "only explicit links may vary")
    return count


def run(siblings, work, jobs):
    (work / "logs").mkdir(parents=True, exist_ok=True)
    for path in ("runners/coding", "domains/repository_coding.py", "domains/repository_snapshot.py",
                 d.PLANS, LINKED, Path(d.__file__)):
        require(not git(ROOT, "diff", EDITOR, "--", path), f"replay at {EDITOR}")
    previous = json.loads(PRIOR.read_bytes())
    require(previous["driver_sha256"] == digest(Path(d.__file__).read_bytes()), "changed driver")
    cases = json.loads(d.CONTRACTS.read_bytes())["cases"]
    checks = {c["id"]: c["parent"] for c in json.loads(d.BASE.read_bytes())["cases"]}
    require({p.stem for p in LINKED.glob("*.json")} == set(d.RENAMES), "unexpected plans")
    result = {"schema": "ocelot.coding_dependencies.v1", "editor": EDITOR,
              "scope": "Same development inputs as the previous run plus explicit identifier "
                       "dependencies. All original and renamed outcomes were known during repair.",
              "driver_sha256": digest(Path(__file__).read_bytes()),
              "engine_sha256": digest(coding._ENGINE.read_bytes()),
              "prior_sha256": digest(PRIOR.read_bytes()),
              "contract_sha256": digest(d.CONTRACTS.read_bytes()), "checks_sha256": digest(d.BASE.read_bytes())}
    with ThreadPoolExecutor(max_workers=jobs) as executor:
        pending = [executor.submit(d.trial, case, siblings, work, checks[case["id"]], LINKED)
                   for case in cases]
        result["cases"] = [j.result() for j in pending]
    for row, old in zip(result["cases"], previous["cases"], strict=True):
        name = row["id"]
        require(name == old["id"], "different task order")
        if "supervised" in row:
            row["links"] = count_links((d.PLANS / f"{name}.json").read_bytes(),
                                       (LINKED / f"{name}.json").read_bytes())
            row["same_patch"] = row["supervised"]["patch_sha256"] == old["supervised"]["patch_sha256"]
            for key in ("supervised", "renamed", "conflict", "drift"):
                require(row[key]["corpus_sha256"] == old[key]["corpus_sha256"], "different input")
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--siblings", type=Path, default=ROOT.parent)
    parser.add_argument("--work", type=Path, required=True)
    parser.add_argument("--report", type=Path, required=True)
    parser.add_argument("--jobs", type=int, choices=[1, 2, 3], default=2)
    args = parser.parse_args()
    record = run(args.siblings.resolve(), args.work.resolve(), args.jobs)
    args.report.write_text(json.dumps(record, indent=2) + "\n")
