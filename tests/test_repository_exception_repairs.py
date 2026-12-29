"""Bind a requested exception or an existing rejection decorator to its origin."""
import shutil

import pytest

from domains import repository_coding as coding
from domains.repository_checks import sha
from domains.repository_pytest import pytest_checks
from scripts.ocelot_code import explain

pytestmark = pytest.mark.skipif(not coding._ENGINE.is_file() or not shutil.which("bwrap"),
                                reason="requires native editor and bubblewrap")

DEFINITIONS = '''__all__ = ["ListError", "MissingItem"]


class ListError(Exception):
    pass


class MissingItem(ListError):
    """An item does not belong to this order."""
'''

EXPORT = "from .errors import *\n"
MENU = '''import cafe as shop


def serve(menu, order):
    if order not in menu:
        raise shop.ListError("missing item")
    return menu[order]
'''

CHECKS = '''import pytest
from cafe import MissingItem
from cafe.service import serve


def test_missing():
    with pytest.raises(MissingItem, match="missing item"):
        serve({"tea": 1}, "coffee")


def test_served():
    assert serve({"tea": 1}, "tea") == 1
'''
FILE = "cafe/service.py"
LIB = "cafe/errors.py"
PUBLIC = "cafe/__init__.py"
REQUEST = "Raise MissingItem for an order not in the menu."


def files(menu=MENU, library=DEFINITIONS, export=EXPORT):
    return {FILE: menu, PUBLIC: export, LIB: library}


def run(tmp_path, source, request=REQUEST, checks=CHECKS):
    test = tmp_path / "test_counter.py"
    test.write_text(checks)
    with pytest_checks(source, [test]) as suite:
        return coding.repair(request, source, checks=suite, budget=6)


def facts(answer, kind):
    return [node["attrs"] for node in answer["native_graph"]["nodes"] if node["type"] == kind]


def no_rule(answer, kind="raise_named_exception"):
    assert not any(candidate["operation"] == kind for candidate in facts(answer, "CodeRepairCandidate"))


@pytest.mark.parametrize("target", ["shop.MissingItem", "MissingItem"])
@pytest.mark.parametrize("export", [EXPORT, "from .errors import MissingItem, ListError\n"])
def test_repair_comes_from_a_checked_export(tmp_path, capsys, target, export):
    source = files(export=export)
    result = run(tmp_path, source, REQUEST.replace("MissingItem", target))
    assert result["status"] == "proposed", result["reason"]
    revision, = result["revisions"]
    assert revision["updated"] == MENU.replace("ListError", "MissingItem")
    assert revision["path"] == FILE and result["public_checks"] == "improved_twice"
    imported, = facts(result, "CodeImportedException")
    assert imported["symbol"] == "MissingItem" and imported["path"] == LIB
    assert imported["sha256"] == sha(source[LIB].encode())
    exports = facts(result, "CodePublicExport")
    assert {x["path"] for x in exports} == ({PUBLIC, LIB} if export == EXPORT else {PUBLIC})
    assert all(x["sha256"] == sha(source[x["path"]].encode()) for x in exports)
    assert not facts(result, "CodeImportedIteration")
    explain(result["native_graph"])
    assert "Reuse MissingItem from cafe/errors.py" in capsys.readouterr().err


@pytest.mark.parametrize("request_text", [
    "Do not raise MissingItem.",
    "Don't raise MissingItem.",
    "Raise MissingItem or ListError.",
    "Never raise shop.MissingItem.",
    "Raise other.MissingItem.",
    "Raise MissingItem and raise ListError.",
    "The exception should change.",
    "Raise UnavailableHere.",
    "Raise MissingItem.__call__.",
])
def test_expected_class_is_not_guessed_from_tests_or_messages(tmp_path, request_text):
    no_rule(run(tmp_path, files(), request_text))


