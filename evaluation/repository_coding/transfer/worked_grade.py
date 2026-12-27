"""Check sealed proposals, then compare unseen lines with Git and two literal baselines."""
import argparse
from collections import Counter
import json
from pathlib import Path
import tempfile

from domains.repository_checks import sha
from ..repair.fixtures import apply, write
from ..run import require
from . import worked
from .inputs import version
from .worked_inputs import pairs

METHODS = ("editor", "line", "literal")
GRADES = ("complete", "partial", "wrong", "abstained")


def core(before, after):
    while before and after and before[0] == after[0]:
        before, after = before[1:], after[1:]
    while before and after and before[-1] == after[-1]:
        before, after = before[:-1], after[:-1]
    return before, after


def literal(case, whole):
    old, new = case["old"], case["new"]
    needle, value = core(old, new)
    if not whole and not needle:
        return None
    rows = case["source"].split("\n")
    for index, line in enumerate(rows, 1):
        if index == case["line"] or (whole and line.strip() == old):
            rows[index-1] = line.replace(old, new, 1)
        elif not whole:
            rows[index-1] = line.replace(needle, value)
    return "\n".join(rows)


def compare(case, target, proposal):
    """The example line is free to all three methods. A change there alone earns no credit."""
    original = case["source"].split("\n")
    reference = target.split("\n")
    output = original if proposal is None else proposal.split("\n")
    shown = case["line"] - 1
    require(len(original) == len(reference) == len(output), "a line count changed")
    require(not proposal or output[shown] == reference[shown], "did not reproduce the example")
    wanted = {i for i, s in enumerate(original) if reference[i] != s and i != shown}
    changed = {i for i, s in enumerate(original) if output[i] != s and i != shown}
    found = changed & wanted
    exact = {i for i in found if reference[i] == output[i]}
    require(wanted, "missing evaluation lines")
    if not changed:
        grade = "abstained"
    elif changed != exact:
        grade = "wrong"
    elif output == reference:
        grade = "complete"
    else:
        grade = "partial"
    return dict(grade=grade, required=len(wanted), located=len(found), correct=len(exact),
                extra=len(changed-wanted), missed=len(wanted-changed), incorrect=len(found-exact))


def applied(editor, case, proposal, *, plan=None):
    if proposal["status"] != "proposed":
        require(proposal["status"] in ("needs_clarification", "timeout", "error")
                and not proposal.get("patch") and not proposal.get("revisions"), "unexpected nonproposal")
        return None
    path, source = case["path"], case["source"]
    change, = proposal["revisions"]
    header = f"--- a/{path}\n+++ b/{path}\n"
    diff = proposal["patch"]
    result = change["updated"]
    require(change["path"] == path and source != result and sha(source.encode()) == change["before"]
            and sha(result.encode()) == change["after"] and diff.startswith(header)
            and "\ndiff --git " not in diff and "\n--- a/" not in diff, "invalid patch binding")
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        target = root / "tree" / path
        target.parent.mkdir(parents=True)
        target.write_bytes(source.encode())
        prefix = f"diff --git a/tree/{path} b/tree/{path}\n--- a/tree/{path}\n+++ b/tree/{path}\n"
        apply(root, prefix + diff[len(header):], "tree")
        require(target.read_bytes() == result.encode() and [f for f in root.rglob("*") if f.is_file()] == [target],
                "patch and revision disagree")
    again = worked.run(editor, dict(case, source=result), plan=plan)
    require(again["status"] == "already_satisfied" and not again["patch"], "second edit")
    return result


def totals(rows, method):
    counts = Counter()
    for row in rows:
        score = row[method]
        counts[score["grade"]] += 1
        counts.update({k: v for k, v in score.items() if k != "grade"})
    return {k: counts[k] for k in (*GRADES, "required", "located", "correct", "extra", "missed", "incorrect")}


def grade(siblings, editor, selection, answers, output):
    sealed = answers.read_bytes()
    manifest = json.loads(sealed)
    part = manifest["part"]
    require(not output.exists() and manifest["selection_sha256"] == worked.SELECTION
            and sha(editor.read_bytes()) == manifest["engine_sha256"] and manifest["seconds"] == worked.SECONDS
            and Counter(r["status"] for r in manifest["cases"]) == manifest["totals"], "inconsistent study inputs")
    records = []
    for (project, row, case), meta in zip(worked.inputs(selection, part), manifest["cases"], strict=True):
        require(meta["id"] == row["id"] and meta["input_sha256"] == row["input_sha256"]
                and len(worked.instruction(case).encode()) == meta["instruction_bytes"], "input changed")
        raw = (answers.with_suffix(".private") / (row["id"] + ".json")).read_bytes()
        proposal = json.loads(raw)
        require(sha(raw) == meta["answer_sha256"] and proposal["status"] == meta["status"], "altered response")
        proposed = applied(editor, case, proposal)
        outputs = dict(editor=proposed, line=literal(case, True), literal=literal(case, False))
        reference = version(siblings / project, row["id"], row["path"])
        edits = pairs(case["source"], reference)
        require(sha(reference.encode()) == row["reference_sha256"] and edits
                and edits[0] == (case["line"], case["old"], case["new"]), "wrong example or reference")
        common = len({core(old, new) for _, old, new in edits}) == 1
        record = dict(id=row["id"], project=project, test=row["test"], common=common,
                      production_sha256=sha(proposed.encode()) if proposed is not None else None,
                      **{name: compare(case, reference, value) for name, value in outputs.items()})
        records.append(record)
    require(sha(editor.read_bytes()) == manifest["engine_sha256"], "editor changed during review")
    summary = {kind: {method: totals(rows, method) for method in METHODS}
               for kind, rows in [("all", records), ("tests", [r for r in records if r["test"]]),
                                  ("other", [r for r in records if not r["test"]]),
                                  ("common", [r for r in records if r["common"]])]}
    for name, counts in summary["all"].items():
        print(part, name, counts)
    return write(output, dict(schema="ocelot.transfer.worked_grade.v1", part=part, answers_sha256=sha(sealed),
                              selection_sha256=worked.SELECTION, totals=summary, cases=records))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("siblings", "editor", "selection", "answers", "output"):
        parser.add_argument("--" + name, type=Path, required=True)
    args = parser.parse_args()
    print(grade(args.siblings, args.editor.resolve(strict=True), args.selection, args.answers, args.output))
