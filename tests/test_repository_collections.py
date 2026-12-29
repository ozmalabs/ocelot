"""Preserve keys, values and behavior across related methods."""
from pathlib import Path
import shutil

import pytest

from domains import repository_coding as coding
from domains.repository_pytest import pytest_checks

pytestmark = pytest.mark.skipif(
    not coding._ENGINE.is_file() or not shutil.which("bwrap") or not Path("/usr/bin/python3").exists(),
    reason="requires native editor, bubblewrap and system Python",
)


def repair(tmp_path, text, suite, request, budget=8):
    filename = tmp_path / "test_store.py"
    filename.write_text(suite)
    with pytest_checks({"support.py": text}, [filename]) as checks:
        return coding.repair(request, {"support.py": text}, checks=checks, budget=budget)


def candidates(result):
    return [n["attrs"]["operation"] for n in result["native_graph"]["nodes"] if n["type"] == "CodeRepairCandidate"]


def checked(result):
    assert result["status"] == "proposed", result.get("reason")
    assert result["public_checks"] == "improved_twice"
    change, = result["revisions"]
    return change["updated"]


WRITE = """from collections import OrderedDict


class Recent:
    def __init__(self):
        self.tabs = OrderedDict()

    def __contains__(self, ref):
        return ref in self.tabs

    def __setitem__(self, identifier, caption):
        self.record(identifier, caption)

    def record(self, code, name):
        if self.tabs.get(code):
            self.tabs.move_to_end(code)
        else:
            self.tabs[code] = name
"""
UPDATE = "Update an existing entry and refresh it."
MOVED = WRITE.replace("if self.tabs.get(code):", "if self.tabs.get(code):\n            self.tabs[code] = name")
CORRECT = MOVED.replace("if self.tabs.get(code):", "if code in self.tabs:")
BASIC = """from support import Recent


def test_existing():
    book = Recent()
    book[3] = {initial}
    book[4] = 'bye'
    book[3] = 'new'
    assert list(book.tabs.items()) == [(4, 'bye'), (3, 'new')]


def test_first():
    book = Recent()
    book[4] = 'bye'
    assert list(book.tabs.items()) == [(4, 'bye')]
"""
EXERCISE = """from itertools import product
from support import Recent


class NoTruth:
    def __bool__(self):
        raise AssertionError('testing a stored value for truth')


def test_all_orders():
    marker = NoTruth()
    for keys in product(('next', 'prev', 'other'), repeat=4):
        for item in (0, None, False, [], {}, marker, 'next'):
            book = Recent()
            expected = []
            for i, key in enumerate(keys):
                name = item if i % 2 == 0 else 'prev'
                book[key] = name
                expected = [(k, v) for k, v in expected if k != key] + [(key, name)]
                assert list(book.tabs.items()) == expected
"""
FALSY = "Correctly handle false values in recorded tabs."


@pytest.mark.parametrize("source,initial,ticket", [(WRITE, "'old'", UPDATE), (MOVED, "False", FALSY)])
@pytest.mark.parametrize("newline", ["\n", "\r\n"])
def test_update_key_and_order_by_consistent_argument_roles(tmp_path, source, initial, ticket, newline):
    result = repair(tmp_path, source.replace("\n", newline), BASIC.format(initial=initial), ticket)
    updated = checked(result)
    assert updated == CORRECT.replace("\n", newline)
    extra = tmp_path / "test_extra.py"
    extra.write_text(EXERCISE)
    with pytest_checks({"support.py": updated}, [extra]) as checks:
        assert checks.measure()["passed"] == ["test_extra.py::test_all_orders"]


@pytest.mark.parametrize("old,new,ticket", [
    ("ref in self.tabs", "ref not in self.tabs", UPDATE),
    ("record(identifier, caption)", "record(caption, identifier)", UPDATE),
    ("self.tabs[code] = name", "self.tabs[name] = code", UPDATE),
    ("OrderedDict()", "OrderedDict([])", UPDATE),
    ("move_to_end(code)", "move_to_end(name)", UPDATE),
    ("code", "code", "Do not update an existing entry"),
    ("code", "code", "Change how new tabs are added"),
])
def test_require_the_same_key_for_membership_write_and_update(tmp_path, old, new, ticket):
    result = repair(tmp_path, WRITE.replace(old, new), BASIC.format(initial="'old'"), ticket, budget=3)
    assert not {"update_existing_entry", "test_stored_key"}.intersection(candidates(result))


