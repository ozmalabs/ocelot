"""Run explicitly supplied pytest files inside the disposable Python guest."""
import contextlib
import io
import json
import os
from pathlib import Path
import resource
import runpy
import sys


def run(root, modules, trace):
    helpers = runpy.run_path("/check.py")
    coverage = runpy.run_path("/suite.py")["coverage"]
    os.environ["PYTEST_DISABLE_PLUGIN_AUTOLOAD"] = "1"
    sys.path.insert(0, "/framework")
    import pytest

    sys.path.insert(1, str(root))
    files = [name + ".py" for name in modules]
    data = {"names": [], "passed": [], "failed": [], "traces": [], "diagnostics": {}}
    phases = []
    first = json.loads(Path("/first.json").read_bytes()) if Path("/first.json").is_file() else None

    class Capture:
        error = None

        def incomplete(self, reason, report):
            crash = getattr(report.longrepr, "reprcrash", None)
            detail = getattr(crash, "message", "").strip().splitlines()
            self.error = reason + (f" ({detail[0][:200]})" if detail else "")

        def pytest_collection_finish(self, session):
            names = [item.nodeid for item in session.items]
            if (not 1 <= len(names) <= 128 or len(set(names)) != len(names)
                    or {n.partition("::")[0] for n in names} != set(files)
                    or any(not isinstance(item, pytest.Function)
                           or item.path.resolve() != root / item.nodeid.partition("::")[0]
                           for item in session.items)):
                raise pytest.UsageError("expected 1–128 distinct pytest cases across all supplied files")
            data["names"] = names
            if first is not None:
                # Keep the collection order for inventory checks. Only the
                # requested execution order can differ from the parent.
                if not first or not set(first) <= set(names) or len(first) != len(set(first)):
                    raise pytest.UsageError("invalid leading checks")
                order = [*first, *(n for n in names if n not in first)]
                by_name = {item.nodeid: item for item in session.items}
                session.items[:] = [by_name[n] for n in order]
                data["execution_order"] = order

        def pytest_collectreport(self, report):
            if not report.passed:
                self.incomplete("pytest did not collect every supplied file", report)

        def pytest_deselected(self, items):
            self.error = "pytest deselected a case"

        @pytest.hookimpl(wrapper=True)
        def pytest_runtest_protocol(self, item):
            self.current = helpers["Trace"](root)
            with coverage(self.current) if trace else contextlib.nullcontext():
                result = yield
            if trace:
                data["traces"].extend(self.current.records(item.nodeid))
            return result

        @pytest.hookimpl(wrapper=True, tryfirst=True)
        def pytest_runtest_makereport(self, item, call):
            report = yield
            name, phase = item.nodeid, call.when
            phases.append((name, phase))
            if report.skipped or hasattr(report, "wasxfail"):
                self.error = f"skipped or marked result in {name}"
            elif phase != "call":
                if not report.passed:
                    self.incomplete(f"pytest {phase} failed in {name}", report)
            elif report.passed and call.excinfo is None:
                data["passed"].append(name)
            elif report.failed and call.excinfo is not None:
                data["failed"].append(name)
                if trace:
                    exc = call.excinfo.value
                    self.current.traceback((type(exc), exc, exc.__traceback__))
                    data["diagnostics"][name] = (type(exc).__name__ + ": " + str(exc))[:768]
            else:
                self.error = f"unexpected pytest result in {name}"
            return report

    ini = Path("/tmp/pytest.ini")
    ini.write_text("[pytest]\n")
    capture = Capture()
    code = pytest.main(["-c", str(ini), "--rootdir=/src", "--basetemp=/tmp/cases", "--noconftest",
                        "--import-mode=importlib", "-p", "no:cacheprovider", "--color=no", "--tb=no",
                        "--disable-warnings", "-q", *files], plugins=[capture])
    if capture.error:
        raise ValueError(capture.error)
    if (code != (pytest.ExitCode.TESTS_FAILED if data["failed"] else pytest.ExitCode.OK)
            or phases != [(n, p) for n in data.get("execution_order", data["names"])
                          for p in ("setup", "call", "teardown")]):
        raise ValueError("incomplete pytest run")
    return data


if __name__ == "__main__":
    resource.setrlimit(resource.RLIMIT_CPU, (4, 5))
    resource.setrlimit(resource.RLIMIT_AS, (512 << 20, 512 << 20))
    resource.setrlimit(resource.RLIMIT_FSIZE, (8 << 20, 8 << 20))
    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
    try:
        with contextlib.redirect_stdout(io.StringIO()):
            results = run(Path("/src"), sys.argv[2:], sys.argv[1] == "trace")
    except (ValueError, ImportError) as exc:
        raise SystemExit(str(exc)) from None
    print(json.dumps(results))
