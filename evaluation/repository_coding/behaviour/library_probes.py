"""Extra checks for four initial proposals and seven further development cases."""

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


# Seven further cases opened after scoring. Preserve the original four
# probes above, including the one for a subsequently withheld change.
DEVELOPMENT = {
    "f3b18d2a36c088ebe306df5c18791bf9fa49cd3a": """
from tinydb.queries import Query


class Specialized(Query):
    def lower_name(self):
        return self == 'lucy'


def test_subclass_survives_nested_access():
    q = Specialized()
    assert type(q.name) is Specialized and type(q['part'].value) is Specialized
    assert q.name.lower_name()({'name': 'lucy'})
    assert not q.name.lower_name()({'name': 'LUCY'})


def test_siblings_start_with_the_same_root():
    root = Specialized()
    assert type(Query().field) is Query
    assert (root.foo == 3)({'foo': 3}) and (root.bar == 4)({'bar': 4})
""",
    "6d7c4fc3e04d398b1282876514660a33a7897b41": """
from tinydb.queries import is_sequence


def test_scalar_iterables():
    assert not any(is_sequence(v) for v in ('xy', '', b'a', bytearray(b'x'), {1}, {1: 2}, iter([2])))


def test_sequence_implementations():
    assert all(is_sequence(v) for v in ([], ['a'], (), range(2), memoryview(b'x')))
""",
    "72d3396374d16be0c8039708860f765c686acae5": """
from tempfile import TemporaryDirectory
from pathlib import Path
from tinydb.storages import JSONStorage


def test_independent_encoder_arguments():
    with TemporaryDirectory() as folder:
        first, second = (Path(folder) / name for name in ('one', 'two'))
        a = JSONStorage(str(first), indent=2, ensure_ascii=False)
        b = JSONStorage(str(second), sort_keys=True)
        try:
            data = {'z': 'é', 'a': 4}
            a.write(data)
            b.write(data)
            assert 'é' in first.read_text() and len(first.read_text().splitlines()) == 4
            assert 'é' not in second.read_text() and second.read_text().startswith('{"a"')
            assert a.read() == b.read() == data
        finally:
            a.close()
            b.close()
""",
    "19066e03139e904c24410e23901e4b069d715a2e": """
import pytest
from tinydb.utils import LRUCache


def test_cached_falsy_values_refresh_the_key():
    marker = object()
    for item in (None, False, 0, '', [], {}, marker):
        cache = LRUCache(2)
        cache['entry'] = item
        cache['other'] = 42
        assert cache.get('entry', marker) is item
        cache['new'] = 3
        assert 'other' not in cache
        assert cache['entry'] is item


def test_missing_key_preserves_fallback_and_order():
    cache = LRUCache(2)
    marker = object()
    cache['a'] = None
    cache['b'] = 1
    assert cache.get('missing', marker) is marker
    with pytest.raises(KeyError) as caught:
        cache['missing']
    assert caught.value.args == ('missing',)
    assert cache.lru == ['a', 'b']
""",
    "2b3fabd01cec3f6803ec7d255bf0436476c2b812": """
import pytest
from lark.tree import Tree
from lark.visitors import Discard, Transformer, VisitError


class Filter(Transformer):
    def skip(self, children):
        raise Discard()

    def fail(self, children):
        raise ValueError('bad input')


def test_only_dropped_children_are_removed():
    tree = Tree('root', [1, Tree('skip', []), 3, Tree('skip', [])])
    assert Filter().transform(tree).children == [1, 3]


def test_other_failures_still_wrapped():
    with pytest.raises(VisitError) as raised:
        Filter().transform(Tree('fail', []))
    assert isinstance(raised.value.orig_exc, ValueError)
    assert raised.value.orig_exc.args == ('bad input',)
""",
    "c9e3d0e62b936c960cf35a36ba3b76a19fdc5d7e": """
from tinydb.queries import Query, QueryHas, where


def test_substring_and_nested_access():
    assert where('word').contains('bc')({'word': 'abc'})
    assert not where('word').matches('bc')({'word': 'abc'})
    assert where('entry').has('word').contains('bc')({'entry': {'word': 'abc'}})


def test_old_name_removed():
    assert not hasattr(Query, 'search') and not hasattr(QueryHas, 'search')


def test_documentation_updated():
    assert '.contains(' in Query.contains.__doc__
    assert 'Query.search' not in QueryHas.contains.__doc__
""",
    "0e1ba9ca1f1e10e8db2758bea346945a8e80d958": """
from tinydb.queries import where


def test_repeated_display_preserves_nested_access():
    query = where('a').has('b').has('c')
    original = query._path[:]
    labels = [repr(query) for _ in range(4)]
    assert len(set(labels)) == 1 and query._path == original
    assert query({'a': {'b': {'c': 3}}})


def test_extend_after_display():
    query = where('a').has('b')
    repr(query)
    query.has('c')
    assert query._path == ['a', 'b']
""",
}