READ = CORRECT + """
    def __getitem__(self, item_id):
        result = self.get(item_id)
        if result is None:
            raise KeyError(item_id)
        return result

    def get(self, tab_id, fallback=None):
        title = self.tabs.get(tab_id)
        if title is not None:
            self.tabs.move_to_end(tab_id)
            return title
        return fallback
"""
NULLS = "Fix stored None values treated as missing."
OBSERVE_READ = """from support import Recent


def test_nullable():
    book = Recent()
    book[0] = None
    assert book[0] is None


def test_read():
    book = Recent()
    book[1] = 3
    assert book[1] == 3
"""
EXTRA_READ = """import pytest
from support import Recent


def test_fallback_and_order():
    marker = object()
    for value in (None, False, 0, [1], {}, marker):
        book = Recent()
        book['here'] = value
        book['there'] = marker
        assert book.get('here', marker) is value
        assert list(book.tabs) == ['there', 'here']
        assert book['there'] is marker and book['here'] is value
        assert book.get('missing', marker) is marker
        assert book.get('missing') is None
        with pytest.raises(KeyError) as exc:
            book['missing']
        assert exc.value.args == ('missing',)
        assert list(book.tabs) == ['there', 'here']
"""


@pytest.mark.parametrize("newline", ["\n", "\r\n"])
def test_both_read_paths_preserve_none_and_absence(tmp_path, newline):
    result = repair(tmp_path, READ.replace("\n", newline), OBSERVE_READ, NULLS)
    expected = READ.replace("result is None", "item_id not in self.tabs").replace(
        "title is not None", "tab_id in self.tabs")
    updated = checked(result)
    assert updated == expected.replace("\n", newline)
    points = [n["attrs"] for n in result["native_graph"]["nodes"] if n["type"] == "CodeRelatedMethodEdit"]
    assert {n["replacement"] for n in points} == {"tab_id in self.tabs"}
    extra = tmp_path / "test_other.py"
    extra.write_text(EXTRA_READ)
    with pytest_checks({"support.py": updated}, [extra]) as checks:
        assert checks.measure()["passed"] == ["test_other.py::test_fallback_and_order"]


@pytest.mark.parametrize("old,new,ticket", [
    ("return title", "return str(title)", NULLS),
    ("self.get(item_id)", "self.get(int(item_id))", NULLS),
    ("self.tabs.get(tab_id)", "self.tabs.get(tab_id, None)", NULLS),
    ("return fallback", "return None", NULLS),
    ("result is None", "not result", NULLS),
    ("result is None", "result is None", "Never return stored None for missing keys"),
    ("result is None", "result is None", "Change the fallback"),
])
def test_require_the_whole_read_protocol(tmp_path, old, new, ticket):
    result = repair(tmp_path, READ.replace(old, new), OBSERVE_READ, ticket, budget=3)
    assert "read_nullable_entry" not in candidates(result)


TRANSFORMS = """def apply(scale, item, rounding):
    return round(scale * item, rounding)


class Rates:
    unit = 'kg'

    def wrap(self, convert, key):
        return (convert, key)

    def weigh(self, factor, places=0):
        def compute(n):
            return apply(factor, n, places)

        return self.wrap(compute, ('weigh', self.unit, factor))

    def charge(self, rate: float, places: int = 0):
        def fee(amount):
            return apply(rate, amount, places)

        return self.wrap(fee, ("charge", self.unit, rate))

    def estimate(self, rate, places=0):
        def approx(n):
            return apply(rate, n, places)

        return self.wrap(approx, ('estimate', self.unit, rate))
"""
OPTIONS = "Include places in operation keys for weigh and charge."
OBSERVE_OPTIONS = """from support import Rates

def test_distinct():
    q = Rates()
    assert q.weigh(1, 0)[1] != q.weigh(1, 2)[1]

def test_weights():
    assert Rates().weigh(2)[0](3) == 6
"""
PROBE_OPTIONS = """from support import Rates

def test_preserve_key_components():
    q = Rates()
    seen = {}
    for unit in ('g', 'kg'):
        q.unit = unit
        for fn in (q.weigh, q.charge):
            for rate in (1, 5):
                assert fn(rate)[1] == fn(rate, 0)[1]
                for p in range(4):
                    op, key = fn(rate, p)
                    assert key not in seen
                    seen[key] = op
                    assert op(1.2345) == round(rate * 1.2345, p)
    assert len(seen) == 32
"""


