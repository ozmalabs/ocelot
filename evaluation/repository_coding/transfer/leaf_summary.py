"""Check a guided summary on the SDK parent. Open the reference in a separate invocation."""
import argparse
import json
from pathlib import Path
import tempfile

from domains import repository_coding as coding
from domains.repository_checks import corpus_id, sha
from ..repair.fixtures import write
from ..run import require
from . import grade, method_checks, modules, sibling_history as history, supervision, updates
from .guidance_checks import LAYOUTS, SDK_ROOT
from .inputs import version

PROTOCOL = supervision.REPORTS / "worked" / "seven-review.json"
REVIEW = "6981d1280863c1c9cd9ea597424e1c18dfea5e1a39e79b84df2a46555f7cbaf4"
PLAN = Path(__file__).with_name("leaf-summary.txt")
CASES = PLAN.with_name("leaf_cases.py")
ESTIMATES = "test_ozmapack_sparse_estimate.py"
OLDER = ("grouped_sparse", "mixed_sparse_transaction", "sparse", "sparse_duplicate", "sparse_reopen", "stream_sparse")


def selection():
    data = PROTOCOL.read_bytes()
    require(sha(data) == REVIEW, "use the archived SDK selection")
    return json.loads(data)["selected"]["ozma-sdk"]


def compare(parent, candidate):
    before, after = history.results(parent), history.results(candidate)
    return dict(methods=len(before), failed_before=[n for n, v in before.items() if not v],
                failed_after=[n for n, v in after.items() if not v], **grade.outcome(before, after, list(before)))


def verify(repo, row, ticket, answer, plan=PLAN):
    test, = row["tests"]
    paths = [SDK_ROOT + LAYOUTS, SDK_ROOT + ESTIMATES, test]
    with tempfile.TemporaryDirectory() as folder:
        saved, proposal, verified = [Path(folder) / name for name in ("first", "proposal.json", "verified")]
        reply = method_checks.cli(repo, "--revision", row["parent"], "--ticket", ticket,
                                  "--instructions-file", str(plan), "--save-session", saved, "--json")
        require(reply["patch"] == answer["patch"] and reply["corpus_sha256"] == answer["corpus_sha256"],
                "session did not reproduce the preview")
        original = sha(saved.read_bytes())
        write(proposal, reply)
        proof = modules.cli(repo, paths, "--verify-suite", "--load-session", saved, "--record-checks",
                            str(reply["request_id"]), "--proposal-json", proposal,
                            "--tests-at", row["id"], "--save-session", verified)
        require(proof["commit"] == row["parent"] and proof["test_commit"] == row["id"]
                and proof["test_files"] == paths and not proof["separated_tests"]
                and verified.is_file() and sha(saved.read_bytes()) == original, "verification pins changed")
        checked = proof["observations"]
        return dict(status=proof["status"], suite_sha256=checked["parent"]["suite_sha256"],
                    checks=compare(checked["parent"], checked["candidate"]))


def observe(repo, row, files, revision):
    # All code comes from the parent except the one replacement. Only
    # the new leaf test module comes from the selected commit.
    test, = row["tests"]
    names = [LAYOUTS, ESTIMATES, *(f"test_ozmapack_{name}.py" for name in OLDER)]
    tests = {name: version(repo, row["parent"], SDK_ROOT + name) for name in names}
    tests[Path(test).name] = version(repo, row["id"], test)
    tests["test_leaf_cases.py"] = CASES.read_text()
    with history.observe(files, tests, "unittest", "python") as checks:
        result = compare(checks.measure(), checks.measure(revision))
        return dict(suite_sha256=checks.suite_sha256, checks=result)


def run(siblings, output, reference=None):
    require(not output.exists(), "use a fresh output")
    row = selection()
    repo = siblings / "ozma-sdk"
    path, = row["source"]
    files = updates.snapshot(repo, row)
    ticket = updates.subject(repo, row["id"])
    plan = PLAN.read_text()
    engine = sha(coding._ENGINE.read_bytes())
    answer = coding.discover(ticket, files, instructions=plan)
    change = grade.patch(files, answer)
    require(change and change["path"] == path and answer["corpus_sha256"] == corpus_id(files),
            "expected an edit to the selected source")
    again = coding.discover(ticket, {**files, path: change["updated"]}, instructions=plan)
    require(again["status"] == "already_satisfied" and not again["patch"], "unstable proposal")
    pins = dict(selection_sha256=REVIEW, id=row["id"], parent=row["parent"], corpus_sha256=answer["corpus_sha256"],
                instruction_sha256=sha(plan.encode()), instruction_bytes=len(plan.encode()), cases_sha256=sha(CASES.read_bytes()),
                production_sha256=change["after"], patch_sha256=sha(answer["patch"].encode()), second_pass=again["status"])
    if reference is None:
        saved = verify(repo, row, ticket, answer)
        actual = observe(repo, row, files, change)
        result = dict(schema="ocelot.transfer.loop_summary.v1", saved=saved, candidate=actual)
    else:
        raw = reference.read_bytes()
        previous = json.loads(raw)
        require(previous["schema"] == "ocelot.transfer.loop_summary.v1"
                and all(previous[k] == v for k, v in pins.items()), "proposal differs from the recorded one")
        text = version(repo, row["id"], path)
        original = dict(path=path, before=change["before"], after=sha(text.encode()), updated=text)
        actual = observe(repo, row, files, original)
        require(actual["suite_sha256"] == previous["candidate"]["suite_sha256"], "changed observation suite")
        result = dict(schema="ocelot.transfer.loop_reference.v1", proposal_sha256=sha(raw),
                      reference_sha256=original["after"], identical=change["updated"] == text,
                      same_results=previous["candidate"] == actual, reference=actual)
    require(sha(coding._ENGINE.read_bytes()) == engine, "editor changed during checks")
    print(result["schema"], actual["checks"]["methods"], "methods,", actual["checks"]["fixed"],
          "fixed, still failing", actual["checks"]["failed_after"])
    return write(output, dict(engine_sha256=engine, **pins, **result))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--siblings", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--reference", type=Path, metavar="PRIOR_REPORT", help="compare with upstream after checking a proposal")
    args = parser.parse_args()
    print(run(args.siblings, args.output, args.reference))
