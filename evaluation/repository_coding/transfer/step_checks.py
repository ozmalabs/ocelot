"""Repeat record mode on eight inspected tasks and challenge one staged repair."""
import argparse
import json
from pathlib import Path
import tempfile

from domains import repository_coding as coding
from domains.repository_checks import sha
from ..repair.fixtures import write
from ..run import require
from . import boundary_checks, grade, next_files, record_checks, sibling_history as history, sibling_runs as runs
from .inputs import digest, version

FOCUS = "ccbbaa62"
EXTRA = "test_registration.py"
REVIEW = """import unittest
import test_validate_windows_native_report as sample


class Reports(unittest.TestCase):
    def setUp(self):
        self.source = sample.report()
        self.meta = self.source['capability_negotiation']
        self.targets = self.meta['target_contracts']
        self.omission = self.source['optional_capability_omission']

    def read(self):
        sample.WindowsNativeReportTests().validate_report(self.source)

    def test_required_as_set(self):
        self.meta['required'].reverse()
        self.read()

    def test_old_set(self):
        self.meta['required'].pop(1)
        with self.assertRaisesRegex(ValueError, 'required capabilities'):
            self.read()

    def test_extra_member(self):
        self.meta['required'].append('other')
        with self.assertRaisesRegex(ValueError, 'required capabilities'):
            self.read()

    def test_old_field(self):
        del self.omission['host_capability']
        self.omission['host_operation'] = 22
        with self.assertRaisesRegex(ValueError, 'omitted optional capability'):
            self.read()

    def test_different_value(self):
        self.omission['host_capability'] += '-different'
        with self.assertRaisesRegex(ValueError, 'omitted optional capability'):
            self.read()

    def test_two_names(self):
        self.omission['host_operation'] = 22
        with self.assertRaisesRegex(ValueError, 'omitted optional capability'):
            self.read()

    def test_first_list(self):
        self.targets[0]['negotiated_capabilities']['required'].pop(1)
        with self.assertRaisesRegex(ValueError, 'target negotiated capabilities'):
            self.read()

    def test_second_list(self):
        self.targets[1]['negotiated_capabilities']['required'].reverse()
        with self.assertRaisesRegex(ValueError, 'target negotiated capabilities'):
            self.read()

    def test_optional_list(self):
        self.targets[1]['negotiated_capabilities']['optional'].pop()
        with self.assertRaisesRegex(ValueError, 'target negotiated capabilities'):
            self.read()
"""


def observe_subsets(files, tests, mode, root, revision, parent):
    """Use every subset of the proposed lines, including the unmodified file."""
    before = files[revision["path"]].splitlines(keepends=True)
    after = revision["updated"].splitlines(keepends=True)
    changed = [i for i, (a, b) in enumerate(zip(before, after)) if a != b]
    require(len(before) == len(after) and len(changed) == 3, "expected three changed lines")
    results = {}
    with history.observe(files, tests, mode, root) as checks:
        for mask in range(8):
            active = [i for bit, i in enumerate(changed) if mask & (1 << bit)]
            source = "".join(after[i] if i in active else s for i, s in enumerate(before))
            trial = dict(revision, updated=source, after=sha(source.encode()))
            measured = history.results(checks.measure(trial if active else None))
            require(measured.keys() == parent.keys() and (active or measured == parent), "inventory changed")
            results[str(mask)] = dict(lines=[i + 1 for i in active], passed=sum(measured.values()),
                                      production_sha256=trial["after"],
                                      failures_sha256=digest(sorted(k for k in measured if not measured[k])))
    require([k for k, v in results.items() if v["passed"] == len(parent)] == ["7"],
            "a strict subset also passed the upstream suite")
    return results


def evidence(reply, row):
    nodes = reply["native_graph"]["nodes"]
    goal, = [n["attrs"] for n in nodes if n["type"] == "CodeRepairGoal"]
    require(goal["records_sha256"] == row["test_sha256"], "changed example files")
    steps = [n["attrs"] for n in nodes if n["type"] == "CodeRecordComparison"]
    receipts = [n["attrs"] for n in nodes if n["type"] == "CodeRepairObservation"]
    require([s["rule"] for s in steps] == ["extend_set", "replace_pair", "extend_list"]
            and [s["failures"] for s in steps] == ["12", "11", "1"]
            and [r["status"] for r in receipts] == ["baseline", "incomplete", "incomplete", "improved", "improved"]
            and [r["phase"] for r in receipts] == ["parent", "candidate", "candidate", "candidate", "confirmation"]
            and [int(r["failed"]) for r in receipts] == [12, 11, 1, 0, 0]
            and all(r["suite_sha256"] == row["suite_sha256"]
                    and int(r["failed"]) + int(r["passed"]) == row["methods"] for r in receipts),
            "unverified progression")
    return dict(steps=steps, runs=[{k: v for k, v in r.items() if k not in ("trial", "suite_sha256")}
                                   for r in receipts])


