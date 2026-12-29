"""Assertion-guided repair must link staged examples to the measured implementation."""
import json
import shutil
import subprocess

import pytest

from domains import repository_coding as coding
from domains.repository_checks import corpus_id, suite_checks
from domains.repository_pytest import pytest_checks
from scripts.ocelot_code import explain, main


pytestmark = pytest.mark.skipif(not coding._ENGINE.is_file() or not shutil.which("bwrap"),
                                reason="requires the native editor and bubblewrap")
PATH = "src/rack/items.py"
EXPORT = "src/rack/__init__.py"
TEST = "test_rack.py"
SOURCE = """class Bin(dict):
    def __getitem__(self, field):
        if field not in self:
            self[field] = Bin()
        return super().__getitem__(field)

    def __getattr__(self, key):
        return self[key]

    def __setattr__(self, key, item):
        self[key] = item
"""
TESTS = """import unittest
from rack import Bin


class Examples(unittest.TestCase):
    def test_missing(self):
        box = Bin()
        box.a.b += 31
        self.assertEqual(box.a.b, 31)

    def test_nonempty(self):
        box = Bin()
        box.k.count = 0
        with self.assertRaises(TypeError):
            box.k += 4

    def test_ordinary(self):
        box = Bin()
        box.x = 7
        box.x += 6
        self.assertEqual(box.x, 13)
"""
FILES = {PATH: SOURCE, EXPORT: "from .items import Bin\n"}
ADD = "Define __add__"


def repair(tmp_path, suite=TESTS, *, files=FILES, ticket=ADD, pytest=False, **options):
    check = tmp_path / TEST
    check.write_text(suite)
    observe = pytest_checks if pytest else suite_checks
    with observe(files, [check], python_root="src", **{"assertions": True, **options}) as checks:
        return coding.repair(ticket, files, checks=checks, budget=3)


def proposal(result):
    assert result["status"] == "proposed", result["reason"]
    assert result["public_checks"] == "improved_twice" and result["trials"] == 2
    revision, = result["revisions"]
    assert revision["path"] == PATH
    return revision["updated"]


@pytest.mark.parametrize("operator, symbol, expected, newline", [
    ("add", "+", 13, "\n"),
    ("mul", "*", 42, "\r\n"),
    ("xor", "^", 1, "\n"),
])
def test_empty_path_identity_needs_three_kinds_of_observations(tmp_path, capsys, operator, symbol, expected, newline):
    files = {**FILES, PATH: SOURCE.replace("\n", newline)}
    tests = TESTS.replace("+=", symbol + "=").replace("x, 13", f"x, {expected}")
    result = repair(tmp_path, tests, files=files, ticket=f"Implement __{operator}__.")
    text = proposal(result)
    addition = text.removeprefix(files[PATH])
    assert f"def __{operator}__(self, other):" in addition
    assert "return other" in addition and "return NotImplemented" in addition
    assert addition.count("\n") == addition.count(newline)
    assert all(word not in addition for word in ("31", "13", "box", "assert", "Examples"))
    graph = result["native_graph"]
    evidence = [n["attrs"] for n in graph["nodes"] if n["type"] == "CodeProtocolExample"]
    assert sorted(d["passed"] for d in evidence) == ["false", "true", "true"]
    assert len([e for e in graph["edges"] if e["type"] == "in_check"]) == 3
    assert not any(n["type"] == "CodeRepairPattern" for n in graph["nodes"])
    contract, = (n["attrs"] for n in graph["nodes"] if n["type"] == "CodeProtocolContract")
    assert contract["assertions_sha256"] == corpus_id({TEST: tests})
    explain(graph)
    details = capsys.readouterr().err
    assert "a type error for an occupied subtree" in details
    assert "every listed assertion" in details


