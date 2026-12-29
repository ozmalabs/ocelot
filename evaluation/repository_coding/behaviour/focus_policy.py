"""Independent probes based on the subsequently opened policy. Guest only."""
import asyncio

import pytest

from test_model import app, choose, view  # noqa: F401. pytest needs the fixture.


@pytest.mark.parametrize("actor", ["u" * 129, "u" * 255, "a\tb", "a\nb", "p\x00q", "u" * 256],
                         ids=["129", "255", "tab", "newline", "nul", "256"])
async def test_label_domain(app, actor):
    await choose(app, "ab", actor)
    assert view(app, actor) == ([("a", "b")] if len(actor) <= 255 and actor.isprintable() else [])


@pytest.mark.parametrize("key", [" bad", "x" * 256, "", "a\nb"], ids=["padded", "long", "empty", "newline"])
async def test_bad_item_severs_link(app, key):
    await choose(app, "ab")
    app.nodes[key] = app.nodes["a"]
    await choose(app, [key, "c", "d"])
    assert view(app, visible=set(app.nodes)) == [("c", "d")]


@pytest.mark.parametrize("other", ["other", "", " " * 3, None], ids=["other", "empty", "padded", "anonymous"])
async def test_repeat_is_a_noop(app, other):
    await choose(app, "ab")
    await choose(app, "b", other)
    assert view(app) == [("a", "b")]
    assert not view(app, other)
    await choose(app, "c")
    assert view(app) == [("b", "c"), ("a", "b")]


async def test_failed_repeat_still_resets(app, monkeypatch):
    await choose(app, "ab")

    def fail(*args):
        raise RuntimeError()

    with monkeypatch.context() as patch:
        patch.setattr(app.monitoring_journal, "append", fail)
        with pytest.raises(RuntimeError):
            await choose(app, "b", None)
    await choose(app, "c")
    assert view(app) == []


async def test_serialized_completion(app, monkeypatch):
    await choose(app, "ab")
    paused, release, started = asyncio.Event(), asyncio.Event(), asyncio.Event()
    put = app.events.put

    async def delay(record):
        if record.get("node_id") == "c":
            paused.set()
            await release.wait()
        await put(record)

    async def competing():
        started.set()
        await choose(app, "d")

    monkeypatch.setattr(app.events, "put", delay)
    first = asyncio.create_task(choose(app, "c"))
    pending = [first]
    try:
        await asyncio.wait_for(paused.wait(), 2)
        pending.append(asyncio.create_task(competing()))
        await asyncio.wait_for(started.wait(), 2)
        assert app.active_node_id == "c"
        assert not view(app)
    finally:
        release.set()
        await asyncio.wait_for(asyncio.gather(*pending), 2)
    assert view(app) == [("c", "d"), ("b", "c"), ("a", "b")]


async def test_remove_waits_behind_a_switch(app, monkeypatch):
    await choose(app, "ab")
    paused, release, started = asyncio.Event(), asyncio.Event(), asyncio.Event()
    put = app.events.put

    async def delay(record):
        if record.get("node_id") == "c":
            paused.set()
            await release.wait()
        await put(record)

    async def remove():
        started.set()
        await app.remove_node("c")

    monkeypatch.setattr(app.events, "put", delay)
    first = asyncio.create_task(choose(app, "c"))
    pending = [first]
    try:
        await asyncio.wait_for(paused.wait(), 2)
        pending.append(asyncio.create_task(remove()))
        await asyncio.wait_for(started.wait(), 2)
        assert "c" in app.nodes
    finally:
        release.set()
        await asyncio.wait_for(asyncio.gather(*pending), 2)
    assert not view(app) and app.active_node_id is None


async def test_distinct_event_times(app):
    import time

    await choose(app, "a")
    windows = []
    for item in "bcd":
        start = time.time()
        await choose(app, item)
        windows.insert(0, (start, time.time()))
        await asyncio.sleep(0.002)
        await choose(app, item)
    rows = app.focus_history.recent(user_id="first", visible_node_ids=set("abcd"), active_node_id="d")
    assert len(rows) == 3
    for row, (start, end) in zip(rows, windows):
        assert start <= row["timestamp"] <= end


@pytest.mark.parametrize("seed", (97, 109, 131, 139, 151, 167, 179, 199))
async def test_serial_policy_walk(app, seed, monkeypatch):
    """Use complete visits to model expected rows. No helper method calls."""
    from itertools import takewhile
    from random import Random

    rng = Random(seed)
    valid = ("first", "second", "w" * 255)
    others = (" ", "", "x" * 256, "n\no", None)
    actor, owner, active, visits = "first", None, None, []

    def fail(*args):
        raise RuntimeError("aborted")

    for _ in range(128):
        item = rng.choice("abcd")
        move = rng.randrange(16)
        if move == 0:
            with pytest.raises(KeyError):
                await choose(app, "?", actor)
        elif move in (1, 2):
            old = app.nodes[item]
            await app.remove_node(item)
            await app.add_node(old)
            if item == active:
                active = owner = None
                visits = []
            elif item in visits:
                visits = visits[len(visits) - visits[::-1].index(item):]
        elif move == 3:
            with monkeypatch.context() as patch:
                patch.setattr(app.monitoring_journal, "append", fail)
                with pytest.raises(RuntimeError):
                    await choose(app, item, actor)
            active, owner, visits = item, None, []
        else:
            if move in (4, 5):
                actor = rng.choice(valid)
            elif move == 6:
                actor = rng.choice(others)
            await choose(app, item, actor)
            if item != active:
                if actor not in valid or actor != owner:
                    visits = []
                owner = actor if actor in valid else None
                if owner:
                    visits.append(item)
                active = item

        assert app.active_node_id == active
        mask = {key for key in "abcd" if rng.randrange(4)}
        for allowed in (set("abcd"), mask):
            tail = list(takewhile(allowed.__contains__, reversed(visits)))
            for viewer in valid:
                expected = list(zip(tail[1:], tail))[:32] if viewer == owner else []
                assert view(app, viewer, allowed) == expected
