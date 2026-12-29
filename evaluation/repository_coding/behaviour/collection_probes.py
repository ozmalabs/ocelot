"""Additional comparisons after all three editor submissions were sealed."""

PROBES = {
    "ae194583e915d2c427637fa2cbef4e5c21b2fde8": """
from cacheout import Cache


def test_constructor_observes_override():
    class Limited(Cache):
        def configure(self, **kwargs):
            kwargs["maxsize"] = 7
            super().configure(**kwargs)
    cache = Limited(maxsize=11)
    assert cache.maxsize == 7


def test_keep_older_items_and_timer():
    timer = lambda: 23
    cache = Cache(maxsize=7, timer=timer)
    cache.set("key", 1)
    cache.configure(ttl=3)
    assert cache.timer is timer and cache.maxsize == 7 and cache.get("key") == 1


def test_removed_method():
    assert not hasattr(Cache(), "setup")
""",
}

DEVELOPMENT = {
    "7edf6b2e6afebb3ad59e270c4c92e61e7b3890f0": """
from cacheout import Cache, CacheManager
import pytest


class Guard:
    depth = 0
    def __enter__(self):
        self.depth += 1
    def __exit__(self, *args):
        self.depth -= 1


def test_creation_and_lookup_are_inside_same_guard():
    entries = []
    guard = Guard()
    def make(**opts):
        entries.append(guard.depth)
        return Cache(**opts)
    manager = CacheManager(cache_class=make)
    manager._lock = guard
    manager.configure("x")
    manager.configure("x", ttl=2)
    assert len(entries) == 1 and entries[0] > 0 and guard.depth == 0
    assert manager["x"].ttl == 2


def test_failure_releases_guard_without_installing():
    guard = Guard()
    def make():
        assert guard.depth
        raise ValueError()
    manager = CacheManager(cache_class=make)
    manager._lock = guard
    with pytest.raises(ValueError):
        manager.configure("x")
    assert "x" not in manager and guard.depth == 0
""",
    "0f4c82ca1161734813d72458b97d7d410bfe866d": """
from cacheout import Cache


def test_resume_does_not_imply_enabled():
    tracker = Cache().stats
    tracker.disable()
    tracker.resume()
    assert tracker.is_active() is False


def test_paused_and_enabled():
    tracker = Cache().stats
    tracker.pause()
    tracker.enable()
    assert tracker.is_active() is False
    tracker.resume()
    assert tracker.is_active() is True


def test_queries_are_read_only():
    tracker = Cache().stats
    tracker.enable()
    tracker.resume()
    tracker.inc_hits(5)
    assert tracker.is_active() is True and tracker.is_active() is True
    assert tracker.info().hits == 5
""",
    "bdbdeec604368ce0ffd5440d13f11441d98dd697": """
from cacheout import Cache, LRUCache


def test_inherited_method_uses_the_same_storage():
    for cls in [Cache, LRUCache]:
        cache = cls()
        cache.set("key", 0)
        cache.set("key", 1)
        assert cache.size() == 1
        cache.delete("key")
        assert cache.size() == 0


def test_no_inherited_old_name():
    assert not hasattr(LRUCache(), "count")
""",
    "1fbd7fac53bd762fe190ffb3bea4c4c051defadf": """
import copy
from addict import Dict


def test_detach_mutable_children():
    data = Dict()
    data.x.y = [1]
    new = copy.deepcopy(data)
    new.x.y.append(2)
    assert type(new) is Dict and data.x.y == [1]


def test_repeated_references():
    data = Dict()
    class Box:
        pass
    values = Box()
    data["a"] = data["b"] = values
    assert data.a is data.b
    replica = copy.deepcopy(data)
    assert replica.a is replica.b and replica.a is not data.a
""",
    "ec52a653e112347a21881d02f0012d08d204f468": """
from addict import Dict


def test_pairs_and_precedence():
    data = Dict({"a": 0}, ("a", 1), ("b", 2), b=3)
    assert data == {"a": 1, "b": 3}


def test_values_of_later_arguments_converted():
    data = Dict({}, {"one": {"two": 3}})
    assert data.one.two == 3
""",
    "226ff29caacafc01a57bb91f654dc40f338e6d96": """
import pytest
from addict import Dict


def test_empty_has_additive_identity():
    for value in [0, None, [], (1,)]:
        assert (Dict() + value) is value


def test_nonempty_rejects_even_if_false_value():
    with pytest.raises(TypeError):
        Dict({"a": False}) + 1
""",
    "462e867950883c8ffbcfff715efd767b20c6c749": """
import pickle
from cachetools.keys import hashkey, typedkey


def test_local_round_trip_does_not_copy_cached_result():
    for build in [hashkey, typedkey]:
        key = build(1, name="x")
        lookup = {key: "hit"}
        result = pickle.loads(pickle.dumps(key))
        assert not vars(result) and lookup[result] == "hit"


def test_different_keyword_orders_still_agree():
    old = hashkey(a=1, b=2)
    assert pickle.loads(pickle.dumps(old)) == hashkey(b=2, a=1)
""",
    "83ed348195a432d7794862527b1361a736118256": """
from cacheout import Cache, LFUCache


class Tagged(Cache):
    def set(self, key, value, ttl=None):
        self.changes.append((key, value, ttl))
        super().set(key, value, ttl=ttl)


def test_argument_flow_and_one_hook_per_key():
    cache = Tagged()
    cache.changes = []
    cache.set_many({"a": False, "b": 5}, ttl=40)
    cache.set_many({}, ttl=9)
    assert cache.changes == [("a", False, 40), ("b", 5, 40)]
    assert cache.get("a") is False


def test_batch_and_singles_have_the_same_eviction_behavior():
    left, right = LFUCache(maxsize=3), LFUCache(maxsize=3)
    for data in [dict(a=2, b=0), dict(c=4, a=9), dict(d=6)]:
        left.set_many(data)
        for k, v in data.items():
            right.set(k, v)
    assert list(left.items()) == list(right.items())
""",
    "bf3b6673e4d28e19333464f5a662bef3bd564263": """
from more_itertools.recipes import partition


def test_mixed_stream_consumed_in_reverse_order():
    false, true = partition(None, iter([False, "x", (), None, 5, 0]))
    assert list(true) == ["x", 5]
    assert list(false) == [False, (), None, 0]


def test_false_predicate_object_is_still_callable():
    class Predicate:
        def __bool__(self):
            raise AssertionError("do not inspect truthiness")
        def __call__(self, n):
            return n == 0
    left, right = partition(Predicate(), [0, 1])
    assert list(left) == [1] and list(right) == [0]


def test_lazy_even_with_no_predicate():
    seen = []
    def stream():
        for n in [1, 2, 0, 4]:
            seen.append(n)
            yield n
    left, right = partition(None, stream())
    assert not seen
    assert next(right) == 1 and seen == [1]
    assert next(left) == 0 and seen == [1, 2, 0]
""",
    "9dda91f99b2adc5aec772bae24908dbb31fdb130": """
from cachetools import cachedmethod


class Adder:
    def __init__(self):
        self.store = {}

    @cachedmethod(lambda self: self.store, key=lambda obj, value: (obj, value))
    def double(self, value):
        return value * 2


def test_custom_policy_receives_instance():
    test = Adder()
    assert test.double(3) == 6 and test.store == {(test, 3): 6}


def test_default_still_omits_unhashable_owner():
    class Counter:
        __hash__ = None
        @cachedmethod(lambda self: self.store)
        def inc(self, key):
            return key + 1
    obj = Counter()
    obj.store = {}
    assert obj.inc(2) == 3
""",
    "5e9322318843e507361583c93fcdfc111f48a47e": """
from addict import Dict


def test_fresh_outer_object_preserving_shared_nested_identity():
    obj = Dict({"key": {"other": [1]}})
    other = obj.copy()
    assert other is not obj and other.key is obj.key
    other.extra = 2
    assert "extra" not in obj


def test_copy_of_subtype():
    class Config(Dict):
        pass
    value = Config()
    value.name = "x"
    assert type(value.copy()) is Config
""",
}
