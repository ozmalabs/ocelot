"""Measure the scheduler in isolation, then replay all three ProjectRunner changes."""
import argparse
from pathlib import Path
import tempfile

from domains import repository_coding as coding
from domains.repository_checks import corpus_id, sha
from ..repair.fixtures import write
from ..run import require
from ..transfer import sibling_history as history, updates
from ..transfer.inputs import git, version
from . import batch, decision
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


def generate(repo, folder):
    require(git(repo, "rev-parse", REVISION + "^").strip() == PARENT, "wrong parent")
    files = updates.snapshot(repo, dict(parent=PARENT))
    require(corpus_id(files) == CORPUS, "the scheduling parent changed")
    ticket = updates.subject(repo, REVISION)
    run = decision.diagnose(repo, folder, files, ticket, parent_id=PARENT, revision_id=REVISION,
                            corpus=CORPUS, detail=DETAIL, method="plan_project_wave",
                            relation="orders_selection", operation="schedule_rows")
    return files, ticket, run
