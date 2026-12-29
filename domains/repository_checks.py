"""I/O for opt-in, trusted local checks of Python source snapshots on Linux."""

from contextlib import contextmanager
from functools import partial
import hashlib
import json
import keyword
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
from types import MappingProxyType

from .repository_snapshot import MAX_BYTES


RUNNER = Path(__file__).resolve().parents[1] / "scripts/ocelot_unittest.py"
SUITE_RUNNER = RUNNER.with_name("ocelot_suite.py")
CONDITION_RUNNER = RUNNER.with_name("ocelot_conditions.py")


def sha(data):
    return hashlib.sha256(data).hexdigest()


def corpus_id(sources):
    digest = hashlib.sha256()
    for path, text in sorted(sources.items()):
        digest.update(path.encode() + b"\0")
        digest.update(hashlib.sha256(text.encode()).digest())
    return digest.hexdigest()


def _python_prefix(python_root):
    if python_root == ".":
        return ""
    if (not isinstance(python_root, str) or not re.fullmatch(r"[a-zA-Z0-9_./+-]{1,512}", python_root)
            or any(p.lower() in ("", ".", "..", ".git", ".ozagia") for p in python_root.split("/"))):
        raise ValueError("supply a relative Python import root")
    return python_root + "/"


def python_view(sources, python_root):
    """Keep the supplied Git inventory separate from the importable Python files."""
    prefix = _python_prefix(python_root)
    if not prefix:
        return sources
    files = {k[len(prefix):]: v for k, v in sources.items() if k.startswith(prefix) and k.endswith(".py")}
    if not files:
        raise ValueError("no Python sources within the import root")
    return files


def observed_lines(sources, traces):
    # CPython 3.10 can emit a virtual line 1 on importing an empty
    # module. It is not a statement. Leave all other validation to Rust.
    return [t for t in traces if not (sources.get(t["path"]) == ""
            and t["lines"] == [1] and not t.get("frames"))]


def isolated(root, overlay=None):
    """A disposable filesystem with a read-only source tree and no network."""
    if not shutil.which("bwrap"):
        raise OSError("local repair checks require bubblewrap (bwrap)")
    args = ["bwrap", "--unshare-all", "--new-session", "--die-with-parent", "--clearenv",
            "--ro-bind", "/usr", "/usr", "--dev", "/dev", "--proc", "/proc", "--tmpfs", "/tmp",
            "--setenv", "PATH", "/usr/bin", "--setenv", "HOME", "/tmp", "--setenv", "LC_ALL", "C.UTF-8"]
    for path in ("/lib", "/lib64", "/bin"):
        if Path(path).exists():
            args.extend(["--ro-bind", path, path])
    args.extend(["--ro-bind", str(root), "/src", "--chdir", "/src"])
    if overlay is not None:
        src, dest = overlay
        args.extend(["--ro-bind", str(src), "/src/" + dest])
    return args


class Observer:
    """Bind responses to files and checks. The native engine judges outcomes."""

    def __init__(self, sources, suite, protected):
        self._sources = dict(sources)
        self.corpus = corpus_id(sources)
        self.suite_sha256 = sha(suite)
        self.protected = tuple(protected)

    def __call__(self, probe):
        if probe["corpus_sha256"] != self.corpus or probe["suite_sha256"] != self.suite_sha256:
            raise ValueError("the trial refers to a different source or test suite")
        if ("first" in probe or probe.get("phase") == "failures_first") and not getattr(self, "failures_first", False):
            raise ValueError("the observer does not support reordering")
        revision = probe["revision"]
        snapshot = self.corpus
        if "revisions" in probe:
            rows = probe["revisions"]
            if (not getattr(self, "routes", False) or revision is not None or not isinstance(rows, list)
                    or not 2 <= len(rows) <= 16 or probe.get("phase") not in ("candidate", "confirmation")
                    or probe.get("trace_revision", False) is not (probe["phase"] == "candidate")
                    or {"watch", "questions", "only", "pair_sources"} & probe.keys()):
                raise ValueError("joint revisions require a complete route trial")
            overlay = {}
            for row in rows:
                self._check_revision(row)
                path = row["path"]
                if path in overlay or row["before"] == row["after"]:
                    raise ValueError("expected distinct, changed files for a route trial")
                overlay[path] = row["updated"]
            if list(overlay) != sorted(overlay):
                raise ValueError("expected route files in path order")
            snapshot = corpus_id(overlay)
            revision = tuple(rows)
        elif revision is not None:
            if getattr(self, "routes", False):
                raise ValueError("route trials require joint revisions")
            snapshot = self._check_revision(revision)
        result = self.observe(probe, revision)
        return {**result, "token": probe["token"], "suite_sha256": self.suite_sha256,
                "snapshot_sha256": snapshot}

    def _check_revision(self, revision):
        if not isinstance(revision, dict) or not isinstance(revision.get("path"), str):
            raise ValueError("invalid source revision")
        path = revision["path"]
        if path not in self._sources or path in self.protected:
            raise ValueError("file outside the supplied repair scope")
        if not isinstance(revision.get("updated"), str):
            raise ValueError("invalid source revision")
        digest = sha(revision["updated"].encode())
        if digest != revision.get("after") or sha(self._sources[path].encode()) != revision.get("before"):
            raise ValueError("incorrect source revision")
        return digest

    def observe(self, probe, revision):
        if "only" in probe:
            raise ValueError("observer does not support selective execution")
        return self.run(revision)


