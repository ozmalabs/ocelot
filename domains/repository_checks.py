"""I/O for opt-in, trusted local checks of Python source snapshots on Linux."""

from contextlib import contextmanager
import hashlib
import json
from pathlib import Path
import re
import shutil
import subprocess
import tempfile


RUNNER = Path(__file__).resolve().parents[1] / "scripts/ocelot_unittest.py"


def sha(data):
    return hashlib.sha256(data).hexdigest()


def corpus_id(sources):
    digest = hashlib.sha256()
    for path, text in sorted(sources.items()):
        digest.update(path.encode() + b"\0")
        digest.update(hashlib.sha256(text.encode()).digest())
    return digest.hexdigest()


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
        revision = probe["revision"]
        snapshot = self.corpus
        if revision is not None:
            path = revision["path"]
            if path not in self._sources or path in self.protected:
                raise ValueError("file outside the supplied repair scope")
            snapshot = sha(revision["updated"].encode())
            if snapshot != revision["after"] or sha(self._sources[path].encode()) != revision["before"]:
                raise ValueError("incorrect source revision")
        result = self.run(revision)
        return {**result, "token": probe["token"], "suite_sha256": self.suite_sha256,
                "snapshot_sha256": snapshot}


class UnittestChecks(Observer):
    def __init__(self, sources, names, folder):
        if not 1 <= len(names) <= 128 or len(set(names)) != len(names):
            raise ValueError("supply 1–128 distinct unittest method IDs")
        protected = set()
        for name in names:
            if not re.fullmatch(r"[A-Za-z_]\w*(?:\.[A-Za-z_]\w*){2,}", name):
                raise ValueError("expected module.TestCase.test_method")
            module = name.rsplit(".", 2)[0].replace(".", "/")
            paths = {module + ".py", module + "/__init__.py"} & sources.keys()
            if len(paths) != 1:
                raise ValueError("each test must identify one supplied Python module")
            protected.update(paths)
        self.folder = folder
        self.root = folder / "src"
        self.root.mkdir()
        self.names = list(names)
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
        super().__init__(sources, self.runner.read_bytes() + json.dumps(self.names).encode(), sorted(protected))

    def run(self, revision):
        return self.measure(revision, trace=revision is None)

    def measure(self, revision=None, *, trace=False):
        overlay = None
        if revision is not None:
            file = self.folder / "overlay.py"
            file.write_bytes(revision["updated"].encode())
            overlay = file, revision["path"]
        command = [*isolated(self.root, overlay), "--ro-bind", str(self.runner), "/check.py",
                   "/usr/bin/python3", "-IBS", "/check.py", "trace" if trace else "run", *self.names]
        with tempfile.TemporaryFile() as out, tempfile.TemporaryFile() as err:
            try:
                result = subprocess.run(command, stdin=subprocess.DEVNULL, stdout=out, stderr=err, timeout=8)
            except subprocess.TimeoutExpired:
                return {"passed": [], "failed": [], "invalid": "test timeout"}
            if result.returncode or out.tell() > 7 << 20:
                if revision is None:
                    err.seek(0)
                    raise ValueError("parent check failed to run: " + err.read(512).decode(errors="replace"))
                return {"passed": [], "failed": [], "invalid": "incomplete test run"}
            out.seek(0)
            data = json.load(out)
            data["traces"] = observed_lines(self._sources, data["traces"])
            return data


@contextmanager
def unittest_checks(sources, methods):
    """Materialize only the supplied Python files. Destroy them after the trial."""
    with tempfile.TemporaryDirectory(prefix="ocelot-tests-") as folder:
        yield UnittestChecks(sources, methods, Path(folder))
