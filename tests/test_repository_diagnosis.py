"""Real executions for repairs inferred from related uses and public diagnostics."""
from pathlib import Path
import shutil

import pytest

from domains import repository_coding as coding
from domains.repository_checks import suite_checks
from scripts import ocelot_code

pytestmark = pytest.mark.skipif(
    not coding._ENGINE.is_file() or not shutil.which("bwrap") or not Path("/usr/bin/python3").exists(),
    reason="build runners/coding and install bubblewrap and system python3",
)


def attempt(tmp_path, source, body, **kwargs):
    case = tmp_path / "test_request.py"
    case.write_text("import unittest\nimport inventory as m\n\nclass Cases(unittest.TestCase):\n" + body)
    files = {"inventory.py": source}
    with suite_checks(files, [case], **kwargs) as checks:
        return coding.repair("Fix the change in behaviour", files, checks=checks, budget=12)


def solution(result, capsys, rule, message):
    assert result["status"] == "proposed", result["reason"]
    assert result["public_checks"] == "improved_twice"
    graph = result["native_graph"]
    assert any(n["type"] == "CodeRepairInvariant" and n["attrs"]["rule"] == rule for n in graph["nodes"])
    ocelot_code.explain(graph)
    assert message in capsys.readouterr().err
    file, = result["revisions"]
    return file["updated"]


def test_map_read_must_use_the_written_key(tmp_path, capsys):
    source = """\
def replace(state, updates):
    previous = {}
    for name, price in updates.items():
        previous[name] = state.get(price)
        state[name] = price
    return previous
"""
    result = attempt(tmp_path, source, """\
    def test_change(self):
        state = {"item": 42, 2: "other"}
        self.assertEqual(m.replace(state, {"item": 2}), {"item": 42})
        self.assertEqual(state, {"item": 2, 2: "other"})

    def test_new(self):
        self.assertEqual(m.replace({}, {"item": 2}), {"item": None})

    def test_empty(self):
        self.assertEqual(m.replace({}, {}), {})
""")
    assert solution(result, capsys, "save_before_write", "state[name]") == source.replace("get(price)", "get(name)")


def test_attribute_fallback_keeps_present_none_and_empty_strings(tmp_path, capsys):
    source = """\
def describe(item, code):
    return {'code': code, 'description': item.description}
"""
    result = attempt(tmp_path, source, """\
    def test_missing(self):
        self.assertEqual(m.describe(object(), "U3"), {"code": "U3", "description": "U3"})

    def test_present(self):
        from types import SimpleNamespace
        for value in ("", None, False, "other"):
            self.assertIs(m.describe(SimpleNamespace(description=value), "U3")["description"], value)
""")
    updated = solution(result, capsys, "missing_record_attribute", "code if description is missing")
    assert updated == source.replace("item.description", "getattr(item, 'description', code)")


def test_keyword_default_is_lazy_and_other_options_are_preserved(tmp_path, capsys):
    source = """\
def display(**settings):
    return settings


def present(default, **settings):
    return display(title=default(), **settings)
"""
    result = attempt(tmp_path, source, """\
    def test_override(self):
        settings = dict(size=7, title=None)
        self.assertEqual(m.present(lambda: 'before', **settings), dict(size=7, title=None))
        self.assertEqual(settings, dict(size=7, title=None))

    def test_lazy(self):
        self.assertEqual(m.present(self.fail, title=False), dict(title=False))

    def test_default(self):
        calls = []
        self.assertEqual(m.present(lambda: calls.append('called') or 'fallback', size=0),
                         dict(title='fallback', size=0))
        self.assertEqual(calls, ['called'])
""")
    updated = solution(result, capsys, "consume_forwarded_option", "evaluate the default only when absent")
    assert updated == source.replace("default()", "settings.pop('title') if 'title' in settings else default()")


DECLARATION = """\
class Basket:
    def get_items(self, order):
        choices = self.items
        if order.bonus:
            choices = choices + ['gift']
        return choices

    def display(self, order):
        for item in self.get_items(order):
            print(item)
"""

CONSUMER = """\
def list_items(order, flag):
    result = []
    if flag:
        for item in order.basket.items:
            result.append(item.upper())
        return result
    for item in order.basket.items:
        result.append(item)
    return result

def other(order):
    for item in order.basket.items:
        yield item
"""

ORDERS = """\
import unittest
from types import SimpleNamespace
from model import Basket
from ui import list_items

class Orders(unittest.TestCase):
    def test_bonus(self):
        box = Basket()
        box.items = ['card']
        order = SimpleNamespace(basket=box, bonus=True)
        self.assertEqual(list_items(order, True), ['CARD', 'GIFT'])

    def test_ordinary(self):
        box = Basket()
        box.items = ['card']
        order = SimpleNamespace(basket=box, bonus=False)
        self.assertEqual(list_items(order, False), ['card'])
"""


def accessor(tmp_path, *, declaration=DECLARATION, use=CONSUMER, tests=ORDERS, **other):
    case = tmp_path / "test_orders.py"
    case.write_text(tests)
    files = {"model.py": declaration, "ui.py": use, **other}
    with suite_checks(files, [case]) as checks:
        return coding.repair("Include the bonus in the list", files, checks=checks, budget=10)


def test_transfer_access_pattern_between_modules(tmp_path, capsys):
    found = accessor(tmp_path)
    file, = found["revisions"]
    assert file["path"] == "ui.py"
    assert file["updated"] == CONSUMER.replace("order.basket.items", "order.basket.get_items(order)", 2)
    assert found["public_checks"] == "improved_twice"
    graph = found["native_graph"]
    ocelot_code.explain(graph)
    assert "order.basket.get_items(order) on lines 4, 7" in capsys.readouterr().err
    assert [n["attrs"]["line"] for n in graph["nodes"] if n["type"] == "CodeCollectionConsumer"] == ["4", "7"]


@pytest.mark.parametrize("inputs", [
    {"shadow.py": "class Basket: pass\n"},
    {"declaration": DECLARATION.replace("choices = self.items", "choices = ['card']")},
    {"declaration": DECLARATION.replace("choices = choices + ", "choices = ")},
    {"declaration": DECLARATION.replace("self.get_items(order)", "self.items")},
    {"declaration": DECLARATION + "\n    def get_items(self, order): return self.items\n"},
    {"tests": ORDERS.replace("list_items(order, False), ['card']", "list_items(order, True), ['CARD']")},
    {"use": CONSUMER.replace("        return result", "        order = None\n        return result")},
])
def test_no_access_pattern_when_evidence_is_incomplete(tmp_path, inputs):
    result = accessor(tmp_path, **inputs)
    assert not any(n["type"] == "CodeCollectionAccessor" for n in result["native_graph"]["nodes"])
    assert not result["patch"]