@pytest.mark.parametrize("old, new", [
    ("box.a.b, 31", "box.a.b, 32"),
    ("box.a.b, 31", "box.a.c, 31"),
    ("box.a.b, 31", "box.a.b, 30 + 1"),
    ("box.a.b += 31", "box.a.b += external()"),
    ("box.x += 6", "box.x += 5"),
    ("box.k.count = 0", "box.t.count = 0"),
    ("assertRaises(TypeError)", "assertRaises(Exception)"),
    ("test_nonempty", "ignored_nonempty"),
    ("test_ordinary", "ignored_ordinary"),
    ("        self.assertEqual(box.a.b, 31)", ""),
    ("class Examples(unittest.TestCase):", "class Examples(unittest.TestCase):\n    def assertEqual(self,*x): pass"),
    ("from rack import Bin", "from rack import Bin as Shelf\nBin = Shelf"),
])
def test_unsupported_or_contradictory_assertions_do_not_propose(tmp_path, old, new):
    assert TESTS.count(old) == 1
    result = repair(tmp_path, TESTS.replace(old, new))
    assert result["status"] == "needs_clarification" and not result["patch"] and result["trials"] == 0


@pytest.mark.parametrize("change", [
    "    def __add__(self, other): return NotImplemented\n",
    "    def __iadd__(self, other): return NotImplemented\n",
    "    def __bool__(self): return True\n",
    "    def __len__(self): return 1\n",
    "    def __missing__(self, item): return None\n",
    "\nNotImplemented = 3\n",
    "    __add__ = None\n",
])
def test_ambiguous_or_existing_protocol(tmp_path, change):
    result = repair(tmp_path, files={**FILES, PATH: SOURCE + "\n" + change})
    assert result["status"] == "needs_clarification" and result["trials"] == 0


def test_bare_pytest_and_direct_import(tmp_path):
    tests = """import pytest
from rack.items import Bin


def test_absent():
    bag = Bin()
    bag.here += 14
    assert bag.here == 14


def test_branch():
    bag = Bin()
    bag.here.before = 0
    with pytest.raises(TypeError):
        bag.here += 2


def test_given():
    bag = Bin()
    bag.here = 3
    bag.here += 5
    assert bag.here == 8
"""
    assert "def __add__(" in proposal(repair(tmp_path, tests, pytest=True))


def test_reading_sources_is_an_explicit_input_and_pins_the_original_bytes(tmp_path):
    test = tmp_path / TEST
    test.write_text(TESTS)
    with suite_checks(FILES, [test], python_root="src") as previous, \
            suite_checks(FILES, [test], python_root="src", assertions=True) as asserted:
        assert previous.suite_sha256 == asserted.suite_sha256
        assert previous.assertions is None and previous.records is None
        assert asserted.records is None
        test.write_text("")
        assert asserted.assertions == {TEST: TESTS}
        assert "def __add__(" in proposal(coding.repair(ADD, FILES, checks=asserted, budget=2))
        assert "assertions_sha256" not in json.dumps(coding.repair(ADD, FILES, checks=previous, budget=2))
    test.write_text(TESTS)
    for kwargs in [dict(assertions="yes"), dict(records=True, assertions=True), dict(assertions=True, routes=True),
                   dict(assertions=True, conditions=True)]:
        with pytest.raises(ValueError), suite_checks(FILES, [test], python_root="src", **kwargs):
            pytest.fail("invalid observation combination")
    with pytest.raises(ValueError), pytest_checks(FILES, [test], python_root="src", assertions=True, failures_first=True):
        pytest.fail("reordering is a different trial")


def test_assertion_mode_does_not_displace_ordinary_repair(tmp_path):
    sample = """import unittest
from rack.items import valid


class Values(unittest.TestCase):
    def test_edge(self):
        self.assertTrue(valid(2))

    def test_kept(self):
        self.assertFalse(valid(3))
"""
    options = dict(files={PATH: "def valid(n):\n    return n < 2\n", EXPORT: ""}, ticket="Include the upper bound.")
    left = repair(tmp_path, sample, **options, assertions=False)
    right = repair(tmp_path, sample, **options)
    assert left["status"] == "proposed" and right["patch"] == left["patch"]
    assert "CodeProtocolContract" not in json.dumps(right)


