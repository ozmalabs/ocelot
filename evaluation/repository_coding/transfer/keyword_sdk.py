"""Restore just one old SDK function, then check the proposed replacement."""
import argparse
from pathlib import Path
from tempfile import TemporaryDirectory

from ..repair.fixtures import write
from .inputs import digest, sha, version
from .keyword_history import BASIC, MORE, functions, teach
from .keyword_worker import attempt, outcomes


REVISION = "5e89dc8cc18aae0616a452b5be924db4c20c425d"
PARENT = "a00f40af00eb55a93dfb92cd8f20779edd0c5819"
MODULE = "ozma_sdk/ozmapack_disk.py"
SUPPORT = ("__init__", "ozmafs", "ozmapack", "ozmapack_codec", "delta_ledger")
CHECK = "test_ozmapack_snapshot_file_limit.py"
SUITE = """import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from ozma_sdk import Package
from ozma_sdk.ozmapack_disk import export


class Snapshot(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name)
        self.package = self.enterContext(Package.create(root / "source"))
        self.target = root / "snapshot"

    def test_old(self):
        export(self.package, self.target, 4096)
        self.assertTrue(self.target.is_file())

    def test_cap(self):
        with self.assertRaisesRegex(ValueError, "^file byte limit$"):
            export(self.package, self.target, 4096, max_file_bytes=0)
        self.assertFalse(self.target.exists())
"""


def task(repo):
    current = version(repo, REVISION, "python/" + MODULE)
    previous = version(repo, PARENT, "python/" + MODULE)
    a, b = (functions(text)["export"] for text in (current, previous))
    lines = current.splitlines(keepends=True)
    lines[a.lineno - 1:a.end_lineno] = previous.splitlines(keepends=True)[b.lineno - 1:b.end_lineno]
    support = {f"ozma_sdk/{m}.py": version(repo, REVISION, f"python/ozma_sdk/{m}.py") for m in SUPPORT}
    return {MODULE: "".join(lines), **support}, current

def run(repo, output):
    original, actual = task(repo)
    with TemporaryDirectory() as tmp:
        state, entry, held = Path(tmp) / "lessons", Path(tmp) / "test_export.py", Path(tmp) / CHECK
        entry.write_text(SUITE)
        teach(state, lessons=BASIC + MORE)
        proposed, result = attempt(original, entry, state, module=MODULE, budget=22)
        held.write_text(version(repo, REVISION, "conformance/suites/python/" + CHECK))
        measurements = {}
        for name, code in [("original", original[MODULE]), ("proposal", proposed), ("reference", actual)]:
            files = {**original, MODULE: code}
            measurements[name] = dict(visible=outcomes(files, entry), held=outcomes(files, held))
    for group in ("held", "visible"):
        reference = measurements["reference"][group]
        if (reference["failed"] or len(reference["passed"]) != 2
                or not measurements["original"][group]["failed"]):
            raise ValueError(f"unexpected control results for {group}: {measurements}")
    report = dict(parent=PARENT, revision=REVISION, function="export", input=digest(original),
                  evidence=result, identical=actual == proposed, reference=sha(actual.encode()), outcomes=measurements)
    print(write(output, report))
    print(result["status"], report["identical"])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("repo", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    run(args.repo, args.output)
