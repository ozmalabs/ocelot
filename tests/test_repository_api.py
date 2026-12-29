"""Additive API requests must preserve callers and follow the live error path."""
import shutil

import pytest

from domains import repository_coding as coding
from domains.repository_checks import suite_checks
from scripts.ocelot_code import explain

pytestmark = pytest.mark.skipif(not coding._ENGINE.is_file() or not shutil.which("bwrap"),
                                reason="requires native editor and bubblewrap")

RECEIPT = """import sys


class Receipt:
    def __init__(self, fault):
        self.fault = fault


def collect(command):
    fault = None
    try:
        command()
    except LookupError as missing:
        fault = missing
    except Exception as general:
        fault = general
    return Receipt(fault=fault)
"""
REVIEW = """from unittest import TestCase
import subject


def broken():
    raise KeyError(2)


def invalid():
    raise ValueError("bad input")


class Probe(TestCase):
    def test_preserve(self):
        self.assertIsInstance(subject.collect(broken).fault, KeyError)
        self.assertIsNone(subject.collect(lambda: 123).fault)

    def test_details(self):
        for task, error in ((broken, KeyError), (invalid, ValueError)):
            record = subject.collect(task)
            kind, value, tb = record.exc_info
            self.assertIs(kind, error)
            self.assertIs(record.fault, value)
            self.assertIsNotNone(tb)

    def test_outside(self):
        try:
            raise RuntimeError()
        except RuntimeError:
            self.assertIsNone(subject.collect(lambda: 3).exc_info)
        self.assertIsNone(subject.Receipt(None).exc_info)
"""

HANDLER = """class Queue:
    def submit(self, item, sink, **config):
        try:
            result = item(**config)
        except LookupError:
            result = 'missing'
        except Exception:
            result = None
        sink.flush()
        return result
"""
HANDLER_CASES = """from unittest import TestCase
from subject import Queue


class Events:
    def __init__(self):
        self.calls = 0

    def flush(self):
        self.calls += 1


def fail(kind):
    raise kind()


class Probe(TestCase):
    def test_delegation(self):
        self.assertEqual(Queue().submit(lambda x: x*2, Events(), x=4), 8)
        self.assertIsNone(Queue().submit(fail, Events(), kind=RuntimeError))

    def test_propagation(self):
        sink = Events()
        with self.assertRaises(RuntimeError):
            Queue().submit(fail, sink, kind=RuntimeError, raise_on_error=True)
        self.assertEqual(sink.calls, 1)

    def test_earlier_handler(self):
        self.assertEqual(Queue().submit(fail, Events(), kind=KeyError, raise_on_error=True), 'missing')
"""

SUMMARY = """class Summary:
    def __init__(self, total):
        self.total = total


def summarize(groups):
    count = len(groups)
    return Summary(total=sum(groups))
"""
SUMMARY_CASES = """from unittest import TestCase
from subject import Summary, summarize


class Probe(TestCase):
    def test_original(self):
        self.assertEqual(summarize([2, 4]).total, 6)

    def test_count(self):
        self.assertEqual(summarize([1, 3, 8]).count, 3)
        self.assertEqual(summarize([]).count, 0)
        self.assertIsNone(Summary(9).count)
"""


@pytest.mark.parametrize("ticket,program,tests,roles", [
    ("Add exc_info to Receipt.", RECEIPT, REVIEW, ["parameter", "capture diagnostic", "forward field"]),
    ("Add raise_on_error parameter to Queue.submit", HANDLER, HANDLER_CASES, ["parameter", "reraising guard", "finally"]),
    ("Add count field to Summary.", SUMMARY, SUMMARY_CASES, ["parameter", "store field", "forward field"]),
])
def test_effect_and_stable_compatibility(tmp_path, capsys, ticket, program, tests, roles):
    sources = {"subject.py": program, "client.py": "import subject\n"}
    preview = coding.repair(ticket, sources)
    assert preview["status"] == "proposed" and preview["public_checks"] == "unmeasured"
    assert not preview["trials"]
    suite = tmp_path / "test_client.py"
    suite.write_text(tests)
    with suite_checks(sources, [suite]) as checks:
        answer = coding.repair(ticket, sources, checks=checks, budget=2)
        assert answer["status"] == "proposed", answer["reason"]
        assert answer["public_checks"] == "improved_twice"
        assert answer["trials"] == 2 and answer["patch"] == preview["patch"]
        revision, = answer["revisions"]
        assert not checks.measure(revision)["failed"]
    explain(answer["native_graph"])
    log = capsys.readouterr().err
    assert all(role in log for role in roles)
    assert "Replacement " not in log


def test_unrelated_failure_cannot_authorize_the_scope(tmp_path):
    suite = tmp_path / "test_other.py"
    suite.write_text("import unittest\nclass Probe(unittest.TestCase):\n    def test_bad(self):\n        self.fail()\n")
    sources = {"subject.py": RECEIPT}
    with suite_checks(sources, [suite]) as checks:
        answer = coding.repair("Add exc_info to Receipt", sources, checks=checks)
        assert answer["status"] == "needs_clarification" and answer["trials"] == 0 and not answer["patch"]