def test_verify_after_restart_uses_separate_checks_and_keeps_working_files(tmp_path, capsys):
    root = tmp_path / "sample"
    for name, text in FILES.items():
        path = root / name
        path.parent.mkdir(exist_ok=True, parents=True)
        path.write_text(text)
    for cmd in (["init", "-q"], ["add", "src"], ["-c", "user.name=Test", "-c", "user.email=test@example.invalid",
                                                "-c", "commit.gpgsign=false", "commit", "-qm", "parent"]):
        subprocess.run(["git", "-C", root, *cmd], check=True)
    extra = tmp_path / "test_extra.py"
    extra.write_text(TESTS + """
    def test_later(self):
        item = Bin()
        item.changes += -9
        item.changes += 33
        self.assertEqual(item.changes, 24)
""")
    trusted = tmp_path / TEST
    trusted.write_text(TESTS)
    request, checked, result = [tmp_path / x for x in ["request", "verified", "result.json"]]
    args = ["--root", str(root), "--python-root", "src", "--file", PATH, "--file", EXPORT]
    (root / PATH).write_text("changed locally")
    assert main([*args, "--ticket", ADD, "--repair", "--repair-suite", str(trusted), "--repair-assertions",
                 "--json", "--explain", "--save-session", str(request)]) == 0
    captured = capsys.readouterr()
    assert "empty mapping as a left identity" in captured.err
    result.write_text(captured.out)
    answer = json.loads(captured.out)
    proposal(answer)
    assert main([*args, "--load-session", str(request), "--record-checks", str(answer["request_id"]),
                 "--proposal-json", str(result), "--verify-suite", str(extra), "--save-session", str(checked)]) == 0
    verified = json.loads(capsys.readouterr().out)
    assert len(verified["fixed"]) == 2 and verified["preserved"] == 2
    assert (root / PATH).read_text() == "changed locally"


COPIES = """import copy
import unittest
from rack.items import Bin


class Runs(unittest.TestCase):
    def test_share(self):
        a = Bin()
        a.data = [7]
        duplicate = a.copy()
        duplicate.data.append(2)
        self.assertEqual(a.data, [7, 2])

    def test_detach(self):
        a = Bin()
        a.data = [7]
        duplicate = copy.deepcopy(a)
        duplicate.data.append(2)
        self.assertEqual(a.data, [7])
"""
STORE = SOURCE + """
    def copy(self):
        return Bin(self)
"""


def test_copy_retains_aliases_cycles_subtypes_and_instance_state(tmp_path):
    files = {**FILES, PATH: STORE}
    answer = repair(tmp_path, COPIES, files=files, ticket="Fix deep copy")
    updated = proposal(answer)
    assert updated.startswith(STORE)
    checks = tmp_path / "test_cycle.py"
    checks.write_text(COPIES + """
    def test_cycle(self):
        class Truck(Bin):
            pass
        a = Truck()
        a.left = a.right = []
        a.loop = a
        object.__setattr__(a, '_extra', a.left)
        result = copy.deepcopy(a)
        self.assertIs(type(result), Truck)
        self.assertIs(result.loop, result)
        self.assertIs(result.left, result.right)
        self.assertIsNot(result.left, a.left)
        self.assertIs(result.left, vars(result)['_extra'])
        self.assertEqual(set(a), {'left', 'right', 'loop'})
        self.assertEqual(set(a), set(result))
""")
    with suite_checks({**files, PATH: updated}, [checks], python_root="src") as run:
        observed = run.measure()
        assert len(observed["passed"]) == 3 and observed["failed"] == []


