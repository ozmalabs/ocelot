"""Transport a small, explicit set of installed pytest sources to the guest."""
from importlib import metadata
from pathlib import Path
import re

from .repository_checks import RUNNER, SuiteChecks, _test_files, _pinned_suite, corpus_id, python_view, sha


DISTRIBUTIONS = {
    "pytest": ("_pytest", "pytest"),
    "pluggy": ("pluggy",),
    "iniconfig": ("iniconfig",),
    "packaging": ("packaging",),
    "pygments": ("pygments",),
}
ENTRY = RUNNER.with_name("ocelot_pytest.py")
PACKAGE_PATH = re.compile(r"(?:[A-Za-z_]\w*/)*[A-Za-z_]\w*\.py", re.ASCII)


def framework():
    """Use installed pure Python files only. No site directory or plugin discovery in the guest."""
    files = {}
    remaining = 16 << 20
    for name, packages in DISTRIBUTIONS.items():
        try:
            distribution = metadata.distribution(name)
        except metadata.PackageNotFoundError as exc:
            raise ValueError(f"install pytest and its dependencies, missing {name}") from exc
        for item in distribution.files or ():
            # pytest still ships the top-level py.py compatibility shim.
            if (item.parts[0] not in packages or item.suffix != ".py") and not (
                    name == "pytest" and str(item) == "py.py"):
                continue
            path = Path(item.locate())
            if (not PACKAGE_PATH.fullmatch(str(item)) or not path.is_file()
                    or path.is_symlink() or str(item) in files):
                raise ValueError(f"expected regular Python package files for {name}")
            with path.open("rb") as stream:
                raw = stream.read(remaining + 1)
            remaining -= len(raw)
            if remaining < 0 or len(files) >= 1536:
                raise ValueError("pytest support code exceeds 16 MiB or 1536 files")
            files[str(item)] = raw.decode("utf-8")
        if any(package + "/__init__.py" not in files for package in packages):
            raise ValueError(f"missing installed Python sources for {name}")
    return files


class PytestChecks(SuiteChecks):
    framework = "pytest"

    def __init__(self, sources, added, folder, *, runtime, python_root=".", records=False, conditions=False, routes=False,
                 failures_first=False, assertions=False):
        if type(failures_first) is not bool or (failures_first and (records or conditions or routes or assertions)):
            raise ValueError("failures first requires a separate explicit boolean")
        self.failures_first = failures_first
        local = python_view(sources, python_root)
        if "conftest.py" in added:
            raise ValueError("supply explicit pytest tests without conftest hooks")
        roots = {path.split("/", 1)[0].removesuffix(".py") for path in (*local, *added)}
        if roots.intersection(path.split("/", 1)[0].removesuffix(".py") for path in runtime):
            raise ValueError("a supplied file would shadow the pytest runtime")
        super().__init__(sources, added, folder, python_root=python_root, records=records, conditions=conditions,
                         routes=routes, assertions=assertions)
        self.entry = folder / "observe.py"
        self.entry.write_bytes(ENTRY.read_bytes())
        self.framework_dir = folder / "framework"
        for name, text in runtime.items():
            if not PACKAGE_PATH.fullmatch(name):
                raise ValueError("invalid pytest runtime path")
            path = self.framework_dir / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(text.encode())
        self.suite_sha256 = sha(b"\0".join([b"pytest", self.suite_sha256.encode(), self.entry.read_bytes(),
                                          corpus_id(runtime).encode()]))
        if self.failures_first:
            self.suite_sha256 = sha(b"failures_first\0" + self.suite_sha256.encode())

    def observe(self, probe, revision):
        phase = probe.get("phase")
        if "first" in probe or phase == "failures_first" or (self.failures_first and phase == "confirmation"):
            if (not self.failures_first or probe.get("first") is None
                    or phase != ("failures_first" if revision is None else "confirmation")
                    or {"only", "questions", "watch", "pair_sources", "trace_revision", "revisions"} & probe.keys()):
                raise ValueError("reordering requires a full pytest parent or confirmation")
            return self.measure(revision, trace=revision is None, first=probe["first"])
        return super().observe(probe, revision)

    def invocation(self):
        return ["--ro-bind", str(self.framework_dir), "/framework", "--ro-bind", str(self.entry), "/observe.py",
                "/usr/bin/python3", "-IBS", "/observe.py"]

    def module(self, name):
        file, _, case = name.partition("::")
        if not case or len(name.encode()) > 1024 or not name.isprintable():
            return None
        return file


def pytest_checks(sources, files, *, python_root=".", records=False, conditions=False, routes=False,
                  failures_first=False, assertions=False):
    """Explicit trusted pytest files. Collect and execute only on a native probe."""
    added = _test_files(python_view(sources, python_root), None, files)
    return _pinned_suite(sources, added, python_root=python_root, runtime=framework(),
                         records=records, conditions=conditions, routes=routes, failures_first=failures_first,
                         assertions=assertions)
