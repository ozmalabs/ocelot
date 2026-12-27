"""Measure the clarification, applied change and unseen variations on the inspected multi-edit case."""
import argparse
from pathlib import Path
import tempfile

from domains import repository_coding as coding
from domains.repository_checks import sha
from ..repair.fixtures import write
from ..run import require
from . import grade, record_checks, sibling_runs as runs
from .inputs import version

REVISION = "66e24f1a1ea1615286373a99a745baf636a71467"
DETAIL = "Require a positive integer item_revision per entry_id."

# This test module is staged only after both answers and the ordinary
# recheck. Index records by the expected identity, independently of
# their order and of the variable names used by the implementation.
REVIEW = """import unittest
import test_validate_windows_service_scm_report as sample

SECTIONS = ('lookup', 'lookup_after_restart', 'feed_first', 'feed_resumed', 'snapshot_first', 'snapshot_resumed')


def check(a, b, *, broken=None, missing=None, changed=None, valid=False):
    def run(self):
        data = sample.report()
        record = data['cases']['file_entry_service_restart']
        record['entry_a_revision'], record['entry_b_revision'] = a, b
        for name in SECTIONS:
            part = record[name]
            row = part if 'entries' not in part else part['entries'][0]
            row['item_revision'] = {1: a, 2: b}[row['entry_id']]
            if name == broken:
                row['item_revision'] = {1: b, 2: a}[row['entry_id']]
        if missing:
            del record[missing]
        if changed:
            record[changed] += 1
        if valid:
            sample.VALIDATOR.validate(data)
        else:
            with self.assertRaisesRegex(ValueError, 'file_entry_service_restart'):
                sample.VALIDATOR.validate(data)
    return run


class Extra(unittest.TestCase):
    pass


for a, b in [(1, 1), (97, 42), (42, 97), (31, 31), (1, 9), (12, 1), (10 ** 12, 42)]:
    setattr(Extra, f'test_valid_{a}_{b}', check(a, b, valid=True))
for name in SECTIONS:
    setattr(Extra, 'test_wrong_' + name, check(97, 42, broken=name))
for side in ('a', 'b'):
    key = f'entry_{side}_revision'
    setattr(Extra, 'test_missing_' + side, check(1, 1, missing=key))
    setattr(Extra, 'test_changed_' + side, check(1, 1, changed=key))
    for i, value in enumerate([0, -1, True, False, 2.0, None, '17']):
        pair = (value, 1) if side == 'a' else (1, value)
        setattr(Extra, f'test_invalid_{side}_{i}', check(*pair))
"""


def extras(folder, files, tests, saved, answer, upstream, row):
    added, after, checksum = record_checks.variations(
        folder, saved, row, files, tests, answer, upstream, "revision_review.py", REVIEW)
    groups = {}
    for group, count, fixed in (("valid", 7, 6), ("wrong", 6, 0), ("changed", 2, 2),
                                ("missing", 2, 2), ("invalid", 14, 0)):
        prev = {k: v for k, v in added.items() if k.startswith(f"revision_review.Extra.test_{group}_")}
        require(len(prev) == count and count - sum(prev.values()) == fixed, "unexpected control outcome")
        groups[group] = grade.outcome(prev, {k: after[k] for k in prev}, [])
    require(len(added) == 31, "unexpected extra test count")
    return dict(sha256=checksum, methods=len(added), groups=groups)


def measure(siblings, row, folder):
    repo = siblings / row["project"]
    ticket, files, (_, tests, mode, _) = runs.load(siblings, row)
    test, = row["tests"]
    require(mode == "unittest", "unexpected framework")
    asked, saved = folder / "asked", folder / "saved"
    common = ["--revision", row["parent"], "--repair", "--trial-budget", str(runs.BUDGET),
              "--repair-records", "--repair-suite", test, "--json"]
    first = record_checks.cli(repo, row, *common, "--ticket", ticket, "--save-session", str(asked))
    require(not grade.patch(files, first) and first["trials"] == 0, "expected an unanswered rule")
    question, = [n["attrs"] for n in first["native_graph"]["nodes"] if n["type"] == "CodeRecordQuestion"]
    require(question["uses"] == "6" and question["detail"] == DETAIL, "unexpected question")
    original = sha(asked.read_bytes())
    answer = record_checks.cli(repo, row, *common, "--load-session", str(asked), "--save-session", str(saved),
                               "--clarify", str(first["request_id"]), "--detail", DETAIL)
    require(answer["clarifies"] == first["request_id"] and sha(asked.read_bytes()) == original, "lost question")
    record_checks.observations(first, row)
    observations = record_checks.observations(answer, row)
    change = grade.patch(files, answer)
    require(change and change["path"] == row["source"] and change["after"] == row["reference_sha256"]
            and change["updated"] == version(repo, REVISION, row["source"])
            and answer["trials"] == 2, "unexpected coordinated edit")
    proof, = [n["attrs"] for n in answer["native_graph"]["nodes"] if n["type"] == "CodeRecordLink"]
    checkpoint = sha(saved.read_bytes())
    parent, verified = record_checks.recheck(repo, row, folder, saved, answer)
    controls = extras(folder, files, tests, saved, answer, parent, row)
    require(sha(saved.read_bytes()) == checkpoint, "overwrote original response")
    return dict(id=REVISION, first=runs.summary(first), question=question, detail=DETAIL,
                detail_bytes=len(DETAIL.encode()), answer=runs.summary(answer), proof=proof, matches=True,
                production_sha256=change["after"], verification=verified,
                extra=controls, runs=observations)


def repeat(siblings, selection, output):
    require(not output.exists() and sha(selection.read_bytes()) == record_checks.SELECTION,
            "use frozen selection and a fresh output")
    binary = sha(coding._ENGINE.read_bytes())
    row, = [r for r in runs.cases(selection) if r["id"] == REVISION]
    with tempfile.TemporaryDirectory() as tmp:
        result = measure(siblings, row, Path(tmp))
    require(binary == sha(coding._ENGINE.read_bytes()), "editor changed")
    return write(output, dict(schema="ocelot.sibling_history.links.v1", engine_sha256=binary,
                              selection_sha256=record_checks.SELECTION, budget=runs.BUDGET, inspected=True, **result))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--siblings", type=Path, required=True)
    parser.add_argument("--selection", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    print(repeat(args.siblings, args.selection, args.output))
