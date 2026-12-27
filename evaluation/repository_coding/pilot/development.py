"""Replay frozen instructor plans, one-step withdrawals and source variations on disposable archives."""
from __future__ import annotations

import argparse
from concurrent.futures import ThreadPoolExecutor
import difflib
import json
from pathlib import Path
import re
import subprocess
import sys
import time

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))

from domains import repository_coding as coding
from domains.repository_snapshot import read_commit
from evaluation.repository_coding.pilot.attempts import CONTRACTS, snapshot_id
from evaluation.repository_coding.pilot.screen import PILOT
from evaluation.repository_coding.pilot.verify import compare_control, observe
from evaluation.repository_coding.run import digest, git, require

EDITOR = "37809fca5ad35c1122efdad966a5e56571a2f8db"
PLANS = PILOT / "plans"
BASE = ROOT / "evaluation/reports/ocelot_coding_ticket_checks_20261226.json"

# Within-task perturbations of actual sources. The tests and instructor see no
# renaming table. The last two also exercise references across different steps.
# Scope by literal delimiters so the harness leaves UI strings and public API alone.
RENAMES = {
    "layout-fallback": ("  function layoutChoice(", "  window.ozmaCommandBar", "style", "chooser"),
    "mixed-layouts": ("    def _tree(", "    def _active(", "data", "piece"),
    "restore-landmarks": ("restoreFile('importWorkspace'", "el('exportPreset').onclick", "next", "incoming"),
    "interrupted-verification": ("def runner_activity(", None, "dispatched", "dispatches"),
    "projection-metrics": ("            check_events()\n            projection =",
                           "            rounds += 1", "projection", "reading"),
}
DRIFT = {
    "layout-fallback": ('localStorage.setItem(layoutKey, style.value)', 'sessionStorage.setItem(layoutKey, style.value)'),
    "mixed-layouts": ("add(0, self._store(data, physical=physical))", "add(0, self._store(data))"),
    "restore-landmarks": ("status('Workspace restored.')", "status('Workspace loaded.')"),
    "interrupted-verification": ("dispatched.add((key, data.get('attempt_id')))", "dispatched.update(others)"),
    "projection-metrics": ("revisions[name] = data['revision']", "revisions[name] = data.get('revision')"),
}


def variations(name, source):
    left, right, old, new = RENAMES[name]
    start = source.index(left)
    end = source.index(right, start) if right else len(source)
    changed, n = re.subn(rf"(?<![.\w-]){old}\b", new, source[start:end])
    require(n >= 2 and new not in source[start:end], "bad rename")
    before, after = DRIFT[name]
    require(source.count(before) == 1, "bad negative case")
    return source[:start] + changed + source[end:], source.replace(before, after)


def without(plan, index):
    steps = [s for i, s in enumerate(plan["steps"]) if i != index]
    names = {s.rstrip(".").split()[1] for s in steps if s.startswith(("Apply ", "Adapt "))}
    return {"steps": steps, "lessons": {k: v for k, v in plan["lessons"].items() if k in names}}


def generate(case, pool, plan=None):
    instructions = coding.plan_text(plan) if plan else None
    start = time.monotonic()
    result = coding.discover(case["ticket"], pool, instructions=instructions)
    elapsed_ms = round(1000 * (time.monotonic() - start), 2)
    require(result["corpus_sha256"] == snapshot_id(pool), "different snapshot")
    updated = {}
    for rev in result["revisions"]:
        path = rev["path"]
        require(rev["before"] == digest(pool[path].encode()), "wrong input")
        if rev["before"] != rev["after"]:
            require(rev["after"] == digest(rev["updated"].encode()), "wrong output")
            updated[path] = rev["updated"]
    require(bool(updated) == bool(result["patch"]), "partial proposal")
    row = {"status": result["status"], "reason": result.get("reason"), "elapsed_ms": elapsed_ms,
           "corpus_sha256": result["corpus_sha256"], "changed": sorted(updated),
           "patch_sha256": digest(result["patch"].encode()) if updated else None}
    return row, updated, result["patch"]


def materialize(path, source, target, patch=None):
    if patch is None:
        patch = "".join(difflib.unified_diff(source.splitlines(True), target.splitlines(True),
                                             "a/" + path, "b/" + path))
    return {"changed": [{"path": path, "before": digest(source.encode()), "after": digest(target.encode())}],
            "patch": patch, "patch_sha256": digest(patch.encode())}


def measure(case, siblings, work, variant, control, original):
    log = work / "logs" / f"{case['id']}.{variant}.log"
    try:
        trial = observe(case, siblings, work / "build", log.parent, variant, control)
    except (subprocess.TimeoutExpired, RuntimeError) as exc:
        # The harness refuses to turn setup errors into scored assertions.
        output = log.read_text()
        if isinstance(exc, subprocess.TimeoutExpired) or "TimeoutError" in output:
            return {"observation": "timeout"}
        if any(s in output for s in ("SyntaxError", "NameError", "ReferenceError", "TypeError")):
            return {"observation": "invalid_program"}
        raise
    require(trial["suite_sha256"] == original["suite_sha256"], "suite changed")
    require(sorted(trial["passed"] + trial["failed"]) == sorted(original["passed"] + original["failed"]),
            "different check names")
    return {"observation": "measured", "checks": trial}


