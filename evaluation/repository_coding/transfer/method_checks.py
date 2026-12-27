"""Check an inspected SDK change, including the old route and separate histories."""
import argparse
from contextlib import closing
import json
from pathlib import Path
import subprocess
import sys
import tempfile

from domains import repository_coding as coding
from domains.repository_checks import sha, verify_proposal
from ..repair.fixtures import write
from ..run import require
from . import grade, record_checks, sibling_history as history, sibling_runs as runs
from .inputs import digest, version

REVISION = "5f1e49658363a380d74917c738f4306fccc8ccf2"
PLAN = Path(__file__).with_name("sdk-history.json")
COMPACT = PLAN.with_name("sdk-history-compact.json")
COMPACT_SHA = "37a6c6e25e754a0596c728e131f55d0ab3b30625a43a6fa7b5a64fcfc276d42f"
REVIEW = """import pytest

from test_reasoning import Fake
from ozma_sdk.reasoning import History, request, assess


def graph(src='File', extra='File', reverse=False):
    rows = [{'id': name, 'revision': '4', 'kind': kind}
            for name, kind in [('src', src), ('test', 'Suite'), ('asset', extra)]]
    return request(rows[::-1] if reverse else rows, [['test', 'covers', 'src']], ['test'])


def identity(**values):
    found, = assess(Fake(), graph(**values))['findings']
    return found['id']


def test_same_revisions_different_premise_contents():
    assert identity(src='Module') != identity()


def test_same_revisions_different_unrelated_contents():
    assert identity(extra='Diagram') == identity()


def test_reordering_resources_keeps_identity():
    assert identity(reverse=True) == identity()


def test_no_history(tmp_path):
    log = History(tmp_path / 'new.db', 'active')
    with pytest.raises(ValueError):
        log.invalidate('unknown', expected=None)
    assert log.latest() is None


def test_failed_changes_leave_no_write(tmp_path):
    log = History(tmp_path / 'failed.db', 'active')
    value = log.run(Fake(), graph())
    with pytest.raises(TypeError):
        log.invalidate('waiting', value['point'])
    with pytest.raises(TypeError):
        log.invalidate('waiting')
    for status, head in [('', value['point']), (None, value['point']), ('waiting', 'old')]:
        with pytest.raises(ValueError):
            log.invalidate(status, expected=head)
        assert log.latest() == value


def test_reopen_repeat_stale_reactivate(tmp_path):
    def open_log():
        return History(tmp_path / 'repeat.db', 'active')

    original = open_log().run(Fake(), graph())
    first = open_log().invalidate('waiting', expected=original['point'])
    assert original['status'] == 'assessed'
    assert original['graph'] == first['graph'] and first['key'] is None
    assert first['status'] == 'waiting' and first['result'] == {'findings': []}
    assert not first['points'] and set(first['superseded']) == set(original['points'])
    assert open_log().invalidate('waiting', expected=first['point']) == first
    with pytest.raises(ValueError):
        open_log().invalidate('waiting', expected=original['point'])
    assert open_log().latest() == first
    second = open_log().invalidate('offline', expected=first['point'])
    assert second['point'] != first['point'] and not second['superseded']
    assert open_log().latest(first['point']) == first
    restored = open_log().run(Fake(), graph(), expected=second['point'])
    assert restored['status'] == original['status'] and restored['graph'] == first['graph']
    assert restored['points'] and restored['points'] != original['points']
    assert open_log().latest(original['point']) == original


def test_unrelated_history_stays_intact(tmp_path):
    one, two = (History(tmp_path / 'scopes.db', scope) for scope in ['one', 'two'])
    first = one.run(Fake(), graph())
    other = two.run(Fake(), graph(src='Library'))
    one.invalidate('pending', expected=first['point'])
    assert two.latest() == other


def test_retirement_records_the_reason_once(tmp_path):
    log = History(tmp_path / 'reason.db', 'active')
    first = log.run(Fake(), graph())
    second = log.invalidate('archived', expected=first['point'])
    log.invalidate('archived', expected=second['point'])
    rows = log.ledger.feed(after=first['point'])
    retired, = [r for r in rows if r['kind'] == 'ocelot-unavailable/1']
    assert retired['ref'] == {'status': 'archived'} and retired['parents'] == [first['point']]
    assert rows[-1]['point'] == second['point']


def test_repeat_run_without_any_pause(tmp_path):
    log = History(tmp_path / 'standard.db', 'active')
    first = log.run(Fake(), graph())
    assert log.run(Fake(), graph(reverse=True), expected=first['point']) == first
"""


