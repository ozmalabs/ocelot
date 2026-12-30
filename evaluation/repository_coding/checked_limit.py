"""A taught SDK change needing two uses of a new argument. Run trusted histories only."""
import argparse
from contextlib import closing
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from xml.etree import ElementTree

from substrate.world_adapter import WorldAdapter

from . import binding_transfer as study
from .repair.fixtures import write
from .run import digest, environment, execute, git, require, unpack


REVISION = "3355b08c7531aaaac0194354dd5cab9f0371e7f8"
PARENT = "a76864d5c21fcbeae664c26f09bc63359e57a711"
FILE = "python/ozma_sdk/ozmapack_layout.py"
PROJECT = "conformance/suites/python"
EXAMPLES = [
    ("parameters/*", ("def visit(name, remaining): pass", "def count(data, remaining): pass"),
     "remaining", "remaining, limit_error='layout edge limit'"),
    ("string|identifier",
     ("def trim(size, limit_error): check(size, 'layout edge limit')",
      "def report(full, other, limit_error): raise ValueError('layout edge limit' if full else other)"),
     "'layout edge limit'", "limit_error"),
]

# Short, valid branch entries. One child with no budget exceeds the
# byte allowance. Five entries fit the bytes for four but exceed the count.
SUPPORT = '''
import pytest
from ozma_sdk.ozmapack_layout import _guard_branch

def branch(n):
    slot = b'["' + b'0' * 64 + b'",1]'
    return b'["branch",[' + b','.join([slot] * n) + b']]'

def message(children, budget, expected, *args, **kwargs):
    with pytest.raises(ValueError) as exc:
        _guard_branch(branch(children), budget, *args, **kwargs)
    assert str(exc.value) == expected
'''
DEFAULTS = '''
def test_default():
    message(1, 0, 'layout edge limit')
    message(5, 4, 'layout edge limit')

def test_ordinary():
    _guard_branch(branch(1), 1)
'''
LENGTH = '''
def test_length():
    message(1, 0, 'too long', 'too long')
'''
COUNT = '''
def test_count():
    message(5, 4, 'too many', 'too many')
'''
# Hold out different amounts, keyword calls, default and success paths.
EXTRA = '''
@pytest.mark.parametrize("children, budget", [(3, 1), (6, 5), (9, 8)])
def test_named(children, budget):
    message(children, budget, "full", limit_error="full")

def test_success():
    _guard_branch(branch(3), 3, "unused")

def test_earlier_call():
    message(7, 6, "layout edge limit")
'''


def teach(session):
    lessons = []
    with closing(WorldAdapter(seeds=())) as world:
        for unit, snippets, old, new in EXAMPLES:
            parents = {f"sample{i}.py": row + "\n" for i, row in enumerate(snippets)}
            files = {name: text.replace(old, new) for name, text in parents.items()}
            result = world.preview_working_files(files, parents=parents, unit=unit)
            require(result["pattern"] == "supported" and not result["patch"], "unsupported example")
            number, = result["lesson_ids"]
            lessons.append(dict(lesson_id=number))
        world.save(session)
    return lessons


def measure(repo, root, source, suite=None):
    # Only grading sees the other changes from this commit.
    root.mkdir()
    if suite is None:
        unpack(repo, root, REVISION, ["python/ozma_sdk", PROJECT])
        files = [f"{PROJECT}/test_ozmapack_{k}.py" for k in ("layout", "layouts", "rebuild_budget", "sparse")]
    else:
        unpack(repo, root, PARENT, ["python/ozma_sdk"])
        (root / "test_selection.py").write_text(SUPPORT + suite)
        files = ["test_selection.py"]
    (root / FILE).write_text(source)
    env = environment(root)
    env.update(PYTHONPATH=str(root / "python"), PYTEST_DISABLE_PLUGIN_AUTOLOAD="1")
    xml = root / "result.xml"
    code, log = execute(root, env, [sys.executable, "-B", "-m", "pytest", "-q", "-p", "no:cacheprovider",
                                    "--tb=short", "--junitxml", str(xml), *files], allow_failure=True)
    cases = list(ElementTree.parse(xml).iter("testcase"))
    require(code in (0, 1) and cases and all(c.find("error") is None and c.find("skipped") is None for c in cases),
            log[-800:])
    passed, failed = [], []
    for case in cases:
        label = case.get("classname") + "." + case.get("name")
        (passed if case.find("failure") is None else failed).append(label)
    require(bool(code) == bool(failed), "inconsistent pytest report")
    return dict(passed=sorted(passed), failed=sorted(failed))


def trial(repo, root, session, source, steps, suite):
    root.mkdir()
    runs = []
    suite_pin = digest((PARENT + SUPPORT + suite).encode())

    def checker(path, text):
        require(path == FILE, "unexpected file")
        outcome = measure(repo, root / f"run-{len(runs)}", text, suite)
        pin = digest(text.encode())
        runs.append(dict(version=pin, **outcome))
        return dict(sources={path: pin}, suite_sha256=suite_pin, **outcome)

    with closing(WorldAdapter.load(session)) as world:
        result = world.preview_edit_sequence(FILE, source, steps, checker=checker, together=True)
    actual = study.apply(dict(path=FILE, working=source), result)
    require(result["after"] == digest(actual.encode()), "applied bytes differ from the preview")
    require(not result["patch"] or runs[-1]["version"] == result["after"] and not runs[-1]["failed"],
            "unconfirmed preview")
    return actual, dict(status=result["pattern"], after=result["after"], changed=result["changed"],
                        combined=len(result["joint"]["tested"]), runs=len(runs),
                        suite_sha256=suite_pin, observations=study.digest(runs))


def exercise(repo, root):
    require(git(repo, "rev-parse", REVISION + "^").decode().strip() == PARENT, "unexpected SDK revision")
    source = study.version(repo, PARENT, FILE)
    session = root / "session"
    steps = teach(session)
    rows, outputs = {}, {}
    for requirement, suite in (("both", LENGTH + COUNT), ("length", LENGTH), ("count", COUNT)):
        for order, supplied in (("forward", steps), ("reverse", steps[::-1])):
            name = f"{requirement}_{order}"
            outputs[name], rows[name] = trial(repo, root / name, session, source, supplied, DEFAULTS + suite)
            print(name, rows[name]["status"], rows[name]["runs"], rows[name]["changed"], flush=True)
    target = study.version(repo, REVISION, FILE)
    grades = {}
    for name, code in {"parent": source, "target": target, **outputs}.items():
        pin = digest(code.encode())
        if pin not in grades:
            extra = measure(repo, root / (name + "-extra"), code, EXTRA)
            project = measure(repo, root / (name + "-sdk"), code)
            grades[pin] = {k: dict(passed=len(v["passed"]), failed=v["failed"])
                           for k, v in (("extra", extra), ("project", project))}
        if name in rows:
            rows[name]["exact"] = code == target
    return dict(file=FILE, parent=PARENT, revision=REVISION, examples=study.digest(EXAMPLES),
                before=digest(source.encode()), target=digest(target.encode()), trials=rows, grades=grades)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("sdk", type=Path)
    parser.add_argument("report", type=Path)
    parser.add_argument("--check", action="store_true", required=True, help="run the trusted pinned SDK")
    args = parser.parse_args()
    with TemporaryDirectory() as tmp:
        print(write(args.report, exercise(args.sdk, Path(tmp))))


if __name__ == "__main__":
    main()
