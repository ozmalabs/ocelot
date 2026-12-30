"""Repeat the instructed Ozma comparison with every Python file in the package."""
import argparse
from contextlib import closing
from pathlib import Path
import tempfile

from substrate.world_adapter import WorldAdapter
from .compare_lessons import WAITING, teach
from .reached_statement import PROBE, differences
from .repair.fixtures import write
from .repair.select_cases import sha
from .run import require
from .seat_cleanup import FILE, IMPLEMENTATION, PARENT, REVISION, run_tests, support
from .transfer.inputs import digest, version
from .working_files import apply


TRACE = """\
import json
from pathlib import Path
import sys

import pytest

paths = {str(path.resolve()): str(path) for path in Path("agent/multiseat").rglob("*.py")}
seen = {}

@pytest.hookimpl(wrapper=True)
def pytest_runtest_call(item):
    lines = seen[item.name] = {name: set() for name in paths.values()}
    def observe(frame, event, arg):
        path = paths.get(frame.f_code.co_filename)
        if path is not None:
            if event == 'line':
                lines[path].add(frame.f_lineno)
            return observe
    sys.settrace(observe)
    try:
        return (yield)
    finally:
        sys.settrace(None)

def pytest_sessionfinish():
    visits = {name: {k: sorted(v) for k, v in rows.items()} for name, rows in seen.items()}
    Path('traces.json').write_text(json.dumps(visits))
"""


class Observer:
    def __init__(self, tests, extra):
        self.tests, self.extra = tests, extra
        self.suite = digest([tests, TRACE])
        self.runs, self.versions = [], {}

    def measure(self, files, trace):
        tested, failed, visits = run_tests(files, self.tests, trace=trace, trace_module=TRACE, extra_checks=self.extra)
        names = {item.attrib["name"] for item in tested}
        pins = {path: sha(code.encode()) for path, code in files.items()}
        self.versions[digest(pins)] = dict(files)
        result = dict(suite_sha256=self.suite, sources=pins, passed=sorted(names - failed.keys()), failed=sorted(failed))
        self.runs.append(dict(**result, visits=visits))
        return result, [dict(check=name, path=path, lines=rows[path])
                        for name, rows in visits.items() for path in files]

    def coverage(self, snapshot):
        return self.measure(snapshot, True)

    def __call__(self, snapshot):
        return self.measure(snapshot, False)[0]


def compare(state, files, tests, extra):
    observer = Observer(tests, extra)
    with closing(WorldAdapter.load(state)) as w:
        reply = w.compare_file_lessons(files, check_files=observer, coverage=observer.coverage, trial_budget=18)
    survey = reply["lesson_comparison"]
    require(survey["runs"] == len(observer.runs) <= 18, "check inventory exceeded budget")
    pins = apply(dict(sorted(files.items())), reply)
    result = observer.versions[digest(pins)]
    if reply["patch"]:
        require(sum(row["sources"] == pins and not row["failed"] for row in observer.runs) == 2,
                "rendered version lacks two successes")
    trials = [dict(request=row["request"], status=row["status"], runs=row["runs"], lines=row["lines"],
                   instruction=row["instruction"], snapshot=digest({f["path"]: f["after"] for f in row["files"]}))
              for row in survey["alternatives"]]
    first = observer.runs[0]
    reached = {name: {path: len(lines) for path, lines in first["visits"][name].items() if lines}
               for name in first["failed"]}
    report = dict(status=survey["status"], eligible=survey["eligible"], distinct=survey.get("distinct"),
                  runs=survey["runs"], failed=[len(row["failed"]) for row in observer.runs],
                  suite=observer.suite, observations=digest(observer.runs), reached=reached, paths=survey["paths"],
                  alternatives=trials, instruction=reply.get("instruction"), patch=reply["patch"], after=digest(pins))
    return result, report


def experiment(repo):
    files = support(repo, PARENT)
    tests = version(repo, PARENT, FILE)
    with tempfile.TemporaryDirectory() as temp:
        state = Path(temp) / "lessons"
        with closing(WorldAdapter(seeds=())) as teacher:
            teach(teacher)
            teacher.save(state)
        unchanged, original = compare(state, files, tests, 0)
        proposal, stronger = compare(state, files, tests + PROBE, 1)
        again, repeated = compare(state, dict(reversed(files.items())), tests + PROBE, 1)
    require(unchanged == files and original["status"] == "ambiguous", str(original))
    require(stronger["status"] == "selected" and stronger == repeated and proposal == again, str(stronger))
    changed = [path for path in files if proposal[path] != files[path]]
    require(changed == [IMPLEMENTATION], "unexpected file change")
    path, = changed
    change, = differences(files[path], proposal[path])
    require(change in differences(files[path], version(repo, REVISION, path)), "unexpected edit")
    rows, failed, _ = run_tests(proposal, tests + PROBE + WAITING, extra_checks=2)
    require(not failed, str(list(failed)))
    return dict(parent=PARENT, revision=REVISION, tests=FILE, examples=8,
                sources={k: sha(v.encode()) for k, v in files.items()}, original=original, added_check=stronger,
                replay=digest(repeated), independent_run=dict(passed=len(rows), new=1), held=sha(WAITING.encode()))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("repo", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--check", required=True, action="store_true", help="execute the trusted project tests")
    args = parser.parse_args()
    print(write(args.output, experiment(args.repo.resolve())))
