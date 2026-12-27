"""Offline Django observer. Entered in a fresh namespace for every measurement."""
import contextlib
import io
import json
from pathlib import Path
import resource
import runpy
import sys
import unittest


def flatten(test):
    if isinstance(test, unittest.TestSuite):
        for part in test:
            yield from flatten(part)
    else:
        yield test


def names(test):
    identity = test.id()
    owner, _, method = identity.rpartition(".")
    return {identity, str(test), test.shortDescription(), f"{method} ({owner})", f"{method} ({identity})"}


def method_id(test):
    # unittest reports subtest failures against a _SubTest instead of
    # the method that owns the parameterized cases.
    if isinstance(test, unittest.case._SubTest):
        return test.test_case.id()
    return test.id()


def requested(suite, labels, *, all_descriptions=False):
    """Account for old and new unittest names, including docstring descriptions."""
    entries = {}
    for test in flatten(suite):
        for name in names(test):
            if name:
                entries.setdefault(name, []).append(test)
    chosen = {}
    tests = []
    for i, key in enumerate(labels):
        matches = entries.get(key, [])
        if len(matches) != 1 and not (all_descriptions and matches and
                                      all(t.shortDescription() == key for t in matches)):
            raise ValueError(f"check {i} matched {len(matches)} methods")
        for test in matches:
            if test.id() in chosen:
                raise ValueError("two requested names resolve to the same check")
            chosen[test.id()] = key
            tests.append(test)
    return unittest.TestSuite(tests), chosen


def run(spec, trace):
    sys.path[:0] = ["/src/tests", "/src", "/deps", "/"]
    from django.test.runner import DiscoverRunner
    from observe import Trace

    selection = {}
    data = {"passed": [], "failed": [], "traces": [], "diagnostics": {}, "skipped": []}
    original = DiscoverRunner.build_suite

    def build(runner, *args, **kwargs):
        subset, aliases = requested(original(runner, *args, **kwargs), spec["names"],
                                    all_descriptions=spec.get("all_descriptions", False))
        selection.update(aliases)
        return subset

    class Result(unittest.TestResult):
        def startTest(self, test):
            super().startTest(test)
            self.coverage = Trace(Path("/src"))
            if trace:
                sys.settrace(self.coverage)

        def stopTest(self, test):
            sys.settrace(None)
            super().stopTest(test)
            key = selection[test.id()]
            if trace:
                data["traces"].extend(t for t in self.coverage.records(key) if t["path"].startswith("django/"))

        def _exc_info_to_string(self, err, test):
            if trace and method_id(test) in selection:
                self.coverage.traceback(err)
                data["diagnostics"][selection[method_id(test)]] = (err[0].__name__ + ": " + str(err[1]))[:768]
            return err[0].__name__

    def execute(runner, suite, **kwargs):
        result = Result()
        suite.run(result)
        if (result.testsRun != len(selection) or result.unexpectedSuccesses
                or result.expectedFailures):
            raise ValueError("incomplete or unexpected test outcomes")
        errors = {method_id(test) for test, _ in result.errors + result.failures}
        skipped = {method_id(test) for test, _ in result.skipped}
        if not (errors | skipped) <= selection.keys():
            raise ValueError("test class, fixture or subtest did not produce a method result")
        # A docstring appears in several test classes on some releases.
        # A grouped control succeeds only when every method passed.
        for key in spec["names"]:
            members = {i for i, name in selection.items() if name == key}
            group = "skipped" if members & skipped else "failed" if members & errors else "passed"
            data[group].append(key)
        data["methods"] = selection.copy()
        return result

    DiscoverRunner.build_suite = build
    DiscoverRunner.run_suite = execute
    sys.argv = ["/src/tests/runtests.py", "--settings=test_sqlite", "--parallel=1",
                "--verbosity=0", *spec["apps"]]
    try:
        runpy.run_path(sys.argv[0], run_name="__main__")
    except SystemExit as exc:
        if exc.code not in (0, 1, None) or bool(exc.code) != bool(data["failed"]):
            raise RuntimeError("test runner disagrees with measured failures") from exc
    observed = [*data["passed"], *data["failed"], *data["skipped"]]
    if not selection or sorted(observed) != sorted(spec["names"]):
        raise ValueError("not all requested checks returned")
    return data


if __name__ == "__main__":
    resource.setrlimit(resource.RLIMIT_CPU, (45, 50))
    resource.setrlimit(resource.RLIMIT_AS, (1536 << 20, 1536 << 20))
    resource.setrlimit(resource.RLIMIT_FSIZE, (32 << 20, 32 << 20))
    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
    with contextlib.redirect_stdout(io.StringIO()):
        output = run(json.loads(Path("/checks.json").read_bytes()), sys.argv[1] == "trace")
    print(json.dumps(output))