@pytest.mark.parametrize("ticket, expected", [
    ("The count is missing from the Summary returned to clients.", True),
    ("The average is missing from the Summary.", False),
    ("Do not include the count in Summary.", False),
    ("Support a count for a different result.", False),
])
def test_missing_field_requires_agreement_between_brief_result_and_failure(tmp_path, ticket, expected):
    sources = {"subject.py": SUMMARY}
    suite = tmp_path / "test_summary.py"
    suite.write_text(SUMMARY_CASES)
    assert not coding.repair(ticket, sources)["patch"]
    with suite_checks(sources, [suite]) as checks:
        answer = coding.repair(ticket, sources, checks=checks, budget=2)
    assert (answer["status"] == "proposed") is expected, answer.get("reason")
    if expected:
        assert "Summary(total=sum(groups), count=count)" in answer["patch"]
    else:
        assert not answer["patch"]


SERIALIZER = """import json


class Archive:
    def __init__(self, stream):
        self.channel = stream

    def encode(self, payload):
        json.dump(payload, self.channel)

    def decode(self):
        self.channel.seek(0)
        return json.load(self.channel)
"""
EXTRA_OPTIONS = "Support additional keyword arguments for Archive"
SERIAL_TESTS = """from unittest import TestCase
from io import StringIO
from subject import Archive


class Check(TestCase):
    def test_roundtrip(self):
        stream = StringIO()
        archive = Archive(stream)
        archive.encode([2, 1])
        self.assertEqual(archive.decode(), [2, 1])

    def test_sorted(self):
        stream = StringIO()
        archive = Archive(stream, sort_keys=True)
        archive.encode({'b': 3, 'a': 2})
        self.assertEqual(stream.getvalue(), '{"a": 2, "b": 3}')
"""
SERIAL_EXTRA = """from unittest import TestCase
from io import StringIO
from subject import Archive


class Check(TestCase):
    def test_read_back_and_isolate_options(self):
        left, right = StringIO(), StringIO()
        a = Archive(left, indent=2, ensure_ascii=False)
        b = Archive(right, sort_keys=True)
        doc = {'z': 'ä', 'a': 3}
        a.encode(doc)
        b.encode(doc)
        self.assertIn('ä', left.getvalue())
        self.assertEqual(len(left.getvalue().splitlines()), 4)
        self.assertNotIn('ä', right.getvalue())
        self.assertTrue(right.getvalue().startswith('{"a"'))
        self.assertEqual(a.decode(), doc)
        self.assertEqual(b.decode(), doc)
"""


def with_writer(tmp_path, text=SERIALIZER, ticket=EXTRA_OPTIONS, suite=SERIAL_TESTS):
    files = {"subject.py": text}
    probe = tmp_path / "test_write.py"
    probe.write_text(suite)
    with suite_checks(files, [probe]) as checks:
        return coding.repair(ticket, files, checks=checks, budget=3)


@pytest.mark.parametrize("newline", ["\n", "\r\n"])
def test_forward_only_requested_output_options(tmp_path, newline, capsys):
    original = SERIALIZER.replace("\n", newline)
    assert not coding.repair(EXTRA_OPTIONS, {"subject.py": original})["patch"]
    answer = with_writer(tmp_path, original)
    assert answer["status"] == "proposed" and answer["public_checks"] == "improved_twice", answer.get("reason")
    updated = answer["revisions"][0]["updated"]
    expected = (SERIALIZER.replace("self, stream)", "self, stream, **kwargs)")
                .replace("self.channel = stream", "self.kwargs = kwargs\n        self.channel = stream")
                .replace("payload, self.channel)", "payload, self.channel, **self.kwargs)"))
    assert updated == expected.replace("\n", newline)
    explain(answer["native_graph"])
    assert "forward options to serializer" in capsys.readouterr().err
    probe = tmp_path / "test_more.py"
    probe.write_text(SERIAL_EXTRA)
    with suite_checks({"subject.py": updated}, [probe]) as checks:
        assert len(checks.measure()["passed"]) == 1


@pytest.mark.parametrize("source,ticket,suite", [
    (SERIALIZER, "Do not support additional arguments for Archive", SERIAL_TESTS),
    (SERIALIZER, "Support additional arguments for Another", SERIAL_TESTS),
    (SERIALIZER, "Fix sorting in Archive", SERIAL_TESTS),
    (SERIALIZER, EXTRA_OPTIONS, SERIAL_TESTS.replace("sort_keys", "parse_int")),
    (SERIALIZER.replace("json.load(self.channel)", "json.load(self.other)"), EXTRA_OPTIONS, SERIAL_TESTS),
    (SERIALIZER.replace("self.channel = stream", "self.kwargs = {}\n        self.channel = stream"),
     EXTRA_OPTIONS, SERIAL_TESTS),
    (SERIALIZER.replace("import json", "import json\njson = None"), EXTRA_OPTIONS, SERIAL_TESTS),
    (SERIALIZER.replace("import json", "import json as local_provider"), EXTRA_OPTIONS, SERIAL_TESTS),
    (SERIALIZER.replace("self.channel = stream", "if stream:\n            self.channel = stream"),
     EXTRA_OPTIONS, SERIAL_TESTS),
    (SERIALIZER.replace("class Archive:", "class Archive:\n    __slots__ = ('channel',)"),
     EXTRA_OPTIONS, SERIAL_TESTS),
])
def test_writer_needs_a_consistent_diagnosis_and_a_single_stream(tmp_path, source, ticket, suite):
    # Keep the same rejection even when the read path is unavailable.
    head, tail = suite.split("    def test_sorted")
    suite = head.split("        archive.encode")[0] + "        self.assertIsNotNone(archive)\n    def test_sorted" + tail
    answer = with_writer(tmp_path, source, ticket, suite)
    assert not answer["patch"]
    assert not any(n["type"] == "CodeApiChange" for n in answer["native_graph"]["nodes"])