@pytest.mark.parametrize("changed", [
    COPIES.replace("test_share", "ignored"),
    COPIES.replace("a.data, [7]", "a.data, [8]"),
    COPIES.replace("a.data, [7]", "duplicate.data, [7]"),
    COPIES.replace("a.data, [7, 2]", "a.data, [7]"),
    COPIES.replace("duplicate = a.copy()", "duplicate = Bin(a)"),
    COPIES.replace("duplicate = copy.deepcopy(a)", "duplicate = copy.deepcopy(Bin())"),
    COPIES.replace("duplicate.data.append", "a.data.append", 1),
    COPIES.replace("duplicate = copy", "a = Bin()\n        duplicate = copy"),
    COPIES.replace("import copy", "import copy as c\ncopy = c"),
])
def test_copy_evidence_must_relate_the_same_change_to_the_original(tmp_path, changed):
    answer = repair(tmp_path, changed, files={**FILES, PATH: STORE}, ticket="Fix deepcopy")
    assert answer["status"] == "needs_clarification" and answer["trials"] == 0


@pytest.mark.parametrize("extra", [
    "    __slots__ = ()\n",
    "    def __getstate__(self): return {}\n",
    "    def __deepcopy__(self, memo): return None\n",
    "    def items(self): return []\n",
    "    def __len__(self): return 1\n",
    "\nvars = len\n",
    "\nid = 4\n",
])
def test_copy_requires_plain_mapping_layout_and_unshadowed_builtins(tmp_path, extra):
    answer = repair(tmp_path, COPIES, files={**FILES, PATH: STORE + "\n" + extra}, ticket="Fix deepcopy")
    assert answer["status"] == "needs_clarification" and answer["trials"] == 0


CONSTRUCTOR = """class Bin(dict):
    def __init__(self, *values, **options):
        if values and isinstance(values[0], dict):
            for label, item in values[0].items():
                self[label] = item

    def __setitem__(self, label, item):
        super().__setitem__(label, int(item))
"""
INPUTS = """import unittest
from rack import Bin


class Options(unittest.TestCase):
    def test_input(self):
        sample = Bin({"one": "1"})
        self.assertEqual(sample, {"one": 1})

    def test_refused(self):
        with self.assertRaises(TypeError):
            Bin(14)
        with self.assertRaises(IndexError):
            Bin((3,))
"""
FILL = "Support positional and keyword arguments in __init__"
ORDER = "Skip falsy inputs. Merge dictionaries or indexed pairs in order. Apply keywords {}."


def test_reopen_policy_and_verify_both_orders_on_an_unseen_conflict(tmp_path):
    from contextlib import closing
    from substrate.world_adapter import WorldAdapter

    files = {**FILES, PATH: CONSTRUCTOR}
    trusted = tmp_path / TEST
    saved = tmp_path / "saved"
    trusted.write_text(INPUTS)
    with closing(WorldAdapter(seeds=())) as world:
        with suite_checks(files, [trusted], python_root="src", assertions=True) as observer:
            initial = world.repair_code_change(FILL, files, checks=observer)
        assert initial["status"] == "needs_clarification" and initial["trials"] == 0 and not initial["patch"]
        question, = [n["attrs"] for n in initial["native_graph"]["nodes"] if n["type"] == "CodeConstructorQuestion"]
        world.save(saved)

    with closing(WorldAdapter.load(saved)) as world:
        request = initial["request_id"]
        for content, root, enabled, observer in [
            (INPUTS + "\n", "src", True, suite_checks),
            (INPUTS, "src", False, suite_checks),
            (INPUTS, ".", True, suite_checks),
            (INPUTS, "src", True, pytest_checks),
        ]:
            trusted.write_text(content)
            with observer(files, [trusted], python_root=root, assertions=enabled) as checks:
                with pytest.raises(ValueError, match="assertion files"):
                    world.clarify_code_repair(request, files, checks=checks, detail=ORDER.format("last"))
                assert checks.names is None
        for choice in ("first", "last"):
            detail = ORDER.format(choice)
            assert question[choice] == detail and detail in initial["reason"]
            with suite_checks(files, [trusted], python_root="src", assertions=True) as observer:
                final = world.clarify_code_repair(request, files, checks=observer, detail=detail)
            after = proposal(final)
            assert final["clarifies"] == request
            extra = tmp_path / "test_different.py"
            expected = 4 if choice == "last" else 3
            extra.write_text(INPUTS + f"""
    def test_precedence(self):
        item = Bin([], ('tag', '1'), {{'tag': '2'}}, ('tag', '3'), tag='4')
        self.assertEqual(item, {{'tag': {expected}}})
""")
            with suite_checks({**files, PATH: after}, [extra], python_root="src") as checks:
                assert len(checks.measure()["passed"]) == 3


