"""Check the independent setup and scoring rules without replaying any project."""
import ast
from pathlib import Path

import pytest

from evaluation.repository_coding.behaviour import cases, select


def test_size_groups_and_disjoint_roles():
    code, test = "src/one/file.py", "tests/test_file.py"
    change = {code: (1, 1), test: (3, 2)}
    assert cases.roles("one", change)["group"] == "one"
    assert cases.roles("one", {**change, code: (0, 2)})["group"] == "broader"
    assert cases.roles("one", {**change, code: (16, 16)})["group"] == "broader"
    assert cases.roles("one", {**change, code: (17, 16)}) == "size"
    assert cases.roles("one", {**change, test: (0, 1)}) == "size"
    assert cases.roles("one", {**change, "src/one/other.py": (1, 0)}) == "scope"
    assert cases.roles("one", {**change, "one/tests/test_other.py": (1, 1)}) == "scope"
    assert not cases.implementation("one", "one/tests/test_file.py")
    assert cases.implementation("one", "one/submodule/__init__.py")
    assert not cases.implementation("one", "other/one/file.py")


def test_all_variants_stay_together():
    outcomes = {"f::test_b[0]": True, "f::test_b[1]": False, "f::test_x": False,
                "f::test_a": True, "f::test_c[::]": True, "f::test_d": True}
    assert list(cases.split(outcomes)) == ["f::test_b[0]", "f::test_b[1]", "f::test_a", "f::test_c[::]"]
    assert cases.split({**outcomes, "f::test_d": False}) is None
    assert cases.split(dict.fromkeys(outcomes, True)) is None


def test_hidden_function_and_decorator_do_not_reach_public_file():
    source = """\
import pytest


def helper():
    return 1


@pytest.mark.parametrize('a', [90, 92])
def test_hidden(a):
    assert helper() != a


class TestCalls:
    @pytest.mark.parametrize('a', [10, 11])
    def test_exposed(self, a):
        assert helper() < a

    def test_private(self):
        assert helper() == 1
"""
    public = {"file.py::TestCalls::test_exposed[10]": True, "file.py::TestCalls::test_exposed[11]": True}
    body = cases.reduce_module("file.py", source, public)
    assert "90" not in body and "test_hidden" not in body and "test_private" not in body
    assert "def helper()" in body
    assert "10, 11" in body
    assert "def test_exposed" in body
    assert len(body.splitlines()) == len(source.splitlines())
    ast.parse(body)
    with pytest.raises(ValueError):
        cases.reduce_module("file.py", source, {"file.py::test_generated": False})
    with pytest.raises(ValueError):
        cases.reduce_module("file.py", source + "\ndef test_hidden(): pass\n", public)


def test_setup_exclusion_precedes_trials_and_does_not_count_as_a_result(monkeypatch):
    rows = [{"group": "one", "id": i} for i in range(12)] + [{"group": "broader", "id": 12}]
    monkeypatch.setattr(cases, "ordered", lambda root, tips: (rows, {}))

    def qualify(root, row):
        if not row["id"]:
            raise ValueError()
        return row

    monkeypatch.setattr(cases, "qualify", qualify)
    manifest = select.select(Path("."), {})
    assert [r["id"] for r in manifest["cases"]] == list(range(1, 11)) + [12]
    assert select.summary(manifest) == {"one": {"setup": 1, "selected": 10}, "broader": {"selected": 1}}
