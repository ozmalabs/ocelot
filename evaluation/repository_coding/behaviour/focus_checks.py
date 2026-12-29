"""Independent checks for a disposable controller. Only run inside the focus guest."""

import asyncio
from itertools import takewhile
from random import Random

import pytest

from focus_history import MAX_TRANSITIONS
from state import AppState, NodeInfo


@pytest.fixture
async def app(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    state = AppState(tmp_path / "tokens.json")
    for key in "abcd":
        await state.add_node(NodeInfo(key, "localhost", 7331, "compute", "test", "1", 1))
    return state


def view(app, actor="first", visible=frozenset("abcd")):
    entries = app.focus_history.recent(
        user_id=actor, visible_node_ids=visible, active_node_id=app.active_node_id
    )
    for entry in entries:
        assert set(entry) == {"from_node_id", "to_node_id", "timestamp", "evidence"}
        assert entry["evidence"] == "controller.active_node_changed"
        assert entry["timestamp"] > 0
    return [(row["from_node_id"], row["to_node_id"]) for row in entries]


async def choose(app, route, actor="first"):
    for item in route:
        await app.set_active_node(item, user_id=actor)


class Visits:
    """An unbounded sequence of successful visits. Only form pairs at query time."""

    def __init__(self):
        self.section = []
        self.person = None

    def visit(self, item, person):
        if type(person) is not str or not (0 < len(person) <= 128) or person != person.strip():
            person = None
        if person != self.person or person is None:
            self.section.clear()
        self.person = person
        if person and self.section[-1:] != [item]:
            self.section.append(item)

    def offline(self, item):
        while item in self.section:
            del self.section[:self.section.index(item) + 1]

    def sample(self, person, visible):
        trail = list(takewhile(visible.__contains__, reversed(self.section)))
        return list(zip(trail[1:], trail))[:MAX_TRANSITIONS] if person == self.person else []


@pytest.mark.parametrize("seed", (19, 41, 67, 83))
async def test_walk(app, seed):
    rng = Random(seed)
    visits = Visits()
    person = "first"
    for _ in range(96):
        item = rng.choice("abcd")
        action = rng.randrange(12)
        if action == 0:
            node = app.nodes[item]
            await app.remove_node(item)
            visits.offline(item)
            await app.add_node(node)
        elif action == 1:
            with pytest.raises(KeyError):
                await choose(app, "x", "other")
        else:
            if action in (2, 3):
                person = rng.choice(("first", "other", None, "first ", ""))
            await choose(app, item, person)
            visits.visit(item, person)
        visible = {k for k in "abcd" if rng.randrange(3)}
        for viewer in ("first", "other"):
            for mask in (visible, set("abcd")):
                assert view(app, viewer, mask) == visits.sample(viewer, mask)


async def test_retention_and_ownership_boundary(app):
    assert MAX_TRANSITIONS == 32
    identifier = "q" * 128
    await choose(app, "abcd" * 10, identifier)
    assert view(app, identifier) == [("c", "d"), ("b", "c"), ("a", "b"), ("d", "a")] * 8
    await choose(app, "ab", identifier + "q")
    assert not view(app, identifier + "q")
    assert not view(app, identifier)


async def test_same_value_change_of_owner(app):
    await choose(app, "abc")
    await choose(app, "c", "other")
    assert not view(app) and not view(app, "other")
    await choose(app, "d", "other")
    assert view(app, "other") == [("c", "d")]


async def test_legacy_calls_break_the_chain(app):
    await choose(app, "ab")
    await app.set_active_node("b")
    await choose(app, "ca")
    assert view(app) == [("c", "a")]


async def test_overlap_does_not_commit_a_stale_visit(app, monkeypatch):
    await choose(app, "ab")
    paused, release = asyncio.Event(), asyncio.Event()
    put = app.events.put

    async def delay(record):
        if record.get("node_id") == "c":
            paused.set()
            await release.wait()
        await put(record)

    monkeypatch.setattr(app.events, "put", delay)
    task = asyncio.create_task(choose(app, "c"))
    try:
        await asyncio.wait_for(paused.wait(), 2)
        assert not view(app)
        await asyncio.wait_for(choose(app, "da"), 2)
    finally:
        release.set()
        await asyncio.wait_for(task, 2)
    assert app.active_node_id == "a"
    assert view(app) == [("d", "a")]


async def test_removal_during_an_unfinished_visit(app, monkeypatch):
    await choose(app, "ab")
    put = app.events.put

    async def offline(record):
        if record.get("type") == "node.switched":
            old = app.nodes["c"]
            await app.remove_node("c")
            await app.add_node(old)
        await put(record)

    with monkeypatch.context() as patch:
        patch.setattr(app.events, "put", offline)
        await choose(app, "c")
    assert app.active_node_id is None
    await choose(app, "da")
    assert view(app) == [("d", "a")]


async def test_after_real_cancellation(app, monkeypatch):
    await choose(app, "ab")
    entered = asyncio.Event()

    async def blocked(record):
        entered.set()
        await asyncio.Event().wait()

    with monkeypatch.context() as patch:
        patch.setattr(app.events, "put", blocked)
        task = asyncio.create_task(choose(app, "c"))
        try:
            await asyncio.wait_for(entered.wait(), 2)
        finally:
            task.cancel()
            with pytest.raises(asyncio.CancelledError):
                await task
    await choose(app, "da")
    assert view(app) == [("d", "a")]
