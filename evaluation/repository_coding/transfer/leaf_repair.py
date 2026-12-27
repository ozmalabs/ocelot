"""Try to recover the reviewed SDK change from its subject, a failing check and a control."""
import argparse
import json
from pathlib import Path
import tempfile

from domains import repository_coding as coding
from domains.repository_checks import corpus_id, python_view, sha
from ..repair.fixtures import write
from ..run import require
from . import grade, leaf_summary as trial, modules, sibling_history as history, updates
from .inputs import version

GUIDED = "633753042041d786ea086c8f39c9f339b4f3e9bf356118cdf9bb1b43cc3cce6a"


def facts(reply, kind):
    return [n["attrs"] for n in reply["native_graph"]["nodes"] if n["type"] == kind]


def observations(reply, records, suite, examples):
    goal, = facts(reply, "CodeRepairGoal")
    require(goal.get("records_sha256") == (examples if records else None)
            and goal["budget"] == "2" and goal["suite_sha256"] == suite, "different repair conditions")
    runs = facts(reply, "CodeRepairObservation")
    require(len(runs) == reply["trials"] + 1 and all(
        r["suite_sha256"] == suite and int(r["passed"]) + int(r["failed"]) == 12 for r in runs),
        "incomplete or different suite")
    require((runs[0]["passed"], runs[0]["failed"]) == ("8", "4"), "parent did not reproduce the problem")
    return dict(status=reply["status"], public_checks=reply["public_checks"], trials=reply["trials"],
                runs=[{k: r[k] for k in ("phase", "status", "passed", "failed")} for r in runs])


def run(siblings, output, previous=None):
    require(not output.exists(), "use a fresh output")
    repo = siblings / "ozma-sdk"
    row = trial.selection()
    test, = row["tests"]
    path, = row["source"]
    paths = [trial.SDK_ROOT + trial.LAYOUTS, test]
    files = updates.snapshot(repo, row)
    tests = {Path(p).name: version(repo, row["id"], p) for p in paths}
    ticket = updates.subject(repo, row["id"])
    engine, corpus, examples = sha(coding._ENGINE.read_bytes()), corpus_id(files), corpus_id(tests)
    controls = {}
    for label, editor, records in [("without_test_text", coding._ENGINE, False), ("previous", previous, True)]:
        if editor is None:
            continue
        digest = sha(editor.read_bytes())
        with history.observe(files, tests, "unittest", "python", records=records) as checks:
            answer = coding._repair(editor, ticket, files, checks=checks, budget=2, timeout=120)
            suite = checks.suite_sha256
        require(answer["corpus_sha256"] == corpus and not answer["patch"] and not answer["revisions"]
                and answer["status"] == "needs_clarification" and digest == sha(editor.read_bytes()),
                "changed control result or binary")
        controls[label] = dict(reason=answer["reason"], engine_sha256=digest,
                               **observations(answer, records, suite, examples))
    with tempfile.TemporaryDirectory() as folder:
        saved, proposal, verified = [Path(folder) / name for name in ("session", "proposal.json", "verified")]
        reply = modules.cli(repo, paths, "--repair-suite", "--ticket", ticket, "--revision", row["parent"],
                            "--repair", "--repair-records", "--tests-at", row["id"], "--trial-budget", "2",
                            "--save-session", saved, "--json")
        result = observations(reply, True, suite, examples)
        require(reply["trials"] == 2 and reply["public_checks"] == "improved_twice"
                and reply["corpus_sha256"] == corpus and reply["commit"] == row["parent"]
                and reply["test_commit"] == row["id"] and reply["test_files"] == paths
                and not reply["separated_tests"], "wrong source, suite or outcome")
        change = grade.patch(files, reply)
        require(change and change["path"] == path, "missing production change")
        binding, = facts(reply, "CodeRecordSummary")
        site, = facts(reply, "CodeRepairSite")
        require(site["path"] == path and site["failing_checks"] == binding["failures"] == "4"
                and site["failure_frames"] == "0", "incomplete coverage of the factory return")
        original = sha(saved.read_bytes())
        write(proposal, reply)
        proof = modules.cli(repo, paths, "--verify-suite", "--load-session", saved, "--record-checks",
                            str(reply["request_id"]), "--proposal-json", proposal,
                            "--tests-at", row["id"], "--save-session", verified)
        require(proof["commit"] == row["parent"] and proof["test_commit"] == row["id"]
                and proof["test_files"] == paths and not proof["separated_tests"] and verified.is_file()
                and sha(saved.read_bytes()) == original, "verification pins changed")
    checks = proof["observations"]
    verified = trial.compare(checks["parent"], checks["candidate"])
    # Verification stages an already rooted guest and binds its import
    # prefix in the outer receipt together with the corpus and tests.
    with history.observe(python_view(files, "python"), tests, "unittest", ".") as guest:
        verified_suite = sha(json.dumps([corpus, "python/", examples, guest.suite_sha256]).encode())
    require(proof["status"] == "improved" and checks["parent"]["suite_sha256"] == verified_suite
            and checks["candidate"]["suite_sha256"] == verified_suite
            and checks["parent"]["sources"] == {path: change["before"]}
            and checks["candidate"]["sources"] == {path: change["after"]}
            and verified["preserved"] == 8 and verified["fixed"] == 4 and verified["all_passed"],
            "verification disagreed with the trial")
    # Only after reopening and verifying the result, check it against the
    # earlier guided solution and run the other tests in a new guest.
    raw = trial.PROTOCOL.with_name("leaf-cost.json").read_bytes()
    require(sha(raw) == GUIDED, "use the recorded interval proposal")
    guided = json.loads(raw)
    patch = sha(reply["patch"].encode())
    require(change["after"] == guided["production_sha256"] and patch == guided["patch_sha256"]
            and sha(binding["instruction"].encode()) == guided["instruction_sha256"],
            "the editor did not recover the same plan and implementation")
    wider = trial.observe(repo, row, files, change)
    require(wider == guided["candidate"] and engine == sha(coding._ENGINE.read_bytes()),
            "wider results or editor changed")
    print("Recovered the guided patch.", verified["methods"], "checks confirmed after restart,",
          wider["checks"]["methods"], "passed in the wider suite.")
    return write(output, dict(schema="ocelot.transfer.record_summary.v1", engine_sha256=engine,
                              selection_sha256=trial.REVIEW, guided_sha256=GUIDED, id=row["id"], parent=row["parent"],
                              corpus_sha256=corpus, ticket_sha256=sha(ticket.encode()), tests=paths,
                              examples_sha256=examples, suite_sha256=suite, trial_budget=2, controls=controls,
                              binding=binding, site=site, patch_sha256=patch, production_sha256=change["after"],
                              repair=result, verified=verified, verified_suite_sha256=verified_suite, wider=wider))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--siblings", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--previous-editor", type=Path, help="also run an older local editor with the same test text")
    args = parser.parse_args()
    print(run(args.siblings, args.output, args.previous_editor))
