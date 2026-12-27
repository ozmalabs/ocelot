"""Replay two inspected Ozagia tasks and challenge apparently passing partial fixes."""
import argparse
from pathlib import Path
import tempfile

from domains import repository_coding as coding
from domains.repository_checks import sha
from ..repair.fixtures import write
from ..run import require
from . import grade, method_checks, next_files, sibling_history as history, sibling_runs as runs
from .inputs import version

SELECTION = "da87c35ce011668220be31b3145a549f4bf466a3526a5bc8ce2fc00ff584ba3f"
ART = "ba3fe8d9"
MATCH = "07833689"
EXTRA = "test_boundaries.py"
REVIEW = {
    ART: """from ozagia.harness.terminal_logo import COMBINED_HEADER, SIMPLE_HEADER, get_header_lines


def test_exact_fit():
    assert get_header_lines(46) == COMBINED_HEADER


def test_one_column_spare():
    assert get_header_lines(47) == COMBINED_HEADER


def test_one_column_short():
    assert get_header_lines(45) == [SIMPLE_HEADER]


def test_empty_terminal():
    assert get_header_lines(0) == ['']


def test_single_column():
    assert get_header_lines(1) == [SIMPLE_HEADER[0]]


def test_keep_leading_indent():
    assert COMBINED_HEADER[0].startswith(' ')
""",
    MATCH: r"""from test_instruction_map import _map
from ozagia.core.instruction_map import dispatch_check, validate


def refs(name):
    return _map(acceptance=[dict(id='a1', criterion='Report the total', verified_by=[name])])


def unknown(name):
    return [r['nodes'] for r in dispatch_check(refs(name)) if r['code'] == 'unknown_check']


def test_slug_rejection():
    assert 'id must be a lowercase slug' in validate(_map(id='report-3\n'))


def test_node_rejection():
    errors = validate(_map(questions=[dict(id='q_7\n', text='How many?')]))
    assert any('id must match' in error for error in errors)


def test_verifier_rejection():
    assert any('verified_by entry' in e for e in validate(refs('tests/test_counts.py::test_many[3]\n')))


def test_dispatch_rejection():
    assert unknown('tests/test_counts.py::test_many[3]\n') == [['a1']]


def test_suite_selector():
    path = 'tests/test_counts.py::test_many[3]'
    assert validate(refs(path)) == [] and unknown(path) == []


def test_declared_check():
    assert unknown('c1') == [] and validate(refs('c1')) == []


def test_invalid_suffix():
    assert unknown('tests/test_counts.py?') == [['a1']]


def test_slug_and_node_syntax():
    assert not validate(_map(id='report-3', questions=[dict(id='q_7', text='How many?')]))
""",
}


def mutations(key, original, revised):
    """Negative controls in the evaluator only. The editor never receives them."""
    before = original.splitlines(keepends=True)
    after = revised.splitlines(keepends=True)
    require(len(before) == len(after), "unexpected line movement")
    positions = [i for i, (old, new) in enumerate(zip(before, after)) if old != new]
    if key == ART:
        i, = positions
        indent = before[i].index('"') + 1
        require(before[i][indent] == ' ', "missing leading space")
        wrong_end = before.copy()
        wrong_end[i] = before[i][:indent] + before[i][indent + 1:]
        yield "trim_start", "".join(wrong_end)
        padded = before.copy()
        for j in (i + 1, i + 2):
            end = padded[j].rindex('"')
            padded[j] = padded[j][:end] + " " + padded[j][end:]
        yield "pad_short_rows", "".join(padded)
    else:
        require(len(positions) == 4, "expected four call sites")
        for i in positions:
            changed = after.copy()
            changed[i] = before[i]
            yield f"omit_line_{i + 1}", "".join(changed)


def challenge(key, files, tests, mode, root, change, upstream, extra):
    path = change["path"]
    variants = {}
    with history.observe(files, tests | {EXTRA: REVIEW[key]}, mode, root) as checks:
        for name, text in mutations(key, files[path], change["updated"]):
            require(text not in (files[path], change["updated"]), "ineffective mutation")
            revision = dict(change, updated=text, after=sha(text.encode()))
            result = history.results(checks.measure(revision))
            require(result.keys() == upstream.keys() | extra.keys(), "unexpected inventory")
            failed = sorted(k for k in extra if not result[k])
            require(len(failed) == 1, "additional checks did not isolate the mutation")
            variants[name] = dict(production_sha256=revision["after"], failed=failed,
                                  upstream_passed=sum(result[k] for k in upstream))
    return variants