@pytest.mark.parametrize("newline", ["\n", "\r\n"])
@pytest.mark.parametrize("both", [False, True])
def test_include_shared_option_in_requested_methods_only(tmp_path, newline, both):
    suite = OBSERVE_OPTIONS
    if both:
        suite = suite.replace("assert q.weigh", "q.charge(4)\n    assert q.weigh")
    result = repair(tmp_path, TRANSFORMS.replace("\n", newline), suite, OPTIONS)
    updated = checked(result)
    expected = TRANSFORMS.replace(", factor))", ", factor, places))").replace(", rate))", ", rate, places))", 1)
    assert updated == expected.replace("\n", newline)
    assert candidates(result).count("include_operation_options") == 1
    extra = tmp_path / "test_distinct.py"
    extra.write_text(PROBE_OPTIONS)
    with pytest_checks({"support.py": updated}, [extra]) as checks:
        assert checks.measure()["passed"] == ["test_distinct.py::test_preserve_key_components"]


@pytest.mark.parametrize("old,new,ticket", [
    ('"charge"', '"other"', OPTIONS),
    ("amount, places)", "amount, 0)", OPTIONS),
    ("return apply(rate, amount", "places = 2\n            return apply(rate, amount", OPTIONS),
    ("int = 0", "int = 1", OPTIONS),
    ("return (convert, key)", "return (convert, None)", OPTIONS),
    ("return (convert, key)", "return (convert, key)", "Do not add places to weigh or charge keys"),
    ("charge", "charge", "Include places in the weigh key"),
    ("charge", "charge", "Fix weigh and charge keys"),
    ("charge", "charge", "Use places in weigh and charge calculations"),
])
def test_refuse_when_option_and_key_do_not_agree(tmp_path, old, new, ticket):
    result = repair(tmp_path, TRANSFORMS.replace(old, new), OBSERVE_OPTIONS, ticket, budget=3)
    assert "include_operation_options" not in candidates(result)


DISPLAY = """class Trail:
    def __init__(self):
        self.steps = ['home']

    def __iter__(self):
        for step in self.steps:
            yield step

    def __str__(self):
        labels = self.steps
        labels.append('!')
        return '/'.join(labels)
"""
VIEW = "Printing should not mutate state."
OBSERVE_VIEW = """from support import Trail

def test_view():
    path = Trail()
    assert str(path) == 'home/!'
    assert list(path) == ['home']

def test_not_printed():
    assert list(Trail()) == ['home']
"""


@pytest.mark.parametrize("write", ["labels.append('!')", "labels.extend(['!'])", "labels += ['!']"])
def test_display_uses_a_temporary_list(tmp_path, write):
    source = DISPLAY.replace("labels.append('!')", write)
    result = repair(tmp_path, source, OBSERVE_VIEW, VIEW)
    assert checked(result) == source.replace("labels = self.steps", "labels = self.steps[:]")


@pytest.mark.parametrize("other,ticket", [
    ("    def reset(self):\n        self.steps = []\n", VIEW),
    ("", "Allow printing to mutate state"),
    ("", "Correct the joined labels"),
])
def test_do_not_guess_a_list_snapshot(tmp_path, other, ticket):
    result = repair(tmp_path, DISPLAY + other, OBSERVE_VIEW, ticket, budget=3)
    assert "snapshot_for_display" not in candidates(result)