def _test_files(sources, names, files):
    """Read explicit local modules once. None selects all local unittest methods."""
    modules = None if names is None else {name.rsplit(".", 2)[0] for name in names}
    occupied = {p.split("/", 1)[0].removesuffix(".py") for p in sources}
    added = {}
    remaining = MAX_BYTES
    for file in files:
        path = Path(file)
        module = path.stem
        if (path.suffix != ".py" or not re.fullmatch(r"[a-zA-Z_]\w*", module, re.ASCII)
                or keyword.iskeyword(module) or module == "__init__"
                or (modules is not None and module not in modules)):
            raise ValueError("each test file needs a selected top-level Python test module")
        if module in occupied or module in sys.stdlib_module_names or path.name in added:
            raise ValueError("test file would shadow a module, package or other test file")
        if not path.is_file() or path.is_symlink():
            raise ValueError("supply a regular trusted Python test file")
        with path.open("rb") as stream:
            data = stream.read(remaining + 1)
        remaining -= len(data)
        if remaining < 0 or b"\0" in data:
            raise ValueError("supply up to 4 MiB of UTF-8 test files")
        added[path.name] = data.decode("utf-8")
        if names is None and len(added) > 128:
            raise ValueError("supply at most 128 test modules")
    return added


class SnapshotChecks(Observer):
    """Materialize Python sources once. Each trial gets read-only overlays on the same parent."""
    extra = frozenset()

    def __init__(self, sources, suite, protected, *, python_root="."):
        self.python_root = python_root
        self.prefix = _python_prefix(python_root)
        if self.prefix:
            suite += b"\0python_root\0" + self.prefix.encode()
        super().__init__(sources, suite, [self.prefix + path for path in protected])

    def stage(self, folder, sources):
        self.folder = folder
        self.root = folder / "src"
        self.root.mkdir()
        self.runner = folder / "check.py"
        self.runner.write_bytes(RUNNER.read_bytes())
        for path, text in sources.items():
            if not path.endswith(".py"):
                continue
            if not re.fullmatch(r"[a-zA-Z0-9_./+-]{1,512}", path) or any(
                    p in ("", ".", "..") for p in path.split("/")):
                raise ValueError("expected a relative Python source path")
            target = self.root / path
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(text.encode())

    def command(self, revision):
        args = isolated(self.root)
        if revision is None:
            return args
        rows = revision if isinstance(revision, tuple) else (revision,)
        for index, row in enumerate(rows):
            path = row["path"]
            if (not path.startswith(self.prefix) or not path.endswith(".py")
                    or path not in self._sources or path[len(self.prefix):] in self.extra):
                raise ValueError("revision outside the Python import root")
            file = self.folder / f"overlay-{index}.py"
            file.write_bytes(row["updated"].encode())
            args.extend(["--ro-bind", str(file), "/src/" + path[len(self.prefix):]])
        return args

    def guest(self, command, revision):
        with tempfile.TemporaryFile() as out, tempfile.TemporaryFile() as err:
            try:
                result = subprocess.run(command, stdin=subprocess.DEVNULL, stdout=out, stderr=err, timeout=8)
            except subprocess.TimeoutExpired:
                return {"passed": [], "failed": [], "invalid": "test timeout"}
            if result.returncode or out.tell() > 7 << 20:
                if revision is None:
                    err.seek(0)
                    reason = f"guest exit {result.returncode}" if result.returncode else "guest output over 7 MiB"
                    detail = err.read(512).decode(errors="replace").strip()
                    raise ValueError(f"parent check failed to run ({reason})" + (f": {detail}" if detail else ""))
                return {"passed": [], "failed": [], "invalid": "incomplete test run"}
            out.seek(0)
            data = json.load(out)
            if "invalid" in data or "predictions" in data:
                return data
            # Test coordinates are opt-in evidence, never production sites.
            if getattr(self, "assertions", None) is not None:
                data["assertion_traces"] = [t for t in data["traces"] if t["path"] in self.extra]
            traces = ({**t, "path": self.prefix + t["path"]} for t in data["traces"]
                      if t["path"] not in self.extra)
            data["traces"] = observed_lines(self._sources, traces)
            return data


