"""Measure the scheduler in isolation, then replay all three ProjectRunner changes."""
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
from . import batch, decision, sdk
from .decision import SOURCE, TEST, measure

PARENT = batch.REVISION
REVISION = "b05aea0b6a85400ff82058cecf01533f294f9d7a"
CORPUS = "28f78da40e97e5afeb97ce0080aa3aa3cefd084a6b2c4aa294be437bb9cc9735"
DETAIL = ("Rank by priority urgent high normal low default normal then project_id work_id intent_id "
          "for kind task state queued when dependencies_ready unless blocked")

# These interpretations were fixed before opening either implementation.
# The policy includes choices not specified by the upstream regression tests.
EXTRA = '''from copy import deepcopy
import itertools
import pytest
from ozagia.harness.project_runner import plan_project_wave, ready_pack_projects


def row(name, **changes):
    return dict(dict(project_id=name, intent_id='main', work_id='next', kind='task',
                     state='queued', blocked=False, dependencies_ready=True, priority='normal'),
                **changes)


def preview(rows, slots=6):
    heads = {key: f'{idx:040x}' for idx, key in enumerate('abcdefgh')}
    return plan_project_wave(rows, heads=heads, dependencies=dict.fromkeys(heads, ()),
                             verified={}, slots=slots)


def test_priority_precedes_lexical_cutoff():
    rows = [row(key) for key in 'abcdefg'] + [row('h', priority='urgent')]
    assert [v['project_id'] for v in preview(rows, slots=2)] == ['h', 'a']


def test_first_per_project_after_ranking():
    choices = [row('b', priority='low'), row('a'), row('b', priority='high')]
    for rows in itertools.permutations(choices):
        assert [(v['project_id'], v['priority']) for v in preview(list(rows), slots=2)] == [
            ('b', 'high'), ('a', 'normal')]


def test_tie_uses_work_then_intent():
    rows = [row('a', work_id='b', intent_id='a'), row('a', work_id='a', intent_id='z'),
            row('a', work_id='a', intent_id='m')]
    for ordering in itertools.permutations(rows):
        picked, = preview(list(ordering))
        assert (picked['work_id'], picked['intent_id']) == ('a', 'm')


def test_exact_ties_are_stable():
    first = row('a', note='first')
    second = row('a', note='later')
    assert preview([first, second])[0]['note'] == 'first'


def test_flags_and_eligibility():
    rows = [row('a', dependencies_ready=False), row('b', blocked=True), row('c', kind='milestone'),
            row('d', state='running'), row('e', dependencies_ready=1), row('f', blocked=0),
            row('g', priority='low'), row('h', priority=None)]
    assert [v['project_id'] for v in preview(rows)] == ['h', 'g']


def test_unknowns_do_not_take_slots():
    cases = [row('outside'), row('b', priority='other'), row('a', work_id=''),
             row('c', intent_id=None), row('d', priority='low')]
    assert [v['project_id'] for v in preview(cases, slots=1)] == ['d']


def test_missing_flags():
    rows = [row('a'), row('b'), row('c')]
    rows[0].pop('dependencies_ready')
    rows[1].pop('blocked')
    assert [v['project_id'] for v in preview(rows)] == ['c']


def test_rows_are_copies():
    rows = [row('c'), row('b', priority='urgent')]
    original = deepcopy(rows)
    result = preview(rows)
    assert rows == original and result[0] is not rows[1]
    result[0]['state'] = 'taken'
    assert rows == original


def test_completed_and_waiting_are_ineligible():
    rows = [row('a', priority='urgent'), row('b'), row('c', priority='high')]
    heads = {key: key * 40 for key in 'abc'}
    deps = {'a': (), 'b': ('a',), 'c': ('b',)}
    answer = plan_project_wave(rows, heads=heads, dependencies=deps, verified={'a': heads['a']})
    assert [v['project_id'] for v in answer] == ['b']


def test_invalid_before_empty_result():
    with pytest.raises(ValueError):
        plan_project_wave([], heads={'a': 'a' * 40}, dependencies={'a': ('a',)}, verified={})


def test_duplicate_after_valid_prefix():
    heads = {key: key * 40 for key in 'ab'}
    with pytest.raises(ValueError):
        ready_pack_projects(heads, {'a': (), 'b': ('a', 'a')}, {}, slots=1)


def test_unhashable_dependencies():
    with pytest.raises(ValueError):
        ready_pack_projects({'a': 'a' * 40}, {'a': ([],)}, {})


def test_long_chain_with_every_head_verified():
    names = [f'n{i}' for i in range(1500)]
    heads = {key: f'{i:040x}' for i, key in enumerate(names)}
    deps = {key: (names[i - 1],) if i else () for i, key in enumerate(names)}
    assert ready_pack_projects(heads, deps, dict(heads)) == ()


def test_all_small_dags():
    names = 'abcd'
    heads = {key: key * 40 for key in names}
    possible = list(itertools.combinations(names, 2))
    for mask in range(1 << len(possible)):
        edges = [pair for i, pair in enumerate(possible) if mask & (1 << i)]
        deps = {key: tuple(a for a, b in edges if b == key) for key in names}
        for bits in range(16):
            verified = {key: heads[key] for i, key in enumerate(names) if bits & (1 << i)}
            if any(a not in verified and b in verified for a, b in edges):
                with pytest.raises(ValueError):
                    ready_pack_projects(heads, deps, verified)
            else:
                allowed = tuple(key for key in names if key not in verified
                                and set(deps[key]).issubset(verified))
                assert ready_pack_projects(heads, deps, verified) == allowed
'''