BUILDER = """class Route:
    def __init__(self):
        self.segments = ()

    def label(self):
        return type(self).__name__

    def via(self, next_stop):
        result = Route()
        result.segments = self.segments + (next_stop,)
        return result
"""
SUBTYPE = "Preserve the Route subclass on return."
OBSERVE_TYPE = """from support import Route


class Rail(Route):
    pass


def test_subclass():
    assert isinstance(Rail().via('A'), Rail)


def test_base():
    route = Route()
    assert type(route.via('A')) is Route and route.segments == ()
"""


def test_derive_builder_class_from_a_sibling(tmp_path):
    result = repair(tmp_path, BUILDER, OBSERVE_TYPE, SUBTYPE)
    assert checked(result) == BUILDER.replace("result = Route()", "result = type(self)()")


@pytest.mark.parametrize("source,ticket", [
    ("type = lambda x: object\n" + BUILDER, SUBTYPE),
    (BUILDER.replace("type(self).__name__", "'Route'"), SUBTYPE),
    (BUILDER.replace("self.segments + (next_stop,)", "(next_stop,)"), SUBTYPE),
    (BUILDER.replace("def __init__(self)", "def __init__(self, mode=None)"), SUBTYPE),
    (BUILDER, "Never preserve the Route subclass on return"),
    (BUILDER, "Fix via to add a segment"),
])
def test_builder_requires_requested_subclass_and_compatible_constructor(tmp_path, source, ticket):
    result = repair(tmp_path, source, OBSERVE_TYPE, ticket, budget=3)
    assert "preserve_receiver_class" not in candidates(result)


PIPELINE = """class Omit(Exception):
    pass


class Worker:
    def call(self, callback):
        try:
            return callback()
        except TypeError:
            raise
        except Exception as error:
            raise RuntimeError('failed', error)

    def step(self, callback):
        return self.call(callback)

    def process(self, jobs):
        output = []
        for job in jobs:
            try:
                output.append(self.step(job))
            except Omit:
                continue
        return output
"""
PROPAGATE = "Restore Omit handling"
OBSERVE_ERRORS = """from support import Worker, Omit


def drop():
    raise Omit()


def test_control():
    assert Worker().process([lambda: 3]) == [3]


def test_bad_job():
    assert Worker().process([lambda: 3, drop, lambda: 4]) == [3, 4]
"""
EXTRA_ERRORS = """import pytest
from support import Worker, Omit


def test_unrelated_failures():
    for exc in (Omit('skip'), TypeError('type'), ValueError('bad')):
        def fail():
            raise exc

        expected = RuntimeError if isinstance(exc, ValueError) else type(exc)
        with pytest.raises(expected) as caught:
            Worker().call(fail)
        if expected is RuntimeError:
            assert caught.value.args == ('failed', exc)
        else:
            assert caught.value is exc
"""


@pytest.mark.parametrize("call", ["step", "call"])
def test_named_exception_reaches_its_existing_handler(tmp_path, call):
    source = PIPELINE.replace("self.step(job)", f"self.{call}(job)")
    updated = checked(repair(tmp_path, source, OBSERVE_ERRORS, PROPAGATE))
    assert updated == source.replace("except TypeError:", "except (TypeError, Omit):")
    extra = tmp_path / "test_wrapped.py"
    extra.write_text(EXTRA_ERRORS)
    with pytest_checks({"support.py": updated}, [extra]) as checks:
        assert checks.measure()["passed"] == ["test_wrapped.py::test_unrelated_failures"]


@pytest.mark.parametrize("old,new,ticket", [
    ("self.call(callback)", "self.call(callback)", "Fix error handling"),
    ("self.call(callback)", "self.call(callback)", "Do not propagate Omit"),
    ("Omit(Exception)", "Omit(LookupError)", PROPAGATE),
    ("except Omit:", "except ValueError:", PROPAGATE),
    ("except TypeError:\n            raise", "except TypeError:\n            return 0", PROPAGATE),
    ("'failed', error", "'failed'", PROPAGATE),
    ("output.append(self.step(job))", "output.append(self.step(job))", "Restore Omitted handling"),
])
def test_propagation_requires_a_control_exception_and_a_matching_path(tmp_path, old, new, ticket):
    result = repair(tmp_path, PIPELINE.replace(old, new), OBSERVE_ERRORS, ticket, budget=3)
    assert "propagate_handled_exception" not in candidates(result)