class UnittestChecks(SnapshotChecks):
    def __init__(self, sources, names, folder, *, test_files=(), controls=(), python_root="."):
        self.screen = list(names) if controls else []
        if controls and not self.screen:
            raise ValueError("controls need at least one initial method")
        names = [*names, *controls]
        if not 1 <= len(names) <= 128 or len(set(names)) != len(names):
            raise ValueError("supply 1–128 distinct unittest method IDs")
        local = python_view(sources, python_root)
        added = _test_files(local, names, test_files)
        self.extra = frozenset(added)
        protected = set()
        for name in names:
            if not re.fullmatch(r"[A-Za-z_]\w*(?:\.[A-Za-z_]\w*){2,}", name):
                raise ValueError("expected module.TestCase.test_method")
            module = name.rsplit(".", 2)[0].replace(".", "/")
            if module + ".py" in added:
                continue
            paths = {module + ".py", module + "/__init__.py"} & local.keys()
            if len(paths) != 1:
                raise ValueError("each test must identify one supplied Python module")
            protected.update(paths)
        self.names = list(names)
        self.stage(folder, {**local, **added})
        suite = self.runner.read_bytes() + json.dumps(self.names).encode()
        if added:
            suite += b"\0" + corpus_id(added).encode()
        super().__init__(sources, suite, sorted(protected), python_root=python_root)

    def run(self, revision):
        return self.measure(revision, trace=revision is None)

    def observe(self, probe, revision):
        if "only" not in probe and probe.get("phase") != "screen":
            return self.run(revision)
        selected = probe.get("only")
        if (not self.screen or probe.get("phase") != "screen" or revision is None
                or not isinstance(selected, list) or not selected
                or not all(isinstance(name, str) for name in selected)
                or len(selected) != len(set(selected)) or not set(selected) < set(self.names)
                or not set(self.screen) <= set(selected)):
            raise ValueError("expected a permitted subset of the public checks")
        return self.measure(revision, only=selected)

    def measure(self, revision=None, *, trace=False, only=None):
        names = self.names if only is None else [name for name in self.names if name in only]
        command = [*self.command(revision), "--ro-bind", str(self.runner), "/check.py",
                   "/usr/bin/python3", "-IBS", "/check.py", "trace" if trace else "run", *names]
        return self.guest(command, revision)


@contextmanager
def unittest_checks(sources, methods, *, test_files=(), controls=(), python_root="."):
    """Materialize only the supplied Python files. Destroy them after the trial."""
    with tempfile.TemporaryDirectory(prefix="ocelot-tests-") as folder:
        yield UnittestChecks(sources, methods, Path(folder), test_files=test_files, controls=controls,
                             python_root=python_root)


