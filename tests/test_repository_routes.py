"""Route an existing option through a smaller package with unrelated names."""
from contextlib import closing
import shutil

import pytest

from domains import repository_coding as coding
from domains.repository_checks import verify_proposal
from scripts.ocelot_code import explain


pytestmark = pytest.mark.skipif(not coding._ENGINE.is_file() or not shutil.which("bwrap"),
                                reason="requires native editor and bubblewrap")

VIA = "Route ceiling from Store.batch via store to record replace_all maybe"
COPY = ('Route ceiling from Store.batch through save to Ledger.data using '
        '`{"exclude":["direct","direct copy disabled"],"require":"a block size is required"}`')

API = """from contextlib import contextmanager
from .ledger import Ledger

class Store:
    def __init__(self, path):
        self.sink = Ledger(path)

    @contextmanager
    def batch(self, *, ceiling=None):
        if ceiling is not None:
            if type(ceiling) is not int or not 0 <= ceiling < 2**32:
                raise ValueError('bad size')
            if self.sink is None:
                raise ValueError('detached')
        if self.sink:
            self.sink.enter(ceiling)
        try:
            yield self.sink
        finally:
            if self.sink:
                self.sink.leave()

    def save(self, path, *, block=None, direct=False):
        if direct:
            return 'direct'
        if block is not None or self.sink:
            from .ledger import write_copy

            return write_copy(self, path, block if block is not None else 4)
        return 'other'
"""
WRITER = """from contextlib import closing

class Ledger:
    def __init__(self, path, *, start=None):
        self._ceiling = None
        self.data = open(path, 'r+b')
        try:
            if start is not None:
                self.size = start
                self.limit_field = False
                self.data.truncate(self.size)
            else:
                self.size = 0
        except BaseException:
            self.close()
            raise

    def _bound(self, n):
        if self._ceiling is not None and n > self._ceiling:
            raise ValueError('too long')

    def enter(self, ceiling=None):
        self._ceiling = ceiling

    def leave(self):
        self._ceiling = None

    def put(self, text):
        self._bound(self.data.tell() + len(text))
        return self.data.write(text)

    def close(self):
        self.data.close()


def write_copy(book, target, size):
    target.touch()
    with closing(Ledger(target, start=size)) as dest:
        dest.data.seek(dest.size)
        dest.put(b'ab')
"""
WRAPPERS = '''from .api import Store


def record(store, text, *, copies=1):
    """Keep this docstring."""
    return _write(store, text, copies)


def replace_all(store, text):
    return _write(store, text, 1)


def _write(store, text, count):
    if not text:
        return None
    with store.batch() as active:
        return active.put(text * count)
'''
CONDITIONAL = '''from .api import Store


def maybe(store, callback, *, enabled=True):
    def announce():
        callback()
    announce()
    if not enabled:
        return False
    with store.batch() as current:
        current.put(b'1')
    return True
'''
FILES = {"demo/__init__.py": "", "demo/api.py": API, "demo/ledger.py": WRITER,
         "demo/record.py": WRAPPERS, "demo/extra.py": CONDITIONAL, "readme.py": "# A client\n"}

