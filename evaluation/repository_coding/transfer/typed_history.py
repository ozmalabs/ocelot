"""Guided TypeScript replays against the SDK and Studio tests. Trusted code only."""
import argparse
from contextlib import closing
from dataclasses import dataclass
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


@dataclass(frozen=True)
class Replay:
    parent: str
    change: str
    source: str
    test: str
    before: str
    after: str
    extra: str
    expected_unit: str
    roots: tuple
    tests: str
    runner: str
    old_count: int
    count: int


SDK = Replay(PARENT, CHANGE, SOURCE, TEST, BEFORE, AFTER, EXTRA, "binary_expression/*",
             ("typescript", "conformance", "examples", "spec"), "test/*.test.ts", "./node_modules/.bin/tsx", 87, 88)

SHORT = """function load(v: Model) {
  const a=parseWorkspace(JSON.stringify(v));
}
function send(v: World) {
  const b=parseWorkspace(JSON.stringify({items: v.rows, extra: []}));
}
"""
CHECK = """  // JSON.stringify would turn an overflowing number into a valid null comparison.
  if(v.scenes.some(c=>c?.comparison!==null && typeof c?.comparison!=='string'))throw Error('Invalid scene comparison');
"""
SECOND = """export function toWorkspace(v:{scenes:{comparison:string|null}[]}) {
  const tmp=parseWorkspace(JSON.stringify({items:v.scenes}));
  return tmp;
}
"""

STUDIO = Replay("792c2e98b7c3b5a59fccb96a44390e025eb97141", "40e6a0321c7b5ab2f96d0b8b05f898e8cda39b6d",
                "graph/src/workspace.ts", "graph/tests/workspace-format.test.mjs",
                SHORT, SHORT.replace("  const ", CHECK + "  const "), SECOND, "function_declaration.body/*",
                ("graph",), "tests/workspace-format.test.mjs", "node", 3, 3)


def measure(study, tree, state, lesson, source):
    wd = tree / study.roots[0]
    tests = sorted(f.relative_to(wd).as_posix() for f in wd.glob(study.tests))
    pin = digest(dict(commit=study.parent, tests={name: sha((wd / name).read_bytes()) for name in tests}))
    trials = []

    def check(name, text):
        require(name == study.source, "unexpected source")
        (tree / name).write_bytes(text.encode())
        subprocess.run(["./node_modules/.bin/tsc", "-p", "tsconfig.json"], cwd=wd, check=True, timeout=120)
        run = subprocess.run([study.runner, "--test", "--test-concurrency=2",
                              "--test-reporter=junit", *tests], cwd=wd, capture_output=True, timeout=120)
        observed = results(run.stdout, run.returncode, wd, tests)
        fingerprint = sha(text.encode())
        trials.append(dict(source=fingerprint, passed=len(observed["passed"]), failed=observed["failed"],
                           cases=digest(sorted(observed["passed"] + observed["failed"]))))
        return dict(sources={name: fingerprint}, suite_sha256=pin, **observed)

    with closing(WorldAdapter.load(state)) as agent:
        answer = agent.preview_working_edits(study.source, source, lesson_ids=lesson, within=True, checker=check)
    actual = apply(dict(path=study.source, working=source), answer)
    record = dict(status=answer["status"], changed=answer["changed"], suite=pin, trials=trials,
                  before=sha(source.encode()), after=sha(actual.encode()),
                  checks=answer.get("checks", {}).get("status"))
    return actual, record


def exercise(repo, modules, study):
    with TemporaryDirectory() as tmp, checkout(repo, study.parent, tmp, roots=study.roots) as tree:
        state = Path(tmp) / "graph"
        wd = tree / study.roots[0]
        shutil.copytree(modules.resolve(strict=True), wd / "node_modules", symlinks=True)
        source = (tree / study.source).read_text()
        with closing(WorldAdapter(seeds=())) as agent:
            plain = agent.preview_working_edits("lesson.ts", study.after, parent=study.before, unit="auto")
            require(plain["pattern"] == "need_unit" and not plain["lesson_ids"], "revisit unassisted teaching")
        with closing(WorldAdapter(seeds=())) as agent:
            taught = agent.preview_working_edits("lesson.ts", study.after, parent=study.before,
                                                 unit="auto", within=True)
            require(taught.get("unit") == study.expected_unit, "unexpected observation unit")
            lesson = taught["lesson_ids"]
            require(taught["pattern"] == "supported" and lesson, "expected a supported lesson")
            agent.save(state)
        with closing(WorldAdapter.load(state)) as agent:
            asked = agent.preview_working_edits(study.source, source, lesson_ids=lesson, within=True)
        require(asked["status"] == "needs_clarification" and not asked["patch"], "unguarded application")
        earlier, old = measure(study, tree, state, lesson, source)
        require(earlier == source and old["checks"] == "already_satisfied"
                and [t["passed"] for t in old["trials"]] == [study.old_count], "earlier suite")
        (tree / study.test).write_bytes(version(repo, study.change, study.test).encode())

        def placements(text):
            return dict(original=text, extra_last=text + study.extra, extra_first=study.extra + text)

        answers = {name: measure(study, tree, state, lesson, text) for name, text in placements(source).items()}
        actual = answers["original"][0]
        repeated, again = measure(study, tree, state, lesson, actual)
        require(repeated == actual and again["checks"] == "already_satisfied"
                and [t["passed"] for t in again["trials"]] == [study.count], "repeated patch")
        target = version(repo, study.change, study.source)
        for name, expected in placements(target).items():
            observed, row = answers[name]
            require(observed == expected and row["checks"] == "selected", f"wrong edit on {name}")
            trials = row["trials"]
            require(len(trials) == (2 if name == "original" else 3), f"missing trial on {name}")
            require(len({trial["cases"] for trial in trials}) == 1, "test identity changed")
            others = [t for t in trials if t["source"] != row["after"]]
            require([t["source"] for t in trials if t["passed"] == study.count and not t["failed"]] == [row["after"]]
                    and len(others) == len(trials) - 1
                    and all(t["passed"] == study.count - 1 and len(t["failed"]) == 1 for t in others),
                    "expected exactly one clean candidate")
        programs = dict(node="node", typescript="./node_modules/.bin/tsc")
        if study.runner != "node":
            programs["tsx"] = study.runner
        tools = {name: subprocess.check_output([tool, "--version"], cwd=wd, text=True).strip()
                 for name, tool in programs.items()}
        return dict(parent=study.parent, inspected_change=study.change, file=study.source, supplied_test=study.test,
                    tools=tools, demonstration=digest([study.before, study.after]), plain=plain["pattern"],
                    without_tests=asked["questions"],
                    parent_tests=old, with_regression={name: row for name, (_, row) in answers.items()}, repeat=again)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("repo", type=Path)
    parser.add_argument("node_modules", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--studio", action="store_true", help="use the Studio checkout and its graph dependencies")
    args = parser.parse_args()
    print(write(args.output, exercise(args.repo, args.node_modules, STUDIO if args.studio else SDK)))


if __name__ == "__main__":
    main()
