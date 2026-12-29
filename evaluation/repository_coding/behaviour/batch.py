"""Complete two known Ozagia requests in series, then challenge the second."""
import argparse
from contextlib import closing
from pathlib import Path
import tempfile

from domains import repository_coding as coding
from domains.repository_checks import corpus_id, sha, verify_proposal
from ..repair.fixtures import write
from ..run import require
from ..transfer import grade, sibling_history as history, updates
from ..transfer.inputs import git, version
from . import decision, sdk
from .decision import SOURCE, TEST, measure

PARENT = decision.REVISION
REVISION = "8947400bbab864d2093c8860a2a92645d8262083"
CORPUS = "100dbed74b9541b61585ab4ad8337920cbafa89d226c15bf023ddf16169cdd05"
DETAIL = "Batch requires action plan"

EXTRA = '''import pytest
from ozagia.harness import project_runner as module


def scenario(monkeypatch, fault):
    runner = object.__new__(module.ProjectRunner)
    runner.store = runner
    runner.intent = 'active'
    runner.revision = 'today'
    runner.tasks = {'x': 'first', 'y': 'next'}
    runner.paused = False
    runner.cursor = 10
    runner.calls = []
    runner.inspect = lambda key: {'cursor': runner.cursor}
    runner.is_paused = lambda: runner.paused

    def action(*, remaining):
        runner.calls.append('decision')
        return dict(action='stop' if fault == 'stop' else 'plan', authority='none')

    def selection():
        rows = [dict(work_id='x', path='first')]
        if fault == 'duplicate':
            rows.append(rows[0].copy())
        return dict(items=rows, authority='none', generation='g')

    def choose(store, intent, *, revision, generation, tasks, slots):
        runner.calls.append('select')
        assert store is runner and intent == 'active' and slots == 1
        assert revision == 'today' and generation == 'g'
        assert tasks == {'x': 'first', 'y': 'next'}
        return selection()

    def plan(store, intent, *, revision, generation, tasks, brief_digests, slots):
        runner.calls.append('plan')
        assert tasks == {'x': 'first'} and brief_digests == {'x': 'review'}
        assert revision == 'today' and generation == 'g' and slots == 1
        row = dict(selection(), jobs={'first': 'text'})
        if fault == 'different_plan':
            row['generation'] = 'later'
        if fault == 'no_jobs':
            row.pop('jobs')
        return row

    def preview(pack, *, remaining, publication, generation, approved, revisions, slots):
        runner.calls.append('preview')
        assert remaining == 2 and generation == 'g' and slots == 1 and pack == 'bundle'
        assert approved == {'x': 'first'} and publication == 'test' and revisions == 'revs'
        if fault == 'pause':
            runner.paused = True
        if fault == 'cursor':
            runner.cursor += 1
        row = selection()
        if fault == 'different_preview':
            row['generation'] = 'later'
        return row

    runner.pack_next_action = action
    runner.preview_pack_handoff = preview
    monkeypatch.setattr(module, 'plan_pack_batch', choose)
    monkeypatch.setattr(module, 'plan_pack_jobs', plan)
    return runner


def run(runner, pins):
    return runner.prepare_pack_jobs('bundle', remaining=2, publication='test', generation='g',
                                    revisions='revs', brief_digests=pins, slots=1)


def test_order(monkeypatch):
    runner = scenario(monkeypatch, None)
    pins = {'x': 'review', 'y': 'later'}
    result = run(runner, pins)
    assert result['jobs'] == {'first': 'text'} and result['authority'] == 'none'
    assert pins == {'x': 'review', 'y': 'later'}
    assert runner.calls == ['decision', 'select', 'plan', 'preview']


def test_no_promotion(monkeypatch):
    runner = scenario(monkeypatch, None)
    with pytest.raises(ValueError):
        run(runner, {'y': 'later'})
    assert runner.calls == ['decision', 'select']


def test_stop(monkeypatch):
    runner = scenario(monkeypatch, 'stop')
    with pytest.raises(ValueError):
        run(runner, {'x': 'review'})
    assert runner.calls == ['decision']


@pytest.mark.parametrize('fault', ['different_plan', 'different_preview', 'pause', 'cursor', 'duplicate', 'no_jobs'])
def test_unstable(monkeypatch, fault):
    runner = scenario(monkeypatch, fault)
    with pytest.raises(ValueError):
        run(runner, {'x': 'review'})
'''


