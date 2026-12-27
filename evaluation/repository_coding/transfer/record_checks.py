"""Repeat all three inspected OzmaOS tasks with read access to the named test file."""
import argparse
from contextlib import closing
import json
from pathlib import Path
import subprocess
import sys
import tempfile

from domains import repository_coding as coding
from domains.repository_checks import sha, verify_proposal
from ..repair.fixtures import write
from ..run import require
from . import grade, sibling_history as history, sibling_runs as runs
from .inputs import digest, version

SELECTION = "2d32873f59d2e1075c1f4980661eef22d9a4c0f40a6bef6b952404659108b42c"
CHANGES = {
    "3f493b0b": ("configured_readback_marker", "self.item[FIELD].removeprefix('submit:process:')"),
    "ffebf8fd": ("observed", "'stopped'"),
}

# Written after seeing the changes. These use the same report builder.
# The old status is already a subtest in the upstream suite.
REVIEW = """import unittest
import test_validate_windows_service_scm_report as sample

FIELD = {field!r}

class Extra(unittest.TestCase):
    def setUp(self):
        self.report = sample.report()
        self.item = self.report['cases']['workload_resource_limits']

    def reject(self):
        with self.assertRaisesRegex(ValueError, 'workload_resource_limits'):
            sample.VALIDATOR.validate(self.report)

    def test_previous_form(self):
        old = {previous}
        self.assertNotEqual(old, self.item[FIELD])
        self.item[FIELD] = old
        self.reject()

    def test_distinct_process(self):
        self.item['service_pid_before'] = 1001
        sample.VALIDATOR.validate(self.report)

    def test_missing_field(self):
        del self.item[FIELD]
        self.reject()

    def test_extra_suffix(self):
        self.item[FIELD] += '!'
        self.reject()

    def test_unexpected_type(self):
        self.item[FIELD] = [self.item[FIELD]]
        self.reject()

    def test_different_store_revision(self):
        self.item['submit_store_revision'] += 1
        self.reject()
"""


def cli(repo, row, *args):
    command = [sys.executable, "-m", "scripts.ocelot_code", "--root", str(repo),
               "--python-root", row["python_root"], "--tests-at", row["id"], *args]
    proc = subprocess.run(command, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, timeout=runs.TIMEOUT)
    if proc.returncode not in (0, 2) or not proc.stdout:
        proc.check_returncode()
        raise RuntimeError("missing editor response")
    response = json.loads(proc.stdout)
    require(proc.returncode == (2 if response["status"] == "needs_clarification" else 0), "bad status")
    require(response["commit"] == row["parent"] and response["test_commit"] == row["id"]
            and response["separated_tests"] == response["test_files"] == row["tests"], "unexpected inputs")
    return response


def observations(response, row):
    require(response["corpus_sha256"] == row["corpus_sha256"] and response["files"] == row["files"],
            "production inventory changed")
    nodes = response["native_graph"]["nodes"]
    goal, = [n["attrs"] for n in nodes if n["type"] == "CodeRepairGoal"]
    trials = [n["attrs"] for n in nodes if n["type"] == "CodeRepairObservation"]
    require(goal["records_sha256"] == row["test_sha256"] and len(trials) == response["trials"] + 1
            and all(t["suite_sha256"] == row["suite_sha256"] and int(t["passed"]) + int(t["failed"]) == row["methods"]
                    for t in trials) and int(trials[0]["failed"]) == row["failures"], "search evidence changed")
    return [{k: t[k] for k in ("phase", "status", "passed", "failed")} for t in trials]


def recheck(repo, row, folder, saved, response):
    test, = row["tests"]
    proposal = folder / "proposal.json"
    write(proposal, response)
    report = cli(repo, row, "--load-session", str(saved), "--record-checks", str(response["request_id"]),
                 "--proposal-json", str(proposal), "--verify-suite", test, "--save-session", str(folder / "verified"))
    parent, candidate = (history.results(report["observations"][k]) for k in ("parent", "candidate"))
    require(digest(parent) == row["outcomes_sha256"] and report["status"] == "improved"
            and parent.keys() == candidate.keys() and all(candidate.values()), "upstream review failed")
    return parent, grade.outcome(parent, candidate, parent)