class SuiteChecks(SnapshotChecks):
    """Observe all local unittest methods in explicit, separately staged files."""
    framework = "unittest"

    def __init__(self, sources, added, folder, *, python_root=".", records=False, conditions=False, routes=False,
                 assertions=False):
        if not added:
            raise ValueError(f"supply at least one trusted {self.framework} file")
        if type(records) is not bool:
            raise ValueError("record matching requires an explicit boolean")
        if type(conditions) is not bool or (conditions and records):
            raise ValueError("condition observations require a separate explicit boolean")
        if type(routes) is not bool or (routes and (records or conditions)):
            raise ValueError("route trials require a separate explicit boolean")
        if type(assertions) is not bool or (assertions and (records or conditions or routes)):
            raise ValueError("reading assertions requires a separate explicit boolean")
        self.assertions = MappingProxyType(dict(added)) if assertions else None
        self.routes = routes
        self.conditions = conditions
        self.records = MappingProxyType(dict(added)) if records else None
        self.extra = frozenset(added)
        self.modules = [Path(name).stem for name in added]
        self.names = None
        self.stage(folder, {**python_view(sources, python_root), **added})
        self.suite_runner = folder / "suite.py"
        self.suite_runner.write_bytes(SUITE_RUNNER.read_bytes())
        suite = b"\0".join([self.framework.encode() + b" modules", self.runner.read_bytes(), self.suite_runner.read_bytes(),
                            json.dumps(self.modules).encode(), corpus_id(added).encode()])
        if routes:
            suite += b"\0routes"
        if conditions:
            self.condition_runner = folder / "conditions.py"
            self.condition_runner.write_bytes(CONDITION_RUNNER.read_bytes())
            suite += b"\0conditions\0" + self.condition_runner.read_bytes()
        super().__init__(sources, suite, (), python_root=python_root)

    def observe(self, probe, revision):
        if isinstance(revision, tuple):
            return self.measure(revision, trace=probe["phase"] == "candidate")
        if "watch" in probe or probe.get("phase") == "conditions":
            if (probe.get("watch") is None or not self.conditions or probe.get("phase") != "conditions"
                    or revision is not None or {"only", "questions", "trace_revision", "pair_sources"} & probe.keys()):
                raise ValueError("observing conditions requires an explicit parent probe")
            return self.measure(trace=True, watch=probe["watch"])
        if "trace_revision" not in probe:
            return super().observe(probe, revision)
        if (probe["trace_revision"] is not True or (self.records is None and self.assertions is None) or revision is None
                or probe.get("phase") != "candidate" or "only" in probe or "questions" in probe):
            raise ValueError("tracing a revision requires a complete record candidate or assertion candidate")
        return self.measure(revision, trace=True)

    def run(self, revision):
        return self.measure(revision, trace=revision is None)

    def invocation(self):
        return ["/usr/bin/python3", "-IBS", "/suite.py"]

    def module(self, name):
        if re.fullmatch(r"[A-Za-z_]\w*\.[^.]+\.test\w*", name):
            return name.partition(".")[0] + ".py"
        return None

    def _sites(self, query):
        if not isinstance(query, list) or not 1 <= len(query) <= 16:
            raise ValueError("expected 1–16 source locations to observe")
        sites = {}
        for row in query:
            if not isinstance(row, dict) or row.keys() != {"path", "line", "names"}:
                raise ValueError("invalid observation fields")
            path, line, names = row["path"], row["line"], row["names"]
            if (not isinstance(path, str) or not path.startswith(self.prefix) or not path.endswith(".py")
                    or path not in self._sources or type(line) is not int
                    or not 1 <= line <= self._sources[path].count("\n") + 1 or (path, line) in sites
                    or not isinstance(names, list) or not 1 <= len(names) <= 16
                    or not all(isinstance(n, str) and re.fullmatch(r"[a-zA-Z_]\w{0,99}", n, re.ASCII)
                               for n in names) or len(set(names)) != len(names)):
                raise ValueError("invalid or repeated condition observation")
            sites[path, line] = dict(row, path=path[len(self.prefix):])
        return list(sites.values())

    def measure(self, revision=None, *, trace=False, watch=None, first=None):
        helpers = ["--ro-bind", str(self.runner), "/check.py"]
        if first is not None:
            if (not getattr(self, "failures_first", False) or watch is not None or isinstance(revision, tuple)
                    or trace != (revision is None) or not self.names or not isinstance(first, list) or not first
                    or not all(isinstance(k, str) and k in self.names for k in first) or len(set(first)) != len(first)):
                raise ValueError("expected distinct earlier checks from the full pytest inventory")
            inputs = self.folder / "first.json"
            inputs.write_text(json.dumps(first))
            helpers.extend(["--ro-bind", str(inputs), "/first.json"])
        if watch is not None:
            if not self.conditions or not trace or revision is not None:
                raise ValueError("condition observations require the unmodified parent")
            inputs = self.folder / "watch.json"
            inputs.write_text(json.dumps(self._sites(watch)))
            helpers = ["--ro-bind", str(self.condition_runner), "/check.py",
                       "--ro-bind", str(self.runner), "/original.py", "--ro-bind", str(inputs), "/watch.json"]
        command = [*self.command(revision), *helpers,
                   "--ro-bind", str(self.suite_runner), "/suite.py", *self.invocation(),
                   "trace" if trace else "run", *self.modules]
        data = self.guest(command, revision)
        if "invalid" in data:
            return data
        names = data.pop("names")
        if (not isinstance(names, list) or not 1 <= len(names) <= 128
                or not all(isinstance(k, str) for k in names) or len(set(names)) != len(names)
                or {self.module(k) for k in names} != self.extra
                or sorted(names) != sorted(data["passed"] + data["failed"])
                or (self.names is not None and names != self.names)):
            return {"passed": [], "failed": [], "invalid": f"incomplete or changed {self.framework} inventory"}
        self.names = names
        return data