def test_unused_handler_is_not_on_the_failing_path(tmp_path):
    suite = OBSERVE_ERRORS.replace("Worker().process([lambda: 3, drop, lambda: 4])", "Worker().call(drop)")
    result = repair(tmp_path, PIPELINE, suite, PROPAGATE, budget=3)
    assert "propagate_handled_exception" not in candidates(result)


GATE = """from collections.abc import Iterable


def is_group(data):
    return hasattr(data, '__iter__')


def has_rows(items):
    return is_group(items) and bool(items)
"""
EXCLUDE = "Fix is_group() for text.\n\nUse collections.abc.Sequence and exclude str, bytes, bytearray."
OBSERVE_GATE = """from support import has_rows

def test_text():
    assert not has_rows('ab')

def test_rows():
    assert has_rows(['ab'])
"""
EXTRA_GATE = """from support import is_group

def test_classification():
    assert all(is_group(x) for x in ([1], [], ('a',), range(3), memoryview(b'a')))
    assert not any(is_group(x) for x in ('a', b'b', bytearray(b'c'), iter([1]), {1}, {'a': 1}, None))
"""


@pytest.mark.parametrize("existing", [False, True])
@pytest.mark.parametrize("newline", ["\n", "\r\n"])
def test_requested_interface_and_exclusions(tmp_path, existing, newline, capsys):
    from scripts.ocelot_code import explain

    imported = GATE.replace("import Iterable", "import Iterable, Sequence")
    source = imported if existing else GATE
    expected = imported.replace("hasattr(data, '__iter__')",
                                "isinstance(data, Sequence) and not isinstance(data, (str, bytes, bytearray))")
    result = repair(tmp_path, source.replace("\n", newline), OBSERVE_GATE, EXCLUDE)
    updated = checked(result)
    assert updated == expected.replace("\n", newline)
    explain(result["native_graph"])
    assert ("Extend the import" in capsys.readouterr().err) is not existing
    extra = tmp_path / "test_options.py"
    extra.write_text(EXTRA_GATE)
    with pytest_checks({"support.py": updated}, [extra]) as checks:
        assert checks.measure()["passed"] == ["test_options.py::test_classification"]


def test_reuse_interface_and_exclude_one_type(tmp_path):
    source = GATE.replace("hasattr(data, '__iter__')", "isinstance(data, Iterable)")
    ticket = "Fix is_group.\nUse collections.abc.Iterable and exclude str."
    result = repair(tmp_path, source, OBSERVE_GATE, ticket)
    assert checked(result) == source.replace("data, Iterable)", "data, Iterable) and not isinstance(data, str)")


@pytest.mark.parametrize("source,ticket", [
    (GATE + "\nSequence = list\n", EXCLUDE),
    (GATE + "\nstr = list\n", EXCLUDE),
    (GATE.replace("import Iterable", "import Iterable as Series"), EXCLUDE),
    (GATE.replace("from collections.abc", "from typing"), EXCLUDE),
    (GATE, EXCLUDE + "\nDo not change is_group."),
    (GATE, EXCLUDE.replace("is_group", "other")),
    (GATE, EXCLUDE.replace("str, bytes", "str, str")),
    (GATE, EXCLUDE.replace("str, bytes", "str, UserType")),
    (GATE, EXCLUDE.replace("Sequence", "Missing")),
    (GATE, EXCLUDE.replace("bytearray.", "bytes().")),
    (GATE, EXCLUDE.replace("Use", "Don't use")),
])
def test_do_not_guess_types_or_bindings(tmp_path, source, ticket):
    result = repair(tmp_path, source, OBSERVE_GATE, ticket, budget=3)
    assert "check_collection_interface" not in candidates(result)
