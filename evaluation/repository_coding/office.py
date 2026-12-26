"""A three-file SDK change proposed before inspection of the reference diff.

Only run this on the trusted pinned SDK checkout. The browser and pytest
checks execute code in private directories extracted from git archives.
"""
from __future__ import annotations

import argparse
import ast
from collections import Counter
import json
import os
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from domains.repository_coding import compare, propose
from evaluation.repository_coding.run import (
    CRATE, check, digest, environment, execute, git, require, unpack,
)

CASE = Path(__file__).with_name("office.json")
DRIVER = "tools/check_office_browser.py"
NO_BROWSER = """import pytest, runpy, sys
sys.modules['playwright'] = None
sys.modules['playwright.sync_api'] = None
try:
    runpy.run_path(sys.argv[1])
except pytest.skip.Exception:
    print('module skipped')
else:
    print('module imported')
"""


def hashes(files):
    return {name: digest(text.encode()) for name, text in files.items()}


def observations(source):
    # An edit to a check must preserve the original assertions, calls and
    # their multiplicities. Also execute these scripts, since counting
    # syntax alone cannot tell whether those observations were reached.
    return Counter(ast.dump(node) for node in ast.walk(ast.parse(source))
                   if isinstance(node, (ast.Assert, ast.Call)))


def generate(lines, parent):
    command = "\n".join(lines)
    result = propose(command, parent)
    require(result["status"] == "proposed", result.get("reason") or result["status"])
    files = dict(parent)
    for entry in result["revisions"]:
        name = entry["path"]
        require(entry["before"] == digest(parent[name].encode()), "wrong parent")
        files[name] = entry.get("updated", parent[name])
        require(entry["after"] == digest(files[name].encode()), "wrong candidate")
        require(not (observations(parent[name]) - observations(files[name])),
                f"lost an original assertion or call in {name}")
    require(propose(command, files)["status"] == "already_satisfied", "not idempotent")
    return result, files


def measure(repo, revision, originals, files, suite):
    from playwright.sync_api import sync_playwright

    with TemporaryDirectory(prefix="ocelot-office-") as scratch:
        temp = Path(scratch)
        root = temp / "project"
        root.mkdir()
        unpack(repo, root, revision, ["python/ozma_sdk", "examples/delivery", *originals])
        env = environment(temp)
        env["PYTHONPATH"] = str(root / "python")
        if "OZMA_CHROMIUM" not in env:
            with sync_playwright() as driver:
                env["OZMA_CHROMIUM"] = driver.chromium.executable_path
        for name, text in files.items():
            require((root / name).read_bytes() == originals[name].encode(), "archive mismatch")
            (root / name).write_bytes(text.encode())
        rows = {}
        for script in files:
            if script == DRIVER:
                continue
            _, out = execute(root, env, [sys.executable, "-c", NO_BROWSER, script])
            require(out.strip() in {"module skipped", "module imported"}, out[-600:])
            rows["import without Playwright " + Path(script).name] = out.strip() == "module imported"
            observed = check({"case": "office", "path": script, "tests": script},
                             root, env, None, None)
            require(len(observed["passed"]) == 1 and not observed["failed"], str(observed))
            rows[observed["passed"][0]] = True
        rc, log = execute(root, env, [sys.executable, DRIVER], allow_failure=True)
        ok = rc == 0 and "Chromium: four Office editors" in log
        hidden = (rc != 0 and "Locator.click: Timeout" in log
                  and 'data-command="undo"' in log and "element is not visible" in log)
        require(ok or hidden, log[-1600:])
        rows["mobile Writer undo in Chromium"] = ok
        require(len(rows) == 5, "unexpected observation count")
        for name, text in files.items():
            require((root / name).read_bytes() == text.encode(), "source changed under measurement")
    return {"suite_sha256": suite, "sources": hashes(files),
            "passed": sorted(k for k, v in rows.items() if v),
            "failed": sorted(k for k, v in rows.items() if not v)}


def replay(siblings):
    case = json.loads(CASE.read_bytes())
    repo, base = siblings / case["repo"], case["parent"]
    require(git(repo, "rev-parse", case["commit"] + "^").decode().strip() == base,
            "unexpected SDK ancestry")
    sources = {name: git(repo, "show", f"{base}:{name}").decode()
               for name in case["first_proposal"]}
    steps = case["instructions"]
    first, changed = generate(steps, sources)
    require(hashes(changed) == case["first_proposal"], "initial proposal drifted")
    stronger = [*steps[:-1], steps[-1].rstrip(".") + " verifying aria-expanded from false to true."]
    explicit, checked = generate(stronger, sources)
    # Every file has exactly one instruction. Omit the scope and the
    # instruction together. Recheck the entire bundle on each withdrawal.
    withdrawals = {}
    for i, name in enumerate(sources):
        _, partial = generate(steps[:2*i] + steps[2*i+2:], sources)
        require(partial == {**changed, name: sources[name]}, "unexpected withdrawal scope")
        withdrawals[name] = partial

    pinned = [CASE, Path(__file__), CASE.with_name("run.py"), CRATE / "Cargo.toml",
              CRATE / "Cargo.lock", ROOT / "domains/repository_coding.py",
              *sorted((CRATE / "src").rglob("*.rs"))]
    inputs = {str(p.relative_to(ROOT)): digest(p.read_bytes()) for p in pinned}
    suite = digest(json.dumps([base, inputs], sort_keys=True).encode())
    report = {"schema": "ocelot.office_replay.v1", "inputs": inputs, **case,
              "first_proposal_revision": "2db86019", "explicit_after_review": stronger,
              "target_sha256": {name: digest(git(repo, "show", f"{case['commit']}:{name}"))
                                for name in sources}, "withdrawals": {}}
    for label, files in [("parent_control", sources), ("first", changed), ("explicit", checked),
                         *withdrawals.items()]:
        print("measuring", label, flush=True)
        trial = measure(repo, base, sources, files, suite)
        print("failed", trial["failed"], flush=True)
        if label == "parent_control":
            require(len(trial["failed"]) == 3, "unexpected parent outcomes")
            report[label] = trial
        elif label in withdrawals:
            require(len(trial["failed"]) == 1, "withdrawal did not distinguish one effect")
            report["withdrawals"][label] = trial
        else:
            evaluation = compare(first if label == "first" else explicit, report["parent_control"], trial)
            require(evaluation["status"] == "improved" and not trial["failed"], str(trial))
            evaluation.pop("native_graph")
            report[label] = {**trial, "comparison": evaluation}
    require(sorted(f for obs in report["withdrawals"].values() for f in obs["failed"]) ==
            report["parent_control"]["failed"], "withdrawals did not account for every fix")
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--siblings", type=Path, default=ROOT.parent)
    parser.add_argument("--report", type=Path, required=True)
    args = parser.parse_args()
    execute(ROOT, os.environ, ["cargo", "build", "--locked", "--manifest-path", CRATE / "Cargo.toml"])
    args.report.write_text(json.dumps(replay(args.siblings.resolve()), indent=2) + "\n")