def cli(repo, *args):
    command = [sys.executable, "-m", "scripts.ocelot_code", "--root", str(repo), *args]
    result = subprocess.run(command, check=True, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                            timeout=runs.TIMEOUT)
    return json.loads(result.stdout)


def extract_only(repo, row, ticket, files, mode, root):
    plan = json.loads(PLAN.read_bytes())
    extract, = [s for s in plan["steps"] if isinstance(s, str) and s.startswith("Extract tail ")]
    reply = coding.discover(ticket, files, instructions=extract)
    revision = grade.patch(files, reply)
    require(revision and revision["path"] == row["source"], "extraction failed")
    old = {Path(p).name: version(repo, row["parent"], p) for p in row["tests"]}
    with history.observe(files, old, mode, root) as checks:
        parent = history.results(checks.measure())
        candidate = history.results(checks.measure(revision))
    require(len(parent) == 2 and all(parent.values()) and parent == candidate, "original route changed")
    return dict(instruction=extract, production_sha256=revision["after"], suite_sha256=checks.suite_sha256,
                checks=grade.outcome(parent, candidate, parent))


def recheck(repo, row, folder, saved, reply):
    test, = row["tests"]
    answer = folder / "answer.json"
    write(answer, reply)
    report = cli(repo, "--load-session", str(saved), "--record-checks", str(reply["request_id"]),
                 "--proposal-json", str(answer), "--tests-at", row["id"], "--verify-pytest", test,
                 "--python-root", row["python_root"], "--save-session", str(folder / "reviewed"))
    require(report["commit"] == row["parent"] and report["test_commit"] == row["id"]
            and report["test_files"] == [test] and not report["separated_tests"], "unexpected review inputs")
    parent, candidate = (history.results(report["observations"][k]) for k in ("parent", "candidate"))
    require(digest(parent) == row["outcomes_sha256"] and report["status"] == "improved"
            and all(candidate.values()), "review did not recover the upstream result")
    return parent, grade.outcome(parent, candidate, parent)


def supplemental(folder, saved, row, files, tests, reply, upstream, filename, review):
    from substrate.world_adapter import WorldAdapter

    module, = tests
    original, extra = folder / module, folder / filename
    original.write_bytes(tests[module].encode())
    extra.write_bytes(review.encode())
    with closing(WorldAdapter.load(saved)) as world:
        report = verify_proposal(world, reply["request_id"], reply, files, pytest_files=[original, extra],
                                 python_root=row["python_root"])
    parent, candidate = (history.results(report["observations"][k]) for k in ("parent", "candidate"))
    require(all(parent[k] == v for k, v in upstream.items()) and parent.keys() == candidate.keys()
            and all(candidate.values()), "additional pytest checks failed")
    new = {k: v for k, v in parent.items() if k not in upstream}
    return dict(test_sha256=sha(extra.read_bytes()), parent=new,
                checks=grade.outcome(new, {k: candidate[k] for k in new}, []))


def omit_parts(row, ticket, files, tests, mode, root):
    """Replay complete subsets of the demonstration plan. Never delete individual diff lines."""
    plan = json.loads(PLAN.read_bytes())
    scope, index, pair, move, alternate, field, transition = plan["steps"]
    variants = {
        "omit_identity": [scope, move, alternate, field, transition],
        "omit_input_choice": [scope, index, pair, move, field, transition],
        "omit_transition": [scope, index, pair, move, alternate, field],
        "omit_stored_state": [scope, index, pair, move, alternate, transition],
    }
    results = {}
    with history.observe(files, tests | {"test_histories.py": REVIEW}, mode, root) as checks:
        for label, steps in variants.items():
            lessons = {k: lesson for k, lesson in plan["lessons"].items()
                       if any(isinstance(step, str) and step.startswith(f"Apply {k} ") for step in steps)}
            guide = coding.plan_text(dict(lessons=lessons, steps=steps))
            reply = coding.discover(ticket, files, instructions=guide)
            revision = grade.patch(files, reply)
            if label == "omit_stored_state":
                require(reply["status"] == "needs_clarification" and not revision, "missing state admitted")
                results[label] = dict(status=reply["status"], reason=reply["reason"])
                continue
            require(revision and revision["path"] == row["source"], "expected a partial plan")
            outcomes = history.results(checks.measure(revision))
            upstream = [k for k in outcomes if not k.startswith("test_histories.py::")]
            require(len(upstream) == 2 and len(outcomes) == 11, "unexpected checks")
            results[label] = dict(production_sha256=revision["after"], status=reply["status"],
                                  upstream_passed=sum(outcomes[k] for k in upstream),
                                  failed=[k for k in outcomes if not outcomes[k]])
    return results


