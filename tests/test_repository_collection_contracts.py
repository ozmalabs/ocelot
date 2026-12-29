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


CALLBACK = """def accepted(items, check=bool):
    return sum(map(check, items))


def selected(check, items):
    '''Yield matches on demand.'''
    return (row for row in items if check(row))
"""
OPTIONAL = "Allow check=None in selected"
PREDICATE_TESTS = """import unittest
from toolbox import selected


class Evaluate(unittest.TestCase):
    def test_seen(self):
        self.assertEqual(list(selected(lambda n: n == 0, [1, 0])), [0])

    def test_missing(self):
        self.assertEqual(list(selected(None, [None, 0, 1])), [1])
"""


@pytest.mark.parametrize("newline", ["\n", "\r\n"])
def test_sibling_default_applied_only_to_missing_callback(tmp_path, capsys, newline):
    source = CALLBACK.replace("\n", newline)
    data = attempt(tmp_path, {"toolbox.py": source}, OPTIONAL, PREDICATE_TESTS)
    change = edit(data, "toolbox.py")
    assert change == source.replace("    return (row", f"    if check is None:{newline}"
                                                     f"        check = bool{newline}    return (row")
    explain(data["native_graph"])
    text = capsys.readouterr().err
    assert "Use bool when check is None in selected" in text
    assert "sibling predicate default" in text
    assert not coding.repair(OPTIONAL, {"toolbox.py": source})["patch"]


@pytest.mark.parametrize("old,new", [
    ("check=bool", "check=None"),
    ("check=bool", "other=bool"),
    ("def accepted", "bool = lambda item: item\ndef accepted"),
    ("map(check, items)", "map(str, items)"),
    ("map(check, items)", "sorted(items, key=check)"),
    ("def accepted", "def also(check=int): return 1\n\ndef accepted"),
    ("    return (row", "    print(check)\n    return (row"),
    ("    return (row", "    bool = lambda: True\n    return (row"),
    ("row for row in items if check(row)", "check(row) for row in items"),
    ("row for row in items if check(row)", "check(row, 0) for row in items"),
])
def test_missing_predicate_needs_unambiguous_evidence(tmp_path, old, new):
    changed = CALLBACK.replace(old, new)
    result = attempt(tmp_path, {"toolbox.py": changed}, OPTIONAL, PREDICATE_TESTS)
    assert not result["patch"], result.get("patch")
    assert result["status"] == "needs_clarification"


def test_different_failing_callback_cannot_justify_default(tmp_path):
    source = CALLBACK.replace("    return (row", "    if check is None:\n"
                              "        failure = None\n        failure()\n    return (row")
    result = attempt(tmp_path, {"toolbox.py": source}, OPTIONAL, PREDICATE_TESTS)
    assert not result["patch"]


def test_bare_filter_supplies_truth_behavior_only_when_builtin(tmp_path):
    source = CALLBACK.replace("check=bool", "check=None").replace("sum(map(", "sum(filter(")
    result = attempt(tmp_path, {"toolbox.py": source}, OPTIONAL, PREDICATE_TESTS)
    assert "if check is None:" in edit(result, "toolbox.py")
    assert any(n["attrs"].get("role") == "builtin filter with absent predicate"
               for n in result["native_graph"]["nodes"])
    shadow = "def filter(f, items): return []\n\n" + source
    result = attempt(tmp_path, {"toolbox.py": shadow}, OPTIONAL, PREDICATE_TESTS)
    assert not result["patch"]


SPOOL = """from threading import RLock

class Spool:
    def __init__(self):
        self.seen = []
        self.saved = []
        self._guard = RLock()

    def submit(self, item):
        with self._guard:
            self._submit(item)

    def _submit(self, item):
        self.saved.append(item)

    def extend(self, items):
        with self._guard:
            self._extend(items)

    def _extend(self, items):
        for item in items:
            self._submit(item)
"""
METER = """from .shelf import Spool

class Meter(Spool):
    def submit(self, item):
        with self._guard:
            super().submit(item)
            self.count(item)

    def count(self, item):
        self.seen.append(item)
"""
BULK = """import unittest
from library.corner import Meter

class Submission(unittest.TestCase):
    def test_saved(self):
        spool = Meter()
        spool.extend([1, 2, 3])
        self.assertEqual(spool.saved, [1, 2, 3])

    def test_count(self):
        spool = Meter()
        spool.submit(8)
        spool.extend([3, 5, 5])
        self.assertEqual(spool.seen, [8, 3, 5, 5])
"""
HOOK = "Honor subclass overrides during batch operations."


