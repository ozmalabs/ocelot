"""Measure named tests on a fresh process with one optional file overlay."""
import json
from pathlib import Path
import subprocess
import tempfile
import time

from domains.repository_checks import Observer, RUNNER, isolated, observed_lines
from .select_cases import sha


GUEST = Path(__file__).with_name("guest.py")


class GuestError(ValueError):
    pass


class DjangoChecks(Observer):
    def __init__(self, sources, tree, python, deps, names, apps, test_sha256, *, timeout=600, grading=False):
        self.tree = tree
        self.python = python.resolve()
        versions = [v for v in ("python3.10", "python3.9", "python3.7") if (self.python / "bin" / v).is_file()]
        if len(versions) != 1:
            raise ValueError("supply a single standalone Python 3.10, 3.9 or 3.7 installation")
        self.version, = versions
        self.deps = deps.resolve()
        self.names = names
        self.deadline = time.monotonic() + timeout
        self.spec = tree.parent / "checks.json"
        payload = json.dumps(dict(apps=apps, names=names, all_descriptions=grading), sort_keys=True).encode()
        self.spec.write_bytes(payload)
        proof = payload + GUEST.read_bytes() + RUNNER.read_bytes() + test_sha256.encode()
        # Keep the original 3.10 receipts verifiable. A supplementary
        # compatibility run has a different suite identity.
        if self.version != "python3.10":
            proof += self.version.encode()
        super().__init__(sources, proof, [])
        self.check_source()

    def check_source(self):
        for path, value in self._sources.items():
            if (self.tree / path).read_bytes() != value.encode():
                raise ValueError("checked implementation differs from input")

    def measure(self, revision=None, *, trace=False):
        overlay = None
        if revision is not None:
            path, code = revision["path"], revision["updated"].encode()
            if path not in self._sources or sha(code) != revision["after"] or sha(
                    self._sources[path].encode()) != revision["before"]:
                raise ValueError("wrong proposed revision")
            file = self.tree.parent / "overlay.py"
            file.write_bytes(code)
            overlay = file, path
        cmd = [*isolated(self.tree, overlay),
               "--ro-bind", self.python, "/python", "--ro-bind", self.deps, "/deps",
               "--ro-bind", self.deps, f"/python/lib/{self.version}/site-packages",
               "--ro-bind", self.spec, "/checks.json", "--ro-bind", GUEST, "/guest.py",
               "--ro-bind", RUNNER, "/observe.py", "--setenv", "TZ", "UTC",
               f"/python/bin/{self.version}", "-IBS", "/guest.py", "trace" if trace else "run"]
        with tempfile.TemporaryFile(dir=self.tree.parent) as out, tempfile.TemporaryFile(dir=self.tree.parent) as err:
            remaining = self.deadline - time.monotonic()
            if remaining <= 0:
                raise TimeoutError("condition budget exceeded")
            try:
                result = subprocess.run(cmd, stdin=subprocess.DEVNULL, stdout=out, stderr=err,
                                        timeout=min(60, remaining))
            except subprocess.TimeoutExpired as exc:
                if time.monotonic() >= self.deadline:
                    raise TimeoutError("condition budget exceeded") from exc
                raise GuestError("test timeout") from exc
            if result.returncode or out.tell() > 7 << 20:
                err.seek(max(0, err.tell() - 1800))
                raise GuestError(err.read().decode(errors="replace") or "invalid guest result")
            out.seek(0)
            try:
                data = json.load(out)
            except ValueError as exc:
                raise GuestError("invalid guest response") from exc
        actual = [*data["passed"], *data["failed"], *data["skipped"]]
        if sorted(actual) != sorted(self.names):
            raise GuestError("inconsistent test inventory")
        return data

    def run(self, revision):
        try:
            data = self.measure(revision, trace=revision is None)
            if data.pop("skipped"):
                raise GuestError("selected method skipped")
            data.pop("methods")
            data["traces"] = observed_lines(self._sources, [row for row in data["traces"]
                                                            if row["path"] in self._sources])
            return data
        except GuestError:
            if revision is None:
                raise
            return dict(passed=[], failed=[], invalid="unavailable result on the proposed revision")