COMMON = '''from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

from demo.api import Store
from demo.extra import maybe
from demo.record import record, replace_all


class Client(TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(TemporaryDirectory()))
        first = self.root / "first"
        first.touch()
        self.store = Store(first)
        self.addCleanup(self.store.sink.close)

    def test_old(self):
        self.assertEqual(record.__doc__, "Keep this docstring.")
        self.assertEqual(record(self.store, b"abc"), 3)
        self.assertEqual(replace_all(self.store, b"x"), 1)
        self.assertTrue(maybe(self.store, lambda: None))
        self.assertEqual(self.store.save(None, direct=True), "direct")
'''
INPUT = '''
    def test_extra(self):
        with self.assertRaisesRegex(ValueError, "too long"):
            record(self.store, b"abc", copies=2, ceiling=5)
        self.assertEqual(record(self.store, b"abc", copies=2, ceiling=6), 6)
        with self.assertRaisesRegex(ValueError, "too long"):
            replace_all(self.store, b"abc", ceiling=8)
        self.assertIsNone(self.store.sink._ceiling)

    def test_shortcut(self):
        self.assertFalse(maybe(self.store, lambda: None, enabled=False, ceiling=0))
        for limit in (False, -1, 2**32):
            with self.assertRaisesRegex(ValueError, "bad size"):
                maybe(self.store, self.fail, enabled=False, ceiling=limit)
            with self.assertRaisesRegex(ValueError, "bad size"):
                replace_all(self.store, b"", ceiling=limit)
'''
OUTPUT = '''
    def test_initial_and_later_growth(self):
        for limit, expected in [(0, 0), (4, 4), (5, 4), (6, 6)]:
            path = self.root / str(limit)
            if limit < 6:
                with self.assertRaisesRegex(ValueError, "too long"):
                    self.store.save(path, ceiling=limit)
            else:
                self.store.save(path, ceiling=limit)
            self.assertEqual(path.stat().st_size, expected)

    def test_different_rules(self):
        path = self.root / "new"
        with self.assertRaisesRegex(ValueError, "direct copy disabled"):
            self.store.save(path, ceiling=12, direct=True)
        self.store.sink = None
        with self.assertRaisesRegex(ValueError, "a block size is required"):
            self.store.save(path, ceiling=12)
        for limit in (True, -2, 2**32):
            with self.assertRaisesRegex(ValueError, "bad size"):
                self.store.save(path, ceiling=limit, block=4)
        self.assertFalse(path.exists())
        self.store.save(path, block=6, ceiling=10)
        self.assertEqual(path.stat().st_size, 8)
'''


@pytest.mark.parametrize("instruction,suite,selected", [
    (VIA, INPUT, {"demo/api.py", "demo/record.py", "demo/extra.py"}),
    (COPY, OUTPUT, {"demo/api.py", "demo/ledger.py"}),
])
def test_follow_a_complete_route_after_restart(tmp_path, capsys, instruction, suite, selected):
    from substrate.world_adapter import WorldAdapter

    check = tmp_path / "test_client.py"
    check.write_text(COMMON + suite)
    session = tmp_path / "session"
    with closing(WorldAdapter(seeds=())) as agent:
        proposal = agent.discover_code_change("Apply limits to other callers", FILES, instructions=instruction)
        assert proposal["status"] == "proposed", proposal.get("reason")
        assert {r["path"] for r in proposal["revisions"]} == selected
        agent.save(session)
    req = proposal["request_id"]
    with closing(WorldAdapter.load(session)) as agent:
        result = verify_proposal(agent, req, proposal, FILES, suite_files=[check])
        assert result["status"] == "improved"
        assert len(result["observations"]["parent"]["passed"]) == 1
        assert len(result["observations"]["candidate"]["passed"]) == 3
        replay = agent.replay_code_change(req, {k: FILES[k] for k in selected})
        assert replay["patch"] == proposal["patch"]
        revised = {r["path"]: r["updated"] for r in replay["revisions"]}
        assert agent.replay_code_change(req, revised)["status"] == "already_satisfied"
    graph = proposal["native_graph"]
    uses = [n for n in graph["nodes"] if n["type"] == "CodeOptionUse"]
    checks = [e for e in graph["edges"] if e["type"] == "rechecks_option_use"]
    assert uses and len(uses) == len(checks) * 2
    explain(graph)
    assert "ceiling" in capsys.readouterr().err
    for omit in selected:
        partial = {**FILES, **{p: text for p, text in revised.items() if p != omit}}
        refusal = coding.discover("Incomplete", partial, instructions=instruction)
        assert refusal["status"] == "needs_clarification" and not refusal["patch"]


