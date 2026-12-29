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
