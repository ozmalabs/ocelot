"""Recover a full-history extremum in a known SDK case. Verify a later test after restart."""
import argparse
from pathlib import Path
import tempfile

from domains import repository_coding as coding
from domains.repository_checks import corpus_id, sha
from ..repair.fixtures import write
from ..run import require
from ..transfer import grade, sibling_history as history, updates
from ..transfer.inputs import git, version
from . import sdk

PARENT = "c9a28bf2b957c46a95a7bb396c294e90bbd16294"
REVISION = "1b5ae95b44a02f27d8b3aa98bd23bc2f89487018"
LATER = "f2a1d5615802fe67c6188db119092d7d4c4ddb9c"
SOURCE = "python/ozma_sdk/ozmapack_aligned_output.py"
TEST = "conformance/suites/python/test_ozmapack_aligned_output.py"
CORPUS = "f4437f796430225f11ffc32acea597c04d87bc7daf7e372f9fc269fc235ec019"


def diagnose(repo, folder, files, ticket):
    session = folder / "diagnosed"
    answer = sdk.cli(repo, "--revision", PARENT, "--ticket", ticket, "--python-root", "python",
                     "--repair", "--repair-records", "--trial-budget", "2", "--tests-at", REVISION,
                     "--repair-suite", TEST, "--save-session", str(session), expected_revision=PARENT)
    require(answer["status"] == "proposed" and answer["corpus_sha256"] == CORPUS
            and answer["trials"] == 2 and answer["test_commit"] == REVISION
            and answer["test_files"] == [TEST], "expected two observations of a proposal")
    graph = answer["native_graph"]
    require(sum(edge["type"] == "checked_against" for edge in graph["edges"]) == 2, "missing return binding")
    candidate, = [n["attrs"] for n in graph["nodes"] if n["type"] == "CodeRepairCandidate"]
    require(candidate["operation"] == "track_extremum", "wrong operation")
    command = candidate["replacement"]
    revision = grade.patch(files, answer)
    require(revision["path"] == SOURCE, "wrong changed file")
    change = {SOURCE: revision["updated"]}
    require(coding.discover(ticket, files, instructions=command)["patch"] == answer["patch"]
            and coding.propose(command, change)["status"] == "already_satisfied", "unstable inferred plan")
    stored = folder / "answer.json"
    write(stored, answer)
    verification = sdk.cli(repo, "--record-checks", str(answer["request_id"]), "--proposal-json", str(stored),
                           "--load-session", str(session), "--save-session", str(folder / "verified"),
                           "--tests-at", LATER, "--verify-suite", TEST,
                           "--python-root", "python", expected_revision=PARENT)
    require(verification["test_commit"] == LATER and verification["test_files"] == [TEST]
            and verification["status"] == "improved", "expected a separate verification on the later tests")
    parent, actual = (history.results(verification["observations"][k]) for k in ("parent", "candidate"))
    return change, command, parent, actual, sha(answer["patch"].encode())


def run(siblings, output):
    require(not output.exists(), "choose a fresh output")
    engine = sha(coding._ENGINE.read_bytes())
    repo = siblings / "ozma-sdk"
    require(git(repo, "rev-parse", REVISION + "^").strip() == PARENT, "wrong parent")
    files = updates.snapshot(repo, dict(parent=PARENT))
    require(corpus_id(files) == CORPUS, "wrong sources")
    ticket = updates.subject(repo, REVISION)
    with tempfile.TemporaryDirectory() as tmp:
        changes, instruction, parent, actual, patch = diagnose(repo, Path(tmp), files, ticket)
    tests = {Path(TEST).name: version(repo, REVISION, TEST)}
    later = {Path(TEST).name: version(repo, LATER, TEST)}
    exposed = sdk.measure(files, tests)
    require(len(exposed) == 11 and sum(exposed.values()) == 10 and len(parent) == 12
            and {name: parent[name] for name in exposed} == exposed and sum(parent.values()) == 10,
            "unexpected later inventory or outcomes")
    reference = {SOURCE: version(repo, REVISION, SOURCE)}
    published = sdk.measure({**files, **reference}, later)
    require(actual == published and all(actual.values()), "different result on later tests")
    controls = {}
    for name, old, new in [
        ("ignore_initial", "minimum_file_bytes = length", "minimum_file_bytes = 0"),
        ("replace_equal", "end > minimum_file_bytes", "end >= minimum_file_bytes"),
        ("stop_at_refusal", "if end > minimum_file_bytes:", "if refusal is None and end > minimum_file_bytes:"),
        ("shift_position", "peak_edit = i", "peak_edit = i - 1"),
        ("omit_position", ", peak_edit=peak_edit)", ")"),
    ]:
        broken = sdk.without(changes, SOURCE, old, new)
        result = sdk.measure({**files, **broken}, later)
        replay = coding.propose(instruction, broken)
        require(replay["status"] == "needs_clarification" and not replay["patch"], "accepted incomplete calculation")
        controls[name] = dict(withheld_on_replay=True, **grade.outcome(parent, result, exposed))
    meta = history.identity(files, tests, "unittest", "python", ticket)
    require(sha(coding._ENGINE.read_bytes()) == engine, "editor changed during the run")
    return write(output, dict(schema="ocelot.behaviour.peak.v1", engine_sha256=engine, **meta,
                              ticket=ticket, parent=PARENT, id=REVISION, verification=LATER,
                              later_tests_sha256=corpus_id(later), recovered=instruction, patch_sha256=patch,
                              agreement=grade.agreement(changes, reference), controls=controls,
                              verified_after_restart=grade.outcome(parent, actual, exposed)))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--siblings", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    print(run(args.siblings, args.output))
