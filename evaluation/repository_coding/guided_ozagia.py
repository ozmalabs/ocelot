"""Two inspected Ozagia test changes. Compare previews without running sibling code."""
from __future__ import annotations

import argparse
from pathlib import Path
import tempfile

from . import binding_transfer as study
from .guided_ozma import cli, original
from .repair.fixtures import write
from .run import require


def memory(name, label):
    source = f'''class {name}:
    def staleness(self):
        return {{"freshness": "{label}"}}
'''
    return source, source.replace("(self)", "(self, *, force=False)")


def inbox(name, argument, returns):
    source = f"""def {name}():
    try:
        A.derive = lambda projects, now_ms=None: {returns}
        result = A.inbox([{argument}], None, NOW)
    finally:
        A.derive = original
"""
    return source, source.replace("now_ms=None:", "now_ms=None, **_:")


def trial(repo, commit, path, *given):
    before = study.version(repo, commit + "^", path)
    old, new = ("".join(parts) for parts in zip(*given, strict=True))
    with tempfile.TemporaryDirectory() as folder:
        work = Path(folder) / "work"
        state = Path(folder) / "state"
        original(work, {"give.py": old, path: before})
        (work / "give.py").write_text(new)
        shown = cli(work, "--learn-edits", "--file", "give.py", "--unit", "block/*", "--save-session", state)
        require(len(shown["given"]) == 2 and shown["pattern"] == "supported" and not shown["patch"], "lesson failed")
        recall = ["--file", path, "--load-session", state, "--recall-edits", shown["lesson_ids"][0]]
        require(not cli(work, *recall)["patch"], "whole body match")
        recall.append("--within")
        question = cli(work, *recall)
        require(question["windows"] and not question["patch"], "missing or unconfirmed match")
        # The teacher accepts every offered location before trying the reference.
        sites = [item for row in question["windows"] for item in ("--target-site", row["line"])]
        answer = cli(work, *recall, *sites)
        require(answer["windows"] == question["windows"] and (work / path).read_text() == before, "preview mismatch")
        actual = study.apply(dict(path=path, working=before), answer)
        (work / path).write_text(actual)
        require(not cli(work, *recall)["windows"], "second application")
    require(actual == study.version(repo, commit, path), "unexpected result")
    return dict(commit=commit, path=path, examples=len(given), example_bytes=len((old + new).encode()),
                confirmations=len(answer["windows"]), windows=answer["windows"], exact=True, after=answer["after"])


def run(repo, output):
    memories = trial(repo, "ba41b2fc4d80959643e08b99b2216d0018dc3af2", "tests/test_infra_context.py",
                     memory("One", "good"), memory("Two", "old"))
    attention = trial(repo, "0e4a7a4a758866db7a674e2f676d11ef8d0ba7a7", "tests/test_attention.py",
                      inbox("one", "item", "given"), inbox("two", "state", "offers"))
    print(write(output, [memories, attention]))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--ozagia", type=Path, default=Path("../ozagia"))
    args = parser.parse_args()
    run(args.ozagia, args.output)