@contextmanager
def _pinned_suite(sources, added, *, python_root=".", runtime=None, records=False, conditions=False, routes=False,
                  failures_first=False, assertions=False):
    with tempfile.TemporaryDirectory(prefix="ocelot-suite-") as folder:
        if runtime is None:
            if failures_first:
                raise ValueError("failures first requires pytest")
            yield SuiteChecks(sources, added, Path(folder), python_root=python_root,
                              records=records, conditions=conditions, routes=routes, assertions=assertions)
        else:
            from .repository_pytest import PytestChecks

            yield PytestChecks(sources, added, Path(folder), runtime=runtime, python_root=python_root,
                               records=records, conditions=conditions, routes=routes, failures_first=failures_first,
                               assertions=assertions)


def suite_checks(sources, files, *, python_root=".", records=False, conditions=False, routes=False, assertions=False):
    """Stage only explicitly supplied trusted test files. Collect inside the guest."""
    added = _test_files(python_view(sources, python_root), None, files)
    return _pinned_suite(sources, added, python_root=python_root, records=records, conditions=conditions, routes=routes,
                         assertions=assertions)


def verify_proposal(world, request_id, answer, sources, methods=(), *, test_files=(), python_root=".",
                    examples=None, suite_files=(), pytest_files=()):
    """Observe a reviewed change with named tests, explicit files or labelled examples."""
    from .repository_coding import reviewed_revisions

    updates = reviewed_revisions(world, request_id, answer, sources)
    prefix = _python_prefix(python_root)
    changed = {k: v for k, v in updates.items() if sources.get(k) != v}
    if any(not k.startswith(prefix) or not k.endswith(".py") for k in changed):
        raise ValueError("all changed files must be Python files within the import root")
    before = {k[len(prefix):]: v for k, v in sources.items() if k.startswith(prefix) and k.endswith(".py")}
    edits = {k[len(prefix):]: v for k, v in changed.items()}
    # Pin inputs once for both disposable runs. Verification never
    # passes additional labels back to the editor.
    if examples is not None:
        from .repository_examples import encoded, example_checks, validate

        if methods or test_files or suite_files or pytest_files:
            raise ValueError("verify with either Python test methods or labelled examples")
        validate(examples, before)
        labels = json.loads(encoded({"function": examples["function"], "examples": examples["examples"]}))
        extras = {}
        checks = partial(example_checks, contract=labels)
    elif suite_files or pytest_files:
        if methods or test_files or (suite_files and pytest_files):
            raise ValueError("verify with either one test framework or named methods")
        extras = _test_files(before, None, suite_files or pytest_files)
        runtime = None
        if pytest_files:
            from .repository_pytest import framework

            runtime = framework()
        checks = partial(_pinned_suite, added=extras, runtime=runtime)
    else:
        methods = tuple(methods)
        extras = _test_files(before, methods, test_files)
        before.update(extras)
        checks = partial(unittest_checks, methods=methods)

    def measure(files, revisions):
        with checks(files) as observer:
            if edits.keys() & set(observer.protected):
                raise ValueError("a selected check module is part of the proposed edit")
            result = observer.measure()
            if "invalid" in result or sorted(result["passed"] + result["failed"]) != sorted(observer.names):
                raise ValueError("incomplete verification")
            identity = [answer["corpus_sha256"], prefix, corpus_id(extras), observer.suite_sha256]
            return {"suite_sha256": sha(json.dumps(identity).encode()),
                    "sources": {path: sha(text.encode()) if text is not None else "absent"
                                for path, text in revisions.items()},
                    "passed": result["passed"], "failed": result["failed"]}

    parent = measure(before, {path: sources.get(path) for path in updates})
    candidate = measure({**before, **edits}, updates)
    comparison = world.record_code_checks(request_id, parent=parent, candidate=candidate)
    # A caller-reported comparison may have the very same digest. Only
    # these freshly completed executions can add the local receipt.
    from substrate_rs import NodeID
    request = NodeID(request_id)
    receipt = NodeID(comparison["comparison_id"])
    if not world.inner.has_edge(request, "executed_verification", receipt):
        world.inner.add_edge_unchecked(request, "executed_verification", receipt)
    return {**comparison, "request_id": request_id, "observations": {"parent": parent, "candidate": candidate}}
