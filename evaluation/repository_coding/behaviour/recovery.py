"""Retry two opened SDK cases with the subject and observed keyword errors.

Neither a declaration, a file nor a route is provided to repair. For the
writer case a second process supplies the policy after an explicit question.
The previous guided patches are comparison targets only.
"""
import argparse
from pathlib import Path
import tempfile

from domains import repository_coding as coding
from domains.repository_checks import corpus_id, sha
from ..repair.fixtures import write
from ..run import require
from ..transfer import grade
from . import extensions, sdk

POLICY = ('Policy `{"exclude":["reflink","file limit does not support reflink"],'
          '"require":"file limit requires aligned snapshot"}`')

COPY_CHECKS = '''from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

from ozma_sdk import Package


class Export(TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(TemporaryDirectory()))
        self.pack = self.enterContext(Package.create(self.root / "data", alignment=4096))
        self.dst = self.root / "target"

    def test_first_error(self):
        with self.pack.workspace(expected=self.pack.head) as work:
            work.put("row", b"written")
            with self.assertRaisesRegex(ValueError, "^active transaction$"):
                self.pack.snapshot(self.dst, reflink=True, max_file_bytes=False)
        with self.assertRaisesRegex(ValueError, "^invalid file byte limit$"):
            self.pack.snapshot(self.dst, reflink=True, max_file_bytes=False)
        self.assertFalse(self.dst.exists())

    def test_retry_after_failed_empty_copy(self):
        old = self.pack.head
        with self.assertRaisesRegex(ValueError, "^file byte limit$"):
            self.pack.snapshot(self.dst, max_file_bytes=0)
        self.assertFalse(self.dst.exists())
        self.assertEqual(self.pack.head, old)
        self.pack.snapshot(self.dst, max_file_bytes=2**63 - 1)
        with Package.open(self.dst) as check:
            check.verify(expected=old)
'''


def recover(repo, key, folder):
    files, ticket, reference, tests, meta = extensions.fixture(repo, key)
    parent, revision, corpus, modules, _ = extensions.ROUTES[key]
    paths = [f"conformance/suites/python/{name}" for name in tests]
    inputs = [arg for path in paths for arg in ("--repair-suite", path)]
    session = folder / "initial"

    def run(*args):
        return sdk.cli(repo, "--revision", parent, "--repair", "--repair-routes", "--trial-budget", "3",
                       "--python-root", "python", "--tests-at", revision, *inputs, *args, expected_revision=parent)

    answer = run("--ticket", ticket, "--save-session", str(session))
    first_status, detail = answer["status"], ""
    if key == "copy":
        require(first_status == "needs_clarification" and not answer["patch"] and "Policy" in answer["reason"]
                and answer["trials"] == 0, "expected an unanswered policy decision")
        request = answer["request_id"]
        detail = POLICY
        session = folder / "answered"
        answer = run("--clarify", str(request), "--load-session", str(folder / "initial"),
                     "--detail", detail, "--save-session", str(session))
        require(answer["clarifies"] == request, "wrong prior request")
    require(answer["status"] == "proposed" and answer["corpus_sha256"] == corpus
            and answer["test_commit"] == revision and answer["test_files"] == paths
            and answer["public_checks"] == "improved_twice", "wrong route repair or scope")
    graph = answer["native_graph"]
    trials = [n["attrs"] for n in graph["nodes"] if n["type"] == "CodeRepairObservation"]
    require([n["status"] for n in trials] == ["baseline"] + ["incomplete"] * (key == "edit") + ["improved"] * 2,
            "unexpected trial sequence")
    require(len({n["trial"] for n in trials}) == len(trials) == answer["trials"] + 1, "reused observation")
    entries = [n["attrs"]["name"] for n in graph["nodes"] if n["type"] == "CodeRejectedCaller"]
    require(sum(e["type"] == "implements_repair" for e in graph["edges"]) == len(modules)
            and sum(e["type"] == "answers_rejection" for e in graph["edges"]) == len(entries)
            and sum(e["type"] == "public_observation" for e in graph["edges"]) == 2,
            "proposal lost joint evidence")
    # No comparisons with the guided patch or reference before the answer.
    changes, guided = extensions.proposal(files, ticket, extensions.GUIDANCE[key], reference)
    require(guided["patch_sha256"] == sha(answer["patch"].encode()) and
            trials[-2]["sha256"] == trials[-1]["sha256"] == corpus_id(changes),
            "expected the same patch and measurements as the guided example")
    before, after = extensions.verify(repo, folder, key, answer, session)
    require(all(after.values()) and after == sdk.measure({**files, **reference}, tests), "wrong verified behavior")
    extra = {"test_extra.py": extensions.ORDER if key == "edit" else COPY_CHECKS}
    challenge = {label: sdk.measure({**files, **edits}, extra) for label, edits in
                 [("parent", {}), ("proposed", changes), ("published", reference)]}
    require(challenge["proposed"] == challenge["published"] and all(challenge["published"].values())
            and not any(challenge["parent"].values()), f"different additional behavior {challenge}")
    return dict(meta, ticket=ticket, first_status=first_status, additional_bytes=len(detail.encode()),
                prior_guidance_bytes=len(extensions.GUIDANCE[key].encode()), rejected=entries,
                same_patch_as_guided=True, patch_sha256=guided["patch_sha256"],
                observations=[{k: v for k, v in row.items() if k != "trial"} for row in trials],
                verified_after_restart=grade.outcome(before, after, before),
                additional_sha256=corpus_id(extra), additional=challenge)


def run(siblings, output):
    require(not output.exists(), "choose a fresh output")
    engine = sha(coding._ENGINE.read_bytes())
    summary = {}
    for key in extensions.ROUTES:
        with tempfile.TemporaryDirectory() as folder:
            summary[key] = recover(siblings / "ozma-sdk", key, Path(folder))
    require(sha(coding._ENGINE.read_bytes()) == engine, "editor changed during the run")
    return write(output, dict(schema="ocelot.behaviour.recovery.v1", engine_sha256=engine, cases=summary))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--siblings", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    print(run(args.siblings, args.output))
