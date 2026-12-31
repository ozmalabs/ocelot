"""Trusted test dependencies are visible to the guest, outside the editable snapshot."""
from contextlib import closing
from hashlib import sha256
import json
import subprocess
import sys
from types import SimpleNamespace

import pytest

from domains.practice_checks import _observe
from domains.repository_checks import suite_checks
from scripts.ocelot_code import _test_support
from substrate.world_adapter import WorldAdapter


MODULE = "shop/bill.py"
BEFORE = "from .rates import build\n\ndef draw(amount):\n    return build(amount)\n"
AFTER = BEFORE.replace("amount):", "amount, factor=1):").replace("build(amount)", "build(amount * factor)")
SUPPORT = {"shop/__init__.py": "", "shop/rates.py": "def build(value):\n    return value + 2\n"}
TESTS = """import unittest
from shop.bill import draw


class Example(unittest.TestCase):
    def test_old(self):
        self.assertEqual(draw(1), 3)

    def test_new(self):
        self.assertEqual(draw(4, factor=2), 10)
"""


@pytest.fixture
def project(tmp_path):
    root = tmp_path / "project"
    for path, source in {**SUPPORT, MODULE: BEFORE, "data.py": "# more\n"}.items():
        file = root / path
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_bytes(source.encode())
    test = tmp_path / "test_shop.py"
    test.write_text(TESTS)
    return root, test


def support(root, *names):
    return _test_support(SimpleNamespace(root=root, files=[MODULE], test_support=names))


def test_support_only_takes_python_from_named_directories_and_drops_the_editable_target(project):
    root, _ = project
    source = root / "shop"
    for name in (".cache/hidden.py", ".git/hooks.py", "__pycache__/junk.py", "LICENSE", "a.txt"):
        path = source / name
        path.parent.mkdir(exist_ok=True)
        path.write_text("ignored")
    (source / "nested").mkdir()
    (source / "nested" / "__init__.py").write_bytes(b"# helper\r\n")
    result = support(root, "shop", "data.py")
    assert result == {**SUPPORT, "data.py": "# more\n", "shop/nested/__init__.py": "# helper\r\n"}


@pytest.mark.parametrize("bad", [
    (".",), ("/",), ("./shop",), ("../shop",), ("shop/../data.py",), ("shop/.git",), ("shop", "shop/rates.py"),
    ("data.py", "data.py"), (MODULE,), ("test.txt",), ("empty",),
])
def test_invalid_or_overlapping_requests(project, bad):
    root, _ = project
    (root / "empty").mkdir()
    (root / "test.txt").write_text("ignore")
    with pytest.raises(ValueError):
        support(root, *bad)


@pytest.mark.parametrize("link", ["folder", "module", "root", "parent"])
def test_unlinked_files_only(project, link):
    root, _ = project
    (root / "other").mkdir()
    if link == "module":
        (root / "shop/extra.py").symlink_to(root / "data.py")
    if link == "folder":
        (root / "shop/common").symlink_to(root / "other", target_is_directory=True)
    (root / "alias").symlink_to(root / "shop", target_is_directory=True)
    name = {"root": "alias", "parent": "alias/rates.py"}.get(link, "shop")
    with pytest.raises(ValueError):
        support(root, name)


@pytest.mark.parametrize("invalid", [b"\0", b"\xff", b"x" * (4 << 20)], ids=["null", "encoding", "total"])
def test_support_keeps_the_source_byte_limit(project, invalid):
    root, _ = project
    (root / "shop/extra.py").write_bytes(invalid)
    with pytest.raises(ValueError):
        support(root, "shop")