@pytest.mark.parametrize("detail", ["yes", "do not " + ORDER.format("first"), ORDER.format("usually"),
                                    ORDER.format("last") + "\n" + ORDER.format("first")])
def test_do_not_guess_precedence(tmp_path, detail):
    result = repair(tmp_path, INPUTS, ticket=FILL + "\n" + detail, files={**FILES, PATH: CONSTRUCTOR})
    assert result["status"] == "needs_clarification" and not result["patch"] and result["trials"] == 0


@pytest.mark.parametrize("tests, source", [
    (INPUTS.replace("Bin(14)", "Bin(0)"), CONSTRUCTOR),
    (INPUTS.replace("Bin((3,))", "Bin((3,4))"), CONSTRUCTOR),
    (INPUTS.replace("Bin((3,))", "other((3,))"), CONSTRUCTOR),
    (INPUTS.replace("IndexError", "ValueError"), CONSTRUCTOR),
    (INPUTS.replace("            Bin(14)", "            print(14)\n            Bin(14)"), CONSTRUCTOR),
    (INPUTS, CONSTRUCTOR.replace("if values and", "if False and")),
    (INPUTS, CONSTRUCTOR.replace("values[0].items()", "values[-1].items()")),
    (INPUTS, CONSTRUCTOR.replace(" = item\n", " = int(item)\n")),
    (INPUTS, CONSTRUCTOR.replace("label", "_entry")),
])
def test_indexed_pairs_need_both_errors_and_existing_mapping_write(tmp_path, tests, source):
    result = repair(tmp_path, tests, ticket=FILL + "\n" + ORDER.format("last"), files={**FILES, PATH: source})
    assert result["status"] == "needs_clarification" and result["trials"] == 0 and not result["patch"]


TUPLE = """class _Parcel(tuple):
    __stored = None

    def __hash__(self):
        result = self.__stored
        if result is None:
            self.__stored = result = tuple.__hash__(self)
        return result


"""
SEPARATOR = "_breakpoint = (object(),)\n\n\n"
MAKER = """def parcel(*items, **labels):
    if labels:
        return _Parcel(items + sum(sorted(labels.items()), _breakpoint))
    else:
        return _Parcel(items)
"""
PARCELS = TUPLE + SEPARATOR + MAKER
PICKLES = """import unittest
import pickle
from rack.items import parcel


class RoundTrips(unittest.TestCase):
    def test_working(self):
        self.assertEqual(hash(parcel(2, weight=6)), hash(parcel(2, weight=6)))

    def test_cache(self):
        for box in (parcel(5), parcel(4, weight=7)):
            self.assertEqual(len(vars(box)), 0)
            total = hash(box)
            self.assertEqual(len(vars(box)), 1)
            restored = pickle.loads(pickle.dumps(box))
            self.assertEqual(len(vars(restored)), 0)
            self.assertEqual(box, restored)
            self.assertEqual(hash(restored), total)
"""
PICKLE_GOAL = "Support pickle round trips of tuple keys"


def parcels(tmp_path, source=PARCELS, examples=PICKLES, ticket=PICKLE_GOAL):
    return repair(tmp_path, examples, ticket=ticket, files={EXPORT: "", PATH: source})


