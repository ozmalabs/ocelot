"""Run the two-file plan against a different binary writer and API."""
from contextlib import closing
from pathlib import Path
import shutil

import pytest

from domains import repository_coding as coding
from domains.repository_checks import verify_proposal
from scripts.ocelot_code import explain

FIXTURES = Path(__file__).resolve().parents[1] / "runners/coding/tests/fixtures/ledger"
TASK = ('Cap Ledger.data with ceiling during Store.batch using '
        '`{"bits":32,"invalid":"bad size","unavailable":"detached","exceeded":"too long"}`')
SUITE = '''
from demo.api import Store
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase


class LedgerTest(TestCase):
    def setUp(self):
        self.path = Path(self.enterContext(TemporaryDirectory())) / "pages"
        self.path.touch()
        self.store = Store(self.path)
        self.addCleanup(self.store.sink.data.close)

    def test_ordinary(self):
        with self.store.batch("reason") as writer:
            self.assertEqual(writer.patch(b"x", 12), 1)
        self.assertEqual(self.path.stat().st_size, 13)

    def test_direct(self):
        with self.store.batch(ceiling=3) as writer:
            self.assertEqual(writer.put(b"abc"), 3)
            with self.assertRaisesRegex(ValueError, "too long"):
                writer.put(b"d")
            writer.data.flush()
        self.assertEqual(self.path.read_bytes(), b"abc")

    def test_positioned(self):
        with self.store.batch(ceiling=5) as writer:
            self.assertEqual(writer.patch(b"", 100), 0)
            self.assertEqual(writer.patch(b"yz", 3), 2)
            with self.assertRaisesRegex(ValueError, "too long"):
                writer.patch(memoryview(b"1234").cast("I"), 2)
        self.assertEqual(self.path.read_bytes(), bytes(3)+b"yz")

    def test_entry_and_retry(self):
        self.path.write_bytes(b"suffix")
        with self.assertRaisesRegex(ValueError, "too long"), self.store.batch(ceiling=5):
            self.fail()
        self.assertEqual(self.path.read_bytes(), b"suffix")
        self.assertIsNone(self.store.sink._ceiling)
        with self.assertRaisesRegex(RuntimeError, "abort"), self.store.batch(ceiling=6):
            raise RuntimeError("abort")
        self.assertIsNone(self.store.sink._ceiling)
        with self.store.batch() as writer:
            writer.patch(b"anything", 1)
        self.assertEqual(self.path.stat().st_size, 9)

    def test_constraints(self):
        for invalid in (True, -1, 0.0, 2**32):
            with self.assertRaisesRegex(ValueError, "bad size"), self.store.batch(ceiling=invalid):
                self.fail()
        self.store.sink = None
        with self.assertRaisesRegex(ValueError, "detached"), self.store.batch(ceiling=0):
            self.fail()
'''


@pytest.mark.skipif(not coding._ENGINE.is_file() or not shutil.which("bwrap"), reason="build editor and install bwrap")
def test_limit_on_a_second_writer(tmp_path, capsys):
    from substrate.world_adapter import WorldAdapter

    sources = {"lib/demo/" + f.name: f.read_text() for f in FIXTURES.glob("*.py")}
    sources["lib/demo/__init__.py"] = ""
    sources["client.py"] = "from demo.api import Store\n"
    suite = tmp_path / "test_ledger.py"
    suite.write_text(SUITE)
    saved = tmp_path / "session"
    with closing(WorldAdapter(seeds=())) as agent:
        first = agent.discover_code_change("Bound the size of a ledger", sources)
        assert first["status"] == "needs_clarification"
        reply = agent.clarify_code_change(first["request_id"], sources, instructions=TASK)
        assert reply["status"] == "proposed", reply["reason"]
        assert {r["path"] for r in reply["revisions"]} == {"lib/demo/api.py", "lib/demo/ledger.py"}
        agent.save(saved)
    with closing(WorldAdapter.load(saved)) as restored:
        scope = {r["path"]: sources[r["path"]] for r in reply["revisions"]}
        replay = restored.replay_code_change(reply["request_id"], scope)
        assert replay["patch"] == reply["patch"]
        result = verify_proposal(restored, reply["request_id"], reply, sources, python_root="lib", suite_files=[suite])
        assert result["status"] == "improved"
        assert len(result["observations"]["parent"]["passed"]) == 1
        assert len(result["observations"]["candidate"]["passed"]) == 5
    explain(reply["native_graph"])
    trace = capsys.readouterr().err
    assert "Forward ceiling on enter and clear it on leave." in trace
    assert "self.data.tell()" in trace and "positioned write" in trace
    assert "truncate" in trace and "reset" in trace