def proof(reply, key, row):
    nodes = reply["native_graph"]["nodes"]

    def facts(kind):
        return [n["attrs"] for n in nodes if n["type"] == kind]

    goal, = facts("CodeRepairGoal")
    trials = facts("CodeRepairObservation")
    require(not goal.get("records_sha256") and reply["trials"] == 2
            and [t["phase"] for t in trials] == ["parent", "candidate", "confirmation"]
            and [t["status"] for t in trials] == ["baseline", "improved", "improved"]
            and [int(t["failed"]) for t in trials] == [row["failures"], 0, 0]
            and all(t["suite_sha256"] == row["suite_sha256"]
                    and int(t["passed"]) + int(t["failed"]) == row["methods"] for t in trials),
            "changed test evidence")
    result = dict(runs=[{k: t[k] for k in ("phase", "status", "passed", "failed")} for t in trials])
    if key == ART:
        site, = facts("CodeDiagnosticSite")
        measured, = facts("CodeMeasuredRows")
        require(not facts("CodeRepairSite") and site["failing_checks"] == site["failure_frames"] == "0"
                and measured["widths"] == "47,46,46" and measured["removed"] == measured["row"] == "1",
                "wrong width evidence")
        return dict(**result, site=site, rows=measured)
    group, = facts("CodeWholeMatch")
    calls = facts("CodePatternCall")
    require(group["family"] == "ID" and len(calls) == 4
            and [c["reached_by_failure"] for c in calls] == ["yes", "yes", "yes", "no"],
            "wrong match evidence")
    return dict(**result, group=group, calls=calls)


def exercise(siblings, row, folder):
    key = row["id"][:8]
    repo = siblings / row["project"]
    ticket, files, (_, tests, mode, root) = runs.load(siblings, row)
    require(mode == "pytest" and root == "src" and row["project"] == "ozagia", "changed test setup")
    preview = runs.attempt(coding._ENGINE, ticket, files, None)
    dry = grade.patch(files, preview)
    require((key == MATCH and dry and preview["public_checks"] == "unmeasured")
            or (key == ART and not dry and preview["status"] == "needs_clarification"),
            "unexpected subject-only response")

    saved = folder / "original"
    test, = row["tests"]
    reply = method_checks.cli(repo, "--revision", row["parent"], "--ticket", ticket, "--repair",
                               "--repair-pytest", test, "--python-root", root, "--tests-at", row["id"],
                               "--trial-budget", str(runs.BUDGET), "--save-session", str(saved), "--json")
    require(reply["commit"] == row["parent"] and reply["test_commit"] == row["id"]
            and reply["test_files"] == [test] and not reply["separated_tests"]
            and reply["files"] == row["files"] and reply["corpus_sha256"] == row["corpus_sha256"],
            "unexpected inputs")
    change = grade.patch(files, reply)
    require(change and change["path"] == row["source"] and change["after"] == row["reference_sha256"]
            and change["updated"] == version(repo, row["id"], row["source"])
            and (not dry or dry == change and reply["patch"] == preview["patch"]), "wrong production diff")
    evidence = proof(reply, key, row)
    initial = sha(saved.read_bytes())
    upstream, verified = method_checks.recheck(repo, row, folder, saved, reply)
    extra = method_checks.supplemental(folder, saved, row, files, tests, reply, upstream, EXTRA, REVIEW[key])
    require(initial == sha(saved.read_bytes()) and (len(extra["parent"]), sum(extra["parent"].values()))
            == {ART: (6, 5), MATCH: (8, 4)}[key], "unexpected extra results")
    variants = challenge(key, files, tests, mode, root, change, upstream, extra["parent"])
    return dict(id=row["id"], ticket_bytes=len(ticket.encode()), subject=runs.summary(preview),
                files=runs.summary(reply), production_sha256=change["after"], matches=True, proof=evidence,
                verification=verified, extra=extra, variants=variants)


def repeat(siblings, selection, output):
    require(not output.exists() and sha(selection.read_bytes()) == SELECTION, "use a fresh output and frozen inputs")
    binary = sha(coding._ENGINE.read_bytes())
    cases = []
    for row in next_files.cases(selection):
        if row["id"][:8] in REVIEW:
            with tempfile.TemporaryDirectory() as tmp:
                cases.append(exercise(siblings, row, Path(tmp)))
    require(len(cases) == 2 and sha(coding._ENGINE.read_bytes()) == binary, "incomplete run")
    return write(output, dict(schema="ocelot.next_files.boundaries.v1", engine_sha256=binary,
                              selection_sha256=SELECTION, budget=runs.BUDGET, inspected=True, cases=cases))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--siblings", type=Path, required=True)
    parser.add_argument("--selection", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    print(repeat(args.siblings, args.selection, args.output))