def variations(folder, saved, row, files, tests, response, original, module, text):
    from substrate.world_adapter import WorldAdapter

    name, = tests
    fixture = folder / name
    fixture.write_bytes(tests[name].encode())
    extra = folder / module
    extra.write_text(text)
    with closing(WorldAdapter.load(saved)) as world:
        report = verify_proposal(world, response["request_id"], response, files,
                                 suite_files=[fixture, extra], python_root=row["python_root"])
    parent, candidate = (history.results(report["observations"][k]) for k in ("parent", "candidate"))
    require(all(parent[k] == v for k, v in original.items()) and parent.keys() == candidate.keys()
            and all(candidate.values()), "extra checks did not preserve the upstream result")
    return {k: v for k, v in parent.items() if k not in original}, candidate, sha(extra.read_bytes())


def check_extra(folder, saved, row, files, tests, response, original):
    key = row["id"][:8]
    field, previous = CHANGES[key]
    text = REVIEW.format(field=field, previous=previous)
    new, candidate, checksum = variations(folder, saved, row, files, tests, response, original, "record_review.py", text)
    previous_id = "record_review.Extra.test_previous_form"
    current_id = "record_review.Extra.test_distinct_process"
    require(len(new) == 6 and {k for k, v in new.items() if not v} == {previous_id, current_id},
            "unexpected extra review")
    # Report prior-value rejection separately on both tasks so a repeated
    # upstream subtest never contributes to the count of new variations.
    del new[previous_id]
    return dict(test_sha256=checksum, previous_rejected=candidate[previous_id],
                previous_already_tested=key == "ffebf8fd",
                variations=grade.outcome(new, {k: candidate[k] for k in new}, []))


def exercise(siblings, row, folder):
    repo = siblings / row["project"]
    ticket, files, (_, tests, mode, _) = runs.load(siblings, row)
    require(mode == "unittest", "unexpected framework")
    test, = row["tests"]
    saved = folder / "saved"
    response = cli(repo, row, "--ticket", ticket, "--revision", row["parent"], "--repair",
                   "--trial-budget", str(runs.BUDGET), "--repair-records", "--repair-suite", test,
                   "--json", "--save-session", str(saved))
    entry = dict(id=row["id"], **runs.summary(response), runs=observations(response, row))
    change = grade.patch(files, response)
    key = row["id"][:8]
    if key not in CHANGES:
        require(not change and response["status"] == "needs_clarification" and not response["trials"],
                "unexpected record match on a multi-edit task")
        return dict(**entry, reason=response["reason"])
    proof, = [n["attrs"] for n in response["native_graph"]["nodes"] if n["type"] == "CodeRecordMatch"]
    require(proof["field"] == CHANGES[key][0] and len(proof["agreements"].split(",")) == 9
            and change and change["path"] == row["source"] and response["trials"] == 2
            and change["after"] == row["reference_sha256"]
            and change["updated"] == version(repo, row["id"], row["source"]), "unexpected patch or proof")
    initial = sha(saved.read_bytes())
    parent, verified = recheck(repo, row, folder, saved, response)
    extra = check_extra(folder, saved, row, files, tests, response, parent)
    require(initial == sha(saved.read_bytes()), "lost original")
    return dict(**entry, proof=proof, production_sha256=change["after"], matches=True,
                verification=verified, extra=extra)


def repeat(siblings, selection, output):
    require(not output.exists() and sha(selection.read_bytes()) == SELECTION, "use frozen selection and fresh output")
    binary = sha(coding._ENGINE.read_bytes())
    cases = []
    for row in runs.cases(selection):
        if row["project"] == "ozmaos":
            with tempfile.TemporaryDirectory() as tmp:
                cases.append(exercise(siblings, row, Path(tmp)))
    require(len(cases) == 3 and sha(coding._ENGINE.read_bytes()) == binary, "incomplete run")
    return write(output, dict(schema="ocelot.sibling_history.records.v1", engine_sha256=binary,
                              selection_sha256=SELECTION, budget=runs.BUDGET, inspected=True, cases=cases))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--siblings", type=Path, required=True)
    parser.add_argument("--selection", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    print(repeat(args.siblings, args.selection, args.output))
