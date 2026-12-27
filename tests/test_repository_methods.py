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
