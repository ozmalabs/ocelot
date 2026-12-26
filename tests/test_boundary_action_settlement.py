"""Shared Game providers must reach a fixed point without erasing a probe."""
import pytest

from substrate.seed_loader import manifest_for, raw_manifest_for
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


@pytest.mark.parametrize("legacy", [False, True])
def test_navigation_and_perception_share_cells_through_reclassification_and_restore(tmp_path, legacy):
    import json
    from contextlib import closing
    from scripts import arc_run
    from worlds.arc import ArcWorld
    from arc3_env import NavigateEnv

    pytest.importorskip("numpy")
    path = tmp_path / "board.json"
    board = ArcWorld(NavigateEnv())
    with closing(WorldAdapter(seeds=())) as agent:
        observation, _ = board.reset()
        agent.perceive_frame(observation)
        positions = agent.grid_cell_index()
        assert set(positions) == {(row, col) for row in range(8) for col in range(8)}
        game_node = arc_run._game_node(agent)
        agent.inner.set_attr(game_node, "ground", 0)
        for node in positions.values():
            if agent.s.node(node)["attrs"]["value"] == 0:
                agent.inner.set_attr(node, "world_type", "SpatialLocation")
        assert arc_run._cell_index(agent) is positions
        assert arc_run._understanding(agent)["loci"] == 57
        attributes = dict(agent._attributes)
        counter = attributes["Cell", "value"]
        agent.save(path)

    if legacy:
        blob = json.loads(path.read_text())
        del blob["observed_attributes"]
        path.write_text(json.dumps(blob))
    with closing(WorldAdapter.load(path)) as restored:
        cells = arc_run._cell_index(restored)
        assert cells == positions
        game_node = arc_run._game_node(restored)
        reached = restored.inner.slide_flood(
            cells[6, 1].value, 1, 1, 1, [5], 40, 2, game_node.value, True, "_adist")
        assert len(reached) == 59
        assert (cells[5, 1].value, 1) in reached
        assert cells[3, 3] not in restored.inner.neighbours(game_node, "reached")
        assert restored._attributes == attributes
        assert ("Cell", "value", 3) in restored._seen
        before = restored.s.node(counter)["attrs"]
        observation, _ = board.apply(("Up",))
        restored.perceive_frame(observation)
        assert restored.grid_cell_index() == positions
        assert restored.s.node(cells[5, 1])["attrs"]["value"] == 3
        assert restored._attributes["Cell", "value"] == counter
        after = restored.s.node(counter)["attrs"]
        assert after["observed_count"] == before["observed_count"] + 1
        assert after["distinct_count"] == before["distinct_count"]


def test_navigation_corner_evidence_respects_surface_and_observed_traversal():
    from types import SimpleNamespace
    from scripts import arc_run

    pytest.importorskip("numpy")
    agent = SimpleNamespace(_last_grid=[[0, 0, 0], [0, 3, 5], [5, 4, 0]])
    assert arc_run._wall_values(agent, 0, 3) == [5]
    agent._last_grid = [[7, 7, 7], [0, 3, 5], [5, 0, 0]]
    assert arc_run._wall_values(agent, 0, 3) == [5, 7]
    agent._spatial = {"surface_val": 7}
    assert arc_run._wall_values(agent, 0, 3) == [0, 5]
    agent._spatial = {"passable_vals": {7, 5}}
    assert arc_run._wall_values(agent, 0, 3) == []