def unlocked(text):
    return text.replace("        with self._guard:\n            ", "        ").replace(
        "            self.count(", "        self.count(")


@pytest.mark.parametrize("reentrant", [True, False])
@pytest.mark.parametrize("local", [True, False])
def test_single_and_batch_delegates(tmp_path, capsys, reentrant, local):
    parent, child = (SPOOL, METER) if reentrant else (unlocked(SPOOL), unlocked(METER))
    files = {**FILES, SOURCE: parent, CHILD: child}
    if local:
        files[SOURCE] += child[child.index("\n"):]
        files[CHILD] = "from .shelf import Meter\n"
    result = attempt(tmp_path, files, HOOK, BULK)
    assert edit(result, SOURCE) == files[SOURCE].replace("for item in items:\n            self._submit",
                                                       "for item in items:\n            self.submit")
    proof, = [n["attrs"] for n in result["native_graph"]["nodes"] if n["type"] == "CodeBatchHook"]
    assert (proof["child"], proof["hook"], proof["lock"]) == ("Meter", "count", "self._guard" if reentrant else "")
    explain(result["native_graph"])
    assert "Meter calls count" in capsys.readouterr().err


@pytest.mark.parametrize("parent, child, suite, extra", [
    (SPOOL.replace("RLock", "Lock"), unlocked(METER), BULK, {}),
    (SPOOL.replace("class Spool", "def new(): return RLock()\nclass Spool").replace(
        " = RLock()", " = new()"), METER, BULK, {}),
    (SPOOL.replace("class Spool", "from threading import RLock as factory\nRLock = factory\nclass Spool"),
     METER, BULK, {}),
    (SPOOL, METER + "\n    def reset(self): self._guard = None\n", BULK, {}),
    (SPOOL, METER.replace("submit(self, item)", "submit(self, item, *, extra=None)"), BULK, {}),
    (SPOOL.replace("self._submit(item)\n\n    def", "self._submit(int(item))\n\n    def"), METER, BULK, {}),
    (SPOOL, METER.replace("count(item)", "count(str(item))"), BULK, {}),
    (SPOOL, METER.replace("self.seen.append(item)", "self.seen.append(item)\n        if item == 42: self.submit(0)"),
     BULK, {}),
    (SPOOL, METER, BULK.replace("spool.submit(8)", "spool.seen.append(8)"), {}),
    (SPOOL, METER, BULK, {"library/extra.py": METER.replace("Meter", "MeterTwo")}),
    (SPOOL, METER, BULK + "\n    def test_other(self): self.fail('unrelated')\n", {}),
])
def test_no_dispatch_without_evidence(tmp_path, parent, child, suite, extra):
    result = attempt(tmp_path, {**FILES, SOURCE: parent, CHILD: child, **extra}, HOOK, suite)
    assert result["status"] == "needs_clarification" and not result["patch"]
    assert not result["trials"]


SERIAL = "Synchronize creation with table updates"
TABLE = '''from threading import RLock

class Table:
    def __init__(self, create):
        self.create = create
        self.mutex = RLock()
        self._rows = {}

    def view(self):
        with self.mutex:
            return self._rows.copy()

    def ensure(self, name):
        """Keep this docstring."""
        if name not in self._rows:
            # Initialize exactly once.
            self.add(name, self.create(name))

    def add(self, name, value):
        self._rows[name] = value

    def remove(self, name):
        del self._rows[name]
'''
RESERVE = """import unittest
from library.shelf import Table

class Probe:
    def __init__(self):
        self.depth = 0
        self.calls = []
    def __enter__(self):
        self.depth += 1
    def __exit__(self, *args):
        self.depth -= 1
    def make(self, name):
        self.calls.append((self.depth, name))
        return name.upper()

class Atomic(unittest.TestCase):
    def test_views(self):
        rows = Table(str)
        rows.ensure("a")
        snapshot = rows.view()
        rows.remove("a")
        self.assertEqual(snapshot, {"a": "a"})
        self.assertFalse(rows.view())
    def test_creation(self):
        probe = Probe()
        rows = Table(probe.make)
        rows.mutex = probe
        rows.ensure("x")
        rows.ensure("x")
        rows.remove("x")
        self.assertEqual(probe.calls, [(1, "x")])
        self.assertEqual(probe.depth, 0)
"""


