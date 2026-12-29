"""Repairs that need facts from other methods or a sibling module."""
import shutil

import pytest

from domains import repository_coding as coding
from domains.repository_checks import suite_checks
from scripts.ocelot_code import explain

pytestmark = pytest.mark.skipif(not coding._ENGINE.is_file() or not shutil.which("bwrap"),
                                reason="requires native editor and bubblewrap")


def attempt(tmp_path, files, ticket, suite, budget=4):
    test = tmp_path / "test_use.py"
    test.write_text(suite)
    with suite_checks(files, [test]) as checks:
        return coding.repair(ticket, files, checks=checks, budget=budget)


def edit(result, path):
    assert result["status"] == "proposed", result.get("reason")
    assert result["public_checks"] == "improved_twice"
    revision, = result["revisions"]
    assert revision["path"] == path
    return revision["updated"]


SOURCE = "library/shelf.py"
CHILD = "library/corner.py"
BASE = """class Shelf:
    def find(self, title):
        return title == "Blue"

    def sample(self):
        return self.find("Blue")
"""
SMALL = """from .shelf import Shelf


class Corner(Shelf):
    def first(self):
        return super().sample()
"""
FILES = {"library/__init__.py": "", SOURCE: BASE, CHILD: SMALL}
RENAME = "Rename Shelf.find() to Shelf.locate()."
SUITE = """import unittest
from library.shelf import Shelf
from library.corner import Corner


class Queries(unittest.TestCase):
    def test_preserved(self):
        self.assertTrue(Corner().first())

    def test_new(self):
        self.assertTrue(Corner().locate("Blue"))
        self.assertFalse(Shelf().locate("Red"))
"""


@pytest.mark.parametrize("receiver", ["Shelf", "Corner"])
def test_resolve_direct_relative_base(tmp_path, capsys, receiver):
    result = attempt(tmp_path, FILES, RENAME, SUITE.replace("Corner().locate", receiver + "().locate"))
    assert edit(result, SOURCE) == BASE.replace("find(", "locate(")
    links = [n["attrs"] for n in result["native_graph"]["nodes"] if n["type"] == "CodeInheritedMethod"]
    assert links == [dict(path=CHILD, line="4", **{"class": "Corner"})]
    explain(result["native_graph"])
    assert "Corner inherits the method in library/corner.py" in capsys.readouterr().err


@pytest.mark.parametrize("child, additions", [
    (SMALL + "\n    def locate(self, arg):\n        return False\n", {}),
    (SMALL + "    def find(self, name):\n        return name\n", {}),
    (SMALL + "    def __setattr__(self, name, value):\n        pass\n", {}),
    (SMALL + "    def call(self):\n        return super().find('Blue')\n", {}),
    (SMALL + "    def run(self):\n        return getattr(self, 'find')\n", {}),
    (SMALL + "    locate = property(lambda obj: None)\n", {}),
    (SMALL.replace("Corner(Shelf)", "Corner(Shelf, object)"), {}),
    (SMALL.replace("from .shelf", "from library.shelf"), {}),
    (SMALL.replace("import Shelf", "import Shelf as Base").replace("(Shelf)", "(Base)"), {}),
    (SMALL.replace("class Corner", "Base = Shelf\nclass Corner").replace("(Shelf)", "(Base)"), {}),
    (SMALL, {"library/other.py": "from .corner import Corner\nclass Mini(Corner):\n    pass\n"}),
    (SMALL, {"library/other.py": "from .corner import Corner\ndef go(): return Corner().find('Blue')\n"}),
    (SMALL, {"library/other.py": "from .corner import Corner\ndef go(c): return getattr(c, 'locate')\n"}),
])
def test_external_use_still_blocks_release(tmp_path, child, additions):
    files = {**FILES, CHILD: child, **additions}
    answer = attempt(tmp_path, files, RENAME, SUITE.replace("Corner().locate", "Shelf().locate"))
    assert not answer["patch"] and answer["status"] == "needs_clarification"


