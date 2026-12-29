"""Known Ozagia policy change. Exercise the CLI in three separate processes."""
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

PARENT = "25ac82933f1041ba9ef046189440765de58d8409"
REVISION = "d30c2bb00da125e89b1db0147d4636601dd827f5"
SOURCE = "src/ozagia/harness/project_runner.py"
TEST = "tests/test_project_runner.py"
CORPUS = "f4fcf8daf764b21c2f21c445128dcb4ad52a59171ad43d6bf503fc3717febb02"
DETAIL = ('Decision `{"otherwise":"stop","cases":[["reconcile",[["same","outstanding","with_evidence",'
          '"review_evidence"]],"reconcile"],["clear",[["ready","plan_pack_jobs","task","plan"],'
          '["covers","work","completed","milestone","complete"]],"blocked"]]}`')

# Extra design assumptions. These stubs can produce inconsistent snapshots
# which the real store may never emit. Score the published tests separately.
EXTRA = '''from ozagia.harness.project_runner import ProjectRunner


def case():
    view = object.__new__(ProjectRunner)
    view.store = view
    view.intent = 'current'
    view.revision = 'now'
    view.policy = {'milestone': 'end'}
    view.tasks = {'a': {}, 'b': {}}
    view.rows = [dict(work_id=k, revision_hash='now', state='completed') for k in ('a', 'b', 'end')]
    view.page = dict(items=[dict(work_id='a', kind='task', revision_hash='now')],
                     intent_id=view.intent, revision_hash='now', truncated=False)
    view.cursor = 5
    view.status = dict(status='clear', authority='none')
    view.pack_restart_status = lambda *, remaining: view.status.copy()
    view.inspect = lambda key: dict(work=view.rows, cursor=view.cursor)
    view.is_paused = lambda: False
    view.ready_work = lambda key, *, limit: view.page.copy()
    return view


def choice(view):
    result = view.pack_next_action(remaining=3)
    assert result['authority'] == 'none' and set(result) == {'action', 'authority'}
    return result['action']


def test_identity():
    v = case()
    v.page['intent_id'] = 'different'
    assert choice(v) == 'stop'


def test_item_version():
    v = case()
    v.page['items'][0]['revision_hash'] = 'then'
    assert choice(v) == 'stop'


def test_ambiguous_completeness():
    v = case()
    v.page['truncated'] = None
    assert choice(v) == 'stop'


def test_complete_set():
    v = case()
    assert choice(v) == 'plan'
    v.page['items'][0]['kind'] = 'milestone'
    assert choice(v) == 'complete'
    v.rows[-1]['revision_hash'] = 'then'
    assert choice(v) == 'blocked'
    v.rows[-1]['revision_hash'] = 'now'
    v.rows.pop(0)
    assert choice(v) == 'blocked'


def test_changed():
    v = case()
    def change(key, *, limit):
        assert key == 'current' and limit == 128
        v.cursor += 1
        return v.page
    v.ready_work = change
    assert choice(v) == 'stop'


def test_no_outstanding():
    v = case()
    v.status.update(status='reconcile', outstanding=(), with_evidence=())
    assert choice(v) == 'reconcile'
    v.status.update(status='new')
    assert choice(v) == 'stop'
'''


