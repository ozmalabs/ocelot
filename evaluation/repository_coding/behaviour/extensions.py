"""Exercise option propagation against two later, inspected SDK changes."""
import argparse
from contextlib import closing
from pathlib import Path
import re
import tempfile

from domains import repository_coding as coding
from domains.repository_checks import corpus_id, sha
from ..repair.fixtures import write
from ..run import require
from ..transfer import grade, sibling_history as history, updates
from ..transfer.inputs import git, version
from . import sdk

LAYOUT = "python/ozma_sdk/ozmapack_layout.py"
BATCH = "python/ozma_sdk/ozmapack_checked_batch.py"
CHECKED = "a00f40af00eb55a93dfb92cd8f20779edd0c5819"
COPY = "5e89dc8cc18aae0616a452b5be924db4c20c425d"
ROUTES = {
    "edit": ("d15b11c985f6ad29bb63baa42ba02c26d01b22b3", CHECKED,
             "e80613b0fe4b77b83645d820a559f7ecb2268d216dc40c4884dc2866f183cea0",
             [sdk.API, LAYOUT, BATCH],
             ["checked_append", "checked_batch", "workspace_file_limit", "layouts"]),
    "copy": (CHECKED, COPY, "6dd0d353a3d18789aa7d6a36cbbf602d8bb0c085815edc06d0048355fb57ad3f",
             [sdk.API, sdk.DISK],
             ["snapshot_file_limit", "snapshot_estimate", "snapshot_readback", "workspace_file_limit", "layouts"]),
}


def fixture(repo, route):
    parent, revision, expected, modules, suites = ROUTES[route]
    require(git(repo, "rev-parse", revision + "^").strip() == parent, "wrong parent")
    files = updates.snapshot(repo, dict(parent=parent))
    require(corpus_id(files) == expected, "different package")
    ticket = updates.subject(repo, revision)
    published = {m: version(repo, revision, m) for m in modules}
    tests = {f"test_ozmapack_{key}.py": version(repo, revision, f"conformance/suites/python/test_ozmapack_{key}.py")
             for key in suites}
    identity = history.identity(files, tests, "unittest", "python", ticket)
    return files, ticket, published, tests, dict(identity, parent=parent, id=revision)


GUIDANCE = {
    "edit": ("Route max_file_bytes from Package.workspace via pack to checked_append "
             "checked_append_grouped_large checked_batch_relayout"),
    "copy": ('Route max_file_bytes from Package.workspace through snapshot to Volume.file using '
             '`{"exclude":["reflink","file limit does not support reflink"],'
             '"require":"file limit requires aligned snapshot"}`'),
}

ORDER = '''from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase, mock

from ozma_sdk import Package
from ozma_sdk import ozmapack_layout as layout
from ozma_sdk.ozmapack_dependencies import Pin


class Order(TestCase):
    def setUp(self):
        target = Path(self.enterContext(TemporaryDirectory())) / "items"
        self.pack = self.enterContext(Package.create(target, alignment=4096))
        with self.pack.workspace(expected=self.pack.head) as writer:
            version = writer.put("row", b"before", rep="raw", layout="paged")
        self.pin = Pin(self.pack.head, "row", "raw", version)

    def append(self, scope):
        layout.checked_append(self.pack, scope, self.pin, b"!", layout="paged", max_file_bytes=False)

    def test_check_before_inspection(self):
        with mock.patch.object(layout, "check_layout", side_effect=AssertionError("inspected first")):
            with self.assertRaisesRegex(ValueError, "^invalid file byte limit$"):
                self.append(self.pack.id)

    def test_scope_first_with_two_invalid_arguments(self):
        with self.assertRaisesRegex(ValueError, "^wrong package$"):
            self.append("0" * 64)
'''