@pytest.mark.parametrize("source", [
    files(menu=MENU + "\nshop.MissingItem = ValueError\n"),
    files(library=DEFINITIONS.replace("class MissingItem(ListError):", "class MissingItem(ListError):\n    def __new__(cls): pass")),
    files(library=DEFINITIONS.replace("class MissingItem(ListError):", "class MissingItem(BaseException):")),
    files(library=DEFINITIONS.replace("class MissingItem(ListError):", "class MissingItem(ListError, LookupError):")),
    files(library=DEFINITIONS + "\nMissingItem = ListError\n"),
    files(export=EXPORT + "\nMissingItem = ListError\n"),
    files(export="from .errors import ListError\n"),
    {**files(export=EXPORT + "from .duplicate import *\n"), "cafe/duplicate.py": DEFINITIONS},
])
def test_missing_conflicting_or_nontrivial_types_are_not_import_anchors(tmp_path, source):
    # Keep the parent test valid even when the export does not exist or is
    # shadowed. The expected exception remains confined to the observer.
    test = CHECKS.replace("from cafe import MissingItem", "").replace("raises(MissingItem", "raises(KeyError")
    no_rule(run(tmp_path, source, checks=test))


def test_builtin_type_replacement_needs_a_named_request(tmp_path):
    source = {FILE: MENU.replace("import cafe as shop", "").replace("shop.ListError", "ValueError")}
    test = CHECKS.replace("from cafe import MissingItem", "").replace("raises(MissingItem", "raises(KeyError")
    result = run(tmp_path, source, "Raise KeyError in serve for an absent drink.", test)
    assert result["status"] == "proposed", result["reason"]
    revision, = result["revisions"]
    assert revision["updated"] == source[FILE].replace("ValueError", "KeyError")
    assert not facts(result, "CodeImportedException")
    no_rule(run(tmp_path, source, "Use a more specific exception in serve.", test))


WRAPPER = '''__all__ = ["exclude"]


def exclude(category):
    is_hot = category == 'hot'

    def wrap(func):
        def validate(order):
            if order == 'soup' and is_hot:
                raise ValueError("cannot freeze soup")
            return func(order)
        return validate
    return wrap
'''
STATIONS = '''from cafe import exclude


@exclude('hot')
def chill(order):
    return order


@exclude('hot')
def store(order):
    return order


def freeze(order):
    """Return the order after freezing."""
    return order
'''

EXAMPLE = '''import pytest
from cafe.service import chill, freeze, store


def test_rejected():
    for prep in (chill, store, freeze):
        with pytest.raises(ValueError):
            prep("soup")


def test_ordinary():
    assert freeze("water") == "water"
'''
INSTRUCTION = "Raise on hot drinks in freeze."


def test_decorator_must_come_from_precedent(tmp_path):
    answer = run(tmp_path, files(STATIONS, WRAPPER), INSTRUCTION, EXAMPLE)
    assert answer["status"] == "proposed", answer.get("reason")
    revision, = answer["revisions"]
    assert revision["updated"] == STATIONS.replace("def freeze", "@exclude('hot')\ndef freeze")
    definition, = facts(answer, "CodeImportedDecorator")
    assert definition["symbol"] == "exclude" and definition["path"] == LIB
    assert any(site["role"] == "exercised body" for site in facts(answer, "CodeFlowEvidence"))
    assert len([f for f in facts(answer, "CodeFlowEvidence") if f["role"] == "same decorator position"]) == 2


@pytest.mark.parametrize("source, request_text, tests", [
    (files(STATIONS, WRAPPER), "Raise on cold drinks in freeze.", EXAMPLE),
    (files(STATIONS, WRAPPER), "Never " + INSTRUCTION, EXAMPLE),
    (files(STATIONS, WRAPPER), INSTRUCTION, EXAMPLE.replace("chill, store, freeze", "freeze, store, chill").replace("raises(ValueError)", "raises(IndexError)")),
    (files(STATIONS, WRAPPER), "Raise on hot drinks in dry.", EXAMPLE),
    (files(STATIONS.replace("def freeze(order)", "def freeze(order, k=1)"), WRAPPER), INSTRUCTION, EXAMPLE),
    (files(STATIONS.replace("@exclude('hot')\n", "", 1), WRAPPER), INSTRUCTION, EXAMPLE),
    (files(STATIONS.replace("def freeze", "@exclude('cold')\ndef freeze"), WRAPPER), INSTRUCTION, EXAMPLE),
    (files(STATIONS, WRAPPER.replace("return validate", "return func")), INSTRUCTION, EXAMPLE),
    (files(STATIONS, WRAPPER.replace("return wrap", "return str")), INSTRUCTION, EXAMPLE),
])
def test_decline_without_matching_callers_and_rejection(tmp_path, source, request_text, tests):
    no_rule(run(tmp_path, source, request_text, tests), "reuse_rejection_decorator")
