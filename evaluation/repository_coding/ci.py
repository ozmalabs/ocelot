"""Replay the subsequent SDK CI task on trusted archived input.

Validate workflow data. Execute the named test modules only. Never execute
shell text from a workflow or install dependencies from the checkout.
"""
from __future__ import annotations

import argparse
from collections import Counter
import json
import os
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from xml.etree import ElementTree

import yaml

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from domains.repository_coding import propose
from evaluation.repository_coding.run import (
    CRATE, digest, environment, execute, git, require, unpack,
)

CASE = Path(__file__).with_name("ci.json")
DATA = "examples/delivery/office.json"
DEPENDENCIES = [DATA, "examples/delivery/project.json"]
STEP = "Exercise document operations through all three suite layouts"
GUARD = 'test -x "$OZMA_CHROMIUM"'
PYTEST = "python -m pytest -q "


def workflow(raw, case):
    """Return the relevant settings and everything unrelated, separately."""
    tree = yaml.load(raw, Loader=yaml.BaseLoader)
    selected = set(case["tests"] + [DATA])
    outcomes = {}
    for event in ("push", "pull_request"):
        paths = tree["on"][event]["paths"]
        for name in sorted(selected):
            outcomes[f"{event} watches {name}"] = paths.count(name) == 1
        paths[:] = [path for path in paths if path not in selected]
    step, = (s for s in tree["jobs"]["live-projections"]["steps"] if s.get("name") == STEP)
    lines = step["run"].replace("\\\n", " ").splitlines()
    export, = (i for i, line in enumerate(lines) if line.startswith("export OZMA_CHROMIUM="))
    kept = []
    commands = []
    guards = []
    for i, line in enumerate(lines):
        if line == GUARD:
            guards.append(i)
        elif line.startswith(PYTEST):
            args = line.removeprefix(PYTEST).split()
            commands.append((i, args))
            kept_args = [path for path in args if path not in case["tests"]]
            if kept_args:
                kept.append(PYTEST + " ".join(kept_args))
        else:
            kept.append(line)
    step["run"] = kept
    starts = []
    for name in case["tests"]:
        positions = [i for i, args in commands for path in args if path == name]
        starts.extend(positions)
        outcomes[f"runs {name} in Chromium"] = len(positions) == 1 and positions[0] > export
    outcomes["checks executable before new tests"] = bool(
        len(guards) == 1 and starts and export < guards[0] < min(starts))
    return tree, outcomes, commands


def exercise(repo, case, paths):
    """Re-run the exact selected modules in a disposable local environment."""
    from playwright.sync_api import sync_playwright

    require(Counter(paths) == Counter([case["peer"], *case["tests"]]), "unexpected modules")
    with TemporaryDirectory(prefix="ocelot-ci-") as tmp:
        temp = Path(tmp)
        root = temp / "project"
        root.mkdir()
        unpack(repo, root, case["parent"], ["python/ozma_sdk", *DEPENDENCIES, *paths])
        fixture_pins = {p: digest((root / p).read_bytes()) for p in DEPENDENCIES}
        for path in paths:
            raw = (root / path).read_bytes()
            require(raw == git(repo, "show", f"{case['parent']}:{path}"), "test source differs")
        env = environment(temp)
        env["PYTHONPATH"] = str(root / "python")
        if "OZMA_CHROMIUM" not in env:
            with sync_playwright() as driver:
                env["OZMA_CHROMIUM"] = driver.chromium.executable_path
        require(os.access(env["OZMA_CHROMIUM"], os.X_OK), "missing Chromium")
        xml = temp / "report.xml"
        _, log = execute(root, env, [sys.executable, "-m", "pytest", "-q", "--junitxml", xml, *paths])
        report = ElementTree.parse(xml)
        require(all(report.find(".//" + tag) is None for tag in ("skipped", "error", "failure")), log[-800:])
        names = sorted(t.get("classname") + "::" + t.get("name") for t in report.iter("testcase"))
        for path in paths:
            require(any(Path(path).stem in name.split("::")[0].split(".") for name in names), path)
        return {"passed": names, "modules": paths, "fixtures": fixture_pins}


def replay(siblings):
    case = json.loads(CASE.read_bytes())
    repo, parent = siblings / case["repo"], case["parent"]
    require(git(repo, "rev-parse", case["target"] + "^").decode().strip() == parent, "parent drift")
    originals = {path: git(repo, "show", f"{parent}:{path}").decode() for path in case["inputs"]}
    require({k: digest(v.encode()) for k, v in originals.items()} == case["inputs"], "source drift")
    path = case["workflow"]
    first = case["instructions"]
    guard = first[-1].rstrip(".") + " requiring executable OZMA_CHROMIUM."
    fixture = f'Watch "{DATA}" on push and pull_request.'
    programs = {"first": first, "explicit": [first[0], guard, fixture],
                "without_guard": [*first, fixture], "without_fixture": [first[0], guard],
                "without_tests": [first[0], fixture]}
    versions = {"parent": originals[path]}
    for key, lines in programs.items():
        command = "\n".join(lines)
        result = propose(command, originals)
        require(result["status"] == "proposed", str(result.get("reason")))
        edit, = [r for r in result["revisions"] if "updated" in r]
        require(edit["path"] == path, "changed a supplied test")
        versions[key] = edit["updated"]
        require(propose(command, {**originals, path: versions[key]})["status"] == "already_satisfied",
                "not idempotent")
    require(digest(versions["first"].encode()) == case["proposal_sha256"], "initial proposal drift")
    versions["reference"] = git(repo, "show", f"{case['target']}:{path}").decode()
    control, _, _ = workflow(versions["parent"], case)
    outcomes = {}
    for key, text in versions.items():
        rest, checks, commands = workflow(text, case)
        require(rest == control, f"other workflow settings changed in {key}")
        outcomes[key] = {"sha256": digest(text.encode()),
                         "passed": sorted(k for k, v in checks.items() if v),
                         "failed": sorted(k for k, v in checks.items() if not v)}
    require(not outcomes["reference"]["failed"] and not outcomes["explicit"]["failed"], "missed effect")
    _, _, commands = workflow(versions["explicit"], case)
    invocation, = (args for _, args in commands if case["peer"] in args)
    inputs = [CASE, Path(__file__), CASE.with_name("run.py"), ROOT / "domains/repository_coding.py",
              CRATE / "Cargo.lock", CRATE / "Cargo.toml", *sorted((CRATE / "src").rglob("*.rs"))]
    return {
        "schema": "ocelot.repository_ci.v1", "case": case,
        "first_revision": "a1e22736",
        "scope": "New editor support was written using the subject and parent before inspecting "
                 "the reference patch. That patch informed the executable and fixture requirements. "
                 "The comparison checks workflow settings and local tests, not hosted CI.",
        "inputs": {str(p.relative_to(ROOT)): digest(p.read_bytes()) for p in inputs},
        "programs": programs, "outcomes": outcomes, "other_settings_preserved": True,
        "local_run": exercise(repo, case, invocation),
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--siblings", type=Path, default=ROOT.parent)
    parser.add_argument("--report", type=Path, required=True)
    args = parser.parse_args()
    execute(ROOT, os.environ, ["cargo", "build", "--locked", "--manifest-path", CRATE / "Cargo.toml"])
    result = replay(args.siblings.resolve())
    print({k: len(v["passed"]) for k, v in result["outcomes"].items()})
    print(len(result["local_run"]["passed"]), "pytest checks passed")
    args.report.write_text(json.dumps(result, indent=2) + "\n")