def test_hold_imports_fixed_and_include_them_in_the_check_identity(project):
    root, test = project
    editable = {MODULE: BEFORE}
    extra = support(root, "shop")
    with _observe(editable, [test], support=extra) as suite:
        extra["shop/rates.py"] = "def build(value): return 0\n"
        (root / "shop/rates.py").write_text(extra["shop/rates.py"])
        old, traces = suite.coverage(MODULE, BEFORE)
        assert len(old["passed"]) == len(old["failed"]) == 1
        assert set(old["sources"]) == {MODULE}
        assert traces and all(t["path"] == MODULE for t in traces)
        changed = suite(MODULE, AFTER)
        assert len(changed["passed"]) == 2 and changed["failed"] == []
        assert old["suite_sha256"] == changed["suite_sha256"]
    with _observe(editable, [test], support=support(root, "shop")) as suite:
        now = suite(MODULE, AFTER)
        assert len(now["failed"]) == 2
        assert now["sources"] == changed["sources"] and now["suite_sha256"] != changed["suite_sha256"]


def test_the_guest_cannot_overlay_an_import_or_take_it_as_a_second_candidate(project):
    _, test = project
    with suite_checks({MODULE: BEFORE}, [test], support=SUPPORT) as suite:
        for path in ("shop/rates.py", "shop/./rates.py", "not_in_scope.py"):
            with pytest.raises(ValueError, match="support"):
                suite.measure(dict(path=path, updated=""))
        with pytest.raises(ValueError, match="same source"):
            suite.run_files({**SUPPORT, MODULE: AFTER})


def test_a_supporting_file_cannot_be_a_test_or_an_edited_file(project):
    _, test = project
    with pytest.raises(ValueError, match="shadow"):
        suite_checks({MODULE: BEFORE}, [test], support={test.name: "import os\n"})
    with pytest.raises(ValueError, match="separate"):
        with suite_checks({MODULE: BEFORE}, [test], support={MODULE: AFTER}):
            pass


def test_multi_file_coverage_never_promotes_imports_to_sources(project):
    _, test = project
    sources = {MODULE: BEFORE, "other.py": "x = 1\n"}
    with _observe(sources, [test], support=SUPPORT) as suite:
        report, rows = suite.coverage(sources)
        assert set(report["sources"]) == set(sources) == {r["path"] for r in rows}
        assert suite({**sources, MODULE: AFTER})["failed"] == []


@pytest.mark.skipif(sys.version_info < (3, 13), reason="requires CALL_KW")
def test_compare_lessons_on_one_target_in_a_larger_package(project, tmp_path):
    root, test = project
    checkpoint = tmp_path / "class"
    with closing(WorldAdapter(seeds=())) as w:
        lesson = None
        for name, item, key in (("show", "value", "count"), ("tell", "length", "units")):
            before = f"def {name}({item}):\n    return build({item})\n"
            after = f"def {name}({item}, {key}=1):\n    return build({item} * {key})\n"
            info = w.preview_working_edits("sample.py", after, parent=before, unit="function_definition/*",
                                           within=True, instruction=f"multiply by {key}", lesson_id=lesson)
            lesson, = info["lesson_ids"]
        assert info["pattern"] == "supported"
        w.save(checkpoint)
    cmd = [sys.executable, "-m", "scripts.ocelot_code", "--root", root, "--file", MODULE,
           "--load-session", checkpoint, "--compare-lessons", "--test-edits", test,
           "--rejected-keyword", "--test-support", "shop", "--trial-budget", "6", "--json"]
    result = subprocess.run(cmd, capture_output=True, text=True, timeout=60)
    assert result.returncode == 0, result.stderr
    answer = json.loads(result.stdout)
    assert answer["lesson_comparison"]["runs"] == 6 and answer["instruction"] == "multiply by factor"
    assert answer["after"] == sha256(AFTER.encode()).hexdigest()
    assert answer["path"] == MODULE and "rates.py" not in answer["patch"]
    for name, content in {**SUPPORT, MODULE: BEFORE}.items():
        assert (root / name).read_text() == content


@pytest.mark.parametrize("args", [[], ["--test-edits", "suite.py", "--file", "program.ts"]])
def test_support_cannot_run_outside_a_trusted_python_check(args):
    cmd = [sys.executable, "-m", "scripts.ocelot_code", "--ask-edit", "multiply by factor",
           "--test-support", "shop", *args]
    result = subprocess.run(cmd, capture_output=True, text=True, timeout=30)
    assert result.returncode == 2 and "--test-support needs" in result.stderr