def trial(case, siblings, work, baseline, plans):
    name = case["id"]
    revision, pool, _ = read_commit(siblings / case["repo"], case["parent"], include_html=False)
    require(revision == case["parent"], "different commit")
    first, _, _ = generate(case, pool)
    row = {"id": name, "parent": revision, "ticket_only": first}
    file = plans / f"{name}.json"
    if not file.exists():
        return row
    plan = json.loads(file.read_bytes())
    instructions = coding.plan_text(plan)
    require(plan["steps"][0].startswith("In file declaring "), "need one explicit declaration selector")
    path, = case["paths"]
    source = pool[path]
    row.update(plan_sha256=digest(file.read_bytes()), instruction_bytes=len(instructions.encode()),
               lessons=len(plan["lessons"]), editing_steps=len(plan["steps"]) - 1)
    renamed, missing = variations(name, source)
    for tag, sources in [("conflict", {**pool, "collision/" + path: source}),
                         ("drift", {**pool, path: missing})]:
        probe, _, _ = generate(case, sources, plan)
        row[tag] = probe

    # Test the actual submitted bytes and rerun the unchanged plan after the edit.
    for tag, text in [("supervised", source), ("renamed", renamed)]:
        scope = {**pool, path: text}
        attempt, changes, patch = generate(case, scope, plan)
        row[tag] = attempt
        before = baseline
        if tag == "renamed":
            prior = measure(case, siblings, work, "renamed-parent",
                            materialize(path, source, text), baseline)
            attempt["parent"] = before = prior["checks"]
            require(before["passed"] == baseline["passed"] and before["failed"] == baseline["failed"],
                    "perturbation changed the starting behavior")
        if changes:
            require(list(changes) == [path], "scope violation")
            again, _, _ = generate(case, {**scope, **changes}, plan)
            attempt["repeated"] = again["status"]
            control = materialize(path, source, changes[path], patch if tag == "supervised" else None)
            attempt["patch"] = patch
            attempt.update(measure(case, siblings, work, tag, control, baseline))
            if attempt["observation"] == "measured":
                attempt["comparison"] = compare_control(before, attempt["checks"], patch)
        print(name, tag, attempt["status"], attempt.get("comparison", {}).get("status"), flush=True)

    row["withdrawals"] = []
    for i, step in enumerate(plan["steps"][1:], 1):
        attempt, changes, patch = generate(case, pool, without(plan, i))
        attempt["omitted"] = step
        if changes:
            require(list(changes) == [path], "withdrawal changed scope")
            sample = measure(case, siblings, work, f"withdraw-{i}",
                             materialize(path, source, changes[path], patch), baseline)
            attempt["observation"] = sample["observation"]
            if "checks" in sample:
                attempt["failed"] = sample["checks"]["failed"]
                attempt["passed"] = len(sample["checks"]["passed"])
        row["withdrawals"].append(attempt)
        print(name, step, attempt.get("observation", attempt["status"]), len(attempt.get("failed", [])),
              flush=True)
    return row


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--siblings", type=Path, default=ROOT.parent)
    parser.add_argument("--work", type=Path, required=True)
    parser.add_argument("--report", type=Path, required=True)
    parser.add_argument("--jobs", type=int, choices=[1, 2, 3], default=2)
    args = parser.parse_args()
    work = args.work.resolve()
    (work / "logs").mkdir(parents=True, exist_ok=True)
    for path in ("runners/coding", "domains/repository_coding.py", "domains/repository_snapshot.py", PLANS):
        require(not git(ROOT, "diff", EDITOR, "--", path), f"replay at {EDITOR}")
    cases = json.loads(CONTRACTS.read_bytes())["cases"]
    checks = {c["id"]: c["parent"] for c in json.loads(BASE.read_bytes())["cases"]}
    require({f.stem for f in PLANS.glob("*.json")} == set(RENAMES) == set(DRIFT), "unexpected set")
    result = {"schema": "ocelot.coding_development.v1", "editor": EDITOR,
              "scope": "Development after exposure to all solutions. Renaming tests the same plans "
                       "on variations of the same tasks. Withdrawal of one step measures sensitivity.",
              "driver_sha256": digest(Path(__file__).read_bytes()),
              "engine_sha256": digest(coding._ENGINE.read_bytes()),
              "contract_sha256": digest(CONTRACTS.read_bytes()), "checks_sha256": digest(BASE.read_bytes())}
    with ThreadPoolExecutor(max_workers=args.jobs) as executor:
        jobs = [executor.submit(trial, c, args.siblings.resolve(), work, checks[c["id"]], PLANS)
                for c in cases]
        result["cases"] = [j.result() for j in jobs]
    args.report.write_text(json.dumps(result, indent=2) + "\n")


if __name__ == "__main__":
    main()