def consecutive(repo, folder, ticket, tests, expected, instruction):
    from substrate.world_adapter import WorldAdapter

    # Load the original parent directly. The second task's published
    # production bytes must play no part in the earlier patch.
    base = updates.snapshot(repo, dict(parent=decision.PARENT))
    require(corpus_id(base) == decision.CORPUS, "wrong starting snapshot")
    start = {Path(TEST).name: version(repo, PARENT, TEST)}
    first_ticket = updates.subject(repo, PARENT)
    with closing(WorldAdapter(seeds=())) as world:
        with history.observe(base, start, "pytest", "src", records=True) as checks:
            first = world.repair_code_change(first_ticket + "\n" + decision.DETAIL, base, checks=checks, budget=2)
        require(first["status"] == "proposed" and first["trials"] == 2, "failed first request")
        installed = grade.patch(base, first)
        require(installed["path"] == SOURCE, "unexpected first scope")
        current = {**base, SOURCE: installed["updated"]}
        with history.observe(current, tests, "pytest", "src", records=True) as checks:
            ask = world.repair_code_change(ticket, current, checks=checks, budget=2)
        require(ask["status"] == "needs_clarification" and ask["trials"] == 0
                and ask["reason"] == expected, "different question on generated decision")
        world.save(folder / "next")
    with closing(WorldAdapter.load(folder / "next")) as world:
        with history.observe(current, tests, "pytest", "src", records=True) as checks:
            answer = world.clarify_code_repair(ask["request_id"], current, detail=DETAIL, checks=checks, budget=2)
        require(answer["status"] == "proposed" and answer["trials"] == 2, "failed second request")
        revision = grade.patch(current, answer)
        require(revision["path"] == SOURCE, "unexpected second scope")
        program = {SOURCE: revision["updated"]}
        command, = [n["attrs"]["replacement"] for n in first["native_graph"]["nodes"]
                    if n["type"] == "CodeRepairCandidate"]
        require(all(coding.propose(cmd, program)["status"] == "already_satisfied" for cmd in (command, instruction)),
                "one of the two requests did not survive the next edit")
        world.save(folder / "both")
    with closing(WorldAdapter.load(folder / "both")) as world:
        path = folder / "test_project_runner.py"
        path.write_text(tests[path.name])
        verification = verify_proposal(world, answer["request_id"], answer, current, python_root="src",
                                       pytest_files=[path])
    before, after = (history.results(verification["observations"][k]) for k in ("parent", "candidate"))
    require(len(before) == 41 and sum(before.values()) == 38 and all(after.values()), "failed consecutive checks")
    return dict(parent=decision.PARENT, first_reply=decision.DETAIL, first_patch=sha(first["patch"].encode()),
                intermediate_sha256=corpus_id(current), final_sha256=corpus_id({**current, **program}),
                second_patch=sha(answer["patch"].encode()), verified_after_restart=grade.outcome(before, after, before))


def run(siblings, output):
    require(not output.exists(), "choose a fresh output")
    engine = sha(coding._ENGINE.read_bytes())
    repo = siblings / "ozagia"
    require(git(repo, "rev-parse", REVISION + "^").strip() == PARENT, "wrong parent")
    files = updates.snapshot(repo, dict(parent=PARENT))
    require(corpus_id(files) == CORPUS, "wrong source bytes")
    ticket = updates.subject(repo, REVISION)
    tests = {Path(TEST).name: version(repo, REVISION, TEST)}
    with tempfile.TemporaryDirectory() as tmp:
        change, command, parent, actual, question, patch = decision.diagnose(
            repo, Path(tmp), files, ticket, parent_id=PARENT, revision_id=REVISION, corpus=CORPUS, detail=DETAIL,
            method="prepare_pack_jobs", relation="assembles", operation="prepare_method")
        series = consecutive(repo, Path(tmp), ticket, tests, question, command)
    reference = {SOURCE: version(repo, REVISION, SOURCE)}
    published = measure({**files, **reference}, tests)
    require(len(parent) == 41 and sum(parent.values()) == 38 and all(actual.values()) and actual == published,
            "unexpected results on published tests")
    more = {**tests, "test_additional.py": EXTRA}
    before = measure(files, more)
    proposed = measure({**files, **change}, more)
    upstream = measure({**files, **reference}, more)
    require(len(before) == 50 and sum(before.values()) == 38 and all(proposed.values()), "wrong extra checks")
    controls = {}
    for name, old, new in [
        ("skip_gate", "self.pack_next_action(remaining=remaining)['action'] != 'plan'", "False"),
        ("unknown_keys", " or not brief_digests.keys() <= self.tasks.keys()", ""),
        ("prefilter_selection", "tasks=self.tasks, slots=slots,\n        )\n        chosen",
         "tasks={k: v for k, v in self.tasks.items() if k in brief_digests}, slots=slots,\n        )\n        chosen"),
        ("all_reviews", "brief_digests=trusted", "brief_digests=brief_digests"),
        ("duplicates", " or len(chosen) != len(selected['items'])", ""),
        ("changed_plan", " or planned != {**selected, 'jobs': planned['jobs']}", ""),
        ("changed_preview", "or inspected != selected", "or False"),
        ("pause", "if self.is_paused() or self.store.inspect(self.intent)['cursor'] != initial:",
         "if self.store.inspect(self.intent)['cursor'] != initial:"),
        ("stale", " or self.store.inspect(self.intent)['cursor'] != initial:", ":"),
    ]:
        broken = sdk.without(change, SOURCE, old, new)
        observed = measure({**files, **broken}, more)
        replay = coding.propose(command, broken)
        require(replay["status"] == "needs_clarification" and not replay["patch"], "accepted partial replay")
        require(not all(observed.values()), f"checks missed {name}")
        controls[name] = dict(withheld_on_replay=True, **grade.outcome(before, observed, parent))
    meta = history.identity(files, tests, "pytest", "src", ticket)
    require(sha(coding._ENGINE.read_bytes()) == engine, "editor changed during the run")
    return write(output, dict(schema="ocelot.behaviour.batch.v1", engine_sha256=engine, **meta,
                              ticket=ticket, question=question, reply=DETAIL, parent=PARENT, id=REVISION,
                              recovered=command, patch_sha256=patch, controls=controls, consecutive=series,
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