def exercise(repo, row, ticket, files, tests, folder, plan):
    saved = folder / "original"
    text = coding.plan_text(json.loads(plan.read_bytes()))
    reply = cli(repo, "--revision", row["parent"], "--ticket", ticket, "--plan", str(plan),
                "--save-session", str(saved), "--json")
    require(reply["commit"] == row["parent"] and reply["files"] == row["files"]
            and reply["corpus_sha256"] == row["corpus_sha256"], "corpus changed")
    revision = grade.patch(files, reply)
    require(revision and revision["path"] == row["source"]
            and revision["after"] == row["reference_sha256"]
            and revision["updated"] == version(repo, row["id"], row["source"]), "unexpected production diff")
    nodes = reply["native_graph"]["nodes"]
    search, = [n["attrs"] for n in nodes if n["type"] == "CodeRepositorySearch"]
    expected = "In matching file\n" + text if plan == COMPACT else text
    require(search["ticket"] == ticket and search["guidance"] == text and reply["instructions"] == expected,
            "search or planned instructions changed")
    proof = {}
    kinds = ["CodeMethodExtraction", "CodeStateTransition"]
    if plan == COMPACT:
        kinds += ["CodeParallelIndex", "CodeOrderedLookup", "CodeCallChoice"]
    for kind in kinds:
        attrs, = {digest(n["attrs"]): n["attrs"] for n in nodes if n["type"] == kind}.values()
        proof[kind] = attrs
    changed = files | {revision["path"]: revision["updated"]}
    again = coding.discover(ticket, changed, instructions=text)
    require(again["status"] == "already_satisfied" and not again["patch"]
            and all(r["before"] == r["after"] for r in again["revisions"]), "second edit")
    marker = sha(saved.read_bytes())
    upstream, verified = recheck(repo, row, folder, saved, reply)
    extra = supplemental(folder, saved, row, files, tests, reply, upstream, "test_histories.py", REVIEW)
    require(len(extra["parent"]) == 9 and sum(extra["parent"].values()) == 3,
            "unexpected baseline for additional histories")
    require(sha(saved.read_bytes()) == marker, "original proposal overwritten")
    return dict(plan=plan.name, instruction_bytes=len(text.encode()), instruction_sha256=sha(text.encode()),
                scheduled_bytes=len(reply["instructions"].encode()),
                production_sha256=revision["after"], patch_sha256=sha(reply["patch"].encode()),
                repeat=again["status"], proof=proof, verification=verified, extra=extra)


def repeat(siblings, selection, output):
    require(not output.exists() and sha(selection.read_bytes()) == record_checks.SELECTION,
            "use frozen selection and fresh output")
    binary = sha(coding._ENGINE.read_bytes())
    row, = [r for r in runs.cases(selection) if r["id"] == REVISION]
    repo = siblings / row["project"]
    ticket, files, (_, tests, mode, root) = runs.load(siblings, row)
    before = json.loads(selection.with_name("method-before.json").read_bytes())
    require(mode == "pytest" and all(row[k] == before[k] for k in ("id", "parent", "files", "corpus_sha256")),
            "wrong baseline")
    extraction = extract_only(repo, row, ticket, files, mode, root)
    variants = omit_parts(row, ticket, files, tests, mode, root)
    with tempfile.TemporaryDirectory() as tmp:
        full = exercise(repo, row, ticket, files, tests, Path(tmp), PLAN)
    with tempfile.TemporaryDirectory() as tmp:
        compact = exercise(repo, row, ticket, files, tests, Path(tmp), COMPACT)
    require(compact["instruction_sha256"] == COMPACT_SHA and compact["instruction_bytes"] == 575
            and all(compact[k] == full[k] for k in ("patch_sha256", "production_sha256", "verification", "extra"))
            and all(compact["proof"][k] == v for k, v in full["proof"].items()), "shorter guidance changed the result")
    require(all(full[k] == before[k] for k in ("instruction_bytes", "instruction_sha256"))
            and sha(coding._ENGINE.read_bytes()) == binary, "guidance or engine changed")
    return write(output, dict(schema="ocelot.sibling_history.methods.v1", engine_sha256=binary,
                              selection_sha256=record_checks.SELECTION, id=row["id"], parent=row["parent"],
                              files=row["files"], corpus_sha256=row["corpus_sha256"], inspected=True,
                              ticket_bytes=len(ticket.encode()), ticket_sha256=row["ticket_sha256"],
                              extraction=extraction, full=full, compact=compact, variants=variants))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--siblings", type=Path, required=True)
    parser.add_argument("--selection", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    print(repeat(args.siblings, args.selection, args.output))