def test_tuple_state_and_keyword_separator_are_both_necessary(tmp_path):
    result = parcels(tmp_path)
    updated = proposal(result)
    assert "pop('_Parcel__stored', None)" in updated
    assert SEPARATOR not in updated and updated.endswith(MAKER)
    assert [n["attrs"]["owner"] for n in result["native_graph"]["nodes"]
            if n["type"] == "CodeProtocolContract"] == ["_Parcel"]
    separate = tmp_path / "test_state.py"
    separate.write_text(PICKLES + """
    def test_other_state(self):
        from rack.items import _Parcel
        self.assertNotEqual(parcel(1, _Parcel, 'x', 2), parcel(1, x=2))
        for protocol in range(pickle.HIGHEST_PROTOCOL + 1):
            key = parcel(1, x=2)
            key.note = ['keep']
            self.assertEqual(vars(pickle.loads(pickle.dumps(key, protocol))), {'note': ['keep']})
            mapping = {key: 'hit'}
            new = pickle.loads(pickle.dumps(key, protocol))
            self.assertEqual(vars(new), {'note': ['keep']})
            self.assertIsNot(new.note, key.note)
            self.assertEqual(mapping[new], 'hit')
            self.assertEqual(len(vars(key)), 2)
""")
    before, marker = updated.split("class _breakpoint_separator:")
    variants = [
        (updated, []),
        (before + SEPARATOR + MAKER, ["test_cache", "test_other_state"]),
        (TUPLE + "class _breakpoint_separator:" + marker, ["test_cache", "test_other_state"]),
    ]
    for variant, failures in variants:
        with suite_checks({PATH: variant, EXPORT: ""}, [separate], python_root="src") as checks:
            observed = checks.measure()
            assert sorted(name.split(".")[-1] for name in observed["failed"]) == failures
            assert len(observed["passed"]) == 3 - len(failures)


def test_tuple_without_separator_uses_only_derived_cache(tmp_path):
    source = (TUPLE.replace("__stored", "_memo") + "def parcel(*fields):\n    return _Parcel(fields)\n")
    suite = PICKLES.replace(", weight=6", "").replace(", weight=7", "")
    suite = suite.replace("from rack.items import parcel", "import rack.items")
    suite = suite.replace("(self):", "(self, parcel=rack.items.parcel):")
    updated = proposal(parcels(tmp_path, source.replace("\n", "\r\n"), suite, "Repair pickling"))
    assert "state.pop('_memo', None)" in updated and "separator" not in updated
    assert updated.count("\r\n") == updated.count("\n")


@pytest.mark.parametrize("source", [
    PARCELS.replace("(object(),)", "(None,)"),
    PARCELS.replace("_breakpoint", "public_separator"),
    PARCELS + "\nuses = _breakpoint\n",
    PARCELS + "\n_breakpoint_separator = 1\n",
    PARCELS.replace("class _Parcel(tuple)", "class _Parcel(tuple, object)"),
    PARCELS.replace("    __stored", "    def __getstate__(self):\n        return vars(self)\n    __stored", 1),
    PARCELS.replace("    __stored", "    def __setstate__(self, data):\n        vars(self).update(data)\n    __stored", 1),
    PARCELS.replace("tuple.__hash__(self)", "tuple.__hash__(self) + 1"),
    PARCELS + "\nvars = print\n",
])
def test_reject_ambiguous_or_unowned_state(tmp_path, source):
    result = parcels(tmp_path, source)
    assert result["status"] == "needs_clarification" and result["trials"] == 0


@pytest.mark.parametrize("examples", [
    PICKLES.replace("test_working", "unused"),
    PICKLES.replace("weight=6", "weight=5", 1),
    PICKLES.replace("len(vars(restored)), 0", "len(vars(restored)), 2"),
    PICKLES.replace("pickle.dumps(box)", "pickle.dumps(parcel(2))"),
    PICKLES.replace("box, restored", "box, box"),
    PICKLES.replace("hash(restored)", "hash(box)"),
    PICKLES.replace(", parcel(4, weight=7)", ""),
    PICKLES.replace("import pickle", "import pickle as p\npickle = p"),
    PICKLES.replace("from rack.items import parcel", "from rack.items import parcel as p\nparcel = p"),
])
def test_reject_unrelated_serialization_expectations(tmp_path, examples):
    result = parcels(tmp_path, examples=examples)
    assert result["status"] == "needs_clarification" and result["trials"] == 0


