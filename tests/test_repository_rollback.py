"""Build a regression from the local fixture of a different versioned store."""
import ast
import json
import shutil
from textwrap import indent

import pytest

from domains import repository_coding as coding
from domains.repository_checks import sha, suite_checks
from scripts.ocelot_code import explain


LEDGER = """from contextlib import contextmanager


class Ledger:
    saved = {}

    def __init__(self, title):
        self.title = title
        self.serial, self.balances = self.saved[title]

    @classmethod
    def start(cls, title):
        cls.saved[title] = (0, {})
        return cls(title)

    @classmethod
    def read(cls, title):
        return cls(title)

    def __enter__(self):
        return self

    def __exit__(self, *err):
        pass

    @contextmanager
    def edit(self, *, at):
        assert self.serial == at
        page = Page(self)
        yield page
        self.serial += 1
        self.balances.update(page.changes)
        self.saved[self.title] = self.serial, self.balances


class Page:
    def __init__(self, ledger):
        self.ledger = ledger
        self.changes = {}

    def credit(self, account, amount):
        self.changes[account] = amount
        return self.ledger.serial + 1

    def check(self, amount, account):
        if amount > self.ledger.balances[account]:
            raise RuntimeError("overdrawn")

    def debit(self, account, amount, *, at):
        assert self.ledger.serial == at
        # Check the amount at entry.
        # Leave this second comment alone.
        self.check(amount, account)
        self.changes[account] = self.ledger.balances[account] - amount
"""

ACCOUNTS = """import unittest
from bank import Ledger


class Accounts(unittest.TestCase):
    # Existing balance check.
    def test_initial(self):
        with Ledger.start("store") as book:
            with book.edit(at=book.serial) as page:
                receipt = page.credit("cash", 10)
            self.assertEqual(book.serial, receipt)
"""

COMMENT = ("Revise comment above self.check in debit from `Check the amount at entry.` "
           "to `Check available funds before staging a debit.`.")
FIXTURE = {"from": "test_initial", "stage": ["savings", 3], "reject": "debit", "args": [12],
           "raises": ["RuntimeError", "overdrawn"], "pending": "changes", "reopen": "read"}


def preview(source=LEDGER, test=ACCOUNTS, *, prose=COMMENT, extra=None, **updates):
    addition = {"regression": "test_cancel", "in": "Accounts", "using": {"rollback": {**FIXTURE, **updates}}}
    plan = coding.plan_text({"steps": [prose, addition] if prose else [addition], "lessons": {}})
    files = {"bank.py": source, "test_accounts.py": test, **(extra or {})}
    return coding.discover("Verify rollback of an overdraft", files, instructions=plan)


@pytest.mark.skipif(not coding._ENGINE.is_file() or not shutil.which("bwrap"), reason="build editor and install bwrap")
@pytest.mark.parametrize("newline", ["\n", "\r\n"])
def test_reuse_transaction_setup_and_catch_only_the_intended_operation(newline, tmp_path, capsys):
    result = preview(LEDGER.replace("\n", newline), ACCOUNTS.replace("\n", newline))
    assert result["status"] == "proposed", result["reason"]
    changed = {rev["path"]: rev["updated"] for rev in result["revisions"]}
    implementation, tests = changed["bank.py"], changed["test_accounts.py"]
    assert ast.dump(ast.parse(implementation)) == ast.dump(ast.parse(LEDGER))
    assert implementation.replace("\r\n", "\n") == LEDGER.replace(
        "Check the amount at entry.", "Check available funds before staging a debit.")
    assert "page.debit(" in tests and '"cash", 12, at=receipt' in tests
    assert "tuple(" not in tests and "with Ledger.read(" in tests
    assert "# Existing balance check." + newline + "    def test_initial" in tests
    assert all("\n" not in value.replace(newline, "") for value in changed.values())
    assert preview(implementation, tests)["status"] == "already_satisfied"
    only = preview(LEDGER.replace("\n", newline), ACCOUNTS.replace("\n", newline), prose=None)
    assert only["status"] == "proposed" and "+++ b/bank.py" not in only["patch"]
    assert {rev["path"]: rev.get("updated") for rev in only["revisions"]} == {"bank.py": None, "test_accounts.py": tests}
    explain(result["native_graph"])
    trace = capsys.readouterr().err
    assert "Ledger.edit in bank.py yields Page" in trace and "Reuse setup from test_initial" in trace
    assert "check" in trace and "Reopen with read and compare serial" in trace

    suite = tmp_path / "test_accounts.py"
    suite.write_bytes(tests.encode())
    variants = [
        LEDGER,
        LEDGER.replace("yield page", "try:\n            yield page\n        finally:\n"
                       "            self.saved[self.title] = self.serial + 1, self.balances"),
        LEDGER.replace("self.check(amount, account)", "self.changes.clear()\n        self.check(amount, account)"),
        # Even the right exception from another operation must not suffice.
        LEDGER.replace("self.changes[account] = amount", "if account == 'savings':\n"
                       "            raise RuntimeError('overdrawn')\n        self.changes[account] = amount"),
    ]
    for i, version in enumerate(variants):
        with suite_checks({"bank.py": version}, [suite]) as checks:
            actual = checks.measure()
        assert "test_accounts.Accounts.test_initial" in actual["passed"]
        assert actual["failed"] == (["test_accounts.Accounts.test_cancel"] if i else [])


