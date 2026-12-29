"""Additional checks for all four proposals in the third library trial."""

PROBES = {
    "dcf0a0137b62d5a2d7bfea842d60cc529ebfba2e": """
from tinydb.utils import LRUCache


class NoTruth:
    def __bool__(self):
        raise AssertionError('an existing value need not support a truth test')


def test_refresh_null_key_before_eviction():
    cache = LRUCache(2)
    cache['a'] = None
    cache['b'] = 1
    cache['a'] = 2
    assert cache.lru == ['b', 'a']
    cache['c'] = 3
    assert 'b' not in cache and cache['a'] == 2


def test_ignore_truthiness():
    for previous in (0, [], '', NoTruth()):
        cache = LRUCache(2)
        cache['a'] = previous
        cache['b'] = 4
        cache['a'] = 5
        assert cache.lru == ['b', 'a']
""",
    "781fb6ca72ee9e26389d3c162854bbf1c570b15d": """
from tinydb.utils import LRUCache


def test_value_that_is_also_a_key():
    cache = LRUCache(2)
    cache['a'] = 1
    cache['b'] = 2
    cache['a'] = 'b'
    assert cache.lru == ['b', 'a']
    assert cache['a'] == 'b'


def test_value_without_hash():
    cache = LRUCache(2)
    cache['a'] = 1
    cache['a'] = ['new']
    assert cache['a'] == ['new']


def test_replace_an_entry_with_a_falsy_old_value():
    cache = LRUCache(2)
    cache['a'] = False
    cache['b'] = 2
    cache['a'] = 3
    assert cache.lru == ['b', 'a']
""",
    "e83efcdf7df0a57db52c650f4bdf4fd9ae084f87": """
import re
from tinydb import Query


def test_equivalent_operations_can_share_an_entry():
    for method in ('matches', 'search'):
        key = getattr(Query().title, method)('foo')
        again = getattr(Query().title, method)('foo', flags=0)
        assert key == again
        assert {key: 'first'}[again] == 'first'


def test_distinct_options_cannot_share_an_entry():
    for method in ('matches', 'search'):
        make = getattr(Query().title, method)
        regular, folded = make('foo'), make('foo', re.IGNORECASE)
        assert not regular({'title': 'FOO'}) and folded({'title': 'FOO'})
        assert regular != folded
        assert len({regular: 'literal', folded: 'any'}) == 2


def test_field_and_operation_still_matter():
    assert len({Query().title.search('foo'), Query().title.matches('foo'),
                Query().name.search('foo')}) == 3
""",
    "13065174b69ff9b412795b1bc043d0acedfdf6d6": """
from pyparsing.util import LRUMemo, _flatten, _collapse_string_to_ranges


def test_capacity_matches_class_description():
    memo = LRUMemo(3)
    for i in range(8):
        memo[i] = str(i)
        del memo[i]
    assert list(memo._memory) == [5, 6, 7]


def test_deep_input():
    value = 'end'
    for _ in range(1500):
        value = [value]
    assert _flatten([0, value, 1]) == [0, 'end', 1]


def test_duplicates_and_separate_runs():
    assert _collapse_string_to_ranges('bbacc') == 'a-c'
    assert _collapse_string_to_ranges('cbaxyz') == 'a-cx-z'
""",
}
