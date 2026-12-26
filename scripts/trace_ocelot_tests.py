"""Optional pytest plugin for file-level evidence of Python execution.

With Python 3.12+ pass -p scripts.trace_ocelot_tests --ocelot-calls PATH.
Observe functions entered during the test run, including fixtures and
helper threads. Module and class bodies, collection and other processes
are outside the measurement. A call is no guarantee of a useful effect.
"""
from __future__ import annotations

import inspect
import json
from pathlib import Path
import subprocess
import sys

from scripts.audit_ocelot_utilisation import LIBRARIES, ROOT


def pytest_addoption(parser):
    parser.addoption("--ocelot-calls", type=Path, metavar="FILE",
                     help="Record runtime modules with a Python function entered during this run")


class CallRecorder:
    def __init__(self, path):
        self.path = path
        self.start_commit = self._head()
        self.tool = None
        self.prefix = str(ROOT) + "/"
        self.entered = set()
        self.suites = set()

    @staticmethod
    def _head():
        return subprocess.check_output(
            ["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip()

    def _enter(self, code, offset):
        if code.co_flags & inspect.CO_OPTIMIZED:
            filename = code.co_filename
            if filename.startswith(self.prefix):
                name = filename[len(self.prefix):]
                if name.startswith(LIBRARIES):
                    self.entered.add(name)
        # PY_START only needs to be observed once per code object.
        return sys.monitoring.DISABLE

    def pytest_runtest_logstart(self, nodeid, location):
        self.suites.add(nodeid.split("::", 1)[0])
        if self.tool is None:
            mon = sys.monitoring
            for number in (3, 4):
                if mon.get_tool(number) is None:
                    mon.use_tool_id(number, "ocelot-calls")
                    self.tool = number
                    break
            if self.tool is None:
                raise RuntimeError("No free monitoring ID for Ocelot call coverage")
            mon.register_callback(self.tool, mon.events.PY_START, self._enter)
            mon.set_events(self.tool, mon.events.PY_START)

    def close(self):
        if self.tool is not None:
            mon = sys.monitoring
            mon.set_events(self.tool, 0)
            mon.register_callback(self.tool, mon.events.PY_START, None)
            mon.free_tool_id(self.tool)
            self.tool = None

    def pytest_sessionfinish(self, session, exitstatus):
        self.close()
        data = {
            "schema": "ocelot.utilisation.calls.v1",
            "start_commit": self.start_commit,
            "commit": self._head(),
            "exit": int(exitstatus), "suites": sorted(self.suites),
            "called": sorted(self.entered),
        }
        self.path.write_text(json.dumps(data, indent=2, sort_keys=True) + "\n")


def pytest_configure(config):
    target = config.getoption("--ocelot-calls")
    if target is None:
        return
    if not hasattr(sys, "monitoring"):
        import pytest
        raise pytest.UsageError("--ocelot-calls needs Python 3.12 or newer")
    recorder = CallRecorder(target)
    config.add_cleanup(recorder.close)
    config.pluginmanager.register(recorder)