def reserve(tmp_path, table, suite=RESERVE):
    return attempt(tmp_path, {"library/__init__.py": "", SOURCE: table}, SERIAL, suite)


@pytest.mark.parametrize("nl", ["\n", "\r\n"])
@pytest.mark.parametrize("lookup", ["contains", "try"])
def test_guard_each_writer_and_preserve_readers(tmp_path, capsys, nl, lookup):
    table = TABLE
    if lookup == "try":
        table = table.replace("if name not in self._rows:", "try:\n            return self._rows[name]\n        except KeyError:")
    result = reserve(tmp_path, table.replace("\n", nl))
    updated = edit(result, SOURCE)
    assert updated.count("with self.mutex:") == 4
    assert f'"""Keep this docstring."""{nl}        with self.mutex:' in updated
    assert f'        with self.mutex:{nl}            del self._rows[name]' in updated
    assert updated.count("\n") == table.count("\n") + 3 and updated.count(nl) == updated.count("\n")
    assert updated.split("    def ensure")[0] == table.split("    def ensure")[0].replace("\n", nl)
    assert f"                # Initialize exactly once.{nl}                self.add(" in updated
    explain(result["native_graph"])
    summary = capsys.readouterr().err
    assert "In Table, use self.mutex for self._rows" in summary
    assert "remove removes an item in every failing check" in summary


@pytest.mark.parametrize("table", [
    TABLE.replace("RLock", "Lock"),
    TABLE.replace("from threading import RLock", "from threading import Lock as RLock"),
    TABLE.replace("with self.mutex:", "with RLock():"),
    TABLE.replace("    def ensure", "    def raw(self): return self._rows\n\n    def ensure"),
    TABLE.replace("    def ensure", "    def reset(self): self._rows.clear()\n\n    def ensure"),
    TABLE.replace("self.create(name)", "name.upper()"),
    TABLE.replace("self.add(name,", "self.add('x',"),
    TABLE.replace("    def add", "    def other(self): self.mutex = None\n\n    def add"),
    TABLE.replace("        self._rows[name] = value", "        alias = self._rows\n        alias[name] = value"),
    TABLE.replace('        if name', '        text = """first\nsecond"""\n        if name'),
])
def test_guard_refuses_partial_or_unproven_coverage(tmp_path, table):
    result = reserve(tmp_path, table)
    assert result["status"] == "needs_clarification" and not result["patch"] and not result["trials"]


def test_no_unobserved_deletion(tmp_path):
    result = reserve(tmp_path, TABLE, RESERVE.replace('        rows.remove("x")\n', ''))
    assert result["status"] == "needs_clarification" and not result["patch"] and not result["trials"]


BASKET = """import copy

class Basket(dict):
    def __init__(self, rows):
        for label, parts in rows.items():
            self[label] = list(parts)

    def copy(self):
        return type(self)(self)

    def __deepcopy__(self, memo):
        return Basket(copy.deepcopy(dict(self), memo))
"""
SHARE = """import unittest
from library.shelf import Basket

class Shallow(unittest.TestCase):
    def test_copy(self):
        b = Basket({"first": [1, 3]})
        c = b.copy()
        self.assertIsNot(c, b)
        self.assertIsInstance(c, Basket)
        self.assertIs(c["first"], b["first"])
        del c["first"]
        self.assertIn("first", b)
    def test_preserved(self):
        source = {"first": [1, 3]}
        b = Basket(source)
        self.assertIsNot(b["first"], source["first"])
"""
CLONE = "Preserve nested identity in copy"


