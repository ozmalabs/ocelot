"""Remove one contiguous diff hunk at a time from each direct comparison patch."""
from __future__ import annotations

import argparse
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import re
import subprocess
import sys
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))

from evaluation.repository_coding.pilot.screen import PILOT
from evaluation.repository_coding.pilot.verify import observe
from evaluation.repository_coding.run import digest, git, require


def variants(patch):
    files = []
    for part in re.split(r"(?m)(?=^--- a/)", patch):
        if part:
            header, *hunks = re.split(r"(?m)(?=^@@ -)", part)
            require(hunks and header.startswith("--- a/"), "malformed diff")
            files.append((header, hunks))
    for i, (header, hunks) in enumerate(files):
        for j, hunk in enumerate(hunks):
            subset = ""
            for k, (prefix, changes) in enumerate(files):
                active = [text for m, text in enumerate(changes) if (i, j) != (k, m)]
                if active:
                    subset += prefix + "".join(active)
            yield header.splitlines()[0][6:], hunk.splitlines()[0], subset


def control(case, siblings, patch):
    """Bind the bytes of a proposed diff using only the pinned parent."""
    with TemporaryDirectory() as folder:
        root = Path(folder)
        rows = []
        for name in case["paths"]:
            path = root / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(git(siblings / case["repo"], "show", f"{case['parent']}:{name}"))
            rows.append({"path": name, "before": digest(path.read_bytes())})
        subprocess.run(["git", "apply", "--no-index", "--whitespace=nowarn", "-C1", "-"],
                       cwd=root, input=patch.encode(), check=True)
        for row in rows:
            row["after"] = digest((root / row["path"]).read_bytes())
        return {"patch": patch, "patch_sha256": digest(patch.encode()),
                "changed": [r for r in rows if r["before"] != r["after"]]}


def check_one(case, direct, complete, siblings, work):
    logs = work / "withdrawals"
    logs.mkdir(exist_ok=True, parents=True)
    name = case["id"]
    trials = []
    require(not complete["failed"], "need a passing direct control")
    for index, (file, hunk, patch) in enumerate(variants(direct["patch"]), 1):
        tag = f"without-{index}"
        candidate = control(case, siblings, patch)
        row = {"omitted": index, "path": file, "hunk": hunk, "patch_sha256": candidate["patch_sha256"]}
        log = logs / f"{name}.{tag}.log"
        try:
            observation = observe(case, siblings, work / "build", logs, tag, candidate)
        except RuntimeError:
            output = log.read_text()
            if "error[E" in output or "error: could not compile" in output:
                row["status"] = "build_failed"
            elif any(msg in output for msg in ("SyntaxError", "IndentationError", "NameError",
                                               "ImportError", "ReferenceError")):
                row["status"] = "invalid_program"
            elif "TimeoutError" in output or "Timeout " in output:
                row["status"] = "unmeasured_timeout"
            else:
                raise
        else:
            require(observation["suite_sha256"] == complete["suite_sha256"], "changed suite")
            require(observation["sources"] != complete["sources"], "no withdrawal")
            require(sorted(observation["passed"] + observation["failed"]) == complete["passed"],
                    "changed checks")
            row.update(status="distinguished" if observation["failed"] else "undistinguished",
                       failed=observation["failed"], passed_count=len(observation["passed"]))
        trials.append(row)
        print(name, index, row["status"], flush=True)
        (logs / f"{name}.json").write_text(json.dumps(trials, indent=2) + "\n")
    return {"id": name, "withdrawals": trials}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--siblings", type=Path, default=ROOT.parent)
    parser.add_argument("--work", type=Path, required=True)
    parser.add_argument("--checks", type=Path, required=True)
    parser.add_argument("--report", type=Path, required=True)
    parser.add_argument("--case", action="append")
    args = parser.parse_args()
    contracts = json.loads((PILOT / "contracts.json").read_bytes())
    direct = {c["id"]: c for c in json.loads((PILOT / "direct.json").read_bytes())["cases"]}
    evidence = {c["id"]: c for c in json.loads(args.checks.read_bytes())["cases"]}
    with ThreadPoolExecutor(max_workers=3) as pool:
        jobs = [pool.submit(check_one, c, direct[c["id"]], evidence[c["id"]]["direct"],
                            args.siblings.resolve(), args.work.resolve())
                for c in contracts["cases"] if not args.case or c["id"] in args.case]
        result = {"schema": "ocelot.ticket_withdrawals.v1",
                  "scope": "One diff hunk omitted per direct patch trial. A failure indicates "
                           "sensitivity to removal. Compilation and setup failures do not "
                           "establish that the omitted edit is behaviorally necessary.",
                  "checks_sha256": digest(args.checks.read_bytes()), "cases": [j.result() for j in jobs]}
    args.report.write_text(json.dumps(result, indent=2) + "\n")