def refuse(instruction, files):
    answer = coding.discover("Propagate this keyword", files, instructions=instruction)
    assert answer["status"] == "needs_clarification", answer["patch"]
    assert not answer["patch"] and not answer["revisions"]
    assert not any(n["type"] == "CodeProposal" for n in answer["native_graph"]["nodes"])


@pytest.mark.parametrize("instruction", [
    VIA + " record", VIA + " absent", VIA.replace("via store", "via ceiling"),
    VIA.replace("ceiling", "type"), VIA.replace(" via", "\nvia"),
    VIA.replace("record", "_write"), VIA.replace(" via store", " via other"),
    COPY.replace("Ledger.data", "Store.data"), COPY.replace("direct", "other"),
    COPY.replace("a block", "a 'block'"), COPY.replace('"require":', '"extra":"x","require":'),
    COPY.replace(" through save", " through batch"), COPY.replace("Ledger.data", "Ledger.other"),
])
def test_reject_incomplete_or_conflicting_requests(instruction):
    refuse(instruction, FILES)


@pytest.mark.parametrize("instruction,path,old,new", [
    (VIA, "record", "from .api", "from .fake"),
    (VIA, "record", "text, *, copies", "text, /, *, copies"),
    (VIA, "record", "return _write(store, text, 1)", "return _write(alias, text, 1)"),
    (VIA, "record", "return _write(store, text, copies)", "return _write(store, text, f'{act()}')"),
    (VIA, "record", "store.batch()", "store.batch(**kwargs)"),
    (VIA, "record", "store.batch()", "store.batch(ceiling=1)"),
    (VIA, "record", "with store.batch()", "with manage(store.batch())"),
    (VIA, "record", "if not text:", "store = changed\n    if not text:"),
    (VIA, "record", "if not text:", "ceiling = 4\n    if not text:"),
    (VIA, "record", "if not text:", "alias = store.batch\n    if not text:"),
    (VIA, "record", "def _write", "_write = other\n\ndef _write"),
    (VIA, "extra", "    announce()", "    with store.batch():\n        pass\n    announce()"),
    (VIA, "api", "type(ceiling)", "local(ceiling)"),
    (VIA, "api", "2**32", "unknown"),
    (VIA, "api", "if self.sink is None", "if self.other is None"),
    (VIA, "api", "raise ValueError('bad size')", "raise ValueError(message)"),
    (VIA, "api", "self.sink.enter(ceiling)", "self.sink.enter()"),
    (VIA, "api", "self.sink.leave()", "self.other.leave()"),
    (VIA, "api", "class Store:", "type = custom\nclass Store:"),
    (COPY, "api", "from .ledger import write_copy", "from .other import write_copy"),
    (COPY, "api", "if direct:", "before()\n        if direct:"),
    (COPY, "api", "is not None or self.sink", "is not None and self.sink"),
    (COPY, "api", "block if block is not None else 4", "fallback(block)"),
    (COPY, "api", "self.sink = Ledger", "self.sink = Other"),
    (COPY, "ledger", "with closing(", "with wrapper("),
    (COPY, "ledger", "start=size", "start=0"),
    (COPY, "ledger", "self._ceiling = None", "self._ceiling = 5"),
    (COPY, "ledger", "n > self._ceiling", "n >= self._ceiling"),
    (COPY, "ledger", "self.data.truncate", "self.data.write(b'a')\n                self.data.truncate"),
    (COPY, "ledger", "self._bound(self.data.tell() + len(text))", "pass"),
    (COPY, "ledger", "self.close()\n            raise", "self.close()"),
])
def test_require_the_complete_original_path(instruction, path, old, new):
    name = f"demo/{path}.py"
    assert old in FILES[name]
    refuse(instruction, {**FILES, name: FILES[name].replace(old, new)})


