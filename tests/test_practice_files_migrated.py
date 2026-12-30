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


VERSIONS = {name: "VERSION = 1\n" for name in ("vm.py", "disk.py", "image.py")}


def second_example(world, files=VERSIONS):
    demo = world.preview_working_edits("first.py", "VERSION = 2\n", parent="VERSION = 1\n", unit="integer")
    review = world.preview_working_files(files, lesson_id=demo["lesson_ids"][0])
    question, = review["questions"]
    assert question["trial"] and question["options"] == dict(use="2", keep="1")
    assert not review["patch"]
    return review


@pytest.fixture
def offer(tmp_path):
    if not shutil.which("bwrap"):
        pytest.skip("trusted project checks require bubblewrap")
    root = tmp_path / "checkout"
    root.mkdir()
    for path, text in VERSIONS.items():
        (root / path).write_text(text)
    saved = tmp_path / "question"
    suite = tmp_path / "test_versions.py"
    destination = tmp_path / "answer"
    with closing(WorldAdapter(seeds=())) as world:
        review = second_example(world)
        assert review["questions"][0]["path"] == "vm.py"
        world.save(saved)
    original = saved.read_bytes()
    files = [arg for name in VERSIONS for arg in ("--file", name)]

    def confirm(condition, expected, *, choice="use", error=None):
        suite.write_text("import unittest, vm, disk, image\n"
                         "class TestVersions(unittest.TestCase):\n"
                         f"    def test_version(self): self.assertTrue({condition})\n")
        result = subprocess.run([sys.executable, "-m", "scripts.ocelot_code", "--json", "--explain",
                                 "--root", root, *files, "--load-session", saved, "--save-session", destination,
                                 "--answer-edit", str(review["request_id"]), choice, "--test-edits", suite],
                                capture_output=True, text=True, timeout=90)
        assert result.returncode == expected, result.stderr
        assert saved.read_bytes() == original
        if error:
            assert error in result.stderr and not result.stdout and not destination.exists()
            return
        edit = json.loads(result.stdout)
        assert edit["session_saved"] == destination.is_file() == bool(edit.get("comparison"))
        assert "approved edit at vm.py:1:11" in result.stderr
        if not edit["session_saved"]:
            assert "Retry the original question" in result.stderr and not edit["patch"] and not edit["changed"]
        assert {path.name: path.read_text() for path in root.iterdir()} == VERSIONS
        return edit

    return confirm, root, destination, review


def test_only_a_pass_containing_the_approved_site_can_teach_after_restart(offer):
    confirm, root, destination, review = offer
    refused = confirm("vm.VERSION == 1 and disk.VERSION == 2 and image.VERSION == 1", 2)
    checks = refused["checks"]
    assert checks["status"] == "no_match" and checks["matches"] == []
    assert len(checks["tested"]) == 6
    passed, = [trial for trial in checks["tested"] if not trial["failed"]]
    assert [site["path"] for site in passed["sites"]] == ["disk.py"]

    # The old question is still open. Here either single edit passes.
    edit = confirm("vm.VERSION == 2 or disk.VERSION == 2", 0)
    assert edit["changed"] == ["vm.py:1"] and edit["choice"] == "use"
    assert edit["checks"]["matches"] == [[edit["answered_site"]]]
    assert len(edit["checks"]["tested"]) == 3
    assert edit["comparison"]["status"] == "improved"
    assert edit["comparison"]["patch_sha256"] == digest(edit["patch"])
    assert edit["comparison"]["approved_question"] == review["request_id"]
    with closing(WorldAdapter.load(destination)) as world:
        with pytest.raises(ValueError, match="no longer current"):
            world.answer_working_files(VERSIONS, review["request_id"], "use")
        lesson, = review["lesson_ids"]
        transferred = world.preview_working_edits("other.py", "REVISION = 1\n", lesson_id=lesson)
        assert transferred["changed"] == [1] and "+REVISION = 2" in transferred["patch"]
    if shutil.which("git"):
        subprocess.run(["git", "apply", "-"], cwd=root, input=edit["patch"], text=True, check=True)
        assert {p.name: p.read_text() for p in root.iterdir()} == {**VERSIONS, "vm.py": "VERSION = 2\n"}


def test_confirmation_requires_a_unique_smallest_compatible_group(offer):
    confirm, _, _, _ = offer
    result = confirm("vm.VERSION == 2 and (disk.VERSION == 2 or image.VERSION == 2)", 2)
    assert result["checks"]["status"] == "ambiguous"
    assert [[p["path"] for p in sites] for sites in result["checks"]["matches"]] == [
        ["vm.py", "disk.py"], ["vm.py", "image.py"]]
    assert confirm("vm.VERSION == 1", 0)["checks"]["status"] == "already_satisfied"
    edit = confirm("disk.VERSION == 2", 0)
    assert edit["changed"] == ["vm.py:1", "disk.py:1"]
    assert len(edit["checks"]["tested"]) == 6


