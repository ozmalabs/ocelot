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
