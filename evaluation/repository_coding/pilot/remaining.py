"""Development-only coverage of the other five known ticket contracts."""
from __future__ import annotations

import argparse
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import re

from domains import repository_coding as coding
from domains.repository_snapshot import read_commit
from evaluation.repository_coding.discovery import input_hashes
from evaluation.repository_coding.pilot import development as d
from evaluation.repository_coding.pilot.goals import trace
from evaluation.repository_coding.run import ROOT, digest, git, require

PLANS = d.PILOT / "remaining"
# Local identifiers within fixed source constructs. Never rename user-visible text.
RENAMES = {
    "guest-budget": (r"\bcleanup\b", "deferred_cleanup", 6),
    "document-deltas": (r"\bpage\b", "history_page", 2),
    "edition-picker": (r"\bprovider(?= = str\(item.get| or '\?'\})", "provider_text", 2),
    "discovery-pages": (r"\bpublished\b", "new_offers", 2),
    "traversal-summary": (r"\bbound(?==bindTraversal|\.(visits|complete))", "visited", 3),
}
DRIFT = {
    "guest-budget": ("CHECK(slot=1), id TEXT NOT NULL, revision", "CHECK(1=slot), id TEXT NOT NULL, revision"),
    "document-deltas": ("let page = store", "let page = (&store)"),
    "edition-picker": ("self.catalog_busy = False\n        self.resolving_edition",
                       "self.catalog_busy = bool()\n        self.resolving_edition"),
    "discovery-pages": ("limit=1, at=now", "limit=2, at=now"),
    "traversal-summary": ("if(list.length>100) records.append", "if(list.length>99) records.append"),
}


def variants(name, source):
    pattern, replacement, count = RENAMES[name]
    renamed, occurrences = re.subn(pattern, replacement, source)
    require(occurrences == count and replacement not in source, f"{name} changed rename scope ({occurrences})")
    old, new = DRIFT[name]
    require(source.count(old) == 1, f"{name} changed omission scope")
    return renamed, source.replace(old, new)


def attempt(case, files, plan):
    row, changed, patch = d.generate(case, files, plan)
    row.pop("elapsed_ms")
    if not changed:
        return row, None
    path = case["paths"][0]
    require(list(changed) == [path], "unexpected edit scope")
    again, edits, diff = d.generate(case, {**files, **changed}, plan)
    local = coding.propose(coding.plan_text(plan), {path: files[path]})
    require(local["patch"] == patch, "different local replay")
    row.update(after=digest(changed[path].encode()), patch=patch, schedule=trace(local), repeated=again["status"])
    require(not edits and not diff, "second application generated edits")
    return row, changed[path]


def trial(case, siblings, work, prior):
    name, path = case["id"], case["paths"][0]
    rev, files, _ = read_commit(siblings / case["repo"], case["parent"], include_html=False)
    require(rev == case["parent"] and all(p not in files for p in case["paths"][1:]), "incorrect scope")
    raw = (PLANS / f"{name}.json").read_bytes()
    plan = json.loads(raw)
    require(plan["steps"][0].startswith("In file declaring "), "missing selector")
    source = files[path]
    require(digest(source.encode()) == prior["sources"][path], "different source")
    renamed, missing = variants(name, source)
    result = {"id": name, "parent": rev, "path": path, "plan_sha256": digest(raw),
              "instruction_bytes": len(coding.plan_text(plan).encode()), "lessons": len(plan["lessons"])}
    for key, pool in [("conflict", {**files, f"other/{path}": source}), ("drift", {**files, path: missing})]:
        result[key], _ = attempt(case, pool, plan)
    for key, text in (("supervised", source), ("renamed", renamed)):
        row, updated = attempt(case, {**files, path: text}, plan)
        result[key] = row
        print(name, key, row["status"], row["reason"] or "", flush=True)
        if not work:
            continue
        control = d.materialize(path, source, text) if text != source else None
        baseline = d.measure(case, siblings, work, "parent" if not control else "renamed-parent", control, prior)
        row["parent"] = parent = baseline["checks"]
        require(parent["failed"] == prior["failed"] and parent["passed"] == prior["passed"],
                "changed parent observations")
        if updated is not None:
            target = d.materialize(path, source, updated, row["patch"] if source == text else None)
            row.update(d.measure(case, siblings, work, key, target, prior))
            if row["observation"] == "measured":
                row["comparison"] = d.compare_control(parent, row["checks"], row["patch"])
                print(name, key, row["comparison"]["status"], flush=True)
            else:
                print(name, key, row["observation"], flush=True)
    return result


def run(siblings, work, jobs):
    if work:
        (work / "logs").mkdir(parents=True, exist_ok=True)
    contracts = [t for t in json.loads(d.CONTRACTS.read_bytes())["cases"] if t["id"] in RENAMES]
    controls = {t["id"]: t["parent"] for t in json.loads(d.BASE.read_bytes())["cases"]}
    require({t["id"] for t in contracts} == RENAMES.keys() == DRIFT.keys(), "changed sample")
    engine = digest(coding._ENGINE.read_bytes())
    inputs = input_hashes()
    with ThreadPoolExecutor(max_workers=jobs) as pool:
        futures = [pool.submit(trial, t, siblings, work, controls[t["id"]]) for t in contracts]
        cases = [f.result() for f in futures]
    require(engine == digest(coding._ENGINE.read_bytes()) and inputs == input_hashes(), "changed editor")
    return {"schema": "ocelot.coding_remaining.v1", "revision": git(ROOT, "rev-parse", "HEAD").decode().strip(),
            "scope": "Supervised development on known solutions. Full eligible parents, one selected source each. "
                     "The Studio status element is created by JavaScript. HTML stays unchanged.",
            "engine_sha256": engine, "editor_inputs_sha256": digest(json.dumps(inputs, sort_keys=True).encode()),
            "inputs": {str(p.relative_to(ROOT)): digest(p.read_bytes())
                       for p in (Path(__file__), d.CONTRACTS, d.BASE, Path(d.__file__), d.PILOT / "goals.py")},
            "executed": bool(work), "cases": cases}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--siblings", type=Path, default=ROOT.parent)
    parser.add_argument("--report", required=True, type=Path)
    parser.add_argument("--jobs", type=int, choices=(1, 2), default=2)
    parser.add_argument("--work", type=Path, help="also run the trusted sibling checks on disposable archives")
    args = parser.parse_args()
    run_data = run(args.siblings.resolve(), args.work.resolve() if args.work else None, args.jobs)
    args.report.write_text(json.dumps(run_data, indent=2) + "\n")
