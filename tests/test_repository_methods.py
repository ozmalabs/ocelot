"""A versioned change observed through the same CLI used on a Git parent."""
import json
from pathlib import Path
import shutil
import subprocess

import pytest

from domains import repository_coding as coding
from scripts import ocelot_code as cli


SOURCE = Path(__file__).parents[1] / "runners/coding/tests/fixtures/warehouse.py"
TRANSITION = {
    "transition": "pause",
    "in": "Shelf",
    "using": {
        "from": "publish",
        "keep": ["payload"],
        "clear": ["label"],
        "empty": {"sheet": "tags"},
        "error": "bad",
        "doc": "Save an empty `sheet` until the next publication.",
    },
}
PLAN = {"lessons": {}, "steps": [
    "Extract tail at before as _store taking old,payload,label,sheet repeating stamp with state live in Shelf.publish.",
    "Expose state as state after size in _store.",
    TRANSITION,
]}
CHECKS = """import unittest
from warehouse import Shelf


class Publication(unittest.TestCase):
    def test_original(self):
        store = Shelf()
        first = store.publish({'name': 'mint'})
        self.assertEqual(first['size'], 1)
        self.assertEqual(first['serial'], 1)
        self.assertEqual(first, store.latest())
        with self.assertRaises(ValueError):
            store.publish({'name': 'thyme'}, base=0)
        self.assertEqual(first, store.latest())

    def test_pause(self):
        store = Shelf()
        with self.assertRaises(ValueError):
            store.pause('checking', base=0)
        first = store.publish({'name': 'mint'})
        self.assertEqual(first['state'], 'live')
        with self.assertRaises(TypeError):
            store.pause('checking', 1)
        with self.assertRaises(ValueError):
            store.pause('', base=1)
        paused = store.pause('checking', base=1)
        self.assertEqual(paused, {'payload': first['payload'], 'serial': 2, 'state': 'checking',
                                  'label': None, 'sheet': {'tags': []}, 'size': 0})
        with self.assertRaises(ValueError):
            store.pause('checking', base=1)
        self.assertEqual(store.pause('checking', base=2), paused)
        final = store.publish({'name': 'thyme'}, base=2)
        self.assertEqual(final['serial'], 3)
        self.assertEqual(final['state'], 'live')
        self.assertEqual(final['sheet'], {'tags': ['thyme']})
"""


def test_transition_uses_a_single_quoted_command_and_cannot_change_the_step_count():
    text = coding.plan_text(PLAN)
    assert len(text.splitlines()) == 3 and text.count("`") == 2
    assert r"\u0060sheet\u0060" in text
    for change in [{"transition": "bad name"}, {"in": 3}, {"regression": "test"},
                   {"using": float("nan")}, {"in": "Shelf.\nOther"}]:
        with pytest.raises(ValueError):
            coding.plan_text({"lessons": {}, "steps": [TRANSITION | change]})


@pytest.mark.skipif(not coding._ENGINE.is_file(), reason="build runners/coding")
def test_later_change_cannot_silently_drop_a_captured_input():
    plan = {
        "lessons": {"omit": {"language": "python", "before": "x = value + 1", "after": "x = 0"}},
        "steps": [
            "Extract tail at x as _write in Counter.bump.",
            "Apply omit in _write.",
        ],
    }
    src = "class Counter:\n    def bump(self, value):\n        x = value + 1\n        return x\n"
    result = coding.propose(coding.plan_text(plan), {"counter.py": src})
    assert result["status"] == "needs_clarification" and not result["patch"]
    assert "a later edit changed the captured operands" in result["reason"]


@pytest.mark.skipif(not coding._ENGINE.is_file() or not shutil.which("bwrap")
                    or not Path("/usr/bin/python3").exists(), reason="requires editor and isolated guest")