LOOKUP = '''import re


class Catalog:
    def search(self, pattern):
        """Match a word.

        >>> open_catalog().search('x')
        Use re.search() for substring matching.
        """
        return re.search(pattern, "x") is not None

    def accepts(self):
        return self.search("x")


open_catalog = Catalog


class Directory(Catalog):
    def search(self, pattern):
        """See :meth:`.Catalog.search`."""
        return super().search(pattern) and pattern != "y"


class Local(Directory):
    pass
'''
NEW_LOOKUP = (LOOKUP.replace("def search(", "def contains(")
              .replace("open_catalog().search(", "open_catalog().contains(")
              .replace(".Catalog.search`", ".Catalog.contains`")
              .replace("self.search(", "self.contains(").replace("super().search(", "super().contains("))
RENAME = "Rename Catalog.search to Catalog.contains"
LOOKUP_TESTS = """import unittest
from subject import Catalog, Local

class Queries(unittest.TestCase):
    def test_existing(self):
        self.assertTrue(Catalog().accepts())

    def test_lookup(self):
        self.assertTrue(Local().contains('x'))
        self.assertFalse(Local().contains('y'))
"""


def lookup_edit(tmp_path, source=LOOKUP, other="", request=RENAME, tests=LOOKUP_TESTS):
    suite = tmp_path / "test_catalog.py"
    suite.write_text(tests)
    files = {"subject.py": source}
    if other:
        files["other.py"] = other
    with suite_checks(files, [suite]) as checks:
        return coding.repair(request, files, checks=checks, budget=4)


@pytest.mark.parametrize("newline", ["\n", "\r\n"])
def test_method_rename_follows_overrides_and_bound_calls(tmp_path, newline, capsys):
    other = "class Reader:\n    def search(self):\n        return 1\n    def run(self):\n        return self.search()\n"
    result = lookup_edit(tmp_path, LOOKUP.replace("\n", newline), other=other)
    assert result["status"] == "proposed" and result["public_checks"] == "improved_twice", result.get("reason")
    revision, = result["revisions"]
    assert revision["path"] == "subject.py" and revision["updated"] == NEW_LOOKUP.replace("\n", newline)
    explain(result["native_graph"])
    assert "Rename Catalog.search to contains" in capsys.readouterr().err
    assert any(n["type"] == "CodeMissingMethod" for n in result["native_graph"]["nodes"])


@pytest.mark.parametrize("source,other,ticket", [
    (LOOKUP.replace("    pass", "    contains = None"), "", RENAME),
    (LOOKUP.replace("class Catalog:", "class Catalog:\n    contains = 1"), "", RENAME),
    (LOOKUP.replace("class Local(Directory)", "class Local(Directory, object)"), "", RENAME),
    (LOOKUP.replace("    pass", "    def __getattr__(self, item):\n        raise AttributeError(item)"), "", RENAME),
    (LOOKUP + "\ndef task(q):\n    return q.search('x')\n", "", RENAME),
    (LOOKUP + "\ndef run(q):\n    return getattr(q, 'search')\n", "", RENAME),
    (LOOKUP + "\nclass Extra(open_catalog):\n    pass\n", "", RENAME),
    (LOOKUP + "\nsuper = lambda: object()\n", "", RENAME),
    (LOOKUP + "\nclass Elsewhere(Catalog):\n    def contains(self):\n        pass\n", "", RENAME),
    (LOOKUP.replace("open_catalog = Catalog", "open_catalog = Catalog\nopen_catalog = object"), "", RENAME),
    (LOOKUP, "from subject import Catalog\nclass Extra(Catalog):\n    pass\n", RENAME),
    (LOOKUP, "from subject import Local\nclass Extra(Local):\n    pass\n", RENAME),
    (LOOKUP, "def run(q):\n    return q.search('hi')\n", RENAME),
    (LOOKUP, "", "Rename Catalog.search to Catalog.lookup"),
    (LOOKUP, "", "Rename Catalog.search to Other.contains"),
    (LOOKUP, "", "Rename Unknown.search to Unknown.contains"),
    (LOOKUP, "", "Do not rename Catalog.search to Catalog.contains"),
])
def test_decline_uncertain_method_renames(tmp_path, source, other, ticket):
    answer = lookup_edit(tmp_path, source, other, ticket)
    assert not answer["patch"], answer.get("reason")
