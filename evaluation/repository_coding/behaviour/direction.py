"""Answer one recorded request for a distinguishing example, after grading."""
import argparse
from pathlib import Path

from domains.repository_checks import sha
from ..repair.fixtures import write
from ..run import require
from . import cases, grade, submit

CASE = "69e30282fdd482d5254b7878690f2303e31c6383"
EXAMPLE = """from pydash import is_match

def test_subset():
    assert is_match({'x': 1, 'y': 2}, {'x': 1})
"""


def compare(libraries, selection, revised, editor):
    data, key = submit.selection(selection, False)
    require(key == submit.LARGE, "expected the PyDash development set")
    entries, metadata = grade.verify(revised, data["cases"], "revised", key)
    require(sha(editor.read_bytes()) == metadata["editor_sha256"], "use the editor that asked the question")
    (row, entry), = [(r, e) for r, e in zip(data["cases"], entries, strict=True) if r["id"] == CASE]
    original = grade.read(revised, entry, row, "public", "revised")["answer"]
    require(original["status"] == "needs_clarification" and not original["patch"], "expected abstention")
    question, = [item["attrs"]["request"] for item in original["native_graph"]["nodes"]
                 if item["type"] == "CodeRepairComparison"]
    case = submit.load(libraries, row)
    tests = case.public(row["public"])
    require("test_subset.py" not in tests, "example would replace a test")
    expanded = {**tests, "test_subset.py": EXAMPLE}
    with case.observer(expanded) as checks:
        before = checks.measure()
        suite = checks.suite_sha256
    passed = {**row["public"], "test_subset.py::test_subset": True}
    require(set(before["passed"]) == {k for k in passed if passed[k]}
            and set(before["failed"]) == {k for k in passed if not passed[k]}, "public outcomes changed")
    record = submit.attempt(editor, case, expanded, "public")
    answer = record["answer"]
    require(sha(editor.read_bytes()) == metadata["editor_sha256"] and record["suite_sha256"] == suite,
            "different editor or tests")
    edit = grade.patch(case.files, answer)
    require(edit is not None, "expected a repair after clarification")
    files = {**case.files, edit["path"]: edit["updated"]}
    with case.observer(expanded) as checks:
        after = checks.measure(edit)
    require(set(after["passed"]) == passed.keys() and not after["failed"], "public checks failed")
    reference = cases.reference(libraries, row, case)
    parent = case.check()
    grade.validate_ids(row, parent, case.check(reference))
    outcome = grade.outcome(parent, case.check(files), row["public"])
    return dict(schema="ocelot.behaviour.direction.v1", id=CASE,
                submissions_sha256=metadata["submissions_sha256"], editor_sha256=metadata["editor_sha256"],
                question=question, first_trials=original["trials"], additional_sha256=sha(EXAMPLE.encode()),
                expanded_suite_sha256=suite, public=len(passed), trials=answer["trials"],
                patch_sha256=sha(answer["patch"].encode()), checks=len(parent),
                agreement=grade.agreement(files, reference), outcome=outcome)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("libraries", "selection", "revised", "editor", "output"):
        parser.add_argument("--" + name, type=Path, required=True)
    args = parser.parse_args()
    print(write(args.output, compare(args.libraries, args.selection, args.revised, args.editor.resolve(strict=True))))


if __name__ == "__main__":
    main()