def test_transition_reloads_and_reuses_original_writer_on_new_inputs(tmp_path, capsys):
    repo = tmp_path / "repo"
    tracked = repo / "lib/warehouse.py"
    tracked.parent.mkdir(parents=True)
    tracked.write_bytes(SOURCE.read_bytes())
    for args in (["init", "-q"], ["add", "lib/warehouse.py"],
                 ["-c", "user.name=Tester", "-c", "user.email=example@example.invalid",
                  "-c", "commit.gpgsign=false", "commit", "-qm", "parent"]):
        subprocess.run(["git", "-C", repo, *args], check=True)
    saved, verified, proposal, plan, suite = (
        tmp_path / name for name in ("saved", "verified", "proposal.json", "plan.json", "test_publish.py"))
    plan.write_text(json.dumps(PLAN))
    suite.write_text(CHECKS)
    base = ["--root", str(repo)]
    assert cli.main([*base, "--ticket", "Allow pausing a publication", "--plan", str(plan),
                     "--save-session", str(saved), "--json", "--explain"]) == 0
    reply = capsys.readouterr()
    assert "Move statements from before into _store" in reply.err
    assert "Repeat the guarded lookup for stamp" in reply.err
    assert "Match base to serial and reuse _store" in reply.err
    proposal.write_text(reply.out)
    result = json.loads(reply.out)
    assert result["status"] == "proposed" and result["files"] == 1
    assert cli.main([*base, "--record-checks", str(result["request_id"]), "--load-session", str(saved),
                     "--proposal-json", str(proposal), "--verify-suite", str(suite), "--python-root", "lib",
                     "--save-session", str(verified)]) == 0
    report = json.loads(capsys.readouterr().out)
    assert report["status"] == "improved" and report["preserved"] == 1
    assert len(report["fixed"]) == 1 and report["fixed"][0].endswith("test_pause")
    assert not report["regressed"] and verified.is_file() and tracked.read_bytes() == SOURCE.read_bytes()


@pytest.mark.skipif(not coding._ENGINE.is_file(), reason="build runners/coding")
def test_method_context_uses_the_named_entry_and_refuses_two_real_definitions():
    files = {"store.py": SOURCE.read_text(), "demo.py": "class Shelf:\n    def test_stock(self): pass\n"}
    plan = coding.plan_text(PLAN).replace(" taking old,payload,label,sheet", "")
    result = coding.discover("Share the writer", files, instructions=plan)
    assert result["status"] == "proposed"
    revision, = result["revisions"]
    assert revision["path"] == "store.py"
    assert "def _store(self, old, payload, label, sheet, state):" in revision["updated"]
    files["demo.py"] = "class Shelf:\n    def publish(self): pass\n"
    result = coding.discover("Share the writer", files, instructions=plan)
    assert result["status"] == "needs_clarification" and "ambiguous" in result["reason"]
    assert not result["patch"]


@pytest.mark.skipif(not coding._ENGINE.is_file() or not shutil.which("bwrap")
                    or not Path("/usr/bin/python3").exists(), reason="requires editor and isolated guest")
def test_two_indexes_preserve_key_order_repetition_and_the_alternative(tmp_path, capsys):
    from domains.repository_checks import suite_checks

    files = {"basket.py": SOURCE.with_name("basket.py").read_text()}
    plan = """Index prices like names using cost in assemble.
Pair block with prices via names in assemble.
Choose receipt by confirmed else `save('quote', {'keys': keys})` in assemble."""
    answer = coding.discover("Include ordered totals on sales", files, instructions=plan)
    assert answer["status"] == "proposed"
    cli.explain(answer["native_graph"])
    details = capsys.readouterr().err
    assert "Build prices with cost using item.code for item in stock" in details
    assert "in the order of names before calling prepare" in details
    assert "when confirmed is truthy" in details
    tests = tmp_path / "receipts.py"
    tests.write_text("""from types import SimpleNamespace as Item
import unittest
from basket import assemble

stock = [Item(code=1, title='flour', price=4, count=2), Item(code=2, title='rye', price=5, count=5)]

class Receipts(unittest.TestCase):
    def test_duplicate(self):
        self.assertEqual(assemble(stock, [2, 1, 2], True),
                         ('sale', [{'rows': {2: 'rye', 1: 'flour'}}, [25, 8, 25]]))

    def test_no_lines(self):
        self.assertEqual(assemble([], [], True), ('sale', [{'rows': {}}, []]))

    def test_quote(self):
        self.assertEqual(assemble(stock, [1], False), ('quote', {'keys': [1]}))

    def test_unknown(self):
        with self.assertRaises(KeyError):
            assemble(stock, [4], True)
""")
    with suite_checks(files, [tests]) as checks:
        before = checks.measure()
        after = checks.measure(answer["revisions"][0])
    assert len(before["failed"]) == 3 and len(before["passed"]) == 1
    assert not after["failed"] and len(after["passed"]) == 4