@pytest.mark.skipif(not coding._ENGINE.is_file(), reason="build editor")
def test_missing_and_conflicting_bindings_withhold_both_edits():
    def wrap(header):
        prefix, body = ACCOUNTS.split("def test_initial(self):\n")
        return prefix + "def test_initial(self):\n        " + header + ":\n" + indent(body, "    ")

    for options in (
        {"reject": "missing"}, {"reject": "self.debit"}, {"reject": "debit()"},
        {"from": "test_missing"}, {"pending": "missing"}, {"reopen": "missing"},
        {"verify": "unknown"}, {"using": "missing"}, {"kwargs": {"at": True}}, {"args": []},
        {"seed": {"amount": 3}}, {"stage": ["savings"]}, {"raises": ["AssertionError", "overdrawn"]},
        {"prose": COMMENT.replace("Check the amount at entry.", "Not the same text.")},
        {"prose": COMMENT.replace("Check available funds before staging a debit.", "noqa")},
        {"source": LEDGER.replace("yield page", "yield Page(self)")},
        {"source": LEDGER.replace("self.check(amount, account)", "self.check(amount, account)\n        self.check(amount, account)")},
        {"source": LEDGER.replace("class Ledger:", "class Ledger: pass\n\nclass Ledger:")},
        {"test": ACCOUNTS.replace("from bank", "from elsewhere")},
        {"test": ACCOUNTS.replace("receipt = ", "receipt = str(").replace("10)", "10))")},
        {"test": ACCOUNTS + "\n    def test_cancel(self): pass\n"},
        {"test": "dict = list\n" + ACCOUNTS},
        {"test": wrap("for value in []")}, {"test": wrap("with self.assertRaises(Exception)")},
        {"test": wrap("with suppress(AssertionError)")},
        {"source": LEDGER.replace("@contextmanager", "@staticmethod")},
        {"source": LEDGER.replace("def start(cls, title)", "def start(cls, title, required)")},
        {"source": LEDGER.replace("@classmethod\n    def read", "def read")},
        {"source": LEDGER.replace("at):\n        assert self.serial", "at, extra):\n        assert self.serial")},
        {"test": ACCOUNTS + "\n    def assertRaises(self, *args): pass\n"},
        {"prose": None, "extra": {"other/bank.py": LEDGER}},
    ):
        result = preview(**options)
        assert result["status"] == "needs_clarification", options
        assert not result["patch"] and not result["revisions"]


def test_recorded_rollback_controls_and_effects():
    from evaluation.repository_coding.transfer import rollback

    row, controls = rollback.selection()
    root = rollback.trial.PROTOCOL.parent
    answers = (root / "nine.json").read_bytes()
    latest = json.loads(answers)
    assert latest["cases"][0]["parent"] == rollback.START and latest["cases"][-1]["id"] == rollback.END
    assert latest["totals"] == {"needs_clarification": 9}
    review = json.loads((root / "nine-review.json").read_bytes())
    assert review["answers_sha256"] == sha(answers)
    assert [c["id"] for c in review["cases"] if c["eligible"]] == [row["id"]]
    assert controls["engine_sha256"] == latest["engine_sha256"]
    assert set(controls["conditions"]) == {"observer", "records"}
    for condition in controls["conditions"].values():
        assert condition["status"] == "needs_clarification" and condition["trials"] == 0
        run, = condition["observations"]
        assert run["passed"] == "15" and run["failed"] == "0"
    raw = (root / "rollback.json").read_bytes()
    assert sha(raw) == "18baada2c2a79772d2e8da92144451d8106483cc34e03b6889ab7caa141e176a"
    report = json.loads(raw)
    assert report["plan_sha256"] == sha(rollback.PLAN.read_bytes()) and report["controls_sha256"] == rollback.CONTROLS
    assert report["corpus_sha256"] == controls["corpus_sha256"] and report["second_pass"] == "already_satisfied"
    assert report["instruction_bytes"] == 704 and report["test_only"]["instruction_bytes"] == 486
    results = report["results"]
    parent = results["parent"]
    faults = {"refuse_early", "drop_pending", "commit_on_error", "zero_payload"}
    assert {k for k, v in parent["outcomes"].items() if v["failed"]} == {"commit_on_error"}
    for name in ["generated", "upstream"]:
        item = results[name]
        assert set(item["detected"]) == faults and len(parent["methods"]) == 14
        assert set(item["methods"]) == set(parent["methods"]) | {item["added"]}
        for condition, outcome in item["outcomes"].items():
            prior = parent["outcomes"][condition]
            assert prior["source_sha256"] == outcome["source_sha256"]
            added = {item["added"]} if condition in faults else set()
            assert set(outcome["failed"]) == set(prior["failed"]) | added
            assert outcome["passed"] + len(outcome["failed"]) == 15
