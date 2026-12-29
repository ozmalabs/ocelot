"""Reproduce the controller history exercise on immutable Git inputs."""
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
from domains.repository_snapshot import check_creations
from ..repair.fixtures import write
from ..run import require
from ..transfer.inputs import git, version


PARENT = "aaf0dca126f1048fa2f7da83db914762feb8c16e"
REVISION = "047f6699cbf92ab8a56fd18af05564fb5e4b0789"
STATE = "controller/state.py"
NEW = "controller/focus_history.py"
TESTS = "tests/test_focus_history.py"
EXTRA = Path(__file__).with_name("focus_checks.py")
COMMAND = ("Remember 32 completed changes to AppState.active_node_id per user_id up to 128 characters "
           "in controller/focus_history.py using tests/test_focus_history.py")
SMOKE = '''from state import AppState, NodeInfo

async def test_original_calls(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    app = AppState(tmp_path / "tokens.json")
    item = NodeInfo("a", "localhost", 7331, "compute", "test", "1", 1)
    await app.add_node(item)
    assert await app.set_active_node("a") is None
    assert app.get_active_node() is item
    assert set(app.snapshot()) == {"nodes", "active_node_id"}
    await app.remove_node("a")
    assert app.snapshot() == {"nodes": {}, "active_node_id": None}
'''
GUEST = '''import json, sys
sys.path[:0] = ["/packages", "/usr/lib/python%d.%d/site-packages" % sys.version_info[:2]]
import pytest
sys.path[:0] = ["/src/controller", "/src"]
checks = {}
class Capture:
    def pytest_runtest_logreport(self, report):
        if report.when == "call":
            assert report.nodeid not in checks
            checks[report.nodeid] = report.outcome
code = pytest.main(["-p", "no:cacheprovider", "-p", "pytest_asyncio.plugin", "--asyncio-mode=auto",
                    "--tb=short", "-q", "tests"], plugins=[Capture()])
import pytest_asyncio
print("OCELOT_CHECK", json.dumps([pytest.__version__, pytest_asyncio.__version__, checks]))
raise SystemExit(code)
'''


def fixture(repo):
    require(git(repo, "rev-parse", REVISION + "^").strip() == PARENT, "unexpected parent")
    data = subprocess.run(["git", "--no-replace-objects", "-C", repo, "archive", PARENT, "controller"],
                          check=True, capture_output=True, timeout=45).stdout
    files = {}
    with tarfile.open(fileobj=io.BytesIO(data)) as archive:
        for entry in archive:
            path = Path(entry.name)
            if entry.isfile() and path.suffix == ".py" and "tests" not in path.parts:
                require(path.parts[0] == "controller" and ".." not in path.parts, "unexpected path")
                files[entry.name] = archive.extractfile(entry).read().decode()
    files[TESTS] = version(repo, REVISION, TESTS)
    require(NEW not in files and sha(files[STATE].encode()) ==
            "280f50f804eaa882b08a5147afb2613eced3704defd63e39e5812d56d1928e34"
            and sha(files[TESTS].encode()) ==
            "d7a84af53c542d818b2231fadf3dbc2ffec9ab3187832621280a43bc942c8022", "unexpected inputs")
    return files


def materialize(root, files):
    for name, code in files.items():
        path = root / name
        require(path.is_relative_to(root) and ".." not in path.parts, "unexpected guest path")
        path.parent.mkdir(exist_ok=True, parents=True)
        path.write_bytes(code.encode())


def check(files):
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        materialize(root, files)
        args = isolated(root)
        for pkg in ("pytest", "_pytest", "pytest_asyncio", "pluggy", "iniconfig", "packaging", "pygments",
                    "py.py", "httpx", "httpcore", "sniffio"):
            src = Path(site.getusersitepackages()) / pkg
            if src.exists():
                args.extend(["--ro-bind", src, "/packages/" + pkg])
        for info in Path(site.getusersitepackages()).glob("pytest_asyncio-*.dist-info"):
            args.extend(["--ro-bind", info, "/packages/" + info.name])
        run = subprocess.run([*args, "--setenv", "PYTEST_DISABLE_PLUGIN_AUTOLOAD", "1",
                              sys.executable, "-ISB", "-c", GUEST],
                             capture_output=True, text=True, timeout=45, stdin=subprocess.DEVNULL)
        if run.returncode == 2 and "ModuleNotFoundError: No module named 'focus_history'" in run.stdout:
            return dict(missing=NEW)
        message = (run.stderr + run.stdout)[-2200:]
        rows = [line for line in run.stdout.splitlines() if line.startswith("OCELOT_CHECK ")]
        require(len(rows) == 1, message)
        pytest, plugin, results = json.loads(rows[0].split(" ", 1)[1])
        require(results and set(results.values()) <= {"passed", "failed"}
                and run.returncode == int("failed" in results.values()), message)
        return dict(pytest=pytest, pytest_asyncio=plugin, results=results)