@pytest.mark.parametrize("alias", ["copy", "replica"])
@pytest.mark.parametrize("creation", ["type(self)", "Basket", "self.__class__"])
def test_shallow_copy_uses_distinct_protocol(tmp_path, capsys, alias, creation):
    before = BASKET.replace("type(self)", creation)
    if alias != "copy":
        before = before.replace("import copy", f"import copy as {alias}").replace("copy.deepcopy", f"{alias}.deepcopy")
    result = attempt(tmp_path, {"library/__init__.py": "", SOURCE: before}, CLONE, SHARE)
    assert edit(result, SOURCE) == before.replace(f"return {creation}(self)", f"return {alias}.copy(self)")
    explain(result["native_graph"])
    assert "rebuilds stored values in every failing check" in capsys.readouterr().err


@pytest.mark.parametrize("source, extra", [
    (BASKET + "\n    def __copy__(self): return self.copy()\n", {}),
    (BASKET + "\n    __copy__ = copy\n", {}),
    (BASKET.replace("copy.deepcopy", "dict").replace("dict(dict(self), memo)", "dict(self)"), {}),
    (BASKET.replace("import copy", "from collections import abc as copy"), {}),
    (BASKET.replace("import copy", "import copy\ncopy = None"), {}),
    (BASKET.replace("        return type(self)", '        """Return a deep copy."""\n        return type(self)'), {}),
    (BASKET.replace("self[label] = list(parts)", "self[label] = parts[:]"), {}),
    (BASKET, {"copy.py": "def copy(x): return x\n"}),
])
def test_no_library_copy_when_shadowed_or_ambiguous(tmp_path, source, extra):
    result = attempt(tmp_path, {"library/__init__.py": "", SOURCE: source, **extra}, CLONE, SHARE)
    assert result["status"] == "needs_clarification" and not result["patch"] and not result["trials"]


METRIC = "def count(*inputs, **named):\n    return len(inputs), sorted(named)\n"
REPORT = """from .stats import count


def decorate(metric=count, *, late=False):
    def instrument(measure):
        if late:
            def wrap(self, *events, **options):
                result = metric(*events, **options)
                return measure(self, *events, **options), result
        else:
            def wrap(self, *events, **options):
                result = metric(*events, **options)
                return result, measure(self, *events, **options)
        return wrap
    return instrument


def unrelated(metric=count):
    return metric("item")
"""
INSTRUMENT = "Forward self to metric in @decorate."
PROBES = """import unittest
from library.shelf import decorate, unrelated


def report(*values, **metadata):
    return values, metadata


class Runner:
    @decorate(metric=report)
    def first(self, amount, *, offset):
        return amount + offset

    @decorate(metric=report, late=True)
    def last(self, amount):
        return amount * 2

    @decorate()
    def regular(self, amount):
        return 2

    @decorate(late=True)
    def other(self, amount, *, slot):
        return 4


class Check(unittest.TestCase):
    def test_default(self):
        self.assertEqual(Runner().regular("a"), ((1, []), 2))
        self.assertEqual(Runner().other("b", slot=1), (4, (1, ["slot"])))
        self.assertEqual(unrelated(), (1, []))

    def test_first(self):
        r = Runner()
        self.assertEqual(r.first(5, offset=3), (((r, 5), {"offset": 3}), 8))

    def test_last(self):
        r = Runner()
        self.assertEqual(r.last(7), (14, ((r, 7), {})))
"""


def instrument(tmp_path, code=REPORT, ticket=INSTRUMENT, suite=PROBES, metric=METRIC):
    files = {"library/__init__.py": "", SOURCE: code, "library/stats.py": metric}
    return attempt(tmp_path, files, ticket, suite)


@pytest.mark.parametrize("local, newline, late_first", [(True, "\n", True), (False, "\n", False), (False, "\r\n", True)])
def test_wrapper_passes_receiver_only_to_custom_callbacks(tmp_path, capsys, local, newline, late_first):
    code = REPORT.replace("from .stats import count", METRIC) if local else REPORT
    suite = PROBES if late_first else PROBES.split("    def test_last")[0]
    code = code.replace("\n", newline)
    result = instrument(tmp_path, code, suite=suite)
    modified = edit(result, SOURCE)
    assert modified.count("result = metric(self, *events, **options)") == 2
    assert modified.endswith(code[code.index("def unrelated"):])
    assert modified.count(newline) == modified.count("\n") == code.count("\n") + 4
    assert f"def _decorate_metric(self, *events, **options):{newline}    return count(*events, **options)" in modified
    graph = result["native_graph"]
    explain(graph)
    output = capsys.readouterr().err
    assert "Pass self to metric in @decorate" in output
    assert ("library/shelf.py line 1" if local else "library/stats.py line 1") in output
    candidate, = [n["attrs"] for n in graph["nodes"] if n["type"] == "CodeRepairCandidate"]
    assert candidate["operation"] == "forward_method_receiver"
    assert code.splitlines()[int(candidate["line"]) - 1].strip() == "result = metric(*events, **options)"
    assert result["trials"] == 2


