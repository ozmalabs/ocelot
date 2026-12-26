"""Compare the Linux platform marker and both Android trigger lists locally."""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import sys

from packaging.requirements import Requirement
import yaml

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from domains.repository_coding import propose
from evaluation.repository_coding.followup import PROBES
from evaluation.repository_coding.run import CRATE, digest, execute, git, require

PACKAGE = "controller/requirements.txt"
INITIAL = ROOT / "evaluation/reports/ocelot_coding_followup_20261226.json"


def dependencies(text):
    return [Requirement(line.split("#")[0]) for line in text.splitlines() if line.split("#")[0].strip()]


def observe(files, original, workflow, paths):
    result = {}
    tree = yaml.load(files[workflow], Loader=yaml.BaseLoader)
    for event in ("push", "pull_request"):
        triggers = tree["on"][event]["paths"]
        for path in paths:
            result[f"{event} watches {path}"] = triggers.count(path) == 1
        triggers[:] = [p for p in triggers if p not in paths]
    result["other workflow settings unchanged"] = tree == yaml.load(original[workflow], Loader=yaml.BaseLoader)
    deps = dependencies(files[PACKAGE])
    package, = [d for d in deps if d.name == "evdev"]
    for platform in ("linux", "darwin", "win32"):
        selected = package.marker is None or package.marker.evaluate({"sys_platform": platform})
        result[f"evdev selection on {platform}"] = selected == (platform == "linux")
    package.marker = None
    result["other packages, extras and version limits unchanged"] = deps == dependencies(original[PACKAGE])
    return {key: sorted(name for name, ok in result.items() if ok == desired)
            for key, desired in (("passed", True), ("failed", False))}


def replay(siblings):
    project, commit, workflow, paths = PROBES[0]
    repo = siblings / project
    parent = git(repo, "rev-parse", commit + "^").decode().strip()
    original = {k: git(repo, "show", f"{parent}:{k}").decode() for k in paths}
    initial, = (p for p in json.loads(INITIAL.read_bytes())["partial_probes"] if p["commit"] == commit)
    limit = "Limit evdev to Linux."
    watch = "Watch supplied files on push and pull_request."
    programs = {"frozen_triggers": initial["instructions"], "explicit": [limit, watch],
                "without_marker": [watch], "without_triggers": [limit]}
    versions = {"parent": original}
    for key, lines in programs.items():
        command = "\n".join(["In matching file", *lines])
        result = propose(command, original)
        require(result["status"] == "proposed", str(result.get("reason")))
        files = {r["path"]: r.get("updated", original[r["path"]]) for r in result["revisions"]}
        require(propose(command, files)["status"] == "already_satisfied", "unstable edit")
        versions[key] = files
    require(digest(versions["frozen_triggers"][workflow].encode()) == initial["output_sha256"],
            "pre-inspection proposal drifted")
    versions["reference"] = {k: git(repo, "show", f"{commit}:{k}").decode() for k in paths}
    results = {label: {**observe(files, original, workflow, paths),
                       "sources": {k: digest(text.encode()) for k, text in files.items()}}
               for label, files in versions.items()}
    require(not results["reference"]["failed"] and not results["explicit"]["failed"], "missing behavior")
    inputs = [Path(__file__), INITIAL, Path(__file__).with_name("followup.py"),
              ROOT / "domains/repository_coding.py", CRATE / "Cargo.lock",
              CRATE / "Cargo.toml", *sorted((CRATE / "src").rglob("*.rs"))]
    return {
        "schema": "ocelot.repository_android.v1", "repo": project, "parent": parent, "commit": commit,
        "scope": "The trigger proposal was pinned before reading the reference patch. "
                 "Requirement support was added after reading it. Local YAML and dependency "
                 "checks only. No installation, Android build, emulator or hosted CI.",
        "inputs": {str(p.relative_to(ROOT)): digest(p.read_bytes()) for p in inputs},
        "programs": programs, "outcomes": results,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--siblings", type=Path, default=ROOT.parent)
    parser.add_argument("--report", type=Path, required=True)
    args = parser.parse_args()
    execute(ROOT, os.environ, ["cargo", "build", "--locked", "--manifest-path", CRATE / "Cargo.toml"])
    result = replay(args.siblings.resolve())
    print({k: len(v["passed"]) for k, v in result["outcomes"].items()})
    args.report.write_text(json.dumps(result, indent=2) + "\n")