def apply(files, answer):
    rows = {r["path"]: r for r in answer["revisions"]}
    require(len(rows) == len(answer["revisions"]) == 3 and set(rows) == {STATE, TESTS, NEW},
            "unexpected output paths")
    changed = {k: r["updated"] for k, r in rows.items() if "updated" in r}
    require(set(changed) == {STATE, NEW} and answer["patch"].count("--- /dev/null\n") == 1,
            "expected creation and integration only")
    updated = {**files, **changed}
    for name, row in rows.items():
        require(row["before"] == (sha(files[name].encode()) if name in files else "absent")
                and sha(updated[name].encode()) == row["after"], "changed proposal bytes")
    with tempfile.TemporaryDirectory() as tmp:
        tree = Path(tmp)
        materialize(tree, files)
        for flags in (["--check"], []):
            subprocess.run(["git", "apply", "--no-index", "--whitespace=error", *flags, "-"],
                           capture_output=True, check=True, cwd=tree, input=answer["patch"].encode(), timeout=20)
        actual = {str(k.relative_to(tree)): k.read_bytes().decode() for k in tree.rglob("*") if k.is_file()}
        require(updated == actual, "patch and revisions differ")
    return updated


def assess(files):
    public = check(files)
    repeat = check(files)
    extra = check({**files, TESTS: SMOKE, "tests/test_model.py": EXTRA.read_text()})
    return dict(public=public, repeat=repeat, extra=extra)


def run(siblings, folder, output, *, command=COMMAND):
    repo = siblings / "ozma"
    files = fixture(repo)
    selected = {name: files[name] for name in [STATE, TESTS]}
    ticket = git(repo, "log", "-1", "--format=%s", REVISION).strip()
    before = check(files)
    smoke = check({**files, TESTS: SMOKE})
    require(before == dict(missing=NEW) and list(smoke["results"].values()) == ["passed"],
            "unexpected parent behavior")
    engine = sha(coding._ENGINE.read_bytes())
    raw = coding.discover(ticket, selected)
    require(raw["status"] == "needs_clarification" and not raw["patch"], "ticket result changed")
    response = coding.discover(ticket, selected, instructions=command)
    folder.mkdir(exist_ok=True, parents=True)
    receipt = write(folder / "answer.json", response)
    record = dict(schema="ocelot.behaviour.focus.v1", parent=PARENT, id=REVISION, command=command,
                  instruction_bytes=len(command.encode()), ticket=ticket, ticket_only=raw["status"],
                  engine_sha256=engine, git_inputs_sha256=corpus_id(selected), guest_inputs_sha256=corpus_id(files),
                  extra_sha256=sha(EXTRA.read_bytes()), compatibility_sha256=sha(SMOKE.encode()),
                  guest_sources=len(files), python=sys.version.split()[0], before=before, compatibility=smoke,
                  answer_sha256=receipt, status=response["status"], reason=response["reason"])
    if response["status"] == "proposed":
        check_creations(repo, response, commit=PARENT)
        updated = apply(files, response)
        again = coding.propose(command, {k: updated[k] for k in (STATE, NEW, TESTS)})
        record.update(patch_sha256=sha(response["patch"].encode()),
                      outputs={name: sha(updated[name].encode()) for name in (STATE, NEW)},
                      repeat_status=again["status"], **assess(updated))
    require(engine == sha(coding._ENGINE.read_bytes()), "editor changed during trial")
    return write(output, record)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--siblings", type=Path, required=True)
    parser.add_argument("--folder", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    print(run(args.siblings, args.folder, args.output))