def generate(repo, folder, *, detail=DETAIL):
    require(git(repo, "rev-parse", REVISION + "^").strip() == PARENT, "wrong parent")
    files = updates.snapshot(repo, dict(parent=PARENT))
    require(corpus_id(files) == CORPUS, "the scheduling parent changed")
    ticket = updates.subject(repo, REVISION)
    run = decision.diagnose(repo, folder, files, ticket, parent_id=PARENT, revision_id=REVISION,
                            corpus=CORPUS, detail=detail, method="plan_project_wave",
                            relation="orders_selection", operation="schedule_rows")
    return files, ticket, run


def consecutive(repo, folder):
    """Start with the pre-decision parent. Only advance via generated edits."""
    from substrate.world_adapter import WorldAdapter

    current = updates.snapshot(repo, dict(parent=decision.PARENT))
    require(corpus_id(current) == decision.CORPUS, "wrong starting snapshot")
    commands = []
    results = []
    session = None
    for index, (task, previous, total) in enumerate(((decision, 33, 38), (batch, 38, 41), (None, 41, 65))):
        target, detail = (task.REVISION, task.DETAIL) if task else (REVISION, DETAIL)
        tests = {Path(TEST).name: version(repo, target, TEST)}
        ticket = updates.subject(repo, target)
        world = WorldAdapter.load(session) if session else WorldAdapter(seeds=())
        with closing(world):
            with history.observe(current, tests, "pytest", "src", records=True) as checks:
                ask = world.repair_code_change(ticket, current, checks=checks, budget=2)
            require(ask["status"] == "needs_clarification" and ask["trials"] == 0 and not ask["patch"],
                    f"missing clarification at {index}")
            session = folder / f"pending-{index}"
            world.save(session)
        with closing(WorldAdapter.load(session)) as world:
            with history.observe(current, tests, "pytest", "src", records=True) as checks:
                answer = world.clarify_code_repair(ask["request_id"], current, detail=detail, checks=checks, budget=2)
            require(answer["status"] == "proposed" and answer["trials"] == 2, f"failed request at {index}")
            applied = grade.patch(current, answer)
            require(applied["path"] == SOURCE, "unexpected scope")
            program = {SOURCE: applied["updated"]}
            command, = [n["attrs"]["replacement"] for n in answer["native_graph"]["nodes"]
                        if n["type"] == "CodeRepairCandidate"]
            commands.append(command)
            require(all(coding.propose(cmd, program)["status"] == "already_satisfied" for cmd in commands),
                    "earlier program lost after edit")
            session = folder / f"proposed-{index}"
            world.save(session)
        with closing(WorldAdapter.load(session)) as world:
            path = folder / Path(TEST).name
            path.write_bytes(tests[path.name].encode())
            verification = verify_proposal(world, answer["request_id"], answer, current, python_root="src",
                                           pytest_files=[path])
            session = folder / f"verified-{index}"
            world.save(session)
        before, after = (history.results(verification["observations"][k]) for k in ("parent", "candidate"))
        require(len(before) == total and sum(before.values()) == previous and all(after.values()),
                f"failed consecutive verification at {index}")
        current = {**current, **program}
        results.append(dict(target=target, reply=detail, patch_sha256=sha(answer["patch"].encode()),
                            corpus_sha256=corpus_id(current), commands_replayed=len(commands),
                            verified_after_restart=grade.outcome(before, after, before)))
    independent = measure(current, {"test_decision.py": decision.EXTRA, "test_batch.py": batch.EXTRA,
                                    "test_schedule.py": EXTRA})
    require(len(independent) == 29 and all(independent.values()), "earlier independent checks lost")
    return dict(parent=decision.PARENT, steps=results, extra_passed=len(independent))


