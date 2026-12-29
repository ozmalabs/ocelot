"""Run explicitly supplied unittest modules inside a disposable Python guest."""

import contextlib
import importlib
import io
import json
from pathlib import Path
import resource
import runpy
import sys
import unittest


def collect(root, modules):
    loader = unittest.TestLoader()
    cases = {}
    for name in modules:
        module = importlib.import_module(name)
        if Path(module.__file__).resolve() != root / (name + ".py"):
            raise ValueError("test module was not loaded from the supplied file")
        if hasattr(module, "load_tests"):
            raise ValueError("module load_tests hooks are unsupported")
        previous = len(cases)
        for attr, cls in sorted(vars(module).items()):
            if not (isinstance(cls, type) and issubclass(cls, unittest.TestCase)
                    and cls.__module__ == name):
                continue
            for method in loader.getTestCaseNames(cls):
                key = f"{name}.{attr}.{method}"
                case = cls(method)
                if key in cases or case.id() != key or len(cases) >= 128:
                    raise ValueError("expected up to 128 distinct local unittest methods")
                cases[key] = case
        if len(cases) == previous:
            raise ValueError(f"no local unittest methods in {name}")
    return cases


@contextlib.contextmanager
def coverage(trace):
    monitor = getattr(sys, "monitoring", None)
    if monitor is None:
        sys.settrace(trace)
        try:
            yield
        finally:
            sys.settrace(None)
        return

    def line(code, number):
        name = code.co_filename
        if name.startswith(trace.prefix):
            trace.lines.setdefault(name[len(trace.prefix):], set()).add(number)
        return monitor.DISABLE

    def returned(code, offset, _result):
        trace.returned(code, offset)
        return monitor.DISABLE

    tool = monitor.COVERAGE_ID
    monitor.use_tool_id(tool, "ocelot")
    try:
        # This interpreter belongs to one guest. A method that ran earlier
        # may have disabled exactly the locations this method will visit.
        monitor.restart_events()
        monitor.register_callback(tool, monitor.events.LINE, line)
        monitor.register_callback(tool, monitor.events.PY_RETURN, returned)
        monitor.set_events(tool, monitor.events.LINE | monitor.events.PY_RETURN)
        yield
    finally:
        monitor.set_events(tool, 0)
        monitor.register_callback(tool, monitor.events.LINE, None)
        monitor.register_callback(tool, monitor.events.PY_RETURN, None)
        monitor.free_tool_id(tool)


def run(root, modules, trace):
    helpers = runpy.run_path("/check.py")
    sys.path.insert(0, str(root))
    cases = collect(root, modules)
    data = {"names": list(cases), "passed": [], "failed": [], "traces": [], "diagnostics": {}}

    class Capture(helpers["Result"]):
        active = None

        def startTest(self, test):
            super().startTest(test)
            self.active = test.id()
            self.trace = helpers["Trace"](root)
            self.diagnostic = ""
            if trace:
                stack.enter_context(coverage(self.trace))

        def addSuccess(self, test):
            super().addSuccess(test)
            data["passed"].append(test.id())

        def _exc_info_to_string(self, err, test):
            if self.active is None:
                raise ValueError("unittest fixture failed outside a method")
            return super()._exc_info_to_string(err, test)

        def stopTest(self, test):
            stack.close()
            if self.diagnostic:
                data["failed"].append(self.active)
                if trace:
                    data["diagnostics"][self.active] = self.diagnostic
            if trace:
                data["traces"].extend(self.trace.records(self.active))
            self.active = None
            super().stopTest(test)

    result = Capture(None)
    with contextlib.ExitStack() as stack:
        unittest.TestSuite(cases.values()).run(result)
    if (result.testsRun != len(cases) or result.skipped or result.expectedFailures
            or result.unexpectedSuccesses or sorted(data["passed"] + data["failed"]) != sorted(cases)):
        raise ValueError("each supplied method must return a normal test outcome")
    return data


if __name__ == "__main__":
    resource.setrlimit(resource.RLIMIT_CPU, (4, 5))
    resource.setrlimit(resource.RLIMIT_AS, (512 << 20, 512 << 20))
    resource.setrlimit(resource.RLIMIT_FSIZE, (8 << 20, 8 << 20))
    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
    try:
        with contextlib.redirect_stdout(io.StringIO()):
            results = run(Path("/src"), sys.argv[2:], sys.argv[1] == "trace")
    except ValueError as exc:
        raise SystemExit(str(exc)) from None
    print(json.dumps(results))