@pytest.mark.parametrize("which, trials", [("a.copy()", 0), ("copy.deepcopy(a)", 1)])
def test_observation_does_not_credit_a_skipped_check(tmp_path, which, trials):
    test = COPIES.replace(f"duplicate = {which}", f"duplicate = {which}\n        if a:\n            return")
    result = repair(tmp_path, test, files={**FILES, PATH: STORE}, ticket="Fix deep copy")
    assert result["status"] == "needs_clarification" and not result["patch"]
    assert result["trials"] == trials
    if trials:
        assert "must reach test_rack.py line" in result["reason"]


@pytest.mark.parametrize("drop", ["test", "production", "unsorted", "extra", "unknown", "zero", "range", "unasked"])
def test_line_evidence_belongs_to_the_traced_candidate(tmp_path, drop):
    check = tmp_path / TEST
    check.write_text(TESTS)
    with suite_checks(FILES, [check], python_root="src", assertions=True) as checks:
        guest = checks.observe

        def invalid(probe, revision):
            data = guest(probe, revision)
            if probe["phase"] == "candidate":
                assert probe["trace_revision"] is True
                tests = data["assertion_traces"]
                trace, = [t for t in tests if t["check"].endswith(".test_missing")]
                if drop == "test":
                    tests.remove(trace)
                elif drop == "production":
                    data["traces"] = [t for t in data["traces"] if t["path"] != PATH]
                elif drop == "unsorted":
                    trace["lines"].reverse()
                elif drop == "extra":
                    tests.append(dict(trace))
                elif drop == "unknown":
                    trace["path"] = PATH
                elif drop == "zero":
                    trace["lines"] = [0]
                elif drop == "range":
                    trace["lines"] = [len(TESTS.splitlines()) + 1]
            elif drop == "unasked" and probe["phase"] == "confirmation":
                assert "trace_revision" not in probe
                data["assertion_traces"] = [{"check": "a", "path": TEST, "lines": [2]}]
            return data

        checks.observe = invalid
        result = coding.repair(ADD, FILES, checks=checks, budget=2)
    assert result["status"] == "needs_clarification" and not result["patch"]
    assert result["trials"] == (2 if drop == "unasked" else 1)


def test_execution_links_the_measured_overlay_to_each_assertion(tmp_path):
    from evaluation.repository_coding.behaviour.submit import confirmed_assertions

    result = repair(tmp_path)
    text = proposal(result)
    graph = result["native_graph"]
    nodes = {n["id"]: n for n in graph["nodes"]}

    def targets(node, relation):
        return [e["tgt"] for e in graph["edges"] if e["src"] == node and e["type"] == relation]

    obs, = [i for i, n in nodes.items() if n["type"] == "CodeRepairObservation" and n["attrs"]["phase"] == "candidate"]
    assert nodes[obs]["attrs"]["sha256"] == result["revisions"][0]["after"]
    entry, = targets(obs, "executes_method")
    assert text.splitlines()[int(nodes[entry]["attrs"]["line"]) - 1].strip() == "if not self:"
    contract, = targets(entry, "implements_protocol")
    checks = targets(obs, "reaches_assertion")
    assert len(checks) == 3 and set(checks) == set(targets(contract, "supported_by_assertion"))
    suite = nodes[obs]["attrs"]["suite_sha256"]
    digest = corpus_id({TEST: TESTS})
    confirmed_assertions(result, suite, digest)
    for wrong, altered in [(suite, "changed"), ("changed", digest)]:
        with pytest.raises(RuntimeError):
            confirmed_assertions(result, wrong, altered)
    for name in ("reaches_assertion", "implements_protocol", "in_check", "public_observation"):
        edges = graph["edges"].copy()
        edges.remove(next(e for e in edges if e["type"] == name))
        with pytest.raises(RuntimeError):
            confirmed_assertions(dict(result, native_graph=dict(graph, edges=edges)), suite, digest)
