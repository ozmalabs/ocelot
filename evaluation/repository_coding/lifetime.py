"""Compare two resource lifetime changes against an archived Ozma parent."""
from __future__ import annotations

import argparse
import ast
import json
import os
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from xml.etree import ElementTree

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from domains.repository_coding import propose
from evaluation.repository_coding.run import CRATE, ROOT, check, digest, environment, execute, git, require, unpack

REQUEST = Path(__file__).with_suffix(".json")
PROBES = REQUEST.with_name("handle_checks.py")
UPSTREAM = "tests/unit/controller/test_jellyfin_compat_connections.py"
EXTRA = "tests/unit/controller/test_handle_lifetime_probe.py"
SUPPORT = ["controller", "tests/conftest.py", "tests/unit/conftest.py", "pytest.ini"]
DIRECT = "Close direct handles from sqlite3.connect after use."


def transactions(source):
    return [ast.dump(node) for node in ast.walk(ast.parse(source))
            if isinstance(node, ast.With) and any(isinstance(item.context_expr, ast.Call)
               and ast.unparse(item.context_expr.func) == "self._connect" for item in node.items)]


def generate(request, original):
    scope, factory = request["instructions"]
    programs = {"first": [factory], "direct_only": [DIRECT], "both": [factory, DIRECT]}
    variants = {"parent": original}
    for key, steps in programs.items():
        command = "\n".join([scope, *steps])
        patch = propose(command, original)
        require(patch["status"] == "proposed", str(patch["reason"]))
        revised = {r["path"]: r.get("updated", original[r["path"]]) for r in patch["revisions"]}
        require(propose(command, revised)["status"] == "already_satisfied", "unstable proposal")
        variants[key] = revised
    path, tests = request["path"], request["tests"]
    require(variants["first"][tests] == original[tests], "first attempt changed the tests")
    require(variants["direct_only"][path] == original[path], "direct close changed the factory")
    require(variants["both"] == {path: variants["first"][path], tests: variants["direct_only"][tests]},
            "proposals interfered")
    require(digest(variants["first"][path].encode()) == request["proposal_sha256"], "first proposal drift")
    before = transactions(original[path])
    require(len(before) == 20 and before == transactions(variants["first"][path]), "changed a caller")
    return variants


def observe(repo, request, files):
    with TemporaryDirectory() as folder:
        temp = Path(folder)
        root, env = temp / "snapshot", environment(temp)
        unpack(repo, root, request["parent"], SUPPORT)
        unpack(repo, root, request["commit"], [UPSTREAM])
        for path, source in files.items():
            (root / path).write_text(source)
        (root / EXTRA).write_bytes(PROBES.read_bytes())
        # Keep the upstream assertions and independent probes identical in
        # every arm, including the arm changing the original test fixture.
        trials = [check({**request, "tests": name}, root, env, None, None)
                  for name in (UPSTREAM, EXTRA)]
        env["PYTHONPATH"] = str(root)
        execute(root, env, [sys.executable, EXTRA, request["tests"]])
        xml = ElementTree.parse(root / "results.xml")
        existing = sorted(row.get("name") for row in xml.iter("testcase"))
        require(len(existing) == 5 and xml.find(".//skipped") is None,
                "expected all five original tests to run")
        events = json.loads((root / "observations.json").read_bytes())
        require(events["direct"]["opened"] == 5 and events["production"]["opened"] >= 20,
                "expected real connections in both modules")
        return {
            "sources": {name: digest(text.encode()) for name, text in files.items()},
            "existing": existing,
            "handles": events,
            **{key: sorted(name for trial in trials for name in trial[key]) for key in ("passed", "failed")},
        }


def replay(siblings):
    request = json.loads(REQUEST.read_bytes())
    repo = siblings / request["repo"]
    parent, target = request["parent"], request["commit"]
    require(git(repo, "rev-parse", target + "^").decode().strip() == parent, "unexpected parent")
    original = {k: git(repo, "show", f"{parent}:{k}").decode() for k in (request["path"], request["tests"])}
    require(digest(original[request["path"]].encode()) == request["original_sha256"], "unexpected base")
    title = propose("In matching file\n" + request["subject"], original)
    require(title["status"] == "needs_clarification" and not title["patch"], "unexpected title result")
    versions = generate(request, original)
    versions["reference"] = {k: git(repo, "show", f"{target}:{k}").decode() for k in original}
    outcomes = {}
    for label, data in versions.items():
        trial = observe(repo, request, data)
        print(label, len(trial["passed"]), trial["handles"], flush=True)
        require(trial["existing"] == outcomes.get("parent", trial)["existing"], "different test selection")
        require(len(trial["passed"]) + len(trial["failed"]) == 7, "incomplete lifetime checks")
        require(len(trial["failed"]) == (7 if label in ("parent", "direct_only") else 0),
                f"unexpected producer outcome in {label}")
        for name, event in trial["handles"].items():
            fixed = label in {"both", "reference", "first" if name == "production" else "direct_only"}
            require(event["closed_once"] == (event["opened"] if fixed else 0),
                    f"unexpected handle count for {name} in {label}")
        outcomes[label] = trial
    inputs = [Path(__file__), REQUEST, PROBES, REQUEST.with_name("run.py"),
              ROOT / "domains/repository_coding.py", CRATE / "Cargo.toml", CRATE / "Cargo.lock",
              *sorted((CRATE / "src").rglob("*.rs"))]
    return {
        "schema": "ocelot.repository_lifetime.v1", "case": request,
        "scope": "First production proposal pinned at 06466da3. The second instruction and direct "
                 "close operation were added after reading the patch. The new upstream test module "
                 "is an acceptance input. The editor did not create it.",
        "direct_instruction": DIRECT, "subject_status": title["status"],
        "inputs": {str(p.relative_to(ROOT)): digest(p.read_bytes()) for p in inputs},
        "acceptance": {UPSTREAM: digest(git(repo, "show", f"{target}:{UPSTREAM}"))},
        "unchanged_callers": 20, "outcomes": outcomes,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--siblings", type=Path, default=ROOT.parent)
    parser.add_argument("--report", type=Path, required=True)
    args = parser.parse_args()
    execute(ROOT, os.environ, ["cargo", "build", "--locked", "--manifest-path", CRATE / "Cargo.toml"])
    result = replay(args.siblings.resolve())
    args.report.write_text(json.dumps(result, indent=2) + "\n")
