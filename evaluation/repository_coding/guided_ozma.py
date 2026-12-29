"""Supervised transfer on two inspected Ozma files. No edits to the real checkout."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import re
import subprocess
import sys
import tempfile

from . import binding_transfer as study
from .repair.fixtures import write
from .run import environment, execute, git, require

COMMIT = "9480e11d16a1748e59db6af16ef6aa10b1f3a28c"
PARENT = "9251ac6cbc2cf97b23429f05ced2683292006d7a"
BASE = "web/display/tv-home/"
SCORE = BASE + "discovery.js"
SUITE = BASE + "discovery.test.mjs"
RANK = """\
const id = book => (shelf.includes(book.id) ? 1 : 0);
const name = entry => (past.includes(entry.name) ? 1 : 0);
"""
WEIGHTED = """\
const id = book => (shelf.includes(book.id) ? 1/(1+shelf.indexOf(book.id)) : 0);
const name = entry => (past.includes(entry.name) ? 1/(1+past.indexOf(entry.name)) : 0);
"""


def original(work, sources):
    for path, data in sources.items():
        dest = work / path
        dest.parent.mkdir(exist_ok=True, parents=True)
        dest.write_bytes(data.encode())
    for args in (["init", "-q"], ["add", "."], ["commit", "-qm", "before"]):
        subprocess.run(["git", "-c", "user.name=Teacher", "-c", "user.email=teacher@example.org",
                        "-c", "core.hooksPath=/dev/null", "-c", "commit.gpgSign=false", *args],
                       cwd=work, check=True, timeout=20)


def cli(work, *options):
    command = [sys.executable, "-m", "scripts.ocelot_code", "--json", "--root", str(work), *map(str, options)]
    result = subprocess.run(command, stdout=subprocess.PIPE, timeout=90)
    require(result.returncode in (0, 2) and result.stdout, "CLI failed")
    return json.loads(result.stdout)


def discovery(repo, scratch):
    before = study.version(repo, PARENT, SCORE)
    work = scratch / "score"
    original(work, {"give.js": RANK, SCORE: before})
    (work / "give.js").write_text(WEIGHTED)
    records = {}
    for kind in ("ternary_expression", "arrow_function/*", "ternary_expression/*"):
        state = scratch / kind.partition("/")[0] / ("fine" if "/" in kind else "coarse")
        state.parent.mkdir(exist_ok=True)
        lesson = cli(work, "--learn-edits", "--file", "give.js", "--unit", kind, "--save-session", state)
        require(lesson["given"] == [1, 2] and not lesson["patch"], "bad demonstration")
        recall = ["--file", SCORE, "--load-session", state, "--recall-edits", lesson["lesson_ids"][0]]
        reply = cli(work, *recall)
        actual = study.apply(dict(working=before, path=SCORE), reply)
        records[kind] = dict(learned=lesson["pattern"], changed=reply["changed"], after=reply["after"])
        if kind != "ternary_expression/*":
            require(not reply["patch"], "coarser view unexpectedly matched")
    require(actual == study.version(repo, COMMIT, SCORE), "scoring change did not transfer")
    require((work / SCORE).read_text() == before, "preview wrote to the source")
    (work / SCORE).write_text(actual)
    require(not cli(work, *recall)["patch"], "scoring applied twice")
    return dict(examples=2, example_bytes=len((RANK + WEIGHTED).encode()), views=records,
                target_positions=0, exact=True), before, actual


def check_score(repo, scratch, before, actual):
    tests = git(repo, "show", COMMIT + ":" + SUITE)
    root = scratch / "checks"
    root.mkdir()
    env = environment(root)
    (root / "package.json").write_text('{"type":"module"}\n')
    (root / "discovery.test.mjs").write_bytes(tests)
    results = {}
    for name, source in [("parent", before), ("preview", actual)]:
        (root / "discovery.js").write_text(source)
        code, log = execute(root, env, ["node", "--test", "--test-reporter=tap", "discovery.test.mjs"],
                            allow_failure=True)
        passed, failed = [int(re.search(r"^# " + key + r" (\d+)$", log, re.M)[1]) for key in ("pass", "fail")]
        require((code, passed, failed) == ((1, 3, 1) if name == "parent" else (0, 4, 0)), log[-1500:])
        if code:
            require("not ok 1 - most recent matching choice wins" in log and "ERR_ASSERTION" in log, log[-1500:])
        results[name] = dict(passed=passed, failed=failed)
    return dict(test_sha256=study.sha(tests), **results)


def run(repo, output, check):
    require(git(repo, "rev-parse", COMMIT + "^").decode().strip() == PARENT, "wrong parent")
    with tempfile.TemporaryDirectory() as folder:
        scratch = Path(folder)
        score, before, actual = discovery(repo, scratch)
        if check:
            score["checks"] = check_score(repo, scratch, before, actual)
        print(write(output, dict(commit=COMMIT, parent=PARENT, score=score)))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--ozma", type=Path, default=Path("../ozma"))
    parser.add_argument("--check", action="store_true", help="run the pinned Node tests in a temporary directory")
    args = parser.parse_args()
    run(args.ozma, args.output, args.check)