def exercise(siblings, row, ticket, files, args, folder):
    repo = siblings / row["project"]
    _, tests, mode, root = args
    test, = row["tests"]
    require(mode == "unittest" and row["project"] == "ozmaos", "unexpected observer")
    saved = folder / "original"
    flags = ("--revision", row["parent"], "--ticket", ticket, "--repair", "--repair-records",
             "--repair-suite", test, "--json")
    short = record_checks.cli(repo, row, *flags, "--trial-budget", "3")
    require(short["status"] == "needs_clarification" and not grade.patch(files, short)
            and short["trials"] == 2, "short run released an unconfirmed prefix")
    reply = record_checks.cli(repo, row, *flags, "--trial-budget", str(runs.BUDGET), "--save-session", str(saved))
    require(reply["corpus_sha256"] == row["corpus_sha256"] and reply["files"] == row["files"],
            "production inventory changed")
    revision = grade.patch(files, reply)
    require(revision and revision["path"] == row["source"] and revision["after"] == row["reference_sha256"]
            and revision["updated"] == version(repo, row["id"], row["source"]) and reply["trials"] == 4,
            "unexpected change")
    proof = evidence(reply, row)
    marker = sha(saved.read_bytes())
    original, verified = record_checks.recheck(repo, row, folder, saved, reply)
    new, combined, checksum = record_checks.variations(folder, saved, row, files, tests, reply, original, EXTRA, REVIEW)
    require(sha(saved.read_bytes()) == marker and len(new) == 9, "changed proposal or test inventory")
    additional = dict(test_sha256=checksum, parent=new,
                      checks=grade.outcome(new, {k: combined[k] for k in new}, []))
    variants = observe_subsets(files, tests, mode, root, revision, original)
    require(all(trial["sha256"] == (row["corpus_sha256"] if mask == "0" else variants[mask]["production_sha256"])
                and int(trial["passed"]) == variants[mask]["passed"]
                for trial, mask in zip(proof["runs"], ("0", "1", "3", "7", "7"), strict=True)),
            "an observed repair step did not reproduce from the corresponding subset")
    return dict(**runs.summary(reply), matches=True, production_sha256=revision["after"],
                proof=proof, short=runs.summary(short), verification=verified, extra=additional, variants=variants)


def repeat(siblings, selection, output):
    require(not output.exists() and sha(selection.read_bytes()) == boundary_checks.SELECTION,
            "choose a fresh output and the frozen selection")
    binary = sha(coding._ENGINE.read_bytes())
    original = json.loads(selection.with_name("grade.json").read_bytes())
    require(original["selection_sha256"] == boundary_checks.SELECTION, "wrong first attempts")
    results = {}
    for row in next_files.cases(selection):
        ticket, files, args = runs.load(siblings, row)
        old = original["scores"][row["id"]]["records"]
        require(old["status"] == "needs_clarification" and old["trials"] == 0, "changed baseline")
        if row["id"].startswith(FOCUS):
            with tempfile.TemporaryDirectory() as tmp:
                result = exercise(siblings, row, ticket, files, args, Path(tmp))
        else:
            with history.observe(*args, records=True) as observer:
                require(observer.suite_sha256 == row["suite_sha256"], "other setup changed")
                response = runs.attempt(coding._ENGINE, ticket, files, observer)
            require(response["status"] == old["status"] and not grade.patch(files, response)
                    and not response["trials"], "unexpected other record candidate")
            result = runs.summary(response)
        results[row["id"]] = result
    require(len(results) == 8 and sha(coding._ENGINE.read_bytes()) == binary, "incomplete study")
    return write(output, dict(schema="ocelot.next_files.steps.v1", engine_sha256=binary,
                              selection_sha256=boundary_checks.SELECTION, budget=runs.BUDGET, inspected=True,
                              condition="records", cases=results))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--siblings", type=Path, required=True)
    parser.add_argument("--selection", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    print(repeat(args.siblings, args.selection, args.output))
