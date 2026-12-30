"""Measure failed-call evidence on ten exposed revisions. Never change their first grades."""
import argparse
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory

from domains.repository_checks import suite_checks
from substrate.world_adapter import WorldAdapter
from ..repair.fixtures import write
from . import inputs, native_examples, native_library as lab


def entrypoint(names):
    # Keep all test code in the disposable guest. A local unittest
    # module exposes just the same three named public methods.
    suite = "import unittest\n\n\nclass Public(unittest.TestCase):\n"
    for i, name in enumerate(names):
        suite += (f"    def test_{i}(self):\n"
                  f"        unittest.defaultTestLoader.loadTestsFromName({name!r}).debug()\n\n")
    return suite


class Observe:
    def __init__(self, suite, module, source):
        self.suite = suite
        self.module = module
        self.source = source
        self.runs = []

    def coverage(self, path, source):
        if source != self.source or path != self.module or len(self.runs) >= 2:
            raise ValueError("only two original readings expected")
        result = self.suite.run(None)
        if ("invalid" in result or result["failed"] != ["test_public.Public.test_0"]
                or result["passed"] != ["test_public.Public.test_1", "test_public.Public.test_2"]):
            raise ValueError("changed public outcomes")
        self.runs.append(inputs.digest(result["traces"]))
        failed, = result["failed"]
        rows = [row for row in result["traces"] if row["path"] == path]
        if not any(r["check"] == failed for r in rows):
            rows.append(dict(path=path, check=failed, lines=[]))
        return dict(sources={path: inputs.sha(source.encode())}, suite_sha256=self.suite.suite_sha256,
                    passed=result["passed"], failed=result["failed"]), rows

    def __call__(self, path, source):
        raise ValueError("these lessons have no demonstrated parameter and use")


def measure(repo, six, selection, output):
    rows = lab.cohort(selection)
    reports = []
    with TemporaryDirectory() as tmp:
        state, entry = Path(tmp) / "state", Path(tmp) / "test_public.py"
        native_examples.teach(state)
        for row in rows:
            case = lab.load_case(repo, row, six)
            entry.write_text(entrypoint(row["public"]))
            path = row["module"]
            with suite_checks({**case.source, **case.fixtures}, [entry], calls=True) as checks, \
                    closing(WorldAdapter.load(state)) as w:
                tracker = Observe(checks, path, case.source[path])
                answer = w.compare_working_lessons(path, case.source[path], checker=tracker,
                                                   coverage=tracker.coverage, rejected_keyword=True)
                result = answer["lesson_comparison"]
                if (answer["patch"] or result["total"] != 11 or result["eligible"] != 0 or len(tracker.runs) != 2
                        or result["status"] not in ("no_rejected_keyword", "no_lessons")):
                    raise ValueError("unexpected observation")
                reports.append(dict(id=row["id"], evidence=result["rejected_keyword"], status=result["status"],
                                    runs=result["runs"], suite=checks.suite_sha256, traces=tracker.runs))
    print(write(output, dict(inventory=inputs.digest(rows), cases=reports)))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for arg in ("repo", "six", "selection", "output"):
        parser.add_argument(arg, type=Path)
    args = parser.parse_args()
    measure(args.repo, args.six, args.selection, args.output)