STATUS = """class Recorder:
    def __init__(self):
        self._open = False
        self._blocked = False
        self.count = 0

    def allow(self):
        self._open = True

    def hold(self):
        self._blocked = True

    def is_open(self) -> bool:
        return self._open

    def blocked(self):
        return self._blocked

    def start(self, value):
        if not self._open or self._blocked:
            return
        self.count += value

    def finish(self):
        if not self._open or self._blocked:
            return
        self.count -= 1
"""
ACTIVE = "Add Recorder.is_ready() method"
READY_TEST = """import unittest
from meter import Recorder


class Permissions(unittest.TestCase):
    def test_original(self):
        r = Recorder()
        r.allow()
        r.start(4)
        r.hold()
        r.finish()
        self.assertEqual(r.count, 4)

    def test_before_open(self):
        self.assertIs(Recorder().is_ready(), False)
"""
READY = STATUS.replace("\n    def start(",
                       "\n    def is_ready(self) -> bool:\n        return self._open and not self._blocked\n"
                       "\n    def start(")


@pytest.mark.parametrize("newline", ["\n", "\r\n"])
def test_status_query_combines_evidence_from_both_writers(tmp_path, newline):
    files = {"meter.py": STATUS.replace("\n", newline)}
    result = attempt(tmp_path, files, ACTIVE, READY_TEST)
    proposed = edit(result, "meter.py")
    assert proposed == READY.replace("\n", newline)
    sites = [n["attrs"]["role"] for n in result["native_graph"]["nodes"] if n["type"] == "CodeApiSite"]
    assert sites.count("shared early return") == sites.count("boolean accessor") == 2
    suite = tmp_path / "test_extra.py"
    suite.write_text(READY_TEST + """
    def test_all_states(self):
        for enabled in [True, False]:
            for blocked in [True, False]:
                r = Recorder()
                if enabled:
                    r.allow()
                if blocked:
                    r.hold()
                r.start(4)
                self.assertIs(r.is_ready(), r.count == 4)
""")
    with suite_checks({"meter.py": proposed}, [suite]) as checks:
        observed = checks.measure()
        assert not observed["failed"] and len(observed["passed"]) == 3


@pytest.mark.parametrize("old,new", [
    ("def finish(self)", "def start(self, value=1)"),
    ("if not self._open or self._blocked:", "if not self._open or self._open:"),
    ("if not self._open or self._blocked:", "if not self.is_open() or self._blocked:"),
    ("if not self._open or self._blocked:", "if not self._open and self._blocked:"),
    ("self._open = False", "self._open = 0"),
    ("self._open = True", "self._open = bool(self.count)"),
    ("self._open = True", "self._open = False"),
    ("return self._blocked", "return not self._blocked"),
    ("self._blocked = True", "self._blocked = True\n        self._open, self.other = 1, 2"),
    ("self.count -= 1", "pass"),
    ("class Recorder:", "class Recorder:\n    bool = 3"),
    ("class Recorder:", "class Recorder:\n    def __getattr__(self, name): raise AttributeError(name)"),
])
def test_inconsistent_or_unbound_status_query(tmp_path, old, new):
    changed = STATUS.replace(old, new, 1)
    result = attempt(tmp_path, {"meter.py": changed}, ACTIVE, READY_TEST)
    assert not result["patch"] and result["status"] == "needs_clarification"


def test_two_mutations_must_agree(tmp_path):
    only_one = STATUS.replace("if not self._open or self._blocked:", "if not self._open:", 1)
    result = attempt(tmp_path, {"meter.py": only_one}, ACTIVE, READY_TEST)
    assert result["status"] == "needs_clarification"
    assert not coding.repair(ACTIVE, {"meter.py": STATUS})["patch"]
    assert not attempt(tmp_path, {"meter.py": STATUS}, "Do not " + ACTIVE, READY_TEST)["patch"]