# After opening the dependency of the published selectors, measure a second
# interpretation. These tests are for comparison, never for choosing a patch.
UPSTREAM_POLICY = EXTRA.split("def test_priority_precedes_lexical_cutoff")[0] + '''
def test_due_date_precedes_group():
    rows = [row('a'), row('b', due_date='2026-12-10'), row('c', due_date='2026-12-01')]
    assert [v['project_id'] for v in preview(rows)] == ['c', 'b', 'a']


def test_tie_uses_intent_then_work():
    rows = [row('a', intent_id='z', work_id='a'), row('a', intent_id='a', work_id='b')]
    picked, = preview(rows)
    assert picked['intent_id'] == 'a'


def test_reject_unpinned_even_if_blocked():
    with pytest.raises(ValueError):
        preview([row('outside', blocked=True)])


def test_reject_bad_priority_even_if_blocked():
    with pytest.raises(ValueError):
        preview([row('a', blocked=True, priority='other')])


def test_reject_duplicate_even_if_blocked():
    with pytest.raises(ValueError):
        preview([row('a'), row('a', blocked=True)])


def test_invalid_due_date():
    with pytest.raises(ValueError):
        preview([row('a', due_date='2025-02-29')])


def test_bad_identity():
    with pytest.raises(ValueError):
        preview([row('a', work_id=' ')])


def test_keep_rows_and_type():
    item = row('a')
    result = preview([item])
    assert isinstance(result, list) and result[0] is item


def test_not_ready():
    assert len(preview([row('a', blocked=True)])) == 0


def test_rank_before_limit():
    rows = [row('a'), row('b', priority='urgent')]
    assert preview(rows, slots=1)[0]['project_id'] == 'b'
'''


def probe(files, text):
    return measure(files, {"test_policy.py": text})


def controls(files, change, tests, parent, command):
    results = {}
    for name, old, new in [
        ("boolean_limit", "if type(slots) is not int or not 1 <= slots <= 6:\n        raise ValueError('slots must be an integer in 1..6.')",
         "if not isinstance(slots, int) or not 1 <= slots <= 6:\n        raise ValueError('slots must be an integer in 1..6.')"),
        ("stale_verification", " or verified[key] != pin", ""),
        ("duplicate_edge", "or len(set(parents)) != len(parents)", "or False"),
        ("missing_closure", "key in verified and any(node not in verified for node in parents)", "False"),
        ("cycle", "if visited != len(heads):", "if False:"),
        ("premature_limit", "if row['project_id'] not in allowed:", "if row['project_id'] not in sorted(allowed)[:slots]:"),
        ("default_priority", "priority = 'normal'", "priority = 'low'"),
        ("truthy_flags", "row.get('dependencies_ready') is not True", "not row.get('dependencies_ready')"),
        ("tie_order", "order[priority], row['project_id'], row['work_id'], row['intent_id']",
         "order[priority], row['project_id'], row['intent_id'], row['work_id']"),
        ("skip_ranking", "ranked.sort(key=lambda entry: entry[0])", "pass"),
        ("last_tie", "ranked.sort(key=lambda entry: entry[0])", "ranked.reverse()\n    ranked.sort(key=lambda entry: entry[0])"),
        ("repeat_group", "if key in chosen:", "if False:"),
        ("return_input_row", "result.append(dict(row))", "result.append(row)"),
    ]:
        broken = sdk.without(change, SOURCE, old, new)
        replay = coding.propose(command, broken)
        require(replay["status"] == "needs_clarification" and not replay["patch"], "accepted partial replay")
        observation = measure({**files, **broken}, {**tests, "test_policy.py": EXTRA})
        observed = {key: observation[key] for key in parent}
        require(len(observation) == len(parent) + 14 and not all(observation.values()), f"checks missed {name}")
        results[name] = dict(withheld_on_replay=True, published_failures=len(parent) - sum(observed.values()),
                             extra_failures=14 - (sum(observation.values()) - sum(observed.values())))
    return results


