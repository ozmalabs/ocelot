"""Post-pilot observations for three previously undistinguished budget edits."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))

from evaluation.repository_coding.pilot.checks import configure
from evaluation.repository_coding.pilot.screen import PILOT
from evaluation.repository_coding.pilot.verify import archive, prepare
from evaluation.repository_coding.pilot.withdraw import control, variants
from evaluation.repository_coding.run import digest, environment, require


def cli():
    """Read and change the budget as an operator would. A stale update must leave it intact."""
    with TemporaryDirectory() as tmp:
        def call(*args):
            return subprocess.run([sys.executable, "scripts/appimage_catalog.py", tmp, *args],
                                  capture_output=True, timeout=15)
        initial = call("budget")
        if initial.returncode or not initial.stdout.strip():
            return False
        start = json.loads(initial.stdout)
        update = call("set-budget", "0", "2")
        if update.returncode or not update.stdout.strip():
            return False
        state = json.loads(update.stdout)
        stale = call("set-budget", "0", "3")
        return bool(stale.returncode and start["slots"] == start["available"] == 1
                    and state["epoch"] == 1 and state["slots"] == state["available"] == 2
                    and (state["max_memory_mib"], state["max_cpu_millis"]) == (1024, 2000)
                    and json.loads(call("budget").stdout) == state)


def compaction():
    """Force compaction eligibility and stop just before guest staging."""
    from unittest.mock import patch
    from test_appimage_catalog import Catalog, api
    test = Catalog("test_selection")
    test.setUp()
    try:
        other = api["select"](test.root, **test.second)["id"]
        with api["catalog"](test.root) as db:
            db.execute("INSERT INTO running VALUES (1,?,?,?)", (test.key, 1, "a"*32))
        outcomes = []

        class Observed(Exception):
            pass

        def stop(which):
            def observe(*args):
                outcomes.append(which)
                raise Observed()
            return observe

        launch = api["launch"]
        overrides = dict(policy=lambda db, key: (0, 2),
                         document_state=lambda db, key: {"latest": 3},
                         retain=stop("compact"), selected=stop("stage"), recover=lambda root: "held")
        with patch.dict(launch.__globals__, overrides), patch("runpy.run_path", return_value={"run": None}):
            try:
                launch(test.root, other, 1, None, None)
            except Observed:
                pass
        return outcomes == ["stage"]
    finally:
        test.doCleanups()


def run(siblings):
    case = next(c for c in json.loads((PILOT / "contracts.json").read_bytes())["cases"]
                if c["id"] == "guest-budget")
    direct = next(c for c in json.loads((PILOT / "direct.json").read_bytes())["cases"]
                  if c["id"] == case["id"])
    inputs = {"parent": None, "reference": None, "direct": direct}
    for index, (_, _, patch) in enumerate(variants(direct["patch"]), 1):
        if index in (6, 9, 10):
            inputs[f"without-{index}"] = control(case, siblings, patch)
    samples = {}
    for variant, change in inputs.items():
        with TemporaryDirectory() as folder:
            temp = Path(folder)
            root = temp / "repo"
            root.mkdir()
            repo = archive(case, siblings, root)
            sources = prepare(case, root, repo, variant, change)
            env = environment(temp)
            configure(case, root, env, temp)
            result = subprocess.check_output([sys.executable, Path(__file__).resolve(), "--observe"],
                                             cwd=root, env=env, timeout=45)
            samples[variant] = {"sources": sources, **json.loads(result)}
    for variant, sample in samples.items():
        require(sample["cli"] == (variant in {"reference", "direct", "without-6"}), variant)
        require(sample["defer"] == (variant not in {"parent", "without-6"}), variant)
    return {"schema": "ocelot.supplementary_budget_checks.v1",
            "scope": "Designed after the withdrawal experiment. These are additional controls "
                     "and do not contribute to the first checks or ticket score.",
            "source_sha256": digest(Path(__file__).read_bytes()), "outcomes": samples}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--siblings", type=Path, default=ROOT.parent)
    parser.add_argument("--report", type=Path)
    parser.add_argument("--observe", action="store_true")
    args = parser.parse_args()
    if args.observe:
        print(json.dumps({"cli": cli(), "defer": compaction()}))
    elif args.report:
        args.report.write_text(json.dumps(run(args.siblings.resolve()), indent=2) + "\n")
    else:
        parser.error("provide --report")