def proposal(files, ticket, instruction, targets):
    answer = coding.discover(ticket, files, instructions=instruction)
    require(answer["status"] == "proposed" and answer["corpus_sha256"] == corpus_id(files),
            answer.get("reason") or "incorrect input snapshot")
    revisions = answer["revisions"]
    require(sorted(targets) == [r["path"] for r in revisions], "different module selection")
    sections = re.split(r"(?m)(?=^--- a/)", answer["patch"])
    require(sections[0] == "", "unexpected diff header")
    changes = {}
    for section, row in zip(sections[1:], revisions, strict=True):
        edit = grade.patch(files, {**answer, "patch": section, "revisions": [row]})
        changes[edit["path"]] = edit["updated"]
    local = {k: files[k] for k in targets}
    require(coding.propose(instruction, local)["patch"] == answer["patch"], "local binding failed")
    require(coding.discover(ticket, {**files, **changes}, instructions=instruction)["status"] == "already_satisfied",
            "cannot recognize the revised plan")
    graph = answer["native_graph"]
    rechecks = sum(e["type"] == "rechecks_option_use" for e in graph["edges"])
    require(rechecks or instruction == sdk.GUIDANCE, "no call obligations rechecked")
    return changes, dict(corpus_sha256=corpus_id(files), patch_sha256=sha(answer["patch"].encode()),
                         guidance_sha256=sha(instruction.encode()), bytes=len(instruction.encode()),
                         modules=sorted(changes), rechecked=rechecks, replayed=True)


def sequence(repo):
    """Use the original tree throughout. Never take production code from the later authors."""
    files = updates.snapshot(repo, dict(parent=sdk.PARENT))
    require(corpus_id(files) == sdk.CORPUS, "wrong sequence input")
    initial = files.copy()
    ticket = updates.subject(repo, sdk.CHANGE)
    patch, start = proposal(files, ticket, sdk.GUIDANCE, [sdk.API, sdk.DISK])
    files.update(patch)
    receipts = [start]
    for key in ("edit", "copy"):
        _, revision, _, modules, _ = ROUTES[key]
        patch, receipt = proposal(files, updates.subject(repo, revision), GUIDANCE[key], modules)
        files.update(patch)
        receipts.append(receipt)
    suites = [*dict.fromkeys([*ROUTES["edit"][4], *ROUTES["copy"][4], "stream_sparse", "file_growth"])]
    tests = {f"test_ozmapack_{k}.py": version(repo, COPY, f"conformance/suites/python/test_ozmapack_{k}.py")
             for k in suites}
    parent = sdk.measure(initial, tests)
    observed = sdk.measure(files, tests)
    published = {m: version(repo, COPY, m) for m in (sdk.API, sdk.DISK, LAYOUT, BATCH)}
    reference = sdk.measure({**initial, **published}, tests)
    require(observed == reference and parent.keys() == reference.keys() and len(parent) == 55
            and all(observed.values()) and len(parent) - sum(parent.values()) == 10,
            "workspace, wrapper and export sequence did not compose")
    return dict(steps=receipts, base=sdk.PARENT, target=COPY, suite_sha256=corpus_id(tests),
                changed=sorted(path for path in files if files[path] != initial[path]),
                checks=grade.outcome(parent, observed, []))


def faults(key, changes):
    """Break a single use in each variant, keeping the public signatures."""
    forward = "max_file_bytes=max_file_bytes"
    if key == "edit":
        for grouped, flag in [("simple", "False"), ("grouped", "True")]:
            before = f"max_edges, {flag},\n                           {forward}"
            yield f"no_{grouped}_argument", sdk.without(changes, LAYOUT, before, before.replace(forward, ""))
        for name, path in [("append", LAYOUT), ("batch", BATCH)]:
            yield f"no_{name}_check", sdk.without(changes, path, "pack._validate_max_file_bytes(max_file_bytes)", "pass")
            yield f"no_{name}_limit", sdk.without(changes, path, f", {forward}) as writer", ") as writer")
    else:
        yield "no_copy_argument", sdk.without(changes, sdk.API, forward, "max_file_bytes=None")
        yield "no_initializer_argument", sdk.without(changes, sdk.DISK, f", {forward})) as volume", ")) as volume")
        yield "no_initial_bound", sdk.without(changes, sdk.DISK, "self._check_end(self.end)", "pass")
        yield "no_numeric_check", sdk.without(
            changes, sdk.API,
            "            _require(type(max_file_bytes) is int and 0 <= max_file_bytes < 2**63, "
            "'invalid file byte limit')\n            _require(not reflink", "            _require(not reflink")
        yield "unsupported_layout", sdk.without(changes, sdk.API,
            "_require(alignment is not None or self.volume, 'file limit requires aligned snapshot')", "pass")
        yield "allow_physical_copy", sdk.without(changes, sdk.API,
            "_require(not reflink, 'file limit does not support reflink')", "pass")


