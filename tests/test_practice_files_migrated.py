"""A checked edit can cross files only with evidence for the entire snapshot."""
from contextlib import closing
import hashlib
from itertools import combinations
import json
import shutil
import subprocess
import sys

import pytest

from domains import binding_transfer, practice_checks
from substrate.world_adapter import WorldAdapter


DEMO = "def a(x): return x * 3\ndef b(y): return y * 3\n"
FILES = {
    "write.py": "def encode(n): return n * 3\n",
    "read.py": "def length(n): return n * 3\ndef label(n): return n * 3\n",
    "old.py": "def encode(n): return n * 3\n",
}
TESTS = """import unittest, read, write, old
class Wire(unittest.TestCase):
    def test_agree(self): self.assertEqual(write.encode(2), read.length(2))
    def test_wider(self): self.assertEqual(write.encode(2), 12)
    def test_old(self): self.assertEqual(old.encode(2), 6)
    def test_label(self): self.assertEqual(read.label(0), 0)
"""


def digest(text):
    return hashlib.sha256(text.encode()).hexdigest()


def pins(snapshot):
    return {path: digest(text) for path, text in snapshot.items()}


def report(snapshot, **checks):
    return dict(sources=pins(snapshot), passed=[name for name, ok in checks.items() if ok],
                failed=[name for name, ok in checks.items() if not ok], suite_sha256=digest("suite"))


@pytest.fixture
def taught():
    with closing(WorldAdapter(seeds=())) as world:
        demo = world.preview_working_edits("show.py", DEMO.replace("3", "6"), parent=DEMO, unit="integer")
        yield world, dict(lesson_id=demo["lesson_ids"][0])


def expected():
    return {name: text if name == "old.py" else text.replace("3", "6", 1) for name, text in FILES.items()}


def assert_selected(answer):
    assert answer["changed"] == ["write.py:1", "read.py:1"]
    assert "+++ b/old.py" not in answer["patch"]
    assert {item["path"]: item["after"] for item in answer["files"]} == pins(expected())
    checks = answer["checks"]
    assert checks["status"] == "selected" and checks["count"] == 4
    assert len(checks["tested"]) == 10
    match, = checks["matches"]
    assert [(site["path"], site["line"]) for site in match] == [("write.py", 1), ("read.py", 1)]
    for row in checks["tested"]:
        versions = dict(FILES)
        for site in row["sites"]:
            name = site["path"]
            lines = versions[name].splitlines(True)
            lines[site["line"] - 1] = lines[site["line"] - 1].replace("3", "6")
            versions[name] = "".join(lines)
        assert {entry["path"]: entry["sha256"] for entry in row["sources"]} == pins(versions)
        assert bool(row["failed"]) == (versions != expected())
    warning, = checks["unchanged_outcomes"]
    assert warning == dict(site=dict(path="read.py", line=2, column=26), comparisons=4,
                           probe=dict(function="label", inputs=dict(n=-1), outputs=[-6, -3]))


@pytest.mark.skipif(not shutil.which("bwrap"), reason="trusted project checks require bubblewrap")
def test_check_files_after_restart_and_apply_the_complete_preview(taught, tmp_path):
    world, opts = taught
    saved = tmp_path / "lesson"
    world.save(saved)
    without = world.preview_working_files(FILES, **opts)
    assert without["changed"] == ["write.py:1", "read.py:1", "read.py:2", "old.py:1"]
    root = tmp_path / "checkout"
    root.mkdir()
    for path, text in FILES.items():
        (root / path).write_text(text)
    tests = tmp_path / "test_wire.py"
    tests.write_text(TESTS)
    files = [arg for name in FILES for arg in ("--file", name)]
    result = subprocess.run([sys.executable, "-m", "scripts.ocelot_code", "--load-session", saved,
                             "--root", root, *files, "--recall-edits", str(opts["lesson_id"]),
                             "--test-edits", tests, "--save-session", tmp_path / "preview", "--json", "--explain"],
                            capture_output=True, text=True, timeout=90)
    assert result.returncode == 0, result.stderr
    edit = json.loads(result.stdout)
    assert_selected(edit)
    assert "read.py:2:26" in result.stderr and "label return for n=-1" in result.stderr
    assert edit["comparison"]["preserved"] == 3 and edit["comparison"]["fixed"] == ["test_wire.Wire.test_wider"]
    assert {path.name: path.read_text() for path in root.iterdir()} == FILES
    if shutil.which("git"):
        subprocess.run(["git", "apply", "-"], cwd=root, input=edit["patch"], text=True, check=True)
        assert {path.name: path.read_text() for path in root.iterdir()} == expected()
    with closing(WorldAdapter.load(tmp_path / "preview")) as w:
        before = report(FILES, retain=True)
        after = report(expected(), retain=False)
        loss = w.record_code_checks(edit["request_id"], parent=before, candidate=after)
        assert loss["regressed"] == ["retain"]
        second = practice_checks.preview(w, FILES, [tests], **opts)
        assert second["pattern"] == "refuted" and not second["patch"]


