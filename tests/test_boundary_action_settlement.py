"""Shared Game providers must reach a fixed point without erasing a probe."""
import pytest

from substrate.seed_loader import manifest_for
from substrate.world_adapter import WorldAdapter


@pytest.fixture(params=[("world_curiosity", "stage2_boundary"),
                        ("stage2_boundary", "world_curiosity")])
def game(request):
    agent = WorldAdapter(seeds=())
    inner = agent.inner
    for sid in request.param:
        seed = manifest_for(sid)
        result = inner.load_seed_manifest(seed, agent.agent)
        assert result["rules"] == len(seed["rules"])
    world = agent.s.add_node("WorldInstance", {
        "world_type": "Game", "h": 6, "w": 6, "frame": 3, "last_action": "Up"})
    inner.add_edge_unchecked(agent.agent, "inhabits", world)
    actions = []
    for i, (name, dy) in enumerate([("Up", -1), ("Down", 1)]):
        node = agent.s.add_node("Action", {
            "name": name, "idx": i, "interaction": 1.0, "dcy": dy, "dcx": 0})
        inner.add_edge_unchecked(world, "has_action", node)
        actions.append(node)
    return agent, world, actions


def settle(agent, world):
    steps = agent.tick(max_steps=128)
    assert steps < 128
    assert agent.tick(max_steps=128) == 0
    return agent.s.node(world)["attrs"].get("chosen_action")


def test_exploration_keeps_control_without_projected_positions(game):
    agent, world, actions = game
    agent.inner.set_attr(world, "babble_stamp", 3)
    agent.inner.set_attr(world, "forced_action", "Left")
    assert settle(agent, world) == "Left"
    for node in actions:
        assert "terminates" not in agent.s.node(node)["attrs"]


def test_only_current_projections_can_select_a_surviving_direction(game):
    agent, world, (up, down) = game
    region = agent.s.add_node("Region", {"cy": 1, "cx": 2, "respond_votes": 2})
    agent.inner.add_edge_unchecked(world, "has_region", region)
    assert settle(agent, world) == "Down"
    assert agent.s.node(up)["attrs"]["terminates"] == 1
    assert agent.s.node(down)["attrs"]["terminates"] == 0
    agent.inner.set_attr(world, "babble_stamp", 3)
    agent.inner.set_attr(world, "forced_action", "Left")
    assert settle(agent, world) == "Left"
    agent.inner.set_attr(world, "frame", 4)
    agent.inner.set_attr(world, "chosen_action", "")
    agent.inner.set_attr(region, "respond_votes", 0)
    assert settle(agent, world) == ""
    agent.inner.set_attr(region, "cy", 4)
    agent.inner.set_attr(region, "respond_votes", 3)
    assert settle(agent, world) == "Up"


def test_two_incompatible_controlled_regions_cannot_oscillate(game):
    agent, world, actions = game
    for y in [1, 4]:
        region = agent.s.add_node("Region", {"cy": y, "cx": 2, "respond_votes": 2})
        agent.inner.add_edge_unchecked(world, "has_region", region)
    agent.inner.set_attr(world, "chosen_action", "stay")
    assert settle(agent, world) == "stay"
    assert all("predicted_cy" not in agent.s.node(node)["attrs"] for node in actions)


def test_empty_or_fully_blocked_choices_cannot_erase_an_existing_action(game):
    agent, world, (up, down) = game
    agent.inner.set_attr(world, "chosen_action", "stay")
    region = agent.s.add_node("Region", {"cy": 1, "cx": 1, "respond_votes": 2})
    agent.inner.add_edge_unchecked(world, "has_region", region)
    agent.inner.set_attr(down, "dcy", 20)
    assert settle(agent, world) == "stay"
    assert all(agent.s.node(a)["attrs"]["terminates"] for a in (up, down))
    agent.inner.remove_node(up)
    agent.inner.remove_node(down)
    assert settle(agent, world) == "stay"