def restart(repo, folder, key, ticket, receipt):
    parent, _, corpus, _, _ = ROUTES[key]

    def run(*args):
        return sdk.cli(repo, "--revision", parent, *args, expected_revision=parent)

    first, second = folder / "issue", folder / "plan"
    brief = run("--ticket", ticket, "--save-session", str(first))
    require(brief["status"] == "needs_clarification" and brief["corpus_sha256"] == corpus
            and not brief["patch"], "a subject unexpectedly sufficed")
    answer = run("--load-session", str(first), "--clarify", str(brief["request_id"]),
                 "--instruction", GUIDANCE[key], "--save-session", str(second))
    require(answer["status"] == "proposed" and answer["corpus_sha256"] == corpus
            and sha(answer["patch"].encode()) == receipt["patch_sha256"], "different CLI plan")
    return verify(repo, folder, key, answer, second)


def verify(repo, folder, key, answer, checkpoint):
    from substrate.world_adapter import WorldAdapter
    from substrate_rs import NodeID

    parent, revision, _, _, suites = ROUTES[key]
    paths = [f"conformance/suites/python/test_ozmapack_{name}.py" for name in suites]
    final, stored = folder / "result", folder / "answer.json"
    write(stored, answer)
    request = answer["request_id"]
    selection = [arg for path in paths for arg in ("--verify-suite", path)]
    report = sdk.cli(repo, "--load-session", str(checkpoint), "--record-checks", str(request),
                     "--python-root", "python", "--tests-at", revision, *selection,
                     "--proposal-json", str(stored), "--save-session", str(final), expected_revision=parent)
    require(report["status"] == "improved" and report["test_commit"] == revision
            and report["test_files"] == paths and not report["separated_tests"], "wrong test receipt")
    with closing(WorldAdapter.load(final)) as world:
        require(world.inner.has_edge(NodeID(request), "executed_verification", NodeID(report["comparison_id"])),
                "missing check evidence after restart")
    return tuple(history.results(report["observations"][kind]) for kind in ("parent", "candidate"))


def one_route(repo, key):
    files, ticket, reference, tests, meta = fixture(repo, key)
    changes, receipt = proposal(files, ticket, GUIDANCE[key], reference)
    with tempfile.TemporaryDirectory() as folder:
        parent, actual = restart(repo, Path(folder), key, ticket, receipt)
    author = sdk.measure({**files, **reference}, tests)
    require(actual == author and parent.keys() == actual.keys() and all(actual.values()), "different result")
    require((sum(parent.values()), len(parent)) == {"edit": (24, 27), "copy": (28, 30)}[key], "different tests")
    controls, extra = {}, {}
    if key == "edit":
        probe = {"test_order.py": ORDER}
        extra["sha256"] = corpus_id(probe)
        for label, patch in [("proposed", changes), ("published", reference)]:
            extra[label] = sdk.measure({**files, **patch}, probe)
    for name, broken in faults(key, changes):
        result = sdk.measure({**files, **broken}, tests)
        require(parent.keys() == result.keys(), "control changed the test inventory")
        answer = coding.discover(ticket, {**files, **broken}, instructions=GUIDANCE[key])
        require(answer["status"] == "needs_clarification" and not answer["patch"], f"accepted partial route {name}")
        controls[name] = dict(rejected_on_replay=True, **grade.outcome(parent, result, []))
        if name == "no_append_check":
            extra[name] = sdk.measure({**files, **broken}, probe)
    if extra:
        for label in ("proposed", "published", "no_append_check"):
            seen = extra[label]
            require(seen == {
                "test_order.Order.test_check_before_inspection": label != "no_append_check",
                "test_order.Order.test_scope_first_with_two_invalid_arguments": True,
            }, "changed priority of input checks or missing validation before inspection")
    changed = git(repo, "diff", "--name-only", meta["parent"], meta["id"]).splitlines()
    omitted = [path for path in changed if path not in changes]
    return dict(**meta, plan=receipt, checks=grade.outcome(parent, actual, []),
                reference=grade.outcome(parent, author, []), test_files=sorted(tests), controls=controls,
                additional=extra, omitted=omitted, ticket_alone="needs_clarification", retained_verification=True)


def run(siblings, output):
    require(not output.exists(), "choose a new output file")
    engine = sha(coding._ENGINE.read_bytes())
    repo = siblings / "ozma-sdk"
    examples = {route: one_route(repo, route) for route in ROUTES}
    combined = sequence(repo)
    require(sha(coding._ENGINE.read_bytes()) == engine, "editor changed during the run")
    return write(output, dict(schema="ocelot.behaviour.extensions.v1", engine_sha256=engine,
                              routes=examples, sequence=combined))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--siblings", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    print(run(args.siblings, args.output))
