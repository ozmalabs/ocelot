"""A guided replay against the SDK's own TypeScript tests. Trusted code only."""
import argparse
from contextlib import closing
from pathlib import Path
import shutil
import subprocess
from tempfile import TemporaryDirectory

from domains.node_checks import results
from substrate.world_adapter import WorldAdapter
from ..binding_transfer import apply
from ..repair.fixtures import checkout, write
from ..run import require
from .inputs import digest, sha, version


PARENT = "2b97c3575f8ebf10377fc5006d989c2f6bc345b7"
CHANGE = "e7dc8c0c83f744c512c823c8f3a519941e3bdbb2"
SOURCE = "typescript/src/web-service.ts"
TEST = "typescript/test/web-service.test.ts"

BEFORE = """function keep(track: Track) {
  if (track.tags.get('topic')?.split('|')[0] !== 'music') return false;
}
function inRange(note: Note) {
  if (note.values.get('station')?.split(':')[0] !== 'local') return true;
}
"""
AFTER = r"""function keep(track: Track) {
  if (track.tags.get('topic')?.split('|', 1)[0]?.replace(/[ \t]+$/, '').toLowerCase() !== 'music') return false;
}
function inRange(note: Note) {
  if (note.values.get('station')?.split(':', 1)[0]?.replace(/[ \t]+$/, '').toLowerCase() !== 'local') return true;
}
"""
EXTRA = """
function display(note: { labels: Map<string, string> }) {
  if (note.labels.get('region')?.split('+')[0] !== 'us') return false;
  return true;
}
"""


def measure(tree, state, lesson, source):
    wd = tree / "typescript"
    tests = sorted(f.relative_to(wd).as_posix() for f in (wd / "test").glob("*.test.ts"))
    pin = digest(dict(commit=PARENT, tests={name: sha((wd / name).read_bytes()) for name in tests}))
    trials = []

    def check(name, text):
        require(name == SOURCE, "unexpected source")
        (tree / name).write_bytes(text.encode())
        subprocess.run(["./node_modules/.bin/tsc", "-p", "tsconfig.json"], cwd=wd, check=True, timeout=120)
        run = subprocess.run(["./node_modules/.bin/tsx", "--test", "--test-concurrency=2",
                              "--test-reporter=junit", *tests], cwd=wd, capture_output=True, timeout=120)
        observed = results(run.stdout, run.returncode, wd, tests)
        fingerprint = sha(text.encode())
        trials.append(dict(source=fingerprint, passed=len(observed["passed"]), failed=observed["failed"],
                           cases=digest(sorted(observed["passed"] + observed["failed"]))))
        return dict(sources={name: fingerprint}, suite_sha256=pin, **observed)

    with closing(WorldAdapter.load(state)) as agent:
        answer = agent.preview_working_edits(SOURCE, source, lesson_ids=lesson, within=True, checker=check)
    actual = apply(dict(path=SOURCE, working=source), answer)
    record = dict(status=answer["status"], changed=answer["changed"], suite=pin, trials=trials,
                  before=sha(source.encode()), after=sha(actual.encode()),
                  checks=answer.get("checks", {}).get("status"))
    return actual, record


def exercise(repo, modules):
    roots = ("typescript", "conformance", "examples", "spec")
    with TemporaryDirectory() as tmp, checkout(repo, PARENT, tmp, roots=roots) as tree:
        state = Path(tmp) / "graph"
        wd = tree / "typescript"
        shutil.copytree(modules.resolve(strict=True), wd / "node_modules", symlinks=True)
        source = (tree / SOURCE).read_text()
        with closing(WorldAdapter(seeds=())) as agent:
            plain = agent.preview_working_edits("lesson.ts", AFTER, parent=BEFORE, unit="auto")
            require(plain["pattern"] == "need_unit" and not plain["lesson_ids"], "revisit unassisted teaching")
        with closing(WorldAdapter(seeds=())) as agent:
            taught = agent.preview_working_edits("lesson.ts", AFTER, parent=BEFORE, unit="auto", within=True)
            lesson = taught["lesson_ids"]
            require(taught["pattern"] == "supported" and lesson, "expected a supported lesson")
            agent.save(state)
        with closing(WorldAdapter.load(state)) as agent:
            asked = agent.preview_working_edits(SOURCE, source, lesson_ids=lesson, within=True)
        require(asked["status"] == "needs_clarification" and not asked["patch"], "unguarded application")
        earlier, old = measure(tree, state, lesson, source)
        require(earlier == source and old["checks"] == "already_satisfied"
                and [t["passed"] for t in old["trials"]] == [87], "earlier suite")
        (tree / TEST).write_bytes(version(repo, CHANGE, TEST).encode())
        answers = {}
        for name, text in (("original", source), ("extra_last", source + EXTRA), ("extra_first", EXTRA + source)):
            answers[name] = measure(tree, state, lesson, text)
        actual = answers["original"][0]
        repeated, again = measure(tree, state, lesson, actual)
        require(repeated == actual and again["checks"] == "already_satisfied"
                and [t["passed"] for t in again["trials"]] == [88], "repeated patch")
        target = version(repo, CHANGE, SOURCE)
        for name, expected in (("original", target), ("extra_last", target + EXTRA), ("extra_first", EXTRA + target)):
            observed, row = answers[name]
            require(observed == expected and row["checks"] == "selected", f"wrong edit on {name}")
            trials = row["trials"]
            require(len(trials) == (2 if name == "original" else 3), f"missing trial on {name}")
            require(len({trial["cases"] for trial in trials}) == 1, "test identity changed")
            require([t["source"] for t in trials if t["passed"] == 88 and not t["failed"]] == [row["after"]]
                    and all(t["passed"] == 87 and len(t["failed"]) == 1 for t in trials if t["source"] != row["after"]),
                    "expected exactly one clean candidate")
        programs = dict(node="node", typescript="./node_modules/.bin/tsc", tsx="./node_modules/.bin/tsx")
        tools = {name: subprocess.check_output([tool, "--version"], cwd=wd, text=True).strip()
                 for name, tool in programs.items()}
        return dict(parent=PARENT, inspected_change=CHANGE, file=SOURCE, supplied_test=TEST, tools=tools,
                    demonstration=digest([BEFORE, AFTER]), plain=plain["pattern"], without_tests=asked["questions"],
                    parent_tests=old, with_regression={name: row for name, (_, row) in answers.items()}, repeat=again)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("repo", type=Path)
    parser.add_argument("node_modules", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    print(write(args.output, exercise(args.repo, args.node_modules)))


if __name__ == "__main__":
    main()