@pytest.mark.parametrize("reverse", [False, True])
def test_feature_distance_and_commitment_converge_after_visit_or_abandonment(reverse):
    from contextlib import closing
    from scripts.build_graphnative_nav import update_manifest

    with closing(WorldAdapter(seeds=())) as agent:
        navigation = raw_manifest_for("feature_navigation")
        before = [rule.copy() for rule in navigation["rules"]]
        update_manifest(navigation)
        assert navigation["rules"] == before
        selected = [r for r in before + manifest_for("grid_navigation")["rules"]
                    if r["name"] in {"stamp_feature_reach_dist", "commit_feature_goal", "release_goal"}]
        assert len(selected) == 3
        for rule in reversed(selected) if reverse else selected:
            agent.inner.add_rule(rule)
        game_node = agent.s.add_node("WorldInstance", {"world_type": "Game"})
        target = agent.s.add_node("Feature", {"cy": 2, "cx": 4.5, "is_nav_target": 1.0})
        agent.inner.add_edge_unchecked(game_node, "has_feature", target)
        cells = []
        for col, dist in [(0, 1), (4, 3), (5, 6)]:
            cell = agent.s.add_node("WorldInstance", {"row": 2, "col": col, "_adist": dist})
            agent.inner.add_edge_unchecked(game_node, "reached", cell)
            cells.append(cell)
        agent.inner.set_attr(cells[2], "abandoned", 1.0)
        settle(agent, game_node)
        assert agent.s.node(target)["attrs"]["reach_dist"] == 3
        assert list(agent.inner.neighbours(game_node, "committed_goal")) == [cells[1]]
        agent.inner.set_attr(cells[1], "visited", 1.0)
        settle(agent, game_node)
        assert not list(agent.inner.neighbours(game_node, "committed_goal"))
        agent.inner.remove_edge_unchecked(game_node, "reached", cells[1])
        settle(agent, game_node)
        assert agent.s.node(target)["attrs"]["reach_dist"] == 6
        agent.inner.remove_edge_unchecked(game_node, "reached", cells[2])
        settle(agent, game_node)
        assert agent.s.node(target)["attrs"]["reach_dist"] == 1_000_000


def test_repeated_navigation_episode_keeps_the_map_but_releases_the_old_avatar(tmp_path):
    from contextlib import closing
    from scripts import arc_run
    from worlds.arc import ArcWorld
    from arc3_env import NavigateEnv

    pytest.importorskip("numpy")
    path = tmp_path / "prior-trial.json"
    with closing(WorldAdapter(seeds=())) as agent:
        board = ArcWorld(NavigateEnv())
        assert arc_run.run_episode(agent, board, 0, "quanta")["frames"] == 0
        game_node = arc_run._game_node(agent)
        corner = agent.grid_cell_index()[0, 6]
        for key in ("is_avatar_cell", "near_mover", "_blk_l", "visited"):
            agent.inner.set_attr(corner, key, 1.0)
        controls = set(agent.inner.neighbours(game_node, "ms_aff"))
        assert len(controls) == 4
        config = agent.s.add_node("Config", {"r": 0.0, "c": 6.0})
        agent.inner.add_edge_unchecked(game_node, "ms_config", config)
        agent.inner.add_edge_unchecked(game_node, "at_config", config)
        agent.inner.add_edge_unchecked(config, "tried", next(iter(controls)))
        agent.save(path)

    with closing(WorldAdapter.load(path)) as restored:
        arc_run.run_episode(restored, ArcWorld(NavigateEnv()), 0, "cells")
        assert restored.s.node(game_node)["attrs"]["nav_repr"] == "cells"
        attrs = restored.s.node(corner)["attrs"]
        assert attrs["visited"] == 1.0
        assert all(attrs[key] == 0.0 for key in ("is_avatar_cell", "near_mover", "_blk_l"))
        assert not restored.inner.neighbours(game_node, "at_config")
        assert not restored.inner.neighbours(config, "tried")
        assert set(restored.s.nodes("MSAff")) == controls
        assert list(restored.inner.neighbours(game_node, "ms_config")) == [config]
        current = restored.grid_cell_index()[5, 1]
        restored.inner.set_attr(current, "is_avatar_cell", 1.0)
        assert [n for n in restored.grid_cell_index().values()
                if restored.s.node(n)["attrs"].get("is_avatar_cell")] == [current]