def test_single_graph_obligation_for_converging_callers_and_no_cycles():
    source = WRAPPERS.split("    if not text:")[0] + "    return _write(store, text, count)\n"
    refuse(VIA, {**FILES, "demo/record.py": source})
    refuse(VIA, {**FILES, "other.py": "def record(store, text): pass\n"})
    files = {k: v.replace("\n", "\r\n") for k, v in FILES.items()}
    files["demo/incomplete.py"] = "import Store\nrecord(None,\n"
    answer = coding.discover("Try it", files, instructions=VIA)
    assert answer["status"] == "proposed", answer.get("reason")
    graph = answer["native_graph"]
    assert sum(e["type"] == "passes_option" for e in graph["edges"]) == 4
    assert sum(e["type"] == "resolves_option_at" for e in graph["edges"]) == 7
    for row in answer["revisions"]:
        assert "\n" not in row["updated"].replace("\r\n", "")
        if row["path"] == "demo/record.py":
            assert row["updated"].count("store._validate_ceiling(ceiling)") == 1


@pytest.mark.parametrize("instruction,path,old,new", [
    (VIA, "extra", "ceiling=ceiling", "ceiling=None"),
    (VIA, "extra", "store._validate_ceiling(ceiling)", "pass"),
    (VIA, "extra", "ceiling=None", "ceiling=3"),
    (VIA, "record", "ceiling=ceiling", "size=ceiling"),
    (VIA, "api", "self._validate_ceiling(ceiling)", "pass"),
    (COPY, "ledger", "self._bound(self.size)", "pass"),
    (COPY, "ledger", "self._ceiling = ceiling", "self._ceiling = None"),
    (COPY, "ledger", "ceiling=ceiling", "ceiling=3"),
    (COPY, "api", "if direct:", "if not direct:"),
    (COPY, "api", "direct copy disabled", "a different policy"),
])
def test_replay_does_not_accept_diverging_calls(instruction, path, old, new):
    answer = coding.discover("Preview", FILES, instructions=instruction)
    revised = {**FILES, **{r["path"]: r["updated"] for r in answer["revisions"]}}
    target = f"demo/{path}.py"
    assert old in revised[target]
    revised[target] = revised[target].replace(old, new, 1)
    refuse(instruction, revised)


def test_validation_order_follows_a_proven_import_and_stops_before_callbacks():
    api = API + """
def demand(ok, message):
    if not ok:
        raise ValueError(message)
"""
    prefix = """from .api import demand

def _flag(active):
    demand(type(active) is bool, 'flag')

def maybe(store, callback, *, enabled=True):
    demand(store is not None, 'store')
    _flag(enabled)
    demand(callback(), 'callback')
    with store.batch() as writer:
        return writer.put(b'x')
"""
    files = {**FILES, "demo/api.py": api, "demo/extra.py": prefix}
    instruction = "Route ceiling from Store.batch via store to maybe"
    answer = coding.discover("Apply a limit", files, instructions=instruction)
    assert answer["status"] == "proposed", answer.get("reason")
    edges = answer["native_graph"]["edges"]
    assert sum(e["type"] == "uses_validation" for e in edges) == 4
    changes = {r["path"]: r["updated"] for r in answer["revisions"]}
    result = changes["demo/extra.py"]
    check = "    store._validate_ceiling(ceiling)\n"
    assert result.index("_flag(enabled)") < result.index(check) < result.index("demand(callback()")
    later = result.replace(check, "").replace("    with store", check + "    with store")
    refuse(instruction, {**files, **changes, "demo/extra.py": later})

    # A function of the same name may have other effects.
    files["demo/api.py"] = api.replace("if not ok:", "log(ok)\n    if not ok:")
    reply = coding.discover("Apply a limit", files, instructions=instruction)
    assert reply["status"] == "proposed"
    updated = next(r["updated"] for r in reply["revisions"] if r["path"] == "demo/extra.py")
    assert updated.index(check) < updated.index("demand(store")