def test_refuse_keep_and_changed_files_before_publishing(offer):
    confirm, root, _, _ = offer
    confirm("vm.VERSION == 2", 2, choice="keep", error="needs use")
    (root / "image.py").write_text("VERSION = 3\n")
    confirm("vm.VERSION == 2", 2, error="same working file")


@pytest.mark.parametrize("name", ["binding_teach_answer", "binding_plan_placements", "binding_check_placements",
                                  "binding_readback", "binding_assess", "binding_remember"])
def test_checked_answer_needs_teaching_measurement_and_readback(name):
    from domains.code_practice import preview_files

    with closing(WorldAdapter(seeds=())) as staged:
        review = second_example(staged)
        assert staged.inner.remove_rule(staged.inner.rule_names().index(name))
        with pytest.raises(ValueError):
            preview_files(staged, VERSIONS, answer=(review["request_id"], "use"),
                          check_files=lambda files: report(files, required=files["vm.py"] == "VERSION = 2\n"))
        assert not staged.s.nodes("BindingCheck")


@pytest.mark.parametrize("damage", ["withdraw", "change_question", "change_approval", "move_site", "late"])
def test_a_changed_confirmation_is_not_evidence(damage):
    from domains.code_practice import preview_files
    from substrate_rs import NodeID

    with closing(WorldAdapter(seeds=())) as staged:
        review = second_example(staged)
        request = NodeID(review["request_id"])
        if damage == "withdraw":
            label, = staged.s.nodes("BindingExample")
            staged.s.remove_edge(NodeID(review["lesson_ids"][0]), "binding_example", label)
        if damage == "change_question":
            question = staged.s.node(request)["attrs"]["question"]
            staged.s.set_attr(request, "question", dict(question, index=1))

        def observe(files):
            if files != VERSIONS:
                active, = [n for n in staged.s.nodes("BindingRequest") if staged.inner.has_edge(
                    n, "answers_binding", request)]
                if damage == "late":
                    question = staged.s.node(request)["attrs"]["question"]
                    staged.s.set_attr(request, "question", dict(question, index=1))
                if damage == "move_site":
                    staged.s.set_attr(active, "answered_index", 1)
                if damage == "change_approval":
                    staged.s.set_attr(active, "approved_example", dict(index=0, output=[]))
            return report(files, required=files["vm.py"] == "VERSION = 2\n")

        with pytest.raises(ValueError):
            preview_files(staged, VERSIONS, answer=(request.value, "use"), check_files=observe)
        assert not staged.s.nodes("BindingCheck")


@pytest.mark.skipif(not shutil.which("bwrap"), reason="trusted project checks require bubblewrap")
def test_confirm_one_described_call_and_recall_new_words_after_reload(tmp_path):
    state = tmp_path / "question"
    target = tmp_path / "confirmed"
    root = tmp_path / "checkout"
    root.mkdir()
    path = "calls.py"
    body = "def fetch(x): return x\ndef read(x): return 2 * x\ndef run(order): return fetch(order)\n"
    (root / path).write_text(body)
    with closing(WorldAdapter(seeds=())) as world:
        source = "def execute(user): return send(user)\n"
        example = world.preview_working_edits("a.py", source.replace("send", "post"), parent=source, unit="call",
                                              instruction="route send through post")
        lesson, = example["lesson_ids"]
        review = world.preview_working_edits(path, body, instruction="route fetch through read", lesson_id=lesson)
        assert review["questions"][0]["described"]
        world.save(state)
    suite = tmp_path / "test_calls.py"
    suite.write_text("import unittest, calls\nclass Check(unittest.TestCase):\n"
                     "    def test_run(self): self.assertEqual(calls.run(17), 34)\n")
    result = subprocess.run([sys.executable, "-m", "scripts.ocelot_code", "--json", "--root", root,
                             "--file", path, "--load-session", state, "--save-session", target,
                             "--answer-edit", str(review["request_id"]), "use", "--test-edits", suite],
                            capture_output=True, text=True, timeout=90)
    assert result.returncode == 0, result.stderr
    edit = json.loads(result.stdout)
    assert edit["changed"] == [3] and edit["session_saved"] and "return read(order)" in edit["patch"]
    assert edit["checks"]["tested"][0]["sha256"] == edit["after"]
    with closing(WorldAdapter.load(target)) as world:
        next_use = world.preview_working_edits("c.py", "def merge(data): return add(data[0], 17)\n",
                                               instruction="route add through emit")
        assert "return emit(data[0], 17)" in next_use["patch"]
