"""Rehearse the guided two-module SDK change from read-only Git objects."""
import argparse
from contextlib import closing
import json
from pathlib import Path
import re
import subprocess
import sys
import tempfile

from domains import repository_coding as coding
from domains.repository_checks import corpus_id, sha
from ..repair.fixtures import write
from ..run import require
from ..transfer import grade, sibling_history as history, updates
from ..transfer.inputs import digest, git, version

PARENT = "5a5bf6572bfb0e44406724ae80eb81815c79d296"
CHANGE = "8754bc42a75b482a181669777b548e7ccc15c23a"
CORPUS = "15bf327eb52ef2049bf099f68e40cb7c9401e2ba5f0fa94b5c851ab157a51540"
API = "python/ozma_sdk/ozmapack.py"
DISK = "python/ozma_sdk/ozmapack_disk.py"
TESTS = [f"conformance/suites/python/test_ozmapack_{suite}.py" for suite in
         ("workspace_file_limit", "layouts", "new_store_limits", "file_growth", "stream_sparse")]
GUIDANCE = ('Cap Volume.file with max_file_bytes during Package.workspace using `{"bits":63,'
            '"invalid":"invalid file byte limit","unavailable":"file limit requires aligned package",'
            '"exceeded":"file byte limit","deny":[["import_range","physical import disabled by file limit"]],'
            '"readers":["clone_range"]}`')
EXTRA = '''from pathlib import Path
import tempfile
import unittest

from ozma_sdk import Package


class Probe(unittest.TestCase):
    def setUp(self):
        tmp = self.enterContext(tempfile.TemporaryDirectory())
        self.path = Path(tmp) / "original"
        self.pack = self.enterContext(Package.create(self.path, alignment=4096))
        self.start = self.path.stat().st_size
        self.head = self.pack.head

    def session(self, limit):
        return self.pack.workspace(expected=self.head, max_file_bytes=limit)

    def test_empty_and_abort(self):
        with self.assertRaisesRegex(RuntimeError, "abort"), self.session(self.start):
            volume = self.pack.volume
            volume.cursor += 8192
            volume.write(b"")
            raise RuntimeError("abort")
        self.assertEqual(self.start, self.path.stat().st_size)
        self.assertEqual(self.head, self.pack.head)
        self.assertIsNone(self.pack.volume._max_file_bytes)

    def test_upper_boundary_and_retry(self):
        self.assertRaisesRegex(ValueError, "file byte limit", self.session(self.start-1).__enter__)
        self.assertIsNone(self.pack.volume._max_file_bytes)
        with self.session(2**63-1) as work:
            work.put("entry", b"value")
        self.assertIsNone(self.pack.volume._max_file_bytes)
        self.assertEqual(self.pack.resolve("entry").read(0, 5), b"value")

    def test_invalid_before_mutation(self):
        class Derived(int):
            pass
        for cap in (False, Derived(1000000), -1, 2**63, 4.5):
            with self.assertRaisesRegex(ValueError, "invalid file byte limit"), self.session(cap):
                self.fail("unexpected entry")
        self.assertEqual(self.start, self.path.stat().st_size)
        self.assertEqual(self.head, self.pack.head)
'''
# An extra writer-level experiment. The published API uses bytes. This
# challenges proposed code with a wider item rather than claiming it is
# a regression in the sibling project.
BUFFER = '''
    def test_byte_count_not_items(self):
        offset = (self.start + 4095) // 4096 * 4096
        with self.assertRaisesRegex(ValueError, "^file byte limit$"), self.session(offset+1):
            self.pack.volume.write(memoryview(b"1234").cast("I"))
        self.assertEqual(self.start, self.path.stat().st_size)
'''


def cli(repo, *args, expected_revision=PARENT):
    proc = subprocess.run([sys.executable, "-m", "scripts.ocelot_code", "--root", str(repo), "--json", *args],
                          stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, timeout=120)
    if proc.returncode not in (0, 2) or not proc.stdout:
        proc.check_returncode()
        raise RuntimeError("empty editor response")
    row = json.loads(proc.stdout)
    require(proc.returncode == (2 if row["status"] == "needs_clarification" else 0)
            and row["commit"] == expected_revision, "unexpected editor status or source revision")
    return row


def patched(files, answer):
    sections = re.split(r"(?m)(?=^--- a/)", answer["patch"])
    require(sections[0] == "" and len(sections) == 3, "expected a two-file patch")
    changes = {}
    for section, row in zip(sections[1:], answer["revisions"], strict=True):
        revision = grade.patch(files, {**answer, "patch": section, "revisions": [row]})
        changes[revision["path"]] = revision["updated"]
    require(set(changes) == {API, DISK}, "incorrect scope")
    return changes


