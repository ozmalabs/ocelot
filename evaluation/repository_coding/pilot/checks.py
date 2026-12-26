"""Run offline acceptance checks against a prepared, disposable trial tree."""
from __future__ import annotations

import os
from pathlib import Path
import re
import shutil
import struct
import subprocess
import sys
from xml.etree import ElementTree

from evaluation.repository_coding.pilot.screen import PILOT
from evaluation.repository_coding.run import require


def configure(case, root, env, build):
    name = case["id"]
    env.update(CARGO_TARGET_DIR=str(build / name), CARGO_BUILD_JOBS="2",
               CARGO_PROFILE_DEV_DEBUG="0", CARGO_NET_OFFLINE="true", CARGO_PROFILE_TEST_DEBUG="0",
               PYTEST_DISABLE_PLUGIN_AUTOLOAD="1", PYTHONUTF8="1")
    env["PYTHONPATH"] = os.pathsep.join(str(root / path) for path in
                                        ("src", "python", "scripts", "ozma-media-desktop"))
    if case["repo"] == "ozmaos":
        # Inert header from SDK conformance/suites/python/test_appimage_import.py.
        # No executable guest payload or VM. The test only inventories the SquashFS.
        header = bytearray(128)
        header[:11] = b"\x7fELF\x02\x01\x01\x00AI\x02"
        struct.pack_into("<HH", header, 16, 3, 62)
        struct.pack_into("<Q", header, 40, 64)
        struct.pack_into("<HH", header, 58, 64, 1)
        runtime = Path(env["HOME"]) / "stub"
        runtime.write_bytes(header)
        env["APPIMAGE_TEST_RUNTIME"] = str(runtime)
    if name in ("layout-fallback", "traversal-summary"):
        if "OZMA_CHROMIUM" not in env:
            from playwright.sync_api import sync_playwright
            with sync_playwright() as driver:
                env["OZMA_CHROMIUM"] = driver.chromium.executable_path
        env["OZMA_TEST_CHROMIUM"] = env["OZMA_CHROMIUM"]


class Suite:
    def __init__(self, case, root, env, log):
        self.case, self.root, self.env, self.log = case, root, env, log
        self.observed = {}
        self.calls = 0

    def command(self, cmd, cwd=None, *, measure=False, timeout=300):
        self.calls += 1
        result = subprocess.run(cmd, cwd=cwd or self.root, env=self.env, capture_output=True,
                                stdin=subprocess.DEVNULL, text=True, errors="replace", timeout=timeout)
        out = result.stdout + result.stderr
        with self.log.open("a") as f:
            f.write(f"\n$ {cmd}\n{out}\nexit {result.returncode}\n")
        require("ModuleNotFoundError:" not in out and "FileNotFoundError:" not in out,
                "missing fixture or dependency: " + out[-1200:])
        require(result.returncode == 0 or measure, out[-1500:])
        return result.returncode, out

    def pytest(self, args, *, desktop=False):
        root = self.root / "ozma-media-desktop" if desktop else self.root
        xml = Path(self.env["HOME"]) / "results.xml"
        xml.unlink(missing_ok=True)
        prefix = ["xvfb-run", "-a"] if desktop else []
        status, log = self.command([*prefix, sys.executable, "-m", "pytest", "-q", "--tb=short",
                                    "-o", "addopts=", "--junitxml", xml, *args], root, measure=True)
        require(status in (0, 1) and xml.exists(), log[-1300:])
        for item in ElementTree.parse(xml).iter("testcase"):
            label = f"{item.get('classname')}.{item.get('name')}"
            require(label not in self.observed and item.find("error") is None
                    and item.find("skipped") is None, label + " skipped, duplicated or errored")
            self.observed[label] = item.find("failure") is None
        require(self.observed and (status == 0) == all(self.observed.values()), log[-1400:])

    def catalog(self):
        self.command(["cargo", "build", "--offline", "--locked", "-p", "ozmad", "--example",
                      "appimage-guest"], timeout=900)
        output = self.root / "target/release/examples/appimage-guest"
        output.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy(Path(self.env["CARGO_TARGET_DIR"]) / "debug/examples/appimage-guest", output)
        ids = ["document_history_cursor", "document_deltas_checkpoint_replay_and_restore"]
        if self.case["id"] == "guest-budget":
            ids = ["selection", "unknown_exit_retains_shared_budget",
                   "recovery_requires_exact_private_receipt",
                   "guest_budget_multiple_reservations_and_per_installation_exclusion",
                   "guest_budget_change_requires_idle_and_token_recovery",
                   "budget_migrates_a_held_legacy_slot", "bad_receipt_does_not_block_peer_release",
                   "two_recipients_and_active_owner"]
        self.pytest([f"scripts/test_appimage_catalog.py::Catalog::test_{name}" for name in ids])

    def studio(self):
        graph = self.root / "graph"
        self.command(["tsc", "-p", "tsconfig.json"], graph)
        script = Path(self.case["tests"][0])
        js = script.suffix == ".mjs"
        for kind, file in [("existing", "prior_" + script.name), ("updated", script.name)]:
            status, log = self.command(["node" if js else sys.executable, "tests/" + file],
                                       graph, measure=True, timeout=120)
            done = (all(f"passed at {w}px" in log for w in (1440, 390)) if js
                    else "Traversal smoke passed in" in log)
            # The old restore path does not open the expected confirmation.
            missed = ("AssertionError" in log or "TimeoutError" in log and "dialog" in log)
            require((not status and done) or (status and missed), log[-1200:])
            self.observed[kind + "-" + script.name] = not status

    def pages(self):
        status, log = self.command(["cargo", "test", "--offline", "--locked", "--test",
                                    "provider_sync", "--", "--test-threads=1"],
                                   self.root / "ozma-media-parity", measure=True, timeout=1200)
        for test, result in re.findall(r"^test (\S+) \.\.\. (ok|FAILED)$", log, re.M):
            self.observed[test] = result == "ok"
        require(any("discovery_pages_resume_after_restart" in k for k in self.observed)
                and len(self.observed) > 1 and (not status) == all(self.observed.values()), log[-1500:])

    def run(self):
        name = self.case["id"]
        if self.case["repo"] == "ozmaos":
            self.catalog()
        elif self.case["repo"] == "ozmastudio":
            self.studio()
        elif name == "discovery-pages":
            self.pages()
        elif name == "edition-picker":
            self.pytest(["tests/test_picker_recovery.py", "tests/test_gui_xvfb.py",
                         "-k", "test_picker_recovery or delayed_resolution or empty_replacement "
                         "or rejects_invalid_rows or select_mismatch"], desktop=True)
        elif name == "mixed-layouts":
            self.pytest([*self.case["tests"], "conformance/suites/python/test_ozmapack.py"])
        elif name == "interrupted-verification":
            self.pytest([*self.case["tests"], "-k", "parked_report or runner_"])
        elif name in ("layout-fallback", "projection-metrics"):
            self.pytest(self.case["tests"])
            status, log = self.command([sys.executable, PILOT / "controls.py", name], measure=True)
            require(status == 0 or "AssertionError" in log or "CalledProcessError" in log, log[-800:])
            self.observed[name + "-control"] = not status
        else:
            raise ValueError(name)
        return self.observed