def diagnose(repo, folder, files, ticket, *, parent_id=PARENT, revision_id=REVISION, corpus=CORPUS,
             detail=DETAIL, method="pack_next_action", relation="decides_by", operation="decide_method"):
    def repair(*args):
        return sdk.cli(repo, "--revision", parent_id, "--python-root", "src", "--repair", "--repair-records",
                       "--trial-budget", "2", "--tests-at", revision_id, "--repair-pytest", TEST,
                       *args, expected_revision=parent_id)

    session, revised = folder / "diagnosed", folder / "answered"
    ask = repair("--ticket", ticket, "--save-session", str(session))
    require(ask["status"] == "needs_clarification" and not ask["patch"] and ask["trials"] == 0
            and method in ask["reason"], "missing question")
    answer = repair("--clarify", str(ask["request_id"]), "--detail", detail, "--load-session", str(session),
                    "--save-session", str(revised))
    require(answer["status"] == "proposed" and answer["clarifies"] == ask["request_id"]
            and answer["corpus_sha256"] == corpus and answer["trials"] == 2
            and answer["test_commit"] == revision_id and answer["test_files"] == [TEST], "wrong trial")
    graph = answer["native_graph"]
    require(sum(e["type"] == relation for e in graph["edges"]) == 2, "missing policy binding")
    candidate, = [n["attrs"] for n in graph["nodes"] if n["type"] == "CodeRepairCandidate"]
    require(candidate["operation"] == operation, "wrong operation")
    command = candidate["replacement"]
    revision = grade.patch(files, answer)
    require(revision["path"] == SOURCE, "wrong changed file")
    change = {SOURCE: revision["updated"]}
    require(coding.discover(ticket, files, instructions=command)["patch"] == answer["patch"]
            and coding.propose(command, change)["status"] == "already_satisfied", "unstable plan")
    stored = folder / "answer.json"
    write(stored, answer)
    verification = sdk.cli(repo, "--record-checks", str(answer["request_id"]), "--proposal-json", str(stored),
                           "--load-session", str(revised), "--save-session", str(folder / "verified"),
                           "--tests-at", revision_id, "--verify-pytest", TEST,
                           "--python-root", "src", expected_revision=parent_id)
    require(verification["test_commit"] == revision_id and verification["test_files"] == [TEST]
            and verification["status"] == "improved", "failed to verify after restart")
    parent, actual = (history.results(verification["observations"][k]) for k in ("parent", "candidate"))
    return change, command, parent, actual, ask["reason"], sha(answer["patch"].encode())


def measure(files, tests):
    with history.observe(files, tests, "pytest", "src") as checks:
        return history.results(checks.measure())


def run(siblings, output):
    require(not output.exists(), "choose a fresh output")
    engine = sha(coding._ENGINE.read_bytes())
    repo = siblings / "ozagia"
    require(git(repo, "rev-parse", REVISION + "^").strip() == PARENT, "wrong parent")
    files = updates.snapshot(repo, dict(parent=PARENT))
    require(corpus_id(files) == CORPUS, "wrong sources")
    ticket = updates.subject(repo, REVISION)
    with tempfile.TemporaryDirectory() as tmp:
        change, instruction, parent, actual, question, patch = diagnose(repo, Path(tmp), files, ticket)
    tests = {Path(TEST).name: version(repo, REVISION, TEST)}
    reference = {SOURCE: version(repo, REVISION, SOURCE)}
    published = measure({**files, **reference}, tests)
    require(len(parent) == 38 and sum(parent.values()) == 33
            and actual == published and all(actual.values()), "unexpected results on published tests")
    more = {**tests, "test_additional.py": EXTRA}
    before = measure(files, more)
    proposed = measure({**files, **change}, more)
    upstream = measure({**files, **reference}, more)
    require(len(before) == 44 and sum(before.values()) == 33 and all(proposed.values()), "wrong extra checks")
    controls = {}
    for name, old, new in [
        ("skip_ownership", "available.get('intent_id') != self.intent", "False"),
        ("skip_version", "item.get('revision_hash') != self.revision", "False"),
        ("allow_partial", "available.get('truncated') is not False", "False"),
        ("ignore_milestone", " and self.policy.get('milestone') in covered", ""),
        ("ignore_evidence", "report['outstanding'] and report['outstanding'] == ", ""),
        ("skip_stability", " or self.store.inspect(self.intent)['cursor'] != snapshot['cursor']", ""),
        ("change_precedence", "choice = 'plan'", "choice = 'complete'"),
    ]:
        broken = sdk.without(change, SOURCE, old, new)
        result = measure({**files, **broken}, more)
        replay = coding.propose(instruction, broken)
        require(replay["status"] == "needs_clarification" and not replay["patch"], "accepted a partial method")
        require(not all(result.values()), f"checks missed {name}")
        controls[name] = dict(withheld_on_replay=True, **grade.outcome(before, result, parent))
    meta = history.identity(files, tests, "pytest", "src", ticket)
    require(sha(coding._ENGINE.read_bytes()) == engine, "editor changed during the run")
    return write(output, dict(schema="ocelot.behaviour.decision.v1", engine_sha256=engine, **meta,
                              ticket=ticket, question=question, reply=DETAIL, parent=PARENT, id=REVISION,
                              recovered=instruction, patch_sha256=patch, controls=controls,
                              agreement=grade.agreement(change, reference), extra_sha256=sha(EXTRA.encode()),
                              published_with_extra=grade.outcome(before, upstream, parent),
                              proposed_with_extra=grade.outcome(before, proposed, parent),
                              verified_after_restart=grade.outcome(parent, actual, parent)))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--siblings", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    print(run(args.siblings, args.output))