def restart(repo, folder, ticket, files):
    from substrate.world_adapter import WorldAdapter

    first, proposal, verified = (folder / name for name in ("first", "proposal", "verified"))
    brief = cli(repo, "--ticket", ticket, "--revision", PARENT, "--save-session", str(first))
    require(brief["status"] == "needs_clarification" and brief["corpus_sha256"] == CORPUS
            and not grade.patch(files, brief), "unexpected subject-only result")
    reply = cli(repo, "--revision", PARENT, "--load-session", str(first), "--clarify", str(brief["request_id"]),
                "--instruction", GUIDANCE, "--save-session", str(proposal))
    require(reply["status"] == "proposed" and reply["corpus_sha256"] == CORPUS
            and reply["files"] == len(files), reply.get("reason") or "wrong proposal")
    changes = patched(files, reply)
    request = reply["request_id"]
    with closing(WorldAdapter.load(proposal)) as world:
        scope = {path: files[path] for path in changes}
        replay = world.replay_code_change(request, scope)
        require(patched(scope, replay) == changes, "plan changed on restart")
        require(world.replay_code_change(request, changes)["status"] == "already_satisfied", "non-idempotent plan")
    require(coding.discover(ticket, {**files, **changes}, instructions=GUIDANCE)["status"] == "already_satisfied",
            "repository replay failed")
    stored = folder / "proposal.json"
    write(stored, reply)
    selected = [arg for test in TESTS for arg in ("--verify-suite", test)]
    report = cli(repo, "--load-session", str(proposal), "--record-checks", str(request), "--python-root", "python",
                 "--tests-at", CHANGE, "--proposal-json", str(stored), *selected, "--save-session", str(verified))
    require(report["status"] == "improved" and report["test_commit"] == CHANGE and report["test_files"] == TESTS
            and not report["separated_tests"], "wrong check receipt")
    parent, actual = (history.results(report["observations"][k]) for k in ("parent", "candidate"))
    require(sum(parent.values()) == 27 and len(parent) == 32 and parent.keys() == actual.keys()
            and all(actual.values()), "different suite or failure")
    with closing(WorldAdapter.load(verified)) as world:
        from substrate_rs import NodeID
        require(world.inner.has_edge(NodeID(request), "executed_verification", NodeID(report["comparison_id"])),
                "missing verification after restart")
    graph = reply["native_graph"]
    uses = sorted((n["attrs"] for n in graph["nodes"] if n["type"] == "CodeFileUse"), key=lambda r: int(r["line"]))
    checked = [e for e in graph["edges"] if e["type"] == "rechecks_file_use"]
    require(len(checked) == 8 and len(uses) == 16, "incomplete writer coverage")
    return changes, parent, dict(ticket_alone=brief["status"], patch_sha256=sha(reply["patch"].encode()),
                                 files=sorted(changes), rechecked=len(checked), plan_replayed=True,
                                 retained_verification=True, checks=grade.outcome(parent, actual, []))


def measure(files, tests):
    with history.observe(files, tests, "unittest", "python") as checks:
        return history.results(checks.measure())


def without(changes, path, before, after):
    require(changes[path].count(before) == 1, "expected one fault location")
    return {**changes, path: changes[path].replace(before, after)}


def compare(files, changes, tests, published, parent):
    variants = {
        "reference": published, "api_only": {API: changes[API]}, "writer_only": {DISK: changes[DISK]},
        "no_forwarding": without(changes, API, "self.volume.begin(max_file_bytes)", "self.volume.begin()"),
        "exclusive_end": without(changes, DISK, "end > self._max_file_bytes", "end >= self._max_file_bytes"),
        "no_reset": without(changes, DISK, "        self._max_file_bytes = None\n        fcntl.flock", "        fcntl.flock"),
        "no_catalog_limit": without(changes, DISK, "self._check_file_end(self.file.tell() + n)", "pass"),
        "no_payload_limit": without(changes, DISK, "self._check_file_end(start + memoryview(raw).nbytes)", "pass"),
    }
    results = {}
    for name, edits in variants.items():
        outcome = measure({**files, **edits}, tests)
        require(parent.keys() == outcome.keys() and all(outcome.values()) == (name == "reference"),
                f"unexpected outcome for {name}")
        results[name] = grade.outcome(parent, outcome, [])
    extra = {}
    for name, edits in (("parent", {}), ("generated", changes), ("reference", published)):
        result = measure({**files, **edits}, {"test_probe.py": EXTRA + BUFFER})
        require(len(result) == 4 and sum(result.values()) == {"parent": 0, "generated": 4, "reference": 3}[name]
                and all(ok or case.endswith("test_byte_count_not_items") or name == "parent"
                        for case, ok in result.items()), f"extra check changed for {name}")
        extra[name] = result
    return dict(controls=results, extra=extra, extra_sha256=sha((EXTRA + BUFFER).encode()))


def run(siblings, output):
    require(not output.exists(), "choose a new output file")
    engine = sha(coding._ENGINE.read_bytes())
    repo = siblings / "ozma-sdk"
    require(git(repo, "rev-parse", CHANGE + "^").strip() == PARENT, "wrong parent")
    ticket = updates.subject(repo, CHANGE)
    files = updates.snapshot(repo, dict(parent=PARENT))
    require(corpus_id(files) == CORPUS and len(files) == 1052, "changed scope")
    with tempfile.TemporaryDirectory() as name:
        changes, parent, guided = restart(repo, Path(name), ticket, files)
    published = {k: version(repo, CHANGE, k) for k in changes}
    tests = {Path(k).name: version(repo, CHANGE, k) for k in TESTS}
    identity = history.identity(files, tests, "unittest", "python", ticket)
    results = compare(files, changes, tests, published, parent)
    require(sha(coding._ENGINE.read_bytes()) == engine, "editor changed during the run")
    return write(output, dict(schema="ocelot.behaviour.sdk.v1", engine_sha256=engine, parent=PARENT, change=CHANGE,
                              instruction_sha256=sha(GUIDANCE.encode()), instruction_bytes=len(GUIDANCE.encode()),
                              guided=guided, tests=TESTS, omitted=[TESTS[0], "spec/prose/ozmapack.md"],
                              reference_sha256=digest(published), edited_sha256=digest(changes), **identity, **results))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--siblings", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    print(run(args.siblings, args.output))
