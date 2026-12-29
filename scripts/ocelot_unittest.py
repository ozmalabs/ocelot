"""Run named unittest methods inside the disposable Python observer only."""

import contextlib
import io
import json
import opcode
from pathlib import Path
import resource
import sys
import unittest

RETURN = {opcode.opmap[key] for key in ("RETURN_VALUE", "RETURN_CONST") if key in opcode.opmap}


class Trace:
    """Collect statement coverage and traceback lines under a single source root."""

    def __init__(self, root):
        self.prefix = str(root) + "/"
        self.lines = {}
        self.frames = {}
        self.seen_returns = {}

    def returned(self, code, offset):
        """A loop exit may jump straight to a return without a line event."""
        filename = code.co_filename
        if not filename.startswith(self.prefix) or offset < 0:
            return None
        key = (id(code), offset)
        if key in self.seen_returns:
            return self.seen_returns[key][1]
        # A trace return event can also be a yield or a propagating
        # exception. Only record an actual return instruction.
        if offset >= len(code.co_code) or code.co_code[offset] not in RETURN:
            return None
        number = next((n for start, stop, n in code.co_lines() if start <= offset < stop), None)
        if number and number > 0:
            self.lines.setdefault(filename[len(self.prefix):], set()).add(number)
            if len(self.seen_returns) < 4096:
                self.seen_returns[key] = (code, number)
            return number
        return None

    def __call__(self, frame, event, arg):
        name = frame.f_code.co_filename
        if not name.startswith(self.prefix):
            return None
        if event == "line":
            path = name[len(self.prefix):]
            self.lines.setdefault(path, set()).add(frame.f_lineno)
        elif event == "return":
            self.returned(frame.f_code, frame.f_lasti)
        return self

    def traceback(self, exc):
        tb = exc[2]
        while tb is not None:
            name = tb.tb_frame.f_code.co_filename
            if name.startswith(self.prefix):
                path = name[len(self.prefix):]
                self.frames.setdefault(path, []).append(tb.tb_lineno)
            tb = tb.tb_next

    def records(self, check):
        return [{"check": check, "path": path, "lines": sorted(self.lines.get(path, ())),
                 "frames": self.frames.get(path, [])}
                for path in sorted(self.lines.keys() | self.frames.keys())]


class Result(unittest.TestResult):
    def __init__(self, trace):
        super().__init__()
        self.trace = trace
        self.diagnostic = ""

    def _exc_info_to_string(self, err, test):
        self.trace.traceback(err)
        self.diagnostic = (err[0].__name__ + ": " + str(err[1]))[:768]
        return self.diagnostic


def run(root, ids, coverage):
    data = {"passed": [], "failed": [], "traces": [], "diagnostics": {}}
    sys.path.insert(0, str(root))
    for key in ids:
        trace = Trace(root)
        result = Result(trace)
        suite = unittest.TestLoader().loadTestsFromName(key)
        if suite.countTestCases() != 1 or next(iter(suite)).id() != key:
            raise ValueError("expected an exact unittest method ID")
        if coverage:
            sys.settrace(trace)
        try:
            suite.run(result)
        finally:
            sys.settrace(None)
        if result.testsRun != 1 or result.skipped or result.expectedFailures or result.unexpectedSuccesses:
            raise ValueError("a requested method did not return a normal test outcome")
        data["passed" if result.wasSuccessful() else "failed"].append(key)
        if coverage:
            data["traces"].extend(trace.records(key))
            if result.diagnostic:
                data["diagnostics"][key] = result.diagnostic
    return data


if __name__ == "__main__":
    resource.setrlimit(resource.RLIMIT_CPU, (4, 5))
    resource.setrlimit(resource.RLIMIT_AS, (512 << 20, 512 << 20))
    resource.setrlimit(resource.RLIMIT_FSIZE, (8 << 20, 8 << 20))
    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
    with contextlib.redirect_stdout(io.StringIO()):
        results = run(Path("/src"), sys.argv[2:], sys.argv[1] == "trace")
    print(json.dumps(results))
