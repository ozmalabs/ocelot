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