FULL_POLICY = ("Rank by priority urgent high normal low default normal then earliest due_date missing last "
               "then project_id intent_id work_id for kind task state queued when dependencies_ready unless "
               "blocked reject invalid and duplicate rows return originals as list")


def instructed(repo, tests, parent, actual, extra, intended):
    with tempfile.TemporaryDirectory() as tmp:
        files, _, (change, command, before, after, _, patch) = generate(repo, Path(tmp), detail=FULL_POLICY)
    proposed = {**files, **change}
    require((before, after) == (parent, actual) and probe(proposed, UPSTREAM_POLICY) == intended
            and probe(proposed, EXTRA) == extra, "the second policy must match both sets of outcomes")
    omissions = {}
    for name, detail in [
        ("ignore_dates", FULL_POLICY.replace("earliest due_date missing last then ", "")),
        ("swap_tie_keys", FULL_POLICY.replace("intent_id work_id", "work_id intent_id")),
        ("skip_malformed", FULL_POLICY.replace(" reject invalid and duplicate rows", "")),
        ("return_copies", FULL_POLICY.replace(" return originals as list", "")),
    ]:
        # Vary only instructions. Each order is independently reconstructed from
        # the same local source through the normal direct planner.
        alternative = command.replace(FULL_POLICY, detail)
        answer = coding.propose(alternative, {SOURCE: files[SOURCE]})
        revision, = answer["revisions"]
        edited = {**files, SOURCE: revision["updated"]}
        observed = probe(edited, UPSTREAM_POLICY)
        require(observed.keys() == intended.keys() and not all(observed.values())
                and measure(edited, tests) == actual, "a counterfactual must distinguish the missing clause")
        omissions[name] = [key for key, ok in observed.items() if not ok]
    return dict(reply=FULL_POLICY, recovered=command, patch_sha256=patch,
                updated_sha256=sha(change[SOURCE].encode()), matches_both_probe_suites=True,
                verified_after_restart=grade.outcome(parent, actual, parent), missing_clauses=omissions)


def run(siblings, output):
    require(not output.exists(), "choose a fresh output")
    engine = sha(coding._ENGINE.read_bytes())
    repo = siblings / "ozagia"
    with tempfile.TemporaryDirectory() as tmp:
        files, ticket, (change, command, parent, actual, question, patch) = generate(repo, Path(tmp))
        series = consecutive(repo, Path(tmp))
    tests = {Path(TEST).name: version(repo, REVISION, TEST)}
    # The published runner imports a helper added in the same commit.
    dependency = "src/ozagia/core/project_backlog.py"
    reference = {path: version(repo, REVISION, path) for path in (SOURCE, dependency)}
    upstream = {**files, **reference}
    proposed = {**files, **change}
    require(len(parent) == 65 and sum(parent.values()) == 41 and all(actual.values())
            and actual == measure(upstream, tests), "unexpected results on published tests")
    independent = probe(proposed, EXTRA)
    intended = probe(upstream, UPSTREAM_POLICY)
    require(len(independent) == 14 and all(independent.values()), "wrong independent checks")
    require(len(intended) == 10 and all(intended.values()), f"wrong upstream policy probes {intended}")
    mutations = controls(files, change, tests, parent, command)
    extra = probe(upstream, EXTRA)
    alternate = instructed(repo, tests, parent, actual, extra, intended)
    comparison = probe(proposed, UPSTREAM_POLICY)
    meta = history.identity(files, tests, "pytest", "src", ticket)
    require(sha(coding._ENGINE.read_bytes()) == engine, "editor changed during the run")
    return write(output, dict(schema="ocelot.behaviour.schedule.v2", engine_sha256=engine, **meta,
                              ticket=ticket, question=question, reply=DETAIL, parent=PARENT, id=REVISION,
                              recovered=command, patch_sha256=patch, updated_sha256=sha(change[SOURCE].encode()),
                              reference_sha256={path: sha(src.encode()) for path, src in reference.items()},
                              controls=mutations, consecutive=series,
                              agreement=grade.agreement(change, {SOURCE: reference[SOURCE]}),
                              extra_sha256=sha(EXTRA.encode()), proposed_with_extra=independent,
                              published_with_extra=extra, published_policy=intended,
                              proposed_with_published_policy=comparison, instructed=alternate,
                              published_policy_sha256=sha(UPSTREAM_POLICY.encode()),
                              verified_after_restart=grade.outcome(parent, actual, parent)))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--siblings", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    print(run(args.siblings, args.output))
