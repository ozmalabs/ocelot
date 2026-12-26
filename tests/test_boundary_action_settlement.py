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


def test_reached_avatar_gives_navigation_the_only_action_writer(game):
    agent, world, actions = game
    navigation = manifest_for("grid_navigation")
    hop = next(rule for rule in navigation["rules"] if rule["name"] == "hop_descend_gradient")
    agent.inner.add_rule(hop)
    agent.inner.set_attr(world, "forced_action", "Left")
    agent.inner.set_attr(world, "babble_stamp", 3)
    agent.inner.set_attr(world, "flood_epoch", 3)
    for i in (0, 1):
        cell = agent.s.add_node("Cell", {"is_avatar_cell": float(i == 0),
            "_adist": i, "_dist": 1-i, "_epoch": 3, "row": 2, "col": 2+i})
        agent.inner.add_edge_unchecked(world, "reached", cell)
    assert settle(agent, world) == "Right"
    # A boundary projection would choose Down. The reached cell still wins.
    region = agent.s.add_node("Region", {"cy": 1, "cx": 2, "respond_votes": 2})
    agent.inner.add_edge_unchecked(world, "has_region", region)
    agent.inner.set_attr(world, "frame", 4)
    assert settle(agent, world) == "Right"
    agent.inner.set_attr(world, "nav_mode", "pocket_escape")
    agent.inner.set_attr(world, "chosen_action", "escape")
    assert settle(agent, world) == "escape"


@pytest.mark.parametrize("reverse", [False, True])
@pytest.mark.parametrize("remove", ["remove_edge", "remove_edge_unchecked"])
def test_a_changed_cell_remains_floor_until_its_last_floor_membership_is_lost(reverse, remove):
    agent = WorldAdapter(seeds=())
    rules = manifest_for("arc3_navigation")["rules"]
    for rule in (reversed(rules) if reverse else rules):
        if rule["name"] in {"mark_floor_as_location", "unmark_non_floor"}:
            agent.inner.add_rule(rule)
    world = agent.s.add_node("WorldInstance", {"frame": 2, "max_region_count": 50})
    change = agent.s.add_node("CellChange", {"frame": 2})
    cell = agent.s.add_node("Cell", {"world_type": "Cell"})
    floor = agent.s.add_node("Region", {"count": 50})
    detail = agent.s.add_node("Region", {"count": 1})
    for src, edge, target in ((world, "has_cell", cell), (world, "has_change", change),
                              (change, "at_cell", cell), (cell, "within", floor),
                              (cell, "within", detail)):
        agent.inner.add_edge_unchecked(src, edge, target)
    settle(agent, world)
    assert agent.s.node(cell)["attrs"]["world_type"] == "SpatialLocation"
    assert getattr(agent.inner, remove)(cell, "within", floor)
    settle(agent, world)
    assert agent.s.node(cell)["attrs"]["world_type"] == "Cell"
    assert not getattr(agent.inner, remove)(cell, "within", floor)