def observe(seen, passing, *, fault=None):
    def measure(files):
        assert files.keys() == FILES.keys()
        changed = tuple(name for name in FILES if files[name] != FILES[name])
        seen.append(dict(files))
        result = report(files, goal=changed in passing, retained=True)
        if fault:
            fault(result, len(seen))
        files.clear()  # Reporting code cannot alter the adapter's proposals.
        return result

    return measure


@pytest.mark.parametrize("passing, status, count, changed", [
    (set(), "no_match", 10, []),
    ({()}, "already_satisfied", 0, []),
    ({("old.py",)}, "selected", 4, ["old.py:1"]),
    ({("old.py",), ("write.py",)}, "ambiguous", 4, []),
    ({("write.py", "old.py")}, "selected", 10, ["write.py:1", "old.py:1"]),
    ({("write.py", "read.py")}, "ambiguous", 10, []),
])
def test_try_exactly_the_groups_the_graph_requests(taught, passing, status, count, changed):
    w, opts = taught
    calls = []
    reply = w.preview_working_files(FILES, **opts, check_files=observe(calls, passing))
    assert reply["checks"]["status"] == status and reply["changed"] == changed
    assert len(calls) == count + 1 and calls[0] == FILES
    actual = [tuple((name, i) for name in FILES for i, row in enumerate(files[name].splitlines()) if "* 6" in row)
              for files in calls[1:]]
    choices = [("write.py", 0), ("read.py", 0), ("read.py", 1), ("old.py", 0)]
    expected_groups = [(key,) for key in choices] + list(combinations(choices, 2))
    assert actual == expected_groups[:count]
    assert bool(reply["patch"]) == bool(changed)
    assert bool(w.s.nodes("BindingCheck")) == bool(changed)


@pytest.mark.parametrize("fault", ["parent", "unrelated", "renamed", "omitted", "switched", "suite", "names", "pair"])
def test_reject_any_changed_evidence_even_for_unmodified_files(taught, fault):
    w, opts = taught
    seen = []

    def corrupt(result, run):
        if run != {"parent": 1, "pair": 11}.get(fault, 2):
            return
        sources = result["sources"]
        if fault == "renamed":
            sources["new.py"] = sources.pop("old.py")
        elif fault == "omitted":
            del sources["read.py"]
        elif fault == "switched":
            sources["write.py"], sources["read.py"] = sources["read.py"], sources["write.py"]
        elif fault == "suite":
            result["suite_sha256"] = digest("other suite")
        elif fault == "names":
            result["passed"] = ["other control"]
        else:
            sources["old.py"] = digest("other version")

    check = observe(seen, {("write.py", "old.py")}, fault=corrupt)
    with pytest.raises(ValueError, match="graph did not finish|incomplete test batch"):
        w.preview_working_files(FILES, **opts, check_files=check)
    assert len(seen) == {"parent": 1, "pair": 11}.get(fault, 5)
    w.s.tick(max_steps=1024)
    assert not w.s.nodes("BindingCheck")
    request, = [n for n in w.s.nodes("BindingRequest") if w.s.node(n)["attrs"].get("testing")]
    assert not w.s.node(request)["attrs"].get("receipt") and not w.inner.neighbours(request, "checks_effect")


@pytest.mark.parametrize("loss", ["missing", "changed"])
def test_the_final_render_must_include_the_untouched_file(taught, monkeypatch, loss):
    w, opts = taught
    original = binding_transfer.rendered

    def incomplete(world, request, versions, patch_sha256):
        if loss == "missing":
            versions = [v for v in versions if v["path"] != "read.py"]
        else:
            versions = [dict(v, after=digest("other bytes")) if v["path"] == "read.py" else v for v in versions]
        return original(world, request, versions, patch_sha256)

    monkeypatch.setattr(binding_transfer, "rendered", incomplete)
    with pytest.raises(ValueError, match="did not confirm"):
        w.preview_working_files(FILES, **opts, check_files=observe([], {("write.py", "old.py")}))
    assert not w.s.nodes("BindingCheck")


def test_no_locations_and_one_shared_budget_across_files(taught):
    w, opts = taught
    many = {f"part{i}.py": FILES["write.py"] for i in range(11)}
    calls = []

    def check(files):
        calls.append(dict(files))
        return report(files, fix=False)

    with pytest.raises(ValueError):
        w.preview_working_files(many, **opts, check_files=check, target_sites=["part0.py:1:27"])
    assert not calls
    answer = w.preview_working_files(many, **opts, check_files=check)
    assert answer["checks"]["status"] == "too_many" and answer["checks"]["count"] == 11
    assert calls == [many] and not answer["patch"]


def test_snapshot_api_accepts_one_file_too(taught):
    w, opts = taught
    single = {"example.py": FILES["write.py"]}
    answer = w.preview_working_files(single, **opts, check_files=lambda files: report(files, fix=files != single))
    assert answer["changed"] == [1]
    measured, = answer["checks"]["tested"]
    assert measured["sha256"] == answer["after"] and "sources" not in measured