@pytest.mark.parametrize("new, old", [
    ("    metric = count\n    def instrument", "    def instrument"),
    ("metric(self, *events, **options)", "metric(*events, **options)"),
    ("metric(**options)", "metric(*events, **options)"),
    ("result = metric\n                result = metric", "result = metric"),
    ("result = other(*events, **options)", "result = metric(*events, **options)"),
    ("measure(*events, **options)", "measure(self, *events, **options)"),
    ("result = metric(*events, **options)\n                measure = metric", "result = metric(*events, **options)"),
    ("events = ()\n                result =", "result ="),
    ("metric=lambda *v, **k: count(*v, **k)", "metric=count"),
    ("def instrument(metric)", "def instrument(measure)"),
    ("if not late:\n            pass\n        if late:", "if late:"),
    ("_decorate_metric = None\ndef decorate", "def decorate"),
    ("from .stats import *", "from .stats import count"),
    ("count = None\ndef unrelated", "def unrelated"),
    ('return metric("item")\n\n\ndel count', 'return metric("item")'),
    ("    @staticmethod\n    def instrument", "    def instrument"),
])
def test_refuse_partial_or_ambiguous_wrapper(tmp_path, new, old):
    code = REPORT.replace(old, new, 1)
    assert code != REPORT
    result = instrument(tmp_path, code)
    assert result["status"] == "needs_clarification" and not result["patch"]
    assert result["trials"] == 0


@pytest.mark.parametrize("metric", [
    "def count(arg, **named): return arg\n",
    "count = len\n",
    METRIC + METRIC,
    METRIC.replace("def count", "async def count"),
    METRIC + "\nfrom builtins import len as count\n",
])
def test_reject_unresolved_default(tmp_path, metric):
    result = instrument(tmp_path, metric=metric)
    assert result["status"] == "needs_clarification" and not result["patch"] and result["trials"] == 0


def test_all_wrapper_branches_must_be_observed(tmp_path):
    suite = PROBES.split("    def test_last")[0].replace(
        '        self.assertEqual(Runner().other("b", slot=1), (4, (1, ["slot"])))', '')
    result = instrument(tmp_path, suite=suite)
    assert result["status"] == "needs_clarification" and result["trials"] == 0 and not result["patch"]
    assert "exercise every wrapper" in result["reason"]


def test_single_method_wrapper_and_different_parameter_names(tmp_path):
    factory = METRIC + """
def tag(by=count):
    def apply(handle):
        def wrapped(self, *values, **options):
            extra = by(*values, **options)
            return handle(self, *values, **options), extra
        return wrapped
    return apply
"""
    suite = """import unittest
from library.shelf import tag


class Entry:
    @tag()
    def size(self, x, y):
        return x + y

    @tag(by=lambda *args, **kwargs: args[0])
    def origin(self, id):
        return id


class Check(unittest.TestCase):
    def test_default(self):
        self.assertEqual(Entry().size(2, y=3), (5, (1, ["y"])))

    def test_custom(self):
        item = Entry()
        self.assertEqual(item.origin(4), (4, item))
"""
    request = "Pass self to @tag by callback"
    modified = edit(instrument(tmp_path, factory, request, suite), SOURCE)
    assert "def _tag_by(self, *values, **options)" in modified
    assert "extra = by(self, *values, **options)" in modified
    for changed in [factory.replace("values", "count"),
                    factory.replace("extra = by", "handle = lambda: None\n            extra = by")]:
        result = instrument(tmp_path, changed, request, suite)
        assert result["status"] == "needs_clarification" and result["trials"] == 0
