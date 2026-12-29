"""Pinned Ozma controller input. Run its own tests in a disposable guest."""
import argparse
import io
import json
from pathlib import Path
import site
import subprocess
import sys
import tarfile
import tempfile

from domains import repository_coding as coding
from domains.repository_checks import corpus_id, isolated, sha
from ..repair.fixtures import write
from ..run import require
from ..transfer.inputs import git, version
from .focus import materialize


PARENT = "ba143ad4ecb0599da6b5df680cce0e338a0b4a6e"
REVISION = "1541fc90a300ec7580b7fbb58146055aa8d39ce6"
TESTS = "controller/tests/test_mesh_manipulation.py"
FILES = {
    "controller/mesh_activity.py": "e94392b934d759f84f656071963bc5fdcab9346c67fa493b183fc1f589b87392",
    "controller/mesh_hci.py": "ab14a8637c6631c486875ee8e4a0c2c78d06021dd754d4ed1a1701cb8e98a97f",
    "controller/mesh_manipulation.py": "d6b51ffb0938cc798662bd9b54b2350c45d2a3ac3bc607bb75d3fd9a59676baa",
}
READERS = {
    "controller/mesh_intent.py": "a6e6ff894c45266990370d7242dcb7b959f302622b12d256b3e31d4d8078c627",
    "controller/mesh_activity_owner.py": "f93435e28eef53cf48545c3fe33d7e8e85c29a045f547303d06268be5587527c",
}
COMMAND = ("Offer 8 presets of label up to 32 characters and value from ManipulationAction.adjustment "
           "via MeshActivities.surface to build_surface for solo audience under ActivityOwner.current "
           "matching term and seat.endpoint")
OLD = "43385ca9e390bb0dd22808b59c5060e1e265bc0d8af9af67ad22a262e5188ae3"
NEW = "5ce81720c8889fc59ac41044543240d2d148bfe90c5125a96af4902e0594fa82"
GUEST = '''import json, subprocess, sys, unittest
sys.path[:0] = ["/src", "/src/controller", "/packages", "/usr/lib/python%d.%d/site-packages" % sys.version_info[:2]]
suite = unittest.defaultTestLoader.discover("/src/controller/tests", pattern=sys.argv[1])
checks = {}
class Capture(unittest.TextTestResult):
    def startTest(self, test):
        super().startTest(test)
        assert test.id() not in checks
        checks[test.id()] = "passed"
    def addFailure(self, test, err):
        super().addFailure(test, err)
        checks[test.id()] = err[0].__name__
    def addError(self, test, err):
        super().addError(test, err)
        checks[test.id()] = ("unexpected presets keyword" if "got an unexpected keyword argument 'presets'" in str(err[1])
                             else err[0].__name__)
result = unittest.TextTestRunner(resultclass=Capture).run(suite)
assert not (result.skipped or result.expectedFailures or result.unexpectedSuccesses)
print("OCELOT_CHECK", json.dumps([subprocess.check_output(["node", "-v"], text=True).strip(), checks]))
raise SystemExit(int(not result.wasSuccessful()))
'''


def fixture(repo):
    require(git(repo, "rev-parse", REVISION + "^").strip() == PARENT, "unexpected parent")
    support = {"package.json", "web/display/package.json", "web/display/protocol.js",
               "web/display/tv-home/profiles.json", "web/display/mesh-workbench.json",
               "web/display/mesh-hci.js", "web/display/interaction-motion.js", "web/display/interaction-appearance.js"}
    support.update(f"tests/fixtures/display_ir/{name}.json" for name in (
        "mesh_intent", "activity_art", "interaction_composition", "interaction_appearance", "interaction_motion"))
    data = subprocess.run(["git", "--no-replace-objects", "-C", repo, "archive", PARENT,
                           "controller", *sorted(support)], check=True, capture_output=True, timeout=45).stdout
    files = {}
    with tarfile.open(fileobj=io.BytesIO(data)) as archive:
        for entry in archive:
            path = Path(entry.name)
            if not entry.isfile() or not (entry.name in support or path.suffix == ".py"):
                continue
            require(not path.is_absolute() and ".." not in path.parts, "unexpected path")
            if "tests" in path.parts and entry.name not in support and not path.name.startswith("test_mesh_"):
                continue
            files[entry.name] = archive.extractfile(entry).read().decode()
    for name, digest in {**FILES, **READERS, TESTS: OLD}.items():
        require(sha(files[name].encode()) == digest, "unexpected parent inputs")
    tests = version(repo, REVISION, TESTS)
    require(sha(tests.encode()) == NEW, "unexpected new tests")
    return files, tests


def guest(files, code, *params, data=None):
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        materialize(root, files)
        args = isolated(root)
        for pkg in ("httpx", "httpcore", "sniffio", "yarl", "multidict", "propcache",
                    "aiohttp", "aiohappyeyeballs", "aiosignal", "frozenlist", "blake3"):
            src = Path(site.getusersitepackages()) / pkg
            if src.exists():
                args.extend(["--ro-bind", src, "/packages/" + pkg])
        return subprocess.run([*args, sys.executable, "-ISB", "-c", code, *params],
                              capture_output=True, text=True, timeout=60, input=data or "")


def check(files, pattern="test_mesh_manipulation.py"):
    run = guest(files, GUEST, pattern)
    rows = [line for line in run.stdout.splitlines() if line.startswith("OCELOT_CHECK ")]
    require(len(rows) == 1, (run.stderr + run.stdout)[-1800:])
    node, results = json.loads(rows[0].split(" ", 1)[1])
    require(results and run.returncode == int(set(results.values()) != {"passed"})
            and not any("_FailedTest" in k for k in results), run.stderr[-1500:])
    return dict(node=node, results=results)


def baseline(repo):
    files, tests = fixture(repo)
    selected = {**{k: files[k] for k in FILES}, TESTS: tests}
    ticket = git(repo, "log", "-1", "--format=%s", REVISION).strip()
    engine = sha(coding._ENGINE.read_bytes())
    guided = {k: files[k] for k in (*FILES, *READERS)}
    first = coding.discover(ticket, selected)
    previous = coding.discover(ticket, guided, instructions=COMMAND)
    original = check(files, "test_mesh_*.py")
    public = check({**files, TESTS: tests})
    require(len(original["results"]) == 58 and set(original["results"].values()) == {"passed"}
            and len(public["results"]) == 23 and set(public["results"].values()) == {"unexpected presets keyword"},
            "unexpected baseline")
    require(first["status"] == "needs_clarification" and not first["patch"], "ticket changed")
    require(engine == sha(coding._ENGINE.read_bytes()), "changed editor")
    return dict(schema="ocelot.behaviour.presets.parent.v1", parent=PARENT, id=REVISION,
                ticket=ticket, status=first["status"], patch=bool(first["patch"]),
                leads=first["leads"][:5], engine_sha256=engine, python=sys.version.split()[0],
                git_inputs_sha256=corpus_id(selected), guest_inputs_sha256=corpus_id(files),
                guest_sources=len(files), original=original, public=public, command=COMMAND,
                guided_status=previous["status"], guided_patch=bool(previous["patch"]),
                guided_inputs_sha256=corpus_id(guided), guided_files=sorted(guided))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--siblings", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    print(write(args.output, baseline(args.siblings / "ozma")))
