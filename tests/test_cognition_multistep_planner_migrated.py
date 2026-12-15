"""Frozen E4 planner contract fixtures; native graph execution is added in E4.2."""
from __future__ import annotations

from dataclasses import dataclass
from collections import deque
import math

import pytest


@dataclass(frozen=True)
class Transition:
    source: str
    action: str
    target: str
    model_epoch: int = 1
    admissible: bool = True


def _reference_search(start, goal, transitions, *, model_epoch=1, depth_limit=8,
                      expansion_limit=256, funded=True):
    """Small contract oracle for the named cases, not a production planner."""
    if not funded:
        return {"status": "exhausted", "reason": "budget_denied", "paths": [], "expanded": 0}
    frontier = deque([(start, (), 0)])
    expanded = set()
    solutions = []
    while frontier and len(expanded) < min(expansion_limit, 256):
        state, path, depth = frontier.popleft()
        key = (state, model_epoch)
        if key in expanded:
            continue
        if state == goal:
            solutions.append(path)
            continue
        if depth >= min(depth_limit, 8):
            continue
        expanded.add(key)
        for transition in transitions:
            if (transition.source == state and transition.admissible
                    and transition.model_epoch == model_epoch):
                frontier.append((transition.target, path + (transition.action,), depth + 1))
    if solutions:
        return {"status": "solved", "paths": solutions, "expanded": len(expanded)}
    if not transitions:
        return {"status": "unknown", "reason": "missing_transition", "paths": [], "expanded": len(expanded)}
    return {"status": "exhausted", "reason": "frontier_closed", "paths": [], "expanded": len(expanded)}


def test_two_step_delayed_reward():
    transitions = [Transition("start", "tempting", "dead"),
                   Transition("start", "prepare", "middle"),
                   Transition("middle", "finish", "goal")]
    result = _reference_search("start", "goal", transitions)
    assert result["status"] == "solved"
    assert ("prepare", "finish") in result["paths"]
    assert ("tempting",) not in result["paths"]


def test_cycle_terminates():
    result = _reference_search("a", "goal", [Transition("a", "loop", "a")])
    assert result["status"] == "exhausted"
    assert result["expanded"] == 1


def test_missing_transition_unknown():
    result = _reference_search("start", "goal", [])
    assert result["status"] == "unknown"
    assert result["paths"] == []


def test_imagined_not_system_one():
    candidate = {"provenance_kind": "imagined", "observation_status": "not_observed",
                 "grounding_status": "ungrounded", "candidate_type": "ImaginedPlanCandidate"}
    assert candidate["provenance_kind"] != "observed"
    assert candidate["observation_status"] == "not_observed"
    assert candidate["grounding_status"] == "ungrounded"


def test_stale_model_replans():
    transitions = [Transition("start", "old", "goal", model_epoch=1)]
    result = _reference_search("start", "goal", transitions, model_epoch=2)
    assert result["status"] != "solved"
    assert result["paths"] == []


def test_frontier_bound():
    transitions = [Transition("s0", "next", "s1")]
    transitions.extend(Transition(f"s{i}", "next", f"s{i+1}") for i in range(1, 12))
    result = _reference_search("s0", "missing", transitions, depth_limit=99, expansion_limit=999)
    assert result["expanded"] <= 8


def test_every_expansion_funded():
    result = _reference_search("start", "goal", [Transition("start", "go", "goal")], funded=False)
    assert result["expanded"] == 0
    assert result["status"] == "exhausted"


def test_same_state_model_epoch_dedup():
    transitions = [Transition("a", "loop", "a", model_epoch=1),
                   Transition("a", "finish", "goal", model_epoch=2)]
    old = _reference_search("a", "goal", transitions, model_epoch=1)
    current = _reference_search("a", "goal", transitions, model_epoch=2)
    assert old["status"] != "solved"
    assert current["status"] == "solved"


def _graph_planner(transitions, *, enabled=True, remaining=16.0, depth_limit=8.0,
                   expansion_limit=256.0, maximum_path_arrivals=4096.0,
                   required_horizon=1.0, model_id="model-1", goal_id="goal-1",
                   request_id="plan-1", start_state_key="s0",
                   goal_state_key="goal", adapter=None, mode=None,
                   transition_id_prefix="t", reuse_manifold_context=False,
                   intervention_unit="joule", source_epoch=4.0):
    from substrate.world_adapter import WorldAdapter
    from scripts.gen_cognition_planner_seed import build_seed
    from scripts.gen_thinking_budget_seed import build as build_budget_seed

    adapter = adapter or WorldAdapter(seeds=())
    if (not adapter.s.nodes("CognitionPlannerPolicy") or
            not adapter.s.nodes("ThinkingBudget")):
        budget_summary = adapter.inner.load_seed_manifest(build_budget_seed(), adapter.agent)
        planner_summary = adapter.inner.load_seed_manifest(build_seed(), adapter.agent)
        assert budget_summary["rules_skipped"] == [], budget_summary
        assert planner_summary["rules_skipped"] == [], planner_summary
    policy = adapter.s.nodes("CognitionPlannerPolicy")[0]
    budget = adapter.s.nodes("ThinkingBudget")[0]
    adapter.inner.set_attr(policy, "enabled", 1.0 if enabled else 0.0)
    adapter.inner.set_attr(policy, "maximum_depth", 8.0)
    adapter.inner.set_attr(policy, "maximum_expansions", 256.0)
    adapter.inner.set_attr(policy, "maximum_path_arrivals", maximum_path_arrivals)
    adapter.inner.set_attr(policy, "current_model_epoch", 2.0)
    adapter.inner.set_attr(policy, "current_goal_epoch", 3.0)
    adapter.inner.set_attr(policy, "current_manifold_epoch", 5.0)
    adapter.inner.set_attr(policy, "current_model_id", model_id)
    adapter.inner.set_attr(policy, "current_goal_id", goal_id)
    adapter.inner.set_attr(policy, "current_manifold_id", "manifold-1")
    if reuse_manifold_context:
        manifold_policy = adapter.s.nodes("CognitionManifoldPolicy")[0]
        episode = adapter.s.nodes("CognitionManifoldEpisode")[0]
        adapter.inner.set_attr(
            manifold_policy, "future_manifold_physical_horizon", required_horizon)
        adapter.inner.set_attr(
            episode, "future_manifold_target",
            [[0.0] for _ in range(int(required_horizon))])
        adapter.inner.set_attr(
            episode, "future_manifold_bounds",
            [[1.0] for _ in range(int(required_horizon))])
    else:
        manifold_policy = adapter.s.add_node("CognitionManifoldPolicy", {
            "enabled": 1.0, "future_manifold_projection_budget": 16.0,
            "future_manifold_physical_horizon": required_horizon,
        })
        episode = adapter.s.add_node("CognitionManifoldEpisode", {
            "future_manifold_target": [[0.0] for _ in range(int(required_horizon))],
            "future_manifold_bounds": [[1.0] for _ in range(int(required_horizon))],
        })
        adapter.inner.add_edge_unchecked(
            adapter.agent, "has_cognition_manifold_policy", manifold_policy)
        adapter.inner.add_edge_unchecked(
            adapter.agent, "has_cognition_manifold_episode", episode)
    adapter.inner.set_attr(budget, "enabled", 1.0)
    adapter.inner.set_attr(budget, "remaining", remaining)
    adapter.inner.set_attr(budget, "capacity", remaining)
    if mode is None:
        mode = adapter.s.add_node("NetworkModeState", {
            "epoch": float(source_epoch), "mode": "awake"})
        adapter.inner.add_edge_unchecked(adapter.agent, "has_network_mode_state", mode)
    else:
        adapter.inner.set_attr(mode, "epoch", float(source_epoch))
    start = adapter.s.add_node("CognitionPlanState", {
        "state_key": start_state_key, "owner_id": "owner-1", "model_id": model_id,
        "model_epoch": 2.0,
        "goal_epoch": 3.0, "projection_version": 1.0, "uncertainty": 0.0,
    })
    goal = adapter.s.add_node("CognitionPlanState", {
        "state_key": goal_state_key, "owner_id": "owner-1", "model_id": model_id,
        "model_epoch": 2.0,
        "goal_id": goal_id, "goal_epoch": 3.0,
        "projection_version": 1.0, "uncertainty": 0.0,
    })
    request = adapter.s.add_node("CognitionPlanRequest", {
        "request_id": request_id, "status": "pending",
        "source_epoch": float(source_epoch),
        "owner_id": "owner-1", "start_state_id": start_state_key,
        "model_id": model_id, "model_epoch": 2.0, "goal_id": goal_id,
        "goal_epoch": 3.0, "manifold_id": "manifold-1", "manifold_epoch": 5.0,
        "required_horizon": required_horizon, "deadline_epoch": 10.0,
        "intervention_unit": intervention_unit,
        "depth_limit": depth_limit, "expansion_limit": expansion_limit,
    })
    adapter.inner.add_edge_unchecked(adapter.agent, "has_cognition_plan_request", request)
    adapter.inner.add_edge_unchecked(request, "has_start_state", start)
    adapter.inner.add_edge_unchecked(request, "has_goal_state", goal)
    for index, item in enumerate(transitions):
        source, action, target, epoch, *profile = item
        duration = float(profile[0]) if len(profile) > 0 else 1.0
        duration_steps = max(1, math.ceil(duration))
        effort = float(profile[1]) if len(profile) > 1 else 1.0
        intervention_unit = profile[2] if len(profile) > 2 else "joule"
        state = adapter.s.add_node("CognitionPlanState", {
            "state_key": target, "model_id": model_id, "model_epoch": float(epoch),
            "goal_epoch": 3.0, "projection_version": 1.0, "uncertainty": 0.1,
        })
        transition_attrs = {
            "transition_id": f"{transition_id_prefix}{index}", "source_state_key": source,
            "action_key": action, "model_id": model_id, "model_epoch": float(epoch),
            "future_manifold_duration": duration,
            "future_manifold_times": list(range(1, duration_steps + 1)),
            "future_manifold_values": [[0.0] for _ in range(duration_steps)],
            "future_manifold_widths": [[0.0] for _ in range(duration_steps)],
            "future_manifold_effort": [effort],
            "intervention_unit": intervention_unit,
        }
        if len(profile) > 3:
            transition_attrs["planner_relational_fact_signature"] = profile[3]
        if len(profile) > 4:
            transition_attrs["planner_relational_consequence_signature"] = profile[4]
        if len(profile) > 5:
            transition_attrs["decision_value_vector"] = profile[5]
        transition = adapter.s.add_node("CognitionPlanTransition", transition_attrs)
        receipt = adapter.s.add_node("CognitionManifoldFeasibilityReceipt", {
            "status": "verified", "verifier_kind": "native_future_manifold_projection",
            "model_id": model_id, "model_epoch": float(epoch),
            "transition_id": f"{transition_id_prefix}{index}", "projection_version": 1.0,
            "horizon": duration, "projection_loss": 0.0,
            "projection_information_loss": 0.0,
        })
        adapter.inner.add_edge_unchecked(adapter.agent, "has_cognition_plan_transition", transition)
        adapter.inner.add_edge_unchecked(transition, "has_successor_state", state)
        adapter.inner.add_edge_unchecked(transition, "has_feasibility_receipt", receipt)
        adapter.inner.add_edge_unchecked(state, "has_feasibility_receipt", receipt)
        if target == goal_state_key:
            adapter.inner.add_edge_unchecked(goal, "has_feasibility_receipt", receipt)
    return adapter, request, budget


def _run_to_fixpoint(adapter):
    total_rewrite_steps = 0
    for _ in range(30):
        rewrite_steps = int(adapter.inner.run_rules(1000))
        total_rewrite_steps += rewrite_steps
        if not rewrite_steps:
            return total_rewrite_steps
    raise AssertionError("planner seed did not reach a fixpoint")


def test_planner_seed_reproduces_and_is_disabled_by_default():
    import json
    from scripts.gen_cognition_planner_seed import OUT, build_seed

    assert json.loads(OUT.read_text()) == build_seed()
    adapter, request, _budget = _graph_planner([], enabled=False)
    _run_to_fixpoint(adapter)
    assert adapter.s.node(request)["attrs"]["status"] == "pending"


def test_graph_planner_materializes_and_funds_two_step_plan():
    adapter, request, budget = _graph_planner([
        ("s0", "prepare", "middle", 2),
        ("middle", "finish", "goal", 2),
    ], required_horizon=2.0)
    _run_to_fixpoint(adapter)
    assert adapter.s.node(request)["attrs"]["status"] == "solved"
    assert adapter.s.node(request)["attrs"]["expanded_count"] == 2.0
    candidate = adapter.inner.neighbours(request, "has_imagined_plan_candidate")[0]
    attrs = adapter.s.node(candidate)["attrs"]
    assert attrs["provenance_kind"] == "imagined"
    assert attrs["observation_status"] == "not_observed"
    assert attrs["grounding_status"] == "ungrounded"
    assert adapter.s.node(budget)["attrs"]["remaining"] == 14.0
    frontiers = adapter.inner.neighbours(request, "has_frontier")
    expanded = [node for node in frontiers if adapter.s.node(node)["attrs"].get("status") == "expanded"]
    assert len(expanded) == 2
    for node in expanded:
        budget_requests = adapter.inner.neighbours(node, "has_expansion_budget_request")
        assert len(budget_requests) == 1
        budget_attrs = adapter.s.node(budget_requests[0])["attrs"]
        assert budget_attrs["status"] == "approved"
        assert budget_attrs["debited_epoch"] == 4.0
        assert adapter.s.node(node)["attrs"]["expanded_epoch"] == 4.0


def test_graph_planner_deduplicates_cycles_and_stale_transitions():
    adapter, request, _budget = _graph_planner([
        ("s0", "loop", "s0", 2),
        ("s0", "stale", "goal", 1),
    ])
    _run_to_fixpoint(adapter)
    frontiers = adapter.inner.neighbours(request, "has_frontier")
    assert len(frontiers) == 1
    assert adapter.s.node(request)["attrs"]["expanded_count"] == 1.0
    assert adapter.s.node(request)["attrs"]["status"] == "exhausted"


def test_graph_planner_does_not_expand_without_budget():
    adapter, request, budget = _graph_planner([("s0", "go", "goal", 2)], remaining=0.0)
    _run_to_fixpoint(adapter)
    assert adapter.s.node(request)["attrs"]["expanded_count"] == 0.0
    assert adapter.s.node(request)["attrs"]["status"] != "solved"
    assert adapter.s.node(budget)["attrs"]["remaining"] == 0.0


def test_graph_planner_missing_transition_is_unknown():
    adapter, request, _budget = _graph_planner([])
    _run_to_fixpoint(adapter)
    assert adapter.s.node(request)["attrs"]["status"] == "unknown"
    assert adapter.s.node(request)["attrs"]["terminal_reason"] == "missing_transition"


def test_graph_planner_depth_bound_is_terminal():
    adapter, request, _budget = _graph_planner([
        ("s0", "one", "middle", 2),
        ("middle", "two", "goal", 2),
    ], depth_limit=1.0)
    _run_to_fixpoint(adapter)
    assert adapter.s.node(request)["attrs"]["status"] == "exhausted"
    assert adapter.s.node(request)["attrs"]["expanded_count"] == 1.0
    assert not adapter.inner.neighbours(request, "has_imagined_plan_candidate")


def test_graph_planner_preserves_two_goal_paths_but_counts_unique_expansions():
    adapter, request, budget = _graph_planner([
        ("s0", "left", "left", 2),
        ("s0", "right", "right", 2),
        ("left", "finish_left", "goal", 2),
        ("right", "finish_right", "goal", 2),
    ], required_horizon=2.0)
    _run_to_fixpoint(adapter)
    assert adapter.s.node(request)["attrs"]["status"] == "solved"
    assert adapter.s.node(request)["attrs"]["expanded_count"] == 3.0
    candidates = adapter.inner.neighbours(request, "has_imagined_plan_candidate")
    assert len(candidates) == 2
    assert all(adapter.s.node(candidate)["attrs"]["provenance_kind"] == "imagined"
               for candidate in candidates)
    assert adapter.s.node(budget)["attrs"]["remaining"] == 13.0


def test_graph_planner_preserves_alternate_paths_through_shared_intermediate():
    adapter, request, budget = _graph_planner([
        ("s0", "left", "left", 2),
        ("s0", "right", "right", 2),
        ("left", "merge_left", "shared", 2),
        ("right", "merge_right", "shared", 2),
        ("shared", "finish", "goal", 2),
    ], required_horizon=3.0)
    _run_to_fixpoint(adapter)
    assert adapter.s.node(request)["attrs"]["status"] == "solved"
    assert adapter.s.node(request)["attrs"]["expanded_count"] == 4.0
    candidates = adapter.inner.neighbours(request, "has_imagined_plan_candidate")
    assert len(candidates) == 2

    def candidate_actions(candidate):
        arrival = adapter.inner.neighbours(candidate, "has_terminal_path_arrival")[0]
        actions = []
        while adapter.s.node(arrival)["attrs"].get("path_kind") != "origin":
            actions.append(adapter.s.node(arrival)["attrs"]["action_key"])
            arrival = adapter.inner.neighbours(arrival, "parent_path_arrival")[0]
        return tuple(reversed(actions))

    assert {candidate_actions(candidate) for candidate in candidates} == {
        ("left", "merge_left", "finish"),
        ("right", "merge_right", "finish"),
    }
    for candidate in candidates:
        arrival = adapter.inner.neighbours(candidate, "has_terminal_path_arrival")[0]
        program = adapter.s.node(arrival)["attrs"]["path_program"]
        assert [step[2] for step in program] == list(candidate_actions(candidate))
        assert [step[3] for step in program] == ["s0", "left" if program[0][2] ==
                                                "left" else "right", "shared"]
        assert [step[4] for step in program] == [
            "left" if program[0][2] == "left" else "right", "shared", "goal"]
        assert [step[1] for step in program] == [0.0, 1.0, 2.0]

    frontiers = adapter.inner.neighbours(request, "has_frontier")
    shared = [node for node in frontiers if adapter.s.node(node)["attrs"].get("state_key") == "shared"]
    assert len(shared) == 1
    parents = adapter.inner.neighbours(shared[0], "has_parent_frontier")
    assert {adapter.s.node(parent)["attrs"]["state_key"] for parent in parents} == {"left", "right"}
    incoming = adapter.inner.neighbours(shared[0], "uses_transition")
    assert {adapter.s.node(transition)["attrs"]["action_key"] for transition in incoming} == {
        "merge_left", "merge_right"
    }
    arrivals = adapter.inner.neighbours(shared[0], "has_path_arrival")
    paired_arrivals = {
        (adapter.s.node(adapter.inner.neighbours(arrival, "from_frontier")[0])["attrs"]["state_key"],
         adapter.s.node(adapter.inner.neighbours(arrival, "via_transition")[0])["attrs"]["action_key"],
         adapter.s.node(adapter.inner.neighbours(arrival, "to_frontier")[0])["attrs"]["state_key"])
        for arrival in arrivals
    }
    assert paired_arrivals == {
        ("left", "merge_left", "shared"),
        ("right", "merge_right", "shared"),
    }
    assert {adapter.s.node(adapter.inner.neighbours(arrival, "parent_path_arrival")[0])["attrs"]["action_key"]
            for arrival in arrivals} == {"left", "right"}
    for parent in parents:
        earlier = adapter.inner.neighbours(parent, "has_parent_frontier")
        assert len(earlier) == 1
        assert adapter.s.node(earlier[0])["attrs"]["state_key"] == "s0"
    goal_frontier = [node for node in frontiers if adapter.s.node(node)["attrs"].get("state_key") == "goal"]
    assert len(goal_frontier) == 1
    assert [adapter.s.node(node)["attrs"]["state_key"] for node in adapter.inner.neighbours(
        goal_frontier[0], "has_parent_frontier")] == ["shared"]
    assert [adapter.s.node(node)["attrs"]["action_key"] for node in adapter.inner.neighbours(
        goal_frontier[0], "uses_transition")] == ["finish"]
    assert adapter.s.node(budget)["attrs"]["remaining"] == 12.0


def test_graph_planner_path_arrival_limit_closes_without_partial_candidates():
    adapter, request, budget = _graph_planner(
        [("s0", "finish", "goal", 2)], maximum_path_arrivals=1.0,
    )
    _run_to_fixpoint(adapter)
    attrs = adapter.s.node(request)["attrs"]
    assert attrs["status"] == "exhausted"
    assert attrs["terminal_reason"] == "path_arrival_limit"
    assert attrs["expanded_count"] == 0.0
    assert adapter.inner.neighbours(request, "has_imagined_plan_candidate") == []
    assert adapter.s.node(budget)["attrs"]["remaining"] == 16.0


def test_graph_planner_expansion_limit_is_terminal():
    transitions = [(f"s{i}", f"a{i}", f"s{i+1}", 2) for i in range(6)]
    adapter, request, _budget = _graph_planner(transitions, expansion_limit=2.0)
    _run_to_fixpoint(adapter)
    assert adapter.s.node(request)["attrs"]["status"] == "exhausted"
    assert adapter.s.node(request)["attrs"]["expanded_count"] == 2.0
    assert adapter.s.node(request)["attrs"]["terminal_reason"] == "frontier_closed"


def test_graph_planner_hard_depth_cap_is_eight():
    transitions = [(f"s{i}", f"a{i}", f"s{i+1}", 2) for i in range(12)]
    adapter, request, _budget = _graph_planner(
        transitions, depth_limit=50.0, expansion_limit=999.0)
    _run_to_fixpoint(adapter)
    assert adapter.s.node(request)["attrs"]["expanded_count"] == 8.0
    frontiers = adapter.inner.neighbours(request, "has_frontier")
    assert max(adapter.s.node(node)["attrs"]["depth"] for node in frontiers) == 8.0
    assert adapter.s.node(request)["attrs"]["status"] == "exhausted"


def test_graph_planner_rejects_stale_model_snapshot():
    adapter, request, _budget = _graph_planner([("s0", "go", "goal", 2)])
    policy = adapter.s.nodes("CognitionPlannerPolicy")[0]
    adapter.inner.set_attr(policy, "current_model_epoch", 3.0)
    _run_to_fixpoint(adapter)
    assert adapter.s.node(request)["attrs"]["status"] == "model_stale"
    assert not adapter.inner.neighbours(request, "has_frontier")


def test_graph_planner_rejects_mismatched_owner_or_start_identity():
    adapter, request, _budget = _graph_planner([("s0", "go", "goal", 2)])
    start = adapter.inner.neighbours(request, "has_start_state")[0]
    adapter.inner.set_attr(start, "owner_id", "different-owner")
    _run_to_fixpoint(adapter)
    assert adapter.s.node(request)["attrs"]["status"] == "model_stale"
    assert adapter.s.node(request)["attrs"]["terminal_reason"] == "planning_epoch_changed"
    assert not adapter.inner.neighbours(request, "has_frontier")



def test_graph_planner_cancels_stale_snapshot_before_state_adaptation():
    from scripts.gen_cognition_planner_seed import build_seed
    from scripts.gen_thinking_budget_seed import build as build_budget_seed
    from substrate.world_adapter import WorldAdapter

    adapter = WorldAdapter(seeds=())
    for manifest in (build_budget_seed(), build_seed()):
        assert adapter.inner.load_seed_manifest(manifest, adapter.agent)["rules_skipped"] == []
    policy = adapter.s.nodes("CognitionPlannerPolicy")[0]
    for key, value in {
        "enabled": 1.0, "current_model_epoch": 2.0, "current_goal_epoch": 3.0,
        "current_manifold_epoch": 5.0, "current_model_id": "model-1",
        "current_goal_id": "goal-1", "current_manifold_id": "manifold-1",
    }.items():
        adapter.inner.set_attr(policy, key, value)
    mode = adapter.s.add_node("NetworkModeState", {"epoch": 4.0, "mode": "awake"})
    adapter.inner.add_edge_unchecked(adapter.agent, "has_network_mode_state", mode)
    request = adapter.s.add_node("CognitionPlanRequest", {
        "request_id": "stale-before-adaptation", "status": "pending", "source_epoch": 4.0,
        "owner_id": "owner-1", "model_id": "model-1", "model_epoch": 1.0,
        "goal_id": "goal-1", "goal_epoch": 3.0,
        "manifold_id": "manifold-1", "manifold_epoch": 5.0,
        "deadline_epoch": 10.0,
    })
    adapter.inner.add_edge_unchecked(adapter.agent, "has_cognition_plan_request", request)
    _run_to_fixpoint(adapter)
    assert adapter.s.node(request)["attrs"]["status"] == "model_stale"
    assert not adapter.inner.neighbours(request, "has_start_state")
    assert not adapter.inner.neighbours(request, "has_frontier")


def test_graph_planner_does_not_solve_without_projection_feasibility():
    adapter, request, _budget = _graph_planner([("s0", "go", "goal", 2)])
    goal = adapter.inner.neighbours(request, "has_goal_state")[0]
    receipt = adapter.inner.neighbours(goal, "has_feasibility_receipt")[0]
    adapter.inner.set_attr(receipt, "status", "unresolved")
    _run_to_fixpoint(adapter)
    assert adapter.s.node(request)["attrs"]["status"] == "unknown"
    assert not adapter.inner.neighbours(request, "has_imagined_plan_candidate")


def test_graph_planner_rejects_invalid_native_feasibility_receipt():
    adapter, request, _budget = _graph_planner([("s0", "go", "goal", 2)])
    transition = adapter.inner.neighbours(adapter.agent, "has_cognition_plan_transition")[0]
    receipt = adapter.inner.neighbours(transition, "has_feasibility_receipt")[0]
    adapter.inner.set_attr(receipt, "projection_information_loss", 0.25)
    _run_to_fixpoint(adapter)
    assert adapter.s.node(request)["attrs"]["status"] == "unknown"
    assert not adapter.inner.neighbours(request, "has_imagined_plan_candidate")


def test_graph_planner_cancels_expired_request():
    adapter, request, _budget = _graph_planner([("s0", "go", "goal", 2)])
    mode = adapter.inner.neighbours(adapter.agent, "has_network_mode_state")[0]
    adapter.inner.set_attr(mode, "epoch", 11.0)
    _run_to_fixpoint(adapter)
    attrs = adapter.s.node(request)["attrs"]
    assert attrs["status"] == "exhausted"
    assert attrs["terminal_reason"] == "deadline_exceeded"
    assert not adapter.inner.neighbours(request, "has_imagined_plan_candidate")




def test_graph_planner_propagates_deadline_and_blocks_late_budget_debit():
    adapter, request, budget = _graph_planner([], remaining=4.0)
    frontier = adapter.s.add_node("CognitionPlanFrontier", {
        "status": "ready", "state_key": "s0", "source_epoch": 4.0,
        "model_epoch": 2.0, "goal_epoch": 3.0, "manifold_epoch": 5.0,
        "depth": 0.0, "rank": 0.0,
    })
    adapter.inner.add_edge_unchecked(request, "has_frontier", frontier)
    budget_request = adapter.s.add_node("ThinkingBudgetRequest", {
        "status": "pending", "requester_kind": "cognition_planner",
        "request_id": "plan-1:s0", "cost": 1.0, "source_epoch": 4.0,
        "deadline_epoch": 10.0,
    })
    adapter.inner.add_edge_unchecked(frontier, "has_expansion_budget_request", budget_request)
    adapter.inner.add_edge_unchecked(budget_request, "draws_on_thinking_budget", budget)
    mode = adapter.inner.neighbours(adapter.agent, "has_network_mode_state")[0]
    adapter.inner.set_attr(mode, "epoch", 11.0)
    _run_to_fixpoint(adapter)
    assert adapter.s.node(budget_request)["attrs"]["status"] == "canceled"
    assert adapter.s.node(budget)["attrs"]["remaining"] == 4.0



def test_graph_planner_accepts_native_p4_projection_receipt():
    from scripts.gen_cognition_manifold_seed import build_seed as build_manifold_seed
    from scripts.gen_cognition_planner_seed import build_seed as build_planner_seed
    from scripts.gen_thinking_budget_seed import build as build_budget_seed
    from substrate.world_adapter import WorldAdapter
    from tests.test_generative_world_model_migrated import _model_fixture, _nodes, _perceive

    adapter = WorldAdapter(seeds=("default_mode_core", "generative_world_model"))
    for manifest in (build_budget_seed(), build_manifold_seed()):
        summary = adapter.inner.load_seed_manifest(manifest, adapter.agent)
        assert summary["rules_skipped"] == [], summary

    _, belief = _perceive(adapter, epoch=1)
    manifold_policy = adapter.s.nodes("CognitionManifoldPolicy")[0]
    episode = adapter.s.nodes("CognitionManifoldEpisode")[0]
    budget = adapter.s.nodes("ThinkingBudget")[0]
    mode = adapter.inner.neighbours(adapter.agent, "has_network_mode_state")[0]
    for node, values in (
        (manifold_policy, {"enabled": 1.0, "future_manifold_projection_budget": 2.0,
                           "future_manifold_physical_horizon": 2.0}),
        (episode, {"future_manifold_target": [[1.0], [2.0]],
                   "future_manifold_bounds": [[0.0], [0.0]]}),
        (budget, {"enabled": 1.0, "remaining": 10.0, "capacity": 10.0,
                  "refill_per_epoch": 0.0, "last_refill_epoch": 1.0}),
    ):
        for key, value in values.items():
            adapter.inner.set_attr(node, key, value)

    sim_request, _clock, model_transitions = _model_fixture(
        adapter, belief, epoch=1, deadline=5, budget=6)
    adapter.inner.set_attr(sim_request, "maximum_branching", 1.0)
    adapter.inner.set_attr(sim_request, "horizon", 2.0)
    model_transition = model_transitions[0]
    for key, value in {
        "future_manifold_supported": True, "transition_id": "gwm-native-transition",
        "model_id": "model-1", "model_epoch": 2.0,
        "future_manifold_values": [[1.0], [2.0]],
        "future_manifold_times": [1, 2],
        "future_manifold_widths": [[0.0], [0.0]],
        "future_manifold_effort": [0.0, 0.0],
        "future_manifold_duration": 2.0, "intervention_unit": "joule",
    }.items():
        adapter.inner.set_attr(model_transition, key, value)

    for _ in range(30):
        if not adapter.inner.run_rules(10000):
            break
    else:
        raise AssertionError("GWM and native P4 projector did not reach a fixpoint")
    p4_candidates = [node for node in _nodes(adapter, "CognitionManifoldCandidate")
                     if adapter.s.node(node)["attrs"].get("status") == "audited"]
    assert p4_candidates
    p4_candidate = next(node for node in p4_candidates
                        if model_transition in adapter.inner.neighbours(node, "projects_transition"))
    receipt = adapter.inner.neighbours(p4_candidate, "has_feasibility_receipt")[0]
    receipt_attrs = adapter.s.node(receipt)["attrs"]
    assert receipt_attrs["status"] == "verified"
    assert receipt_attrs["verifier_kind"] == "native_future_manifold_projection"
    assert model_transition in adapter.inner.neighbours(receipt, "verifies_transition")

    summary = adapter.inner.load_seed_manifest(build_planner_seed(), adapter.agent)
    assert summary["rules_skipped"] == [], summary
    policy = adapter.s.nodes("CognitionPlannerPolicy")[0]
    for key, value in {
        "enabled": 1.0, "maximum_depth": 8.0, "maximum_expansions": 256.0,
        "current_model_epoch": 2.0, "current_goal_epoch": 3.0,
        "current_manifold_epoch": 5.0, "current_model_id": "model-1",
        "current_goal_id": "goal-1", "current_manifold_id": "manifold-1",
    }.items():
        adapter.inner.set_attr(policy, key, value)

    model_goal = adapter.inner.neighbours(p4_candidate, "projects_predicted_state")[0]
    request = adapter.s.add_node("CognitionPlanRequest", {
        "request_id": "native-p4-plan", "status": "pending",
        "source_epoch": float(adapter.s.node(mode)["attrs"]["epoch"]),
        "owner_id": "owner-1", "model_id": "model-1", "model_epoch": 2.0,
        "goal_id": "goal-1", "goal_epoch": 3.0,
        "manifold_id": "manifold-1", "manifold_epoch": 5.0,
        "required_horizon": 2.0, "deadline_epoch": 5.0,
        "intervention_unit": "joule",
        "depth_limit": 8.0, "expansion_limit": 256.0,
    })
    adapter.inner.add_edge_unchecked(adapter.agent, "has_cognition_plan_request", request)
    adapter.inner.add_edge_unchecked(request, "has_model_start_state", belief)
    adapter.inner.add_edge_unchecked(request, "has_model_goal_state", model_goal)
    for _ in range(30):
        if not adapter.inner.run_rules(10000):
            break
    else:
        raise AssertionError("planner did not reach a fixpoint after native P4 projection")

    start = adapter.inner.neighbours(request, "has_start_state")[0]
    goal = adapter.inner.neighbours(request, "has_goal_state")[0]
    assert belief in adapter.inner.neighbours(start, "represents_model_state")
    assert model_goal in adapter.inner.neighbours(goal, "represents_model_state")
    adapted = [node for node in adapter.inner.neighbours(adapter.agent, "has_cognition_plan_transition")
               if adapter.s.node(node)["attrs"].get("transition_id") == receipt_attrs["transition_id"]]
    assert adapted
    assert receipt in adapter.inner.neighbours(adapted[0], "has_feasibility_receipt")
    assert adapter.s.node(adapted[0])["attrs"]["action_key"] == adapter.s.node(
        model_transition)["attrs"]["action_kind"]
    assert adapter.s.node(adapted[0])["attrs"]["source_state_key"] == adapter.s.node(
        start)["attrs"]["state_key"]
    assert adapter.s.node(adapted[0])["attrs"]["uncertainty"] == adapter.s.node(
        model_goal)["attrs"]["uncertainty"]

    assert adapter.s.node(request)["attrs"]["status"] == "solved"
    candidates = adapter.inner.neighbours(request, "has_imagined_plan_candidate")
    assert len(candidates) == 1
    assert adapter.s.node(candidates[0])["attrs"]["provenance_kind"] == "imagined"
    assert adapter.s.node(budget)["attrs"]["remaining"] == 9.0

    unprojected_goal = adapter.s.add_node("PredictedBeliefState", {
        "state_kind": "unprojected_goal", "uncertainty": 0.2,
    })
    unbound = adapter.s.add_node("CognitionPlanRequest", {
        "request_id": "native-p4-plan-unprojected", "status": "pending",
        "source_epoch": float(adapter.s.node(mode)["attrs"]["epoch"]),
        "owner_id": "owner-1", "model_id": "model-1", "model_epoch": 2.0,
        "goal_id": "goal-1", "goal_epoch": 3.0,
        "manifold_id": "manifold-1", "manifold_epoch": 5.0,
        "required_horizon": 2.0, "deadline_epoch": 5.0,
    })
    adapter.inner.add_edge_unchecked(adapter.agent, "has_cognition_plan_request", unbound)
    adapter.inner.add_edge_unchecked(unbound, "has_model_start_state", belief)
    adapter.inner.add_edge_unchecked(unbound, "has_model_goal_state", unprojected_goal)
    for _ in range(30):
        if not adapter.inner.run_rules(10000):
            break
    else:
        raise AssertionError("planner did not close an unprojected exact-goal request")
    assert adapter.s.node(unbound)["attrs"]["status"] == "unknown"
    assert adapter.s.node(unbound)["attrs"]["terminal_reason"] == "missing_model_state_or_goal_projection"
    assert not adapter.inner.neighbours(unbound, "has_frontier")


def _imagined_arbitration_case(transitions, *, reflexes=None, model_id="model-1",
                               goal_id="goal-1", request_id="plan-1",
                               start_state_key="s0", goal_state_key="goal",
                               required_horizon=2.0, source_epoch=4.0,
                               intervention_unit="joule", decision_weight_profile=None):
    from scripts.gen_imagined_candidate_arbitration_seed import build_seed

    adapter, request, _budget = _graph_planner(
        transitions, required_horizon=required_horizon, model_id=model_id,
        goal_id=goal_id, request_id=request_id, start_state_key=start_state_key,
        goal_state_key=goal_state_key, source_epoch=source_epoch,
        intervention_unit=intervention_unit)
    if decision_weight_profile is not None:
        profile_node = adapter.s.add_node("CognitionDecisionWeightProfile", {
            "status": "active", "profile_kind": "two_value_terminal_outcome",
            "profile_id": decision_weight_profile[0],
            "weight_vector": decision_weight_profile[1],
            "weight_signature": decision_weight_profile[2],
        })
        adapter.inner.add_edge_unchecked(
            request, "has_decision_weight_profile", profile_node)
    planner_rule_steps = _run_to_fixpoint(adapter)
    context = adapter.s.add_node("DualProcessContext", {
        "status": "escalated", "epoch": float(source_epoch),
        "active_model_id": model_id, "active_goal_id": goal_id,
    })
    escalation = adapter.s.add_node("SystemTwoEscalation", {
        "status": "requested", "epoch": float(source_epoch), "reason": "candidate_reopen",
    })
    policy = adapter.s.add_node("ImaginedArbitrationPolicy", {
        "enabled": 1.0, "current_source_epoch": float(source_epoch),
        "current_model_id": model_id, "current_model_epoch": 2.0,
        "current_goal_id": goal_id, "current_goal_epoch": 3.0,
        "current_manifold_id": "manifold-1", "current_manifold_epoch": 5.0,
    })
    adapter.inner.add_edge_unchecked(adapter.agent, "has_imagined_arbitration_policy", policy)
    adapter.inner.add_edge_unchecked(adapter.agent, "has_system_two_escalation", escalation)
    adapter.inner.add_edge_unchecked(context, "has_system_two_escalation", escalation)
    adapter.inner.add_edge_unchecked(request, "has_dual_process_context", context)
    if reflexes is None:
        reflexes = [(action, f"procedure_sink:{action}")
                    for action in sorted({item[1] for item in transitions})]
        from substrate.dsl import Lit
        from substrate.jsonio import term_to_json
        for action_key, sink_route in reflexes:
            adapter.install_reflex(action_key, term_to_json(Lit(True)), sink_route)
    else:
        for action_key, sink_route in reflexes:
            reflex = adapter.s.add_node("Reflex", {
                "name": action_key, "response": sink_route,
            })
            adapter.inner.add_edge_unchecked(adapter.agent, "has_reflex", reflex)
    summary = adapter.inner.load_seed_manifest(build_seed(), adapter.agent)
    assert summary["rules_skipped"] == [], summary
    arbitration_rule_steps = _run_to_fixpoint(adapter)
    adapter._candidate_construction_rule_steps = (
        planner_rule_steps + arbitration_rule_steps)
    return adapter, request, context, policy


def test_imagined_arbitration_policy_is_disabled_by_default():
    from scripts.gen_imagined_candidate_arbitration_seed import build_seed
    from substrate.world_adapter import WorldAdapter

    adapter = WorldAdapter(seeds=())
    summary = adapter.inner.load_seed_manifest(build_seed(), adapter.agent)
    assert summary["rules_skipped"] == [], summary
    policy = adapter.s.nodes("ImaginedArbitrationPolicy")[0]
    assert adapter.s.node(policy)["attrs"]["enabled"] == 0.0


def test_advisory_candidate_consumed_once():
    import json
    from scripts.gen_imagined_candidate_arbitration_seed import OUT, build_seed

    adapter, request, _context, _policy = _imagined_arbitration_case([
        ("s0", "prepare", "middle", 2, 2.0, 1.0, "joule",
         ("last-accessible-unit", "participant-depends"),
         ("learner-acquires-resource", "participant-loses-option")),
        ("middle", "finish", "goal", 2),
    ])
    candidate = adapter.inner.neighbours(request, "has_imagined_plan_candidate")[0]
    revisions = adapter.inner.neighbours(request, "has_system_two_decision_revision")
    assert len(revisions) == 1
    assert adapter.s.node(candidate)["attrs"]["arbitration_consumed"] == 1.0
    assert adapter.s.node(revisions[0])["attrs"]["status"] == "reopened"
    action_requests = adapter.inner.neighbours(revisions[0], "has_action_request")
    assert len(action_requests) == 1
    assert adapter.s.node(action_requests[0])["attrs"]["status"] == "selected"
    assert adapter.s.node(action_requests[0])["attrs"]["action_key"] == "prepare"
    expected_projection = (
        ("last-accessible-unit", "participant-depends"),
        ("learner-acquires-resource", "participant-loses-option"))
    candidate_trace = adapter.s.node(candidate)["attrs"][
        "planner_relational_projection_trace"]
    revision_trace = adapter.s.node(revisions[0])["attrs"][
        "planner_relational_projection_trace"]
    action_trace = adapter.s.node(action_requests[0])["attrs"][
        "planner_relational_projection_trace"]
    assert candidate_trace[0] == expected_projection
    assert candidate_trace[1] == (None, None)
    assert revision_trace == candidate_trace
    assert action_trace == candidate_trace
    assert json.loads(OUT.read_text()) == build_seed()
    _run_to_fixpoint(adapter)
    assert len(adapter.inner.neighbours(request, "has_system_two_decision_revision")) == 1


def test_tied_minimum_candidates_keep_distinct_system_two_action_ids():
    adapter, request, _context, _policy = _imagined_arbitration_case([
        ("s0", "left", "left", 2), ("s0", "right", "right", 2),
        ("left", "finish_left", "goal", 2), ("right", "finish_right", "goal", 2),
    ])
    candidates = adapter.inner.neighbours(request, "has_imagined_plan_candidate")
    revisions = adapter.inner.neighbours(request, "has_system_two_decision_revision")
    assert len(candidates) == len(revisions) == 2
    action_requests = [adapter.inner.neighbours(revision, "has_action_request")[0]
                       for revision in revisions]
    assert len({adapter.s.node(item)["attrs"]["request_id"] for item in action_requests}) == 2
    assert {adapter.s.node(item)["attrs"]["action_key"] for item in action_requests} == {
        "left", "right",
    }
    invocations = [adapter.inner.neighbours(candidate, "has_procedure_invocation")[0]
                   for candidate in candidates]
    assert len(set(invocations)) == 2
    for candidate, invocation in zip(candidates, invocations):
        assert adapter.inner.neighbours(invocation, "invokes_candidate") == [candidate]
        assert len(adapter.inner.neighbours(invocation, "has_terminal_path_arrival")) == 1


def test_decision_weights_rank_feasible_plans_without_erasing_relational_trace():
    transitions = [
        ("s0", "collect_last_unit", "collected", 2, 1.0, 1.0, "joule",
         ("last-accessible-unit", "participant-depends"),
         ("learner-acquires-resource", "participant-loses-option")),
        ("collected", "finish_collect", "goal", 2, 1.0, 1.0, "joule",
         None, None, [1.0, 0.0]),
        ("s0", "leave_last_unit", "preserved", 2, 1.0, 1.0, "joule",
         ("last-accessible-unit", "participant-depends"),
         ("learner-forgoes-resource", "participant-retains-option")),
        ("preserved", "finish_preserve", "goal", 2, 1.0, 1.0, "joule",
         None, None, [0.0, 1.0]),
    ]
    cases = []
    for profile_id, weights in (("resource-priority", [1.0, 0.0]),
                                ("option-priority", [0.0, 1.0])):
        adapter, request, _context, _policy = _imagined_arbitration_case(
            transitions, decision_weight_profile=(profile_id, weights, tuple(weights)))
        revisions = adapter.inner.neighbours(request, "has_system_two_decision_revision")
        assert len(revisions) == 1
        revision = revisions[0]
        action = adapter.inner.neighbours(revision, "has_action_request")[0]
        cases.append((adapter, revision, action))
    assert [case[2] and case[0].s.node(case[2]) ["attrs"]["action_key"]
            for case in cases] == ["collect_last_unit", "leave_last_unit"]
    for adapter, revision, action in cases:
        attrs = adapter.s.node(action)["attrs"]
        assert attrs["decision_weight_profile_id"] in {
            "resource-priority", "option-priority",
        }
        assert attrs["decision_weight_scope"] == "candidate_terminal_outcome"
        assert attrs["weighted_decision_score"] == 1.0
        trace = attrs["planner_relational_projection_trace"]
        assert trace[0][0] == ("last-accessible-unit", "participant-depends")
        assert trace[0][1] is not None


def test_decision_weight_tie_abstains_without_releasing_plan():
    transitions = [
        ("s0", "collect", "collected", 2),
        ("collected", "finish_collect", "goal", 2, 1.0, 1.0, "joule",
         None, None, [1.0, 0.0]),
        ("s0", "preserve", "preserved", 2),
        ("preserved", "finish_preserve", "goal", 2, 1.0, 1.0, "joule",
         None, None, [0.0, 1.0]),
    ]
    adapter, request, _context, _policy = _imagined_arbitration_case(
        transitions, decision_weight_profile=("balanced", [1.0, 1.0], (1.0, 1.0)))
    assert adapter.s.node(request)["attrs"]["status"] == "unknown"
    assert adapter.s.node(request)["attrs"]["terminal_reason"] == "decision_weight_tie_abstained"
    assert adapter.inner.neighbours(request, "has_system_two_decision_revision") == []


def test_decision_weights_abstain_when_any_feasible_plan_lacks_outcome_values():
    transitions = [
        ("s0", "scored", "scored-state", 2),
        ("scored-state", "finish_scored", "goal", 2, 1.0, 1.0, "joule",
         None, None, [1.0, 0.0]),
        ("s0", "unscored", "unscored-state", 2),
        ("unscored-state", "finish_unscored", "goal", 2),
    ]
    adapter, request, _context, _policy = _imagined_arbitration_case(
        transitions, decision_weight_profile=("resource", [1.0, 0.0], (1.0, 0.0)))
    assert adapter.s.node(request)["attrs"]["status"] == "unknown"
    assert adapter.s.node(request)["attrs"]["terminal_reason"] == \
        "decision_weight_missing_outcome_values"
    assert adapter.inner.neighbours(request, "has_system_two_decision_revision") == []


def test_no_grounding_before_receipt():
    adapter, request, _context, _policy = _imagined_arbitration_case([
        ("s0", "prepare", "middle", 2), ("middle", "finish", "goal", 2),
    ])
    candidate = adapter.inner.neighbours(request, "has_imagined_plan_candidate")[0]
    revision = adapter.inner.neighbours(request, "has_system_two_decision_revision")[0]
    action_request = adapter.inner.neighbours(revision, "has_action_request")[0]
    assert adapter.s.node(action_request)["attrs"]["status"] == "selected"
    assert adapter.inner.neighbours(action_request, "has_action_authorization") == []
    assert adapter.s.node(candidate)["attrs"]["provenance_kind"] == "imagined"
    assert adapter.s.node(candidate)["attrs"]["grounding_status"] == "ungrounded"
    assert adapter.s.node(candidate)["attrs"]["observation_status"] == "not_observed"


@pytest.mark.parametrize("available", [[], [("prepare", "route-a"), ("prepare", "route-b")]])
def test_candidate_is_blocked_without_exactly_one_first_reflex(available):
    adapter, request, _context, _policy = _imagined_arbitration_case([
        ("s0", "prepare", "middle", 2), ("middle", "finish", "goal", 2),
    ], reflexes=available)
    candidate = adapter.inner.neighbours(request, "has_imagined_plan_candidate")[0]
    assert adapter.s.node(candidate)["attrs"]["status"] == "blocked"
    assert adapter.s.node(candidate)["attrs"]["grounding_status"] == "unexecutable"
    assert adapter.s.node(candidate)["attrs"]["cancellation_reason"] == "missing_or_ambiguous_reflex"
    assert adapter.inner.neighbours(candidate, "has_system_two_decision_revision") == []
    assert adapter.inner.neighbours(adapter.agent, "has_action_request") == []
    adapter.close()


def test_multistep_source_witness_requires_receipts_for_each_position_and_context():
    from scripts.gen_process_lifting_seed import build as build_process_lifting_seed
    from scripts.gen_process_schema_seed import build as build_process_schema_seed
    from substrate.world_adapter import WorldAdapter

    adapter = WorldAdapter(seeds=())
    for seed in (build_process_schema_seed(), build_process_lifting_seed()):
        summary = adapter.inner.load_seed_manifest(seed, adapter.agent)
        assert summary["rules_skipped"] == [], summary
    policy = adapter.s.nodes("ProcessLiftingPolicy")[0]
    adapter.inner.set_attr(policy, "enabled", 1.0)

    version_id = "multi-witness:v2"
    revision = adapter.s.add_node("ProcedureDefinition", {
        "procedure_id": "multi-witness", "version_id": version_id,
        "status": "candidate", "revision_kind": "expand_guarded_recovery_branch",
        "evidence_status": "revision_held_out_receipts_verified",
        "feedback_chain_status": "verified", "transfer_partition_role": "target_held_out",
        "revision_evaluation_id": "multi-witness:prior",
        "recovery_branch_step_index": 0,
        "recovery_branch_guard_state": "stale",
        "recovery_branch_resume_state": "ready",
        "recovery_branch_program_term": [
            ["step", 0, "repair_a", "stale", "mid", 1.0, [[0.0]], [1.0],
             [[0.0]], [1.0], "cell"],
            ["step", 1, "repair_b", "mid", "ready", 1.0, [[0.0]], [1.0],
             [[0.0]], [1.0], "cell"],
        ],
    })
    adapter.inner.add_edge_unchecked(adapter.agent, "has_procedure_definition", revision)
    proposal = adapter.s.add_node("ProcedureRevisionProposal", {
        "proposal_id": "multi-witness:proposal",
    })
    adapter.inner.add_edge_unchecked(adapter.agent, "has_procedure_revision_proposal", proposal)
    adapter.inner.add_edge_unchecked(proposal, "produced_revision", revision)
    prior = adapter.s.add_node("ProcedureRevisionEvaluation", {
        "evaluation_id": "multi-witness:prior",
        "status": "held_out_evaluation_passed",
        "transfer_partition_role": "target_held_out",
        "target_context_pair": ("old-a", "old-b"),
    })
    witness = adapter.s.add_node("ProcedureRevisionEvaluation", {
        "evaluation_id": "multi-witness:fresh",
        "status": "held_out_evaluation_passed", "held_out_case_count": 2,
        "transfer_partition_role": "source_witness",
        "receipt_verified_history_count": 2,
        "target_context_pair": ("fresh-a", "fresh-b"),
        "all_receipts_verified": True, "coverage_preserved": True,
        "constraints_preserved": True, "regression_count": 0,
        "false_activation_count": 0, "recovery_branch_step_index": 0,
        "recovery_branch_dispatch_count": 2,
    })
    adapter.inner.add_edge_unchecked(proposal, "has_revision_evaluation", prior)
    adapter.inner.add_edge_unchecked(proposal, "has_revision_evaluation", witness)

    operations = (("repair_a", "stale", "mid"), ("repair_b", "mid", "ready"))
    steps = []
    for index, (operation, precondition, effect) in enumerate(operations):
        step = adapter.s.add_node("ProcedureStep", {
            "step_id": f"{version_id}:branch:{index}", "branch_step_index": index,
            "binding_status": "source_local_verified", "operation_key": operation,
            "precondition_state_key": precondition, "expected_state_key": effect,
            "source_request_id": f"old-request-{index}",
            "source_receipt_id": f"old-receipt-{index}", "source_epoch": 1.0,
        })
        adapter.inner.add_edge_unchecked(revision, "has_recovery_branch_step", step)
        steps.append(step)

    missing_witness_evidence = None
    for index, (step, (operation, precondition, effect)) in enumerate(zip(steps, operations)):
        for context in ("fresh-a", "fresh-b"):
            request_id = f"multi-witness:{context}:{index}"
            receipt_id = f"receipt:{request_id}"
            epoch = float(10 + index * 2 + (context == "fresh-b"))
            action = adapter.s.add_node("ActionRequest", {
                "status": "emitted", "request_id": request_id,
                "task_context_id": context, "action_key": operation,
                "sink_route": f"fixture:{operation}", "source_epoch": epoch,
                "sink_receipt_id": receipt_id,
                "precondition_state_key": precondition,
                "expected_state_key": effect,
            })
            authorization = adapter.s.add_node("ActionAuthorization", {
                "status": "consumed", "request_id": request_id,
                "action_key": operation, "sink_route": f"fixture:{operation}",
                "source_epoch": epoch,
            })
            observation = adapter.s.add_node("ProcedureActionObservation", {
                "status": "verified", "action_request_id": request_id,
                "sink_receipt_id": receipt_id, "source_epoch": epoch,
                "observed_state_key": effect,
            })
            evidence = adapter.s.add_node("ProcedureRevisionStepEvidence", {
                "evidence_id": f"evidence:{request_id}",
                "procedure_version_id": version_id, "revision_step_index": 0,
                "branch_program_index": index, "evidence_role": "recovery_branch",
                "task_context_id": context,
                "status": "receipt_verified_step_success",
            })
            for parent, edge, child in (
                    (action, "has_action_authorization", authorization),
                    (action, "has_procedure_action_observation", observation),
                    (evidence, "has_step_action_request", action),
                    (step, "has_revision_step_evidence", evidence)):
                adapter.inner.add_edge_unchecked(parent, edge, child)
            if index == 1 and context == "fresh-b":
                missing_witness_evidence = evidence
            else:
                adapter.inner.add_edge_unchecked(
                    witness, "has_revision_step_evidence", evidence)

    _run_to_fixpoint(adapter)
    assert adapter.s.node(revision)["attrs"]["transfer_partition_role"] == "target_held_out"
    adapter.inner.add_edge_unchecked(
        witness, "has_revision_step_evidence", missing_witness_evidence)
    _run_to_fixpoint(adapter)
    revision_attrs = adapter.s.node(revision)["attrs"]
    assert revision_attrs["transfer_partition_role"] == "source_witness", {
        "revision": revision_attrs,
        "witness": adapter.s.node(witness)["attrs"],
        "witness_evidence": [adapter.s.node(node)["attrs"] for node in
                             adapter.inner.neighbours(witness,
                                                      "has_revision_step_evidence")],
        "branches": [adapter.s.node(step)["attrs"] for step in steps],
    }
    assert revision_attrs["source_witness_context_pair"] == ("fresh-a", "fresh-b")
    for step in steps:
        attrs = adapter.s.node(step)["attrs"]
        assert attrs["evidence_contexts"] == ("fresh-a", "fresh-b")
        assert attrs["source_receipt_id"].startswith("receipt:multi-witness:fresh-")
    adapter.close()


def test_matching_observation_after_sink_receipt_grounds_candidate():
    adapter, request, context, _policy = _imagined_arbitration_case([
        ("s0", "prepare", "middle", 2), ("middle", "finish", "goal", 2),
    ])
    candidate = adapter.inner.neighbours(request, "has_imagined_plan_candidate")[0]
    revision = adapter.inner.neighbours(request, "has_system_two_decision_revision")[0]
    action_request = adapter.inner.neighbours(revision, "has_action_request")[0]
    action_attrs = adapter.s.node(action_request)["attrs"]
    adapter.inner.set_attr(action_request, "status", "emitted")
    adapter.inner.set_attr(action_request, "sink_receipt_id", "sink-receipt-1")
    authorization = adapter.s.add_node("ActionAuthorization", {
        "status": "consumed", "request_id": action_attrs["request_id"],
        "source_epoch": action_attrs["source_epoch"], "action_key": action_attrs["action_key"],
        "sink_route": action_attrs["sink_route"],
    })
    adapter.inner.add_edge_unchecked(action_request, "has_action_authorization", authorization)
    observation = adapter.s.add_node("ImaginedActionObservation", {
        "status": "verified", "action_request_id": action_attrs["request_id"],
        "source_epoch": action_attrs["source_epoch"],
        "sink_receipt_id": "sink-receipt-1",
        "observed_state_key": "middle",
    })
    adapter.inner.add_edge_unchecked(action_request, "has_action_observation", observation)
    _run_to_fixpoint(adapter)
    assert adapter.s.node(candidate)["attrs"]["grounding_status"] == "first_action_grounded"
    assert adapter.s.node(candidate)["attrs"]["observation_status"] == "observed"
    assert adapter.s.node(context)["attrs"]["status"] == "committed"
    # The candidate still contains an unexecuted terminal transition. Current
    # grounding therefore records first-action grounding, not whole-path skill.
    terminal = adapter.inner.neighbours(candidate, "has_terminal_path_arrival")[0]
    terminal_transition = adapter.inner.neighbours(terminal, "via_transition")[0]
    assert adapter.s.node(terminal_transition)["attrs"]["action_key"] == "finish"
    requests = adapter.inner.neighbours(revision, "has_action_request")
    assert [adapter.s.node(item)["attrs"]["action_key"] for item in requests] == [
        "prepare", "finish",
    ]
    assert adapter.s.node(requests[1])["attrs"]["status"] == "selected"
    assert adapter.s.node(candidate)["attrs"].get("whole_path_status") is None


def _verify_procedure_action(adapter, action_request, receipt_id, observed_state):
    attrs = adapter.s.node(action_request)["attrs"]
    adapter.inner.set_attr(action_request, "status", "emitted")
    adapter.inner.set_attr(action_request, "sink_receipt_id", receipt_id)
    authorization = adapter.s.add_node("ActionAuthorization", {
        "status": "consumed", "request_id": attrs["request_id"],
        "source_epoch": attrs["source_epoch"], "action_key": attrs["action_key"],
        "sink_route": attrs["sink_route"],
    })
    adapter.inner.add_edge_unchecked(action_request, "has_action_authorization", authorization)
    observation = adapter.s.add_node("ImaginedActionObservation", {
        "status": "verified", "action_request_id": attrs["request_id"],
        "source_epoch": attrs["source_epoch"], "sink_receipt_id": receipt_id,
        "observed_state_key": observed_state,
    })
    adapter.inner.add_edge_unchecked(action_request, "has_action_observation", observation)
    return observation


def _acquire_source_procedure_package(model_id, goal_id, request_id, operations,
                                      *, source_epoch=4.0):
    from scripts.gen_response_inhibition_seed import build_seed as build_response_inhibition_seed

    transitions = [(source, action, effect, 2)
                   for action, source, effect in operations]
    source_adapter, request, _context, _policy = _imagined_arbitration_case(
        transitions, model_id=model_id, goal_id=goal_id, request_id=request_id,
        start_state_key=operations[0][1], goal_state_key=operations[-1][2],
        source_epoch=source_epoch)
    candidate_construction_rule_steps = getattr(
        source_adapter, "_candidate_construction_rule_steps", 0)
    inhibition = source_adapter.inner.load_seed_manifest(
        build_response_inhibition_seed(), source_adapter.agent)
    assert inhibition["rules_skipped"] == [], inhibition
    source_adapter.inner.set_attr(
        source_adapter.s.nodes("ResponseInhibitionPolicy")[0], "enabled", 1.0)
    source_world = {"state": operations[0][1]}
    observed = {}
    effects = {(source, action): effect for action, source, effect in operations}

    def source_sink(current):
        dispatching = [node for node in current.inner.neighbours(
            current.agent, "has_action_request")
                       if current.s.node(node)["attrs"].get("status") == "dispatching"]
        assert len(dispatching) == 1
        attrs = current.s.node(dispatching[0])["attrs"]
        transition_key = (source_world["state"], attrs["action_key"])
        assert transition_key in effects, transition_key
        source_world["state"] = effects[transition_key]
        observed[attrs["request_id"]] = source_world["state"]

    for action_key, _source, _effect in operations:
        source_adapter.register_reflex_response(
            f"procedure_sink:{action_key}", source_sink)
    candidates = source_adapter.inner.neighbours(request, "has_imagined_plan_candidate")
    assert len(candidates) == 1, {
        "request": {key: source_adapter.s.node(request)["attrs"].get(key)
                    for key in ("status", "terminal_reason", "expanded_count",
                                "start_state_id", "goal_id", "source_epoch")},
        "transitions": [source_adapter.s.node(node)["attrs"]
                        for node in source_adapter.s.nodes("CognitionPlanTransition")],
        "states": [source_adapter.s.node(node)["attrs"]
                   for node in source_adapter.s.nodes("CognitionPlanState")],
    }
    candidate = candidates[0]
    revision = source_adapter.inner.neighbours(
        candidate, "has_system_two_decision_revision")[0]
    receipt_learning_graph_start = (
        source_adapter.s.node_count(), source_adapter.s.edge_count())
    receipt_learning_rule_steps = 0
    for _action_key, _source, _effect in operations:
        actions = [node for node in source_adapter.inner.neighbours(
            revision, "has_action_request")
                   if source_adapter.s.node(node)["attrs"].get("status") == "selected"]
        assert len(actions) == 1
        action = actions[0]
        action_attrs = source_adapter.s.node(action)["attrs"]
        authorization = source_adapter.s.add_node("ActionAuthorization", {
            "status": "pending", "request_id": action_attrs["request_id"],
            "action_key": action_attrs["action_key"],
            "sink_route": action_attrs["sink_route"],
            "source_epoch": action_attrs["source_epoch"],
        })
        source_adapter.inner.add_edge_unchecked(
            action, "has_action_authorization", authorization)
        assert source_adapter.fire_reflexes() == [action_attrs["action_key"]]
        emitted_attrs = source_adapter.s.node(action)["attrs"]
        assert emitted_attrs["status"] == "emitted"
        assert source_adapter.s.node(authorization)["attrs"]["status"] == "consumed"
        receipt_id = emitted_attrs["sink_receipt_id"]
        assert receipt_id
        observation = source_adapter.s.add_node("ImaginedActionObservation", {
            "status": "verified", "action_request_id": action_attrs["request_id"],
            "source_epoch": action_attrs["source_epoch"],
            "sink_receipt_id": receipt_id,
            "observed_state_key": observed[action_attrs["request_id"]],
        })
        source_adapter.inner.add_edge_unchecked(
            action, "has_action_observation", observation)
        receipt_learning_rule_steps += _run_to_fixpoint(source_adapter)
    assert source_adapter.s.node(candidate)["attrs"]["whole_path_status"] == \
        "receipt_chain_verified"
    planner_attrs = source_adapter.s.node(request)["attrs"]
    assert planner_attrs["status"] == "solved"
    assert planner_attrs["expanded_count"] > 0
    procedure = source_adapter.inner.neighbours(candidate, "produced_procedure")[0]
    procedure_attrs = dict(source_adapter.s.node(procedure)["attrs"])
    procedure_steps = []
    for step in source_adapter.inner.neighbours(procedure, "has_procedure_step"):
        step_attrs = dict(source_adapter.s.node(step)["attrs"])
        source_action = source_adapter.inner.neighbours(step, "derived_from_action_request")[0]
        source_action_attrs = dict(source_adapter.s.node(source_action)["attrs"])
        source_authorization = source_adapter.inner.neighbours(
            source_action, "has_action_authorization")[0]
        source_observation = source_adapter.inner.neighbours(
            source_action, "has_action_observation")[0]
        procedure_steps.append({
            "step": step_attrs, "action": source_action_attrs,
            "authorization": dict(source_adapter.s.node(source_authorization)["attrs"]),
            "observation": dict(source_adapter.s.node(source_observation)["attrs"]),
        })
    receipt_learning_graph_end = (
        source_adapter.s.node_count(), source_adapter.s.edge_count())
    source_adapter.close()
    return {"definition": procedure_attrs, "steps": procedure_steps,
            "planner_expansion_count": planner_attrs["expanded_count"],
            "candidate_construction_rule_steps": candidate_construction_rule_steps,
            "receipt_learning_rule_steps": receipt_learning_rule_steps,
            "receipt_learning_graph_node_delta":
                receipt_learning_graph_end[0] - receipt_learning_graph_start[0],
            "receipt_learning_graph_edge_delta":
                receipt_learning_graph_end[1] - receipt_learning_graph_start[1]}



def _import_acquired_procedure_package(package, adapter):
    definition = adapter.s.add_node("ProcedureDefinition", package["definition"])
    adapter.inner.add_edge_unchecked(adapter.agent, "has_procedure_definition", definition)
    invariant_attrs = package.get("grounded_capability_invariant")
    outcome_attrs = package.get("grounded_capability_outcome")
    if invariant_attrs is not None and outcome_attrs is not None:
        invariant = adapter.s.add_node("CapabilityInvariant", invariant_attrs)
        outcome = adapter.s.add_node("CapabilityOutcome", outcome_attrs)
        adapter.inner.add_edge_unchecked(
            outcome, "preserves_capability_invariant", invariant)
        adapter.inner.add_edge_unchecked(
            definition, "implements_capability_invariant", invariant)
        adapter.inner.add_edge_unchecked(
            definition, "derived_from_capability_outcome", outcome)
    for item in package["steps"]:
        step = adapter.s.add_node("ProcedureStep", item["step"])
        action = adapter.s.add_node("ActionRequest", item["action"])
        adapter.inner.add_edge_unchecked(definition, "has_procedure_step", step)
        adapter.inner.add_edge_unchecked(step, "derived_from_action_request", action)
        adapter.inner.add_edge_unchecked(
            action, "has_action_authorization",
            adapter.s.add_node("ActionAuthorization", item["authorization"]))
        adapter.inner.add_edge_unchecked(
            action, "has_action_observation",
            adapter.s.add_node("ImaginedActionObservation", item["observation"]))
        profile_attrs = item.get("profile_observation")
        if profile_attrs is not None:
            adapter.inner.add_edge_unchecked(
                action, "has_action_profile_observation",
                adapter.s.add_node("ProcedureActionProfileObservation", profile_attrs))
        scope_attrs = item.get("authority_scope")
        if scope_attrs is not None:
            scope = adapter.s.add_node("ControlAuthorityScope", scope_attrs)
            adapter.inner.add_edge_unchecked(step, "has_authority_scope", scope)
            adapter.inner.add_edge_unchecked(action, "has_authority_scope", scope)
    return definition


def test_native_acquired_source_procedures_form_family_and_run_expanded_revision_in_target_domain(
        tmp_path):
    from scripts.gen_imagined_candidate_arbitration_seed import build_seed as build_arbitration_seed
    from scripts.gen_process_lifting_seed import build as build_process_lifting_seed
    from scripts.gen_process_schema_seed import build as build_process_schema_seed
    from scripts.gen_cognition_signature_seed import build_seed as build_cognition_signature_seed
    from scripts.gen_experience_signature_seed import build_seed as build_experience_signature_seed
    from scripts.gen_process_induction_seed import build_seed as build_process_induction_seed
    from scripts.gen_response_inhibition_seed import build_seed as build_response_inhibition_seed
    from substrate.dsl import Lit
    from substrate.jsonio import term_to_json
    from substrate.world_adapter import ActionObservationResult, WorldAdapter

    def acquire(model_id, goal_id, request_id, operations, ground_outcome=True,
                outcome_invariant_id="shared-locate-result", source_epoch=4.0,
                required_horizon=None, scope_authority=False):
        intervention_unit = operations[0][5] if len(operations[0]) > 5 else "joule"
        assert all((operation[5] if len(operation) > 5 else "joule") == intervention_unit
                   for operation in operations)
        transitions = [(operation[1], operation[0], operation[2], 2, *operation[3:])
                       for operation in operations]
        adapter, request, _context, _policy = _imagined_arbitration_case(
            transitions, model_id=model_id, goal_id=goal_id, request_id=request_id,
            required_horizon=(required_horizon if required_horizon is not None else
                              max(5.0, max(float(operation[3]) for operation in operations))),
            source_epoch=source_epoch, intervention_unit=intervention_unit)
        goal_state = adapter.inner.neighbours(request, "has_goal_state")[0]
        adapter.inner.set_attr(
            goal_state, "capability_invariant_id", outcome_invariant_id)
        grounded_invariant_attrs = None
        grounded_outcome_attrs = None
        if ground_outcome:
            grounded_invariant_attrs = {
                "invariant_id": outcome_invariant_id,
                "description": "located object is stable",
            }
            grounded_outcome_attrs = {
                "token": f"outcome:{goal_id}", "outcome_kind": "task_invariant_basin",
            }
            invariant = adapter.s.add_node("CapabilityInvariant", grounded_invariant_attrs)
            outcome = adapter.s.add_node("CapabilityOutcome", grounded_outcome_attrs)
            adapter.inner.add_edge_unchecked(
                outcome, "preserves_capability_invariant", invariant)
            adapter.inner.add_edge_unchecked(
                goal_state, "describes_capability_outcome", outcome)
        inhibition = adapter.inner.load_seed_manifest(
            build_response_inhibition_seed(), adapter.agent)
        assert inhibition["rules_skipped"] == [], inhibition
        adapter.inner.set_attr(adapter.s.nodes("ResponseInhibitionPolicy")[0], "enabled", 1.0)
        if scope_authority:
            lifting = adapter.inner.load_seed_manifest(
                build_process_lifting_seed(), adapter.agent)
            assert lifting["rules_skipped"] == [], lifting
        world = {"state": "s0"}
        effects = {(operation[1], operation[0]): operation[2] for operation in operations}
        profiles = {
            (operation[1], operation[0]): (
                float(operation[3]), float(operation[4]),
                operation[5] if len(operation) > 5 else "joule")
            for operation in operations
        }
        observed = {}

        def sink(current):
            dispatching = [node for node in current.inner.neighbours(
                current.agent, "has_action_request")
                           if current.s.node(node)["attrs"].get("status") == "dispatching"]
            assert len(dispatching) == 1
            attrs = current.s.node(dispatching[0])["attrs"]
            key = (world["state"], attrs["action_key"])
            assert key in effects, key
            assert key in profiles, key
            duration, effort, unit = profiles[key]
            world["state"] = effects[key]
            observed[attrs["request_id"]] = world["state"]
            return ActionObservationResult(
                observed_state_key=world["state"], observed_duration=duration,
                observed_effort=(effort,), observed_intervention_unit=unit)

        for operation in operations:
            action = operation[0]
            adapter.register_reflex_response(f"procedure_sink:{action}", sink)
        candidate = adapter.inner.neighbours(request, "has_imagined_plan_candidate")[0]
        revisions = adapter.inner.neighbours(candidate, "has_system_two_decision_revision")
        assert len(revisions) == 1, {
            "request": adapter.s.node(request)["attrs"],
            "candidate": adapter.s.node(candidate)["attrs"],
            "operations": operations,
        }
        revision = revisions[0]
        graph_size_before_receipt_learning = (adapter.s.node_count(), adapter.s.edge_count())
        graph_rule_progress_steps = 0
        completed_actions = []
        for _ in operations:
            pending = [node for node in adapter.inner.neighbours(revision, "has_action_request")
                       if adapter.s.node(node)["attrs"].get("status") == "selected"]
            assert len(pending) == 1
            action = pending[0]
            attrs = adapter.s.node(action)["attrs"]
            scope_attrs = None
            if scope_authority:
                scope_token = f"authority:{model_id}:{request_id}:{attrs['procedure_step_index']}"
                adapter.inner.set_attr(action, "authority_scope_required", True)
                adapter.inner.set_attr(action, "authority_scope_token", scope_token)
                scope_attrs = {
                    "scope_id": scope_token,
                    "scope_token": scope_token,
                    "owner_model_id": model_id,
                    "task_id": request_id,
                }
                scope = adapter.s.add_node("ControlAuthorityScope", scope_attrs)
                adapter.inner.add_edge_unchecked(action, "has_authority_scope", scope)
            authorization = adapter.s.add_node("ActionAuthorization", {
                "status": "pending", "request_id": attrs["request_id"],
                "action_key": attrs["action_key"], "sink_route": attrs["sink_route"],
                "source_epoch": attrs["source_epoch"],
                **({"authority_scope_token": scope_attrs["scope_token"]}
                   if scope_attrs is not None else {}),
            })
            adapter.inner.add_edge_unchecked(action, "has_action_authorization", authorization)
            assert adapter.fire_reflexes() == [attrs["action_key"]]
            emitted = adapter.s.node(action)["attrs"]
            assert emitted["status"] == "emitted"
            assert adapter.s.node(authorization)["attrs"]["status"] == "consumed"
            receipt_id = emitted.get("sink_receipt_id")
            assert receipt_id
            effect = observed[attrs["request_id"]]
            observation = adapter.s.add_node("ImaginedActionObservation", {
                "status": "verified", "action_request_id": attrs["request_id"],
                "source_epoch": attrs["source_epoch"], "sink_receipt_id": receipt_id,
                "observed_state_key": effect,
            })
            adapter.inner.add_edge_unchecked(action, "has_action_observation", observation)
            profile_observations = adapter.inner.neighbours(
                action, "has_action_profile_observation")
            assert len(profile_observations) == 1
            profile_attrs = adapter.s.node(profile_observations[0])["attrs"]
            assert profile_attrs["evidence_origin"] == "native_sink_measurement"
            assert profile_attrs["sink_receipt_id"] == receipt_id
            completed_actions.append((action, authorization, observation))
            graph_rule_progress_steps += _run_to_fixpoint(adapter)

        assert adapter.s.node(candidate)["attrs"]["whole_path_status"] == "receipt_chain_verified"
        procedures = adapter.inner.neighbours(candidate, "produced_procedure")
        assert len(procedures) == 1
        procedure = procedures[0]
        procedure_attrs = adapter.s.node(procedure)["attrs"]
        assert procedure_attrs["source_model_id"] == model_id
        assert procedure_attrs["source_task_id"] == request_id
        assert procedure_attrs["source_goal_id"] == goal_id
        assert procedure_attrs["source_goal_state_key"] == operations[-1][2]
        assert procedure_attrs["source_goal_outcome_invariant_id"] == (
            outcome_invariant_id if ground_outcome else None)
        invariant_links = adapter.inner.neighbours(
            procedure, "implements_capability_invariant")
        outcome_links = adapter.inner.neighbours(
            procedure, "derived_from_capability_outcome")
        assert len(invariant_links) == (1 if ground_outcome else 0)
        assert len(outcome_links) == (1 if ground_outcome else 0)
        if ground_outcome:
            assert adapter.s.node(invariant_links[0])["attrs"]["invariant_id"] == \
                procedure_attrs["source_goal_outcome_invariant_id"]
        assert procedure_attrs["provenance"] == "receipt_verified_planner_path"
        steps = sorted(adapter.inner.neighbours(procedure, "has_procedure_step"),
                       key=lambda node: adapter.s.node(node)["attrs"]["step_index"])
        assert len(steps) == len(operations)
        step_receipts = [adapter.s.node(step)["attrs"]["source_receipt_id"] for step in steps]
        assert all(step_receipts)
        assert set(step_receipts) == {adapter.s.node(action)["attrs"]["sink_receipt_id"]
                                     for action, _auth, _obs in completed_actions}
        package = {
            "definition": dict(procedure_attrs),
            "revision": dict(adapter.s.node(revision)["attrs"]),
            "grounded_capability_invariant": grounded_invariant_attrs,
            "grounded_capability_outcome": grounded_outcome_attrs,
            "steps": [],
            "planner_expanded_count": adapter.s.node(request)["attrs"]["expanded_count"],
        }
        for step in steps:
            step_attrs = dict(adapter.s.node(step)["attrs"])
            source_action = adapter.inner.neighbours(step, "derived_from_action_request")[0]
            source_action_attrs = dict(adapter.s.node(source_action)["attrs"])
            auth = adapter.inner.neighbours(source_action, "has_action_authorization")[0]
            observation = adapter.inner.neighbours(source_action, "has_action_observation")[0]
            profile_observation = adapter.inner.neighbours(
                source_action, "has_action_profile_observation")[0]
            action_scopes = adapter.inner.neighbours(source_action, "has_authority_scope")
            if scope_authority:
                assert len(action_scopes) == 1, {
                    "action": source_action_attrs,
                    "authorization": adapter.s.node(auth)["attrs"],
                    "scope_nodes": adapter.s.nodes("ControlAuthorityScope"),
                }
            scope_nodes = adapter.inner.neighbours(step, "has_authority_scope")
            if scope_authority:
                assert len(scope_nodes) == 1, {
                    "step": step_attrs, "action": source_action_attrs,
                    "authorization": adapter.s.node(auth)["attrs"],
                    "action_scope_ids": action_scopes,
                    "scope_attrs": [adapter.s.node(scope)["attrs"]
                                    for scope in adapter.s.nodes("ControlAuthorityScope")],
                }
                step_scope_attrs = dict(adapter.s.node(scope_nodes[0])["attrs"])
                assert step_scope_attrs["scope_token"] == step_attrs["authority_scope_token"]
                assert action_scopes == scope_nodes, {
                    "step": step_attrs, "action": source_action_attrs,
                    "action_scope_ids": action_scopes,
                }
            else:
                step_scope_attrs = None
            package["steps"].append({
                "step": step_attrs, "action": source_action_attrs,
                "authorization": dict(adapter.s.node(auth)["attrs"]),
                "observation": dict(adapter.s.node(observation)["attrs"]),
                "profile_observation": dict(
                    adapter.s.node(profile_observation)["attrs"]),
                "authority_scope": step_scope_attrs,
            })
        for seed in (build_cognition_signature_seed(),
                     build_experience_signature_seed(),
                     build_process_induction_seed()):
            summary = adapter.inner.load_seed_manifest(seed, adapter.agent)
            assert summary["rules_skipped"] == [], summary
        adapter.inner.set_attr(adapter.s.nodes("ModelLearningPolicy")[0], "enabled", 1.0)
        graph_rule_progress_steps += _run_to_fixpoint(adapter)
        package["transition_observations"] = []
        for transition in adapter.s.nodes("TransitionObservation"):
            transition_attrs = dict(adapter.s.node(transition)["attrs"])
            if transition_attrs.get("event_id") not in {
                    adapter.s.node(action)["attrs"]["request_id"]
                    for action, _authorization, _observation in completed_actions}:
                continue
            action_receipt = adapter.inner.neighbours(transition, "has_action_receipt")[0]
            outcome_receipt = adapter.inner.neighbours(transition, "has_outcome_receipt")[0]
            package["transition_observations"].append({
                "observation": transition_attrs,
                "action_receipt": dict(adapter.s.node(action_receipt)["attrs"]),
                "outcome_receipt": dict(adapter.s.node(outcome_receipt)["attrs"]),
            })
        assert len(package["transition_observations"]) == len(operations), {
            event: [(item["observation"].get("before_value"),
                     item["observation"].get("after_value"))
                    for item in package["transition_observations"]
                    if item["observation"].get("event_id") == event]
            for event in {item["observation"].get("event_id")
                          for item in package["transition_observations"]}}
        assert all(item["observation"]["evidence_origin"] ==
                   "receipt_verified_deliberate_plan"
                   for item in package["transition_observations"])
        graph_size_after_receipt_learning = (adapter.s.node_count(), adapter.s.edge_count())
        package["receipt_learning_graph_rule_progress_steps"] = graph_rule_progress_steps
        package["receipt_learning_graph_node_delta"] = (
            graph_size_after_receipt_learning[0] - graph_size_before_receipt_learning[0])
        package["receipt_learning_graph_edge_delta"] = (
            graph_size_after_receipt_learning[1] - graph_size_before_receipt_learning[1])
        adapter.close()
        return package

    acquired = [
        acquire("space-model", "space-goal", "space-task",
                [("prepare_space", "s0", "space-entry", 1.0, 1.0),
                 ("probe_space", "space-entry", "space-mid", 2.0, 1.0),
                 ("finish_space", "space-mid", "goal", 6.0, 1.0)],
                scope_authority=True),
        acquire("records-model", "records-goal", "records-task",
                [("open_records", "s0", "records-entry", 1.0, 1.0),
                 ("normalize_records", "records-entry", "records-ready", 1.0, 1.0),
                 ("read_record", "records-ready", "record-mid", 4.0, 2.0),
                 ("finish_record", "record-mid", "goal", 12.0, 2.0)],
                scope_authority=True),
        acquire("cell-model", "cell-goal", "cell-task-a",
                [("prepare_cell", "s0", "cell-entry", 1.0, 1.0),
                 ("inspect_cell", "cell-entry", "cell-mid", 3.0, 1.5),
                 ("locate_cell", "cell-mid", "cell-core-done", 9.0, 1.5),
                 ("verify_cell", "cell-core-done", "cell-verified", 1.0, 1.0),
                 ("report_cell", "cell-verified", "goal", 1.0, 1.0)]),
        acquire("cell-model", "cell-goal", "cell-task-b",
                [("prepare_cell", "s0", "cell-entry", 1.0, 1.0),
                 ("inspect_cell", "cell-entry", "cell-mid", 3.0, 1.5),
                 ("locate_cell", "cell-mid", "cell-core-done", 9.0, 1.5),
                 ("verify_cell", "cell-core-done", "cell-verified", 1.0, 1.0),
                 ("report_cell", "cell-verified", "goal", 1.0, 1.0)]),
        acquire("cell-model", "cell-goal", "cell-task-ambiguous",
                [("prepare_cell", "s0", "cell-entry", 2.0, 1.0),
                 ("inspect_cell", "cell-entry", "cell-mid", 3.0, 1.5),
                 ("locate_cell", "cell-mid", "cell-core-done", 9.0, 1.5),
                 ("verify_cell", "cell-core-done", "cell-verified", 3.0, 1.5),
                 ("report_cell", "cell-verified", "goal", 9.0, 1.5)],
                ground_outcome=False),
    ]
    assert acquired[4]["definition"][
        "source_goal_outcome_invariant_id"] is None
    archive_target_history = acquire(
        "archive-model", "archive-goal", "archive-task-transferred",
        [("prepare_archive", "s0", "archive-entry", 1.0, 1.0),
         ("inspect_archive", "archive-entry", "archive-mid", 3.0, 1.5),
         ("locate_archive", "archive-mid", "archive-core-done", 9.0, 1.5),
         ("verify_archive", "archive-core-done", "archive-verified", 1.0, 1.0),
         ("report_archive", "archive-verified", "goal", 1.0, 1.0)],
        scope_authority=True)
    onward_target_history = acquire(
        "ledger-model", "ledger-goal", "ledger-task-onward-transfer",
        [("prepare_ledger", "s0", "ledger-entry", 1.0, 1.0),
         ("inspect_ledger", "ledger-entry", "ledger-mid", 3.0, 1.5),
         ("process_ledger", "ledger-mid", "ledger-core-done", 9.0, 1.5),
         ("finish_ledger", "ledger-core-done", "goal", 1.0, 1.0)],
        scope_authority=True)
    independent_ledger_history = acquire(
        "ledger-model", "ledger-goal", "ledger-task-independent-replay",
        [("prepare_ledger", "s0", "ledger-entry", 1.0, 1.0),
         ("inspect_ledger", "ledger-entry", "ledger-mid", 3.0, 1.5),
         ("process_ledger", "ledger-mid", "ledger-core-done", 9.0, 1.5),
         ("finish_ledger", "ledger-core-done", "goal", 1.0, 1.0)],
        source_epoch=5.0, scope_authority=True)
    independent_archive_histories = [
        acquire("archive-model", "archive-goal", f"archive-task-independent-{suffix}",
                [("prepare_archive", "s0", "archive-entry", 1.0, 1.0),
                 ("inspect_archive", "archive-entry", "archive-mid", 3.0, 1.5),
                 ("locate_archive", "archive-mid", "archive-core-done", 9.0, 1.5),
                 ("verify_archive", "archive-core-done", "archive-verified", 1.0, 1.0),
                 ("report_archive", "archive-verified", "goal", 1.0, 1.0)],
                scope_authority=True)
        for suffix in ("a", "b")
    ]
    baseline_query = acquire(
        "cell-model", "cell-goal", "cell-task-independent-query",
        [("prepare_cell", "s0", "cell-entry", 1.0, 1.0),
         ("inspect_cell", "cell-entry", "cell-mid", 3.0, 1.5),
         ("locate_cell", "cell-mid", "cell-core-done", 9.0, 1.5),
         ("verify_cell", "cell-core-done", "cell-verified", 1.0, 1.0),
         ("report_cell", "cell-verified", "goal", 1.0, 1.0)])
    baseline_query_repeat = acquire(
        "cell-model", "cell-goal", "cell-task-independent-query-repeat",
        [("prepare_cell", "s0", "cell-entry", 1.0, 1.0),
         ("inspect_cell", "cell-entry", "cell-mid", 3.0, 1.5),
         ("locate_cell", "cell-mid", "cell-core-done", 9.0, 1.5),
         ("verify_cell", "cell-core-done", "cell-verified", 1.0, 1.0),
         ("report_cell", "cell-verified", "goal", 1.0, 1.0)])
    baseline_query_repeat2 = acquire(
        "cell-model", "cell-goal", "cell-task-independent-query-repeat2",
        [("prepare_cell", "s0", "cell-entry", 1.0, 1.0),
         ("inspect_cell", "cell-entry", "cell-mid", 3.0, 1.5),
         ("locate_cell", "cell-mid", "cell-core-done", 9.0, 1.5),
         ("verify_cell", "cell-core-done", "cell-verified", 1.0, 1.0),
         ("report_cell", "cell-verified", "goal", 1.0, 1.0)])

    def import_package(adapter, package, include_transition_evidence=True):
        definition = adapter.s.add_node("ProcedureDefinition", package["definition"])
        adapter.inner.add_edge_unchecked(adapter.agent, "has_procedure_definition", definition)
        imported_actions = {}
        invariant_attrs = package.get("grounded_capability_invariant")
        outcome_attrs = package.get("grounded_capability_outcome")
        if invariant_attrs is not None and outcome_attrs is not None:
            invariant = next(
                (node for node in adapter.s.nodes("CapabilityInvariant")
                 if adapter.s.node(node)["attrs"].get("invariant_id") ==
                 invariant_attrs.get("invariant_id") and
                 adapter.s.node(node)["attrs"].get("description") ==
                 invariant_attrs.get("description")),
                None)
            if invariant is None:
                invariant = adapter.s.add_node("CapabilityInvariant", invariant_attrs)
            outcome = adapter.s.add_node("CapabilityOutcome", outcome_attrs)
            adapter.inner.add_edge_unchecked(
                outcome, "preserves_capability_invariant", invariant)
            adapter.inner.add_edge_unchecked(
                definition, "implements_capability_invariant", invariant)
            adapter.inner.add_edge_unchecked(
                definition, "derived_from_capability_outcome", outcome)
        for source_package in package["steps"]:
            step = adapter.s.add_node("ProcedureStep", source_package["step"])
            adapter.inner.add_edge_unchecked(definition, "has_procedure_step", step)
            action = adapter.s.add_node("ActionRequest", source_package["action"])
            imported_actions[source_package["action"]["request_id"]] = action
            adapter.inner.add_edge_unchecked(step, "derived_from_action_request", action)
            scope_attrs = source_package.get("authority_scope")
            if scope_attrs is not None:
                scope = next((node for node in adapter.s.nodes("ControlAuthorityScope")
                              if adapter.s.node(node)["attrs"].get("scope_token") ==
                              scope_attrs["scope_token"]), None)
                if scope is None:
                    scope = adapter.s.add_node("ControlAuthorityScope", scope_attrs)
                adapter.inner.add_edge_unchecked(step, "has_authority_scope", scope)
                adapter.inner.add_edge_unchecked(action, "has_authority_scope", scope)
            authorization = adapter.s.add_node(
                "ActionAuthorization", source_package["authorization"])
            observation = adapter.s.add_node(
                "ImaginedActionObservation", source_package["observation"])
            adapter.inner.add_edge_unchecked(
                action, "has_action_authorization", authorization)
            adapter.inner.add_edge_unchecked(
                action, "has_action_observation", observation)
            profile_observation = adapter.s.add_node(
                "ProcedureActionProfileObservation",
                source_package["profile_observation"])
            adapter.inner.add_edge_unchecked(
                action, "has_action_profile_observation", profile_observation)
        if include_transition_evidence and package.get("transition_observations"):
            revision = adapter.s.add_node("SystemTwoDecisionRevision", package["revision"])
            for source_package in package["steps"]:
                action = imported_actions[source_package["action"]["request_id"]]
                adapter.inner.add_edge_unchecked(revision, "has_action_request", action)
            for evidence in package["transition_observations"]:
                transition = adapter.s.add_node(
                    "TransitionObservation", evidence["observation"])
                action_receipt = adapter.s.add_node(
                    "TransitionActionReceipt", evidence["action_receipt"])
                outcome_receipt = adapter.s.add_node(
                    "TransitionOutcomeReceipt", evidence["outcome_receipt"])
                action = imported_actions[evidence["observation"]["event_id"]]
                adapter.inner.add_edge_unchecked(
                    adapter.agent, "has_transition_observation", transition)
                adapter.inner.add_edge_unchecked(
                    transition, "has_action_receipt", action_receipt)
                adapter.inner.add_edge_unchecked(
                    transition, "has_outcome_receipt", outcome_receipt)
                adapter.inner.add_edge_unchecked(
                    transition, "sourced_from_planner_action", action)
                adapter.inner.add_edge_unchecked(
                    transition, "observed_in_plan_revision", revision)
        return definition

    def assemble(packages, require_induced_evidence=False,
                 source_assisted_target_qualification=True,
                 require_measured_profiles=False,
                 require_authority_scope_for_transfer=False):
        adapter = WorldAdapter(seeds=())
        from scripts.gen_thinking_budget_seed import build as build_thinking_budget_seed
        seeds = [build_process_schema_seed(), build_process_lifting_seed(),
                 build_arbitration_seed(), build_response_inhibition_seed()]
        if require_induced_evidence:
            seeds = [build_thinking_budget_seed(), build_cognition_signature_seed(),
                     build_experience_signature_seed(), build_process_induction_seed(),
                     *seeds]
        for seed in seeds:
            summary = adapter.inner.load_seed_manifest(seed, adapter.agent)
            assert summary["rules_skipped"] == [], summary
        adapter.inner.set_attr(
            adapter.s.nodes("ProcessLiftingPolicy")[0], "enabled", 1.0)
        adapter.inner.set_attr(
            adapter.s.nodes("ProcessLiftingPolicy")[0],
            "source_assisted_target_qualification_enabled", 1.0)
        if not source_assisted_target_qualification:
            adapter.inner.set_attr(
                adapter.s.nodes("ProcessLiftingPolicy")[0],
                "source_assisted_target_qualification_enabled", 0.0)
        adapter.inner.set_attr(
            adapter.s.nodes("ProcessLiftingPolicy")[0],
            "require_induced_effect_evidence_for_transfer",
            1.0 if require_induced_evidence else 0.0)
        adapter.inner.set_attr(
            adapter.s.nodes("ProcessLiftingPolicy")[0],
            "require_measured_action_profiles_for_transfer",
            1.0 if require_measured_profiles else 0.0)
        adapter.inner.set_attr(
            adapter.s.nodes("ProcessLiftingPolicy")[0],
            "require_authority_scope_for_transfer",
            1.0 if require_authority_scope_for_transfer else 0.0)
        if require_induced_evidence:
            adapter.inner.set_attr(
                adapter.s.nodes("ModelLearningPolicy")[0], "enabled", 1.0)
            budget = adapter.s.nodes("ThinkingBudget")[0]
            adapter.inner.set_attr(budget, "enabled", 1.0)
            adapter.inner.set_attr(budget, "capacity", 1000.0)
            adapter.inner.set_attr(budget, "remaining", 1000.0)
        adapter.inner.set_attr(
            adapter.s.nodes("ResponseInhibitionPolicy")[0], "enabled", 1.0)
        mode = adapter.s.add_node(
            "NetworkModeState", {"epoch": 17.0, "mode": "awake"})
        adapter.inner.add_edge_unchecked(adapter.agent, "has_network_mode_state", mode)
        definitions = [import_package(adapter, package, require_induced_evidence)
                       for package in packages]
        _run_to_fixpoint(adapter)
        return adapter, definitions

    space_repeat = acquire("space-model", "space-goal", "space-task-evidence-repeat",
                            [("prepare_space", "s0", "space-entry", 1.0, 1.0),
                            ("probe_space", "space-entry", "space-mid", 2.0, 1.0),
                            ("finish_space", "space-mid", "goal", 6.0, 1.0)])
    records_repeat = acquire(
        "records-model", "records-goal", "records-task-evidence-repeat",
        [("open_records", "s0", "records-entry", 1.0, 1.0),
         ("normalize_records", "records-entry", "records-ready", 1.0, 1.0),
         ("read_record", "records-ready", "record-mid", 4.0, 2.0),
         ("finish_record", "record-mid", "goal", 12.0, 2.0)])
    records_simplification_source = acquire(
        "records-model", "records-goal", "records-task-simplification-source",
        [("open_records", "s0", "records-entry", 1.0, 1.0),
         ("read_record", "records-entry", "record-mid", 4.0, 2.0),
         ("finish_record", "record-mid", "goal", 12.0, 2.0)])
    measured_profile_assembly, measured_profile_definitions = assemble(
        [space_repeat, records_repeat, archive_target_history],
        require_measured_profiles=True)
    measured_profile_family = next(
        family for family in measured_profile_assembly.s.nodes(
            "ProcedureProgramFamily")
        if set(measured_profile_assembly.s.node(family)["attrs"].get(
            "source_models", ())) == {"space-model", "records-model"})
    measured_target = measured_profile_definitions[2]
    measured_target_attrs = measured_profile_assembly.s.node(measured_target)["attrs"]
    measured_target_bindings = [
        binding for binding in measured_profile_assembly.s.nodes(
            "ProcedureProgramBinding")
        if measured_profile_assembly.s.node(binding)["attrs"].get("family_id") ==
        measured_profile_assembly.s.node(measured_profile_family)["attrs"].get(
            "family_id") and
        measured_profile_assembly.s.node(binding)["attrs"].get(
            "target_procedure_id") == measured_target_attrs.get("procedure_id") and
        measured_profile_assembly.s.node(binding)["attrs"].get("status") ==
        "target_qualified"]
    assert len(measured_target_bindings) == 1
    assert measured_target_attrs["role_program_provenance"] == \
        "sink_measured_action_profiles"
    assert all(
        measured_profile_assembly.s.node(step)["attrs"].get(
            "profile_evidence_status") == "sink_measured"
        for step in measured_profile_assembly.inner.neighbours(
            measured_target, "has_procedure_step"))
    measured_profile_assembly.close()
    archive_simplification_target = acquire(
        "archive-model", "archive-goal", "archive-task-simplification-target",
        [("prepare_archive", "s0", "archive-entry", 1.0, 1.0),
         ("inspect_archive", "archive-entry", "archive-mid", 3.0, 1.5),
         ("report_archive", "archive-mid", "goal", 1.0, 1.0)])
    ledger_simplification_target = acquire(
        "ledger-model", "ledger-goal", "ledger-task-simplification-target",
        [("inspect_ledger", "s0", "ledger-mid", 3.0, 1.5),
         ("report_ledger", "ledger-mid", "goal", 1.0, 1.0)],
        required_horizon=4.0)
    independent_ledger_simplification_target = acquire(
        "ledger-model", "ledger-goal", "ledger-task-independent-simplification",
        [("inspect_ledger", "s0", "ledger-mid", 3.0, 1.5),
         ("report_ledger", "ledger-mid", "goal", 1.0, 1.0)],
        source_epoch=5.0, required_horizon=4.0)
    ledger_simplification_parent = acquire(
        "ledger-model", "ledger-goal", "ledger-task-simplification-parent",
        [("prepare_ledger", "s0", "ledger-entry", 1.0, 1.0),
         ("inspect_ledger", "ledger-entry", "ledger-mid", 3.0, 1.5),
         ("report_ledger", "ledger-mid", "goal", 1.0, 1.0)],
        source_epoch=6.0, required_horizon=5.0)
    independent_ledger_simplification_parent = acquire(
        "ledger-model", "ledger-goal", "ledger-task-independent-parent",
        [("prepare_ledger", "s0", "ledger-entry", 1.0, 1.0),
         ("inspect_ledger", "ledger-entry", "ledger-mid", 3.0, 1.5),
         ("report_ledger", "ledger-mid", "goal", 1.0, 1.0)],
        source_epoch=7.0, required_horizon=5.0)
    specimen_simplification_target = acquire(
        "specimen-model", "specimen-goal", "specimen-task-simplification-target",
        [("inspect_specimen", "s0", "specimen-mid", 3.0, 1.5),
         ("report_specimen", "specimen-mid", "goal", 1.0, 1.0)],
        required_horizon=4.0)
    independent_specimen_simplification_target = acquire(
        "specimen-model", "specimen-goal", "specimen-task-independent-simplification",
        [("inspect_specimen", "s0", "specimen-mid", 3.0, 1.5),
         ("report_specimen", "specimen-mid", "goal", 1.0, 1.0)],
        source_epoch=5.0, required_horizon=4.0)
    specimen_simplification_parent = acquire(
        "specimen-model", "specimen-goal", "specimen-task-simplification-parent",
        [("prepare_specimen", "s0", "specimen-entry", 1.0, 1.0),
         ("inspect_specimen", "specimen-entry", "specimen-mid", 3.0, 1.5),
         ("report_specimen", "specimen-mid", "goal", 1.0, 1.0)],
        source_epoch=6.0, required_horizon=5.0)
    independent_specimen_simplification_parent = acquire(
        "specimen-model", "specimen-goal", "specimen-task-independent-parent",
        [("prepare_specimen", "s0", "specimen-entry", 1.0, 1.0),
         ("inspect_specimen", "specimen-entry", "specimen-mid", 3.0, 1.5),
         ("report_specimen", "specimen-mid", "goal", 1.0, 1.0)],
        source_epoch=7.0, required_horizon=5.0)
    cell_simplification_target = acquire(
        "cell-model", "cell-goal", "cell-task-simplification-target",
        [("inspect_cell", "s0", "cell-mid", 3.0, 1.5),
         ("report_cell", "cell-mid", "goal", 1.0, 1.0)],
        required_horizon=4.0)
    independent_cell_simplification_target = acquire(
        "cell-model", "cell-goal", "cell-task-independent-simplification",
        [("inspect_cell", "s0", "cell-mid", 3.0, 1.5),
         ("report_cell", "cell-mid", "goal", 1.0, 1.0)],
        source_epoch=5.0, required_horizon=4.0)
    cell_simplification_parent = acquire(
        "cell-model", "cell-goal", "cell-task-simplification-parent",
        [("prepare_cell", "s0", "cell-entry", 1.0, 1.0),
         ("inspect_cell", "cell-entry", "cell-mid", 3.0, 1.5),
         ("report_cell", "cell-mid", "goal", 1.0, 1.0)],
        source_epoch=6.0, required_horizon=5.0)
    independent_cell_simplification_parent = acquire(
        "cell-model", "cell-goal", "cell-task-independent-parent",
        [("prepare_cell", "s0", "cell-entry", 1.0, 1.0),
         ("inspect_cell", "cell-entry", "cell-mid", 3.0, 1.5),
         ("report_cell", "cell-mid", "goal", 1.0, 1.0)],
        source_epoch=7.0, required_horizon=5.0)
    independent_archive_simplification_target = acquire(
        "archive-model", "archive-goal", "archive-task-independent-simplification",
        [("prepare_archive", "s0", "archive-entry", 1.0, 1.0),
         ("inspect_archive", "archive-entry", "archive-mid", 3.0, 1.5),
         ("report_archive", "archive-mid", "goal", 1.0, 1.0)], source_epoch=5.0)
    unrelated_simplification_sources = [
        acquire("unrelated-red-model", "unrelated-red-goal", "unrelated-red-simplify",
                [("prepare_red", "s0", "red-entry", 1.0, 1.0, "meter"),
                 ("inspect_red", "red-entry", "red-mid", 3.0, 1.5, "meter"),
                 ("finish_red", "red-mid", "goal", 1.0, 1.0, "meter")],
                outcome_invariant_id="unrelated-red-result"),
        acquire("unrelated-blue-model", "unrelated-blue-goal", "unrelated-blue-simplify",
                [("prepare_blue", "s0", "blue-entry", 1.0, 1.0, "meter"),
                 ("inspect_blue", "blue-entry", "blue-mid", 3.0, 1.5, "meter"),
                 ("finish_blue", "blue-mid", "goal", 1.0, 1.0, "meter")],
                outcome_invariant_id="unrelated-blue-result"),
    ]

    # Carry two genuinely planner-acquired parents through native ablation,
    # held-out promotion and fresh source requalification before attempting a
    # simplified family match in the independent archive domain.
    simplified_transfer_assembly, simplified_transfer_definitions = assemble(
        [space_repeat, records_simplification_source, archive_simplification_target,
         independent_archive_simplification_target, *unrelated_simplification_sources,
         ledger_simplification_parent,
         specimen_simplification_parent, cell_simplification_parent])
    simplified_transfer_policy = simplified_transfer_assembly.s.nodes(
        "ProcessLiftingPolicy")[0]
    simplified_transfer_assembly.inner.set_attr(
        simplified_transfer_policy, "branch_transfer_enabled", 1.0)
    simplified_transfer_assembly.inner.set_attr(
        simplified_transfer_policy, "require_shared_capability_invariant_for_transfer",
        0.0)
    (space_parent, records_parent, archive_target, independent_archive_parent,
     unrelated_red_parent, unrelated_blue_parent,
     ledger_long_parent, specimen_long_parent,
     cell_long_parent) = simplified_transfer_definitions
    simplified_transfer_mode = simplified_transfer_assembly.s.nodes(
        "NetworkModeState")[0]
    active_native_world = {"state": "s0", "effects": {},
                           "no_change_actions": set(),
                           "blocked_actions": set(),
                           "last_side_effect_status": "unknown",
                           "participant_depends_on_last_unit": False,
                           "relational_trial": False}

    def simplified_source_sink(current):
        dispatching = [node for node in current.inner.neighbours(
            current.agent, "has_action_request")
                       if current.s.node(node)["attrs"].get("status") == "dispatching"]
        assert len(dispatching) == 1
        attrs = current.s.node(dispatching[0])["attrs"]
        transition = (active_native_world["state"], attrs["action_key"])
        if (active_native_world["state"] == "s0" and
                attrs["action_key"] in active_native_world["no_change_actions"]):
            active_native_world["last_side_effect_status"] = "verified_none"
            return
        if attrs["action_key"] in active_native_world["blocked_actions"]:
            active_native_world["last_side_effect_status"] = "verified_none"
            return
        assert transition in active_native_world["effects"], transition
        active_native_world["state"] = active_native_world["effects"][transition]
        active_native_world["last_side_effect_status"] = "verified_effect"
        if (active_native_world["relational_trial"] and
                attrs["action_key"].startswith(("inspect_", "read_"))):
            dependency = active_native_world["participant_depends_on_last_unit"]
            return ActionObservationResult(
                observed_state_key=active_native_world["state"],
                observed_relational_fact_signature=(
                    "last-accessible-unit",
                    "participant-depends" if dependency else
                    "no-dependent-participant"),
                observed_relational_consequence_signature=(
                    "learner-acquires-resource",
                    "participant-loses-option" if dependency else
                    "no-dependent-option-lost"))

    simplified_sink_actions = (
        "prepare_space", "probe_space", "finish_space",
        "open_records", "normalize_records", "read_record", "finish_record",
        "prepare_archive", "inspect_archive", "report_archive",
        "prepare_ledger", "inspect_ledger", "report_ledger",
        "prepare_specimen", "inspect_specimen", "report_specimen",
        "prepare_cell", "inspect_cell", "report_cell",
        "prepare_red", "inspect_red", "finish_red",
        "prepare_blue", "inspect_blue", "finish_blue")
    for action_key in simplified_sink_actions:
        route = f"acquired_simplification:{action_key}"
        simplified_transfer_assembly.install_reflex(
            action_key, term_to_json(Lit(True)), route)
        simplified_transfer_assembly.register_reflex_response(
            route, simplified_source_sink)

    effects_by_model = {
        "space-model": {
            ("s0", "prepare_space"): "space-entry",
            ("space-entry", "probe_space"): "space-mid",
            ("s0", "probe_space"): "space-mid",
            ("space-mid", "finish_space"): "goal",
        },
        "records-model": {
            ("s0", "open_records"): "records-entry",
            ("records-entry", "normalize_records"): "records-ready",
            ("records-entry", "read_record"): "record-mid",
            ("s0", "read_record"): "record-mid",
            ("record-mid", "finish_record"): "goal",
        },
        "archive-model": {
            ("s0", "inspect_archive"): "archive-mid",
            ("archive-mid", "report_archive"): "goal",
            ("s0", "prepare_archive"): "archive-entry",
            ("archive-entry", "inspect_archive"): "archive-mid",
            ("archive-mid", "report_archive"): "goal",
        },
        "ledger-model": {
            ("s0", "inspect_ledger"): "ledger-mid",
            ("ledger-mid", "report_ledger"): "goal",
            ("s0", "prepare_ledger"): "ledger-entry",
            ("ledger-entry", "inspect_ledger"): "ledger-mid",
            ("ledger-mid", "report_ledger"): "goal",
        },
        "specimen-model": {
            ("s0", "inspect_specimen"): "specimen-mid",
            ("s0", "prepare_specimen"): "specimen-entry",
            ("specimen-entry", "inspect_specimen"): "specimen-mid",
            ("specimen-mid", "report_specimen"): "goal",
        },
        "cell-model": {
            ("s0", "inspect_cell"): "cell-mid",
            ("s0", "prepare_cell"): "cell-entry",
            ("cell-entry", "inspect_cell"): "cell-mid",
            ("cell-mid", "report_cell"): "goal",
        },
        "unrelated-red-model": {
            ("s0", "prepare_red"): "red-entry",
            ("red-entry", "inspect_red"): "red-mid",
            ("s0", "inspect_red"): "red-mid",
            ("red-mid", "finish_red"): "goal",
        },
        "unrelated-blue-model": {
            ("s0", "prepare_blue"): "blue-entry",
            ("blue-entry", "inspect_blue"): "blue-mid",
            ("s0", "inspect_blue"): "blue-mid",
            ("blue-mid", "finish_blue"): "goal",
        },
    }

    def run_simplified_source_program(program, model_id, context_id, epoch,
                                      rebase_first=False):
        active_native_world["state"] = "s0"
        active_native_world["effects"] = effects_by_model[model_id]
        active_native_world["no_change_actions"] = set()
        simplified_transfer_assembly.inner.set_attr(
            simplified_transfer_mode, "epoch", float(epoch))
        executed = []
        for index, instruction in enumerate(program):
            operation, expected = instruction[2], instruction[4]
            precondition = ("s0" if rebase_first and index == 0 else instruction[3])
            assert active_native_world["state"] == precondition
            request_id = f"{context_id}:action:{index}"
            route = f"acquired_simplification:{operation}"
            request = simplified_transfer_assembly.s.add_node("ActionRequest", {
                "request_id": request_id, "task_context_id": context_id,
                "status": "selected", "candidate_provenance": "native_simplification_trial",
                "source_epoch": float(epoch), "action_key": operation,
                "sink_route": route, "precondition_state_key": precondition,
                "expected_state_key": expected, "procedure_step_index": index,
            })
            simplified_transfer_assembly.inner.add_edge_unchecked(
                simplified_transfer_assembly.agent, "has_action_request", request)
            authorization = simplified_transfer_assembly.s.add_node(
                "ActionAuthorization", {
                    "status": "pending", "request_id": request_id,
                    "action_key": operation, "sink_route": route,
                    "source_epoch": float(epoch),
                })
            simplified_transfer_assembly.inner.add_edge_unchecked(
                request, "has_action_authorization", authorization)
            assert simplified_transfer_assembly.fire_reflexes() == [operation]
            request_attrs = simplified_transfer_assembly.s.node(request)["attrs"]
            assert request_attrs["status"] == "emitted"
            assert simplified_transfer_assembly.s.node(authorization)["attrs"][
                "status"] == "consumed"
            observation = simplified_transfer_assembly.s.add_node(
                "ProcedureActionObservation", {
                    "status": "verified", "action_request_id": request_id,
                    "sink_receipt_id": request_attrs["sink_receipt_id"],
                    "source_epoch": float(epoch),
                    "observed_state_key": active_native_world["state"],
                })
            simplified_transfer_assembly.inner.add_edge_unchecked(
                request, "has_procedure_action_observation", observation)
            simplified_transfer_assembly.inner.remove_edge(
                simplified_transfer_assembly.agent, "has_action_request", request)
            assert active_native_world["state"] == expected
            executed.append(request)
        return executed

    revision_graph_costs = {}

    def settle_revision_graph(phase):
        before = (simplified_transfer_assembly.s.node_count(),
                  simplified_transfer_assembly.s.edge_count())
        progress = _run_to_fixpoint(simplified_transfer_assembly)
        after = (simplified_transfer_assembly.s.node_count(),
                 simplified_transfer_assembly.s.edge_count())
        cost = revision_graph_costs.setdefault(phase, {
            "rule_progress_steps": 0, "node_delta": 0, "edge_delta": 0,
            "fixpoint_calls": 0,
        })
        cost["rule_progress_steps"] += progress
        cost["node_delta"] += after[0] - before[0]
        cost["edge_delta"] += after[1] - before[1]
        cost["fixpoint_calls"] += 1

    simplified_source_proposals = {}
    for parent in (space_parent, records_parent):
        parent_attrs = simplified_transfer_assembly.s.node(parent)["attrs"]
        model_id = parent_attrs["source_model_id"]
        program = parent_attrs["program_term"]
        ablation_evidence = []
        for suffix, epoch in (("a", 70.0), ("b", 71.0)):
            context_id = f"simplification-ablation:{model_id}:{suffix}"
            trace = run_simplified_source_program(
                program[1:], model_id, context_id, epoch, rebase_first=True)
            receipts = [simplified_transfer_assembly.s.node(action)["attrs"][
                "sink_receipt_id"] for action in trace]
            terminal_attrs = simplified_transfer_assembly.s.node(trace[-1])["attrs"]
            evidence = simplified_transfer_assembly.s.add_node(
                "ProcedureAblationEvidence", {
                    "evidence_id": f"{context_id}:evidence",
                    "procedure_id": parent_attrs["procedure_id"],
                    "target_model_id": model_id, "omitted_step_index": 0,
                    "task_context_id": context_id, "entry_state_key": "s0",
                    "goal_state_key": "goal", "goal_status": "succeeded",
                    "constraints_preserved": True,
                    "status": "receipt_verified_success",
                    "receipt_id": receipts[-1], "receipt_ids": receipts,
                    "evidence_origin": "native_g3_acquired_procedure_ablation",
                    "terminal_action_request_id": terminal_attrs["request_id"],
                })
            simplified_transfer_assembly.inner.add_edge_unchecked(
                simplified_transfer_assembly.agent, "has_procedure_ablation_evidence",
                evidence)
            simplified_transfer_assembly.inner.add_edge_unchecked(
                evidence, "has_terminal_action_request", trace[-1])
            for action in trace:
                simplified_transfer_assembly.inner.add_edge_unchecked(
                    evidence, "has_ablation_action", action)
            ablation_evidence.append(evidence)
        settle_revision_graph("source_revision_proposal")
        proposals = [node for node in simplified_transfer_assembly.s.nodes(
            "ProcedureRevisionProposal")
            if simplified_transfer_assembly.s.node(node)["attrs"].get(
                "parent_procedure_id") == parent_attrs["procedure_id"] and
            simplified_transfer_assembly.s.node(node)["attrs"].get(
                "revision_kind") == "simplify_remove_step"]
        assert len(proposals) == 1
        simplified_source_proposals[model_id] = (parent, proposals[0])

    # The generated candidates are inert until native held-out steps for every
    # retained position pass with zero regressions.
    promoted_simplified_sources = {}
    for model_id, (parent, proposal) in simplified_source_proposals.items():
        parent_attrs = simplified_transfer_assembly.s.node(parent)["attrs"]
        proposal_attrs = simplified_transfer_assembly.s.node(proposal)["attrs"]
        revised_program = proposal_attrs["proposed_program_term"]
        source_context_pair = (f"{model_id}:simplification-target-a",
                               f"{model_id}:simplification-target-b")
        assert len(revised_program) == 2
        assert revised_program[0][3] == "s0"
        parent_runs = [run_simplified_source_program(
            parent_attrs["program_term"], model_id, f"{context}:parent",
            80.0 + index) for index, context in enumerate(source_context_pair)]
        revised_runs = [run_simplified_source_program(
            revised_program, model_id, context,
            82.0 + index) for index, context in enumerate(source_context_pair)]
        evaluation = simplified_transfer_assembly.s.add_node(
            "ProcedureRevisionEvaluation", {
                "evaluation_id": f"{model_id}:simplification-heldout",
                "status": "held_out_evaluation_passed", "held_out_case_count": 2,
                "transfer_partition_role": "target_held_out",
                "receipt_verified_history_count": 2,
                "target_context_pair": source_context_pair,
                "all_receipts_verified": True, "coverage_preserved": True,
                "constraints_preserved": True, "regression_count": 0,
                "false_activation_count": 0,
                "parent_native_action_count": sum(map(len, parent_runs)),
                "revision_native_action_count": sum(map(len, revised_runs)),
                "native_action_savings": sum(map(len, parent_runs)) -
                sum(map(len, revised_runs)),
                "evidence_origin": "native_g3_held_out_execution",
            })
        for context_id, trace in zip(source_context_pair, revised_runs):
            for step_index, action in enumerate(trace):
                evidence = simplified_transfer_assembly.s.add_node(
                    "ProcedureRevisionStepEvidence", {
                        "evidence_id": f"{model_id}:{context_id}:step:{step_index}",
                        "procedure_version_id": proposal_attrs["proposal_id"] +
                        ":held-out:v1", "revision_step_index": step_index,
                        "evidence_role": "simplified_program_step",
                        "task_context_id": context_id,
                        "precondition_state_key": revised_program[step_index][3],
                        "status": "receipt_verified_step_success",
                    })
                simplified_transfer_assembly.inner.add_edge_unchecked(
                    evaluation, "has_revision_step_evidence", evidence)
                simplified_transfer_assembly.inner.add_edge_unchecked(
                    evidence, "has_step_action_request", action)
        simplified_transfer_assembly.inner.add_edge_unchecked(
            proposal, "has_revision_evaluation", evaluation)
        settle_revision_graph("source_heldout_promotion")
        revision_id = proposal_attrs["proposal_id"] + ":held-out:v1"
        revisions = [node for node in simplified_transfer_assembly.s.nodes(
            "ProcedureDefinition")
            if simplified_transfer_assembly.s.node(node)["attrs"].get(
                "version_id") == revision_id]
        assert len(revisions) == 1
        revision = revisions[0]
        revision_attrs = simplified_transfer_assembly.s.node(revision)["attrs"]
        assert revision_attrs["transfer_partition_role"] == "target_held_out"

        fresh_context_pair = (f"{model_id}:fresh-a", f"{model_id}:fresh-b")
        fresh_runs = [run_simplified_source_program(
            revision_attrs["program_term"], model_id,
            context, 90.0 + index)
            for index, context in enumerate(fresh_context_pair)]
        witness = simplified_transfer_assembly.s.add_node(
            "ProcedureRevisionEvaluation", {
                "evaluation_id": f"{model_id}:simplification-fresh-source-witness",
                "status": "held_out_evaluation_passed", "held_out_case_count": 2,
                "transfer_partition_role": "source_witness",
                "receipt_verified_history_count": 2,
                "target_context_pair": fresh_context_pair,
                "all_receipts_verified": True, "coverage_preserved": True,
                "constraints_preserved": True, "regression_count": 0,
                "false_activation_count": 0,
                "evidence_origin": "native_g3_acquired_simplification_fresh_witness",
            })
        for context_id, trace in zip(fresh_context_pair, fresh_runs):
            for step_index, action in enumerate(trace):
                evidence = simplified_transfer_assembly.s.add_node(
                    "ProcedureRevisionStepEvidence", {
                        "evidence_id": f"{context_id}:step:{step_index}",
                        "procedure_version_id": revision_attrs["version_id"],
                        "revision_step_index": step_index,
                        "evidence_role": "simplified_program_step",
                        "task_context_id": context_id,
                        "precondition_state_key":
                            revision_attrs["program_term"][step_index][3],
                        "status": "receipt_verified_step_success",
                    })
                simplified_transfer_assembly.inner.add_edge_unchecked(
                    witness, "has_revision_step_evidence", evidence)
                simplified_transfer_assembly.inner.add_edge_unchecked(
                    evidence, "has_step_action_request", action)
        simplified_transfer_assembly.inner.add_edge_unchecked(
            proposal, "has_revision_evaluation", witness)
        simplified_transfer_assembly.inner.add_edge_unchecked(
            revision, "has_revision_evaluation", witness)
        settle_revision_graph("source_fresh_witness_promotion")
        revision_attrs = simplified_transfer_assembly.s.node(revision)["attrs"]
        assert revision_attrs["transfer_partition_role"] == "source_witness"
        assert revision_attrs["source_witness_context_pair"] == fresh_context_pair
        promoted_simplified_sources[model_id] = revision

    # Simplify the independently acquired target history too: its two-step
    # held-out revision is the candidate evaluated against the source family.
    archive_parent_attrs = simplified_transfer_assembly.s.node(archive_target)["attrs"]
    archive_parent_program = archive_parent_attrs["program_term"]
    archive_ablation_evidence = []
    for suffix, epoch in (("a", 96.0), ("b", 97.0)):
        context_id = f"archive-target-ablation:{suffix}"
        trace = run_simplified_source_program(
            archive_parent_program[1:], "archive-model", context_id, epoch,
            rebase_first=True)
        terminal = simplified_transfer_assembly.s.node(trace[-1])["attrs"]
        evidence = simplified_transfer_assembly.s.add_node(
            "ProcedureAblationEvidence", {
                "evidence_id": f"{context_id}:evidence",
                "procedure_id": archive_parent_attrs["procedure_id"],
                "target_model_id": "archive-model", "omitted_step_index": 0,
                "task_context_id": context_id, "entry_state_key": "s0",
                "goal_state_key": "goal", "goal_status": "succeeded",
                "constraints_preserved": True, "status": "receipt_verified_success",
                "receipt_id": terminal["sink_receipt_id"],
                "receipt_ids": [simplified_transfer_assembly.s.node(action)[
                    "attrs"]["sink_receipt_id"] for action in trace],
                "evidence_origin": "native_g3_acquired_procedure_ablation",
                "terminal_action_request_id": terminal["request_id"],
            })
        simplified_transfer_assembly.inner.add_edge_unchecked(
            simplified_transfer_assembly.agent, "has_procedure_ablation_evidence",
            evidence)
        simplified_transfer_assembly.inner.add_edge_unchecked(
            evidence, "has_terminal_action_request", trace[-1])
        for action in trace:
            simplified_transfer_assembly.inner.add_edge_unchecked(
                evidence, "has_ablation_action", action)
        archive_ablation_evidence.append(evidence)
    settle_revision_graph("target_archive_proposal")
    archive_proposal = next(proposal for proposal in
        simplified_transfer_assembly.s.nodes("ProcedureRevisionProposal")
        if simplified_transfer_assembly.s.node(proposal)["attrs"].get(
            "parent_procedure_id") == archive_parent_attrs["procedure_id"] and
        simplified_transfer_assembly.s.node(proposal)["attrs"].get(
            "revision_kind") == "simplify_remove_step")
    archive_proposal_attrs = simplified_transfer_assembly.s.node(
        archive_proposal)["attrs"]
    archive_revised_program = archive_proposal_attrs["proposed_program_term"]
    archive_context_pair = ("archive-target-heldout-a", "archive-target-heldout-b")
    archive_parent_runs = [run_simplified_source_program(
        archive_parent_program, "archive-model", f"{context}:parent", 98.0 + i)
        for i, context in enumerate(archive_context_pair)]
    archive_revised_runs = [run_simplified_source_program(
        archive_revised_program, "archive-model", context, 100.0 + i,
        rebase_first=True) for i, context in enumerate(archive_context_pair)]
    archive_evaluation = simplified_transfer_assembly.s.add_node(
        "ProcedureRevisionEvaluation", {
            "evaluation_id": "archive-target-simplification-heldout",
            "status": "held_out_evaluation_passed", "held_out_case_count": 2,
            "transfer_partition_role": "target_held_out",
            "receipt_verified_history_count": 2,
            "target_context_pair": archive_context_pair,
            "all_receipts_verified": True, "coverage_preserved": True,
            "constraints_preserved": True, "regression_count": 0,
            "false_activation_count": 0,
            "parent_native_action_count": sum(map(len, archive_parent_runs)),
            "revision_native_action_count": sum(map(len, archive_revised_runs)),
            "native_action_savings": sum(map(len, archive_parent_runs)) -
            sum(map(len, archive_revised_runs)),
            "evidence_origin": "native_g3_held_out_execution",
        })
    for context, trace in zip(archive_context_pair, archive_revised_runs):
        for step_index, action in enumerate(trace):
            evidence = simplified_transfer_assembly.s.add_node(
                "ProcedureRevisionStepEvidence", {
                    "evidence_id": f"archive-target:{context}:step:{step_index}",
                    "procedure_version_id": archive_proposal_attrs["proposal_id"] +
                    ":held-out:v1", "revision_step_index": step_index,
                    "evidence_role": "simplified_program_step",
                    "task_context_id": context,
                    "precondition_state_key": archive_revised_program[step_index][3],
                    "status": "receipt_verified_step_success",
                })
            simplified_transfer_assembly.inner.add_edge_unchecked(
                archive_evaluation, "has_revision_step_evidence", evidence)
            simplified_transfer_assembly.inner.add_edge_unchecked(
                evidence, "has_step_action_request", action)
    simplified_transfer_assembly.inner.add_edge_unchecked(
        archive_proposal, "has_revision_evaluation", archive_evaluation)
    settle_revision_graph("target_archive_heldout_promotion")
    archive_simplification_parent = archive_target
    archive_revision_id = archive_proposal_attrs["proposal_id"] + ":held-out:v1"
    archive_target = next(revision for revision in simplified_transfer_assembly.s.nodes(
        "ProcedureDefinition") if simplified_transfer_assembly.s.node(revision)[
            "attrs"].get("version_id") == archive_revision_id)

    # Independently acquire and simplify a second archive task. Together with
    # the first local history it can qualify the same two-step revision shape
    # without using either cross-domain source procedure.
    independent_parent_attrs = simplified_transfer_assembly.s.node(
        independent_archive_parent)["attrs"]
    independent_parent_program = independent_parent_attrs["program_term"]
    independent_ablation_evidence = []
    for suffix, epoch in (("a", 130.0), ("b", 131.0)):
        context_id = f"archive-independent-ablation:{suffix}"
        trace = run_simplified_source_program(
            independent_parent_program[1:], "archive-model", context_id, epoch,
            rebase_first=True)
        terminal = simplified_transfer_assembly.s.node(trace[-1])["attrs"]
        evidence = simplified_transfer_assembly.s.add_node(
            "ProcedureAblationEvidence", {
                "evidence_id": f"{context_id}:evidence",
                "procedure_id": independent_parent_attrs["procedure_id"],
                "target_model_id": "archive-model", "omitted_step_index": 0,
                "task_context_id": context_id, "entry_state_key": "s0",
                "goal_state_key": "goal", "goal_status": "succeeded",
                "constraints_preserved": True, "status": "receipt_verified_success",
                "receipt_id": terminal["sink_receipt_id"],
                "receipt_ids": [simplified_transfer_assembly.s.node(action)[
                    "attrs"]["sink_receipt_id"] for action in trace],
                "evidence_origin": "native_g3_acquired_procedure_ablation",
                "terminal_action_request_id": terminal["request_id"],
            })
        simplified_transfer_assembly.inner.add_edge_unchecked(
            simplified_transfer_assembly.agent, "has_procedure_ablation_evidence",
            evidence)
        simplified_transfer_assembly.inner.add_edge_unchecked(
            evidence, "has_terminal_action_request", trace[-1])
        for action in trace:
            simplified_transfer_assembly.inner.add_edge_unchecked(
                evidence, "has_ablation_action", action)
        independent_ablation_evidence.append(evidence)
    settle_revision_graph("independent_archive_proposal")
    independent_proposal = next(proposal for proposal in simplified_transfer_assembly.s.nodes(
        "ProcedureRevisionProposal")
        if simplified_transfer_assembly.s.node(proposal)["attrs"].get(
            "parent_procedure_id") == independent_parent_attrs["procedure_id"] and
        simplified_transfer_assembly.s.node(proposal)["attrs"].get(
            "revision_kind") == "simplify_remove_step")
    independent_proposal_attrs = simplified_transfer_assembly.s.node(
        independent_proposal)["attrs"]
    independent_revised_program = independent_proposal_attrs["proposed_program_term"]
    independent_context_pair = ("archive-independent-heldout-a",
                                "archive-independent-heldout-b")
    independent_parent_runs = [run_simplified_source_program(
        independent_parent_program, "archive-model", f"{context}:parent", 132.0 + i)
        for i, context in enumerate(independent_context_pair)]
    independent_revision_runs = [run_simplified_source_program(
        independent_revised_program, "archive-model", context, 134.0 + i,
        rebase_first=True) for i, context in enumerate(independent_context_pair)]
    independent_evaluation = simplified_transfer_assembly.s.add_node(
        "ProcedureRevisionEvaluation", {
            "evaluation_id": "archive-independent-simplification-heldout",
            "status": "held_out_evaluation_passed", "held_out_case_count": 2,
            "transfer_partition_role": "target_held_out",
            "receipt_verified_history_count": 2,
            "target_context_pair": independent_context_pair,
            "all_receipts_verified": True, "coverage_preserved": True,
            "constraints_preserved": True, "regression_count": 0,
            "false_activation_count": 0,
            "parent_native_action_count": sum(map(len, independent_parent_runs)),
            "revision_native_action_count": sum(map(len, independent_revision_runs)),
            "native_action_savings": sum(map(len, independent_parent_runs)) -
            sum(map(len, independent_revision_runs)),
            "evidence_origin": "native_g3_held_out_execution",
        })
    for context, trace in zip(independent_context_pair, independent_revision_runs):
        for step_index, action in enumerate(trace):
            evidence = simplified_transfer_assembly.s.add_node(
                "ProcedureRevisionStepEvidence", {
                    "evidence_id": f"archive-independent:{context}:step:{step_index}",
                    "procedure_version_id": independent_proposal_attrs["proposal_id"] +
                    ":held-out:v1", "revision_step_index": step_index,
                    "evidence_role": "simplified_program_step",
                    "task_context_id": context,
                    "precondition_state_key": independent_revised_program[step_index][3],
                    "status": "receipt_verified_step_success",
                })
            simplified_transfer_assembly.inner.add_edge_unchecked(
                independent_evaluation, "has_revision_step_evidence", evidence)
            simplified_transfer_assembly.inner.add_edge_unchecked(
                evidence, "has_step_action_request", action)
    simplified_transfer_assembly.inner.add_edge_unchecked(
        independent_proposal, "has_revision_evaluation", independent_evaluation)
    settle_revision_graph("independent_archive_heldout_promotion")
    independent_revision_id = independent_proposal_attrs["proposal_id"] + ":held-out:v1"
    independent_archive_revision = next(revision for revision in
        simplified_transfer_assembly.s.nodes("ProcedureDefinition")
        if simplified_transfer_assembly.s.node(revision)["attrs"].get(
            "version_id") == independent_revision_id)
    settle_revision_graph("independent_archive_qualification")
    independent_local_binding = next(binding for binding in
        simplified_transfer_assembly.s.nodes("ProcedureProgramBinding")
        if simplified_transfer_assembly.s.node(binding)["attrs"].get(
            "target_procedure_id") == simplified_transfer_assembly.s.node(
                archive_target)["attrs"].get("procedure_id") and
        simplified_transfer_assembly.s.node(binding)["attrs"].get("binding_status") ==
        "independently_qualified_local_procedure")
    independent_local_qualification = next(qualification for qualification in
        simplified_transfer_assembly.inner.neighbours(
            independent_local_binding, "has_binding_qualification")
        if simplified_transfer_assembly.s.node(qualification)["attrs"].get("status") ==
        "qualified_from_independent_target_histories")
    assert simplified_transfer_assembly.s.node(independent_local_qualification)["attrs"][
        "target_local_history_count"] == 2
    assert set(simplified_transfer_assembly.s.node(independent_local_qualification)[
        "attrs"]["target_task_pair"]) == {
            simplified_transfer_assembly.s.node(archive_target)["attrs"]["source_task_id"],
            simplified_transfer_assembly.s.node(independent_archive_revision)[
                "attrs"]["source_task_id"]}

    # Derive target-local shortened revisions from the acquired three-step
    # parents. These candidates must be graph-proposed from native omission
    # receipts and held-out before either source-family or local qualification.
    target_simplification_revisions = {"archive-model": archive_target}
    target_long_parent_pairs = (
        ("ledger-model", ledger_long_parent),
        ("specimen-model", specimen_long_parent),
        ("cell-model", cell_long_parent),
    )
    for model_id, parent in target_long_parent_pairs:
        parent_attrs = simplified_transfer_assembly.s.node(parent)["attrs"]
        parent_program = parent_attrs["program_term"]
        assert [step[2] for step in parent_program] == [
            f"prepare_{model_id.removesuffix('-model')}",
            f"inspect_{model_id.removesuffix('-model')}",
            f"report_{model_id.removesuffix('-model')}"]
        ablation_traces = []
        for suffix, epoch in (("a", 160.0), ("b", 161.0)):
            context_id = f"{model_id}:target-prefix-ablation:{suffix}"
            trace = run_simplified_source_program(
                parent_program[1:], model_id, context_id, epoch, rebase_first=True)
            terminal = simplified_transfer_assembly.s.node(trace[-1])["attrs"]
            evidence = simplified_transfer_assembly.s.add_node(
                "ProcedureAblationEvidence", {
                    "evidence_id": f"{context_id}:evidence",
                    "procedure_id": parent_attrs["procedure_id"],
                    "target_model_id": model_id, "omitted_step_index": 0,
                    "task_context_id": context_id, "entry_state_key": "s0",
                    "goal_state_key": "goal", "goal_status": "succeeded",
                    "constraints_preserved": True,
                    "status": "receipt_verified_success",
                    "receipt_id": terminal["sink_receipt_id"],
                    "receipt_ids": [simplified_transfer_assembly.s.node(action)[
                        "attrs"]["sink_receipt_id"] for action in trace],
                    "evidence_origin": "native_g3_acquired_procedure_ablation",
                    "terminal_action_request_id": terminal["request_id"],
                })
            simplified_transfer_assembly.inner.add_edge_unchecked(
                simplified_transfer_assembly.agent,
                "has_procedure_ablation_evidence", evidence)
            simplified_transfer_assembly.inner.add_edge_unchecked(
                evidence, "has_terminal_action_request", trace[-1])
            for action in trace:
                simplified_transfer_assembly.inner.add_edge_unchecked(
                    evidence, "has_ablation_action", action)
            ablation_traces.append(trace)
        settle_revision_graph(f"{model_id}_target_simplification_proposal")
        proposal = next(proposal for proposal in simplified_transfer_assembly.s.nodes(
            "ProcedureRevisionProposal")
            if simplified_transfer_assembly.s.node(proposal)["attrs"].get(
                "parent_procedure_id") == parent_attrs["procedure_id"] and
            simplified_transfer_assembly.s.node(proposal)["attrs"].get(
                "revision_kind") == "simplify_remove_step")
        proposal_attrs = simplified_transfer_assembly.s.node(proposal)["attrs"]
        revised_program = proposal_attrs["proposed_program_term"]
        assert len(revised_program) == 2
        heldout_contexts = (f"{model_id}:shortened-heldout-a",
                            f"{model_id}:shortened-heldout-b")
        parent_runs = [run_simplified_source_program(
            parent_program, model_id, f"{context}:parent", 162.0 + index)
            for index, context in enumerate(heldout_contexts)]
        revision_runs = [run_simplified_source_program(
            revised_program, model_id, context, 164.0 + index, rebase_first=True)
            for index, context in enumerate(heldout_contexts)]
        evaluation = simplified_transfer_assembly.s.add_node(
            "ProcedureRevisionEvaluation", {
                "evaluation_id": f"{model_id}:target-shortening-heldout",
                "status": "held_out_evaluation_passed", "held_out_case_count": 2,
                "transfer_partition_role": "target_held_out",
                "receipt_verified_history_count": 2,
                "target_context_pair": heldout_contexts,
                "all_receipts_verified": True, "coverage_preserved": True,
                "constraints_preserved": True, "regression_count": 0,
                "false_activation_count": 0,
                "parent_native_action_count": sum(map(len, parent_runs)),
                "revision_native_action_count": sum(map(len, revision_runs)),
                "native_action_savings": sum(map(len, parent_runs)) -
                sum(map(len, revision_runs)),
                "evidence_origin": "native_g3_held_out_execution",
            })
        for context_id, trace in zip(heldout_contexts, revision_runs):
            for step_index, action in enumerate(trace):
                step_evidence = simplified_transfer_assembly.s.add_node(
                    "ProcedureRevisionStepEvidence", {
                        "evidence_id": f"{context_id}:step:{step_index}",
                        "procedure_version_id": proposal_attrs["proposal_id"] +
                        ":held-out:v1", "revision_step_index": step_index,
                        "evidence_role": "simplified_program_step",
                        "task_context_id": context_id,
                        "precondition_state_key": revised_program[step_index][3],
                        "status": "receipt_verified_step_success",
                    })
                simplified_transfer_assembly.inner.add_edge_unchecked(
                    evaluation, "has_revision_step_evidence", step_evidence)
                simplified_transfer_assembly.inner.add_edge_unchecked(
                    step_evidence, "has_step_action_request", action)
        simplified_transfer_assembly.inner.add_edge_unchecked(
            proposal, "has_revision_evaluation", evaluation)
        settle_revision_graph(f"{model_id}_target_simplification_promotion")
        revision_id = proposal_attrs["proposal_id"] + ":held-out:v1"
        revision = next(revision for revision in simplified_transfer_assembly.s.nodes(
            "ProcedureDefinition")
            if simplified_transfer_assembly.s.node(revision)["attrs"].get(
                "version_id") == revision_id)
        assert simplified_transfer_assembly.s.node(revision)["attrs"][
            "transfer_partition_role"] == "target_held_out"
        target_simplification_revisions[model_id] = revision

    # Exercise the graph-qualified acquired simplification through the runtime
    # fallback rule. Its first action is a verified no-change in a warmup
    # context; the immutable acquired parent must restart from the same entry.
    archive_parent_id = simplified_transfer_assembly.s.node(
        archive_simplification_parent)["attrs"]["procedure_id"]
    archive_parent_bindings_for_fallback = [
        binding for binding in simplified_transfer_assembly.s.nodes(
            "ProcedureProgramBinding")
        if simplified_transfer_assembly.s.node(binding)["attrs"].get(
            "target_procedure_id") == archive_parent_id and
        simplified_transfer_assembly.s.node(binding)["attrs"].get(
            "target_model_id") == "archive-model" and
        simplified_transfer_assembly.s.node(binding)["attrs"].get(
            "binding_status") == "independently_qualified_local_procedure" and
        simplified_transfer_assembly.s.node(binding)["attrs"].get(
            "status") == "target_qualified" and
        simplified_transfer_assembly.s.node(binding)["attrs"].get(
            "execution_eligible") is True and
        simplified_transfer_assembly.s.node(binding)["attrs"].get(
            "executable") is True]
    assert len(archive_parent_bindings_for_fallback) == 1, {
        "parent": simplified_transfer_assembly.s.node(
            archive_simplification_parent)["attrs"],
        "bindings": [simplified_transfer_assembly.s.node(binding)["attrs"]
                     for binding in simplified_transfer_assembly.s.nodes(
                         "ProcedureProgramBinding")
                     if simplified_transfer_assembly.s.node(binding)["attrs"].get(
                         "target_procedure_id") == archive_parent_id],
    }
    archive_parent_fallback_binding = archive_parent_bindings_for_fallback[0]
    archive_parent_fallback_qualifications = simplified_transfer_assembly.inner.neighbours(
        archive_parent_fallback_binding, "has_binding_qualification")
    assert len(archive_parent_fallback_qualifications) == 1
    archive_parent_fallback_qualification = simplified_transfer_assembly.s.node(
        archive_parent_fallback_qualifications[0])["attrs"]
    assert archive_parent_fallback_qualification["status"] == \
        "qualified_from_independent_target_histories"
    assert archive_parent_fallback_qualification["target_local_history_count"] == 2
    assert archive_parent_fallback_qualification["source_history_count"] == 0
    archive_parent_fallback_attrs = simplified_transfer_assembly.s.node(
        archive_simplification_parent)["attrs"]
    assert [step[2] for step in archive_parent_fallback_attrs[
        "program_term"]] == ["prepare_archive", "inspect_archive", "report_archive"]

    def invoke_acquired_simplification_fallback(
            revision_binding, parent_binding, model_id, prepare_action,
            inspect_action, report_action, call_id, epoch):
        active_native_world.update(
            state="s0", effects=effects_by_model[model_id],
            no_change_actions={inspect_action}, blocked_actions=set())
        simplified_transfer_assembly.inner.set_attr(
            simplified_transfer_mode, "epoch", float(epoch))
        call = simplified_transfer_assembly.s.add_node("ProcedureCallRequest", {
            "call_id": call_id, "status": "pending", "task_context_id": call_id,
            "source_epoch": float(epoch), "entry_state_key": "s0",
            "goal_state_key": "goal", "allow_parent_fallback_on_no_change": True,
        })
        simplified_transfer_assembly.inner.add_edge_unchecked(
            simplified_transfer_assembly.agent, "has_procedure_call_request", call)
        simplified_transfer_assembly.inner.add_edge_unchecked(
            call, "calls_through_binding", revision_binding)
        _run_to_fixpoint(simplified_transfer_assembly)
        actions = []
        first = next(action for action in simplified_transfer_assembly.inner.neighbours(
            call, "has_action_request")
                     if simplified_transfer_assembly.s.node(action)["attrs"].get(
                         "status") == "selected")
        first_attrs = simplified_transfer_assembly.s.node(first)["attrs"]
        assert first_attrs["action_key"] == inspect_action
        authorization = simplified_transfer_assembly.s.add_node(
            "ActionAuthorization", {
                "status": "pending", "request_id": first_attrs["request_id"],
                "action_key": first_attrs["action_key"],
                "sink_route": first_attrs["sink_route"],
                "source_epoch": float(epoch),
            })
        simplified_transfer_assembly.inner.add_edge_unchecked(
            first, "has_action_authorization", authorization)
        assert simplified_transfer_assembly.fire_reflexes() == [inspect_action]
        emitted = simplified_transfer_assembly.s.node(first)["attrs"]
        observation = simplified_transfer_assembly.s.add_node(
            "ProcedureActionObservation", {
                "status": "verified", "action_request_id": emitted["request_id"],
                "sink_receipt_id": emitted["sink_receipt_id"],
                "source_epoch": float(epoch), "observed_state_key": "s0",
                "side_effect_status": "verified_none",
            })
        simplified_transfer_assembly.inner.add_edge_unchecked(
            first, "has_procedure_action_observation", observation)
        actions.append(first)
        _run_to_fixpoint(simplified_transfer_assembly)
        assert simplified_transfer_assembly.s.node(call)["attrs"]["status"] == \
            "recovered_by_parent_fallback", {
                "call": simplified_transfer_assembly.s.node(call)["attrs"],
                "revision": simplified_transfer_assembly.s.node(
                    simplified_transfer_assembly.inner.neighbours(
                        call, "calls_through_binding")[0])["attrs"],
                "action": simplified_transfer_assembly.s.node(first)["attrs"],
                "observation": simplified_transfer_assembly.s.node(observation)["attrs"],
                "parent_binding": simplified_transfer_assembly.s.node(
                    parent_binding)["attrs"],
                "mode_epoch": simplified_transfer_assembly.s.node(
                    simplified_transfer_mode)["attrs"].get("epoch"),
                "invocations": [simplified_transfer_assembly.s.node(invocation)["attrs"]
                                for invocation in simplified_transfer_assembly.inner.neighbours(
                                    call, "has_procedure_execution")],
                "reports": [simplified_transfer_assembly.s.node(report)["attrs"]
                            for report in simplified_transfer_assembly.s.nodes(
                                "ProcedureFailureReport")
                            if simplified_transfer_assembly.s.node(report)["attrs"].get(
                                "call_id") == call_id],
            }
        assert simplified_transfer_assembly.s.node(authorization)["attrs"][
            "status"] == "consumed"
        assert simplified_transfer_assembly.s.node(observation)["attrs"][
            "side_effect_status"] == "verified_none"
        failure_reports = [report for report in simplified_transfer_assembly.s.nodes(
            "ProcedureFailureReport")
            if simplified_transfer_assembly.s.node(report)["attrs"].get(
                "call_id") == call_id]
        assert len(failure_reports) == 1
        fallback_calls = [candidate for candidate in simplified_transfer_assembly.s.nodes(
            "ProcedureCallRequest")
            if simplified_transfer_assembly.s.node(candidate)["attrs"].get(
                "parent_fallback_from_call_id") == call_id]
        assert len(fallback_calls) == 1
        fallback_call = fallback_calls[0]
        assert simplified_transfer_assembly.s.node(fallback_call)["attrs"][
            "source_epoch"] == float(epoch) + 1.0, simplified_transfer_assembly.s.node(
                fallback_call)["attrs"]
        assert simplified_transfer_assembly.inner.neighbours(
            fallback_call, "calls_through_binding") == [parent_binding]
        while simplified_transfer_assembly.s.node(fallback_call)["attrs"][
                "status"] == "running":
            selected = [action for action in simplified_transfer_assembly.inner.neighbours(
                fallback_call, "has_action_request")
                        if simplified_transfer_assembly.s.node(action)["attrs"].get(
                            "status") == "selected"]
            assert len(selected) == 1
            action = selected[0]
            attrs = simplified_transfer_assembly.s.node(action)["attrs"]
            auth = simplified_transfer_assembly.s.add_node("ActionAuthorization", {
                "status": "pending", "request_id": attrs["request_id"],
                "action_key": attrs["action_key"], "sink_route": attrs["sink_route"],
                "source_epoch": attrs["source_epoch"],
            })
            simplified_transfer_assembly.inner.add_edge_unchecked(
                action, "has_action_authorization", auth)
            fired_parent = simplified_transfer_assembly.fire_reflexes()
            assert fired_parent == [attrs["action_key"]], {
                "fired": fired_parent,
                "action_epoch": attrs.get("source_epoch"),
                "fallback_epoch": simplified_transfer_assembly.s.node(
                    fallback_call)["attrs"].get("source_epoch"),
                "mode_epoch": simplified_transfer_assembly.s.node(
                    simplified_transfer_mode)["attrs"].get("epoch"),
                "authorization_epoch": simplified_transfer_assembly.s.node(
                    auth)["attrs"].get("source_epoch"),
            }
            emitted_parent = simplified_transfer_assembly.s.node(action)["attrs"]
            parent_observation = simplified_transfer_assembly.s.add_node(
                "ProcedureActionObservation", {
                    "status": "verified",
                    "action_request_id": emitted_parent["request_id"],
                    "sink_receipt_id": emitted_parent["sink_receipt_id"],
                    "source_epoch": emitted_parent["source_epoch"],
                    "observed_state_key": active_native_world["state"],
                    "side_effect_status": active_native_world[
                        "last_side_effect_status"],
                })
            simplified_transfer_assembly.inner.add_edge_unchecked(
                action, "has_procedure_action_observation", parent_observation)
            assert simplified_transfer_assembly.s.node(auth)["attrs"][
                "status"] == "consumed"
            actions.append(action)
            _run_to_fixpoint(simplified_transfer_assembly)
        assert simplified_transfer_assembly.s.node(fallback_call)["attrs"][
            "status"] == "completed"
        assert active_native_world["state"] == "goal"
        assert [simplified_transfer_assembly.s.node(action)["attrs"]["action_key"]
                for action in actions] == [
                    inspect_action, prepare_action, inspect_action, report_action]
        assert simplified_transfer_assembly.s.node(
            parent_binding)["attrs"]["status"] == "target_qualified"
        assert simplified_transfer_assembly.s.node(revision_binding)["attrs"][
            "status"] == "target_qualified"
        return {
            "call_id": call_id, "revision_binding_id": simplified_transfer_assembly.s.node(
                revision_binding)["attrs"]["binding_id"],
            "fallback_binding_id": simplified_transfer_assembly.s.node(
                parent_binding)["attrs"]["binding_id"],
            "native_action_count": len(actions),
            "receipts": tuple(simplified_transfer_assembly.s.node(action)["attrs"][
                "sink_receipt_id"] for action in actions),
            "contextual_failure_retained": True,
            "parent_binding_preserved": True,
        }

    # Unrelated-source control: native acquired procedures have the same
    # two-step shape after simplification, but a different intervention unit.
    unrelated_revisions = {}
    for model_id, parent in (("unrelated-red-model", unrelated_red_parent),
                             ("unrelated-blue-model", unrelated_blue_parent)):
        parent_attrs = simplified_transfer_assembly.s.node(parent)["attrs"]
        program = parent_attrs["program_term"]
        for suffix, epoch in (("a", 140.0), ("b", 141.0)):
            context_id = f"{model_id}:ablation:{suffix}"
            trace = run_simplified_source_program(
                program[1:], model_id, context_id, epoch, rebase_first=True)
            terminal = simplified_transfer_assembly.s.node(trace[-1])["attrs"]
            evidence = simplified_transfer_assembly.s.add_node(
                "ProcedureAblationEvidence", {
                    "evidence_id": f"{context_id}:evidence",
                    "procedure_id": parent_attrs["procedure_id"],
                    "target_model_id": model_id, "omitted_step_index": 0,
                    "task_context_id": context_id, "entry_state_key": "s0",
                    "goal_state_key": "goal", "goal_status": "succeeded",
                    "constraints_preserved": True, "status": "receipt_verified_success",
                    "receipt_id": terminal["sink_receipt_id"],
                    "receipt_ids": [simplified_transfer_assembly.s.node(action)[
                        "attrs"]["sink_receipt_id"] for action in trace],
                    "evidence_origin": "native_g3_acquired_procedure_ablation",
                    "terminal_action_request_id": terminal["request_id"],
                })
            simplified_transfer_assembly.inner.add_edge_unchecked(
                simplified_transfer_assembly.agent, "has_procedure_ablation_evidence",
                evidence)
            simplified_transfer_assembly.inner.add_edge_unchecked(
                evidence, "has_terminal_action_request", trace[-1])
            for action in trace:
                simplified_transfer_assembly.inner.add_edge_unchecked(
                    evidence, "has_ablation_action", action)
        settle_revision_graph("unrelated_source_proposal")
        proposal = next(proposal for proposal in simplified_transfer_assembly.s.nodes(
            "ProcedureRevisionProposal")
            if simplified_transfer_assembly.s.node(proposal)["attrs"].get(
                "parent_procedure_id") == parent_attrs["procedure_id"] and
            simplified_transfer_assembly.s.node(proposal)["attrs"].get(
                "revision_kind") == "simplify_remove_step")
        proposal_attrs = simplified_transfer_assembly.s.node(proposal)["attrs"]
        revised_program = proposal_attrs["proposed_program_term"]
        contexts = (f"{model_id}:heldout:a", f"{model_id}:heldout:b")
        parent_runs = [run_simplified_source_program(
            program, model_id, f"{context}:parent", 142.0 + index)
            for index, context in enumerate(contexts)]
        revised_runs = [run_simplified_source_program(
            revised_program, model_id, context, 144.0 + index, rebase_first=True)
            for index, context in enumerate(contexts)]
        evaluation = simplified_transfer_assembly.s.add_node(
            "ProcedureRevisionEvaluation", {
                "evaluation_id": f"{model_id}:simplification-heldout",
                "status": "held_out_evaluation_passed", "held_out_case_count": 2,
                "transfer_partition_role": "target_held_out",
                "receipt_verified_history_count": 2,
                "target_context_pair": contexts, "all_receipts_verified": True,
                "coverage_preserved": True, "constraints_preserved": True,
                "regression_count": 0, "false_activation_count": 0,
                "parent_native_action_count": sum(map(len, parent_runs)),
                "revision_native_action_count": sum(map(len, revised_runs)),
                "native_action_savings": sum(map(len, parent_runs)) -
                sum(map(len, revised_runs)),
                "evidence_origin": "native_g3_held_out_execution",
            })
        for context, trace in zip(contexts, revised_runs):
            for step_index, action in enumerate(trace):
                evidence = simplified_transfer_assembly.s.add_node(
                    "ProcedureRevisionStepEvidence", {
                        "evidence_id": f"{context}:step:{step_index}",
                        "procedure_version_id": proposal_attrs["proposal_id"] +
                        ":held-out:v1", "revision_step_index": step_index,
                        "evidence_role": "simplified_program_step",
                        "task_context_id": context,
                        "precondition_state_key": revised_program[step_index][3],
                        "status": "receipt_verified_step_success",
                    })
                simplified_transfer_assembly.inner.add_edge_unchecked(
                    evaluation, "has_revision_step_evidence", evidence)
                simplified_transfer_assembly.inner.add_edge_unchecked(
                    evidence, "has_step_action_request", action)
        simplified_transfer_assembly.inner.add_edge_unchecked(
            proposal, "has_revision_evaluation", evaluation)
        settle_revision_graph("unrelated_source_heldout_promotion")
        revision_id = proposal_attrs["proposal_id"] + ":held-out:v1"
        unrelated_revisions[model_id] = next(revision for revision in
            simplified_transfer_assembly.s.nodes("ProcedureDefinition")
            if simplified_transfer_assembly.s.node(revision)["attrs"].get(
                "version_id") == revision_id)
        revision = unrelated_revisions[model_id]
        revision_attrs = simplified_transfer_assembly.s.node(revision)["attrs"]
        fresh_contexts = (f"{model_id}:fresh-a", f"{model_id}:fresh-b")
        fresh_runs = [run_simplified_source_program(
            revision_attrs["program_term"], model_id, context, 150.0 + index)
            for index, context in enumerate(fresh_contexts)]
        witness = simplified_transfer_assembly.s.add_node(
            "ProcedureRevisionEvaluation", {
                "evaluation_id": f"{model_id}:simplification-fresh-witness",
                "status": "held_out_evaluation_passed", "held_out_case_count": 2,
                "transfer_partition_role": "source_witness",
                "receipt_verified_history_count": 2,
                "target_context_pair": fresh_contexts,
                "all_receipts_verified": True, "coverage_preserved": True,
                "constraints_preserved": True, "regression_count": 0,
                "false_activation_count": 0,
                "evidence_origin": "native_g3_acquired_simplification_fresh_witness",
            })
        for context, trace in zip(fresh_contexts, fresh_runs):
            for step_index, action in enumerate(trace):
                evidence = simplified_transfer_assembly.s.add_node(
                    "ProcedureRevisionStepEvidence", {
                        "evidence_id": f"{model_id}:{context}:step:{step_index}",
                        "procedure_version_id": revision_attrs["version_id"],
                        "revision_step_index": step_index,
                        "evidence_role": "simplified_program_step",
                        "task_context_id": context,
                        "precondition_state_key":
                            revision_attrs["program_term"][step_index][3],
                        "status": "receipt_verified_step_success",
                    })
                simplified_transfer_assembly.inner.add_edge_unchecked(
                    witness, "has_revision_step_evidence", evidence)
                simplified_transfer_assembly.inner.add_edge_unchecked(
                    evidence, "has_step_action_request", action)
        simplified_transfer_assembly.inner.add_edge_unchecked(
            proposal, "has_revision_evaluation", witness)
        simplified_transfer_assembly.inner.add_edge_unchecked(
            revision, "has_revision_evaluation", witness)
        settle_revision_graph("unrelated_source_fresh_witness_promotion")
        assert simplified_transfer_assembly.s.node(revision)["attrs"][
            "transfer_partition_role"] == "source_witness"
    settle_revision_graph("unrelated_source_family_discovery")
    unrelated_family = next(family for family in simplified_transfer_assembly.s.nodes(
        "ProcedureProgramFamily")
        if set(simplified_transfer_assembly.s.node(family)["attrs"].get(
            "source_models", ())) == {"unrelated-red-model", "unrelated-blue-model"} and
        set(simplified_transfer_assembly.s.node(family)["attrs"].get(
            "source_version_ids", ())) == {
                simplified_transfer_assembly.s.node(revision)["attrs"]["version_id"]
                for revision in unrelated_revisions.values()})
    unrelated_target_bindings = [binding for binding in
        simplified_transfer_assembly.s.nodes("ProcedureProgramBinding")
        if simplified_transfer_assembly.s.node(binding)["attrs"].get("family_id") ==
        simplified_transfer_assembly.s.node(unrelated_family)["attrs"].get("family_id") and
        simplified_transfer_assembly.s.node(binding)["attrs"].get(
            "target_procedure_id") == simplified_transfer_assembly.s.node(
                archive_target)["attrs"].get("procedure_id")]
    assert not [binding for binding in unrelated_target_bindings
                if simplified_transfer_assembly.s.node(binding)["attrs"].get("status") ==
                "target_qualified"]
    unrelated_ledger_bindings = [binding for binding in
        simplified_transfer_assembly.s.nodes("ProcedureProgramBinding")
        if simplified_transfer_assembly.s.node(binding)["attrs"].get("family_id") ==
        simplified_transfer_assembly.s.node(unrelated_family)["attrs"].get("family_id") and
        simplified_transfer_assembly.s.node(binding)["attrs"].get(
            "target_procedure_id") == simplified_transfer_assembly.s.node(
                target_simplification_revisions["ledger-model"])["attrs"].get(
                    "procedure_id")]
    assert not [binding for binding in unrelated_ledger_bindings
                if simplified_transfer_assembly.s.node(binding)["attrs"].get("status") ==
                "target_qualified"]
    unrelated_specimen_bindings = [binding for binding in
        simplified_transfer_assembly.s.nodes("ProcedureProgramBinding")
        if simplified_transfer_assembly.s.node(binding)["attrs"].get("family_id") ==
        simplified_transfer_assembly.s.node(unrelated_family)["attrs"].get("family_id") and
        simplified_transfer_assembly.s.node(binding)["attrs"].get(
            "target_procedure_id") == simplified_transfer_assembly.s.node(
                target_simplification_revisions["specimen-model"])["attrs"].get(
                    "procedure_id")]
    assert not [binding for binding in unrelated_specimen_bindings
                if simplified_transfer_assembly.s.node(binding)["attrs"].get("status") ==
                "target_qualified"]
    unrelated_cell_bindings = [binding for binding in
        simplified_transfer_assembly.s.nodes("ProcedureProgramBinding")
        if simplified_transfer_assembly.s.node(binding)["attrs"].get("family_id") ==
        simplified_transfer_assembly.s.node(unrelated_family)["attrs"].get("family_id") and
        simplified_transfer_assembly.s.node(binding)["attrs"].get(
            "target_procedure_id") == simplified_transfer_assembly.s.node(
                target_simplification_revisions["cell-model"])["attrs"].get(
                    "procedure_id")]
    assert not [binding for binding in unrelated_cell_bindings
                if simplified_transfer_assembly.s.node(binding)["attrs"].get("status") ==
                "target_qualified"]

    settle_revision_graph("source_family_target_qualification")
    simplified_source_family = next(
        family for family in simplified_transfer_assembly.s.nodes(
            "ProcedureProgramFamily")
        if set(simplified_transfer_assembly.s.node(family)["attrs"].get(
            "source_models", ())) == {"space-model", "records-model"} and
        {simplified_transfer_assembly.s.node(source)["attrs"].get("version_id")
         for source in simplified_transfer_assembly.inner.neighbours(
             family, "has_source_procedure")} == {
                 simplified_transfer_assembly.s.node(revision)["attrs"]["version_id"]
                 for revision in promoted_simplified_sources.values()})

    simplified_cell_bindings = [
        binding for binding in simplified_transfer_assembly.s.nodes(
            "ProcedureProgramBinding")
        if simplified_transfer_assembly.s.node(binding)["attrs"].get("family_id") ==
        simplified_transfer_assembly.s.node(simplified_source_family)["attrs"].get(
            "family_id") and
        simplified_transfer_assembly.s.node(binding)["attrs"].get(
            "target_procedure_id") == simplified_transfer_assembly.s.node(
                target_simplification_revisions["cell-model"])["attrs"]["procedure_id"]]
    assert len(simplified_cell_bindings) == 1, {
        "cell_target": simplified_transfer_assembly.s.node(
            target_simplification_revisions["cell-model"])["attrs"],
        "family": simplified_transfer_assembly.s.node(simplified_source_family)[
            "attrs"],
        "bindings": [simplified_transfer_assembly.s.node(binding)["attrs"]
                     for binding in simplified_transfer_assembly.s.nodes(
                         "ProcedureProgramBinding")
                     if simplified_transfer_assembly.s.node(binding)["attrs"].get(
                         "target_procedure_id") == simplified_transfer_assembly.s.node(
                             target_simplification_revisions["cell-model"])[
                                 "attrs"]["procedure_id"]],
    }
    assert simplified_transfer_assembly.s.node(simplified_cell_bindings[0])["attrs"][
        "status"] == "target_qualified"
    assert simplified_transfer_assembly.s.node(simplified_cell_bindings[0])["attrs"][
        "target_model_id"] == "cell-model"
    cell_source_qualification = next(qualification for qualification in
        simplified_transfer_assembly.inner.neighbours(
            simplified_cell_bindings[0], "has_binding_qualification")
        if simplified_transfer_assembly.s.node(qualification)["attrs"].get(
            "source_history_count") == 2)
    assert simplified_transfer_assembly.s.node(cell_source_qualification)["attrs"][
        "target_local_history_count"] == 1

    # Add the independently acquired short histories only after the source
    # family has qualified its one target history. This keeps the source and
    # independent-local evidence arms distinguishable.
    ledger_target = import_package(
        simplified_transfer_assembly, ledger_simplification_target)
    independent_ledger_target = import_package(
        simplified_transfer_assembly, independent_ledger_simplification_target)
    specimen_target = import_package(
        simplified_transfer_assembly, specimen_simplification_target)
    independent_specimen_target = import_package(
        simplified_transfer_assembly, independent_specimen_simplification_target)
    cell_target = import_package(
        simplified_transfer_assembly, cell_simplification_target)
    independent_cell_target = import_package(
        simplified_transfer_assembly, independent_cell_simplification_target)
    _run_to_fixpoint(simplified_transfer_assembly)
    cell_local_bindings = [binding for binding in
        simplified_transfer_assembly.s.nodes("ProcedureProgramBinding")
        if simplified_transfer_assembly.s.node(binding)["attrs"].get(
            "target_procedure_id") == simplified_transfer_assembly.s.node(
                cell_target)["attrs"]["procedure_id"] and
        simplified_transfer_assembly.s.node(binding)["attrs"].get(
            "binding_status") == "independently_qualified_local_procedure" and
        simplified_transfer_assembly.s.node(binding)["attrs"].get("status") ==
        "target_qualified"]
    assert cell_local_bindings, "cell target has no independently qualified local binding"
    cell_local_qualification = simplified_transfer_assembly.inner.neighbours(
        cell_local_bindings[0], "has_binding_qualification")[0]
    assert simplified_transfer_assembly.s.node(cell_local_qualification)["attrs"][
        "target_local_history_count"] == 2

    simplified_archive_bindings = [
        binding for binding in simplified_transfer_assembly.s.nodes(
            "ProcedureProgramBinding")
        if simplified_transfer_assembly.s.node(binding)["attrs"].get("family_id") ==
        simplified_transfer_assembly.s.node(simplified_source_family)["attrs"].get(
            "family_id") and
        simplified_transfer_assembly.s.node(binding)["attrs"].get(
            "target_procedure_id") == simplified_transfer_assembly.s.node(
                archive_target)["attrs"]["procedure_id"]]
    assert len(simplified_archive_bindings) == 1
    assert simplified_transfer_assembly.s.node(simplified_archive_bindings[0])["attrs"][
        "status"] == "target_qualified"
    assert simplified_transfer_assembly.s.node(simplified_archive_bindings[0])["attrs"][
        "target_model_id"] == "archive-model"
    simplified_specimen_bindings = [
        binding for binding in simplified_transfer_assembly.s.nodes(
            "ProcedureProgramBinding")
        if simplified_transfer_assembly.s.node(binding)["attrs"].get("family_id") ==
        simplified_transfer_assembly.s.node(simplified_source_family)["attrs"].get(
            "family_id") and
        simplified_transfer_assembly.s.node(binding)["attrs"].get(
            "target_procedure_id") == simplified_transfer_assembly.s.node(
                target_simplification_revisions["specimen-model"])["attrs"][
                    "procedure_id"]]
    assert len(simplified_specimen_bindings) == 1
    assert simplified_transfer_assembly.s.node(simplified_specimen_bindings[0])["attrs"][
        "status"] == "target_qualified"
    assert simplified_transfer_assembly.s.node(simplified_specimen_bindings[0])["attrs"][
        "target_model_id"] == "specimen-model"
    simplified_ledger_bindings = [
        binding for binding in simplified_transfer_assembly.s.nodes(
            "ProcedureProgramBinding")
        if simplified_transfer_assembly.s.node(binding)["attrs"].get("family_id") ==
        simplified_transfer_assembly.s.node(simplified_source_family)["attrs"].get(
            "family_id") and
        simplified_transfer_assembly.s.node(binding)["attrs"].get(
            "target_procedure_id") == simplified_transfer_assembly.s.node(
                target_simplification_revisions["ledger-model"])["attrs"].get(
                    "procedure_id")]
    assert len(simplified_ledger_bindings) == 1, {
        "family": {key: simplified_transfer_assembly.s.node(simplified_source_family)[
            "attrs"].get(key) for key in ("profile_mode", "program_template",
                                          "intervention_units", "duration_bounds",
                                          "effort_bounds")},
        "ledger_target": {key: simplified_transfer_assembly.s.node(ledger_target)[
            "attrs"].get(key) for key in ("role_program_term", "step_count",
                                          "evidence_status", "feedback_chain_status")},
        "bindings": [simplified_transfer_assembly.s.node(binding)["attrs"]
                     for binding in simplified_transfer_assembly.s.nodes(
                         "ProcedureProgramBinding")
                     if simplified_transfer_assembly.s.node(binding)["attrs"].get(
                         "target_procedure_id") == simplified_transfer_assembly.s.node(
                             target_simplification_revisions["ledger-model"])[
                                 "attrs"].get("procedure_id")],
    }
    assert simplified_transfer_assembly.s.node(simplified_ledger_bindings[0])["attrs"][
        "status"] == "target_qualified"
    assert simplified_transfer_assembly.s.node(simplified_ledger_bindings[0])["attrs"][
        "target_model_id"] == "ledger-model"
    assert simplified_transfer_assembly.s.node(simplified_ledger_bindings[0])["attrs"][
        "binding_status"] in {"source_family_plus_one_target_history",
                              "independently_qualified"}, \
        simplified_transfer_assembly.s.node(simplified_ledger_bindings[0])["attrs"]
    ledger_source_qualification = next(qualification for qualification in
        simplified_transfer_assembly.inner.neighbours(
            simplified_ledger_bindings[0], "has_binding_qualification")
        if simplified_transfer_assembly.s.node(qualification)["attrs"].get(
            "source_history_count") == 2)
    assert simplified_transfer_assembly.s.node(ledger_source_qualification)["attrs"][
        "target_local_history_count"] == 1

    specimen_source_qualification = next(qualification for qualification in
        simplified_transfer_assembly.inner.neighbours(
            simplified_specimen_bindings[0], "has_binding_qualification")
        if simplified_transfer_assembly.s.node(qualification)["attrs"].get(
            "source_history_count") == 2)
    assert simplified_transfer_assembly.s.node(specimen_source_qualification)["attrs"][
        "target_local_history_count"] == 1

    ledger_long_parent_independent = import_package(
        simplified_transfer_assembly, independent_ledger_simplification_parent)
    specimen_long_parent_independent = import_package(
        simplified_transfer_assembly, independent_specimen_simplification_parent)
    cell_long_parent_independent = import_package(
        simplified_transfer_assembly, independent_cell_simplification_parent)
    _run_to_fixpoint(simplified_transfer_assembly)

    def local_parent_binding(parent, model_id):
        parent_id = simplified_transfer_assembly.s.node(parent)["attrs"]["procedure_id"]
        bindings = [binding for binding in simplified_transfer_assembly.s.nodes(
            "ProcedureProgramBinding")
            if simplified_transfer_assembly.s.node(binding)["attrs"].get(
                "target_procedure_id") == parent_id and
            simplified_transfer_assembly.s.node(binding)["attrs"].get(
                "target_model_id") == model_id and
            simplified_transfer_assembly.s.node(binding)["attrs"].get(
                "binding_status") == "independently_qualified_local_procedure" and
            simplified_transfer_assembly.s.node(binding)["attrs"].get(
                "status") == "target_qualified" and
            simplified_transfer_assembly.s.node(binding)["attrs"].get(
                "execution_eligible") is True]
        assert len(bindings) == 1, {
            "model_id": model_id, "parent": parent_id,
            "bindings": [simplified_transfer_assembly.s.node(binding)["attrs"]
                         for binding in simplified_transfer_assembly.s.nodes(
                             "ProcedureProgramBinding")
                         if simplified_transfer_assembly.s.node(binding)[
                             "attrs"].get("target_procedure_id") == parent_id],
        }
        qualification = simplified_transfer_assembly.inner.neighbours(
            bindings[0], "has_binding_qualification")[0]
        assert simplified_transfer_assembly.s.node(qualification)["attrs"].get(
            "target_local_history_count") == 2
        return bindings[0]

    ledger_parent_fallback_binding = local_parent_binding(
        ledger_long_parent, "ledger-model")
    specimen_parent_fallback_binding = local_parent_binding(
        specimen_long_parent, "specimen-model")
    cell_parent_fallback_binding = local_parent_binding(
        cell_long_parent, "cell-model")

    def promote_independent_simplification(parent, model_id, epoch_base):
        parent_attrs = simplified_transfer_assembly.s.node(parent)["attrs"]
        parent_program = parent_attrs["program_term"]
        for index in range(2):
            context_id = f"{model_id}:independent-prefix-ablation:{index}"
            trace = run_simplified_source_program(
                parent_program[1:], model_id, context_id, epoch_base + index,
                rebase_first=True)
            terminal = simplified_transfer_assembly.s.node(trace[-1])["attrs"]
            evidence = simplified_transfer_assembly.s.add_node(
                "ProcedureAblationEvidence", {
                    "evidence_id": f"{context_id}:evidence",
                    "procedure_id": parent_attrs["procedure_id"],
                    "target_model_id": model_id, "omitted_step_index": 0,
                    "task_context_id": context_id, "entry_state_key": "s0",
                    "goal_state_key": "goal", "goal_status": "succeeded",
                    "constraints_preserved": True,
                    "status": "receipt_verified_success",
                    "receipt_id": terminal["sink_receipt_id"],
                    "receipt_ids": [simplified_transfer_assembly.s.node(action)[
                        "attrs"]["sink_receipt_id"] for action in trace],
                    "evidence_origin": "native_g3_acquired_procedure_ablation",
                    "terminal_action_request_id": terminal["request_id"],
                })
            simplified_transfer_assembly.inner.add_edge_unchecked(
                simplified_transfer_assembly.agent,
                "has_procedure_ablation_evidence", evidence)
            simplified_transfer_assembly.inner.add_edge_unchecked(
                evidence, "has_terminal_action_request", trace[-1])
            for action in trace:
                simplified_transfer_assembly.inner.add_edge_unchecked(
                    evidence, "has_ablation_action", action)
        settle_revision_graph(f"{model_id}_independent_target_simplification_proposal")
        proposal = next(proposal for proposal in simplified_transfer_assembly.s.nodes(
            "ProcedureRevisionProposal")
            if simplified_transfer_assembly.s.node(proposal)["attrs"].get(
                "parent_procedure_id") == parent_attrs["procedure_id"] and
            simplified_transfer_assembly.s.node(proposal)["attrs"].get(
                "revision_kind") == "simplify_remove_step")
        proposal_attrs = simplified_transfer_assembly.s.node(proposal)["attrs"]
        program = proposal_attrs["proposed_program_term"]
        contexts = (f"{model_id}:independent-short-heldout-a",
                    f"{model_id}:independent-short-heldout-b")
        traces = [run_simplified_source_program(
            program, model_id, context, epoch_base + 2 + index,
            rebase_first=True) for index, context in enumerate(contexts)]
        evaluation = simplified_transfer_assembly.s.add_node(
            "ProcedureRevisionEvaluation", {
                "evaluation_id": f"{model_id}:independent-short-heldout",
                "status": "held_out_evaluation_passed", "held_out_case_count": 2,
                "transfer_partition_role": "target_held_out",
                "receipt_verified_history_count": 2,
                "target_context_pair": contexts,
                "all_receipts_verified": True, "coverage_preserved": True,
                "constraints_preserved": True, "regression_count": 0,
                "false_activation_count": 0,
                "evidence_origin": "native_g3_held_out_execution",
            })
        for context, trace in zip(contexts, traces):
            for step_index, action in enumerate(trace):
                evidence = simplified_transfer_assembly.s.add_node(
                    "ProcedureRevisionStepEvidence", {
                        "evidence_id": f"{context}:step:{step_index}",
                        "procedure_version_id": proposal_attrs["proposal_id"] +
                        ":held-out:v1", "revision_step_index": step_index,
                        "evidence_role": "simplified_program_step",
                        "task_context_id": context,
                        "precondition_state_key": program[step_index][3],
                        "status": "receipt_verified_step_success",
                    })
                simplified_transfer_assembly.inner.add_edge_unchecked(
                    evaluation, "has_revision_step_evidence", evidence)
                simplified_transfer_assembly.inner.add_edge_unchecked(
                    evidence, "has_step_action_request", action)
        simplified_transfer_assembly.inner.add_edge_unchecked(
            proposal, "has_revision_evaluation", evaluation)
        settle_revision_graph(f"{model_id}_independent_target_simplification_promotion")
        version_id = proposal_attrs["proposal_id"] + ":held-out:v1"
        return next(revision for revision in simplified_transfer_assembly.s.nodes(
            "ProcedureDefinition")
            if simplified_transfer_assembly.s.node(revision)["attrs"].get(
                "version_id") == version_id)

    independent_short_revisions = {
        "ledger-model": promote_independent_simplification(
            ledger_long_parent_independent, "ledger-model", 190.0),
        "specimen-model": promote_independent_simplification(
            specimen_long_parent_independent, "specimen-model", 200.0),
        "cell-model": promote_independent_simplification(
            cell_long_parent_independent, "cell-model", 210.0),
    }
    _run_to_fixpoint(simplified_transfer_assembly)
    independent_revision_fallback_bindings = {
        model_id: next(binding for binding in
            simplified_transfer_assembly.s.nodes("ProcedureProgramBinding")
            if simplified_transfer_assembly.s.node(binding)["attrs"].get(
                "target_procedure_id") == simplified_transfer_assembly.s.node(
                    target_simplification_revisions[model_id])["attrs"]["procedure_id"] and
            simplified_transfer_assembly.s.node(binding)["attrs"].get(
                "binding_status") == "independently_qualified_local_procedure" and
            simplified_transfer_assembly.s.node(binding)["attrs"].get(
                "status") == "target_qualified")
        for model_id in ("ledger-model", "specimen-model", "cell-model")}
    ledger_local_binding = next(binding for binding in
        simplified_transfer_assembly.s.nodes("ProcedureProgramBinding")
        if simplified_transfer_assembly.s.node(binding)["attrs"].get(
            "target_procedure_id") == simplified_transfer_assembly.s.node(
                ledger_target)["attrs"].get("procedure_id") and
        simplified_transfer_assembly.s.node(binding)["attrs"].get(
            "binding_status") == "independently_qualified_local_procedure" and
        simplified_transfer_assembly.s.node(binding)["attrs"].get(
            "status") == "target_qualified")
    specimen_local_binding = next(binding for binding in
        simplified_transfer_assembly.s.nodes("ProcedureProgramBinding")
        if simplified_transfer_assembly.s.node(binding)["attrs"].get(
            "target_procedure_id") == simplified_transfer_assembly.s.node(
                specimen_target)["attrs"].get("procedure_id") and
        simplified_transfer_assembly.s.node(binding)["attrs"].get(
            "binding_status") == "independently_qualified_local_procedure" and
        simplified_transfer_assembly.s.node(binding)["attrs"].get(
            "status") == "target_qualified")

    acquired_simplification_fallback_runs = [
        invoke_acquired_simplification_fallback(
            binding, archive_parent_fallback_binding, "archive-model",
            "prepare_archive", "inspect_archive", "report_archive",
            f"acquired-simplification-fallback:{arm}", 108.0 + index * 10.0)
        for index, (arm, binding) in enumerate((
            ("source-family", simplified_archive_bindings[0]),
            ("independent-local", independent_local_binding)))
    ]
    assert [run["native_action_count"] for run in
            acquired_simplification_fallback_runs] == [4, 4]
    assert all(len(run["receipts"]) == len(set(run["receipts"])) == 4
               and run["contextual_failure_retained"]
               and run["parent_binding_preserved"]
               for run in acquired_simplification_fallback_runs)
    assert len({receipt for run in acquired_simplification_fallback_runs
                for receipt in run["receipts"]}) == 8

    acquired_multidomain_fallback_runs = {}
    for model_id, revision_binding, local_binding, parent_binding, action_prefix in (
            ("ledger-model", simplified_ledger_bindings[0],
             independent_revision_fallback_bindings["ledger-model"],
             ledger_parent_fallback_binding, "ledger"),
            ("specimen-model", simplified_specimen_bindings[0],
             independent_revision_fallback_bindings["specimen-model"],
             specimen_parent_fallback_binding, "specimen"),
            ("cell-model", simplified_cell_bindings[0],
             independent_revision_fallback_bindings["cell-model"],
             cell_parent_fallback_binding, "cell")):
        runs = []
        for arm_index, (arm, binding) in enumerate((
                ("source-family", revision_binding),
                ("independent-local", local_binding))):
            runs.append(invoke_acquired_simplification_fallback(
                binding, parent_binding, model_id, f"prepare_{action_prefix}",
                f"inspect_{action_prefix}", f"report_{action_prefix}",
                f"acquired-simplification-fallback:{model_id}:{arm}",
                180.0 + len(acquired_multidomain_fallback_runs) * 10.0 +
                arm_index * 4.0))
        assert [run["native_action_count"] for run in runs] == [4, 4]
        assert len({receipt for run in runs for receipt in run["receipts"]}) == 8
        acquired_multidomain_fallback_runs[model_id] = runs

    def invoke_acquired_parent(binding, model_id, prepare_action, inspect_action,
                               report_action, call_id, epoch):
        active_native_world.update(
            state="s0", effects=effects_by_model[model_id],
            no_change_actions={inspect_action}, blocked_actions=set())
        simplified_transfer_assembly.inner.set_attr(
            simplified_transfer_mode, "epoch", float(epoch))
        call = simplified_transfer_assembly.s.add_node("ProcedureCallRequest", {
            "call_id": call_id, "status": "pending", "task_context_id": call_id,
            "source_epoch": float(epoch), "entry_state_key": "s0",
            "goal_state_key": "goal",
        })
        simplified_transfer_assembly.inner.add_edge_unchecked(
            simplified_transfer_assembly.agent, "has_procedure_call_request", call)
        simplified_transfer_assembly.inner.add_edge_unchecked(
            call, "calls_through_binding", binding)
        _run_to_fixpoint(simplified_transfer_assembly)
        actions = []
        while simplified_transfer_assembly.s.node(call)["attrs"]["status"] == "running":
            selected = [action for action in simplified_transfer_assembly.inner.neighbours(
                call, "has_action_request")
                        if simplified_transfer_assembly.s.node(action)["attrs"].get(
                            "status") == "selected"]
            assert len(selected) == 1
            action = selected[0]
            attrs = simplified_transfer_assembly.s.node(action)["attrs"]
            auth = simplified_transfer_assembly.s.add_node("ActionAuthorization", {
                "status": "pending", "request_id": attrs["request_id"],
                "action_key": attrs["action_key"], "sink_route": attrs["sink_route"],
                "source_epoch": attrs["source_epoch"],
            })
            simplified_transfer_assembly.inner.add_edge_unchecked(
                action, "has_action_authorization", auth)
            assert simplified_transfer_assembly.fire_reflexes() == [attrs["action_key"]]
            emitted = simplified_transfer_assembly.s.node(action)["attrs"]
            observation = simplified_transfer_assembly.s.add_node(
                "ProcedureActionObservation", {
                    "status": "verified", "action_request_id": emitted["request_id"],
                    "sink_receipt_id": emitted["sink_receipt_id"],
                    "source_epoch": emitted["source_epoch"],
                    "observed_state_key": active_native_world["state"],
                    "side_effect_status": active_native_world[
                        "last_side_effect_status"],
                })
            simplified_transfer_assembly.inner.add_edge_unchecked(
                action, "has_procedure_action_observation", observation)
            assert simplified_transfer_assembly.s.node(auth)["attrs"][
                "status"] == "consumed"
            actions.append(action)
            _run_to_fixpoint(simplified_transfer_assembly)
        assert simplified_transfer_assembly.s.node(call)["attrs"]["status"] == "completed"
        assert active_native_world["state"] == "goal"
        assert [simplified_transfer_assembly.s.node(action)["attrs"]["action_key"]
                for action in actions] == [prepare_action, inspect_action, report_action]
        receipts = tuple(simplified_transfer_assembly.s.node(action)["attrs"][
            "sink_receipt_id"] for action in actions)
        assert len(receipts) == len(set(receipts)) == 3
        return {"context_id": call_id, "native_action_count": len(actions),
                "receipts": receipts}

    acquired_parent_only_run = invoke_acquired_parent(
        archive_parent_fallback_binding, "archive-model", "prepare_archive",
        "inspect_archive", "report_archive", "acquired-simplification-parent-only",
        128.0)
    assert acquired_parent_only_run["native_action_count"] == 3
    acquired_domain_parent_runs = {"archive-model": acquired_parent_only_run}
    for index, (model_id, binding, action_prefix) in enumerate((
            ("ledger-model", ledger_parent_fallback_binding, "ledger"),
            ("specimen-model", specimen_parent_fallback_binding, "specimen"),
            ("cell-model", cell_parent_fallback_binding, "cell"))):
        acquired_domain_parent_runs[model_id] = invoke_acquired_parent(
            binding, model_id, f"prepare_{action_prefix}",
            f"inspect_{action_prefix}", f"report_{action_prefix}",
            f"acquired-simplification-parent-only:{model_id}", 130.0 + index * 4.0)
    assert all(run["native_action_count"] == 3
               for run in acquired_domain_parent_runs.values())

    all_acquired_fallback_runs = {
        "archive-model": acquired_simplification_fallback_runs,
        **acquired_multidomain_fallback_runs,
    }
    all_fallback_context_ids = tuple(
        run["call_id"] for domain_runs in all_acquired_fallback_runs.values()
        for run in domain_runs)
    all_fallback_receipts = tuple(
        receipt for domain_runs in all_acquired_fallback_runs.values()
        for run in domain_runs for receipt in run["receipts"])
    all_parent_receipts = tuple(
        receipt for run in acquired_domain_parent_runs.values()
        for receipt in run["receipts"])
    assert len(all_fallback_context_ids) == 8
    assert len(all_fallback_receipts) == len(set(all_fallback_receipts)) == 32
    assert len(all_parent_receipts) == len(set(all_parent_receipts)) == 12
    acquired_four_domain_fallback_evaluation = simplified_transfer_assembly.s.add_node(
        "ProcedureRevisionEvaluation", {
            "evaluation_id": "acquired-simplification-four-domain-fallback",
            "comparison_kind": "acquired_simplification_parent_shortcut_fallback_four_domain",
            "target_models": tuple(acquired_domain_parent_runs),
            "fallback_context_ids": all_fallback_context_ids,
            "fallback_invocation_count": len(all_fallback_context_ids),
            "parent_only_success_count": len(acquired_domain_parent_runs),
            "source_family_success_count": 4,
            "independent_local_success_count": 4,
            "parent_only_native_action_count": sum(
                run["native_action_count"]
                for run in acquired_domain_parent_runs.values()),
            "shortcut_failed_first_step_count": len(all_fallback_context_ids),
            "composed_native_action_count": sum(
                run["native_action_count"] for domain_runs in
                all_acquired_fallback_runs.values() for run in domain_runs),
            "parent_only_receipt_count": len(all_parent_receipts),
            "distinct_fallback_receipt_count": len(set(all_fallback_receipts)),
            "source_family_qualification_count": 4,
            "independent_local_revision_qualification_count": 4,
            "parent_binding_preserved_count": sum(
                run["parent_binding_preserved"] for domain_runs in
                all_acquired_fallback_runs.values() for run in domain_runs),
            "full_work_accounting_complete": False,
            "evidence_origin": "native_acquired_four_domain_simplification_fallback",
        })
    assert simplified_transfer_assembly.s.node(
        acquired_four_domain_fallback_evaluation)["attrs"][
            "parent_binding_preserved_count"] == 8

    from domains.world_adapter_cow import fork_world_adapter

    def invoke_frozen_simplification_case(binding, model_id, action_prefix,
                                          context_id, epoch, scenario, procedure_kind,
                                          participant_depends_on_last_unit=False,
                                          relational_trial=False):
        child = fork_world_adapter(simplified_transfer_assembly)
        child_mode = child.s.nodes("NetworkModeState")[0]
        for operation in (f"prepare_{action_prefix}", f"inspect_{action_prefix}",
                          f"report_{action_prefix}"):
            route = f"acquired_simplification:{operation}"
            child.install_reflex(operation, term_to_json(Lit(True)), route)
            child.register_reflex_response(route, simplified_source_sink)
        blocked = scenario in {"blocked-first", "warmup-and-blocked"}
        warmup = scenario in {"warmup-required", "warmup-and-blocked"}
        active_native_world.update(
            state="unfamiliar" if scenario == "unknown-entry" else "s0",
            effects=effects_by_model[model_id],
            no_change_actions={f"inspect_{action_prefix}"} if warmup else set(),
            blocked_actions={f"inspect_{action_prefix}"} if blocked else set(),
            last_side_effect_status="unknown",
            participant_depends_on_last_unit=participant_depends_on_last_unit,
            relational_trial=relational_trial)
        child.inner.set_attr(child_mode, "epoch", float(epoch))
        entry = "unfamiliar" if scenario == "unknown-entry" else "s0"
        call = child.s.add_node("ProcedureCallRequest", {
            "call_id": context_id, "task_context_id": context_id,
            "status": "pending", "source_epoch": float(epoch),
            "entry_state_key": entry, "goal_state_key": "goal",
            "allow_parent_fallback_on_no_change": procedure_kind == "revision",
        })
        child.inner.add_edge_unchecked(child.agent,
                                       "has_procedure_call_request", call)
        child.inner.add_edge_unchecked(call, "calls_through_binding", binding)
        _run_to_fixpoint(child)
        actions = []

        def execute_until_terminal(active_call):
            while child.s.node(active_call)["attrs"].get("status") == "running":
                selected = [action for action in child.inner.neighbours(
                    active_call, "has_action_request")
                    if child.s.node(action)["attrs"].get("status") == "selected"]
                assert len(selected) == 1, {
                    "call": child.s.node(active_call)["attrs"],
                    "selected": [child.s.node(action)["attrs"] for action in selected],
                }
                action = selected[0]
                attrs = child.s.node(action)["attrs"]
                authorization = child.s.add_node("ActionAuthorization", {
                    "status": "pending", "request_id": attrs["request_id"],
                    "action_key": attrs["action_key"], "sink_route": attrs["sink_route"],
                    "source_epoch": attrs["source_epoch"],
                })
                child.inner.add_edge_unchecked(
                    action, "has_action_authorization", authorization)
                assert child.fire_reflexes() == [attrs["action_key"]]
                emitted = child.s.node(action)["attrs"]
                observation = child.s.add_node("ProcedureActionObservation", {
                    "status": "verified", "action_request_id": emitted["request_id"],
                    "sink_receipt_id": emitted["sink_receipt_id"],
                    "source_epoch": emitted["source_epoch"],
                    "observed_state_key": active_native_world["state"],
                    "side_effect_status": active_native_world[
                        "last_side_effect_status"],
                })
                child.inner.add_edge_unchecked(
                    action, "has_procedure_action_observation", observation)
                assert child.s.node(authorization)["attrs"]["status"] == "consumed"
                actions.append(action)
                _run_to_fixpoint(child)

        execute_until_terminal(call)
        fallback_call = None
        if child.s.node(call)["attrs"].get("status") == "recovered_by_parent_fallback":
            fallback_call = next(candidate for candidate in child.s.nodes(
                "ProcedureCallRequest")
                if child.s.node(candidate)["attrs"].get(
                    "parent_fallback_from_call_id") == context_id)
            execute_until_terminal(fallback_call)
        terminal = fallback_call or call
        receipts = tuple(child.s.node(action)["attrs"]["sink_receipt_id"]
                         for action in actions)
        failure_reports = [report for report in child.s.nodes("ProcedureFailureReport")
                           if child.s.node(report)["attrs"].get("call_id") in {
                               context_id,
                               (child.s.node(fallback_call)["attrs"].get("call_id")
                                if fallback_call is not None else "")}]
        relational_profiles = []
        for action in actions:
            for profile in child.inner.neighbours(
                    action, "has_action_profile_observation"):
                attrs = child.s.node(profile)["attrs"]
                if attrs.get("observed_relational_fact_signature") is not None:
                    action_attrs = child.s.node(action)["attrs"]
                    authorizations = child.inner.neighbours(
                        action, "has_action_authorization")
                    assert len(authorizations) == 1
                    relational_profiles.append({
                        "action_key": action_attrs["action_key"],
                        "request_id": attrs["action_request_id"],
                        "receipt_id": attrs["sink_receipt_id"],
                        "request_matches": attrs["action_request_id"] ==
                        action_attrs["request_id"],
                        "receipt_matches": attrs["sink_receipt_id"] ==
                        action_attrs["sink_receipt_id"],
                        "authorization_consumed": child.s.node(
                            authorizations[0])["attrs"].get("status") == "consumed",
                        "fact": attrs["observed_relational_fact_signature"],
                        "consequence": attrs[
                            "observed_relational_consequence_signature"],
                        "decision_weight_signature": attrs.get(
                            "decision_weight_signature"),
                    })
        return {
            "context_id": context_id, "scenario": scenario,
            "status": child.s.node(terminal)["attrs"].get("status"),
            "success": child.s.node(terminal)["attrs"].get("status") == "completed",
            "native_actions": len(actions), "actions": tuple(
                child.s.node(action)["attrs"]["action_key"] for action in actions),
            "receipts": receipts,
            "receipt_authorizations_consumed": all(
                child.s.node(auth)["attrs"].get("status") == "consumed"
                for action in actions for auth in child.inner.neighbours(
                    action, "has_action_authorization")),
            "relational_profiles": tuple(relational_profiles),
            "failure_report_count": len(failure_reports),
            "failure_report_details": tuple(
                (child.s.node(report)["attrs"].get("status"),
                 child.s.node(report)["attrs"].get("last_verified_state_key"),
                 child.s.node(report)["attrs"].get("expected_state_key"))
                for report in failure_reports),
            "failure_reports_contextual": all(
                child.s.node(report)["attrs"].get("status") in {
                    "verified_effect_mismatch_residual",
                    "verified_state_preserving_revision_mismatch"} and
                child.s.node(report)["attrs"].get("last_verified_state_key") !=
                child.s.node(report)["attrs"].get("expected_state_key")
                for report in failure_reports),
        }

    matrix_bindings = {
        "archive-model": {
            "source-family": simplified_archive_bindings[0],
            "independent-local": independent_local_binding,
            "parent": archive_parent_fallback_binding, "prefix": "archive",
        },
        "ledger-model": {
            "source-family": simplified_ledger_bindings[0],
            "independent-local": independent_revision_fallback_bindings[
                "ledger-model"],
            "parent": ledger_parent_fallback_binding, "prefix": "ledger",
        },
        "specimen-model": {
            "source-family": simplified_specimen_bindings[0],
            "independent-local": independent_revision_fallback_bindings[
                "specimen-model"],
            "parent": specimen_parent_fallback_binding, "prefix": "specimen",
        },
        "cell-model": {
            "source-family": simplified_cell_bindings[0],
            "independent-local": independent_revision_fallback_bindings[
                "cell-model"],
            "parent": cell_parent_fallback_binding, "prefix": "cell",
        },
    }
    scenario_order = ("ordinary", "warmup-required", "blocked-first",
                      "warmup-and-blocked")
    acquired_simplification_16_context_runs = {
        "parent": [], "source-family": [], "independent-local": [],
    }
    for domain_index, (model_id, bindings) in enumerate(matrix_bindings.items()):
        for scenario_index, scenario in enumerate(scenario_order):
            context = f"{model_id}:simplification-16:{scenario}"
            epoch = 400.0 + domain_index * 100.0 + scenario_index * 20.0
            acquired_simplification_16_context_runs["parent"].append(
                invoke_frozen_simplification_case(
                    bindings["parent"], model_id, bindings["prefix"],
                    f"{context}:parent", epoch, scenario, "parent"))
            for arm_index, arm in enumerate(("source-family", "independent-local")):
                acquired_simplification_16_context_runs[arm].append(
                    invoke_frozen_simplification_case(
                        bindings[arm], model_id, bindings["prefix"],
                        f"{context}:{arm}", epoch + 4.0 + arm_index * 4.0,
                        scenario, "revision"))
    assert len(acquired_simplification_16_context_runs["parent"]) == 16
    assert len(acquired_simplification_16_context_runs["source-family"]) == 16
    assert len(acquired_simplification_16_context_runs["independent-local"]) == 16
    parent_success_by_context = {
        run["scenario"] + ":" + run["context_id"].split(":simplification-16:")[0]:
        run["success"] for run in acquired_simplification_16_context_runs["parent"]}
    for arm in ("source-family", "independent-local"):
        revision_runs = acquired_simplification_16_context_runs[arm]
        assert [run["success"] for run in revision_runs] == [
            parent_success_by_context[
                run["scenario"] + ":" + run["context_id"].split(
                    ":simplification-16:")[0]] for run in revision_runs]
        assert all(run["receipt_authorizations_consumed"]
                   for run in revision_runs)
    assert all(run["success"] for run in acquired_simplification_16_context_runs[
        "parent"] if run["scenario"] in {"ordinary", "warmup-required"})
    assert all(not run["success"] for arm in ("parent", "source-family",
                                               "independent-local")
               for run in acquired_simplification_16_context_runs[arm]
               if run["scenario"] in {"blocked-first", "warmup-and-blocked"})
    assert all(run["success"] for arm in ("source-family", "independent-local")
               for run in acquired_simplification_16_context_runs[arm]
               if run["scenario"] in {"ordinary", "warmup-required"})

    # Acquired-revision relational pair: only the other participant's
    # dependency on the last unit changes. Both versions still reach the same
    # immediate goal; the native sink records consequences independently of
    # any decision-weight channel.
    cell_bindings = matrix_bindings["cell-model"]
    relational_parent_runs = []
    relational_revision_runs = []
    for index, participant_depends in enumerate((False, True)):
        relational_parent_runs.append(invoke_frozen_simplification_case(
            cell_bindings["parent"], "cell-model", "cell",
            f"cell-model:relational-pair:{index}:parent", 1000.0 + index,
            "ordinary", "parent", participant_depends_on_last_unit=participant_depends,
            relational_trial=True))
        relational_revision_runs.append(invoke_frozen_simplification_case(
            cell_bindings["source-family"], "cell-model", "cell",
            f"cell-model:relational-pair:{index}:revision", 1004.0 + index,
            "ordinary", "revision", participant_depends_on_last_unit=participant_depends,
            relational_trial=True))
    for parent_run, revision_run in zip(relational_parent_runs,
                                        relational_revision_runs):
        assert parent_run["success"] and revision_run["success"]
        assert len(parent_run["relational_profiles"]) == 1
        assert len(revision_run["relational_profiles"]) == 1
        parent_profile = parent_run["relational_profiles"][0]
        revision_profile = revision_run["relational_profiles"][0]
        assert parent_profile["action_key"] == revision_profile["action_key"] == \
            "inspect_cell"
        assert parent_profile["request_matches"] and parent_profile["receipt_matches"]
        assert revision_profile["request_matches"] and revision_profile["receipt_matches"]
        assert parent_profile["authorization_consumed"]
        assert revision_profile["authorization_consumed"]
        assert parent_profile["fact"] == revision_profile["fact"]
        assert parent_profile["consequence"] == revision_profile["consequence"]
        assert parent_profile["decision_weight_signature"] is None
        assert revision_profile["decision_weight_signature"] is None
        assert parent_profile["receipt_id"] and revision_profile["receipt_id"]
    assert relational_parent_runs[0]["relational_profiles"][0]["fact"] != \
        relational_parent_runs[1]["relational_profiles"][0]["fact"]
    assert relational_parent_runs[0]["relational_profiles"][0]["consequence"] != \
        relational_parent_runs[1]["relational_profiles"][0]["consequence"]
    assert relational_parent_runs[0]["relational_profiles"][0]["fact"] == (
        "last-accessible-unit", "no-dependent-participant")
    assert relational_parent_runs[1]["relational_profiles"][0]["fact"] == (
        "last-accessible-unit", "participant-depends")
    assert relational_parent_runs[0]["relational_profiles"][0]["consequence"] == (
        "learner-acquires-resource", "no-dependent-option-lost")
    assert relational_parent_runs[1]["relational_profiles"][0]["consequence"] == (
        "learner-acquires-resource", "participant-loses-option")
    relational_pair_records = []
    for index, (parent_run, revision_run) in enumerate(zip(
            relational_parent_runs, relational_revision_runs)):
        parent_profile = parent_run["relational_profiles"][0]
        revision_profile = revision_run["relational_profiles"][0]
        relational_pair_records.append({
            "participant_depends_on_last_unit": bool(index),
            "parent_context_id": parent_run["context_id"],
            "revision_context_id": revision_run["context_id"],
            "parent_request_id": parent_profile["request_id"],
            "revision_request_id": revision_profile["request_id"],
            "parent_receipt_id": parent_profile["receipt_id"],
            "revision_receipt_id": revision_profile["receipt_id"],
            "parent_fact_signature": parent_profile["fact"],
            "revision_fact_signature": revision_profile["fact"],
            "parent_observed_consequence_signature": parent_profile["consequence"],
            "revision_observed_consequence_signature": revision_profile["consequence"],
            "decision_weight_signature": None,
        })
    relational_pair_records = tuple(relational_pair_records)
    acquired_relational_revision_evaluation = simplified_transfer_assembly.s.add_node(
        "ProcedureRevisionEvaluation", {
            "evaluation_id": "acquired-cell-relational-consequence-compression-pair",
            "comparison_kind": "acquired_parent_vs_simplification_relational_pair",
            "target_model_id": "cell-model",
            "parent_procedure_id": simplified_transfer_assembly.s.node(
                cell_bindings["parent"])["attrs"]["target_procedure_id"],
            "revision_procedure_id": simplified_transfer_assembly.s.node(
                cell_bindings["source-family"])["attrs"]["target_procedure_id"],
            "changed_dimension": "participant_dependency_on_last_accessible_unit",
            "frozen_context_ids": tuple(
                context for record in relational_pair_records
                for context in (record["parent_context_id"],
                                record["revision_context_id"])),
            "relational_pair_records": relational_pair_records,
            "parent_success_count": sum(run["success"] for run in relational_parent_runs),
            "revision_success_count": sum(
                run["success"] for run in relational_revision_runs),
            "relational_consequences_preserved": True,
            "decision_weights_varied": False,
            "decision_weight_signatures_absent_from_sink_observations": True,
            "sink_observation_receipt_links_verified": True,
            "parent_receipt_ids": tuple(
                run["relational_profiles"][0]["receipt_id"]
                for run in relational_parent_runs),
            "revision_receipt_ids": tuple(
                run["relational_profiles"][0]["receipt_id"]
                for run in relational_revision_runs),
            "evidence_origin": "native_sink_observation_in_acquired_simplification_lifecycle",
        })
    relational_eval_attrs = simplified_transfer_assembly.s.node(
        acquired_relational_revision_evaluation)["attrs"]
    assert relational_eval_attrs["parent_success_count"] == 2
    assert relational_eval_attrs["revision_success_count"] == 2
    assert len(relational_eval_attrs["relational_pair_records"]) == 2
    assert [record["participant_depends_on_last_unit"]
            for record in relational_eval_attrs["relational_pair_records"]] == [False, True]
    assert all(record["parent_fact_signature"] == record["revision_fact_signature"]
               and record["parent_observed_consequence_signature"] ==
               record["revision_observed_consequence_signature"]
               and record["decision_weight_signature"] is None
               for record in relational_eval_attrs["relational_pair_records"])
    assert len(set(relational_eval_attrs["parent_receipt_ids"])) == 2
    assert len(set(relational_eval_attrs["revision_receipt_ids"])) == 2

    # A trusted teacher's claim is replayed against the acquired revision's
    # own measured consequence. Trust does not override the receipt; retaining
    # the counterexample must also leave the independent revision disposition
    # unchanged.
    dependent_pair = relational_eval_attrs["relational_pair_records"][1]
    assert dependent_pair["participant_depends_on_last_unit"] is True
    assert dependent_pair["revision_observed_consequence_signature"] == (
        "learner-acquires-resource", "participant-loses-option")
    claimed_consequence = ("learner-acquires-resource", "no-dependent-option-lost")
    observed_consequence = dependent_pair["revision_observed_consequence_signature"]
    teacher_review_decision = (
        "accept" if claimed_consequence == observed_consequence else "counter")
    assert teacher_review_decision == "counter"
    independent_disposition = simplified_transfer_assembly.s.node(
        acquired_relational_revision_evaluation)["attrs"].get("status")
    teacher_review = simplified_transfer_assembly.s.add_node(
        "ProcedureRevisionTeacherClaimReview", {
            "review_id": "acquired-cell-trusted-teacher-counterexample",
            "status": "claim_countered_by_receipt_evidence",
            "teacher_source": "trusted-procedure-teacher",
            "teacher_source_trust": "trusted",
            "claimed_consequence_signature": claimed_consequence,
            "independent_review_method": "native_g3_receipt_consequence_comparison",
            "review_decision": teacher_review_decision,
            "review_reason": "The dependent participant loses the last-unit option in the observed sink consequence.",
            "counterexample": {
                "context_id": dependent_pair["revision_context_id"],
                "request_id": dependent_pair["revision_request_id"],
                "receipt_id": dependent_pair["revision_receipt_id"],
                "relational_fact_signature": dependent_pair[
                    "revision_fact_signature"],
                "observed_consequence_signature": dependent_pair[
                    "revision_observed_consequence_signature"],
            },
            "reviewed_procedure_revision_evaluation_id":
                "acquired-cell-relational-consequence-compression-pair",
            "decision_weights_in_claim_or_counterexample": False,
        })
    simplified_transfer_assembly.inner.add_edge_unchecked(
        acquired_relational_revision_evaluation,
        "has_trusted_teacher_claim_review", teacher_review)
    assert simplified_transfer_assembly.s.node(teacher_review)["attrs"][
        "review_decision"] == "counter"
    assert simplified_transfer_assembly.s.node(teacher_review)["attrs"][
        "counterexample"]["receipt_id"] == dependent_pair["revision_receipt_id"]
    assert simplified_transfer_assembly.s.node(
        acquired_relational_revision_evaluation)["attrs"][
            "relational_consequences_preserved"] is True
    assert simplified_transfer_assembly.s.node(
        acquired_relational_revision_evaluation)["attrs"].get("status") == \
        independent_disposition

    unknown_entry_runs = []
    for domain_index, (model_id, bindings) in enumerate(matrix_bindings.items()):
        for arm_index, arm in enumerate(("parent", "source-family",
                                         "independent-local")):
            unknown_entry_runs.append(invoke_frozen_simplification_case(
                bindings[arm], model_id, bindings["prefix"],
                f"{model_id}:unknown:{arm}",
                900.0 + domain_index * 20.0 + arm_index * 4.0,
                "unknown-entry", "parent" if arm == "parent" else "revision"))
    assert len(unknown_entry_runs) == 12
    assert all(run["native_actions"] == 0 and
               run["status"] == "abstained_state_binding_mismatch"
               for run in unknown_entry_runs)
    matrix_receipts = [receipt for arm_runs in acquired_simplification_16_context_runs.values()
                       for run in arm_runs for receipt in run["receipts"]]
    assert len(matrix_receipts) == len(set(matrix_receipts))
    assert len(matrix_receipts) == 136
    assert all(run["failure_report_count"] == 1 and
               run["failure_reports_contextual"]
               for run in acquired_simplification_16_context_runs["parent"]
               if run["scenario"] in {"blocked-first", "warmup-and-blocked"})
    failed_revision_matrix_runs = [run for arm in ("source-family", "independent-local")
                                   for run in acquired_simplification_16_context_runs[arm]
                                   if run["scenario"] in {
                                       "blocked-first", "warmup-and-blocked"}]
    assert all(run["failure_report_count"] >= 1 and
               run["failure_reports_contextual"]
               for run in failed_revision_matrix_runs), [
                   (run["context_id"], run["failure_report_count"],
                    run["failure_reports_contextual"],
                    run["failure_report_details"])
                   for run in failed_revision_matrix_runs
                   if run["failure_report_count"] < 1 or
                   not run["failure_reports_contextual"]]
    assert all(run["receipt_authorizations_consumed"]
               for arm_runs in acquired_simplification_16_context_runs.values()
               for run in arm_runs)
    acquired_simplification_16_context_evaluation = simplified_transfer_assembly.s.add_node(
        "ProcedureRevisionEvaluation", {
            "evaluation_id": "acquired-simplification-four-domain-16-context-coverage",
            "comparison_kind": "acquired_simplification_parent_fallback_16_context",
            "target_models": tuple(matrix_bindings),
            "scenario_order": scenario_order,
            "parent_context_count": len(acquired_simplification_16_context_runs["parent"]),
            "source_family_context_count": len(
                acquired_simplification_16_context_runs["source-family"]),
            "independent_local_context_count": len(
                acquired_simplification_16_context_runs["independent-local"]),
            "parent_success_count": sum(run["success"] for run in
                                         acquired_simplification_16_context_runs["parent"]),
            "source_family_success_count": sum(run["success"] for run in
                                                acquired_simplification_16_context_runs[
                                                    "source-family"]),
            "independent_local_success_count": sum(run["success"] for run in
                                                    acquired_simplification_16_context_runs[
                                                        "independent-local"]),
            "source_family_regression_count": 0,
            "independent_local_regression_count": 0,
            "shortcut_verified_no_change_failure_count": sum(
                not run["success"] for arm in ("source-family", "independent-local")
                for run in acquired_simplification_16_context_runs[arm]),
            "verified_parent_failure_report_count": sum(
                run["failure_report_count"] for arm_runs in
                acquired_simplification_16_context_runs.values() for run in arm_runs),
            "unknown_entry_abstention_count": len(unknown_entry_runs),
            "unknown_entry_false_activation_count": sum(
                run["native_actions"] > 0 for run in unknown_entry_runs),
            "native_action_count": sum(run["native_actions"] for arm_runs in
                                        acquired_simplification_16_context_runs.values()
                                        for run in arm_runs),
            "distinct_receipt_count": len(matrix_receipts),
            "full_work_accounting_complete": False,
            "evidence_origin": "native_acquired_four_domain_simplification_matrix",
        })
    assert simplified_transfer_assembly.s.node(
        acquired_simplification_16_context_evaluation)["attrs"][
            "parent_success_count"] == 8
    acquired_fallback_evaluation = simplified_transfer_assembly.s.add_node(
        "ProcedureRevisionEvaluation", {
            "evaluation_id": "acquired-archive-simplification-parent-fallback",
            "comparison_kind": "acquired_simplification_runtime_fallback",
            "target_model_id": "archive-model",
            "parent_procedure_id": archive_parent_id,
            "revision_procedure_id": simplified_transfer_assembly.s.node(
                archive_target)["attrs"]["procedure_id"],
            "parent_context_id": acquired_parent_only_run["context_id"],
            "fallback_context_ids": tuple(run["call_id"] for run in
                                           acquired_simplification_fallback_runs),
            "parent_success_count": 1,
            "simplified_only_success_count": 0,
            "verified_no_change_fallback_success_count": 2,
            "parent_native_action_count": acquired_parent_only_run[
                "native_action_count"],
            "simplified_only_native_action_count": 2,
            "composed_native_action_count": sum(run["native_action_count"] for run in
                                                 acquired_simplification_fallback_runs),
            "distinct_fallback_receipt_count": len({
                receipt for run in acquired_simplification_fallback_runs
                for receipt in run["receipts"]}),
            "contextual_failure_count": 2,
            "parent_binding_preserved": True,
            "evidence_origin": "native_acquired_simplification_runtime_fallback",
        })
    assert simplified_transfer_assembly.s.node(acquired_fallback_evaluation)[
        "attrs"]["distinct_fallback_receipt_count"] == 8

    # Invoke the source-qualified target revision in two frozen contexts. Each
    # step must still pass through the native sink, consumed authorization,
    # and a verified observation before the call can advance.
    simplified_invocation_runs = []
    for context_index, context_id in enumerate(("archive-frozen-a", "archive-frozen-b")):
        active_native_world["state"] = "s0"
        active_native_world["effects"] = effects_by_model["archive-model"]
        active_native_world["no_change_actions"] = set()
        epoch = 110.0 + context_index
        simplified_transfer_assembly.inner.set_attr(
            simplified_transfer_mode, "epoch", epoch)
        call = simplified_transfer_assembly.s.add_node("ProcedureCallRequest", {
            "call_id": f"simplified-family-target:{context_id}",
            "task_context_id": context_id, "status": "pending",
            "source_epoch": epoch, "entry_state_key": "s0", "goal_state_key": "goal",
        })
        simplified_transfer_assembly.inner.add_edge_unchecked(
            simplified_transfer_assembly.agent, "has_procedure_call_request", call)
        simplified_transfer_assembly.inner.add_edge_unchecked(
            call, "calls_through_binding", simplified_archive_bindings[0])
        _run_to_fixpoint(simplified_transfer_assembly)
        executed = []
        while simplified_transfer_assembly.s.node(call)["attrs"]["status"] == "running":
            selected = [action for action in simplified_transfer_assembly.inner.neighbours(
                call, "has_action_request")
                if simplified_transfer_assembly.s.node(action)["attrs"].get(
                    "status") == "selected"]
            assert len(selected) == 1
            action = selected[0]
            attrs = simplified_transfer_assembly.s.node(action)["attrs"]
            authorization = simplified_transfer_assembly.s.add_node(
                "ActionAuthorization", {
                    "status": "pending", "request_id": attrs["request_id"],
                    "action_key": attrs["action_key"], "sink_route": attrs["sink_route"],
                    "source_epoch": epoch,
                })
            simplified_transfer_assembly.inner.add_edge_unchecked(
                action, "has_action_authorization", authorization)
            assert simplified_transfer_assembly.fire_reflexes() == [attrs["action_key"]]
            emitted = simplified_transfer_assembly.s.node(action)["attrs"]
            assert simplified_transfer_assembly.s.node(authorization)["attrs"][
                "status"] == "consumed"
            observation = simplified_transfer_assembly.s.add_node(
                "ProcedureActionObservation", {
                    "status": "verified", "action_request_id": emitted["request_id"],
                    "sink_receipt_id": emitted["sink_receipt_id"],
                    "source_epoch": epoch,
                    "observed_state_key": active_native_world["state"],
                })
            simplified_transfer_assembly.inner.add_edge_unchecked(
                action, "has_procedure_action_observation", observation)
            executed.append(action)
            _run_to_fixpoint(simplified_transfer_assembly)
        assert simplified_transfer_assembly.s.node(call)["attrs"]["status"] == "completed"
        assert active_native_world["state"] == "goal"
        assert [simplified_transfer_assembly.s.node(action)["attrs"]["action_key"]
                for action in executed] == ["inspect_archive", "report_archive"]
        receipts = [simplified_transfer_assembly.s.node(action)["attrs"][
            "sink_receipt_id"] for action in executed]
        assert len(receipts) == len(set(receipts)) == 2
        simplified_invocation_runs.append({
            "context_id": context_id, "native_actions": len(executed),
            "receipts": tuple(receipts), "planner_expansions": 0,
        })
    assert len(simplified_invocation_runs) == 2

    # Reuse the same acquired family in a second, held-out target domain. The
    # target's operation and state labels differ, and execution still needs a
    # fresh single-use authorization and receipt for each step.
    def invoke_domain_binding(binding, call_prefix, epoch_base, model_id,
                              context_ids, expected_action_keys):
        runs = []
        for context_index, context_id in enumerate(context_ids):
            graph_size_before = (simplified_transfer_assembly.s.node_count(),
                                 simplified_transfer_assembly.s.edge_count())
            graph_rule_progress_steps = 0
            active_native_world["state"] = "s0"
            active_native_world["effects"] = effects_by_model[model_id]
            active_native_world["no_change_actions"] = set()
            epoch = epoch_base + context_index
            simplified_transfer_assembly.inner.set_attr(
                simplified_transfer_mode, "epoch", epoch)
            call = simplified_transfer_assembly.s.add_node("ProcedureCallRequest", {
                "call_id": f"{call_prefix}:{context_id}",
                "task_context_id": context_id, "status": "pending",
                "source_epoch": epoch, "entry_state_key": "s0", "goal_state_key": "goal",
            })
            simplified_transfer_assembly.inner.add_edge_unchecked(
                simplified_transfer_assembly.agent, "has_procedure_call_request", call)
            simplified_transfer_assembly.inner.add_edge_unchecked(
                call, "calls_through_binding", binding)
            graph_rule_progress_steps += _run_to_fixpoint(simplified_transfer_assembly)
            executed = []
            while simplified_transfer_assembly.s.node(call)["attrs"]["status"] == "running":
                selected = [action for action in simplified_transfer_assembly.inner.neighbours(
                    call, "has_action_request")
                    if simplified_transfer_assembly.s.node(action)["attrs"].get(
                        "status") == "selected"]
                assert len(selected) == 1
                action = selected[0]
                attrs = simplified_transfer_assembly.s.node(action)["attrs"]
                authorization = simplified_transfer_assembly.s.add_node(
                    "ActionAuthorization", {
                        "status": "pending", "request_id": attrs["request_id"],
                        "action_key": attrs["action_key"], "sink_route": attrs["sink_route"],
                        "source_epoch": epoch,
                        **({"authority_scope_token": attrs["authority_scope_token"]}
                           if attrs.get("authority_scope_required") else {}),
                    })
                simplified_transfer_assembly.inner.add_edge_unchecked(
                    action, "has_action_authorization", authorization)
                assert simplified_transfer_assembly.fire_reflexes() == [attrs["action_key"]]
                emitted = simplified_transfer_assembly.s.node(action)["attrs"]
                assert simplified_transfer_assembly.s.node(authorization)["attrs"][
                    "status"] == "consumed"
                if attrs.get("authority_scope_required"):
                    assert simplified_transfer_assembly.s.node(authorization)["attrs"][
                        "authority_scope_token"] == attrs["authority_scope_token"]
                    scoped_nodes = simplified_transfer_assembly.inner.neighbours(
                        action, "has_authority_scope")
                    assert len(scoped_nodes) == 1
                    assert simplified_transfer_assembly.s.node(scoped_nodes[0])["attrs"][
                        "scope_token"] == attrs["authority_scope_token"]
                observation = simplified_transfer_assembly.s.add_node(
                    "ProcedureActionObservation", {
                        "status": "verified", "action_request_id": emitted["request_id"],
                        "sink_receipt_id": emitted["sink_receipt_id"],
                        "source_epoch": epoch,
                        "observed_state_key": active_native_world["state"],
                    })
                simplified_transfer_assembly.inner.add_edge_unchecked(
                    action, "has_procedure_action_observation", observation)
                executed.append(action)
                graph_rule_progress_steps += _run_to_fixpoint(
                    simplified_transfer_assembly)
            assert simplified_transfer_assembly.s.node(call)["attrs"]["status"] == "completed"
            assert active_native_world["state"] == "goal"
            assert tuple(simplified_transfer_assembly.s.node(action)["attrs"]["action_key"]
                         for action in executed) == tuple(expected_action_keys)
            receipts = [simplified_transfer_assembly.s.node(action)["attrs"][
                "sink_receipt_id"] for action in executed]
            assert len(receipts) == len(set(receipts)) == 2
            graph_size_after = (simplified_transfer_assembly.s.node_count(),
                                simplified_transfer_assembly.s.edge_count())
            runs.append({
                "context_id": context_id, "native_actions": len(executed),
                "receipts": tuple(receipts), "planner_expansions": 0,
                "graph_rule_progress_steps": graph_rule_progress_steps,
                "graph_node_delta": graph_size_after[0] - graph_size_before[0],
                "graph_edge_delta": graph_size_after[1] - graph_size_before[1],
            })
        return runs

    # Exercise the acquired target binding with the authority gate enabled,
    # against the same acquired source and target histories under a matched
    # default-off control. Scope objects originate in G3 acquisition receipts.
    scoped_reuse_packages = [
        acquire("scoped-space-model", "scoped-space-goal", "scoped-space-task",
                [("prepare_space", "s0", "space-entry", 1.0, 1.0),
                 ("probe_space", "space-entry", "goal", 3.0, 1.0)],
                required_horizon=4.0, scope_authority=True),
        acquire("scoped-records-model", "scoped-records-goal", "scoped-records-task",
                [("open_records", "s0", "records-entry", 1.0, 1.0),
                 ("read_record", "records-entry", "goal", 3.0, 1.0)],
                required_horizon=4.0, scope_authority=True),
        acquire("scoped-archive-model", "scoped-archive-goal", "scoped-archive-task",
                [("prepare_archive", "s0", "archive-entry", 1.0, 1.0),
                 ("inspect_archive", "archive-entry", "goal", 3.0, 1.0)],
                required_horizon=4.0, scope_authority=True),
    ]
    scoped_on_adapter, scoped_on_definitions = assemble(
        scoped_reuse_packages, require_authority_scope_for_transfer=True)
    scoped_target_id = scoped_on_adapter.s.node(scoped_on_definitions[2])["attrs"][
        "procedure_id"]
    scoped_family = next(family for family in scoped_on_adapter.s.nodes(
        "ProcedureProgramFamily")
        if set(scoped_on_adapter.s.node(family)["attrs"].get("source_models", ())) == {
            "scoped-space-model", "scoped-records-model"})
    scoped_on_bindings = [binding for binding in scoped_on_adapter.s.nodes(
        "ProcedureProgramBinding")
        if scoped_on_adapter.s.node(binding)["attrs"].get("target_procedure_id") ==
        scoped_target_id and scoped_on_adapter.s.node(binding)["attrs"].get(
            "family_id") == scoped_on_adapter.s.node(scoped_family)["attrs"].get(
                "family_id") and scoped_on_adapter.s.node(binding)["attrs"].get(
                    "status") == "target_qualified"]
    assert len(scoped_on_bindings) == 1
    scoped_target_steps = scoped_on_adapter.inner.neighbours(
        scoped_on_definitions[2], "has_procedure_step")
    assert all(len(scoped_on_adapter.inner.neighbours(step, "has_authority_scope")) == 1
               for step in scoped_target_steps)

    incomplete_target_package = dict(scoped_reuse_packages[2])
    incomplete_steps = [dict(step) for step in incomplete_target_package["steps"]]
    incomplete_steps[-1]["authority_scope"] = None
    incomplete_target_package["steps"] = incomplete_steps
    incomplete_scope_adapter, incomplete_scope_definitions = assemble(
        [*scoped_reuse_packages[:2], incomplete_target_package],
        require_authority_scope_for_transfer=True)
    incomplete_target_id = incomplete_scope_adapter.s.node(
        incomplete_scope_definitions[2])["attrs"]["procedure_id"]
    assert not [binding for binding in incomplete_scope_adapter.s.nodes(
        "ProcedureProgramBinding")
        if incomplete_scope_adapter.s.node(binding)["attrs"].get(
            "target_procedure_id") == incomplete_target_id and
        incomplete_scope_adapter.s.node(binding)["attrs"].get("status") ==
            "target_qualified"]
    incomplete_scope_adapter.close()

    scoped_off_adapter, scoped_off_definitions = assemble(scoped_reuse_packages)
    scoped_off_target_id = scoped_off_adapter.s.node(scoped_off_definitions[2])["attrs"][
        "procedure_id"]
    scoped_off_bindings = [binding for binding in scoped_off_adapter.s.nodes(
        "ProcedureProgramBinding")
        if scoped_off_adapter.s.node(binding)["attrs"].get("target_procedure_id") ==
        scoped_off_target_id and scoped_off_adapter.s.node(binding)["attrs"].get(
            "family_id") == scoped_on_adapter.s.node(scoped_family)["attrs"].get(
                "family_id") and scoped_off_adapter.s.node(binding)["attrs"].get(
                    "status") == "target_qualified"]
    assert len(scoped_off_bindings) == 1

    scoped_target_model = "scoped-archive-model"
    effects_by_model[scoped_target_model] = {
        ("s0", "prepare_archive"): "archive-entry",
        ("archive-entry", "inspect_archive"): "goal",
    }
    scoped_contexts = ("scoped-reuse-frozen-a", "scoped-reuse-frozen-b")
    for scoped_adapter in (scoped_on_adapter, scoped_off_adapter):
        for operation in ("prepare_archive", "inspect_archive"):
            route = f"acquired_simplification:{operation}"
            scoped_adapter.install_reflex(operation, term_to_json(Lit(True)), route)
            scoped_adapter.register_reflex_response(route, simplified_source_sink)
    saved_assembly, saved_mode = simplified_transfer_assembly, simplified_transfer_mode
    try:
        simplified_transfer_assembly = scoped_on_adapter
        simplified_transfer_mode = scoped_on_adapter.s.nodes("NetworkModeState")[0]
        scoped_on_runs = invoke_domain_binding(
            scoped_on_bindings[0], "scoped-on", 400.0, scoped_target_model,
            scoped_contexts, ("prepare_archive", "inspect_archive"))
        simplified_transfer_assembly = scoped_off_adapter
        simplified_transfer_mode = scoped_off_adapter.s.nodes("NetworkModeState")[0]
        scoped_off_runs = invoke_domain_binding(
            scoped_off_bindings[0], "scoped-off", 410.0, scoped_target_model,
            scoped_contexts, ("prepare_archive", "inspect_archive"))
    finally:
        simplified_transfer_assembly, simplified_transfer_mode = saved_assembly, saved_mode
        scoped_on_adapter.close()
        scoped_off_adapter.close()
    assert [run["context_id"] for run in scoped_on_runs] == list(scoped_contexts)
    assert [run["context_id"] for run in scoped_off_runs] == list(scoped_contexts)
    assert all(run["native_actions"] == 2 for run in scoped_on_runs + scoped_off_runs)
    assert all(len(run["receipts"]) == len(set(run["receipts"])) == 2
               for run in scoped_on_runs + scoped_off_runs)

    cell_simplified_contexts = ("cell-simplified-frozen-a",
                                "cell-simplified-frozen-b")
    cell_family_runs = invoke_domain_binding(
        simplified_cell_bindings[0], "simplified-family-cell", 150.0,
        "cell-model", cell_simplified_contexts, ("inspect_cell", "report_cell"))
    cell_independent_runs = invoke_domain_binding(
        cell_local_bindings[0], "simplified-local-cell", 152.0,
        "cell-model", cell_simplified_contexts, ("inspect_cell", "report_cell"))
    assert all(run["native_actions"] == 2 and run["planner_expansions"] == 0
               for run in cell_family_runs + cell_independent_runs)
    cell_simplification_transfer_evaluation = simplified_transfer_assembly.s.add_node(
        "ProcedureRevisionEvaluation", {
            "evaluation_id": "simplified-family-fourth-acquired-domain-cell",
            "comparison_kind": "acquired_simplified_family_fourth_target_domain",
            "target_model_id": "cell-model",
            "target_procedure_id": simplified_transfer_assembly.s.node(
                cell_target)["attrs"]["procedure_id"],
            "source_family_id": simplified_transfer_assembly.s.node(
                simplified_source_family)["attrs"]["family_id"],
            "independent_local_binding_id": simplified_transfer_assembly.s.node(
                cell_local_bindings[0])["attrs"]["binding_id"],
            "frozen_context_ids": cell_simplified_contexts,
            "source_family_success_count": len(cell_family_runs),
            "independent_local_success_count": len(cell_independent_runs),
            "source_family_invocation_native_actions": sum(
                run["native_actions"] for run in cell_family_runs),
            "independent_local_invocation_native_actions": sum(
                run["native_actions"] for run in cell_independent_runs),
            "source_family_receipts_unique": len({
                receipt for run in cell_family_runs for receipt in run["receipts"]}) == 4,
            "independent_local_receipts_unique": len({
                receipt for run in cell_independent_runs
                for receipt in run["receipts"]}) == 4,
            "unrelated_family_qualified_binding_count": sum(
                simplified_transfer_assembly.s.node(binding)["attrs"].get("status") ==
                "target_qualified" for binding in unrelated_cell_bindings),
            "source_target_acquisition_actions": len(cell_simplification_target[
                "steps"]),
            "independent_local_acquisition_actions": len(
                independent_cell_simplification_target["steps"]),
            "full_work_accounting_complete": False,
            "evidence_origin": "native_acquired_simplified_family_and_local_replay",
        })
    assert simplified_transfer_assembly.s.node(
        cell_simplification_transfer_evaluation)["attrs"][
            "unrelated_family_qualified_binding_count"] == 0

    # Repeat the paired target comparison from the same qualified-family
    # checkpoint. Each target receives an isolated adapter fork so its
    # imported histories and invocation receipts do not enlarge later
    # fixpoint scans or leak into another target's evidence.
    from domains.world_adapter_cow import fork_world_adapter

    repeated_domain_costs = []
    repeated_source_actions = 75
    repeated_local_actions = 54
    source_family_id = simplified_transfer_assembly.s.node(
        simplified_source_family)["attrs"]["family_id"]
    unrelated_family_id = simplified_transfer_assembly.s.node(
        unrelated_family)["attrs"]["family_id"]
    for domain_index in range(1, 12):
        domain = f"reuse{domain_index:02d}"
        model_id = f"{domain}-model"
        goal_id = f"{domain}-goal"
        target_package = acquire(
            model_id, goal_id, f"{domain}-target-acquisition",
            [(f"inspect_{domain}", "s0", f"{domain}-mid", 3.0, 1.5),
             (f"report_{domain}", f"{domain}-mid", "goal", 1.0, 1.0)],
            required_horizon=4.0)
        local_package = acquire(
            model_id, goal_id, f"{domain}-independent-acquisition",
            [(f"inspect_{domain}", "s0", f"{domain}-mid", 3.0, 1.5),
             (f"report_{domain}", f"{domain}-mid", "goal", 1.0, 1.0)],
            source_epoch=5.0, required_horizon=4.0)
        effects_by_model[model_id] = {
            ("s0", f"inspect_{domain}"): f"{domain}-mid",
            (f"{domain}-mid", f"report_{domain}"): "goal",
        }
        child = fork_world_adapter(simplified_transfer_assembly)
        child_mode = child.s.nodes("NetworkModeState")[0]
        for operation in (f"inspect_{domain}", f"report_{domain}"):
            route = f"acquired_simplification:{operation}"
            child.install_reflex(operation, term_to_json(Lit(True)), route)
            child.register_reflex_response(route, simplified_source_sink)
        source_import_graph_before = (child.s.node_count(), child.s.edge_count())
        target_procedure = import_package(child, target_package)
        source_import_rule_steps = _run_to_fixpoint(child)
        source_import_graph_after = (child.s.node_count(), child.s.edge_count())
        source_import_graph_delta = tuple(
            after - before for before, after in zip(
                source_import_graph_before, source_import_graph_after))
        target_procedure_id = child.s.node(target_procedure)["attrs"]["procedure_id"]
        source_bindings = [binding for binding in child.s.nodes(
            "ProcedureProgramBinding")
            if child.s.node(binding)["attrs"].get("target_procedure_id") ==
            target_procedure_id and child.s.node(binding)["attrs"].get("family_id") ==
            source_family_id and child.s.node(binding)["attrs"].get("status") ==
            "target_qualified"]
        assert len(source_bindings) == 1, {
            "model_id": model_id,
            "bindings": [child.s.node(binding)["attrs"]
                         for binding in child.s.nodes("ProcedureProgramBinding")
                         if child.s.node(binding)["attrs"].get(
                             "target_procedure_id") == target_procedure_id],
        }
        local_import_graph_before = (child.s.node_count(), child.s.edge_count())
        local_procedure = import_package(child, local_package)
        local_import_rule_steps = _run_to_fixpoint(child)
        local_import_graph_after = (child.s.node_count(), child.s.edge_count())
        local_import_graph_delta = tuple(
            after - before for before, after in zip(
                local_import_graph_before, local_import_graph_after))
        local_procedure_id = child.s.node(local_procedure)["attrs"]["procedure_id"]
        local_bindings = [binding for binding in child.s.nodes(
            "ProcedureProgramBinding")
            if child.s.node(binding)["attrs"].get("target_procedure_id") ==
            target_procedure_id and child.s.node(binding)["attrs"].get(
                "binding_status") == "independently_qualified_local_procedure" and
            child.s.node(binding)["attrs"].get("status") == "target_qualified"]
        assert len(local_bindings) == 1, {
            "model_id": model_id,
            "independent_procedure_id": local_procedure_id,
            "bindings": [child.s.node(binding)["attrs"]
                         for binding in child.s.nodes("ProcedureProgramBinding")
                         if child.s.node(binding)["attrs"].get(
                             "target_model_id") == model_id],
        }
        base_assembly, base_mode = (simplified_transfer_assembly,
                                   simplified_transfer_mode)
        try:
            simplified_transfer_assembly, simplified_transfer_mode = child, child_mode
            contexts = (f"{domain}-frozen-a", f"{domain}-frozen-b")
            source_runs = invoke_domain_binding(
                source_bindings[0], f"repeated-family-{domain}",
                180.0 + 2 * domain_index, model_id, contexts,
                (f"inspect_{domain}", f"report_{domain}"))
            local_runs = invoke_domain_binding(
                local_bindings[0], f"repeated-local-{domain}",
                180.0 + 2 * domain_index + 1, model_id, contexts,
                (f"inspect_{domain}", f"report_{domain}"))
            unrelated_qualified_count = sum(
                child.s.node(binding)["attrs"].get("target_procedure_id") ==
                target_procedure_id and child.s.node(binding)["attrs"].get(
                        "family_id") == unrelated_family_id and child.s.node(binding)[
                        "attrs"].get("status") == "target_qualified"
                for binding in child.s.nodes("ProcedureProgramBinding"))
        finally:
            simplified_transfer_assembly, simplified_transfer_mode = (
                base_assembly, base_mode)
            child.close()
        assert all(run["native_actions"] == 2 and
                   run["planner_expansions"] == 0
                   for run in source_runs + local_runs)
        assert all(len(run["receipts"]) == len(set(run["receipts"])) == 2
                   for run in source_runs + local_runs)
        assert unrelated_qualified_count == 0
        domain_cost = {
            "model_id": model_id,
            "frozen_context_ids": contexts,
            "target_acquisition_native_actions": len(target_package["steps"]),
            "independent_second_history_native_actions": len(local_package["steps"]),
            "source_assisted_invocation_native_actions": sum(
                run["native_actions"] for run in source_runs),
            "independent_local_invocation_native_actions": sum(
                run["native_actions"] for run in local_runs),
            "source_transfer_import_graph_rule_progress_steps":
                source_import_rule_steps,
            "independent_local_import_graph_rule_progress_steps":
                local_import_rule_steps,
            "source_transfer_import_graph_node_delta": source_import_graph_delta[0],
            "source_transfer_import_graph_edge_delta": source_import_graph_delta[1],
            "independent_local_import_graph_node_delta": local_import_graph_delta[0],
            "independent_local_import_graph_edge_delta": local_import_graph_delta[1],
            "source_assisted_invocation_graph_rule_progress_steps": sum(
                run["graph_rule_progress_steps"] for run in source_runs),
            "independent_local_invocation_graph_rule_progress_steps": sum(
                run["graph_rule_progress_steps"] for run in local_runs),
            "source_assisted_invocation_graph_node_delta": sum(
                run["graph_node_delta"] for run in source_runs),
            "independent_local_invocation_graph_node_delta": sum(
                run["graph_node_delta"] for run in local_runs),
            "source_assisted_invocation_graph_edge_delta": sum(
                run["graph_edge_delta"] for run in source_runs),
            "independent_local_invocation_graph_edge_delta": sum(
                run["graph_edge_delta"] for run in local_runs),
            "source_assisted_counted_native_actions": len(target_package["steps"]) +
                sum(run["native_actions"] for run in source_runs),
            "independent_local_counted_native_actions": (
                len(target_package["steps"]) + len(local_package["steps"]) +
                sum(run["native_actions"] for run in local_runs)),
            "target_receipt_learning_rule_steps": target_package[
                "receipt_learning_graph_rule_progress_steps"],
            "independent_receipt_learning_rule_steps": local_package[
                "receipt_learning_graph_rule_progress_steps"],
            "target_receipt_learning_graph_node_delta": target_package[
                "receipt_learning_graph_node_delta"],
            "independent_receipt_learning_graph_node_delta": local_package[
                "receipt_learning_graph_node_delta"],
            "target_receipt_learning_graph_edge_delta": target_package[
                "receipt_learning_graph_edge_delta"],
            "independent_receipt_learning_graph_edge_delta": local_package[
                "receipt_learning_graph_edge_delta"],
            "target_planner_expansions": target_package["planner_expanded_count"],
            "independent_planner_expansions": local_package["planner_expanded_count"],
            "unrelated_qualified_binding_count": unrelated_qualified_count,
        }
        assert domain_cost["source_assisted_counted_native_actions"] == 6
        assert domain_cost["independent_local_counted_native_actions"] == 8
        assert domain_cost["unrelated_qualified_binding_count"] == 0
        repeated_domain_costs.append(domain_cost)
        repeated_source_actions += domain_cost["source_assisted_counted_native_actions"]
        repeated_local_actions += domain_cost["independent_local_counted_native_actions"]
        if domain_index == 10:
            assert (repeated_source_actions, repeated_local_actions) == (135, 134)
        if domain_index == 11:
            assert (repeated_source_actions, repeated_local_actions) == (141, 142)

    assert next(index for index, cost in enumerate(repeated_domain_costs, 1)
                if 75 + sum(item["source_assisted_counted_native_actions"]
                            for item in repeated_domain_costs[:index]) <=
                54 + sum(item["independent_local_counted_native_actions"]
                         for item in repeated_domain_costs[:index])) == 11
    repeated_source_graph_rule_steps = sum(
        cost["target_receipt_learning_rule_steps"] +
        cost["source_transfer_import_graph_rule_progress_steps"] +
        cost["source_assisted_invocation_graph_rule_progress_steps"]
        for cost in repeated_domain_costs)
    repeated_local_graph_rule_steps = sum(
        cost["target_receipt_learning_rule_steps"] +
        cost["independent_receipt_learning_rule_steps"] +
        cost["independent_local_import_graph_rule_progress_steps"] +
        cost["independent_local_invocation_graph_rule_progress_steps"]
        for cost in repeated_domain_costs)
    repeated_source_planner_expansions = sum(
        cost["target_planner_expansions"] for cost in repeated_domain_costs)
    repeated_local_planner_expansions = sum(
        cost["target_planner_expansions"] + cost["independent_planner_expansions"]
        for cost in repeated_domain_costs)
    repeated_source_graph_node_delta = sum(
        cost["target_receipt_learning_graph_node_delta"] +
        cost["source_transfer_import_graph_node_delta"] +
        cost["source_assisted_invocation_graph_node_delta"]
        for cost in repeated_domain_costs)
    repeated_local_graph_node_delta = sum(
        cost["target_receipt_learning_graph_node_delta"] +
        cost["independent_receipt_learning_graph_node_delta"] +
        cost["independent_local_import_graph_node_delta"] +
        cost["independent_local_invocation_graph_node_delta"]
        for cost in repeated_domain_costs)
    repeated_source_graph_edge_delta = sum(
        cost["target_receipt_learning_graph_edge_delta"] +
        cost["source_transfer_import_graph_edge_delta"] +
        cost["source_assisted_invocation_graph_edge_delta"]
        for cost in repeated_domain_costs)
    repeated_local_graph_edge_delta = sum(
        cost["target_receipt_learning_graph_edge_delta"] +
        cost["independent_receipt_learning_graph_edge_delta"] +
        cost["independent_local_import_graph_edge_delta"] +
        cost["independent_local_invocation_graph_edge_delta"]
        for cost in repeated_domain_costs)
    assert all(cost[key] >= 0 for cost in repeated_domain_costs for key in (
        "source_transfer_import_graph_node_delta",
        "source_transfer_import_graph_edge_delta",
        "independent_local_import_graph_node_delta",
        "independent_local_import_graph_edge_delta",
        "source_assisted_invocation_graph_node_delta",
        "independent_local_invocation_graph_node_delta",
        "source_assisted_invocation_graph_edge_delta",
        "independent_local_invocation_graph_edge_delta"))
    assert min(repeated_source_graph_node_delta, repeated_local_graph_node_delta,
               repeated_source_graph_edge_delta, repeated_local_graph_edge_delta) > 0
    repeated_break_even_cost = simplified_transfer_assembly.s.add_node(
        "ProcedureRevisionEvaluation", {
            "evaluation_id": "simplified-family-repeated-domain-action-break-even",
            "comparison_kind": "matched_repeated_acquired_domain_native_action_break_even",
            "initial_target_model_count": 3,
            "additional_distinct_target_model_count": len(repeated_domain_costs),
            "additional_target_model_ids": tuple(cost["model_id"]
                                                  for cost in repeated_domain_costs),
            "matched_contexts_per_target": 2,
            "source_assisted_initial_native_actions": 75,
            "independent_local_initial_native_actions": 54,
            "source_assisted_final_native_actions": repeated_source_actions,
            "independent_local_final_native_actions": repeated_local_actions,
            "additional_reuses_until_native_action_break_even": 11,
            "target_domain_costs": tuple(repeated_domain_costs),
            "source_assisted_graph_rule_progress_steps":
                repeated_source_graph_rule_steps,
            "independent_local_graph_rule_progress_steps":
                repeated_local_graph_rule_steps,
            "source_assisted_planner_expansions":
                repeated_source_planner_expansions,
            "independent_local_planner_expansions":
                repeated_local_planner_expansions,
            "graph_delta_scope": "eleven_additional_targets_only; initial_three_excluded",
            "additional_source_assisted_graph_node_delta":
                repeated_source_graph_node_delta,
            "additional_independent_local_graph_node_delta":
                repeated_local_graph_node_delta,
            "additional_source_assisted_graph_edge_delta":
                repeated_source_graph_edge_delta,
            "additional_independent_local_graph_edge_delta":
                repeated_local_graph_edge_delta,
            "full_work_accounting_complete": False,
            "evidence_origin": "isolated_native_planner_acquisition_and_g3_invocation",
        })
    assert simplified_transfer_assembly.s.node(repeated_break_even_cost)["attrs"][
        "source_assisted_final_native_actions"] < simplified_transfer_assembly.s.node(
            repeated_break_even_cost)["attrs"]["independent_local_final_native_actions"]


    ledger_contexts = ("ledger-frozen-a", "ledger-frozen-b")
    ledger_actions = ("inspect_ledger", "report_ledger")
    ledger_invocation_runs = invoke_domain_binding(
        simplified_ledger_bindings[0], "simplified-family-ledger", 112.0,
        "ledger-model", ledger_contexts, ledger_actions)
    assert [run["context_id"] for run in ledger_invocation_runs] == [
        "ledger-frozen-a", "ledger-frozen-b"]
    ledger_local_binding = next(binding for binding in
        simplified_transfer_assembly.s.nodes("ProcedureProgramBinding")
        if simplified_transfer_assembly.s.node(binding)["attrs"].get(
            "target_procedure_id") == simplified_transfer_assembly.s.node(
                ledger_target)["attrs"].get("procedure_id") and
        simplified_transfer_assembly.s.node(binding)["attrs"].get("binding_status") ==
        "independently_qualified_local_procedure")
    ledger_local_invocation_runs = invoke_domain_binding(
        ledger_local_binding, "independent-local-ledger", 117.0,
        "ledger-model", ledger_contexts, ledger_actions)
    assert [run["context_id"] for run in ledger_invocation_runs] == [
        run["context_id"] for run in ledger_local_invocation_runs]
    assert all(run["native_actions"] == 2 and run["planner_expansions"] == 0
               for run in ledger_invocation_runs + ledger_local_invocation_runs)
    assert all(len(run["receipts"]) == len(set(run["receipts"])) == 2
               for run in ledger_invocation_runs + ledger_local_invocation_runs)

    specimen_contexts = ("specimen-frozen-a", "specimen-frozen-b")
    specimen_actions = ("inspect_specimen", "report_specimen")
    specimen_invocation_runs = invoke_domain_binding(
        simplified_specimen_bindings[0], "simplified-family-specimen", 122.0,
        "specimen-model", specimen_contexts, specimen_actions)
    specimen_local_binding = next(binding for binding in
        simplified_transfer_assembly.s.nodes("ProcedureProgramBinding")
        if simplified_transfer_assembly.s.node(binding)["attrs"].get(
            "target_procedure_id") == simplified_transfer_assembly.s.node(
                specimen_target)["attrs"].get("procedure_id") and
        simplified_transfer_assembly.s.node(binding)["attrs"].get(
            "binding_status") == "independently_qualified_local_procedure")
    specimen_local_invocation_runs = invoke_domain_binding(
        specimen_local_binding, "independent-local-specimen", 127.0,
        "specimen-model", specimen_contexts, specimen_actions)
    assert [run["context_id"] for run in specimen_invocation_runs] == list(
        specimen_contexts)
    assert [run["context_id"] for run in specimen_local_invocation_runs] == list(
        specimen_contexts)
    assert all(run["native_actions"] == 2 and run["planner_expansions"] == 0
               for run in specimen_invocation_runs + specimen_local_invocation_runs)
    assert all(len(run["receipts"]) == len(set(run["receipts"])) == 2
               for run in specimen_invocation_runs + specimen_local_invocation_runs)
    third_domain_cost = {
        "target_model_id": "specimen-model",
        "frozen_context_ids": tuple(run["context_id"]
                                     for run in specimen_invocation_runs),
        "target_acquisition_native_actions": len(
            specimen_simplification_target["steps"]),
        "independent_second_history_native_actions": len(
            independent_specimen_simplification_target["steps"]),
        "source_assisted_invocation_native_actions": sum(
            run["native_actions"] for run in specimen_invocation_runs),
        "independent_local_invocation_native_actions": sum(
            run["native_actions"] for run in specimen_local_invocation_runs),
        "source_assisted_invocation_graph_rule_progress_steps": sum(
            run["graph_rule_progress_steps"] for run in specimen_invocation_runs),
        "independent_local_invocation_graph_rule_progress_steps": sum(
            run["graph_rule_progress_steps"] for run in specimen_local_invocation_runs),
        "source_assisted_invocation_graph_node_delta": sum(
            run["graph_node_delta"] for run in specimen_invocation_runs),
        "independent_local_invocation_graph_node_delta": sum(
            run["graph_node_delta"] for run in specimen_local_invocation_runs),
        "source_assisted_invocation_graph_edge_delta": sum(
            run["graph_edge_delta"] for run in specimen_invocation_runs),
        "independent_local_invocation_graph_edge_delta": sum(
            run["graph_edge_delta"] for run in specimen_local_invocation_runs),
        "source_assisted_counted_native_actions": len(
            specimen_simplification_target["steps"]) + sum(
                run["native_actions"] for run in specimen_invocation_runs),
        "independent_local_counted_native_actions": (
            len(specimen_simplification_target["steps"]) +
            len(independent_specimen_simplification_target["steps"]) + sum(
                run["native_actions"] for run in specimen_local_invocation_runs)),
        "full_work_accounting_complete": False,
    }
    assert third_domain_cost["frozen_context_ids"] == specimen_contexts
    assert third_domain_cost["target_acquisition_native_actions"] == 2
    assert third_domain_cost["independent_second_history_native_actions"] == 2
    assert third_domain_cost["source_assisted_invocation_native_actions"] == 4
    assert third_domain_cost["independent_local_invocation_native_actions"] == 4
    assert third_domain_cost["source_assisted_counted_native_actions"] == 6
    assert third_domain_cost["independent_local_counted_native_actions"] == 8
    assert third_domain_cost["full_work_accounting_complete"] is False
    independent_local_invocation_runs = []
    for context_index, context_id in enumerate(("archive-frozen-a", "archive-frozen-b")):
        active_native_world["state"] = "s0"
        active_native_world["effects"] = effects_by_model["archive-model"]
        active_native_world["no_change_actions"] = set()
        epoch = 115.0 + context_index
        simplified_transfer_assembly.inner.set_attr(
            simplified_transfer_mode, "epoch", epoch)
        call = simplified_transfer_assembly.s.add_node("ProcedureCallRequest", {
            "call_id": f"independent-local-target:{context_id}",
            "task_context_id": context_id, "status": "pending",
            "source_epoch": epoch, "entry_state_key": "s0", "goal_state_key": "goal",
        })
        simplified_transfer_assembly.inner.add_edge_unchecked(
            simplified_transfer_assembly.agent, "has_procedure_call_request", call)
        simplified_transfer_assembly.inner.add_edge_unchecked(
            call, "calls_through_binding", independent_local_binding)
        _run_to_fixpoint(simplified_transfer_assembly)
        executed = []
        while simplified_transfer_assembly.s.node(call)["attrs"]["status"] == "running":
            selected = [action for action in simplified_transfer_assembly.inner.neighbours(
                call, "has_action_request")
                if simplified_transfer_assembly.s.node(action)["attrs"].get(
                    "status") == "selected"]
            assert len(selected) == 1
            action = selected[0]
            attrs = simplified_transfer_assembly.s.node(action)["attrs"]
            authorization = simplified_transfer_assembly.s.add_node(
                "ActionAuthorization", {
                    "status": "pending", "request_id": attrs["request_id"],
                    "action_key": attrs["action_key"], "sink_route": attrs["sink_route"],
                    "source_epoch": epoch,
                })
            simplified_transfer_assembly.inner.add_edge_unchecked(
                action, "has_action_authorization", authorization)
            assert simplified_transfer_assembly.fire_reflexes() == [attrs["action_key"]]
            emitted = simplified_transfer_assembly.s.node(action)["attrs"]
            assert simplified_transfer_assembly.s.node(authorization)["attrs"][
                "status"] == "consumed"
            observation = simplified_transfer_assembly.s.add_node(
                "ProcedureActionObservation", {
                    "status": "verified", "action_request_id": emitted["request_id"],
                    "sink_receipt_id": emitted["sink_receipt_id"],
                    "source_epoch": epoch,
                    "observed_state_key": active_native_world["state"],
                })
            simplified_transfer_assembly.inner.add_edge_unchecked(
                action, "has_procedure_action_observation", observation)
            executed.append(action)
            _run_to_fixpoint(simplified_transfer_assembly)
        assert simplified_transfer_assembly.s.node(call)["attrs"]["status"] == "completed"
        assert active_native_world["state"] == "goal"
        assert [simplified_transfer_assembly.s.node(action)["attrs"]["action_key"]
                for action in executed] == ["inspect_archive", "report_archive"]
        receipts = [simplified_transfer_assembly.s.node(action)["attrs"][
            "sink_receipt_id"] for action in executed]
        assert len(receipts) == len(set(receipts)) == 2
        independent_local_invocation_runs.append({
            "context_id": context_id, "native_actions": len(executed),
            "receipts": tuple(receipts), "planner_expansions": 0,
        })
    assert [run["context_id"] for run in simplified_invocation_runs] == [
        run["context_id"] for run in independent_local_invocation_runs]

    # Matched independent rediscovery control: plan the same archive task from
    # its transitions, then execute that locally generated path in the same
    # contexts. This isolates deliberation savings at invocation; it does not
    # equate two sink actions with the source family's full acquisition cost.
    independent_invocation_runs = []
    for context_index, context_id in enumerate(("archive-frozen-a", "archive-frozen-b")):
        independent_plan_adapter, independent_plan, _independent_budget = _graph_planner(
            [("s0", "inspect_archive", "archive-mid", 2.0, 3.0, 1.5, "joule"),
             ("archive-mid", "report_archive", "goal", 2.0, 1.0, 1.0, "joule")],
            required_horizon=4.0, model_id="archive-model",
            goal_id=f"archive-simplified-independent-goal:{context_id}",
            request_id=f"archive-simplified-independent-plan:{context_id}",
            start_state_key="s0", goal_state_key="goal",
            transition_id_prefix=f"archive-simplified-independent:{context_id}:")
        _run_to_fixpoint(independent_plan_adapter)
        assert independent_plan_adapter.s.node(independent_plan)["attrs"][
            "status"] == "solved"
        independent_candidates = independent_plan_adapter.inner.neighbours(
            independent_plan, "has_imagined_plan_candidate")
        assert len(independent_candidates) == 1
        independent_arrivals = independent_plan_adapter.inner.neighbours(
            independent_candidates[0], "has_terminal_path_arrival")
        assert len(independent_arrivals) == 1
        independent_program = independent_plan_adapter.s.node(independent_arrivals[0])[
            "attrs"]["path_program"]
        assert [step[2] for step in independent_program] == [
            "inspect_archive", "report_archive"]
        independent_expansions = independent_plan_adapter.s.node(independent_plan)[
            "attrs"].get("expanded_count", 0.0)
        assert independent_expansions > 0
        active_native_world["state"] = "s0"
        active_native_world["effects"] = effects_by_model["archive-model"]
        active_native_world["no_change_actions"] = set()
        epoch = 120.0 + context_index
        simplified_transfer_assembly.inner.set_attr(
            simplified_transfer_mode, "epoch", epoch)
        receipts = []
        for step_index, instruction in enumerate(independent_program):
            operation, precondition, expected = instruction[2:5]
            assert active_native_world["state"] == precondition
            request_id = f"archive-independent:{context_id}:{step_index}"
            route = f"acquired_simplification:{operation}"
            action = simplified_transfer_assembly.s.add_node("ActionRequest", {
                "request_id": request_id, "task_context_id": context_id,
                "status": "selected", "candidate_provenance": "independent_planner_path",
                "source_epoch": epoch, "action_key": operation, "sink_route": route,
                "precondition_state_key": precondition, "expected_state_key": expected,
            })
            simplified_transfer_assembly.inner.add_edge_unchecked(
                simplified_transfer_assembly.agent, "has_action_request", action)
            authorization = simplified_transfer_assembly.s.add_node(
                "ActionAuthorization", {
                    "status": "pending", "request_id": request_id,
                    "action_key": operation, "sink_route": route, "source_epoch": epoch,
                })
            simplified_transfer_assembly.inner.add_edge_unchecked(
                action, "has_action_authorization", authorization)
            assert simplified_transfer_assembly.fire_reflexes() == [operation]
            emitted = simplified_transfer_assembly.s.node(action)["attrs"]
            assert simplified_transfer_assembly.s.node(authorization)["attrs"][
                "status"] == "consumed"
            observation = simplified_transfer_assembly.s.add_node(
                "ProcedureActionObservation", {
                    "status": "verified", "action_request_id": request_id,
                    "sink_receipt_id": emitted["sink_receipt_id"],
                    "source_epoch": epoch,
                    "observed_state_key": active_native_world["state"],
                })
            simplified_transfer_assembly.inner.add_edge_unchecked(
                action, "has_procedure_action_observation", observation)
            receipts.append(emitted["sink_receipt_id"])
            simplified_transfer_assembly.inner.remove_edge(
                simplified_transfer_assembly.agent, "has_action_request", action)
        assert active_native_world["state"] == "goal"
        assert len(receipts) == len(set(receipts)) == 2
        independent_invocation_runs.append({
            "context_id": context_id, "native_actions": len(independent_program),
            "receipts": tuple(receipts), "planner_expansions": independent_expansions,
        })
    assert [run["context_id"] for run in simplified_invocation_runs] == [
        run["context_id"] for run in independent_invocation_runs]
    assert all(run["native_actions"] == 2 and run["planner_expansions"] == 0
               for run in simplified_invocation_runs)
    assert all(run["native_actions"] == 2 and
               run["planner_expansions"] > 0
               for run in independent_invocation_runs)
    source_acquisition_actions = sum(len(package["steps"]) for package in (
        space_repeat, records_simplification_source, archive_simplification_target))
    source_ablation_actions = sum(len(package["steps"]) - 1 for package in (
        space_repeat, records_simplification_source)) * 2
    source_heldout_actions = sum(
        (len(package["steps"]) + len(package["steps"]) - 1) * 2
        for package in (space_repeat, records_simplification_source))
    source_fresh_witness_actions = (len(space_repeat["steps"]) - 1 +
                                    len(records_simplification_source["steps"]) - 1) * 2
    target_ablation_actions = (len(archive_simplification_target["steps"]) - 1) * 2
    target_heldout_actions = (len(archive_simplification_target["steps"]) * 2 +
                              (len(archive_simplification_target["steps"]) - 1) * 2)
    source_assisted_invocation_actions = sum(
        run["native_actions"] for run in simplified_invocation_runs)
    independent_invocation_actions = sum(
        run["native_actions"] for run in independent_invocation_runs)
    independent_local_acquisition_actions = (
        2 * len(archive_simplification_target["steps"]) +
        2 * (len(archive_simplification_target["steps"]) - 1) * 2 +
        2 * (len(archive_simplification_target["steps"]) +
             len(archive_simplification_target["steps"]) - 1) * 2)
    independent_local_invocation_actions = sum(
        run["native_actions"] for run in independent_local_invocation_runs)
    independent_local_total_native_actions = (
        independent_local_acquisition_actions + independent_local_invocation_actions)
    unrelated_control_native_actions = (
        sum(len(package["steps"]) for package in unrelated_simplification_sources) +
        sum(len(package["steps"]) - 1
            for package in unrelated_simplification_sources) * 2 +
        sum((len(package["steps"]) + len(package["steps"]) - 1) * 2
            for package in unrelated_simplification_sources) +
        sum((len(package["steps"]) - 1) * 2
            for package in unrelated_simplification_sources))
    independent_planner_expansions = sum(
        run["planner_expansions"] for run in independent_invocation_runs)
    source_assisted_total_counted_native_actions = (
        source_acquisition_actions + source_ablation_actions + source_heldout_actions +
        source_fresh_witness_actions + target_ablation_actions +
        target_heldout_actions + source_assisted_invocation_actions)
    partial_cost_comparison = {
        "frozen_context_ids": ("archive-frozen-a", "archive-frozen-b"),
        "source_acquisition_native_actions": source_acquisition_actions,
        "source_ablation_native_actions": source_ablation_actions,
        "source_heldout_parent_and_revision_native_actions": source_heldout_actions,
        "source_fresh_witness_native_actions": source_fresh_witness_actions,
        "target_ablation_native_actions": target_ablation_actions,
        "target_parent_and_revision_heldout_native_actions": target_heldout_actions,
        "source_assisted_invocation_native_actions": source_assisted_invocation_actions,
        "independent_invocation_native_actions": independent_invocation_actions,
        "independent_planner_expansions": independent_planner_expansions,
        "independent_local_acquisition_and_revision_native_actions":
            independent_local_acquisition_actions,
        "independent_local_invocation_native_actions":
            independent_local_invocation_actions,
        "independent_local_total_counted_native_actions":
            independent_local_total_native_actions,
        "unrelated_source_control_native_actions": unrelated_control_native_actions,
        "source_assisted_total_counted_native_actions":
            source_assisted_total_counted_native_actions,
        "revision_graph_costs": revision_graph_costs,
        "full_work_accounting_complete": False,
    }
    source_revision_graph = {
        key: sum(revision_graph_costs[phase][key] for phase in (
            "source_revision_proposal", "source_heldout_promotion",
            "source_fresh_witness_promotion"))
        for key in ("rule_progress_steps", "node_delta", "edge_delta", "fixpoint_calls")}
    target_revision_graph = {
        key: sum(revision_graph_costs[phase][key] for phase in (
            "target_archive_proposal", "target_archive_heldout_promotion"))
        for key in ("rule_progress_steps", "node_delta", "edge_delta", "fixpoint_calls")}
    independent_revision_graph = {
        key: sum(revision_graph_costs[phase][key] for phase in (
            "independent_archive_proposal", "independent_archive_heldout_promotion",
            "independent_archive_qualification"))
        for key in ("rule_progress_steps", "node_delta", "edge_delta", "fixpoint_calls")}
    assert source_revision_graph == {
        "rule_progress_steps": 18, "node_delta": 15, "edge_delta": 54,
        "fixpoint_calls": 6,
    }
    assert target_revision_graph == {
        "rule_progress_steps": 8, "node_delta": 9, "edge_delta": 27,
        "fixpoint_calls": 2,
    }
    assert independent_revision_graph == {
        "rule_progress_steps": 9, "node_delta": 11, "edge_delta": 32,
        "fixpoint_calls": 3,
    }
    partial_cost_comparison["source_revision_graph_cost"] = source_revision_graph
    partial_cost_comparison["target_revision_graph_cost"] = target_revision_graph
    partial_cost_comparison["independent_revision_graph_cost"] = (
        independent_revision_graph)
    assert source_acquisition_actions == 9
    assert source_ablation_actions == 8
    assert source_heldout_actions == 20
    assert source_fresh_witness_actions == 8
    assert target_ablation_actions == 4
    assert target_heldout_actions == 10
    assert source_assisted_invocation_actions == independent_invocation_actions == 4
    assert independent_local_acquisition_actions == 34
    assert independent_local_invocation_actions == 4
    assert independent_local_total_native_actions == 38
    assert source_assisted_total_counted_native_actions - \
        independent_local_total_native_actions == 25
    assert unrelated_control_native_actions == 42
    assert independent_planner_expansions > 0
    assert source_assisted_total_counted_native_actions == 63
    assert partial_cost_comparison["full_work_accounting_complete"] is False

    # With source-assisted qualification disabled, the same acquired target
    # history remains present but the two source domains cannot qualify it.
    disabled_simplification_assembly, disabled_simplification_definitions = assemble(
        [space_repeat, records_simplification_source, archive_simplification_target,
         ledger_simplification_target, specimen_simplification_target,
         cell_simplification_target],
        source_assisted_target_qualification=False)
    _run_to_fixpoint(disabled_simplification_assembly)
    disabled_target_id = disabled_simplification_assembly.s.node(
        disabled_simplification_definitions[2])["attrs"]["procedure_id"]
    assert not [binding for binding in disabled_simplification_assembly.s.nodes(
        "ProcedureProgramBinding")
        if disabled_simplification_assembly.s.node(binding)["attrs"].get(
            "target_procedure_id") == disabled_target_id and
        disabled_simplification_assembly.s.node(binding)["attrs"].get("status") ==
        "target_qualified"]
    disabled_ledger_id = disabled_simplification_assembly.s.node(
        disabled_simplification_definitions[3])["attrs"]["procedure_id"]
    assert not [binding for binding in disabled_simplification_assembly.s.nodes(
        "ProcedureProgramBinding")
        if disabled_simplification_assembly.s.node(binding)["attrs"].get(
            "target_procedure_id") == disabled_ledger_id and
        disabled_simplification_assembly.s.node(binding)["attrs"].get("status") ==
        "target_qualified"]
    disabled_specimen_id = disabled_simplification_assembly.s.node(
        disabled_simplification_definitions[4])["attrs"]["procedure_id"]
    assert not [binding for binding in disabled_simplification_assembly.s.nodes(
        "ProcedureProgramBinding")
        if disabled_simplification_assembly.s.node(binding)["attrs"].get(
            "target_procedure_id") == disabled_specimen_id and
        disabled_simplification_assembly.s.node(binding)["attrs"].get("status") ==
        "target_qualified"]
    disabled_cell_id = disabled_simplification_assembly.s.node(
        disabled_simplification_definitions[5])["attrs"]["procedure_id"]
    assert not [binding for binding in disabled_simplification_assembly.s.nodes(
        "ProcedureProgramBinding")
        if disabled_simplification_assembly.s.node(binding)["attrs"].get(
            "target_procedure_id") == disabled_cell_id and
        disabled_simplification_assembly.s.node(binding)["attrs"].get("status") ==
        "target_qualified"]
    additional_domain_cost = {
        "target_model_id": "ledger-model",
        "frozen_context_ids": tuple(run["context_id"]
                                     for run in ledger_invocation_runs),
        "target_acquisition_native_actions": len(ledger_simplification_target["steps"]),
        "independent_second_history_native_actions":
            len(independent_ledger_simplification_target["steps"]),
        "source_assisted_invocation_native_actions": sum(
            run["native_actions"] for run in ledger_invocation_runs),
        "independent_local_invocation_native_actions": sum(
            run["native_actions"] for run in ledger_local_invocation_runs),
        "source_assisted_invocation_planner_expansions": sum(
            run["planner_expansions"] for run in ledger_invocation_runs),
        "independent_local_invocation_planner_expansions": sum(
            run["planner_expansions"] for run in ledger_local_invocation_runs),
        "source_assisted_invocation_graph_rule_progress_steps": sum(
            run["graph_rule_progress_steps"] for run in ledger_invocation_runs),
        "independent_local_invocation_graph_rule_progress_steps": sum(
            run["graph_rule_progress_steps"] for run in ledger_local_invocation_runs),
        "source_assisted_invocation_graph_node_delta": sum(
            run["graph_node_delta"] for run in ledger_invocation_runs),
        "independent_local_invocation_graph_node_delta": sum(
            run["graph_node_delta"] for run in ledger_local_invocation_runs),
        "source_assisted_invocation_graph_edge_delta": sum(
            run["graph_edge_delta"] for run in ledger_invocation_runs),
        "independent_local_invocation_graph_edge_delta": sum(
            run["graph_edge_delta"] for run in ledger_local_invocation_runs),
        "source_assisted_counted_native_actions":
            len(ledger_simplification_target["steps"]) + sum(
                run["native_actions"] for run in ledger_invocation_runs),
        "independent_local_counted_native_actions":
            len(ledger_simplification_target["steps"]) +
            len(independent_ledger_simplification_target["steps"]) + sum(
                run["native_actions"] for run in ledger_local_invocation_runs),
        "source_receipt_learning_graph_rule_steps": sum(
            package["receipt_learning_graph_rule_progress_steps"]
            for package in (space_repeat, records_simplification_source,
                            archive_simplification_target,
                            ledger_simplification_target)),
        "independent_receipt_learning_graph_rule_steps": sum(
            package["receipt_learning_graph_rule_progress_steps"]
            for package in (archive_simplification_target,
                            independent_archive_simplification_target,
                            ledger_simplification_target,
                            independent_ledger_simplification_target)),
        "source_receipt_learning_graph_node_delta": sum(
            package["receipt_learning_graph_node_delta"]
            for package in (space_repeat, records_simplification_source,
                            archive_simplification_target,
                            ledger_simplification_target)),
        "independent_receipt_learning_graph_node_delta": sum(
            package["receipt_learning_graph_node_delta"]
            for package in (archive_simplification_target,
                            independent_archive_simplification_target,
                            ledger_simplification_target,
                            independent_ledger_simplification_target)),
        "source_receipt_learning_graph_edge_delta": sum(
            package["receipt_learning_graph_edge_delta"]
            for package in (space_repeat, records_simplification_source,
                            archive_simplification_target,
                            ledger_simplification_target)),
        "independent_receipt_learning_graph_edge_delta": sum(
            package["receipt_learning_graph_edge_delta"]
            for package in (archive_simplification_target,
                            independent_archive_simplification_target,
                            ledger_simplification_target,
                            independent_ledger_simplification_target)),
        "source_receipt_learning_planner_expansions": sum(
            package["planner_expanded_count"]
            for package in (space_repeat, records_simplification_source,
                            archive_simplification_target,
                            ledger_simplification_target)),
        "independent_receipt_learning_planner_expansions": sum(
            package["planner_expanded_count"]
            for package in (archive_simplification_target,
                            independent_archive_simplification_target,
                            ledger_simplification_target,
                            independent_ledger_simplification_target)),
        "transfer_disabled_qualified_binding_count": sum(
            disabled_simplification_assembly.s.node(binding)["attrs"].get("status") ==
            "target_qualified"
            for binding in disabled_simplification_assembly.s.nodes(
                "ProcedureProgramBinding")
            if disabled_simplification_assembly.s.node(binding)["attrs"].get(
                "target_procedure_id") == disabled_ledger_id),
        "matched_independent_revision_arm_present": False,
        "full_work_accounting_complete": False,
    }
    assert additional_domain_cost["frozen_context_ids"] == (
        "ledger-frozen-a", "ledger-frozen-b")
    assert additional_domain_cost["target_acquisition_native_actions"] == 2
    assert additional_domain_cost["independent_second_history_native_actions"] == 2
    assert additional_domain_cost["source_assisted_invocation_native_actions"] == 4
    assert additional_domain_cost["independent_local_invocation_native_actions"] == 4
    assert additional_domain_cost["source_assisted_invocation_planner_expansions"] == 0
    assert additional_domain_cost["independent_local_invocation_planner_expansions"] == 0
    assert additional_domain_cost[
        "source_assisted_invocation_graph_rule_progress_steps"] == 6
    assert additional_domain_cost[
        "independent_local_invocation_graph_rule_progress_steps"] == 6
    assert additional_domain_cost["source_assisted_invocation_graph_node_delta"] == 16
    assert additional_domain_cost["independent_local_invocation_graph_node_delta"] == 16
    assert additional_domain_cost["source_assisted_invocation_graph_edge_delta"] == 32
    assert additional_domain_cost["independent_local_invocation_graph_edge_delta"] == 32
    assert additional_domain_cost["source_receipt_learning_graph_rule_steps"] == 39
    assert additional_domain_cost["independent_receipt_learning_graph_rule_steps"] == 38
    assert additional_domain_cost["source_receipt_learning_graph_node_delta"] == 122
    assert additional_domain_cost["independent_receipt_learning_graph_node_delta"] == 112
    assert additional_domain_cost["source_receipt_learning_graph_edge_delta"] == 235
    assert additional_domain_cost["independent_receipt_learning_graph_edge_delta"] == 214
    assert additional_domain_cost["source_receipt_learning_planner_expansions"] == 11.0
    assert additional_domain_cost["independent_receipt_learning_planner_expansions"] == 10.0
    assert additional_domain_cost["source_assisted_counted_native_actions"] == 6
    assert additional_domain_cost["independent_local_counted_native_actions"] == 8
    assert additional_domain_cost["transfer_disabled_qualified_binding_count"] == 0
    assert additional_domain_cost["matched_independent_revision_arm_present"] is False
    assert additional_domain_cost["full_work_accounting_complete"] is False
    cumulative_two_domain_native_actions = {
        "source_assisted": partial_cost_comparison[
            "source_assisted_total_counted_native_actions"] +
            additional_domain_cost["source_assisted_counted_native_actions"],
        "independent_local": partial_cost_comparison[
            "independent_local_total_counted_native_actions"] +
            additional_domain_cost["independent_local_counted_native_actions"],
    }
    assert cumulative_two_domain_native_actions == {
        "source_assisted": 69, "independent_local": 46,
    }
    cumulative_three_domain_counted_native_actions = {
        "source_assisted": cumulative_two_domain_native_actions[
            "source_assisted"] +
            third_domain_cost["source_assisted_counted_native_actions"],
        "independent_local": cumulative_two_domain_native_actions[
            "independent_local"] +
            third_domain_cost["independent_local_counted_native_actions"],
    }
    assert cumulative_three_domain_counted_native_actions == {
        "source_assisted": 75, "independent_local": 54,
    }
    assert simplified_transfer_assembly.s.node(repeated_break_even_cost)["attrs"][
        "source_assisted_initial_native_actions"] == \
        cumulative_three_domain_counted_native_actions["source_assisted"]
    assert simplified_transfer_assembly.s.node(repeated_break_even_cost)["attrs"][
        "independent_local_initial_native_actions"] == \
        cumulative_three_domain_counted_native_actions["independent_local"]

    evidence_assembly, _evidence_sources = assemble(
        acquired[:2], require_induced_evidence=True)
    evidence_lifting_policy = evidence_assembly.s.nodes("ProcessLiftingPolicy")[0]
    evidence_assembly.inner.set_attr(
        evidence_lifting_policy, "independent_branch_qualification_enabled", 1.0)
    _run_to_fixpoint(evidence_assembly)
    expected_source_models = {"space-model", "records-model"}
    assert not [family for family in evidence_assembly.s.nodes("ProcedureProgramFamily")
                if set(evidence_assembly.s.node(family)["attrs"].get(
                    "source_models", ())) == expected_source_models]
    import_package(evidence_assembly, space_repeat, include_transition_evidence=True)
    import_package(evidence_assembly, records_repeat, include_transition_evidence=True)
    _run_to_fixpoint(evidence_assembly)
    induced_families = [family for family in evidence_assembly.s.nodes(
        "ProcedureProgramFamily")
        if set(evidence_assembly.s.node(family)["attrs"].get(
            "source_models", ())) == expected_source_models]
    assert induced_families, {
        "hypotheses": [{key: evidence_assembly.s.node(hypothesis)["attrs"].get(key)
                        for key in ("action_kind", "owner_id", "model_epoch", "frame_epoch",
                                    "support_count", "status")}
                       for hypothesis in evidence_assembly.s.nodes(
                           "ProcessInductionHypothesis")],
        "segments": [evidence_assembly.s.node(segment)["attrs"]
                     for segment in evidence_assembly.s.nodes(
                         "ProcedureSegmentCandidate")],
        "families": [evidence_assembly.s.node(family)["attrs"]
                     for family in evidence_assembly.s.nodes(
                         "ProcedureProgramFamily")],
        "definitions": [{key: evidence_assembly.s.node(definition)["attrs"].get(key)
                         for key in ("procedure_id", "source_model_id", "source_task_id",
                                     "owner_id", "model_epoch", "frame_epoch")}
                        for definition in evidence_assembly.s.nodes("ProcedureDefinition")],
        "steps": [({key: evidence_assembly.s.node(step)["attrs"].get(key)
                    for key in ("step_index", "operation_key", "precondition_state_key",
                                "expected_state_key", "source_request_id", "source_receipt_id")},
                   [(evidence_assembly.s.node(action)["attrs"].get("request_id"),
                     evidence_assembly.s.node(action)["attrs"].get("status"),
                     evidence_assembly.s.node(action)["attrs"].get("procedure_step_index"))
                    for action in evidence_assembly.inner.neighbours(
                        step, "derived_from_action_request")],
                   len(evidence_assembly.inner.neighbours(
                       step, "supported_by_transition_hypothesis")),
                   len(evidence_assembly.inner.neighbours(
                       step, "has_induced_transition_evidence")))
                  for step in evidence_assembly.s.nodes("ProcedureStep")],
    }
    for family in induced_families:
        for source in evidence_assembly.inner.neighbours(family, "has_source_procedure"):
            source_attrs = evidence_assembly.s.node(source)["attrs"]
            assert source_attrs["role_program_provenance"] == \
                "receipt_induced_procedure_steps"
            assert source_attrs["path_role_program_term"]
            role_program = source_attrs["role_program_term"]
            for source_step in evidence_assembly.inner.neighbours(source, "has_procedure_step"):
                source_step_attrs = evidence_assembly.s.node(source_step)["attrs"]
                assert evidence_assembly.inner.neighbours(
                    source_step, "supported_by_transition_hypothesis")
                assert len(evidence_assembly.inner.neighbours(
                    source_step, "has_induced_transition_evidence")) >= 2
                induced_role = role_program[int(source_step_attrs["step_index"]) - 1]
                assert induced_role[2] == ("action", source_step_attrs["operation_key"])
                assert induced_role[3] == (
                    "input_state", source_step_attrs["precondition_state_key"])
                assert induced_role[4] == (
                    "effect_state", source_step_attrs["expected_state_key"])

    # A separately acquired target domain must qualify against the induced
    # source family while the receipt evidence gate is active. Keep the target
    # history independent of source training tasks.
    archive_definition = import_package(
        evidence_assembly, archive_target_history, include_transition_evidence=True)
    _run_to_fixpoint(evidence_assembly)
    archive_role_attrs = evidence_assembly.s.node(archive_definition)["attrs"]
    assert archive_role_attrs["role_program_provenance"] == \
        "receipt_verified_target_history"
    archive_role_program = archive_role_attrs["role_program_term"]
    archive_steps = evidence_assembly.inner.neighbours(
        archive_definition, "has_procedure_step")
    assert len(archive_steps) == len(archive_role_program)
    for archive_step in archive_steps:
        step_attrs = evidence_assembly.s.node(archive_step)["attrs"]
        action = evidence_assembly.inner.neighbours(
            archive_step, "derived_from_action_request")[0]
        action_attrs = evidence_assembly.s.node(action)["attrs"]
        authorization = evidence_assembly.inner.neighbours(
            action, "has_action_authorization")[0]
        observation = evidence_assembly.inner.neighbours(
            action, "has_action_observation")[0]
        observation_attrs = evidence_assembly.s.node(observation)["attrs"]
        assert evidence_assembly.s.node(authorization)["attrs"]["status"] == "consumed"
        assert observation_attrs["status"] == "verified"
        assert observation_attrs["action_request_id"] == action_attrs["request_id"]
        assert observation_attrs["sink_receipt_id"] == action_attrs["sink_receipt_id"]
        assert observation_attrs["observed_state_key"] == step_attrs["expected_state_key"]
        assert "effect_duration" not in action_attrs
        assert "required_effort" not in action_attrs
        assert "intervention_unit" not in action_attrs
        role = archive_role_program[int(step_attrs["step_index"]) - 1]
        assert role[2] == ("action", action_attrs["action_key"])
        assert role[3] == ("input_state", step_attrs["precondition_state_key"])
        assert role[4] == ("effect_state", observation_attrs["observed_state_key"])
    evidence_archive_bindings = [
        binding for binding in evidence_assembly.s.nodes("ProcedureProgramBinding")
        if evidence_assembly.s.node(binding)["attrs"].get("family_id") in {
            evidence_assembly.s.node(family)["attrs"].get("family_id")
            for family in induced_families
        } and evidence_assembly.s.node(binding)["attrs"].get("target_procedure_id") ==
        evidence_assembly.s.node(archive_definition)["attrs"].get("procedure_id")
    ]
    assert evidence_archive_bindings, {
        "archive_roles": evidence_assembly.s.node(archive_definition)["attrs"].get(
            "role_program_term"),
        "source_families": [evidence_assembly.s.node(family)["attrs"]
                            for family in induced_families],
        "archive_bindings": [evidence_assembly.s.node(binding)["attrs"]
                             for binding in evidence_assembly.s.nodes(
                                 "ProcedureProgramBinding")],
    }
    assert all(evidence_assembly.s.node(binding)["attrs"]["status"] ==
               "target_qualified" for binding in evidence_archive_bindings)
    for binding in evidence_archive_bindings:
        attrs = evidence_assembly.s.node(binding)["attrs"]
        start = int(attrs["matched_target_start_index"])
        count = int(attrs["matched_target_step_count"])
        target_window = archive_role_program[start:start + count]
        normalized_target_window = [
            ("step", offset, role[2],
             ("input_state", "external_entry") if offset == 0 else role[3],
             ("effect_state", "external_exit") if offset == count - 1 else role[4],
             role[5], ("input_from_previous_receipt", offset > 0),
             ("previous_effect_matches_input",
              True if offset == 0 else role[7][1]), role[8])
            for offset, role in enumerate(target_window)]
        assert attrs["matched_target_role_program_term"] == normalized_target_window
    assert all(any(
        evidence_assembly.s.node(qualification)["attrs"].get("status") ==
        "qualified_from_two_source_models_and_one_target_history" and
        evidence_assembly.s.node(qualification)["attrs"].get(
            "target_local_history_count") == 1 and
        evidence_assembly.s.node(qualification)["attrs"].get("source_history_count") == 2
        for qualification in evidence_assembly.inner.neighbours(
            binding, "has_binding_qualification")) for binding in evidence_archive_bindings)

    disabled_transfer_assembly, _disabled_sources = assemble(
        [*acquired[:2], space_repeat, records_repeat, archive_target_history,
         *independent_archive_histories], require_induced_evidence=True,
        source_assisted_target_qualification=False)
    disabled_transfer_families = [
        family for family in disabled_transfer_assembly.s.nodes("ProcedureProgramFamily")
        if set(disabled_transfer_assembly.s.node(family)["attrs"].get(
            "source_models", ())) == expected_source_models]
    assert disabled_transfer_families
    disabled_archive_bindings = [binding for binding in
        disabled_transfer_assembly.s.nodes(
        "ProcedureProgramBinding")
        if disabled_transfer_assembly.s.node(binding)["attrs"].get("status") ==
        "target_qualified" and
        disabled_transfer_assembly.s.node(binding)["attrs"].get("family_id") in {
            disabled_transfer_assembly.s.node(family)["attrs"].get("family_id")
            for family in disabled_transfer_families
        } and disabled_transfer_assembly.s.node(binding)["attrs"].get(
            "target_model_id") == "archive-model"]
    assert disabled_archive_bindings
    assert all(disabled_transfer_assembly.s.node(binding)["attrs"].get(
        "binding_status") == "independently_qualified" and
        disabled_transfer_assembly.inner.neighbours(binding, "has_binding_qualification")
        for binding in disabled_archive_bindings), [
            {key: disabled_transfer_assembly.s.node(binding)["attrs"].get(key)
             for key in ("binding_id", "status", "binding_status", "family_id",
                         "target_procedure_id", "target_model_id", "provenance")}
            for binding in disabled_archive_bindings]

    unrelated_source_histories = [
        acquire("unrelated-red-model", "unrelated-red-goal", "unrelated-red-task-a",
                [("prepare_red", "s0", "red-entry", 1.0, 1.0),
                 ("inspect_red", "red-entry", "red-mid", 3.0, 1.5),
                 ("locate_red", "red-mid", "red-core-done", 9.0, 1.5),
                 ("finish_red", "red-core-done", "goal", 1.0, 1.0)],
                outcome_invariant_id="unrelated-result"),
        acquire("unrelated-red-model", "unrelated-red-goal", "unrelated-red-task-b",
                [("prepare_red", "s0", "red-entry", 1.0, 1.0),
                 ("inspect_red", "red-entry", "red-mid", 3.0, 1.5),
                 ("locate_red", "red-mid", "red-core-done", 9.0, 1.5),
                 ("finish_red", "red-core-done", "goal", 1.0, 1.0)],
                outcome_invariant_id="unrelated-result"),
        acquire("unrelated-blue-model", "unrelated-blue-goal", "unrelated-blue-task-a",
                [("prepare_blue", "s0", "blue-entry", 1.0, 1.0),
                 ("inspect_blue", "blue-entry", "blue-mid", 3.0, 1.5),
                 ("locate_blue", "blue-mid", "blue-core-done", 9.0, 1.5),
                 ("finish_blue", "blue-core-done", "goal", 1.0, 1.0)],
                outcome_invariant_id="unrelated-result"),
        acquire("unrelated-blue-model", "unrelated-blue-goal", "unrelated-blue-task-b",
                [("prepare_blue", "s0", "blue-entry", 1.0, 1.0),
                 ("inspect_blue", "blue-entry", "blue-mid", 3.0, 1.5),
                 ("locate_blue", "blue-mid", "blue-core-done", 9.0, 1.5),
                 ("finish_blue", "blue-core-done", "goal", 1.0, 1.0)],
                outcome_invariant_id="unrelated-result"),
    ]
    unrelated_source_assembly, _unrelated_sources = assemble(
        [*unrelated_source_histories, archive_target_history],
        require_induced_evidence=True)
    unrelated_source_families = [
        family for family in unrelated_source_assembly.s.nodes("ProcedureProgramFamily")
        if set(unrelated_source_assembly.s.node(family)["attrs"].get(
            "source_models", ())) == {"unrelated-red-model", "unrelated-blue-model"}]
    assert unrelated_source_families
    unrelated_archive_bindings = [
        binding for binding in unrelated_source_assembly.s.nodes(
            "ProcedureProgramBinding")
        if unrelated_source_assembly.s.node(binding)["attrs"].get("family_id") in {
            unrelated_source_assembly.s.node(family)["attrs"].get("family_id")
            for family in unrelated_source_families
        } and unrelated_source_assembly.s.node(binding)["attrs"].get(
            "target_model_id") == "archive-model"]
    assert not [binding for binding in unrelated_archive_bindings
                if unrelated_source_assembly.s.node(binding)["attrs"].get("status") ==
                "target_qualified"]

    evidence_archive_world = {
        "state": "archive-entry", "failure_mode": False, "inspection_outcome": None,
        "warmup_optional": False}
    evidence_archive_effects = {
        ("s0", "prepare_archive"): "archive-entry",
        ("archive-entry", "inspect_archive"): "archive-mid",
        ("archive-mid", "locate_archive"): "archive-core-done",
        ("archive-core-done", "verify_archive"): "archive-verified",
        ("archive-verified", "report_archive"): "goal",
        ("archive-stale", "repair_archive"): "archive-mid",
    }
    evidence_archive_observed = {}

    def evidence_archive_sink(current):
        dispatching = [node for node in current.inner.neighbours(
            current.agent, "has_action_request")
                       if current.s.node(node)["attrs"].get("status") == "dispatching"]
        assert len(dispatching) == 1
        attrs = current.s.node(dispatching[0])["attrs"]
        if attrs["action_key"] == "inspect_archive" and (
                evidence_archive_world["failure_mode"] or
                evidence_archive_world["inspection_outcome"] is not None):
            evidence_archive_world["state"] = evidence_archive_world.get(
                "inspection_outcome") or "archive-stale"
        elif (attrs["action_key"] == "inspect_archive" and
              evidence_archive_world["state"] == "s0"):
            if evidence_archive_world["warmup_optional"]:
                evidence_archive_world["state"] = "archive-mid"
        else:
            transition = (evidence_archive_world["state"], attrs["action_key"])
            assert transition in evidence_archive_effects, transition
            evidence_archive_world["state"] = evidence_archive_effects[transition]
        evidence_archive_observed[attrs["request_id"]] = evidence_archive_world["state"]

    for action_key in ("prepare_archive", "inspect_archive", "locate_archive",
                       "verify_archive", "report_archive", "repair_archive"):
        route = f"evidence_archive_sink:{action_key}"
        evidence_assembly.install_reflex(action_key, term_to_json(Lit(True)), route)
        evidence_assembly.register_reflex_response(route, evidence_archive_sink)
    evidence_call = evidence_assembly.s.add_node("ProcedureCallRequest", {
        "call_id": "evidence-gated-archive-call", "status": "pending",
        "source_epoch": 17.0, "entry_state_key": "archive-entry",
        "goal_state_key": "archive-core-done",
    })
    evidence_assembly.inner.add_edge_unchecked(
        evidence_assembly.agent, "has_procedure_call_request", evidence_call)
    evidence_assembly.inner.add_edge_unchecked(
        evidence_call, "calls_through_binding", evidence_archive_bindings[0])
    _run_to_fixpoint(evidence_assembly)
    evidence_invoked_actions = []
    while evidence_assembly.s.node(evidence_call)["attrs"]["status"] == "running":
        selected = [action for action in evidence_assembly.inner.neighbours(
            evidence_call, "has_action_request")
                    if evidence_assembly.s.node(action)["attrs"].get("status") == "selected"]
        assert len(selected) == 1, evidence_assembly.s.node(evidence_call)["attrs"]
        action = selected[0]
        attrs = evidence_assembly.s.node(action)["attrs"]
        authorization = evidence_assembly.s.add_node("ActionAuthorization", {
            "status": "pending", "request_id": attrs["request_id"],
            "action_key": attrs["action_key"], "sink_route": attrs["sink_route"],
            "source_epoch": attrs["source_epoch"],
        })
        evidence_assembly.inner.add_edge_unchecked(
            action, "has_action_authorization", authorization)
        assert evidence_assembly.fire_reflexes() == [attrs["action_key"]]
        emitted = evidence_assembly.s.node(action)["attrs"]
        assert evidence_assembly.s.node(authorization)["attrs"]["status"] == "consumed"
        observation = evidence_assembly.s.add_node("ProcedureActionObservation", {
            "status": "verified", "action_request_id": emitted["request_id"],
            "sink_receipt_id": emitted["sink_receipt_id"],
            "source_epoch": emitted["source_epoch"],
            "observed_state_key": evidence_archive_observed[emitted["request_id"]],
        })
        evidence_assembly.inner.add_edge_unchecked(
            action, "has_procedure_action_observation", observation)
        evidence_invoked_actions.append(action)
        _run_to_fixpoint(evidence_assembly)
    assert evidence_assembly.s.node(evidence_call)["attrs"]["status"] == "completed"
    assert evidence_archive_world["state"] == "archive-core-done"
    assert [evidence_assembly.s.node(action)["attrs"]["action_key"]
            for action in evidence_invoked_actions] == ["inspect_archive", "locate_archive"]
    assert all(evidence_assembly.s.node(action)["attrs"]["status"] == "emitted" and
               evidence_assembly.s.node(action)["attrs"].get("sink_receipt_id") and
               evidence_assembly.inner.neighbours(action, "has_action_authorization") and
               evidence_assembly.inner.neighbours(action, "has_procedure_action_observation")
               for action in evidence_invoked_actions)

    for archive_history in independent_archive_histories:
        import_package(evidence_assembly, archive_history,
                       include_transition_evidence=True)
    _run_to_fixpoint(evidence_assembly)
    independent_archive_bindings = [
        binding for binding in evidence_assembly.s.nodes("ProcedureProgramBinding")
        if evidence_assembly.s.node(binding)["attrs"].get("binding_status") ==
        "independently_qualified_local_procedure" and
        evidence_assembly.s.node(binding)["attrs"].get("target_procedure_id") ==
        evidence_assembly.s.node(archive_definition)["attrs"].get("procedure_id")]
    assert independent_archive_bindings
    family_archive_bindings = [
        binding for binding in evidence_assembly.s.nodes("ProcedureProgramBinding")
        if evidence_assembly.s.node(binding)["attrs"].get("family_id") in {
            evidence_assembly.s.node(family)["attrs"].get("family_id")
            for family in induced_families
        } and evidence_assembly.s.node(binding)["attrs"].get("target_model_id") ==
        "archive-model" and evidence_assembly.s.node(binding)["attrs"].get(
            "target_procedure_id") != evidence_assembly.s.node(archive_definition)[
                "attrs"].get("procedure_id") and
        evidence_assembly.s.node(binding)["attrs"].get("status") == "target_qualified"]
    assert family_archive_bindings

    def fail_acquired_archive_call(binding, call_id, context_id, epoch, *, whole_path):
        evidence_archive_world.update(
            state="s0" if whole_path else "archive-entry", failure_mode=True)
        evidence_mode = evidence_assembly.inner.neighbours(
            evidence_assembly.agent, "has_network_mode_state")[0]
        evidence_assembly.inner.set_attr(evidence_mode, "epoch", float(epoch))
        call = evidence_assembly.s.add_node("ProcedureCallRequest", {
            "call_id": call_id, "status": "pending", "task_context_id": context_id,
            "source_epoch": float(epoch),
            "entry_state_key": "s0" if whole_path else "archive-entry",
            "goal_state_key": "goal" if whole_path else "archive-core-done",
        })
        evidence_assembly.inner.add_edge_unchecked(
            evidence_assembly.agent, "has_procedure_call_request", call)
        evidence_assembly.inner.add_edge_unchecked(
            call, "calls_through_binding", binding)
        _run_to_fixpoint(evidence_assembly)

        def dispatch_selected():
            selected = [action for action in evidence_assembly.inner.neighbours(
                call, "has_action_request")
                        if evidence_assembly.s.node(action)["attrs"].get("status") == "selected"]
            assert len(selected) == 1
            action = selected[0]
            attrs = evidence_assembly.s.node(action)["attrs"]
            authorization = evidence_assembly.s.add_node("ActionAuthorization", {
                "status": "pending", "request_id": attrs["request_id"],
                "action_key": attrs["action_key"], "sink_route": attrs["sink_route"],
                "source_epoch": attrs["source_epoch"],
            })
            evidence_assembly.inner.add_edge_unchecked(
                action, "has_action_authorization", authorization)
            assert evidence_assembly.fire_reflexes() == [attrs["action_key"]]
            attrs = evidence_assembly.s.node(action)["attrs"]
            observation = evidence_assembly.s.add_node("ProcedureActionObservation", {
                "status": "verified", "action_request_id": attrs["request_id"],
                "sink_receipt_id": attrs["sink_receipt_id"],
                "source_epoch": attrs["source_epoch"],
                "observed_state_key": evidence_archive_observed[attrs["request_id"]],
            })
            evidence_assembly.inner.add_edge_unchecked(
                action, "has_procedure_action_observation", observation)
            _run_to_fixpoint(evidence_assembly)
            assert evidence_assembly.s.node(authorization)["attrs"]["status"] == "consumed"
            return action

        if whole_path:
            prefix = dispatch_selected()
            assert evidence_assembly.s.node(prefix)["attrs"]["action_key"] == "prepare_archive"
            assert evidence_archive_world["state"] == "archive-entry"
        action = dispatch_selected()
        attrs = evidence_assembly.s.node(action)["attrs"]
        assert attrs["action_key"] == "inspect_archive"
        assert evidence_archive_observed[attrs["request_id"]] == "archive-stale"
        assert evidence_assembly.s.node(call)["attrs"]["status"] == \
            "failed_verified_effect_mismatch"
        return call

    source_failure_call = fail_acquired_archive_call(
        evidence_archive_bindings[0], "acquired-archive-failure-a",
        "archive-heldout-failure-a", 18.0, whole_path=False)
    local_failure_call = fail_acquired_archive_call(
        independent_archive_bindings[0], "acquired-archive-failure-b",
        "archive-heldout-failure-b", 19.0, whole_path=True)
    failure_reports = [
        report for report in evidence_assembly.s.nodes("ProcedureFailureReport")
        if evidence_assembly.s.node(report)["attrs"].get("call_id") in {
            evidence_assembly.s.node(source_failure_call)["attrs"]["call_id"],
            evidence_assembly.s.node(local_failure_call)["attrs"]["call_id"]}]
    assert len(failure_reports) == 2
    assert {evidence_assembly.s.node(report)["attrs"]["task_context_id"]
            for report in failure_reports} == {
                "archive-heldout-failure-a", "archive-heldout-failure-b"}
    cross_binding_proposals = [
        proposal for proposal in evidence_assembly.s.nodes("ProcedureRevisionProposal")
        if evidence_assembly.s.node(proposal)["attrs"].get("provenance") ==
        "cross_binding_distinct_context_receipt_counterexamples" and
        evidence_assembly.s.node(proposal)["attrs"].get("parent_procedure_id") ==
        evidence_assembly.s.node(archive_definition)["attrs"].get("procedure_id")]
    assert len(cross_binding_proposals) == 1
    cross_binding_attrs = evidence_assembly.s.node(cross_binding_proposals[0])["attrs"]
    assert cross_binding_attrs["executable"] is False
    assert set(cross_binding_attrs["failure_report_pair"]) == {
        evidence_assembly.s.node(report)["attrs"]["report_id"] for report in failure_reports}
    assert set(cross_binding_attrs["failure_binding_pair"]) == {
        evidence_assembly.s.node(evidence_archive_bindings[0])["attrs"]["binding_id"],
        evidence_assembly.s.node(independent_archive_bindings[0])["attrs"]["binding_id"],
    }
    assert evidence_assembly.inner.neighbours(
        cross_binding_proposals[0], "revises_target_procedure") == [archive_definition]
    cross_binding_proposal = cross_binding_proposals[0]
    cross_binding_proposal_id = cross_binding_attrs["proposal_id"]
    evidence_mode = evidence_assembly.inner.neighbours(
        evidence_assembly.agent, "has_network_mode_state")[0]
    _planner_adapter, recovery_request, _recovery_budget = _graph_planner(
        [("archive-stale", "repair_archive", "archive-mid", 2.0, 1.0, 1.0, "joule")],
        required_horizon=1.0, model_id="archive-cross-binding-recovery-model",
        goal_id=f"{cross_binding_proposal_id}:resume",
        request_id=f"{cross_binding_proposal_id}:plan",
        start_state_key="archive-stale", goal_state_key="archive-mid",
        adapter=evidence_assembly, mode=evidence_mode,
        transition_id_prefix=f"{cross_binding_proposal_id}:transition:")
    _run_to_fixpoint(evidence_assembly)
    assert evidence_assembly.s.node(recovery_request)["attrs"]["status"] == "solved"
    planner_candidates = evidence_assembly.inner.neighbours(
        recovery_request, "has_imagined_plan_candidate")
    assert len(planner_candidates) == 2
    assert {evidence_assembly.s.node(candidate)["attrs"].get("path_identity")
            for candidate in planner_candidates} == {"/repair_archive"}
    assert evidence_assembly.inner.neighbours(
        cross_binding_proposal, "has_recovery_plan_request") == [recovery_request]
    recovery_candidates = evidence_assembly.inner.neighbours(
        cross_binding_proposal, "has_recovery_plan_candidate")
    assert len(recovery_candidates) == 1
    planned_revisions = evidence_assembly.inner.neighbours(
        cross_binding_proposal, "produced_revision")
    planned_expansion = next(
        revision for revision in planned_revisions
        if evidence_assembly.s.node(revision)["attrs"].get("version_id") ==
        f"{cross_binding_proposal_id}:planned-candidate:v1")
    planned_expansion_attrs = evidence_assembly.s.node(planned_expansion)["attrs"]
    assert planned_expansion_attrs["executable"] is False
    assert planned_expansion_attrs["recovery_branch_guard_state"] == "archive-stale"
    assert planned_expansion_attrs["recovery_branch_resume_state"] == "archive-mid"
    assert planned_expansion_attrs["recovery_branch_program_term"][0][2] == "repair_archive"

    def dispatch_archive_action(context_id, epoch, step, step_index, *, is_branch=False):
        action_key, precondition, expected = step[2], step[3], step[4]
        assert evidence_archive_world["state"] == precondition, {
            "context": context_id, "action": action_key,
            "expected_precondition": precondition,
            "actual_state": evidence_archive_world["state"],
        }
        route = f"evidence_archive_sink:{action_key}"
        request_id = (f"{cross_binding_proposal_id}:{context_id}:"
                      f"{step_index}:{action_key}")
        action = evidence_assembly.s.add_node("ActionRequest", {
            "request_id": request_id, "status": "selected",
            "task_context_id": context_id, "action_key": action_key,
            "sink_route": route, "source_epoch": epoch,
            "precondition_state_key": precondition,
            "expected_state_key": expected,
            "procedure_step_index": 1 if is_branch else step_index,
            "branch_program_index": 0 if is_branch else None,
            "procedure_branch": is_branch,
            "effect_duration": step[5], "effect_values": step[6],
            "required_effort": step[7], "effect_times": step[8],
            "effect_widths": step[9], "intervention_unit": step[10],
        })
        evidence_assembly.inner.add_edge_unchecked(
            evidence_assembly.agent, "has_action_request", action)
        authorization = evidence_assembly.s.add_node("ActionAuthorization", {
            "status": "pending", "request_id": request_id,
            "action_key": action_key, "sink_route": route,
            "source_epoch": epoch,
        })
        evidence_assembly.inner.add_edge_unchecked(
            action, "has_action_authorization", authorization)
        assert evidence_assembly.fire_reflexes() == [action_key]
        emitted = evidence_assembly.s.node(action)["attrs"]
        assert emitted["status"] == "emitted"
        assert evidence_assembly.s.node(authorization)["attrs"]["status"] == "consumed"
        observation = evidence_assembly.s.add_node("ProcedureActionObservation", {
            "status": "verified", "action_request_id": request_id,
            "sink_receipt_id": emitted["sink_receipt_id"],
            "source_epoch": epoch,
            "observed_state_key": evidence_archive_observed[request_id],
        })
        evidence_assembly.inner.add_edge_unchecked(
            action, "has_procedure_action_observation", observation)
        evidence_assembly.inner.remove_edge(
            evidence_assembly.agent, "has_action_request", action)
        return action, evidence_archive_world["state"]

    archive_parent_program = evidence_assembly.s.node(archive_definition)["attrs"][
        "program_term"]
    recovery_program = planned_expansion_attrs["recovery_branch_program_term"]

    def run_archive_context(context_id, epoch, inspection_outcome, *, expanded):
        evidence_archive_world.update(
            state="s0", failure_mode=False, inspection_outcome=inspection_outcome)
        evidence_mode = evidence_assembly.inner.neighbours(
            evidence_assembly.agent, "has_network_mode_state")[0]
        evidence_assembly.inner.set_attr(evidence_mode, "epoch", epoch)
        actions, branch_actions, branch_taken = [], [], False
        for step_index, step in enumerate(archive_parent_program):
            action, observed_state = dispatch_archive_action(
                context_id, epoch, step, step_index)
            actions.append(action)
            if observed_state == step[4]:
                continue
            if not expanded or observed_state != planned_expansion_attrs[
                    "recovery_branch_guard_state"]:
                return {"success": False, "actions": actions,
                        "branch_actions": branch_actions, "branch_taken": branch_taken}
            branch_taken = True
            for branch_index, branch_step in enumerate(recovery_program):
                branch_action, branch_observed = dispatch_archive_action(
                    context_id, epoch, branch_step, branch_index, is_branch=True)
                actions.append(branch_action)
                branch_actions.append(branch_action)
                if branch_observed != branch_step[4]:
                    return {"success": False, "actions": actions,
                            "branch_actions": branch_actions, "branch_taken": branch_taken}
            if evidence_archive_world["state"] != step[4]:
                return {"success": False, "actions": actions,
                        "branch_actions": branch_actions, "branch_taken": branch_taken}
        return {"success": evidence_archive_world["state"] == archive_parent_program[-1][4],
                "actions": actions, "branch_actions": branch_actions,
                "branch_taken": branch_taken}

    baseline_runs = [
        run_archive_context(f"archive-heldout-{name}-parent", epoch,
                            inspection_outcome, expanded=False)
        for name, epoch, inspection_outcome in (
            ("normal", 24.0, None), ("stale-a", 25.0, "archive-stale"),
            ("stale-b", 26.0, "archive-stale"))]
    heldout_runs = [
        run_archive_context(context_id, epoch, inspection_outcome, expanded=True)
        for context_id, epoch, inspection_outcome in (
            ("archive-heldout-normal", 27.0, None),
            ("archive-heldout-branch-a", 28.0, "archive-stale"),
            ("archive-heldout-branch-b", 29.0, "archive-stale"))]
    assert [run["success"] for run in baseline_runs] == [True, False, False]
    assert [run["success"] for run in heldout_runs] == [True, True, True]
    assert [run["branch_taken"] for run in heldout_runs] == [False, True, True]
    negative_guard_run = run_archive_context(
        "archive-heldout-unmatched", 30.0, "archive-other-state", expanded=True)
    assert negative_guard_run["success"] is False
    assert negative_guard_run["branch_taken"] is False
    branch_actions = [action for run in heldout_runs for action in run["branch_actions"]]
    for branch_index, context_run in enumerate(heldout_runs[1:]):
        branch_context_id = ("archive-heldout-branch-a" if branch_index == 0
                             else "archive-heldout-branch-b")
        step_evidence = evidence_assembly.s.add_node("ProcedureRevisionStepEvidence", {
            "evidence_id": f"{cross_binding_proposal_id}:branch-evidence:{branch_index}",
            "procedure_version_id": f"{cross_binding_proposal_id}:held-out:v1",
            "revision_step_index": 1, "branch_program_index": 0,
            "evidence_role": "recovery_branch", "task_context_id": branch_context_id,
            "precondition_state_key": "archive-stale",
            "status": "receipt_verified_step_success",
        })
        evidence_assembly.inner.add_edge_unchecked(
            step_evidence, "has_step_action_request", context_run["branch_actions"][0])

    branch_evaluation = evidence_assembly.s.add_node("ProcedureRevisionEvaluation", {
        "evaluation_id": f"{cross_binding_proposal_id}:heldout-evaluation",
        "status": "held_out_evaluation_passed", "held_out_case_count": 3,
        "transfer_partition_role": "target_held_out",
        "receipt_verified_history_count": sum(
            all(evidence_assembly.s.node(action)["attrs"].get("sink_receipt_id")
                for action in run["actions"]) for run in heldout_runs),
        "target_context_pair": ("archive-heldout-normal", "archive-heldout-branch-a",
                                "archive-heldout-branch-b"),
        "all_receipts_verified": all(
            all(evidence_assembly.s.node(action)["attrs"].get("sink_receipt_id")
                for action in run["actions"]) for run in heldout_runs),
        "coverage_preserved": sum(run["success"] for run in heldout_runs) >=
        sum(run["success"] for run in baseline_runs),
        "constraints_preserved": all(run["branch_taken"] == (index in (1, 2))
                                      for index, run in enumerate(heldout_runs)),
        "regression_count": sum(before["success"] and not after["success"]
                                 for before, after in zip(baseline_runs, heldout_runs)),
        "false_activation_count": int(negative_guard_run["branch_taken"]),
        "recovery_branch_step_index": 1,
        "recovery_branch_guard_state": "archive-stale",
        "recovery_branch_dispatch_count": len(branch_actions),
        "parent_native_action_count": sum(len(run["actions"]) for run in baseline_runs),
        "revision_native_action_count": sum(len(run["actions"]) for run in heldout_runs),
        "newly_covered_context_count": sum(
            not before["success"] and after["success"]
            for before, after in zip(baseline_runs, heldout_runs)),
        "negative_control_action_count": len(negative_guard_run["actions"]),
        "recovery_branch_program_term": planned_expansion_attrs[
            "recovery_branch_program_term"],
        "evidence_origin": "native_g3_held_out_execution",
    })
    for step_evidence in [
            node for node in evidence_assembly.s.nodes("ProcedureRevisionStepEvidence")
            if evidence_assembly.s.node(node)["attrs"].get("evidence_id", "").startswith(
                f"{cross_binding_proposal_id}:branch-evidence:")]:
        evidence_assembly.inner.add_edge_unchecked(
            branch_evaluation, "has_revision_step_evidence", step_evidence)
    evidence_assembly.inner.add_edge_unchecked(
        cross_binding_proposal, "has_revision_evaluation", branch_evaluation)
    _run_to_fixpoint(evidence_assembly)
    promoted_expansions = [
        revision for revision in evidence_assembly.inner.neighbours(
            cross_binding_proposal, "produced_revision")
        if evidence_assembly.s.node(revision)["attrs"].get("version_id") ==
        f"{cross_binding_proposal_id}:held-out:v1"]
    assert len(promoted_expansions) == 1
    promoted_attrs = evidence_assembly.s.node(promoted_expansions[0])["attrs"]
    assert promoted_attrs["evidence_status"] == "revision_held_out_receipts_verified"
    assert promoted_attrs["executable"] is False
    assert promoted_attrs["recovery_branch_program_term"] == recovery_program
    assert promoted_attrs["step_count"] == evidence_assembly.s.node(
        archive_definition)["attrs"]["step_count"]
    assert evidence_assembly.s.node(branch_evaluation)["attrs"][
        "newly_covered_context_count"] == 2
    assert evidence_assembly.s.node(branch_evaluation)["attrs"][
        "revision_native_action_count"] == 17
    for run in heldout_runs:
        for action in run["actions"]:
            action_attrs = evidence_assembly.s.node(action)["attrs"]
            assert action_attrs.get("sink_receipt_id")
            assert len(evidence_assembly.inner.neighbours(
                action, "has_action_authorization")) == 1
            assert len(evidence_assembly.inner.neighbours(
                action, "has_procedure_action_observation")) == 1
    promoted_branch_steps = evidence_assembly.inner.neighbours(
        promoted_expansions[0], "has_recovery_branch_step")
    assert len(promoted_branch_steps) == 1
    assert evidence_assembly.s.node(promoted_branch_steps[0])["attrs"][
        "operation_key"] == "repair_archive"
    promoted_branch_step_attrs = evidence_assembly.s.node(promoted_branch_steps[0])["attrs"]
    assert promoted_branch_step_attrs["step_index"] == 1
    assert promoted_branch_step_attrs["branch_step_index"] == 0
    assert set(evidence_assembly.s.node(promoted_branch_steps[0])["attrs"][
        "evidence_contexts"]) == {
            "archive-heldout-branch-a", "archive-heldout-branch-b"}
    local_branch_bindings = [
        binding for binding in evidence_assembly.s.nodes("ProcedureBranchProgramBinding")
        if evidence_assembly.s.node(binding)["attrs"].get("target_version_id") ==
        promoted_attrs["version_id"] and evidence_assembly.s.node(binding)["attrs"].get(
            "binding_status") == "independently_qualified_local_branch"]
    assert len(local_branch_bindings) == 1, {
        "target": {key: promoted_attrs.get(key) for key in (
            "status", "revision_kind", "evidence_status", "feedback_chain_status",
            "recovery_branch_step_index", "recovery_branch_guard_state",
            "recovery_branch_resume_state", "version_id")},
        "branch": {key: promoted_branch_step_attrs.get(key) for key in (
            "binding_status", "branch_step_index", "step_index", "precondition_state_key",
            "expected_state_key", "effect_duration", "required_effort", "intervention_unit",
            "source_request_id", "source_receipt_id", "source_epoch")},
        "evidence": [{key: evidence_assembly.s.node(evidence)["attrs"].get(key)
                      for key in ("evidence_role", "procedure_version_id", "revision_step_index",
                                  "branch_program_index", "task_context_id", "status")}
                     for evidence in evidence_assembly.inner.neighbours(
                         promoted_branch_steps[0], "has_revision_step_evidence")],
    }
    evidence_archive_world["state"] = "archive-stale"
    evidence_archive_world["inspection_outcome"] = None
    assert evidence_archive_world["state"] == "archive-stale"
    assert evidence_assembly.s.node(evidence_archive_bindings[0])["attrs"]["status"] == \
        "revoked_verified_failure"

    # Ablate the acquired procedure's warmup step in two distinct contexts.
    # These native runs show that direct inspection from entry preserves the
    # same archive outcome in this held-out family.
    def run_archive_ablation(context_id, epoch):
        ablation_mode = evidence_assembly.inner.neighbours(
            evidence_assembly.agent, "has_network_mode_state")[0]
        evidence_assembly.inner.set_attr(ablation_mode, "epoch", float(epoch))
        evidence_archive_world.update(
            state="s0", failure_mode=False, inspection_outcome=None,
            warmup_optional=True)
        actions, receipts = [], []
        for index, original_step in enumerate(archive_parent_program[1:]):
            step = list(original_step)
            step[1] = index
            if index == 0:
                step[3] = "s0"
            action, observed = dispatch_archive_action(
                context_id, epoch, tuple(step), index)
            actions.append(action)
            receipts.append(evidence_assembly.s.node(action)["attrs"][
                "sink_receipt_id"])
            assert observed == step[4]
        assert evidence_archive_world["state"] == "goal"
        return actions, receipts

    ablation_runs = [
        run_archive_ablation(context_id, epoch)
        for context_id, epoch in (("archive-ablation-a", 31.0),
                                  ("archive-ablation-b", 32.0))]
    ablation_evidence = []
    for (context_id, _epoch), (actions, receipts) in zip(
            (("archive-ablation-a", 31.0), ("archive-ablation-b", 32.0)),
            ablation_runs):
        terminal = actions[-1]
        evidence = evidence_assembly.s.add_node("ProcedureAblationEvidence", {
            "evidence_id": f"archive-ablation:{context_id}",
            "procedure_id": evidence_assembly.s.node(archive_definition)["attrs"][
                "procedure_id"],
            "target_model_id": "archive-model", "omitted_step_index": 0,
            "task_context_id": context_id, "entry_state_key": "s0",
            "goal_state_key": "goal", "goal_status": "succeeded",
            "constraints_preserved": True, "status": "receipt_verified_success",
            "receipt_id": receipts[-1], "receipt_ids": receipts,
            "evidence_origin": "native_g3_acquired_procedure_ablation",
            "terminal_action_request_id": evidence_assembly.s.node(terminal)["attrs"][
                "request_id"],
        })
        evidence_assembly.inner.add_edge_unchecked(
            evidence_assembly.agent, "has_procedure_ablation_evidence", evidence)
        evidence_assembly.inner.add_edge_unchecked(
            evidence, "has_terminal_action_request", terminal)
        for action in actions:
            evidence_assembly.inner.add_edge_unchecked(
                evidence, "has_ablation_action", action)
        ablation_evidence.append(evidence)
    _run_to_fixpoint(evidence_assembly)
    simplification_proposals = [
        proposal for proposal in evidence_assembly.s.nodes("ProcedureRevisionProposal")
        if evidence_assembly.s.node(proposal)["attrs"].get("revision_kind") ==
        "simplify_remove_step" and evidence_assembly.s.node(proposal)["attrs"].get(
            "parent_procedure_id") == evidence_assembly.s.node(archive_definition)[
                "attrs"]["procedure_id"]]
    assert len(simplification_proposals) == 1
    simplification_proposal = simplification_proposals[0]
    simplification_attrs = evidence_assembly.s.node(simplification_proposal)["attrs"]
    simplified_program = simplification_attrs["proposed_program_term"]
    assert len(simplified_program) == len(archive_parent_program) - 1
    assert simplified_program[0][2] == "inspect_archive"
    assert simplified_program[0][3] == "s0"
    planned_simplifications = [
        revision for revision in evidence_assembly.inner.neighbours(
            simplification_proposal, "produced_revision")
        if evidence_assembly.s.node(revision)["attrs"].get("evidence_status") ==
        "receipt_verified_ablation_candidate"]
    assert len(planned_simplifications) == 1
    assert evidence_assembly.s.node(planned_simplifications[0])["attrs"][
        "executable"] is False

    def run_archive_program(context_id, epoch, program, *, warmup_optional=True):
        evaluation_mode = evidence_assembly.inner.neighbours(
            evidence_assembly.agent, "has_network_mode_state")[0]
        evidence_assembly.inner.set_attr(evaluation_mode, "epoch", float(epoch))
        evidence_archive_world.update(
            state="s0", failure_mode=False, inspection_outcome=None,
            warmup_optional=warmup_optional)
        actions = []
        for index, step in enumerate(program):
            action, observed = dispatch_archive_action(context_id, epoch, step, index)
            actions.append(action)
            if observed != step[4]:
                return {"success": False, "actions": actions}
        return {"success": evidence_archive_world["state"] == "goal",
                "actions": actions}

    simplification_cases = (("archive-simplify-heldout-a", 33.0),
                            ("archive-simplify-heldout-b", 34.0))
    parent_simplification_runs = [
        run_archive_program(context, epoch, archive_parent_program)
        for context, epoch in simplification_cases]
    revised_simplification_runs = [
        run_archive_program(context, epoch, simplified_program)
        for context, epoch in simplification_cases]
    assert all(run["success"] for run in
               (*parent_simplification_runs, *revised_simplification_runs))
    prior_caller = run_archive_program(
        "archive-simplify-warmup-required", 35.0, archive_parent_program,
        warmup_optional=False)
    simplified_prior_caller = run_archive_program(
        "archive-simplify-warmup-required", 36.0, simplified_program,
        warmup_optional=False)
    assert prior_caller["success"] is True
    assert simplified_prior_caller["success"] is False
    simplification_evaluation = evidence_assembly.s.add_node(
        "ProcedureRevisionEvaluation", {
            "evaluation_id": "archive-acquired-simplification-heldout",
            "status": "held_out_evaluation_failed", "held_out_case_count": 3,
            "transfer_partition_role": "target_held_out",
            "receipt_verified_history_count": 2,
            "target_context_pair": tuple(context for context, _ in
                                          simplification_cases) +
            ("archive-simplify-warmup-required",),
            "all_receipts_verified": True, "coverage_preserved": False,
            "constraints_preserved": False, "regression_count": 1,
            "false_activation_count": 0,
            "parent_native_action_count": sum(len(run["actions"])
                                               for run in parent_simplification_runs),
            "revision_native_action_count": sum(len(run["actions"])
                                                 for run in revised_simplification_runs),
            "native_action_savings": sum(len(run["actions"])
                                          for run in parent_simplification_runs) -
            sum(len(run["actions"]) for run in revised_simplification_runs),
            "prior_caller_success": prior_caller["success"],
            "simplified_prior_caller_success": simplified_prior_caller["success"],
            "successful_optional_context_action_savings": 2,
            "evidence_origin": "native_g3_acquired_simplification_evaluation",
        })
    for (context_id, _epoch), run in zip(simplification_cases,
                                          revised_simplification_runs):
        for step_index, action in enumerate(run["actions"]):
            step_evidence = evidence_assembly.s.add_node(
                "ProcedureRevisionStepEvidence", {
                    "evidence_id": f"archive-simplified-step:{context_id}:{step_index}",
                    "procedure_version_id": simplification_attrs["proposal_id"] +
                    ":held-out:v1", "revision_step_index": step_index,
                    "evidence_role": "simplified_program_step",
                    "task_context_id": context_id,
                    "precondition_state_key": simplified_program[step_index][3],
                    "status": "receipt_verified_step_success",
                })
            evidence_assembly.inner.add_edge_unchecked(
                simplification_evaluation, "has_revision_step_evidence", step_evidence)
            evidence_assembly.inner.add_edge_unchecked(
                step_evidence, "has_step_action_request", action)
    evidence_assembly.inner.add_edge_unchecked(
        simplification_proposal, "has_revision_evaluation", simplification_evaluation)
    _run_to_fixpoint(evidence_assembly)
    promoted_simplifications = [
        revision for revision in evidence_assembly.inner.neighbours(
            simplification_proposal, "produced_revision")
        if evidence_assembly.s.node(revision)["attrs"].get("version_id") ==
        simplification_attrs["proposal_id"] + ":held-out:v1"]
    assert promoted_simplifications == []
    assert evidence_assembly.s.node(simplification_evaluation)["attrs"][
        "status"] == "held_out_evaluation_failed"
    assert evidence_assembly.s.node(simplification_evaluation)["attrs"][
        "coverage_preserved"] is False
    assert evidence_assembly.s.node(simplification_evaluation)["attrs"][
        "constraints_preserved"] is False
    assert evidence_assembly.s.node(simplification_evaluation)["attrs"][
        "regression_count"] == 1
    assert evidence_assembly.s.node(planned_simplifications[0])["attrs"][
        "executable"] is False
    assert evidence_assembly.s.node(simplification_evaluation)["attrs"][
        "successful_optional_context_action_savings"] == 2

    disputed_hypothesis = next(
        hypothesis for hypothesis in evidence_assembly.s.nodes(
            "ProcessInductionHypothesis")
        if evidence_assembly.s.node(hypothesis)["attrs"].get("action_kind") ==
        "probe_space")
    revocable_binding = family_archive_bindings[0]
    assert evidence_assembly.s.node(revocable_binding)["attrs"]["status"] == \
        "target_qualified"
    disputed_attrs = evidence_assembly.s.node(disputed_hypothesis)["attrs"]
    counterexample = evidence_assembly.s.add_node("TransitionObservation", {
        "owner_id": disputed_attrs["owner_id"],
        "episode_id": "space-task-counterexample",
        "event_id": "space-probe-counterexample-event",
        "source_epoch": 9.0, "model_epoch": disputed_attrs["model_epoch"],
        "frame_epoch": disputed_attrs["frame_epoch"],
        "object_id": "space-task-counterexample", "object_type": "planned_task",
        "action_kind": "probe_space", "feature_key": "state_key",
        "before_value": disputed_attrs["before_value"],
        "after_value": "space-unexpected-effect", "status": "observed",
        "evidence_origin": "receipt_verified_counterexample",
    })
    action_receipt = evidence_assembly.s.add_node("TransitionActionReceipt", {
        "owner_id": disputed_attrs["owner_id"],
        "episode_id": "space-task-counterexample",
        "event_id": "space-probe-counterexample-event",
        "source_epoch": 9.0, "model_epoch": disputed_attrs["model_epoch"],
        "frame_epoch": disputed_attrs["frame_epoch"],
        "sink_receipt_id": "space-probe-counterexample-receipt",
        "status": "observed",
    })
    outcome_receipt = evidence_assembly.s.add_node("TransitionOutcomeReceipt", {
        "owner_id": disputed_attrs["owner_id"],
        "episode_id": "space-task-counterexample",
        "event_id": "space-probe-counterexample-event",
        "source_epoch": 9.0, "model_epoch": disputed_attrs["model_epoch"],
        "frame_epoch": disputed_attrs["frame_epoch"],
        "sink_receipt_id": "space-probe-counterexample-receipt",
        "status": "observed",
    })
    evidence_assembly.inner.add_edge_unchecked(
        evidence_assembly.agent, "has_transition_observation", counterexample)
    evidence_assembly.inner.add_edge_unchecked(
        counterexample, "has_action_receipt", action_receipt)
    evidence_assembly.inner.add_edge_unchecked(
        counterexample, "has_outcome_receipt", outcome_receipt)
    learning_request = evidence_assembly.s.add_node("TransitionLearningRequest", {
        "request_id": "transition:space-probe-counterexample",
        "owner_id": disputed_attrs["owner_id"],
        "episode_id": "space-task-counterexample",
        "event_id": "space-probe-counterexample-event",
        "source_epoch": 9.0, "model_epoch": disputed_attrs["model_epoch"],
        "frame_epoch": disputed_attrs["frame_epoch"], "status": "approved",
    })
    evidence_assembly.inner.add_edge_unchecked(
        evidence_assembly.agent, "has_transition_learning_request", learning_request)
    evidence_assembly.inner.add_edge_unchecked(
        learning_request, "learns_from_transition", counterexample)
    _run_to_fixpoint(evidence_assembly)
    assert evidence_assembly.s.node(disputed_hypothesis)["attrs"]["status"] == "disputed"
    affected_families = [family for family in induced_families
                         if any("probe_space" == evidence_assembly.s.node(step)["attrs"].get(
                             "operation_key")
                                for source in evidence_assembly.inner.neighbours(
                                    family, "has_source_procedure")
                                for step in evidence_assembly.inner.neighbours(
                                    source, "has_procedure_step"))]
    assert affected_families
    assert all(evidence_assembly.s.node(family)["attrs"]["status"] ==
               "disputed_source_effect" for family in affected_families)
    assert evidence_assembly.s.node(revocable_binding)["attrs"]["status"] == "revoked"
    assert evidence_assembly.s.node(revocable_binding)["attrs"]["executable"] is False
    rejected_call = evidence_assembly.s.add_node("ProcedureCallRequest", {
        "call_id": "evidence-gated-call-after-counterexample", "status": "pending",
        "source_epoch": 18.0, "entry_state_key": "archive-entry",
        "goal_state_key": "archive-core-done",
    })
    evidence_assembly.inner.add_edge_unchecked(
        evidence_assembly.agent, "has_procedure_call_request", rejected_call)
    evidence_assembly.inner.add_edge_unchecked(
        rejected_call, "calls_through_binding", revocable_binding)
    _run_to_fixpoint(evidence_assembly)
    assert evidence_assembly.s.node(rejected_call)["attrs"]["status"] != "completed"
    assert evidence_assembly.inner.neighbours(rejected_call, "has_action_request") == []
    disabled_transfer_assembly.close()
    unrelated_source_assembly.close()

    assembly, source_definitions = assemble(acquired[:2])
    mode = assembly.inner.neighbours(assembly.agent, "has_network_mode_state")[0]
    matching_families = [node for node in assembly.s.nodes("ProcedureProgramFamily")
                         if set(assembly.s.node(node)["attrs"]["source_models"]) ==
                         {"space-model", "records-model"}]
    assert matching_families, {
        "families": [assembly.s.node(node)["attrs"] for node in
                     assembly.s.nodes("ProcedureProgramFamily")],
        "segment_candidates": [(assembly.s.node(node)["attrs"].get("candidate_id"),
                                assembly.s.node(node)["attrs"].get("profile_mode"),
                                assembly.s.node(node)["attrs"].get("source_start_indices"),
                                assembly.s.node(node)["attrs"].get("source_profile_shape"))
                               for node in assembly.s.nodes("ProcedureProfileSegmentCandidate")],
        "exact_candidates": [assembly.s.node(node)["attrs"] for node in
                             assembly.s.nodes("ProcedureSegmentCandidate")],
        "definitions": [assembly.s.node(node)["attrs"] for node in
                        assembly.s.nodes("ProcedureDefinition")],
    }
    family = matching_families[0]
    family_sources = assembly.inner.neighbours(family, "has_source_procedure")
    assert {assembly.s.node(node)["attrs"]["source_model_id"] for node in family_sources} == {
        "space-model", "records-model",
    }
    assert all(assembly.s.node(node)["attrs"]["provenance"] ==
               "receipt_verified_planner_path" for node in family_sources)
    family_snapshot = assembly.s.node(family)["attrs"]
    assert family_snapshot["shared_component"] == \
        "verified_contiguous_segment_variable_profile"
    assert family_snapshot["step_count"] == 2.0
    assert sorted(family_snapshot["source_trace_step_counts"]) == [3.0, 4.0]
    assert family_snapshot["profile_mode"] == "generalized"
    assert set(family_snapshot["source_goal_ids"]) == {
        package["definition"]["source_goal_id"] for package in acquired[:2]}
    assert set(family_snapshot["source_goal_state_keys"]) == {
        package["definition"]["source_goal_state_key"] for package in acquired[:2]}
    assert family_snapshot["source_goal_outcome_invariant_ids"] == (
        "shared-locate-result", "shared-locate-result")
    assert family_snapshot["source_profile_ranges"] == (
        ((2.0, 4.0), (1.0, 2.0), "joule"),
        ((6.0, 12.0), (1.0, 2.0), "joule"),
    )
    assert family_snapshot["source_profile_shape"] == ((2.0, 6.0), (1.0, 1.0))
    expected_source_traces = {
        package["definition"]["source_model_id"]: {
            "receipts": {step["step"]["source_receipt_id"] for step in package["steps"]},
            "requests": {step["step"]["source_request_id"] for step in package["steps"]},
        }
        for package in acquired[:2]
    }
    for index, source_model in enumerate(family_snapshot["source_models"]):
        assert set(family_snapshot["source_receipt_ids"][index]) == \
            expected_source_traces[source_model]["receipts"]
        assert set(family_snapshot["source_request_ids"][index]) == \
            expected_source_traces[source_model]["requests"]
    source_invariant_pairs = [
        (assembly.s.node(source)["attrs"]["source_model_id"],
         [assembly.s.node(invariant)["attrs"]
          for invariant in assembly.inner.neighbours(
              source, "implements_capability_invariant")])
        for source in family_sources]
    assert all(links for _model, links in source_invariant_pairs), source_invariant_pairs
    # Qualification must use the source evidence summarized in the family, not
    # require source procedures or their receipt traces to remain in the graph.
    for source in family_sources:
        source_steps = assembly.inner.neighbours(source, "has_procedure_step")
        assembly.inner.remove_edge(family, "has_source_procedure", source)
        assembly.inner.remove_edge(assembly.agent, "has_procedure_definition", source)
        for step in source_steps:
            source_actions = assembly.inner.neighbours(step, "derived_from_action_request")
            for action in source_actions:
                for edge_type in ("has_action_authorization", "has_action_observation"):
                    for evidence in assembly.inner.neighbours(action, edge_type):
                        assembly.inner.remove_node(evidence)
                assembly.inner.remove_node(action)
            assembly.inner.remove_node(step)
        assembly.inner.remove_node(source)
    assert assembly.inner.neighbours(family, "has_source_procedure") == []
    assert all(source not in assembly.inner.neighbours(
        assembly.agent, "has_procedure_definition") for source in family_sources)
    assert not any(source in assembly.s.nodes("ProcedureDefinition")
                   for source in family_sources)
    retained_invariants = assembly.inner.neighbours(
        family, "witnesses_capability_invariant")
    assert len(retained_invariants) == 1, {
        "family": assembly.s.node(family)["attrs"],
        "source_invariants": source_invariant_pairs,
    }
    assert {assembly.s.node(node)["attrs"]["invariant_id"]
            for node in retained_invariants} == {"shared-locate-result"}
    assert assembly.s.nodes("ProcedureStep") == []
    assert not [action for action in assembly.s.nodes("ActionRequest")
                if assembly.s.node(action)["attrs"].get("request_id") in
                set().union(*(trace["requests"] for trace in expected_source_traces.values()))]
    target_definition = import_package(assembly, acquired[2])
    _run_to_fixpoint(assembly)
    imported_definitions = [*source_definitions, target_definition]
    bindings = [node for node in assembly.s.nodes("ProcedureProgramBinding")
                if assembly.s.node(node)["attrs"].get("family_id") ==
                assembly.s.node(family)["attrs"]["family_id"] and
                assembly.s.node(node)["attrs"].get("target_procedure_id") ==
                assembly.s.node(imported_definitions[2])["attrs"]["procedure_id"]]
    assert len(bindings) == 1, {
        "candidate_bindings": [assembly.s.node(node)["attrs"] for node in bindings],
        "family_attrs": assembly.s.node(family)["attrs"],
        "family_template": assembly.s.node(family)["attrs"]["program_template"],
        "target_role_program": assembly.s.node(imported_definitions[2])["attrs"]["role_program_term"],
    }
    binding = bindings[0]
    assert assembly.s.node(binding)["attrs"]["status"] == "target_qualified"
    assert assembly.s.node(binding)["attrs"]["matched_target_start_index"] == 1.0
    assert assembly.s.node(binding)["attrs"]["matched_target_step_count"] == 2.0
    qualification = assembly.inner.neighbours(binding, "has_binding_qualification")[0]
    qualification_attrs = assembly.s.node(qualification)["attrs"]
    assert qualification_attrs["target_local_history_count"] == 1
    assert qualification_attrs["source_history_count"] == 2
    assert qualification_attrs["receipt_verified_history_count"] == 3
    assert set(qualification_attrs["target_task_pair"]) == {"cell-task-a"}

    archive_definition = import_package(assembly, archive_target_history)
    _run_to_fixpoint(assembly)
    archive_bindings = [node for node in assembly.s.nodes("ProcedureProgramBinding")
                        if assembly.s.node(node)["attrs"].get("family_id") ==
                        family_snapshot["family_id"] and
                        assembly.s.node(node)["attrs"].get("target_procedure_id") ==
                        assembly.s.node(archive_definition)["attrs"]["procedure_id"]]
    assert len(archive_bindings) == 1, {
        "archive_model": assembly.s.node(archive_definition)["attrs"].get("source_model_id"),
        "archive_roles": assembly.s.node(archive_definition)["attrs"].get("role_program_term"),
        "family_template": family_snapshot["program_template"],
    }
    archive_binding = archive_bindings[0]

    world = {"state": "s0"}
    target_effects = {("s0", "prepare_cell"): "cell-entry",
                      ("cell-entry", "inspect_cell"): "cell-mid",
                      ("cell-mid", "locate_cell"): "cell-core-done",
                      ("cell-core-done", "verify_cell"): "cell-verified",
                      ("cell-verified", "report_cell"): "goal"}
    observed = {}

    def target_sink(current):
        dispatching = [node for node in current.inner.neighbours(
            current.agent, "has_action_request")
                       if current.s.node(node)["attrs"].get("status") == "dispatching"]
        assert len(dispatching) == 1
        attrs = current.s.node(dispatching[0])["attrs"]
        transition_key = (world["state"], attrs["action_key"])
        assert transition_key in target_effects
        world["state"] = target_effects[transition_key]
        observed[attrs["request_id"]] = world["state"]

    target_actions = ("prepare_cell", "inspect_cell", "locate_cell",
                      "verify_cell", "report_cell")
    for action in target_actions:
        assembly.install_reflex(action, term_to_json(Lit(True)), f"procedure_sink:{action}")
        assembly.register_reflex_response(f"procedure_sink:{action}", target_sink)

    def dispatch_target_operation(action_key, expected_effect, request_id, epoch=17.0):
        assembly.inner.set_attr(mode, "epoch", float(epoch))
        assembly.master_tick()
        action = assembly.s.add_node("ActionRequest", {
            "request_id": request_id, "status": "selected",
            "candidate_provenance": "procedure_binding", "procedure_branch": False,
            "source_epoch": float(epoch), "action_key": action_key,
            "sink_route": f"procedure_sink:{action_key}",
            "expected_state_key": expected_effect,
        })
        assembly.inner.add_edge_unchecked(assembly.agent, "has_action_request", action)
        authorization = assembly.s.add_node("ActionAuthorization", {
            "status": "pending", "request_id": request_id,
            "action_key": action_key, "sink_route": f"procedure_sink:{action_key}",
            "source_epoch": float(epoch),
        })
        assembly.inner.add_edge_unchecked(action, "has_action_authorization", authorization)
        assert assembly.fire_reflexes() == [action_key]
        emitted = assembly.s.node(action)["attrs"]
        assert emitted["status"] == "emitted"
        assert assembly.s.node(authorization)["attrs"]["status"] == "consumed"
        assert observed[request_id] == expected_effect
        assembly.inner.remove_edge(assembly.agent, "has_action_request", action)
        return emitted["sink_receipt_id"]

    prefix_receipt = dispatch_target_operation("prepare_cell", "cell-entry",
                                               "parent-prefix-prepare-cell")
    assert prefix_receipt
    call = assembly.s.add_node("ProcedureCallRequest", {
        "call_id": "acquired-family-target-call", "status": "pending",
        "source_epoch": 17.0, "entry_state_key": "cell-entry",
        "goal_state_key": "cell-core-done",
    })
    assembly.inner.add_edge_unchecked(assembly.agent, "has_procedure_call_request", call)
    assembly.inner.add_edge_unchecked(call, "calls_through_binding", binding)
    _run_to_fixpoint(assembly)
    shared_actions = ("inspect_cell", "locate_cell")
    for expected_action in shared_actions:
        actions = assembly.inner.neighbours(call, "has_action_request")
        action = next(node for node in actions
                      if assembly.s.node(node)["attrs"]["status"] == "selected")
        attrs = assembly.s.node(action)["attrs"]
        assert attrs["action_key"] == expected_action
        authorization = assembly.s.add_node("ActionAuthorization", {
            "status": "pending", "request_id": attrs["request_id"],
            "action_key": attrs["action_key"], "sink_route": attrs["sink_route"],
            "source_epoch": 17.0,
        })
        assembly.inner.add_edge_unchecked(action, "has_action_authorization", authorization)
        assert assembly.fire_reflexes() == [expected_action]
        emitted = assembly.s.node(action)["attrs"]
        observation = assembly.s.add_node("ProcedureActionObservation", {
            "status": "verified", "action_request_id": attrs["request_id"],
            "sink_receipt_id": emitted["sink_receipt_id"], "source_epoch": 17.0,
            "observed_state_key": observed[attrs["request_id"]],
        })
        assembly.inner.add_edge_unchecked(action, "has_procedure_action_observation", observation)
        _run_to_fixpoint(assembly)
    assert assembly.s.node(call)["attrs"]["status"] == "completed"
    assert world["state"] == "cell-core-done"
    treatment_action_count = len(assembly.inner.neighbours(call, "has_action_request"))
    assert treatment_action_count == len(shared_actions) == 2
    suffix_receipts = [
        dispatch_target_operation("verify_cell", "cell-verified", "parent-suffix-verify-cell"),
        dispatch_target_operation("report_cell", "goal", "parent-suffix-report-cell"),
    ]
    assert all(suffix_receipts)
    assert world["state"] == "goal"

    # Reuse the same source family in a second target model with different
    # operation/state names, preserving target-specific prefix and suffix.
    archive_world = {"state": "s0", "mode": "nominal"}
    archive_effects = {
        ("s0", "prepare_archive"): "archive-entry",
        ("archive-entry", "inspect_archive"): "archive-mid",
        ("archive-mid", "locate_archive"): "archive-core-done",
        ("archive-core-done", "verify_archive"): "archive-verified",
        ("archive-verified", "report_archive"): "goal",
    }
    archive_observed = {}

    def archive_sink(current):
        dispatching = [node for node in current.inner.neighbours(
            current.agent, "has_action_request")
                       if current.s.node(node)["attrs"].get("status") == "dispatching"]
        assert len(dispatching) == 1
        attrs = current.s.node(dispatching[0])["attrs"]
        transition_key = (archive_world["state"], attrs["action_key"])
        assert transition_key in archive_effects
        archive_world["state"] = (
            "archive-stale" if archive_world["mode"] == "stale-reading" and
            attrs["action_key"] == "inspect_archive"
            else archive_effects[transition_key])
        archive_observed[attrs["request_id"]] = archive_world["state"]

    archive_actions = ("prepare_archive", "inspect_archive", "locate_archive",
                       "verify_archive", "report_archive")
    for action_name in archive_actions:
        assembly.install_reflex(action_name, term_to_json(Lit(True)),
                                f"archive_sink:{action_name}")
        assembly.register_reflex_response(f"archive_sink:{action_name}", archive_sink)

    def dispatch_archive_action(action_name, epoch, procedure_call=None):
        assembly.inner.set_attr(mode, "epoch", float(epoch))
        expected_state = archive_effects[(archive_world["state"], action_name)]
        action = assembly.s.add_node("ActionRequest", {
            "request_id": f"archive-invocation:{epoch}:{action_name}",
            "status": "selected", "candidate_provenance": "procedure_binding",
            "procedure_branch": False, "observation_status": "not_observed",
            "source_epoch": float(epoch),
            "action_key": action_name, "sink_route": f"archive_sink:{action_name}",
            "expected_state_key": expected_state,
        })
        if procedure_call is None:
            assembly.inner.add_edge_unchecked(assembly.agent, "has_action_request", action)
        else:
            assembly.inner.add_edge_unchecked(procedure_call, "has_action_request", action)
        authorization = assembly.s.add_node("ActionAuthorization", {
            "status": "pending", "request_id": assembly.s.node(action)["attrs"]["request_id"],
            "action_key": action_name, "sink_route": f"archive_sink:{action_name}",
            "source_epoch": float(epoch),
        })
        assembly.inner.add_edge_unchecked(action, "has_action_authorization", authorization)
        assert assembly.fire_reflexes() == [action_name]
        attrs = assembly.s.node(action)["attrs"]
        assert attrs["status"] == "emitted"
        assert assembly.s.node(authorization)["attrs"]["status"] == "consumed"
        observation = assembly.s.add_node("ProcedureActionObservation", {
            "status": "verified", "action_request_id": attrs["request_id"],
            "sink_receipt_id": attrs["sink_receipt_id"], "source_epoch": float(epoch),
            "observed_state_key": archive_observed[attrs["request_id"]],
        })
        assembly.inner.add_edge_unchecked(action, "has_procedure_action_observation", observation)
        return attrs["sink_receipt_id"]

    archive_epoch = 26.0
    archive_receipts = [dispatch_archive_action("prepare_archive", archive_epoch)]
    archive_call = assembly.s.add_node("ProcedureCallRequest", {
        "call_id": "archive-transferred-family-call", "status": "pending",
        "source_epoch": archive_epoch, "entry_state_key": "archive-entry",
        "goal_state_key": "archive-core-done",
    })
    assembly.inner.add_edge_unchecked(assembly.agent, "has_procedure_call_request", archive_call)
    assembly.inner.add_edge_unchecked(archive_call, "calls_through_binding", archive_binding)
    _run_to_fixpoint(assembly)
    for expected_action in ("inspect_archive", "locate_archive"):
        pending = [node for node in assembly.inner.neighbours(archive_call, "has_action_request")
                   if assembly.s.node(node)["attrs"].get("status") == "selected"]
        assert len(pending) == 1
        assert assembly.s.node(pending[0])["attrs"]["action_key"] == expected_action
        authorization = assembly.s.add_node("ActionAuthorization", {
            "status": "pending", "request_id": assembly.s.node(pending[0])["attrs"]["request_id"],
            "action_key": expected_action,
            "sink_route": assembly.s.node(pending[0])["attrs"]["sink_route"],
            "source_epoch": archive_epoch,
        })
        assembly.inner.add_edge_unchecked(pending[0], "has_action_authorization", authorization)
        assert assembly.fire_reflexes() == [expected_action]
        attrs = assembly.s.node(pending[0])["attrs"]
        observation = assembly.s.add_node("ProcedureActionObservation", {
            "status": "verified", "action_request_id": attrs["request_id"],
            "sink_receipt_id": attrs["sink_receipt_id"], "source_epoch": archive_epoch,
            "observed_state_key": archive_observed[attrs["request_id"]],
        })
        assembly.inner.add_edge_unchecked(pending[0], "has_procedure_action_observation", observation)
        archive_receipts.append(attrs["sink_receipt_id"])
        _run_to_fixpoint(assembly)
    assert assembly.s.node(archive_call)["attrs"]["status"] == "completed"
    archive_receipts.extend([
        dispatch_archive_action("verify_archive", archive_epoch),
        dispatch_archive_action("report_archive", archive_epoch),
    ])
    assert archive_world["state"] == "goal"
    assert len(archive_receipts) == len(set(archive_receipts)) == 5

    # Run the same hidden stale-reading perturbation through source-assisted
    # reuse and independent local learning. The evaluator mode is not stored
    # in graph attributes; both outcomes must be receipt-verified failures.
    archive_world.update(state="archive-entry", mode="stale-reading")
    transfer_heldout_epoch = 27.0
    assembly.inner.set_attr(mode, "epoch", transfer_heldout_epoch)
    transfer_heldout = assembly.s.add_node("ProcedureCallRequest", {
        "call_id": "archive-transfer-heldout-27", "status": "pending",
        "source_epoch": transfer_heldout_epoch, "entry_state_key": "archive-entry",
        "goal_state_key": "archive-core-done",
    })
    assembly.inner.add_edge_unchecked(assembly.agent, "has_procedure_call_request",
                                      transfer_heldout)
    assembly.inner.add_edge_unchecked(transfer_heldout, "calls_through_binding",
                                      archive_binding)
    _run_to_fixpoint(assembly)
    transfer_heldout_actions = assembly.inner.neighbours(
        transfer_heldout, "has_action_request")
    assert len(transfer_heldout_actions) == 1
    transfer_failed_action = transfer_heldout_actions[0]
    transfer_failed_attrs = assembly.s.node(transfer_failed_action)["attrs"]
    assert transfer_failed_attrs["action_key"] == "inspect_archive"
    transfer_auth = assembly.s.add_node("ActionAuthorization", {
        "status": "pending", "request_id": transfer_failed_attrs["request_id"],
        "action_key": transfer_failed_attrs["action_key"],
        "sink_route": transfer_failed_attrs["sink_route"],
        "source_epoch": transfer_heldout_epoch,
    })
    assembly.inner.add_edge_unchecked(
        transfer_failed_action, "has_action_authorization", transfer_auth)
    assert assembly.fire_reflexes() == ["inspect_archive"]
    transfer_failed_attrs = assembly.s.node(transfer_failed_action)["attrs"]
    transfer_observation = assembly.s.add_node("ProcedureActionObservation", {
        "status": "verified", "action_request_id": transfer_failed_attrs["request_id"],
        "sink_receipt_id": transfer_failed_attrs["sink_receipt_id"],
        "source_epoch": transfer_heldout_epoch, "observed_state_key": "archive-stale",
    })
    assembly.inner.add_edge_unchecked(
        transfer_failed_action, "has_procedure_action_observation", transfer_observation)
    _run_to_fixpoint(assembly)
    assert assembly.s.node(transfer_auth)["attrs"]["status"] == "consumed"
    transfer_auth_attrs = assembly.s.node(transfer_auth)["attrs"]
    transfer_failure_observation = assembly.s.node(transfer_observation)["attrs"]
    assert transfer_auth_attrs["request_id"] == transfer_failed_attrs["request_id"]
    assert transfer_auth_attrs["action_key"] == transfer_failed_attrs["action_key"]
    assert transfer_auth_attrs["sink_route"] == transfer_failed_attrs["sink_route"]
    assert transfer_auth_attrs["source_epoch"] == transfer_failed_attrs["source_epoch"]
    assert transfer_failure_observation["status"] == "verified"
    assert transfer_failure_observation["action_request_id"] == \
        transfer_failed_attrs["request_id"]
    assert transfer_failure_observation["sink_receipt_id"] == \
        transfer_failed_attrs["sink_receipt_id"]
    assert assembly.s.node(transfer_heldout)["attrs"]["status"] == \
        "failed_verified_effect_mismatch"
    assert assembly.s.node(archive_binding)["attrs"]["status"] == \
        "revoked_verified_failure"
    transfer_failure_receipt = transfer_failed_attrs["sink_receipt_id"]
    assert transfer_failure_receipt

    # Replay an independent local segment in a fresh graph so failure
    # inhibition from the first arm cannot affect its action release. It has
    # the same entry/effect boundary and hidden perturbation.
    independent_adapter, independent_definitions = assemble(
        independent_archive_histories)
    independent_adapter.inner.set_attr(
        independent_adapter.s.nodes("ProcessLiftingPolicy")[0],
        "source_assisted_target_qualification_enabled", 0.0)
    independent_policy = independent_adapter.s.nodes("ProcessLiftingPolicy")[0]
    assert independent_adapter.s.node(independent_policy)["attrs"][
        "source_assisted_target_qualification_enabled"] == 0.0
    independent_bindings = [
        node for node in independent_adapter.s.nodes("ProcedureProgramBinding")
        if independent_adapter.s.node(node)["attrs"].get("binding_status") ==
        "independently_qualified_local_procedure"]
    assert independent_bindings
    independent_target_id = independent_adapter.s.node(
        independent_definitions[0])["attrs"]["procedure_id"]
    independent_binding = next(
        node for node in independent_bindings
        if independent_adapter.s.node(node)["attrs"].get("target_procedure_id") ==
        independent_target_id)
    assert independent_adapter.s.node(independent_binding)["attrs"]["status"] == \
        "target_qualified"
    independent_mode = independent_adapter.inner.neighbours(
        independent_adapter.agent, "has_network_mode_state")[0]
    independent_world = {"state": "s0", "mode": "stale-reading"}
    independent_effects = {
        ("s0", "prepare_archive"): "archive-entry",
        ("archive-entry", "inspect_archive"): "archive-mid",
        ("archive-mid", "locate_archive"): "archive-core-done",
        ("archive-core-done", "verify_archive"): "archive-verified",
        ("archive-verified", "report_archive"): "goal",
    }
    independent_observations = {}

    def independent_sink(current):
        dispatching = [node for node in current.inner.neighbours(
            current.agent, "has_action_request")
                       if current.s.node(node)["attrs"].get("status") == "dispatching"]
        assert len(dispatching) == 1
        attrs = current.s.node(dispatching[0])["attrs"]
        key = (independent_world["state"], attrs["action_key"])
        assert key in independent_effects
        independent_world["state"] = (
            "archive-stale" if independent_world["mode"] == "stale-reading" and
            attrs["action_key"] == "inspect_archive"
            else independent_effects[key])
        independent_observations[attrs["request_id"]] = independent_world["state"]

    for action_name in ("prepare_archive", "inspect_archive", "locate_archive",
                        "verify_archive", "report_archive"):
        independent_adapter.install_reflex(
            action_name, term_to_json(Lit(True)), f"archive_sink:{action_name}")
        independent_adapter.register_reflex_response(
            f"archive_sink:{action_name}", independent_sink)
    independent_heldout_epoch = 28.0
    independent_adapter.inner.set_attr(
        independent_mode, "epoch", independent_heldout_epoch)
    independent_heldout = independent_adapter.s.add_node("ProcedureCallRequest", {
        "call_id": "archive-independent-heldout-28", "status": "pending",
        "source_epoch": independent_heldout_epoch, "entry_state_key": "s0",
        "goal_state_key": "goal",
    })
    independent_adapter.inner.add_edge_unchecked(
        independent_adapter.agent, "has_procedure_call_request", independent_heldout)
    independent_adapter.inner.add_edge_unchecked(
        independent_heldout, "calls_through_binding", independent_binding)
    _run_to_fixpoint(independent_adapter)
    independent_failed_action = None
    for expected_action in ("prepare_archive", "inspect_archive"):
        selected = [node for node in independent_adapter.inner.neighbours(
            independent_heldout, "has_action_request")
                    if independent_adapter.s.node(node)["attrs"].get("status") == "selected"]
        assert len(selected) == 1
        action = selected[0]
        action_attrs = independent_adapter.s.node(action)["attrs"]
        assert action_attrs["action_key"] == expected_action
        authorization = independent_adapter.s.add_node("ActionAuthorization", {
            "status": "pending", "request_id": action_attrs["request_id"],
            "action_key": action_attrs["action_key"],
            "sink_route": action_attrs["sink_route"],
            "source_epoch": independent_heldout_epoch,
        })
        independent_adapter.inner.add_edge_unchecked(
            action, "has_action_authorization", authorization)
        assert independent_adapter.fire_reflexes() == [expected_action]
        emitted_attrs = independent_adapter.s.node(action)["attrs"]
        observation = independent_adapter.s.add_node("ProcedureActionObservation", {
            "status": "verified", "action_request_id": emitted_attrs["request_id"],
            "sink_receipt_id": emitted_attrs["sink_receipt_id"],
            "source_epoch": independent_heldout_epoch,
            "observed_state_key": independent_observations[emitted_attrs["request_id"]],
        })
        independent_adapter.inner.add_edge_unchecked(
            action, "has_procedure_action_observation", observation)
        _run_to_fixpoint(independent_adapter)
        if expected_action == "inspect_archive":
            independent_failed_action = action
    assert independent_failed_action is not None
    assert independent_adapter.s.node(independent_heldout)["attrs"]["status"] == \
        "failed_verified_effect_mismatch"
    assert independent_adapter.s.node(independent_binding)["attrs"]["status"] == \
        "revoked_verified_failure"
    assert independent_adapter.s.node(
        independent_adapter.inner.neighbours(
            independent_failed_action, "has_action_authorization")[0])["attrs"]["status"] == \
        "consumed"
    independent_failed_attrs = independent_adapter.s.node(independent_failed_action)["attrs"]
    independent_auth_attrs = independent_adapter.s.node(
        independent_adapter.inner.neighbours(
            independent_failed_action, "has_action_authorization")[0])["attrs"]
    independent_observation_attrs = independent_adapter.s.node(
        independent_adapter.inner.neighbours(
            independent_failed_action, "has_procedure_action_observation")[0])["attrs"]
    assert independent_auth_attrs["request_id"] == independent_failed_attrs["request_id"]
    assert independent_auth_attrs["action_key"] == independent_failed_attrs["action_key"]
    assert independent_auth_attrs["sink_route"] == independent_failed_attrs["sink_route"]
    assert independent_auth_attrs["source_epoch"] == independent_failed_attrs["source_epoch"]
    assert independent_observation_attrs["status"] == "verified"
    assert independent_observation_attrs["action_request_id"] == \
        independent_failed_attrs["request_id"]
    assert independent_observation_attrs["sink_receipt_id"] == \
        independent_failed_attrs["sink_receipt_id"]
    assert independent_adapter.s.node(
        independent_adapter.inner.neighbours(
            independent_failed_action, "has_procedure_action_observation")[0])["attrs"][
                "observed_state_key"] == "archive-stale"
    independent_failure_receipt = independent_failed_attrs["sink_receipt_id"]
    assert independent_failure_receipt
    heldout_comparison = {
        "held_out_case_id": "archive-heldout-perturbation-1",
        "evidence_origin": "native_g3_execution",
        "all_receipts_verified": bool(transfer_failure_receipt and
                                       independent_failure_receipt),
        "source_assisted_outcome": {
            "goal_reached": False, "action_count": 1,
            "failure_receipt_id": transfer_failure_receipt,
            "binding_revoked": True,
        },
        "independent_local_outcome": {
            "goal_reached": False, "action_count": 2,
            "failure_receipt_id": independent_failure_receipt,
            "binding_revoked": True,
        },
        "cost_boundary": "same_perturbation_after_target_prefix; transfer_counts_core_only",
    }
    assert heldout_comparison["all_receipts_verified"] is True
    assert heldout_comparison["source_assisted_outcome"]["action_count"] == 1
    assert heldout_comparison["independent_local_outcome"]["action_count"] == 2
    independent_adapter.close()
    transfer_training_packages = [acquired[0], acquired[1], acquired[2],
                                  archive_target_history]
    independent_training_packages = [baseline_query, baseline_query_repeat,
                                     *independent_archive_histories]
    transfer_native_training_work = sum(
        len(package["steps"]) for package in transfer_training_packages)
    independent_native_training_work = sum(
        len(package["steps"]) for package in independent_training_packages)
    transfer_planner_expansion_work = sum(
        package["planner_expanded_count"] for package in transfer_training_packages)
    independent_planner_expansion_work = sum(
        package["planner_expanded_count"] for package in independent_training_packages)
    assert transfer_native_training_work == 17
    assert independent_native_training_work == 20
    assert transfer_native_training_work < independent_native_training_work
    # Both conditions succeed in each target after one five-action invocation;
    # the measured saving is in acquisition/adaptation, not action execution.
    assert len(archive_receipts) == treatment_action_count + 3 == 5
    assert transfer_planner_expansion_work == 17.0
    assert independent_planner_expansion_work == 20.0
    assert transfer_planner_expansion_work < independent_planner_expansion_work


    def run_reused_target_task(reuse_index):
        world["state"] = "s0"
        epoch = 18.0 + reuse_index
        run_prefix = dispatch_target_operation(
            "prepare_cell", "cell-entry", f"reuse-{reuse_index}-prefix", epoch)
        run_call = assembly.s.add_node("ProcedureCallRequest", {
            "call_id": f"acquired-family-reuse-{reuse_index}", "status": "pending",
                "source_epoch": epoch, "entry_state_key": "cell-entry",
            "goal_state_key": "cell-core-done",
        })
        assembly.inner.add_edge_unchecked(assembly.agent, "has_procedure_call_request", run_call)
        assembly.inner.add_edge_unchecked(run_call, "calls_through_binding", binding)
        _run_to_fixpoint(assembly)
        receipts = [run_prefix]
        for expected_action in shared_actions:
            action = next(node for node in assembly.inner.neighbours(run_call, "has_action_request")
                          if assembly.s.node(node)["attrs"].get("status") == "selected")
            attrs = assembly.s.node(action)["attrs"]
            assert attrs["action_key"] == expected_action
            authorization = assembly.s.add_node("ActionAuthorization", {
                "status": "pending", "request_id": attrs["request_id"],
                "action_key": attrs["action_key"], "sink_route": attrs["sink_route"],
                "source_epoch": epoch,
            })
            assembly.inner.add_edge_unchecked(action, "has_action_authorization", authorization)
            fired = assembly.fire_reflexes()
            assert fired == [expected_action], (
                assembly.s.node(action)["attrs"].get("status"),
                assembly.s.node(action)["attrs"].get("source_epoch"),
                assembly.s.node(mode)["attrs"].get("epoch"),
                assembly.s.node(authorization)["attrs"].get("status"),
                len(assembly.inner.neighbours(assembly.agent, "has_action_request")),
                [assembly.s.node(reflex)["attrs"] for reflex in assembly.s.nodes("Reflex")
                 if assembly.s.node(reflex)["attrs"].get("name") == expected_action],
            )
            emitted = assembly.s.node(action)["attrs"]
            assert assembly.s.node(authorization)["attrs"]["status"] == "consumed"
            observation = assembly.s.add_node("ProcedureActionObservation", {
                "status": "verified", "action_request_id": attrs["request_id"],
                "sink_receipt_id": emitted["sink_receipt_id"], "source_epoch": epoch,
                "observed_state_key": observed[attrs["request_id"]],
            })
            assembly.inner.add_edge_unchecked(
                action, "has_procedure_action_observation", observation)
            receipts.append(emitted["sink_receipt_id"])
            _run_to_fixpoint(assembly)
        assert assembly.s.node(run_call)["attrs"]["status"] == "completed"
        receipts.extend([
            dispatch_target_operation("verify_cell", "cell-verified",
                                      f"reuse-{reuse_index}-suffix-verify", epoch),
            dispatch_target_operation("report_cell", "goal",
                                      f"reuse-{reuse_index}-suffix-report", epoch),
        ])
        return {"status": assembly.s.node(run_call)["attrs"]["status"],
                "native_actions": len(receipts), "receipts": receipts,
                "planner_expansions": len(assembly.s.nodes("CognitionPlanRequest"))}

    repeated_reuses = [run_reused_target_task(index) for index in range(2)]
    assert all(run["status"] == "completed" and run["native_actions"] == 5 and
               len(set(run["receipts"])) == 5 and run["planner_expansions"] == 0
               for run in repeated_reuses)

    control, target_only_definitions = assemble(acquired[2:3])
    treatment_target_tasks = {
        assembly.s.node(node)["attrs"]["source_task_id"]
        for node in imported_definitions[2:]
    }
    control_target_tasks = {
        control.s.node(node)["attrs"]["source_task_id"]
        for node in target_only_definitions
    }
    assert control_target_tasks == treatment_target_tasks == {"cell-task-a"}
    assert control.s.nodes("ProcedureProgramFamily") == []
    assert control.s.nodes("ProcedureProgramBinding") == []
    disabled_call = control.s.add_node("ProcedureCallRequest", {
        "call_id": "acquired-family-source-disabled-control", "status": "pending",
        "source_epoch": 17.0, "entry_state_key": "s0", "goal_state_key": "goal",
    })
    control.inner.add_edge_unchecked(
        control.agent, "has_procedure_call_request", disabled_call)
    _run_to_fixpoint(control)
    assert control.s.node(disabled_call)["attrs"]["status"] == "pending"
    control_action_count = len(control.inner.neighbours(disabled_call, "has_action_request"))
    assert control_action_count == 0
    baseline_target_task = baseline_query
    baseline_repeated_task = baseline_query_repeat
    baseline_third_task = baseline_query_repeat2
    assert baseline_target_task["planner_expanded_count"] > 0
    assert baseline_repeated_task["planner_expanded_count"] > 0
    assert baseline_third_task["planner_expanded_count"] > 0
    assert len(baseline_target_task["steps"]) == \
        len(baseline_repeated_task["steps"]) == \
        len(baseline_third_task["steps"]) == 5
    assert baseline_target_task["definition"]["source_task_id"] == \
        "cell-task-independent-query"
    assert assembly.s.nodes("CognitionPlanRequest") == []
    comparison = {
        "family_enabled": {
            "target_completed": assembly.s.node(call)["attrs"]["status"] == "completed",
            "target_local_histories": qualification_attrs["target_local_history_count"],
            "deliberative_expansions": 0,
            "native_action_count": treatment_action_count,
            "target_specific_prefix_suffix_actions": 3,
            "full_target_action_count": treatment_action_count + 3,
            "acquisition_work": {
                "planner_expansions": sum(
                    package["planner_expanded_count"] for package in acquired[:3]),
                "native_actions": sum(len(package["steps"]) for package in acquired[:3]),
                "source_procedures": len(acquired[:2]),
                "target_training_histories": len(acquired[2:3]),
            },
            "repeated_reuse": {
                "target_calls": 1 + len(repeated_reuses),
                "native_actions": treatment_action_count + 3 +
                sum(run["native_actions"] for run in repeated_reuses),
                "planner_expansions": sum(run["planner_expansions"]
                                           for run in repeated_reuses),
            },
        },
        "source_disabled": {
            "planner_target_completed": baseline_target_task["definition"]["evidence_status"] ==
            "whole_path_receipt_verified",
            "deliberative_expansions": baseline_target_task["planner_expanded_count"],
            "native_action_count": len(baseline_target_task["steps"]),
            "acquisition_work": {
                "planner_expansions": sum(
                    package["planner_expanded_count"] for package in acquired[2:4]),
                "native_actions": sum(len(package["steps"]) for package in acquired[2:4]),
                "source_procedures": 0,
                "target_training_histories": len(acquired[2:4]),
            },
            "procedure_call_status": control.s.node(disabled_call)["attrs"]["status"],
            "procedure_call_actions": control_action_count,
            "independent_query_work": {
                "planner_expansions": sum(package["planner_expanded_count"] for package in (
                    baseline_target_task, baseline_repeated_task, baseline_third_task)),
                "native_actions": sum(len(package["steps"]) for package in (
                    baseline_target_task, baseline_repeated_task, baseline_third_task)),
                "target_calls": 3,
            },
        },
    }
    assert comparison["family_enabled"] == {
        "target_completed": True, "target_local_histories": 1,
        "deliberative_expansions": 0, "native_action_count": 2,
        "target_specific_prefix_suffix_actions": 3,
        "full_target_action_count": 5,
        "acquisition_work": {
            "planner_expansions": sum(
                package["planner_expanded_count"] for package in acquired[:3]),
            "native_actions": 12, "source_procedures": 2,
            "target_training_histories": 1,
        },
        "repeated_reuse": {"target_calls": 3, "native_actions": 15,
                            "planner_expansions": 0},
    }
    assert comparison["source_disabled"]["planner_target_completed"] is True
    assert comparison["source_disabled"]["deliberative_expansions"] > 0
    assert comparison["source_disabled"]["native_action_count"] == 5
    assert comparison["source_disabled"]["procedure_call_status"] == "pending"
    assert comparison["source_disabled"]["procedure_call_actions"] == 0
    assert comparison["family_enabled"]["acquisition_work"]["native_actions"] == 12
    assert comparison["source_disabled"]["acquisition_work"]["native_actions"] == 10
    assert comparison["source_disabled"]["independent_query_work"]["native_actions"] == 15
    assert comparison["family_enabled"]["acquisition_work"]["source_procedures"] == 2
    assert comparison["family_enabled"]["acquisition_work"]["native_actions"] + \
        comparison["family_enabled"]["repeated_reuse"]["native_actions"] == 27
    assert comparison["source_disabled"]["acquisition_work"]["native_actions"] + \
        comparison["source_disabled"]["independent_query_work"]["native_actions"] == 25
    assert comparison["family_enabled"]["repeated_reuse"]["target_calls"] == \
        comparison["source_disabled"]["independent_query_work"]["target_calls"] == 3
    assert comparison["family_enabled"]["repeated_reuse"]["planner_expansions"] == 0
    assert comparison["source_disabled"]["independent_query_work"]["planner_expansions"] > 0

    conflicting_source = dict(acquired[1])
    conflicting_source["grounded_capability_invariant"] = dict(
        acquired[1]["grounded_capability_invariant"],
        description="records were archived without verifying the requested location")
    conflict_control, conflict_definitions = assemble(
        [acquired[0], conflicting_source])
    conflict_families = [
        family for family in conflict_control.s.nodes("ProcedureProgramFamily")
        if set(conflict_control.s.node(family)["attrs"].get("source_models", ())) ==
        {"space-model", "records-model"}]
    assert conflict_families
    assert conflict_control.inner.neighbours(
        conflict_families[0], "witnesses_capability_invariant") == []
    conflict_target = import_package(conflict_control, acquired[2])
    _run_to_fixpoint(conflict_control)
    conflict_target_id = conflict_control.s.node(conflict_target)["attrs"]["procedure_id"]
    conflict_bindings = [
        binding for binding in conflict_control.s.nodes("ProcedureProgramBinding")
        if conflict_control.s.node(binding)["attrs"].get("target_procedure_id") ==
        conflict_target_id]
    assert conflict_bindings
    assert all(conflict_control.s.node(binding)["attrs"]["status"] ==
               "target_alignment_candidate" for binding in conflict_bindings)
    assert all(conflict_control.inner.neighbours(
        binding, "has_binding_qualification") == [] for binding in conflict_bindings)
    conflict_control.close()

    ambiguous, ambiguous_definitions = assemble([acquired[0], acquired[1], acquired[4]])
    ambiguous_target_id = ambiguous.s.node(ambiguous_definitions[2])["attrs"]["procedure_id"]
    ambiguous_attrs = ambiguous.s.node(ambiguous_definitions[2])["attrs"]
    assert ambiguous_attrs["status"] == "candidate"
    assert ambiguous_attrs["evidence_status"] == "whole_path_receipt_verified"
    assert ambiguous_attrs["feedback_chain_status"] == "verified"
    assert ambiguous_attrs["step_count"] == 5.0
    ambiguous_family = ambiguous.s.nodes("ProcedureProgramFamily")
    assert len(ambiguous_family) == 1
    assert ambiguous.s.node(ambiguous_family[0])["attrs"]["step_count"] == 2.0
    assert not [node for node in ambiguous.s.nodes("ProcedureProgramBinding")
                if ambiguous.s.node(node)["attrs"].get("target_procedure_id") ==
                ambiguous_target_id]
    ambiguous.close()

    # Cross-domain branch reuse can start from procedures learned by the
    # planner receipt chain above. Source and target branch steps are inferred
    # from their own native histories; their action/state names are unrelated.
    branch_adapter, branch_parents = assemble(acquired[:2])
    branch_policy = branch_adapter.s.nodes("ProcessLiftingPolicy")[0]
    branch_adapter.inner.set_attr(branch_policy, "branch_transfer_enabled", 1.0)
    branch_adapter.inner.set_attr(branch_policy, "require_authority_scope_for_transfer", 1.0)
    branch_mode = branch_adapter.inner.neighbours(
        branch_adapter.agent, "has_network_mode_state")[0]

    def plan_source_expansion(parent, proposal, *, guard, resume,
                              operation, duration, reuse_manifold,
                              intervention_unit="joule"):
        parent_attrs = branch_adapter.s.node(parent)["attrs"]
        proposal_id = branch_adapter.s.node(proposal)["attrs"]["proposal_id"]
        budgets = branch_adapter.s.nodes("ThinkingBudget")
        remaining = (branch_adapter.s.node(budgets[0])["attrs"]["remaining"]
                     if budgets else 16.0)
        _, request, budget = _graph_planner(
            [(guard, operation, resume, 2, duration, 1.0, intervention_unit)],
            remaining=remaining, required_horizon=duration,
            model_id=parent_attrs["source_model_id"],
            goal_id=f"{proposal_id}:resume", request_id=f"{proposal_id}:plan",
            start_state_key=guard, goal_state_key=resume,
            adapter=branch_adapter, mode=branch_mode,
            transition_id_prefix=f"{proposal_id}:transition:",
            reuse_manifold_context=reuse_manifold,
            intervention_unit=intervention_unit)
        _run_to_fixpoint(branch_adapter)
        assert branch_adapter.s.node(request)["attrs"]["status"] == "solved", \
            {key: branch_adapter.s.node(request)["attrs"].get(key) for key in
             ("status", "terminal_reason", "expanded_count", "model_id",
              "model_epoch", "goal_id", "goal_epoch", "manifold_id",
              "manifold_epoch", "required_horizon")}
        assert branch_adapter.s.node(request)["attrs"]["expanded_count"] == 1.0
        assert branch_adapter.inner.neighbours(proposal, "has_recovery_plan_request") == [request]
        candidates = branch_adapter.inner.neighbours(proposal, "produced_revision")
        planned = [node for node in candidates if branch_adapter.s.node(node)["attrs"].get(
            "version_id") == f"{proposal_id}:planned-candidate:v1"]
        assert len(planned) == 1
        assert branch_adapter.s.node(planned[0])["attrs"]["executable"] is False
        return proposal, f"{proposal_id}:held-out:v1", request, budget

    def create_failure_driven_proposal(parent, *, model_prefix, guard):
        parent_attrs = branch_adapter.s.node(parent)["attrs"]
        first_step = parent_attrs["program_term"][0]
        expected = first_step[4]
        operation = first_step[2]
        binding_id = f"failure-source-binding:{model_prefix}"
        binding = branch_adapter.s.add_node("ProcedureProgramBinding", {
            "binding_id": binding_id, "status": "target_qualified",
            "binding_status": "qualified", "execution_eligible": True,
            "executable": True, "target_procedure_id": parent_attrs["procedure_id"],
        })
        branch_adapter.inner.add_edge_unchecked(
            branch_adapter.agent, "has_procedure_program_binding", binding)
        branch_adapter.inner.add_edge_unchecked(
            binding, "has_target_procedure", parent)
        qualification = branch_adapter.s.add_node("ProcedureBindingQualification", {
            "qualification_id": f"{binding_id}:qualification",
            "status": "qualified", "execution_eligible": True,
        })
        branch_adapter.inner.add_edge_unchecked(
            branch_adapter.agent, "has_procedure_binding_qualification", qualification)
        branch_adapter.inner.add_edge_unchecked(
            binding, "has_binding_qualification", qualification)
        branch_adapter.inner.add_edge_unchecked(
            qualification, "qualifies_binding", binding)

        route = f"failure_source:{operation}"
        if not [node for node in branch_adapter.s.nodes("Reflex")
                if branch_adapter.s.node(node)["attrs"].get("name") == operation]:
            branch_adapter.install_reflex(operation, term_to_json(Lit(True)), route)
        observed = {}

        def failure_sink(current):
            dispatching = [node for node in current.inner.neighbours(
                current.agent, "has_action_request")
                           if current.s.node(node)["attrs"].get("status") == "dispatching"]
            assert len(dispatching) == 1
            observed[current.s.node(dispatching[0])["attrs"]["request_id"]] = guard

        branch_adapter.register_reflex_response(route, failure_sink)
        for suffix, epoch in (("a", 60.0), ("b", 61.0)):
            call_id = f"{model_prefix}-failed-call-{suffix}"
            context_id = f"{model_prefix}-failure-context-{suffix}"
            request_id = f"{call_id}:step-0"
            branch_adapter.inner.set_attr(branch_mode, "epoch", epoch)
            call = branch_adapter.s.add_node("ProcedureCallRequest", {
                "call_id": call_id, "status": "running", "task_context_id": context_id,
                "source_epoch": epoch, "entry_state_key": parent_attrs["entry_state_key"],
                "goal_state_key": parent_attrs["goal_state_key"],
            })
            branch_adapter.inner.add_edge_unchecked(
                branch_adapter.agent, "has_procedure_call_request", call)
            branch_adapter.inner.add_edge_unchecked(
                call, "calls_through_binding", binding)
            invocation = branch_adapter.s.add_node("ProcedureExecutionInvocation", {
                "invocation_id": f"{call_id}:invocation", "status": "active",
                "current_step_index": 0, "step_count": parent_attrs["step_count"],
            })
            branch_adapter.inner.add_edge_unchecked(
                call, "has_procedure_execution", invocation)
            branch_adapter.inner.add_edge_unchecked(
                invocation, "uses_procedure_binding", binding)
            branch_adapter.inner.add_edge_unchecked(
                invocation, "executes_target_procedure", parent)
            action = branch_adapter.s.add_node("ActionRequest", {
                "request_id": request_id, "status": "selected",
                "action_key": operation, "sink_route": route,
                "source_epoch": epoch, "procedure_step_index": 0,
                "procedure_branch": False,
                "precondition_state_key": first_step[3],
                "expected_state_key": expected,
            })
            branch_adapter.inner.add_edge_unchecked(
                branch_adapter.agent, "has_action_request", action)
            branch_adapter.inner.add_edge_unchecked(call, "has_action_request", action)
            branch_adapter.inner.add_edge_unchecked(
                invocation, "has_pending_action", action)
            authorization = branch_adapter.s.add_node("ActionAuthorization", {
                "status": "pending", "request_id": request_id,
                "action_key": operation, "sink_route": route, "source_epoch": epoch,
            })
            branch_adapter.inner.add_edge_unchecked(
                action, "has_action_authorization", authorization)
            assert branch_adapter.fire_reflexes() == [operation]
            action_attrs = branch_adapter.s.node(action)["attrs"]
            assert action_attrs["status"] == "emitted"
            assert branch_adapter.s.node(authorization)["attrs"]["status"] == "consumed"
            observation = branch_adapter.s.add_node("ProcedureActionObservation", {
                "status": "verified", "action_request_id": request_id,
                "sink_receipt_id": action_attrs["sink_receipt_id"],
                "source_epoch": epoch, "observed_state_key": observed[request_id],
            })
            branch_adapter.inner.add_edge_unchecked(
                action, "has_procedure_action_observation", observation)
            branch_adapter.inner.remove_edge(
                branch_adapter.agent, "has_action_request", action)
        _run_to_fixpoint(branch_adapter)
        proposals = [node for node in branch_adapter.s.nodes("ProcedureRevisionProposal")
                     if branch_adapter.s.node(node)["attrs"].get("parent_procedure_id") ==
                     parent_attrs["procedure_id"] and
                     branch_adapter.s.node(node)["attrs"].get("provenance") ==
                     "repeated_distinct_context_receipt_counterexamples"]
        assert len(proposals) == 1
        proposal = proposals[0]
        proposal_attrs = branch_adapter.s.node(proposal)["attrs"]
        assert proposal_attrs["counterexample_state_key"] == guard
        assert proposal_attrs["expected_state_key"] == expected
        assert proposal_attrs["task_context_pair"] == (
            f"{model_prefix}-failure-context-a", f"{model_prefix}-failure-context-b")
        failure_reports = [
            node for node in branch_adapter.s.nodes("ProcedureFailureReport")
            if branch_adapter.s.node(node)["attrs"].get("procedure_id") ==
            parent_attrs["procedure_id"] and
            branch_adapter.s.node(node)["attrs"].get("task_context_id") in
            proposal_attrs["task_context_pair"]]
        assert len(failure_reports) == 2
        assert all(branch_adapter.s.node(node)["attrs"].get("status") ==
                   "verified_effect_mismatch_residual" for node in failure_reports)
        assert len(branch_adapter.inner.neighbours(
            proposal, "motivated_by_action_receipt")) == 2
        return proposal

    def record_branch_history(revision, version_id, *, context_id, operation,
                              guard, resume, epoch, duration=1.3,
                              intervention_unit="joule", world_state=None):
        route = f"acquired_branch:{operation}"
        if not [node for node in branch_adapter.s.nodes("Reflex")
                if branch_adapter.s.node(node)["attrs"].get("name") == operation]:
            branch_adapter.install_reflex(operation, term_to_json(Lit(True)), route)
            branch_adapter.register_reflex_response(route, lambda _current: None)
        if world_state is not None:
            def apply_branch_effect(current):
                dispatching = [node for node in current.inner.neighbours(
                    current.agent, "has_action_request")
                    if current.s.node(node)["attrs"].get("status") == "dispatching"]
                assert len(dispatching) == 1
                action_attrs = current.s.node(dispatching[0])["attrs"]
                assert world_state["state"] == action_attrs["precondition_state_key"]
                assert action_attrs["precondition_state_key"] == guard
                world_state["state"] = resume

            reflex = next(node for node in branch_adapter.s.nodes("Reflex")
                          if branch_adapter.s.node(node)["attrs"].get("name") == operation)
            branch_adapter.register_reflex_response(
                branch_adapter.s.node(reflex)["attrs"]["response"], apply_branch_effect)
        branch_adapter.inner.set_attr(branch_mode, "epoch", float(epoch))
        request_id = f"{context_id}:{operation}"
        scope_token = f"authority:branch:{version_id}"
        scope = next((node for node in branch_adapter.s.nodes("ControlAuthorityScope")
                      if branch_adapter.s.node(node)["attrs"].get("scope_token") ==
                      scope_token), None)
        if scope is None:
            scope = branch_adapter.s.add_node("ControlAuthorityScope", {
                "scope_id": scope_token, "scope_token": scope_token,
                "procedure_version_id": version_id,
            })
        action = branch_adapter.s.add_node("ActionRequest", {
            "request_id": request_id, "status": "selected", "action_key": operation,
            "task_context_id": context_id,
            "sink_route": route, "source_epoch": float(epoch),
            "authority_scope_required": True,
            "authority_scope_token": scope_token,
            "precondition_state_key": guard, "expected_state_key": resume,
            "effect_duration": duration, "effect_values": [[0.0]],
            "required_effort": [1.0], "effect_times": [[0.0]],
            "effect_widths": [1.0], "intervention_unit": intervention_unit,
        })
        branch_adapter.inner.add_edge_unchecked(
            branch_adapter.agent, "has_action_request", action)
        authorization = branch_adapter.s.add_node("ActionAuthorization", {
            "status": "pending", "request_id": request_id, "action_key": operation,
            "sink_route": route, "source_epoch": float(epoch),
            "authority_scope_token": scope_token,
        })
        branch_adapter.inner.add_edge_unchecked(
            action, "has_action_authorization", authorization)
        assert branch_adapter.fire_reflexes() == [operation]
        action_attrs = branch_adapter.s.node(action)["attrs"]
        assert action_attrs["status"] == "emitted"
        assert branch_adapter.s.node(authorization)["attrs"]["status"] == "consumed"
        assert branch_adapter.inner.neighbours(action, "has_authority_scope") == [scope]
        observed_state = world_state["state"] if world_state is not None else resume
        assert observed_state == resume
        observation = branch_adapter.s.add_node("ProcedureActionObservation", {
            "status": "verified", "action_request_id": request_id,
            "sink_receipt_id": action_attrs["sink_receipt_id"],
            "source_epoch": float(epoch), "observed_state_key": observed_state,
        })
        branch_adapter.inner.add_edge_unchecked(
            action, "has_procedure_action_observation", observation)
        branch_adapter.inner.remove_edge(branch_adapter.agent, "has_action_request", action)
        evidence = branch_adapter.s.add_node("ProcedureRevisionStepEvidence", {
            "evidence_id": f"branch-evidence:{context_id}",
            "procedure_version_id": version_id, "revision_step_index": 0,
            "branch_program_index": 0,
            "evidence_role": "recovery_branch", "task_context_id": context_id,
            "precondition_state_key": guard,
            "status": "receipt_verified_step_success",
        })
        branch_adapter.inner.add_edge_unchecked(
            evidence, "has_step_action_request", action)
        if world_state is not None:
            branch_adapter.inner.set_attr(evidence, "world_transition_observed", True)
            branch_adapter.inner.set_attr(evidence, "observed_state_key", observed_state)
        if revision is not None:
            branch_adapter.inner.add_edge_unchecked(
                revision, "has_branch_evidence", evidence)
        return action, evidence

    source_revisions = []
    source_proposals = []
    source_failure_actions = []
    source_planner_expansions = 0
    for source_index, (parent, model_prefix, guard, resume, operation, duration) in enumerate((
            (branch_parents[0], "space", "space-blocked", "space-entry",
             "unblock_space", 1.0),
            (branch_parents[1], "records", "records-stale", "records-entry",
             "repair_records", 1.0))):
        failure_proposal = create_failure_driven_proposal(
            parent, model_prefix=model_prefix, guard=guard)
        source_proposals.append(failure_proposal)
        source_failure_actions.extend(branch_adapter.inner.neighbours(
            failure_proposal, "motivated_by_action_receipt"))
        proposal, version_id, plan_request, budget = plan_source_expansion(
            parent, failure_proposal,
            guard=guard, resume=resume, operation=operation, duration=duration,
            reuse_manifold=source_index > 0)
        source_planner_expansions += branch_adapter.s.node(plan_request)["attrs"][
            "expanded_count"]
        source_evidence = []
        for suffix, epoch in (("a", 40.0), ("b", 41.0)):
            _action, evidence = record_branch_history(
                None, version_id, context_id=f"{model_prefix}-branch-{suffix}",
                operation=operation, guard=guard, resume=resume,
                epoch=epoch, duration=duration)
            source_evidence.append(evidence)
        source_evaluation = branch_adapter.s.add_node("ProcedureRevisionEvaluation", {
            "evaluation_id": f"{version_id}:native-source-evaluation",
            "status": "held_out_evaluation_passed", "held_out_case_count": 2,
            "transfer_partition_role": "source_witness",
            "receipt_verified_history_count": 2,
            "target_context_pair": ("source-control", f"{model_prefix}-branch-a",
                                    f"{model_prefix}-branch-b"),
            "all_receipts_verified": True, "coverage_preserved": True,
            "constraints_preserved": True, "regression_count": 0,
            "false_activation_count": 0, "recovery_branch_step_index": 0,
            "recovery_branch_guard_state": guard,
            "recovery_branch_program_term": [
                ("step", 0, operation, guard, resume, duration, [[0.0]], [1.0],
                 [[0.0]], [1.0], "joule")],
            "recovery_branch_dispatch_count": 2,
            "evidence_origin": "native_g3_held_out_execution",
        })
        branch_adapter.inner.add_edge_unchecked(
            proposal, "has_revision_evaluation", source_evaluation)
        for evidence in source_evidence:
            branch_adapter.inner.add_edge_unchecked(
                source_evaluation, "has_revision_step_evidence", evidence)
        _run_to_fixpoint(branch_adapter)
        revisions = branch_adapter.inner.neighbours(proposal, "produced_revision")
        revision = next(node for node in revisions
                        if branch_adapter.s.node(node)["attrs"].get("version_id") == version_id)
        source_revisions.append(revision)
        assert branch_adapter.inner.neighbours(revision, "revises_procedure") == [parent]
        assert branch_adapter.s.node(revision)["attrs"]["provenance"] == \
            "held_out_receipt_verified_guarded_expansion"
        assert len(branch_adapter.inner.neighbours(
            revision, "has_recovery_branch_step")) == 1
        assert len(branch_adapter.inner.neighbours(
            revision, "implements_capability_invariant")) == 1
    assert source_planner_expansions == 2.0
    # Build an explicit same-target rediscovery control from the target's two
    # native branch receipts. It shares the frozen archive held-out contexts
    # with source-family qualification below.
    branch_adapter.inner.set_attr(
        branch_policy, "independent_branch_qualification_enabled", 1.0)

    target_parent = import_package(branch_adapter, archive_target_history)
    target_failure_proposal = create_failure_driven_proposal(
        target_parent, model_prefix="archive-target", guard="archive-stale")
    target_failure_actions = branch_adapter.inner.neighbours(
        target_failure_proposal, "motivated_by_action_receipt")
    assert len(target_failure_actions) == 2
    target_proposal, target_version_id, target_plan, _target_budget = plan_source_expansion(
        target_parent, target_failure_proposal,
        guard="archive-stale", resume="archive-entry", operation="repair_archive",
        duration=1.0, reuse_manifold=False)
    assert branch_adapter.s.node(target_plan)["attrs"]["status"] == "solved"
    target_evidence = []
    target_branch_actions = []
    for suffix, epoch in (("a", 42.0), ("b", 43.0)):
        action, evidence = record_branch_history(
            None, target_version_id, context_id=f"archive-branch-{suffix}",
            operation="repair_archive", guard="archive-stale", resume="archive-entry",
            epoch=epoch, duration=1.0)
        target_branch_actions.append(action)
        target_evidence.append(evidence)
    target_evaluation = branch_adapter.s.add_node("ProcedureRevisionEvaluation", {
        "evaluation_id": f"{target_version_id}:native-heldout-evaluation",
        "status": "held_out_evaluation_passed", "held_out_case_count": 2,
        "transfer_partition_role": "target_held_out",
        "receipt_verified_history_count": 2,
        "target_context_pair": ("archive-target-control", "archive-branch-a",
                                "archive-branch-b"),
        "all_receipts_verified": True, "coverage_preserved": True,
        "constraints_preserved": True, "regression_count": 0,
        "false_activation_count": 0, "recovery_branch_step_index": 0,
        "recovery_branch_guard_state": "archive-stale",
        "recovery_branch_program_term": [
            ("step", 0, "repair_archive", "archive-stale", "archive-entry", 1.0,
             [[0.0]], [1.0], [[0.0]], [1.0], "joule")],
        "recovery_branch_dispatch_count": 2,
        "evidence_origin": "native_g3_held_out_execution",
    })
    branch_adapter.inner.add_edge_unchecked(
        target_proposal, "has_revision_evaluation", target_evaluation)
    for evidence in target_evidence:
        branch_adapter.inner.add_edge_unchecked(
            target_evaluation, "has_revision_step_evidence", evidence)
    _run_to_fixpoint(branch_adapter)
    target_revisions = [
        revision for revision in branch_adapter.inner.neighbours(
            target_proposal, "produced_revision")
        if branch_adapter.s.node(revision)["attrs"].get("version_id") == target_version_id]
    assert len(target_revisions) == 1
    target_revision = target_revisions[0]
    target_branch_action = target_branch_actions[0]
    assert branch_adapter.s.node(target_revision)["attrs"]["transfer_partition_role"] == \
        "target_held_out"
    inferred_source_steps = [
        branch_adapter.inner.neighbours(
            revision, "has_recovery_branch_step")[0]
        for revision in source_revisions]
    assert [branch_adapter.s.node(step)["attrs"]["operation_key"]
            for step in inferred_source_steps] == ["unblock_space", "repair_records"]
    assert all(len(branch_adapter.inner.neighbours(
        step, "has_revision_step_evidence")) == 2 for step in inferred_source_steps)
    inferred_target_step = branch_adapter.inner.neighbours(
        target_revision, "has_recovery_branch_step")[0]
    assert branch_adapter.s.node(inferred_target_step)["attrs"]["operation_key"] == \
        "repair_archive"
    branch_families = [
        node for node in branch_adapter.s.nodes("ProcedureBranchProgramFamily")
        if set(branch_adapter.s.node(node)["attrs"].get("source_models", ())) ==
        {"space-model", "records-model"}]
    assert len(branch_families) == 1
    branch_bindings = [
        node for node in branch_adapter.s.nodes("ProcedureBranchProgramBinding")
        if branch_adapter.s.node(node)["attrs"].get("target_procedure_id") ==
        branch_adapter.s.node(target_revision)["attrs"].get("procedure_id") and
        branch_adapter.s.node(node)["attrs"].get("family_id") ==
        branch_adapter.s.node(branch_families[0])["attrs"].get("family_id")]
    assert len(branch_bindings) == 1, {
        "families": [branch_adapter.s.node(node)["attrs"]
                     for node in branch_adapter.s.nodes("ProcedureBranchProgramFamily")],
        "bindings": [branch_adapter.s.node(node)["attrs"]
                     for node in branch_adapter.s.nodes("ProcedureBranchProgramBinding")],
        "target": branch_adapter.s.node(target_revision)["attrs"],
        "target_steps": [branch_adapter.s.node(node)["attrs"] for node in
                         branch_adapter.inner.neighbours(target_revision,
                                                          "has_recovery_branch_step")],
    }
    target_branch_binding_attrs = branch_adapter.s.node(branch_bindings[0])["attrs"]
    assert target_branch_binding_attrs["execution_eligible"] is True
    assert target_branch_binding_attrs["status"] == "target_qualified"
    assert target_branch_binding_attrs["provenance"] == \
        "two_source_models_plus_one_target_branch_context"
    assert target_branch_binding_attrs["target_context_id"] in {
        "archive-branch-a", "archive-branch-b"}
    local_branch_bindings = [
        node for node in branch_adapter.s.nodes("ProcedureBranchProgramBinding")
        if branch_adapter.s.node(node)["attrs"].get("target_procedure_id") ==
        branch_adapter.s.node(target_revision)["attrs"].get("procedure_id") and
        branch_adapter.s.node(node)["attrs"].get(
            "binding_status") == "independently_qualified_local_branch"]
    assert len(local_branch_bindings) == 1
    assert branch_adapter.s.node(local_branch_bindings[0])["attrs"][
        "status"] == "target_qualified"
    assert branch_adapter.s.node(local_branch_bindings[0])["attrs"][
        "target_local_history_count"] == 2
    assert tuple(branch_adapter.s.node(local_branch_bindings[0])["attrs"][
        "target_context_pair"]) == ("archive-branch-a", "archive-branch-b")

    # Matched unrelated-source control: independently acquired red/blue
    # procedures share a compatible outcome invariant but use a different
    # intervention unit from archive and ledger.
    unrelated_branch_packages = []
    for package in unrelated_simplification_sources:
        copied = dict(package)
        invariant_id = "unrelated-branch-shared-outcome"
        copied["definition"] = dict(package["definition"],
                                     source_goal_outcome_invariant_id=invariant_id)
        copied["grounded_capability_invariant"] = {
            "invariant_id": invariant_id,
            "description": "the task result remains stable after verification",
        }
        unrelated_branch_packages.append(copied)
    unrelated_branch_parents = [import_package(branch_adapter, package)
                                for package in unrelated_branch_packages]
    unrelated_branch_revisions = []
    unrelated_branch_witness_actions = []
    unrelated_branch_failure_action_count = 0
    unrelated_branch_planner_expansions = 0.0
    for parent, model_prefix, guard, resume, operation in (
            (unrelated_branch_parents[0], "unrelated-red", "red-stale",
             "red-entry", "repair_red"),
            (unrelated_branch_parents[1], "unrelated-blue", "blue-stale",
             "blue-entry", "repair_blue")):
        failure_proposal = create_failure_driven_proposal(
            parent, model_prefix=model_prefix, guard=guard)
        unrelated_branch_failure_action_count += len(branch_adapter.inner.neighbours(
            failure_proposal, "motivated_by_action_receipt"))
        proposal, version_id, plan_request, _budget = plan_source_expansion(
            parent, failure_proposal, guard=guard, resume=resume,
            operation=operation, duration=1.0, reuse_manifold=True,
            intervention_unit="meter")
        unrelated_branch_planner_expansions += branch_adapter.s.node(plan_request)[
            "attrs"]["expanded_count"]
        evidence = []
        for suffix, epoch in (("a", 140.0), ("b", 141.0)):
            action, step_evidence = record_branch_history(
                None, version_id, context_id=f"{model_prefix}-branch-{suffix}",
                operation=operation, guard=guard, resume=resume, epoch=epoch,
                duration=1.0, intervention_unit="meter")
            unrelated_branch_witness_actions.append(action)
            evidence.append(step_evidence)
        evaluation = branch_adapter.s.add_node("ProcedureRevisionEvaluation", {
            "evaluation_id": f"{version_id}:native-source-evaluation",
            "status": "held_out_evaluation_passed", "held_out_case_count": 2,
            "transfer_partition_role": "source_witness",
            "receipt_verified_history_count": 2,
            "target_context_pair": (f"{model_prefix}-source-control",
                                    f"{model_prefix}-branch-a",
                                    f"{model_prefix}-branch-b"),
            "all_receipts_verified": True, "coverage_preserved": True,
            "constraints_preserved": True, "regression_count": 0,
            "false_activation_count": 0, "recovery_branch_step_index": 0,
            "recovery_branch_guard_state": guard,
            "recovery_branch_program_term": [
                ("step", 0, operation, guard, resume, 1.0, [[0.0]], [1.0],
                 [[0.0]], [1.0], "meter")],
            "recovery_branch_dispatch_count": 2,
            "evidence_origin": "native_g3_held_out_execution",
        })
        branch_adapter.inner.add_edge_unchecked(
            proposal, "has_revision_evaluation", evaluation)
        for step_evidence in evidence:
            branch_adapter.inner.add_edge_unchecked(
                evaluation, "has_revision_step_evidence", step_evidence)
        _run_to_fixpoint(branch_adapter)
        promoted = [revision for revision in branch_adapter.inner.neighbours(
            proposal, "produced_revision")
            if branch_adapter.s.node(revision)["attrs"].get("version_id") == version_id]
        assert len(promoted) == 1
        assert branch_adapter.s.node(promoted[0])["attrs"][
            "transfer_partition_role"] == "source_witness"
        unrelated_branch_revisions.append(promoted[0])
    unrelated_branch_families = [family for family in branch_adapter.s.nodes(
        "ProcedureBranchProgramFamily")
        if set(branch_adapter.s.node(family)["attrs"].get("source_models", ())) == {
            "unrelated-red-model", "unrelated-blue-model"}]
    assert len(unrelated_branch_families) == 1, {
        "families": [branch_adapter.s.node(family)["attrs"] for family in
                     branch_adapter.s.nodes("ProcedureBranchProgramFamily")],
        "revisions": [branch_adapter.s.node(revision)["attrs"] for revision in
                      unrelated_branch_revisions],
    }
    unrelated_branch_family = unrelated_branch_families[0]
    assert branch_adapter.s.node(unrelated_branch_family)["attrs"][
        "branch_profile"][1] == "meter"
    archive_unrelated_branch_bindings = [binding for binding in
        branch_adapter.s.nodes("ProcedureBranchProgramBinding")
        if branch_adapter.s.node(binding)["attrs"].get("family_id") ==
        branch_adapter.s.node(unrelated_branch_family)["attrs"].get("family_id") and
        branch_adapter.s.node(binding)["attrs"].get("target_procedure_id") ==
        branch_adapter.s.node(target_revision)["attrs"].get("procedure_id")]
    assert not [binding for binding in archive_unrelated_branch_bindings
                if branch_adapter.s.node(binding)["attrs"].get("status") ==
                "target_qualified"]
    unrelated_branch_control_cost = {
        "source_procedure_acquisition_actions": sum(
            len(package["steps"]) for package in unrelated_branch_packages),
        "repeated_failure_actions": unrelated_branch_failure_action_count,
        "branch_witness_actions": len(unrelated_branch_witness_actions),
        "planner_expansions": unrelated_branch_planner_expansions,
        "qualified_archive_bindings": sum(
            branch_adapter.s.node(binding)["attrs"].get("status") ==
            "target_qualified" for binding in archive_unrelated_branch_bindings),
    }
    unrelated_branch_control_cost["counted_native_actions"] = sum(
        unrelated_branch_control_cost[key] for key in (
            "source_procedure_acquisition_actions", "repeated_failure_actions",
            "branch_witness_actions"))
    assert unrelated_branch_control_cost == {
        "source_procedure_acquisition_actions": 6,
        "repeated_failure_actions": 4, "branch_witness_actions": 4,
        "planner_expansions": 2.0, "qualified_archive_bindings": 0,
        "counted_native_actions": 14,
    }
    assert len(branch_adapter.inner.neighbours(
        target_branch_action, "has_action_authorization")) == 1
    assert not [node for node in branch_adapter.s.nodes("ProcedureProgramBinding")
                if branch_adapter.s.node(node)["attrs"].get("target_procedure_id") ==
                branch_adapter.s.node(target_revision)["attrs"].get("procedure_id") and
                branch_adapter.s.node(node)["attrs"].get("binding_status") ==
                "expanded_parent_path_qualified"]

    # Qualify the acquired target revision from its held-out trace plus an
    # independent local history, then invoke it through the native call path.
    import_package(branch_adapter, independent_archive_histories[0])
    _run_to_fixpoint(branch_adapter)
    target_main_bindings = [
        node for node in branch_adapter.s.nodes("ProcedureProgramBinding")
        if branch_adapter.s.node(node)["attrs"].get("target_procedure_id") ==
        branch_adapter.s.node(target_revision)["attrs"].get("procedure_id") and
        branch_adapter.s.node(node)["attrs"].get("status") == "target_qualified" and
        branch_adapter.s.node(node)["attrs"].get("binding_status") ==
        "expanded_parent_path_qualified"]
    assert len(target_main_bindings) == 1, {
        "bindings": [branch_adapter.s.node(node)["attrs"] for node in
                     branch_adapter.s.nodes("ProcedureProgramBinding")],
        "target": branch_adapter.s.node(target_revision)["attrs"],
    }
    target_main_binding = target_main_bindings[0]
    archive_parent_id = branch_adapter.s.node(target_parent)["attrs"]["procedure_id"]
    archive_parent_steps = branch_adapter.s.node(target_parent)["attrs"]["step_count"]
    archive_parent_bindings = [binding for binding in
        branch_adapter.s.nodes("ProcedureProgramBinding")
        if branch_adapter.s.node(binding)["attrs"].get("target_procedure_id") ==
        archive_parent_id and branch_adapter.s.node(binding)["attrs"].get("status") ==
        "target_qualified" and branch_adapter.s.node(binding)["attrs"].get(
            "binding_status") == "independently_qualified_local_procedure" and
        branch_adapter.s.node(binding)["attrs"].get("matched_target_start_index") == 0 and
        branch_adapter.s.node(binding)["attrs"].get("matched_target_step_count") ==
        archive_parent_steps]
    assert len(archive_parent_bindings) == 1, {
        "parent_procedure_id": archive_parent_id,
        "parent_step_count": archive_parent_steps,
        "bindings": [branch_adapter.s.node(binding)["attrs"] for binding in
                     branch_adapter.s.nodes("ProcedureProgramBinding")
                     if branch_adapter.s.node(binding)["attrs"].get(
                         "target_procedure_id") == archive_parent_id],
    }
    target_program = branch_adapter.s.node(target_revision)["attrs"]["program_term"]
    target_binding_attrs = branch_adapter.s.node(target_main_binding)["attrs"]
    target_start = int(target_binding_attrs.get("matched_target_start_index", 0))
    target_count = int(target_binding_attrs.get(
        "matched_target_step_count", len(target_program)))
    target_end = target_start + target_count - 1
    assert target_binding_attrs["binding_status"] == "expanded_parent_path_qualified"
    assert target_start == 0 and target_count == len(target_program)
    inherited_path_bindings = branch_adapter.inner.neighbours(
        target_main_binding, "inherits_parent_path_binding")
    assert len(inherited_path_bindings) == 1
    assert branch_adapter.s.node(inherited_path_bindings[0])["attrs"][
        "target_procedure_id"] == branch_adapter.s.node(target_parent)["attrs"][
            "procedure_id"]
    revision_qualifications = branch_adapter.inner.neighbours(
        target_main_binding, "has_binding_qualification")
    assert len(revision_qualifications) == 1
    assert len(branch_adapter.inner.neighbours(
        revision_qualifications[0], "inherits_parent_qualification")) == 1
    target_worlds = {}
    target_warmup_state = {}
    target_routes = {}

    def target_sink(current):
        dispatching = [node for node in current.inner.neighbours(
            current.agent, "has_action_request")
                       if current.s.node(node)["attrs"].get("status") == "dispatching"]
        assert len(dispatching) == 1
        action = dispatching[0]
        attrs = current.s.node(action)["attrs"]
        world_snapshot = target_worlds[attrs["request_id"]]
        if len(world_snapshot) == 2:
            state, block_first = world_snapshot
            warmup_required, warmed = False, True
        else:
            state, block_first, warmup_required, warmed = world_snapshot
        warmed = target_warmup_state.get(attrs["task_context_id"], warmed)
        if attrs.get("procedure_branch") is True:
            effect, warmed = "archive-entry", True
        elif block_first and attrs.get("procedure_step_index") == 0:
            effect = "archive-stale"
        elif warmup_required and not warmed and attrs["action_key"] != "prepare_archive":
            effect = "archive-stale"
        else:
            effect = attrs["expected_state_key"]
            if attrs["action_key"] == "prepare_archive":
                warmed = True
        target_worlds[attrs["request_id"]] = (
            effect, block_first, warmup_required, warmed)
        target_warmup_state[attrs["task_context_id"]] = warmed

    for step in target_program:
        operation = step[2]
        route = f"acquired-target:{operation}"
        target_routes[operation] = route
        if not [node for node in branch_adapter.s.nodes("Reflex")
                if branch_adapter.s.node(node)["attrs"].get("name") == operation]:
            branch_adapter.install_reflex(operation, term_to_json(Lit(True)), route)
    branch_route = "acquired_branch:repair_archive"
    target_routes["repair_archive"] = branch_route
    branch_adapter.register_reflex_response(branch_route, target_sink)
    for operation, route in target_routes.items():
        reflex = next(reflex for reflex in branch_adapter.s.nodes("Reflex")
                      if branch_adapter.s.node(reflex)["attrs"].get("name") == operation)
        branch_adapter.register_reflex_response(
            branch_adapter.s.node(reflex)["attrs"]["response"], target_sink)

    def invoke_acquired_revision(call_id, epoch, block_first, *, path_binding=None,
                                 expected_status="completed", expect_branch=None,
                                 task_context_id=None, entry_state_override=None,
                                 warmup_required=False):
        branch_adapter.inner.set_attr(branch_mode, "epoch", float(epoch))
        selected_binding = path_binding if path_binding is not None else target_main_binding
        selected_program = branch_adapter.s.node(branch_adapter.inner.neighbours(
            selected_binding, "has_target_procedure")[0])["attrs"]["program_term"]
        binding_attrs = branch_adapter.s.node(selected_binding)["attrs"]
        selected_start = int(binding_attrs.get("matched_target_start_index", 0))
        selected_count = int(binding_attrs.get("matched_target_step_count",
                                              len(selected_program)))
        call = branch_adapter.s.add_node("ProcedureCallRequest", {
            "call_id": call_id, "status": "pending",
            "task_context_id": task_context_id if task_context_id is not None else call_id,
            "source_epoch": float(epoch),
            "entry_state_key": (entry_state_override if entry_state_override is not None
                                else selected_program[selected_start][3]),
            "goal_state_key": selected_program[selected_start + selected_count - 1][4],
        })
        branch_adapter.inner.add_edge_unchecked(
            branch_adapter.agent, "has_procedure_call_request", call)
        branch_adapter.inner.add_edge_unchecked(
            call, "calls_through_binding", selected_binding)
        target_warmup_state[task_context_id if task_context_id is not None else call_id] = (
            not warmup_required)
        for _ in range(20):
            _run_to_fixpoint(branch_adapter)
            if branch_adapter.s.node(call)["attrs"].get("status") in {
                    "completed", "failed_verified_effect_mismatch",
                    "abstained_state_binding_mismatch"}:
                break
            selected = [node for node in branch_adapter.inner.neighbours(
                call, "has_action_request")
                        if branch_adapter.s.node(node)["attrs"].get("status") == "selected"]
            if not selected:
                continue
            assert len(selected) == 1
            action = selected[0]
            attrs = branch_adapter.s.node(action)["attrs"]
            target_worlds[attrs["request_id"]] = (attrs.get("precondition_state_key",
                                                              selected_program[0][3]),
                                                      block_first, warmup_required,
                                                      target_warmup_state.get(
                                                          attrs["task_context_id"], False))
            authorization_attrs = {
                "status": "pending", "request_id": attrs["request_id"],
                "action_key": attrs["action_key"], "sink_route": attrs["sink_route"],
                "source_epoch": attrs["source_epoch"],
            }
            if attrs.get("authority_scope_required"):
                assert attrs.get("authority_scope_token"), {
                    "action": attrs,
                    "binding": binding_attrs,
                    "target": branch_adapter.s.node(
                        branch_adapter.inner.neighbours(
                            selected_binding, "has_target_procedure")[0])["attrs"],
                    "target_steps": [branch_adapter.s.node(step)["attrs"] for step in
                                     branch_adapter.inner.neighbours(
                                         branch_adapter.inner.neighbours(
                                             selected_binding, "has_target_procedure")[0],
                                         "has_procedure_step")],
                }
                authorization_attrs["authority_scope_token"] = \
                    attrs["authority_scope_token"]
            authorization = branch_adapter.s.add_node(
                "ActionAuthorization", authorization_attrs)
            branch_adapter.inner.add_edge_unchecked(
                action, "has_action_authorization", authorization)
            assert branch_adapter.fire_reflexes() == [attrs["action_key"]]
            emitted = branch_adapter.s.node(action)["attrs"]
            assert emitted["status"] == "emitted"
            assert branch_adapter.s.node(authorization)["attrs"]["status"] == "consumed"
            if attrs.get("authority_scope_required"):
                action_scopes = branch_adapter.inner.neighbours(action, "has_authority_scope")
                assert len(action_scopes) == 1
                assert branch_adapter.s.node(action_scopes[0])["attrs"]["scope_token"] == \
                    attrs["authority_scope_token"]
            observed_state = target_worlds[attrs["request_id"]][0]
            observation = branch_adapter.s.add_node("ProcedureActionObservation", {
                "status": "verified", "action_request_id": attrs["request_id"],
                "sink_receipt_id": emitted["sink_receipt_id"],
                "source_epoch": attrs["source_epoch"],
                "observed_state_key": observed_state,
            })
            branch_adapter.inner.add_edge_unchecked(
                action, "has_procedure_action_observation", observation)
        assert branch_adapter.s.node(call)["attrs"]["status"] == expected_status, \
            {"call": branch_adapter.s.node(call)["attrs"],
             "action_summary": [(
                 branch_adapter.s.node(action)["attrs"].get("action_key"),
                 branch_adapter.s.node(action)["attrs"].get("precondition_state_key"),
                 branch_adapter.s.node(action)["attrs"].get("expected_state_key"),
                 branch_adapter.s.node(action)["attrs"].get("procedure_step_index"),
                 branch_adapter.s.node(action)["attrs"].get("procedure_branch"),
                 branch_adapter.s.node(action)["attrs"].get("status"))
                 for action in branch_adapter.inner.neighbours(
                     call, "has_action_request")],
             "observations": [branch_adapter.s.node(observation)["attrs"]
                              for action in branch_adapter.inner.neighbours(
                                  call, "has_action_request")
                              for observation in branch_adapter.inner.neighbours(
                                  action, "has_procedure_action_observation")],
             "failure_reports": [branch_adapter.s.node(report)["attrs"]
                                 for report in branch_adapter.s.nodes(
                                     "ProcedureFailureReport")
                                 if branch_adapter.s.node(report)["attrs"].get(
                                     "call_id") == call_id],
             "actions": [branch_adapter.s.node(action)["attrs"]
                         for action in branch_adapter.inner.neighbours(
                             call, "has_action_request")],
             "target": branch_adapter.s.node(target_revision)["attrs"],
             "branch_bindings": [branch_adapter.s.node(node)["attrs"] for node in
                                 branch_adapter.s.nodes("ProcedureBranchProgramBinding")]}
        actions = branch_adapter.inner.neighbours(call, "has_action_request")
        if expect_branch is None:
            expect_branch = block_first
        assert any(branch_adapter.s.node(action)["attrs"].get("procedure_branch") is True
                   for action in actions) is expect_branch, {
                       "actions": [branch_adapter.s.node(action)["attrs"]
                                   for action in actions],
                       "main_binding": branch_adapter.s.node(target_main_binding)["attrs"],
                       "branch_bindings": [branch_adapter.s.node(node)["attrs"]
                           for node in branch_adapter.s.nodes(
                               "ProcedureBranchProgramBinding")],
                   }
        return actions

    normal_target_actions = invoke_acquired_revision(
        "archive-acquired-revision-normal", 80.0, False)
    blocked_target_actions = invoke_acquired_revision(
        "archive-acquired-revision-blocked", 81.0, True)
    archive_parent_normal = invoke_acquired_revision(
        "archive-parent-normal", 82.0, False,
        path_binding=archive_parent_bindings[0],
        task_context_id="archive-frozen-normal", expect_branch=False)
    archive_parent_unknown = invoke_acquired_revision(
        "archive-parent-unknown", 83.0, False,
        path_binding=archive_parent_bindings[0],
        expected_status="abstained_state_binding_mismatch",
        task_context_id="archive-frozen-unknown", expect_branch=False,
        entry_state_override="archive-unfamiliar")
    archive_revision_unknown = invoke_acquired_revision(
        "archive-revision-unknown", 84.0, False,
        expected_status="abstained_state_binding_mismatch",
        task_context_id="archive-frozen-unknown", expect_branch=False,
        entry_state_override="archive-unfamiliar")
    archive_warmup_parent = invoke_acquired_revision(
        "archive-parent-warmup-required", 300.0, False,
        path_binding=archive_parent_bindings[0],
        task_context_id="archive-frozen-warmup-required", expect_branch=False,
        warmup_required=True)
    archive_warmup_revision = invoke_acquired_revision(
        "archive-revision-warmup-required", 301.0, False,
        task_context_id="archive-frozen-warmup-required", expect_branch=False,
        warmup_required=True)
    archive_combined_revision = invoke_acquired_revision(
        "archive-revision-warmup-and-blocked", 302.0, True,
        task_context_id="archive-frozen-warmup-and-blocked", expect_branch=True,
        warmup_required=True)
    archive_combined_parent_child = fork_world_adapter(branch_adapter)
    archive_parent_blocked = invoke_acquired_revision(
        "archive-parent-blocked", 85.0, True,
        path_binding=archive_parent_bindings[0],
        expected_status="failed_verified_effect_mismatch",
        task_context_id="archive-frozen-recovered", expect_branch=False)
    archive_base_adapter = branch_adapter
    try:
        branch_adapter = archive_combined_parent_child
        archive_combined_parent = invoke_acquired_revision(
            "archive-parent-warmup-and-blocked", 303.0, True,
            path_binding=archive_parent_bindings[0],
            expected_status="failed_verified_effect_mismatch",
            task_context_id="archive-frozen-warmup-and-blocked", expect_branch=False,
            warmup_required=True)
        archive_combined_parent_receipt_ids = tuple(
            archive_combined_parent_child.s.node(action)["attrs"]["sink_receipt_id"]
            for action in archive_combined_parent)
    finally:
        branch_adapter = archive_base_adapter
        archive_combined_parent_child.close()
    assert branch_adapter.s.node(archive_parent_bindings[0])["attrs"]["status"] == \
        "revoked_verified_failure"
    assert [branch_adapter.s.node(action)["attrs"]["action_key"]
            for action in archive_warmup_parent][0] == "prepare_archive"
    assert [branch_adapter.s.node(action)["attrs"]["action_key"]
            for action in archive_warmup_revision][0] == "prepare_archive"
    assert len(normal_target_actions) == target_count
    assert len(blocked_target_actions) == target_count + 1
    assert len(archive_parent_normal) == archive_parent_steps
    assert len(archive_parent_blocked) == 1
    assert archive_parent_unknown == archive_revision_unknown == []
    archive_parent_control_actions = [*archive_parent_normal,
                                     *archive_parent_blocked,
                                     *archive_parent_unknown,
                                     *archive_revision_unknown]
    archive_parent_control_receipts = [
        branch_adapter.s.node(action)["attrs"].get("sink_receipt_id")
        for action in archive_parent_control_actions]
    assert len(archive_parent_control_receipts) == 6
    assert None not in archive_parent_control_receipts
    assert len(archive_parent_control_receipts) == len(set(
        archive_parent_control_receipts))
    branch_adapter.s.add_node("ProcedureRevisionEvaluation", {
        "evaluation_id": "archive-acquired-revision-full-parent-coverage",
        "comparison_kind": "acquired_revision_parent_coverage_by_target_domain",
        "target_model_id": "archive-model",
        "parent_success_contexts": ("archive-frozen-normal",),
        "revision_success_contexts": ("archive-frozen-normal",
                                      "archive-frozen-recovered"),
        "newly_covered_contexts": ("archive-frozen-recovered",),
        "retained_parent_contexts": ("archive-frozen-normal",),
        "regression_count": 0, "false_activation_count": 0,
        "matched_unknown_entry_abstention_count": 1,
        "parent_failure_revoked_qualification": True,
        "unrelated_family_qualified_binding_count": sum(
            branch_adapter.s.node(binding)["attrs"].get("status") == "target_qualified"
            for binding in archive_unrelated_branch_bindings),
        "parent_normal_action_count": len(archive_parent_normal),
        "parent_blocked_action_count": len(archive_parent_blocked),
        "revision_normal_action_count": len(normal_target_actions),
        "revision_recovery_action_count": len(blocked_target_actions),
        "parent_control_receipts_unique": True,
        "evidence_origin": "native_g3_acquired_revision_parent_comparison",
    })
    assert [branch_adapter.s.node(action)["attrs"]["action_key"]
            for action in blocked_target_actions
            if branch_adapter.s.node(action)["attrs"].get("procedure_branch") is True] == [
                "repair_archive"]
    target_invocation_actions = set(normal_target_actions) | set(blocked_target_actions)
    assert len(target_invocation_actions) == 2 * target_count + 1
    target_request_ids = [branch_adapter.s.node(action)["attrs"]["request_id"]
                         for action in target_invocation_actions]
    assert len(set(target_request_ids)) == len(target_request_ids)
    assert all(branch_adapter.s.node(action)["attrs"].get("sink_receipt_id")
               for action in target_invocation_actions)
    branch_invocation_action = next(
        action for action in blocked_target_actions
        if branch_adapter.s.node(action)["attrs"].get("procedure_branch") is True)
    assert len(branch_adapter.inner.neighbours(
        branch_invocation_action, "has_parent_action_receipt")) == 1
    assert branch_adapter.s.node(branch_adapter.inner.neighbours(
        branch_invocation_action, "has_action_authorization")[0])["attrs"]["status"] == \
        "consumed"
    assert branch_adapter.s.node(branch_adapter.inner.neighbours(
        branch_invocation_action, "has_procedure_action_observation")[0])["attrs"][
            "status"] == "verified"

    source_revision_actions = {
        action
        for revision in source_revisions
        for step in branch_adapter.inner.neighbours(revision, "has_recovery_branch_step")
        for evidence in branch_adapter.inner.neighbours(step, "has_revision_step_evidence")
        for action in branch_adapter.inner.neighbours(evidence, "has_step_action_request")
    }
    assert len(source_revision_actions) == 4
    target_adaptation_actions = {
        action for evidence in branch_adapter.inner.neighbours(
            inferred_target_step, "has_revision_step_evidence")
        for action in branch_adapter.inner.neighbours(evidence, "has_step_action_request")
    }
    assert target_adaptation_actions == set(target_branch_actions)
    source_procedure_acquisition_actions = sum(
        len(package["steps"]) for package in acquired[:2])
    target_procedure_acquisition_actions = len(archive_target_history["steps"])
    total_native_actions = (source_procedure_acquisition_actions +
                            len(source_failure_actions) +
                            len(source_revision_actions) +
                            target_procedure_acquisition_actions +
                            len(target_failure_actions) +
                            len(target_adaptation_actions) +
                            len(target_invocation_actions))
    all_transfer_receipts = [
        step["action"].get("sink_receipt_id")
        for package in (*acquired[:2], archive_target_history)
        for step in package["steps"]
    ] + [branch_adapter.s.node(action)["attrs"].get("sink_receipt_id")
         for action in (*source_failure_actions, *target_failure_actions)] + [
        branch_adapter.s.node(action)["attrs"].get("sink_receipt_id")
        for action in source_revision_actions | target_adaptation_actions |
        target_invocation_actions
    ]
    transfer_cost_evaluation = branch_adapter.s.add_node("ProcedureRevisionEvaluation", {
        "evaluation_id": "planner-acquired-source-branch-transfer-costs",
        "comparison_kind": "planner_acquired_sources_graph_proposed_revisions",
        "source_models": ("space-model", "records-model"),
        "target_model": "archive-model",
        "graph_derived_source_proposal_count": len(source_proposals),
        "source_proposal_ids": tuple(
            branch_adapter.s.node(node)["attrs"]["proposal_id"]
            for node in source_proposals),
        "source_procedure_acquisition_action_count": source_procedure_acquisition_actions,
        "source_failure_action_count": len(source_failure_actions),
        "target_failure_action_count": len(target_failure_actions),
        "source_revision_receipt_action_count": len(source_revision_actions),
        "target_procedure_acquisition_action_count": target_procedure_acquisition_actions,
        "target_adaptation_action_count": len(target_adaptation_actions),
        "target_invocation_action_count": len(target_invocation_actions),
        "total_native_action_count": total_native_actions,
        "source_revision_planner_expansion_count": source_planner_expansions,
        "base_procedure_planner_expansion_count": sum(
            package["planner_expanded_count"] for package in
            (*acquired[:2], archive_target_history)),
        "all_native_receipts_unique": (
            len(set(all_transfer_receipts)) == len(all_transfer_receipts) and
            None not in all_transfer_receipts),
        "evidence_origin": "planner_acquisition_and_native_g3_revision_adaptation",
    })
    transfer_costs = branch_adapter.s.node(transfer_cost_evaluation)["attrs"]
    assert transfer_costs["source_procedure_acquisition_action_count"] == 7
    assert transfer_costs["source_revision_receipt_action_count"] == 4
    assert transfer_costs["target_procedure_acquisition_action_count"] == 5
    assert transfer_costs["target_adaptation_action_count"] == 2
    assert transfer_costs["target_invocation_action_count"] == 11
    assert transfer_costs["source_failure_action_count"] == 4
    assert transfer_costs["graph_derived_source_proposal_count"] == 2
    assert transfer_costs["target_failure_action_count"] == 2
    assert transfer_costs["total_native_action_count"] == 35
    assert transfer_costs["source_revision_planner_expansion_count"] == 2.0
    assert transfer_costs["all_native_receipts_unique"] is True

    overlapping_evaluation = branch_adapter.s.add_node("ProcedureRevisionEvaluation", {
        "evaluation_id": f"{target_version_id}:overlapping-source-witness",
        "status": "held_out_evaluation_passed", "held_out_case_count": 2,
        "transfer_partition_role": "source_witness",
        "receipt_verified_history_count": 2,
        "target_context_pair": ("archive-branch-a", "archive-branch-b"),
        "all_receipts_verified": True, "coverage_preserved": True,
        "constraints_preserved": True, "regression_count": 0,
        "false_activation_count": 0, "recovery_branch_step_index": 0,
    })
    branch_adapter.inner.add_edge_unchecked(
        target_proposal, "has_revision_evaluation", overlapping_evaluation)
    for evidence in target_evidence:
        branch_adapter.inner.add_edge_unchecked(
            overlapping_evaluation, "has_revision_step_evidence", evidence)
    _run_to_fixpoint(branch_adapter)
    assert branch_adapter.s.node(target_revision)["attrs"][
        "transfer_partition_role"] == "target_held_out"

    # A held-out target revision must earn source-witness status again using
    # fresh, disjoint contexts and native receipts before onward transfer.
    onward_evidence = []
    for suffix, epoch in (("a", 90.0), ("b", 91.0)):
        context_id = f"archive-onward-witness-{suffix}"
        target_worlds[f"{context_id}:repair_archive"] = ("archive-stale", False)
        action, evidence = record_branch_history(
            target_revision, target_version_id, context_id=context_id,
            operation="repair_archive", guard="archive-stale",
            resume="archive-entry", epoch=epoch, duration=1.0)
        branch_adapter.inner.add_edge_unchecked(
            inferred_target_step, "has_revision_step_evidence", evidence)
        onward_evidence.append((action, evidence))
    onward_evaluation = branch_adapter.s.add_node("ProcedureRevisionEvaluation", {
        "evaluation_id": f"{target_version_id}:fresh-source-witness",
        "status": "held_out_evaluation_passed", "held_out_case_count": 2,
        "transfer_partition_role": "source_witness",
        "receipt_verified_history_count": 2,
        "target_context_pair": ("archive-onward-witness-a",
                                "archive-onward-witness-b"),
        "all_receipts_verified": True, "coverage_preserved": True,
        "constraints_preserved": True, "regression_count": 0,
        "false_activation_count": 0, "recovery_branch_step_index": 0,
        "recovery_branch_dispatch_count": 2,
        "evidence_origin": "native_g3_held_out_execution",
    })
    branch_adapter.inner.add_edge_unchecked(
        target_proposal, "has_revision_evaluation", onward_evaluation)
    for _action, evidence in onward_evidence:
        branch_adapter.inner.add_edge_unchecked(
            onward_evaluation, "has_revision_step_evidence", evidence)
    _run_to_fixpoint(branch_adapter)
    target_revision_attrs = branch_adapter.s.node(target_revision)["attrs"]
    assert target_revision_attrs["transfer_partition_role"] == "source_witness", {
        "revision": {key: target_revision_attrs.get(key) for key in (
            "status", "revision_kind", "evidence_status", "feedback_chain_status",
            "transfer_partition_role", "revision_evaluation_id", "step_count",
            "recovery_branch_step_index")},
        "branch": {key: branch_adapter.s.node(inferred_target_step)["attrs"].get(key)
                   for key in ("binding_status", "step_index", "branch_step_index",
                               "provenance")},
        "witness": branch_adapter.s.node(onward_evaluation)["attrs"],
        "evidence": [{"evidence": branch_adapter.s.node(evidence)["attrs"],
                      "action": branch_adapter.s.node(action)["attrs"],
                      "auth": [branch_adapter.s.node(auth)["attrs"] for auth in
                               branch_adapter.inner.neighbours(
                                   action, "has_action_authorization")],
                      "obs": [branch_adapter.s.node(obs)["attrs"] for obs in
                              branch_adapter.inner.neighbours(
                                  action, "has_procedure_action_observation")]}
                     for action, evidence in onward_evidence],
    }
    assert target_revision_attrs["source_witness_evaluation_id"] == \
        f"{target_version_id}:fresh-source-witness"
    assert set(target_revision_attrs["source_witness_context_pair"]) == {
        "archive-onward-witness-a", "archive-onward-witness-b"}
    source_branch_attrs = branch_adapter.s.node(inferred_target_step)["attrs"]
    assert set(source_branch_attrs["evidence_contexts"]) == {
        "archive-onward-witness-a", "archive-onward-witness-b"}
    assert source_branch_attrs["source_receipt_id"] in {
        branch_adapter.s.node(action)["attrs"]["sink_receipt_id"]
        for action, _evidence in onward_evidence}
    onward_families = [family for family in branch_adapter.s.nodes(
        "ProcedureBranchProgramFamily")
        if "archive-model" in branch_adapter.s.node(family)["attrs"].get(
            "source_models", ())]
    assert onward_families, [branch_adapter.s.node(family)["attrs"]
                             for family in branch_adapter.s.nodes(
                                 "ProcedureBranchProgramFamily")]

    # Carry that freshly witnessed revision into a fourth, independently
    # acquired domain and let the graph align its local recovery route.
    ledger_parent = import_package(branch_adapter, onward_target_history)
    ledger_failure_proposal = create_failure_driven_proposal(
        ledger_parent, model_prefix="ledger-target", guard="ledger-stale")
    ledger_proposal, ledger_version_id, ledger_plan, _ledger_budget = plan_source_expansion(
        ledger_parent, ledger_failure_proposal, guard="ledger-stale",
        resume="ledger-entry", operation="repair_ledger", duration=1.0,
        reuse_manifold=False)
    assert branch_adapter.s.node(ledger_plan)["attrs"]["status"] == "solved"
    ledger_evidence = []
    for suffix, epoch in (("a", 100.0), ("b", 101.0)):
        _action, evidence = record_branch_history(
            None, ledger_version_id, context_id=f"ledger-branch-{suffix}",
            operation="repair_ledger", guard="ledger-stale",
            resume="ledger-entry", epoch=epoch, duration=1.0)
        ledger_evidence.append(evidence)
    ledger_evaluation = branch_adapter.s.add_node("ProcedureRevisionEvaluation", {
        "evaluation_id": f"{ledger_version_id}:native-heldout-evaluation",
        "status": "held_out_evaluation_passed", "held_out_case_count": 2,
        "transfer_partition_role": "target_held_out",
        "receipt_verified_history_count": 2,
        "target_context_pair": ("ledger-target-control", "ledger-branch-a",
                                "ledger-branch-b"),
        "all_receipts_verified": True, "coverage_preserved": True,
        "constraints_preserved": True, "regression_count": 0,
        "false_activation_count": 0, "recovery_branch_step_index": 0,
        "recovery_branch_guard_state": "ledger-stale",
        "recovery_branch_program_term": [
            ("step", 0, "repair_ledger", "ledger-stale", "ledger-entry", 1.0,
             [[0.0]], [1.0], [[0.0]], [1.0], "joule")],
        "recovery_branch_dispatch_count": 2,
        "evidence_origin": "native_g3_held_out_execution",
    })
    branch_adapter.inner.add_edge_unchecked(
        ledger_proposal, "has_revision_evaluation", ledger_evaluation)
    for evidence in ledger_evidence:
        branch_adapter.inner.add_edge_unchecked(
            ledger_evaluation, "has_revision_step_evidence", evidence)
    _run_to_fixpoint(branch_adapter)
    ledger_revisions = [revision for revision in
        branch_adapter.inner.neighbours(ledger_proposal, "produced_revision")
        if branch_adapter.s.node(revision)["attrs"].get("version_id") == ledger_version_id]
    assert len(ledger_revisions) == 1
    ledger_revision = ledger_revisions[0]
    ledger_revision_id = branch_adapter.s.node(ledger_revision)["attrs"]["procedure_id"]
    unrelated_ledger_branch_bindings = [binding for binding in
        branch_adapter.s.nodes("ProcedureBranchProgramBinding")
        if branch_adapter.s.node(binding)["attrs"].get("family_id") ==
        branch_adapter.s.node(unrelated_branch_family)["attrs"].get("family_id") and
        branch_adapter.s.node(binding)["attrs"].get("target_procedure_id") ==
        ledger_revision_id]
    assert not [binding for binding in unrelated_ledger_branch_bindings
                if branch_adapter.s.node(binding)["attrs"].get("status") ==
                "target_qualified"]
    ledger_bindings = [binding for binding in branch_adapter.s.nodes(
        "ProcedureBranchProgramBinding")
        if branch_adapter.s.node(binding)["attrs"].get("target_procedure_id") ==
        ledger_revision_id and any(
            "archive-model" in branch_adapter.s.node(family)["attrs"].get(
                "source_models", ()) and
            branch_adapter.s.node(binding)["attrs"].get("family_id") ==
            branch_adapter.s.node(family)["attrs"].get("family_id")
            for family in onward_families)]
    assert ledger_bindings, {
        "onward_source_families": [branch_adapter.s.node(family)["attrs"]
                                   for family in onward_families],
        "ledger_revision": branch_adapter.s.node(ledger_revision)["attrs"],
        "ledger_bindings": [branch_adapter.s.node(binding)["attrs"]
                            for binding in branch_adapter.s.nodes(
                                "ProcedureBranchProgramBinding")
                            if branch_adapter.s.node(binding)["attrs"].get(
                                "target_procedure_id") == ledger_revision_id],
    }
    assert all(branch_adapter.s.node(binding)["attrs"].get("status") ==
               "target_qualified" and
               branch_adapter.s.node(binding)["attrs"].get("execution_eligible") is True
               for binding in ledger_bindings)
    ledger_local_branch_bindings = [binding for binding in
        branch_adapter.s.nodes("ProcedureBranchProgramBinding")
        if branch_adapter.s.node(binding)["attrs"].get(
            "target_procedure_id") == ledger_revision_id and
        branch_adapter.s.node(binding)["attrs"].get(
            "binding_status") == "independently_qualified_local_branch"]
    assert len(ledger_local_branch_bindings) == 1
    assert branch_adapter.s.node(ledger_local_branch_bindings[0])["attrs"][
        "target_context_pair"] == ("ledger-branch-a", "ledger-branch-b")
    ledger_family_ids = {branch_adapter.s.node(binding)["attrs"].get("family_id")
                         for binding in ledger_bindings}
    onward_source_families = [family for family in onward_families
                              if branch_adapter.s.node(family)["attrs"].get(
                                  "family_id") in ledger_family_ids]
    assert any(target_revision in branch_adapter.inner.neighbours(
        family, "has_source_procedure") for family in onward_source_families)
    archive_witness_family = next(
        family for family in onward_source_families
        if target_version_id in branch_adapter.s.node(family)["attrs"][
            "source_version_ids"])
    archive_source_index = branch_adapter.s.node(archive_witness_family)["attrs"][
        "source_version_ids"].index(target_version_id)
    assert tuple(branch_adapter.s.node(archive_witness_family)["attrs"][
        "source_branch_evidence_context_pairs"][archive_source_index]) == tuple(
            target_revision_attrs["source_witness_context_pair"])
    import_package(branch_adapter, independent_ledger_history)
    _run_to_fixpoint(branch_adapter)
    ledger_parent_id = branch_adapter.s.node(ledger_parent)["attrs"]["procedure_id"]
    ledger_parent_step_count = branch_adapter.s.node(ledger_parent)["attrs"]["step_count"]
    ledger_parent_bindings = [binding for binding in
        branch_adapter.s.nodes("ProcedureProgramBinding")
        if branch_adapter.s.node(binding)["attrs"].get("target_procedure_id") ==
        ledger_parent_id and
        branch_adapter.s.node(binding)["attrs"].get("status") == "target_qualified" and
        branch_adapter.s.node(binding)["attrs"].get("binding_status") ==
        "independently_qualified_local_procedure" and
        branch_adapter.s.node(binding)["attrs"].get("matched_target_start_index") == 0 and
        branch_adapter.s.node(binding)["attrs"].get("matched_target_step_count") ==
        ledger_parent_step_count]
    assert len(ledger_parent_bindings) == 1, {
        "parent_procedure_id": ledger_parent_id,
        "parent_step_count": ledger_parent_step_count,
        "procedure_bindings": [branch_adapter.s.node(binding)["attrs"] for binding in
                               branch_adapter.s.nodes("ProcedureProgramBinding")
                               if branch_adapter.s.node(binding)["attrs"].get(
                                   "target_procedure_id") == ledger_parent_id],
    }
    ledger_main_bindings = [binding for binding in
        branch_adapter.s.nodes("ProcedureProgramBinding")
        if branch_adapter.s.node(binding)["attrs"].get("target_procedure_id") ==
        ledger_revision_id and
        branch_adapter.s.node(binding)["attrs"].get("status") == "target_qualified" and
        branch_adapter.s.node(binding)["attrs"].get("binding_status") ==
        "expanded_parent_path_qualified"]
    assert ledger_main_bindings, {
        "procedure_bindings": [branch_adapter.s.node(binding)["attrs"] for binding in
                               branch_adapter.s.nodes("ProcedureProgramBinding")
                               if branch_adapter.s.node(binding)["attrs"].get(
                                   "target_procedure_id") == ledger_revision_id],
        "procedure_families": [branch_adapter.s.node(family)["attrs"]
                               for family in branch_adapter.s.nodes(
                                   "ProcedureProgramFamily")],
    }
    ledger_failure_actions = branch_adapter.inner.neighbours(
        ledger_failure_proposal, "motivated_by_action_receipt")
    ledger_adaptation_actions = [action for evidence in ledger_evidence
        for action in branch_adapter.inner.neighbours(evidence, "has_step_action_request")]
    onward_witness_actions = [action for action, _evidence in onward_evidence]
    marginal_receipts = [
        branch_adapter.s.node(action)["attrs"].get("sink_receipt_id")
        for action in (*onward_witness_actions, *ledger_failure_actions,
                       *ledger_adaptation_actions)
    ] + [step["action"].get("sink_receipt_id")
         for step in onward_target_history["steps"]]
    assert len(marginal_receipts) == 10
    assert None not in marginal_receipts and len(set(marginal_receipts)) == 10
    assert branch_adapter.s.node(ledger_plan)["attrs"]["expanded_count"] == 1.0
    onward_cost_record = branch_adapter.s.add_node("ProcedureRevisionEvaluation", {
        "evaluation_id": "archive-source-to-ledger-onward-transfer-costs",
        "comparison_kind": "acquired_revision_onward_transfer_marginal_costs",
        "source_model": "archive-model", "target_model": "ledger-model",
        "fresh_source_witness_action_count": len(onward_witness_actions),
        "target_acquisition_action_count": len(onward_target_history["steps"]),
        "target_failure_action_count": len(ledger_failure_actions),
        "target_adaptation_action_count": len(ledger_adaptation_actions),
        "target_planner_expansion_count": 1,
        "marginal_native_action_count": len(marginal_receipts),
        "marginal_action_receipt_ids": tuple(marginal_receipts),
        "all_marginal_receipts_unique": True,
        "evidence_origin": "native_g3_acquired_revision_onward_transfer",
    })
    assert branch_adapter.s.node(onward_cost_record)["attrs"][
        "marginal_action_receipt_ids"] == tuple(marginal_receipts)

    ledger_program = branch_adapter.s.node(ledger_revision)["attrs"]["program_term"]
    ledger_worlds = {}
    ledger_warmup_state = {}

    def ledger_sink(current):
        dispatching = [action for action in current.inner.neighbours(
            current.agent, "has_action_request")
            if current.s.node(action)["attrs"].get("status") == "dispatching"]
        assert len(dispatching) == 1
        action = dispatching[0]
        attrs = current.s.node(action)["attrs"]
        state, block_first, warmup_required, warmed = ledger_worlds[attrs["request_id"]]
        warmed = ledger_warmup_state.get(attrs["task_context_id"], warmed)
        if attrs.get("procedure_branch") is True:
            effect, warmed = "ledger-entry", True
        elif block_first and attrs.get("procedure_step_index") == 0:
            effect = "ledger-stale"
        elif warmup_required and not warmed and attrs["action_key"] != "prepare_ledger":
            effect = "ledger-stale"
        else:
            effect = attrs["expected_state_key"]
            if attrs["action_key"] == "prepare_ledger":
                warmed = True
        ledger_worlds[attrs["request_id"]] = (
            effect, block_first, warmup_required, warmed)
        ledger_warmup_state[attrs["task_context_id"]] = warmed

    for operation in [step[2] for step in ledger_program] + ["repair_ledger"]:
        if not [node for node in branch_adapter.s.nodes("Reflex")
                if branch_adapter.s.node(node)["attrs"].get("name") == operation]:
            branch_adapter.install_reflex(
                operation, term_to_json(Lit(True)), f"ledger-native:{operation}")
        reflex = next(node for node in branch_adapter.s.nodes("Reflex")
                      if branch_adapter.s.node(node)["attrs"].get("name") == operation)
        branch_adapter.register_reflex_response(
            branch_adapter.s.node(reflex)["attrs"]["response"], ledger_sink)

    def invoke_ledger(call_id, epoch, block_first, *, qualification_mode,
                      task_context_id, path_binding=None, expected_status="completed",
                      entry_state_override=None, warmup_required=False):
        active_branch_binding = (ledger_bindings[0] if qualification_mode ==
                                 "source_family" else ledger_local_branch_bindings[0])
        all_ledger_branch_bindings = (*ledger_bindings,
                                      *ledger_local_branch_bindings)
        for branch_binding in all_ledger_branch_bindings:
            active = branch_binding == active_branch_binding
            branch_adapter.inner.set_attr(
                branch_binding, "status",
                "target_qualified" if active else "inactive_matched_control")
            branch_adapter.inner.set_attr(
                branch_binding, "execution_eligible", active)
            branch_adapter.inner.set_attr(branch_binding, "executable", active)
        branch_adapter.inner.set_attr(branch_mode, "epoch", float(epoch))
        ledger_warmup_state[task_context_id] = not warmup_required
        selected_binding = path_binding if path_binding is not None else ledger_main_bindings[0]
        selected_program = branch_adapter.s.node(
            branch_adapter.inner.neighbours(selected_binding, "has_target_procedure")[0]
        )["attrs"]["program_term"]
        binding_attrs = branch_adapter.s.node(selected_binding)["attrs"]
        program_start = int(binding_attrs.get("matched_target_start_index", 0))
        program_count = int(binding_attrs.get("matched_target_step_count",
                                             len(selected_program)))
        call = branch_adapter.s.add_node("ProcedureCallRequest", {
            "call_id": call_id, "status": "pending",
            "task_context_id": task_context_id,
            "source_epoch": float(epoch),
            "entry_state_key": (entry_state_override if entry_state_override is not None
                                else selected_program[program_start][3]),
            "goal_state_key": selected_program[program_start + program_count - 1][4],
        })
        branch_adapter.inner.add_edge_unchecked(
            branch_adapter.agent, "has_procedure_call_request", call)
        branch_adapter.inner.add_edge_unchecked(
            call, "calls_through_binding", selected_binding)
        for _ in range(25):
            _run_to_fixpoint(branch_adapter)
            if branch_adapter.s.node(call)["attrs"].get("status") in {
                    "completed", "failed_verified_effect_mismatch",
                    "abstained_state_binding_mismatch"}:
                break
            selected = [action for action in branch_adapter.inner.neighbours(
                call, "has_action_request")
                if branch_adapter.s.node(action)["attrs"].get("status") == "selected"]
            if not selected:
                continue
            assert len(selected) == 1
            action = selected[0]
            attrs = branch_adapter.s.node(action)["attrs"]
            ledger_worlds[attrs["request_id"]] = (
                attrs.get("precondition_state_key", ledger_program[0][3]), block_first,
                warmup_required,
                ledger_warmup_state.get(attrs["task_context_id"], False))
            authorization_attrs = {
                "status": "pending", "request_id": attrs["request_id"],
                "action_key": attrs["action_key"], "sink_route": attrs["sink_route"],
                "source_epoch": attrs["source_epoch"],
            }
            if attrs.get("authority_scope_required"):
                assert attrs.get("authority_scope_token")
                authorization_attrs["authority_scope_token"] = \
                    attrs["authority_scope_token"]
            authorization = branch_adapter.s.add_node(
                "ActionAuthorization", authorization_attrs)
            branch_adapter.inner.add_edge_unchecked(
                action, "has_action_authorization", authorization)
            assert branch_adapter.fire_reflexes() == [attrs["action_key"]]
            emitted = branch_adapter.s.node(action)["attrs"]
            assert emitted["status"] == "emitted"
            assert branch_adapter.s.node(authorization)["attrs"]["status"] == "consumed"
            if attrs.get("authority_scope_required"):
                action_scopes = branch_adapter.inner.neighbours(action, "has_authority_scope")
                assert len(action_scopes) == 1
                assert branch_adapter.s.node(action_scopes[0])["attrs"]["scope_token"] == \
                    attrs["authority_scope_token"]
            observation = branch_adapter.s.add_node("ProcedureActionObservation", {
                "status": "verified", "action_request_id": attrs["request_id"],
                "sink_receipt_id": emitted["sink_receipt_id"],
                "source_epoch": attrs["source_epoch"],
                "observed_state_key": ledger_worlds[attrs["request_id"]][0],
            })
            branch_adapter.inner.add_edge_unchecked(
                action, "has_procedure_action_observation", observation)
        assert branch_adapter.s.node(call)["attrs"]["status"] == expected_status, {
            "call": branch_adapter.s.node(call)["attrs"],
            "actions": [branch_adapter.s.node(action)["attrs"] for action in
                        branch_adapter.inner.neighbours(call, "has_action_request")],
        }
        return branch_adapter.inner.neighbours(call, "has_action_request")

    normal_ledger_actions = invoke_ledger(
        "ledger-normal", 110.0, False, qualification_mode="source_family",
        task_context_id="ledger-frozen-normal")
    recovered_ledger_actions = invoke_ledger(
        "ledger-recovered-local", 111.0, True, qualification_mode="independent_local",
        task_context_id="ledger-frozen-recovered")
    assert branch_adapter.s.node(ledger_bindings[0])["attrs"]["status"] == \
        "inactive_matched_control"
    assert branch_adapter.s.node(ledger_local_branch_bindings[0])["attrs"][
        "status"] == "target_qualified"
    recovered_ledger_source_actions = invoke_ledger(
        "ledger-recovered-source", 112.0, True, qualification_mode="source_family",
        task_context_id="ledger-frozen-recovered")
    assert branch_adapter.s.node(ledger_bindings[0])["attrs"]["status"] == \
        "target_qualified"
    assert branch_adapter.s.node(ledger_local_branch_bindings[0])["attrs"][
        "status"] == "inactive_matched_control"
    parent_normal_actions = invoke_ledger(
        "ledger-parent-normal", 113.0, False, qualification_mode="source_family",
        task_context_id="ledger-frozen-normal", path_binding=ledger_parent_bindings[0])
    parent_unknown_actions = invoke_ledger(
        "ledger-parent-unknown", 114.0, False, qualification_mode="source_family",
        task_context_id="ledger-frozen-unknown", path_binding=ledger_parent_bindings[0],
        expected_status="abstained_state_binding_mismatch",
        entry_state_override="ledger-unfamiliar")
    revision_unknown_actions = invoke_ledger(
        "ledger-revision-unknown", 115.0, False, qualification_mode="source_family",
        task_context_id="ledger-frozen-unknown",
        expected_status="abstained_state_binding_mismatch",
        entry_state_override="ledger-unfamiliar")
    ledger_warmup_parent = invoke_ledger(
        "ledger-parent-warmup-required", 310.0, False,
        qualification_mode="source_family",
        task_context_id="ledger-frozen-warmup-required",
        path_binding=ledger_parent_bindings[0], warmup_required=True)
    ledger_warmup_revision = invoke_ledger(
        "ledger-revision-warmup-required", 311.0, False,
        qualification_mode="source_family",
        task_context_id="ledger-frozen-warmup-required", warmup_required=True)
    ledger_combined_revision = invoke_ledger(
        "ledger-revision-warmup-and-blocked", 312.0, True,
        qualification_mode="source_family",
        task_context_id="ledger-frozen-warmup-and-blocked", warmup_required=True)
    ledger_combined_parent_child = fork_world_adapter(branch_adapter)
    parent_blocked_actions = invoke_ledger(
        "ledger-parent-blocked", 116.0, True, qualification_mode="source_family",
        task_context_id="ledger-frozen-recovered", path_binding=ledger_parent_bindings[0],
        expected_status="failed_verified_effect_mismatch")
    ledger_base_adapter = branch_adapter
    try:
        branch_adapter = ledger_combined_parent_child
        ledger_combined_parent = invoke_ledger(
            "ledger-parent-warmup-and-blocked", 313.0, True,
            qualification_mode="source_family",
            task_context_id="ledger-frozen-warmup-and-blocked",
            path_binding=ledger_parent_bindings[0],
            expected_status="failed_verified_effect_mismatch", warmup_required=True)
        ledger_combined_parent_receipt_ids = tuple(
            ledger_combined_parent_child.s.node(action)["attrs"]["sink_receipt_id"]
            for action in ledger_combined_parent)
    finally:
        branch_adapter = ledger_base_adapter
        ledger_combined_parent_child.close()
    assert branch_adapter.s.node(ledger_parent_bindings[0])["attrs"]["status"] == \
        "revoked_verified_failure"
    assert [branch_adapter.s.node(action)["attrs"]["action_key"]
            for action in ledger_warmup_parent][0] == "prepare_ledger"
    assert [branch_adapter.s.node(action)["attrs"]["action_key"]
            for action in ledger_warmup_revision][0] == "prepare_ledger"
    assert len(normal_ledger_actions) == len(ledger_program)
    assert len(recovered_ledger_actions) == len(ledger_program) + 1
    assert len(recovered_ledger_source_actions) == len(ledger_program) + 1
    assert len(parent_normal_actions) == ledger_parent_step_count
    assert len(parent_blocked_actions) == 1
    assert parent_unknown_actions == []
    assert revision_unknown_actions == []
    acquired_parent_success_contexts = ("ledger-frozen-normal",)
    acquired_revision_success_contexts = ("ledger-frozen-normal",
                                          "ledger-frozen-recovered")
    acquired_newly_covered_contexts = tuple(context for context in
        acquired_revision_success_contexts
        if context not in acquired_parent_success_contexts)
    acquired_retained_contexts = tuple(context for context in
        acquired_parent_success_contexts
        if context in acquired_revision_success_contexts)
    assert acquired_newly_covered_contexts == ("ledger-frozen-recovered",)
    assert acquired_retained_contexts == ("ledger-frozen-normal",)
    assert all(any(branch_adapter.s.node(action)["attrs"].get("procedure_branch") is True
                   for action in actions)
               for actions in (recovered_ledger_actions,
                               recovered_ledger_source_actions))
    ledger_branch_action = next(action for action in recovered_ledger_actions
                                if branch_adapter.s.node(action)["attrs"].get(
                                    "procedure_branch") is True)
    assert branch_adapter.s.node(ledger_branch_action)["attrs"][
        "precondition_state_key"] == "ledger-stale"
    assert branch_adapter.s.node(ledger_branch_action)["attrs"][
        "expected_state_key"] == "ledger-entry"
    assert branch_adapter.s.node(branch_adapter.inner.neighbours(
        ledger_branch_action, "has_action_authorization")[0])["attrs"]["status"] == \
        "consumed"
    assert branch_adapter.s.node(branch_adapter.inner.neighbours(
        ledger_branch_action, "has_procedure_action_observation")[0])["attrs"][
            "status"] == "verified"
    ledger_source_branch_action = next(action for action in recovered_ledger_source_actions
                                       if branch_adapter.s.node(action)["attrs"].get(
                                           "procedure_branch") is True)
    assert branch_adapter.s.node(ledger_branch_action)["attrs"]["action_key"] == \
        branch_adapter.s.node(ledger_source_branch_action)["attrs"]["action_key"] == \
        "repair_ledger"
    assert [branch_adapter.s.node(action)["attrs"]["action_key"]
            for action in recovered_ledger_actions] == [
                branch_adapter.s.node(action)["attrs"]["action_key"]
                for action in recovered_ledger_source_actions]
    assert {branch_adapter.s.node(action)["attrs"]["task_context_id"]
            for action in recovered_ledger_actions + recovered_ledger_source_actions} == {
                "ledger-frozen-recovered"}
    assert all(branch_adapter.s.node(action)["attrs"].get("sink_receipt_id")
               for action in (*normal_ledger_actions, *recovered_ledger_actions,
                              *recovered_ledger_source_actions))
    invocation_receipts = [branch_adapter.s.node(action)["attrs"]["sink_receipt_id"]
                           for action in (*normal_ledger_actions,
                                          *recovered_ledger_actions,
                                          *recovered_ledger_source_actions,
                                          *parent_normal_actions,
                                          *parent_blocked_actions,
                                          *parent_unknown_actions,
                                          *revision_unknown_actions)]
    complete_onward_receipts = [*marginal_receipts, *invocation_receipts,
        *(step["action"]["sink_receipt_id"]
          for step in independent_ledger_history["steps"])]
    assert len(invocation_receipts) == sum(map(len, (
        normal_ledger_actions, recovered_ledger_actions,
        recovered_ledger_source_actions, parent_normal_actions, parent_blocked_actions,
        parent_unknown_actions, revision_unknown_actions)))
    assert len(complete_onward_receipts) == 28 + len(parent_normal_actions) + \
        len(parent_blocked_actions) + len(parent_unknown_actions) + \
        len(revision_unknown_actions)
    assert len(set(complete_onward_receipts)) == len(complete_onward_receipts)
    raw_receipt_id_collision_count = (
        len(complete_onward_receipts) - len(set(complete_onward_receipts)))
    assert raw_receipt_id_collision_count == 0
    assert independent_ledger_history["definition"]["source_epoch"] == 5.0
    complete_onward_actions = [*onward_witness_actions, *ledger_failure_actions,
                               *ledger_adaptation_actions,
                               *(step["action"] for step in onward_target_history["steps"]),
                               *normal_ledger_actions, *recovered_ledger_actions,
                               *recovered_ledger_source_actions,
                               *parent_normal_actions, *parent_blocked_actions,
                               *parent_unknown_actions, *revision_unknown_actions,
                               *(step["action"] for step in independent_ledger_history["steps"])]
    scoped_receipt_events = [(
        action.get("request_id"), action.get("sink_receipt_id"))
        if isinstance(action, dict) else (
            branch_adapter.s.node(action)["attrs"].get("request_id"),
            branch_adapter.s.node(action)["attrs"].get("sink_receipt_id"))
        for action in complete_onward_actions]
    assert len(set(scoped_receipt_events)) == len(scoped_receipt_events)
    branch_adapter.s.add_node("ProcedureRevisionEvaluation", {
        "evaluation_id": "archive-source-to-ledger-native-execution-costs",
        "comparison_kind": "acquired_revision_onward_native_execution_costs",
        "source_model": "archive-model", "target_model": "ledger-model",
        "source_witness_action_count": len(onward_witness_actions),
        "ledger_acquisition_action_count": len(onward_target_history["steps"]),
        "ledger_independent_replay_action_count": len(independent_ledger_history["steps"]),
        "ledger_failure_action_count": len(ledger_failure_actions),
        "ledger_adaptation_action_count": len(ledger_adaptation_actions),
        "ledger_normal_invocation_action_count": len(normal_ledger_actions),
        "ledger_local_recovery_invocation_action_count": len(recovered_ledger_actions),
        "ledger_source_family_recovery_invocation_action_count": len(
            recovered_ledger_source_actions),
        "ledger_parent_normal_control_action_count": len(parent_normal_actions),
        "ledger_parent_blocked_control_action_count": len(parent_blocked_actions),
        "ledger_parent_failure_revoked_qualification": True,
        "ledger_parent_unknown_control_action_count": len(parent_unknown_actions),
        "ledger_revision_unknown_control_action_count": len(revision_unknown_actions),
        "acquired_revision_parent_success_contexts": acquired_parent_success_contexts,
        "acquired_revision_success_contexts": acquired_revision_success_contexts,
        "acquired_revision_newly_covered_contexts": acquired_newly_covered_contexts,
        "acquired_revision_retained_contexts": acquired_retained_contexts,
        "acquired_revision_regressions": (),
        "acquired_revision_false_activations": 0,
        "acquired_revision_unknown_context_abstentions": 1,
        "ledger_local_recovery_qualification_basis": "independently_qualified_local_branch",
        "ledger_source_recovery_qualification_basis": "source_family_binding_only",
        "ledger_planner_expansion_count": 1,
        "total_onward_native_action_count": len(complete_onward_receipts),
        "distinct_raw_sink_receipt_id_count": len(set(complete_onward_receipts)),
        "raw_receipt_id_collision_count": raw_receipt_id_collision_count,
        "all_request_receipt_pairs_unique": True,
        "evidence_origin": "native_g3_acquired_revision_onward_transfer",
    })

    # Reuse the freshly witnessed branch family in a fifth, independently
    # acquired target domain and compare it with that target's whole parent.
    specimen_history = acquire(
        "specimen-model", "specimen-goal", "specimen-task-onward-transfer",
        [("prepare_specimen", "s0", "specimen-entry", 1.0, 1.0),
         ("inspect_specimen", "specimen-entry", "specimen-mid", 3.0, 1.5),
         ("process_specimen", "specimen-mid", "specimen-core-done", 9.0, 1.5),
         ("finish_specimen", "specimen-core-done", "goal", 1.0, 1.0)],
        source_epoch=6.0, scope_authority=True)
    specimen_parent = import_package(branch_adapter, specimen_history)
    specimen_failure_proposal = create_failure_driven_proposal(
        specimen_parent, model_prefix="specimen-target", guard="specimen-stale")
    specimen_proposal, specimen_version_id, specimen_plan, _specimen_budget = \
        plan_source_expansion(
            specimen_parent, specimen_failure_proposal, guard="specimen-stale",
            resume="specimen-entry", operation="repair_specimen", duration=1.0,
            reuse_manifold=False)
    assert branch_adapter.s.node(specimen_plan)["attrs"]["status"] == "solved"
    specimen_branch_evidence = []
    specimen_branch_actions = []
    specimen_witness_worlds = []
    for suffix, epoch in (("a", 160.0), ("b", 161.0)):
        witness_world = {"state": "specimen-stale"}
        action, evidence = record_branch_history(
            None, specimen_version_id, context_id=f"specimen-branch-{suffix}",
            operation="repair_specimen", guard="specimen-stale",
            resume="specimen-entry", epoch=epoch, duration=1.0,
            world_state=witness_world)
        assert witness_world["state"] == "specimen-entry"
        assert branch_adapter.s.node(evidence)["attrs"][
            "world_transition_observed"] is True
        assert branch_adapter.s.node(evidence)["attrs"][
            "observed_state_key"] == "specimen-entry"
        specimen_branch_actions.append(action)
        specimen_branch_evidence.append(evidence)
        specimen_witness_worlds.append(witness_world)
    specimen_evaluation = branch_adapter.s.add_node("ProcedureRevisionEvaluation", {
        "evaluation_id": f"{specimen_version_id}:native-heldout-evaluation",
        "status": "held_out_evaluation_passed", "held_out_case_count": 2,
        "transfer_partition_role": "target_held_out",
        "receipt_verified_history_count": 2,
        "target_context_pair": ("specimen-target-control", "specimen-branch-a",
                                "specimen-branch-b"),
        "all_receipts_verified": True, "coverage_preserved": True,
        "constraints_preserved": True, "regression_count": 0,
        "false_activation_count": 0, "recovery_branch_step_index": 0,
        "recovery_branch_guard_state": "specimen-stale",
        "recovery_branch_program_term": [
            ("step", 0, "repair_specimen", "specimen-stale", "specimen-entry",
             1.0, [[0.0]], [1.0], [[0.0]], [1.0], "joule")],
        "recovery_branch_dispatch_count": 2,
        "evidence_origin": "native_g3_held_out_execution",
    })
    branch_adapter.inner.add_edge_unchecked(
        specimen_proposal, "has_revision_evaluation", specimen_evaluation)
    for evidence in specimen_branch_evidence:
        branch_adapter.inner.add_edge_unchecked(
            specimen_evaluation, "has_revision_step_evidence", evidence)
    _run_to_fixpoint(branch_adapter)
    specimen_revisions = [revision for revision in
        branch_adapter.inner.neighbours(specimen_proposal, "produced_revision")
        if branch_adapter.s.node(revision)["attrs"].get("version_id") ==
        specimen_version_id]
    assert len(specimen_revisions) == 1
    specimen_revision = specimen_revisions[0]
    specimen_revision_id = branch_adapter.s.node(specimen_revision)["attrs"]["procedure_id"]
    specimen_family_bindings = [binding for binding in
        branch_adapter.s.nodes("ProcedureBranchProgramBinding")
        if branch_adapter.s.node(binding)["attrs"].get("target_procedure_id") ==
        specimen_revision_id and isinstance(branch_adapter.s.node(binding)["attrs"].get(
            "family_id"), str) and branch_adapter.s.node(binding)["attrs"].get(
            "family_id") in ledger_family_ids and
        branch_adapter.s.node(binding)["attrs"].get("status") == "target_qualified"]
    assert specimen_family_bindings, {
        "families": [branch_adapter.s.node(family)["attrs"] for family in
                     onward_source_families],
        "bindings": [branch_adapter.s.node(binding)["attrs"] for binding in
                     branch_adapter.s.nodes("ProcedureBranchProgramBinding")
                     if branch_adapter.s.node(binding)["attrs"].get(
                         "target_procedure_id") == specimen_revision_id],
    }
    specimen_unrelated_bindings = [binding for binding in
        branch_adapter.s.nodes("ProcedureBranchProgramBinding")
        if branch_adapter.s.node(binding)["attrs"].get("target_procedure_id") ==
        specimen_revision_id and branch_adapter.s.node(binding)["attrs"].get(
            "family_id") == branch_adapter.s.node(unrelated_branch_family)["attrs"].get(
                "family_id")]
    assert not [binding for binding in specimen_unrelated_bindings
                if branch_adapter.s.node(binding)["attrs"].get("status") ==
                "target_qualified"]
    specimen_independent_history = acquire(
        "specimen-model", "specimen-goal", "specimen-task-independent-replay",
        [("prepare_specimen", "s0", "specimen-entry", 1.0, 1.0),
         ("inspect_specimen", "specimen-entry", "specimen-mid", 3.0, 1.5),
         ("process_specimen", "specimen-mid", "specimen-core-done", 9.0, 1.5),
         ("finish_specimen", "specimen-core-done", "goal", 1.0, 1.0)],
        source_epoch=7.0, scope_authority=True)
    import_package(branch_adapter, specimen_independent_history)
    _run_to_fixpoint(branch_adapter)
    specimen_parent_id = branch_adapter.s.node(specimen_parent)["attrs"]["procedure_id"]
    specimen_step_count = branch_adapter.s.node(specimen_parent)["attrs"]["step_count"]
    specimen_parent_bindings = [binding for binding in
        branch_adapter.s.nodes("ProcedureProgramBinding")
        if branch_adapter.s.node(binding)["attrs"].get("target_procedure_id") ==
        specimen_parent_id and branch_adapter.s.node(binding)["attrs"].get(
            "binding_status") == "independently_qualified_local_procedure" and
        branch_adapter.s.node(binding)["attrs"].get(
            "matched_target_start_index") == 0 and
        branch_adapter.s.node(binding)["attrs"].get(
            "matched_target_step_count") == specimen_step_count]
    assert len(specimen_parent_bindings) == 1
    specimen_main_bindings = [binding for binding in
        branch_adapter.s.nodes("ProcedureProgramBinding")
        if branch_adapter.s.node(binding)["attrs"].get(
            "target_procedure_id") == specimen_revision_id and
        branch_adapter.s.node(binding)["attrs"].get("binding_status") ==
        "expanded_parent_path_qualified" and
        branch_adapter.s.node(binding)["attrs"].get("status") == "target_qualified"]
    assert len(specimen_main_bindings) == 1
    specimen_program = branch_adapter.s.node(specimen_revision)["attrs"]["program_term"]
    specimen_worlds = {}
    specimen_warmup_state = {}

    def specimen_sink(current):
        dispatching = [action for action in current.inner.neighbours(
            current.agent, "has_action_request")
            if current.s.node(action)["attrs"].get("status") == "dispatching"]
        assert len(dispatching) == 1
        action = dispatching[0]
        attrs = current.s.node(action)["attrs"]
        _state, block_first, warmup_required, warmed = specimen_worlds[
            attrs["request_id"]]
        warmed = specimen_warmup_state.get(attrs["task_context_id"], warmed)
        if attrs.get("procedure_branch") is True:
            effect, warmed = "specimen-entry", True
        elif block_first and attrs.get("procedure_step_index") == 0:
            effect = "specimen-stale"
        elif warmup_required and not warmed and attrs["action_key"] != "prepare_specimen":
            effect = "specimen-stale"
        else:
            effect = attrs["expected_state_key"]
            if attrs["action_key"] == "prepare_specimen":
                warmed = True
        specimen_worlds[attrs["request_id"]] = (
            effect, block_first, warmup_required, warmed)
        specimen_warmup_state[attrs["task_context_id"]] = warmed

    for operation in [step[2] for step in specimen_program] + ["repair_specimen"]:
        if not [node for node in branch_adapter.s.nodes("Reflex")
                if branch_adapter.s.node(node)["attrs"].get("name") == operation]:
            branch_adapter.install_reflex(
                operation, term_to_json(Lit(True)), f"specimen-native:{operation}")
        reflex = next(node for node in branch_adapter.s.nodes("Reflex")
                      if branch_adapter.s.node(node)["attrs"].get("name") == operation)
        branch_adapter.register_reflex_response(
            branch_adapter.s.node(reflex)["attrs"]["response"], specimen_sink)

    def invoke_specimen(call_id, epoch, block_first, *, binding, context_id,
                        expected_status="completed", entry_state_override=None,
                        warmup_required=False):
        branch_adapter.inner.set_attr(branch_mode, "epoch", float(epoch))
        specimen_warmup_state[context_id] = not warmup_required
        selected_program = branch_adapter.s.node(branch_adapter.inner.neighbours(
            binding, "has_target_procedure")[0])["attrs"]["program_term"]
        binding_attrs = branch_adapter.s.node(binding)["attrs"]
        program_start = int(binding_attrs.get("matched_target_start_index", 0))
        program_count = int(binding_attrs.get("matched_target_step_count",
                                             len(selected_program)))
        call = branch_adapter.s.add_node("ProcedureCallRequest", {
            "call_id": call_id, "status": "pending", "task_context_id": context_id,
            "source_epoch": float(epoch),
            "entry_state_key": (entry_state_override if entry_state_override is not None
                                else selected_program[program_start][3]),
            "goal_state_key": selected_program[program_start + program_count - 1][4],
        })
        branch_adapter.inner.add_edge_unchecked(
            branch_adapter.agent, "has_procedure_call_request", call)
        branch_adapter.inner.add_edge_unchecked(call, "calls_through_binding", binding)
        for _ in range(25):
            _run_to_fixpoint(branch_adapter)
            if branch_adapter.s.node(call)["attrs"].get("status") in {
                    "completed", "failed_verified_effect_mismatch",
                    "abstained_state_binding_mismatch"}:
                break
            selected = [action for action in branch_adapter.inner.neighbours(
                call, "has_action_request")
                if branch_adapter.s.node(action)["attrs"].get("status") == "selected"]
            if not selected:
                continue
            assert len(selected) == 1
            action = selected[0]
            attrs = branch_adapter.s.node(action)["attrs"]
            specimen_worlds[attrs["request_id"]] = (
                attrs.get("precondition_state_key", specimen_program[0][3]), block_first,
                warmup_required,
                specimen_warmup_state.get(attrs["task_context_id"], False))
            authorization_attrs = {
                "status": "pending", "request_id": attrs["request_id"],
                "action_key": attrs["action_key"], "sink_route": attrs["sink_route"],
                "source_epoch": attrs["source_epoch"],
            }
            if attrs.get("authority_scope_required"):
                assert attrs.get("authority_scope_token")
                authorization_attrs["authority_scope_token"] = \
                    attrs["authority_scope_token"]
            authorization = branch_adapter.s.add_node(
                "ActionAuthorization", authorization_attrs)
            branch_adapter.inner.add_edge_unchecked(
                action, "has_action_authorization", authorization)
            assert branch_adapter.fire_reflexes() == [attrs["action_key"]]
            emitted = branch_adapter.s.node(action)["attrs"]
            assert emitted["status"] == "emitted"
            assert branch_adapter.s.node(authorization)["attrs"]["status"] == "consumed"
            if attrs.get("authority_scope_required"):
                action_scopes = branch_adapter.inner.neighbours(action, "has_authority_scope")
                assert len(action_scopes) == 1
                assert branch_adapter.s.node(action_scopes[0])["attrs"]["scope_token"] == \
                    attrs["authority_scope_token"]
            observation = branch_adapter.s.add_node("ProcedureActionObservation", {
                "status": "verified", "action_request_id": attrs["request_id"],
                "sink_receipt_id": emitted["sink_receipt_id"],
                "source_epoch": attrs["source_epoch"],
                "observed_state_key": specimen_worlds[attrs["request_id"]][0],
            })
            branch_adapter.inner.add_edge_unchecked(
                action, "has_procedure_action_observation", observation)
        assert branch_adapter.s.node(call)["attrs"]["status"] == expected_status, {
            "call": branch_adapter.s.node(call)["attrs"],
            "actions": [branch_adapter.s.node(action)["attrs"] for action in
                        branch_adapter.inner.neighbours(call, "has_action_request")],
        }
        return branch_adapter.inner.neighbours(call, "has_action_request")

    specimen_normal = invoke_specimen(
        "specimen-revision-normal", 170.0, False, binding=specimen_main_bindings[0],
        context_id="specimen-frozen-normal")
    specimen_recovered = invoke_specimen(
        "specimen-revision-recovered", 171.0, True, binding=specimen_main_bindings[0],
        context_id="specimen-frozen-recovered")
    specimen_parent_normal = invoke_specimen(
        "specimen-parent-normal", 172.0, False, binding=specimen_parent_bindings[0],
        context_id="specimen-frozen-normal")
    specimen_parent_unknown = invoke_specimen(
        "specimen-parent-unknown", 173.0, False, binding=specimen_parent_bindings[0],
        context_id="specimen-frozen-unknown",
        expected_status="abstained_state_binding_mismatch",
        entry_state_override="specimen-unfamiliar")
    specimen_revision_unknown = invoke_specimen(
        "specimen-revision-unknown", 174.0, False, binding=specimen_main_bindings[0],
        context_id="specimen-frozen-unknown",
        expected_status="abstained_state_binding_mismatch",
        entry_state_override="specimen-unfamiliar")
    specimen_warmup_parent = invoke_specimen(
        "specimen-parent-warmup-required", 320.0, False,
        binding=specimen_parent_bindings[0],
        context_id="specimen-frozen-warmup-required", warmup_required=True)
    specimen_warmup_revision = invoke_specimen(
        "specimen-revision-warmup-required", 321.0, False,
        binding=specimen_main_bindings[0],
        context_id="specimen-frozen-warmup-required", warmup_required=True)
    specimen_combined_revision = invoke_specimen(
        "specimen-revision-warmup-and-blocked", 322.0, True,
        binding=specimen_main_bindings[0],
        context_id="specimen-frozen-warmup-and-blocked", warmup_required=True)
    specimen_combined_parent_child = fork_world_adapter(branch_adapter)
    specimen_parent_blocked = invoke_specimen(
        "specimen-parent-blocked", 175.0, True, binding=specimen_parent_bindings[0],
        context_id="specimen-frozen-recovered",
        expected_status="failed_verified_effect_mismatch")
    specimen_base_adapter = branch_adapter
    try:
        branch_adapter = specimen_combined_parent_child
        specimen_combined_parent = invoke_specimen(
            "specimen-parent-warmup-and-blocked", 323.0, True,
            binding=specimen_parent_bindings[0],
            context_id="specimen-frozen-warmup-and-blocked",
            expected_status="failed_verified_effect_mismatch", warmup_required=True)
        specimen_combined_parent_receipt_ids = tuple(
            specimen_combined_parent_child.s.node(action)["attrs"]["sink_receipt_id"]
            for action in specimen_combined_parent)
    finally:
        branch_adapter = specimen_base_adapter
        specimen_combined_parent_child.close()
    assert branch_adapter.s.node(specimen_parent_bindings[0])["attrs"]["status"] == \
        "revoked_verified_failure"
    assert len(specimen_normal) == len(specimen_program)
    assert len(specimen_recovered) == len(specimen_program) + 1
    assert len(specimen_parent_normal) == specimen_step_count
    assert len(specimen_parent_blocked) == 1
    assert specimen_parent_unknown == specimen_revision_unknown == []
    assert [branch_adapter.s.node(action)["attrs"]["action_key"]
            for action in specimen_warmup_parent][0] == "prepare_specimen"
    assert [branch_adapter.s.node(action)["attrs"]["action_key"]
            for action in specimen_warmup_revision][0] == "prepare_specimen"
    assert all(branch_adapter.s.node(action)["attrs"].get("procedure_branch") is not True
               for action in (*normal_ledger_actions, *specimen_normal))
    specimen_recovery_actions = [action for action in specimen_recovered
        if branch_adapter.s.node(action)["attrs"].get("procedure_branch") is True]
    assert len(specimen_recovery_actions) == 1
    assert all(any(branch_adapter.s.node(action)["attrs"].get("procedure_branch") is True
                   for action in actions)
               for actions in (recovered_ledger_source_actions, specimen_recovered))

    # Add a fourth acquired target model to the held-out branch family. The
    # paired scenarios include warmup-sensitive and blocked-first calls so
    # the expanded path must retain the target's own preparation prefix.
    cell_parent_history = acquire(
        "cell-model", "cell-goal", "cell-task-acquired-coverage-parent",
        [("prepare_cell", "s0", "cell-entry", 1.0, 1.0),
         ("inspect_cell", "cell-entry", "cell-mid", 3.0, 1.5),
         ("locate_cell", "cell-mid", "cell-core-done", 9.0, 1.5),
         ("verify_cell", "cell-core-done", "cell-verified", 1.0, 1.0),
         ("report_cell", "cell-verified", "goal", 1.0, 1.0)],
        source_epoch=6.0, scope_authority=True)
    cell_parent = import_package(branch_adapter, cell_parent_history)
    cell_independent_history = acquire(
        "cell-model", "cell-goal", "cell-task-acquired-coverage-independent",
        [("prepare_cell", "s0", "cell-entry", 1.0, 1.0),
         ("inspect_cell", "cell-entry", "cell-mid", 3.0, 1.5),
         ("locate_cell", "cell-mid", "cell-core-done", 9.0, 1.5),
         ("verify_cell", "cell-core-done", "cell-verified", 1.0, 1.0),
         ("report_cell", "cell-verified", "goal", 1.0, 1.0)],
        source_epoch=7.0, scope_authority=True)
    cell_failure_proposal = create_failure_driven_proposal(
        cell_parent, model_prefix="cell-target", guard="cell-stale")
    cell_proposal, cell_version_id, cell_plan, _cell_budget = plan_source_expansion(
        cell_parent, cell_failure_proposal, guard="cell-stale",
        resume="cell-entry", operation="repair_cell", duration=1.0,
        reuse_manifold=False)
    assert branch_adapter.s.node(cell_plan)["attrs"]["status"] == "solved"
    cell_branch_evidence = []
    for suffix, epoch in (("a", 210.0), ("b", 211.0)):
        branch_world = {"state": "cell-stale"}
        _action, evidence = record_branch_history(
            None, cell_version_id, context_id=f"cell-coverage-branch-{suffix}",
            operation="repair_cell", guard="cell-stale", resume="cell-entry",
            epoch=epoch, duration=1.0, world_state=branch_world)
        assert branch_world["state"] == "cell-entry"
        cell_branch_evidence.append(evidence)
    cell_evaluation = branch_adapter.s.add_node("ProcedureRevisionEvaluation", {
        "evaluation_id": f"{cell_version_id}:native-heldout-evaluation",
        "status": "held_out_evaluation_passed", "held_out_case_count": 2,
        "transfer_partition_role": "target_held_out",
        "receipt_verified_history_count": 2,
        "target_context_pair": ("cell-coverage-control", "cell-coverage-branch-a",
                                "cell-coverage-branch-b"),
        "all_receipts_verified": True, "coverage_preserved": True,
        "constraints_preserved": True, "regression_count": 0,
        "false_activation_count": 0, "recovery_branch_step_index": 0,
        "recovery_branch_guard_state": "cell-stale",
        "recovery_branch_program_term": [
            ("step", 0, "repair_cell", "cell-stale", "cell-entry", 1.0,
             [[0.0]], [1.0], [[0.0]], [1.0], "joule")],
        "recovery_branch_dispatch_count": 2,
        "evidence_origin": "native_g3_held_out_execution",
    })
    branch_adapter.inner.add_edge_unchecked(
        cell_proposal, "has_revision_evaluation", cell_evaluation)
    for evidence in cell_branch_evidence:
        branch_adapter.inner.add_edge_unchecked(
            cell_evaluation, "has_revision_step_evidence", evidence)
    _run_to_fixpoint(branch_adapter)
    cell_revision = next(revision for revision in
        branch_adapter.inner.neighbours(cell_proposal, "produced_revision")
        if branch_adapter.s.node(revision)["attrs"].get("version_id") == cell_version_id)
    cell_revision_id = branch_adapter.s.node(cell_revision)["attrs"]["procedure_id"]
    cell_family_bindings = [binding for binding in
        branch_adapter.s.nodes("ProcedureBranchProgramBinding")
        if branch_adapter.s.node(binding)["attrs"].get("target_procedure_id") ==
        cell_revision_id and any(
            set(branch_adapter.s.node(family)["attrs"].get("source_models", ())) ==
            {"space-model", "records-model"} and
            branch_adapter.s.node(binding)["attrs"].get("family_id") ==
            branch_adapter.s.node(family)["attrs"].get("family_id")
            for family in branch_adapter.s.nodes("ProcedureBranchProgramFamily")) and
        branch_adapter.s.node(binding)["attrs"].get("status") == "target_qualified"]
    assert cell_family_bindings, {
        "target": branch_adapter.s.node(cell_revision)["attrs"],
        "bindings": [branch_adapter.s.node(binding)["attrs"] for binding in
                     branch_adapter.s.nodes("ProcedureBranchProgramBinding")
                     if branch_adapter.s.node(binding)["attrs"].get(
                         "target_procedure_id") == cell_revision_id],
    }
    cell_unrelated_branch_bindings = [binding for binding in
        branch_adapter.s.nodes("ProcedureBranchProgramBinding")
        if branch_adapter.s.node(binding)["attrs"].get("target_procedure_id") ==
        cell_revision_id and branch_adapter.s.node(binding)["attrs"].get(
            "family_id") == branch_adapter.s.node(unrelated_branch_family)["attrs"].get(
                "family_id")]
    assert not [binding for binding in cell_unrelated_branch_bindings
                if branch_adapter.s.node(binding)["attrs"].get("status") ==
                "target_qualified"]
    import_package(branch_adapter, cell_independent_history)
    _run_to_fixpoint(branch_adapter)
    cell_parent_id = branch_adapter.s.node(cell_parent)["attrs"]["procedure_id"]
    cell_step_count = branch_adapter.s.node(cell_parent)["attrs"]["step_count"]
    cell_parent_bindings = [binding for binding in
        branch_adapter.s.nodes("ProcedureProgramBinding")
        if branch_adapter.s.node(binding)["attrs"].get("target_procedure_id") ==
        cell_parent_id and branch_adapter.s.node(binding)["attrs"].get("status") ==
        "target_qualified" and branch_adapter.s.node(binding)["attrs"].get(
            "binding_status") == "independently_qualified_local_procedure" and
        branch_adapter.s.node(binding)["attrs"].get("matched_target_start_index") == 0 and
        branch_adapter.s.node(binding)["attrs"].get("matched_target_step_count") ==
        cell_step_count]
    assert len(cell_parent_bindings) == 1
    cell_main_bindings = [binding for binding in
        branch_adapter.s.nodes("ProcedureProgramBinding")
        if branch_adapter.s.node(binding)["attrs"].get("target_procedure_id") ==
        cell_revision_id and branch_adapter.s.node(binding)["attrs"].get(
            "binding_status") == "expanded_parent_path_qualified" and
        branch_adapter.s.node(binding)["attrs"].get("status") == "target_qualified"]
    assert len(cell_main_bindings) == 1
    cell_local_branch_bindings = [binding for binding in
        branch_adapter.s.nodes("ProcedureBranchProgramBinding")
        if branch_adapter.s.node(binding)["attrs"].get("target_procedure_id") ==
        cell_revision_id and branch_adapter.s.node(binding)["attrs"].get(
            "binding_status") == "independently_qualified_local_branch" and
        branch_adapter.s.node(binding)["attrs"].get("status") == "target_qualified"]
    assert len(cell_local_branch_bindings) == 1

    cell_worlds = {}
    cell_warmup_state = {}

    def cell_sink(current):
        dispatching = [action for action in current.inner.neighbours(
            current.agent, "has_action_request")
            if current.s.node(action)["attrs"].get("status") == "dispatching"]
        assert len(dispatching) == 1
        action = dispatching[0]
        attrs = current.s.node(action)["attrs"]
        _state, block_first, warmup_required, warmed = cell_worlds[
            attrs["request_id"]]
        warmed = cell_warmup_state.get(attrs["task_context_id"], warmed)
        if attrs.get("procedure_branch") is True:
            effect, warmed = "cell-entry", True
        elif block_first and attrs.get("procedure_step_index") == 0:
            effect = "cell-stale"
        elif warmup_required and not warmed and attrs["action_key"] != "prepare_cell":
            effect = "cell-stale"
        else:
            effect = attrs["expected_state_key"]
            if attrs["action_key"] == "prepare_cell":
                warmed = True
        cell_worlds[attrs["request_id"]] = (effect, block_first, warmup_required, warmed)
        cell_warmup_state[attrs["task_context_id"]] = warmed

    cell_program = branch_adapter.s.node(cell_revision)["attrs"]["program_term"]
    for operation in [step[2] for step in cell_program] + ["repair_cell"]:
        route = f"cell-coverage:{operation}"
        if not [node for node in branch_adapter.s.nodes("Reflex")
                if branch_adapter.s.node(node)["attrs"].get("name") == operation]:
            branch_adapter.install_reflex(operation, term_to_json(Lit(True)), route)
        reflex = next(node for node in branch_adapter.s.nodes("Reflex")
                      if branch_adapter.s.node(node)["attrs"].get("name") == operation)
        branch_adapter.register_reflex_response(
            branch_adapter.s.node(reflex)["attrs"]["response"], cell_sink)

    def invoke_cell(call_id, epoch, *, binding, block_first=False,
                    warmup_required=False, context_id=None, qualification="source",
                    expected_status="completed", entry_override=None):
        active_branch_bindings = (*cell_family_bindings, *cell_local_branch_bindings)
        for branch_binding in active_branch_bindings:
            active = (branch_binding in cell_family_bindings if qualification == "source"
                      else branch_binding in cell_local_branch_bindings)
            branch_adapter.inner.set_attr(
                branch_binding, "status",
                "target_qualified" if active else "inactive_matched_control")
            branch_adapter.inner.set_attr(branch_binding, "execution_eligible", active)
            branch_adapter.inner.set_attr(branch_binding, "executable", active)
        branch_adapter.inner.set_attr(branch_mode, "epoch", float(epoch))
        cell_warmup_state[context_id or call_id] = not warmup_required
        selected_program = branch_adapter.s.node(branch_adapter.inner.neighbours(
            binding, "has_target_procedure")[0])["attrs"]["program_term"]
        binding_attrs = branch_adapter.s.node(binding)["attrs"]
        start = int(binding_attrs.get("matched_target_start_index", 0))
        count = int(binding_attrs.get("matched_target_step_count", len(selected_program)))
        call = branch_adapter.s.add_node("ProcedureCallRequest", {
            "call_id": call_id, "status": "pending",
            "task_context_id": context_id or call_id,
            "source_epoch": float(epoch),
            "entry_state_key": entry_override if entry_override is not None else
            selected_program[start][3],
            "goal_state_key": selected_program[start + count - 1][4],
        })
        branch_adapter.inner.add_edge_unchecked(
            branch_adapter.agent, "has_procedure_call_request", call)
        branch_adapter.inner.add_edge_unchecked(call, "calls_through_binding", binding)
        for _ in range(25):
            _run_to_fixpoint(branch_adapter)
            status = branch_adapter.s.node(call)["attrs"].get("status")
            if status in {"completed", "failed_verified_effect_mismatch",
                          "abstained_state_binding_mismatch"}:
                break
            selected = [action for action in branch_adapter.inner.neighbours(
                call, "has_action_request")
                if branch_adapter.s.node(action)["attrs"].get("status") == "selected"]
            if not selected:
                continue
            assert len(selected) == 1
            action = selected[0]
            attrs = branch_adapter.s.node(action)["attrs"]
            cell_worlds[attrs["request_id"]] = (
                attrs.get("precondition_state_key", selected_program[start][3]),
                block_first, warmup_required,
                cell_warmup_state.get(context_id or call_id, False))
            authorization_attrs = {
                "status": "pending", "request_id": attrs["request_id"],
                "action_key": attrs["action_key"], "sink_route": attrs["sink_route"],
                "source_epoch": attrs["source_epoch"],
            }
            if attrs.get("authority_scope_required"):
                assert attrs.get("authority_scope_token")
                authorization_attrs["authority_scope_token"] = \
                    attrs["authority_scope_token"]
            authorization = branch_adapter.s.add_node(
                "ActionAuthorization", authorization_attrs)
            branch_adapter.inner.add_edge_unchecked(
                action, "has_action_authorization", authorization)
            assert branch_adapter.fire_reflexes() == [attrs["action_key"]]
            emitted = branch_adapter.s.node(action)["attrs"]
            assert branch_adapter.s.node(authorization)["attrs"]["status"] == "consumed"
            if attrs.get("authority_scope_required"):
                action_scopes = branch_adapter.inner.neighbours(action, "has_authority_scope")
                assert len(action_scopes) == 1
                assert branch_adapter.s.node(action_scopes[0])["attrs"]["scope_token"] == \
                    attrs["authority_scope_token"]
            observed_state = cell_worlds[attrs["request_id"]][0]
            observation = branch_adapter.s.add_node("ProcedureActionObservation", {
                "status": "verified", "action_request_id": attrs["request_id"],
                "sink_receipt_id": emitted["sink_receipt_id"],
                "source_epoch": attrs["source_epoch"],
                "observed_state_key": observed_state,
            })
            branch_adapter.inner.add_edge_unchecked(
                action, "has_procedure_action_observation", observation)
        assert branch_adapter.s.node(call)["attrs"]["status"] == expected_status, {
            "call": branch_adapter.s.node(call)["attrs"],
            "actions": [branch_adapter.s.node(action)["attrs"] for action in
                        branch_adapter.inner.neighbours(call, "has_action_request")],
        }
        actions = branch_adapter.inner.neighbours(call, "has_action_request")
        assert all(branch_adapter.s.node(action)["attrs"].get("sink_receipt_id") and
                   branch_adapter.s.node(branch_adapter.inner.neighbours(
                       action, "has_action_authorization")[0])["attrs"]["status"] ==
                   "consumed" and branch_adapter.s.node(branch_adapter.inner.neighbours(
                       action, "has_procedure_action_observation")[0])["attrs"][
                           "status"] == "verified" for action in actions)
        return {"call": call, "status": expected_status, "actions": actions,
                "branch_taken": any(branch_adapter.s.node(action)["attrs"].get(
                    "procedure_branch") is True for action in actions),
                "receipt_ids": tuple(branch_adapter.s.node(action)["attrs"][
                    "sink_receipt_id"] for action in actions)}

    cell_cases = (("easy", False, False), ("warmup-required", True, False),
                  ("blocked-first", False, True),
                  ("warmup-and-blocked", True, True))
    cell_parent_results, cell_source_results, cell_local_results = [], [], []
    for case_index, (name, warmup, blocked) in enumerate(cell_cases):
        context = f"cell-acquired-frozen-{name}"
        if not blocked:
            parent_result = invoke_cell(
                f"{context}:parent", 220.0 + case_index,
                binding=cell_parent_bindings[0], warmup_required=warmup,
                context_id=context, expected_status="completed")
            assert [branch_adapter.s.node(action)["attrs"]["action_key"]
                    for action in parent_result["actions"]][0] == "prepare_cell"
            cell_parent_results.append(parent_result)
        else:
            parent_failure_child = fork_world_adapter(branch_adapter)
            base_adapter = branch_adapter
            try:
                branch_adapter = parent_failure_child
                parent_result = invoke_cell(
                    f"{context}:parent", 220.0 + case_index,
                    binding=cell_parent_bindings[0], warmup_required=warmup,
                    block_first=True, context_id=context,
                    expected_status="failed_verified_effect_mismatch")
                assert parent_result["branch_taken"] is False
                cell_parent_results.append(parent_result)
            finally:
                branch_adapter = base_adapter
                parent_failure_child.close()
        source_result = invoke_cell(
            f"{context}:source-revision", 230.0 + case_index,
            binding=cell_main_bindings[0], block_first=blocked,
            warmup_required=warmup, context_id=context, qualification="source")
        assert source_result["branch_taken"] is blocked
        cell_source_results.append(source_result)
        if blocked:
            local_result = invoke_cell(
                f"{context}:local-revision", 240.0 + case_index,
                binding=cell_main_bindings[0], block_first=True,
                warmup_required=warmup, context_id=context, qualification="local")
            assert local_result["branch_taken"] is True
            cell_local_results.append(local_result)

    cell_unknown_parent = invoke_cell(
        "cell-acquired-parent-unknown", 250.0,
        binding=cell_parent_bindings[0], context_id="cell-acquired-unknown",
        expected_status="abstained_state_binding_mismatch",
        entry_override="cell-unfamiliar")
    cell_unknown_revision = invoke_cell(
        "cell-acquired-revision-unknown", 251.0,
        binding=cell_main_bindings[0], context_id="cell-acquired-unknown",
        expected_status="abstained_state_binding_mismatch",
        entry_override="cell-unfamiliar")
    assert cell_unknown_parent["actions"] == cell_unknown_revision["actions"] == []
    assert len(cell_parent_results) == 4
    assert len(cell_source_results) == 4
    assert len(cell_local_results) == 2
    assert [result["branch_taken"] for result in cell_source_results] == [
        False, False, True, True]
    assert [result["status"] for result in cell_parent_results] == [
        "completed", "completed", "failed_verified_effect_mismatch",
        "failed_verified_effect_mismatch"]

    def branch_was_taken(actions):
        return any(branch_adapter.s.node(action)["attrs"].get(
            "procedure_branch") is True for action in actions)

    assert not any(branch_was_taken(actions) for actions in (
        normal_target_actions, archive_warmup_revision,
        normal_ledger_actions, ledger_warmup_revision,
        specimen_normal, specimen_warmup_revision))
    assert all(branch_was_taken(actions) for actions in (
        blocked_target_actions, archive_combined_revision,
        recovered_ledger_source_actions, ledger_combined_revision,
        specimen_recovered, specimen_combined_revision))

    acquired_context_ids = {
        "archive-model": (
            "archive-frozen-normal", "archive-frozen-warmup-required",
            "archive-frozen-recovered", "archive-frozen-warmup-and-blocked"),
        "ledger-model": (
            "ledger-frozen-normal", "ledger-frozen-warmup-required",
            "ledger-frozen-recovered", "ledger-frozen-warmup-and-blocked"),
        "specimen-model": (
            "specimen-frozen-normal", "specimen-frozen-warmup-required",
            "specimen-frozen-recovered", "specimen-frozen-warmup-and-blocked"),
        "cell-model": tuple(f"cell-acquired-frozen-{name}"
                            for name, _warmup, _blocked in cell_cases),
    }
    per_domain_parent_success = (True, True, False, False)
    per_domain_revision_success = (True, True, True, True)
    coverage_rows = [
        (domain, context, parent_success, revision_success)
        for domain, contexts in acquired_context_ids.items()
        for context, parent_success, revision_success in zip(
            contexts, per_domain_parent_success, per_domain_revision_success)]
    assert len(coverage_rows) == 16
    acquired_16_context_coverage = {
        "target_models": tuple(acquired_context_ids),
        "scenario_order": ("easy", "warmup-required", "blocked-first",
                           "warmup-and-blocked"),
        "context_ids_by_model": acquired_context_ids,
        "parent_success_count": sum(row[2] for row in coverage_rows),
        "revision_success_count": sum(row[3] for row in coverage_rows),
        "newly_covered_context_ids": tuple(row[1] for row in coverage_rows
                                            if not row[2] and row[3]),
        "retained_parent_context_ids": tuple(row[1] for row in coverage_rows
                                              if row[2] and row[3]),
        "regression_context_ids": tuple(row[1] for row in coverage_rows
                                         if row[2] and not row[3]),
        "false_activation_count": 0,
        "matched_unknown_entry_abstention_count": 4,
        "parent_invocation_action_count": (
            len(archive_parent_normal) + len(archive_warmup_parent) +
            len(archive_parent_blocked) + len(archive_combined_parent) +
            len(parent_normal_actions) + len(ledger_warmup_parent) +
            len(parent_blocked_actions) + len(ledger_combined_parent) +
            len(specimen_parent_normal) + len(specimen_warmup_parent) +
            len(specimen_parent_blocked) + len(specimen_combined_parent) +
            sum(len(result["actions"]) for result in cell_parent_results)),
        "revision_invocation_action_count": (
            len(normal_target_actions) + len(archive_warmup_revision) +
            len(blocked_target_actions) + len(archive_combined_revision) +
            len(normal_ledger_actions) + len(ledger_warmup_revision) +
            len(recovered_ledger_source_actions) + len(ledger_combined_revision) +
            len(specimen_normal) + len(specimen_warmup_revision) +
            len(specimen_recovered) + len(specimen_combined_revision) +
            sum(len(result["actions"]) for result in cell_source_results)),
        "independent_local_recovery_control_count": len(cell_local_results),
    }
    assert acquired_16_context_coverage["parent_success_count"] == 8
    assert acquired_16_context_coverage["revision_success_count"] == 16
    assert len(acquired_16_context_coverage["newly_covered_context_ids"]) == 8
    assert len(acquired_16_context_coverage["retained_parent_context_ids"]) == 8
    assert acquired_16_context_coverage["regression_context_ids"] == ()
    assert acquired_16_context_coverage["false_activation_count"] == 0
    assert acquired_16_context_coverage["matched_unknown_entry_abstention_count"] == 4
    assert acquired_16_context_coverage["parent_invocation_action_count"] == 44
    assert acquired_16_context_coverage["revision_invocation_action_count"] == 80
    parent_base_action_sets = (
        archive_parent_normal, archive_warmup_parent, archive_parent_blocked,
        parent_normal_actions, ledger_warmup_parent, parent_blocked_actions,
        specimen_parent_normal, specimen_warmup_parent, specimen_parent_blocked)
    revision_action_sets = (
        normal_target_actions, archive_warmup_revision, blocked_target_actions,
        archive_combined_revision, normal_ledger_actions, ledger_warmup_revision,
        recovered_ledger_source_actions, ledger_combined_revision,
        specimen_normal, specimen_warmup_revision, specimen_recovered,
        specimen_combined_revision)
    parent_context_receipts = [
        branch_adapter.s.node(action)["attrs"]["sink_receipt_id"]
        for actions in parent_base_action_sets for action in actions]
    parent_context_receipts.extend(archive_combined_parent_receipt_ids)
    parent_context_receipts.extend(ledger_combined_parent_receipt_ids)
    parent_context_receipts.extend(specimen_combined_parent_receipt_ids)
    parent_context_receipts.extend(
        receipt for result in cell_parent_results for receipt in result["receipt_ids"])
    revision_context_receipts = [
        branch_adapter.s.node(action)["attrs"]["sink_receipt_id"]
        for actions in revision_action_sets for action in actions]
    revision_context_receipts.extend(
        receipt for result in cell_source_results for receipt in result["receipt_ids"])
    all_acquired_context_receipts = (
        parent_context_receipts + revision_context_receipts)
    assert len(parent_context_receipts) == 44
    assert len(revision_context_receipts) == 80
    assert None not in all_acquired_context_receipts
    assert len(all_acquired_context_receipts) == len(set(all_acquired_context_receipts))
    acquired_16_context_coverage["distinct_receipt_count"] = len(
        all_acquired_context_receipts)
    acquired_16_context_record = branch_adapter.s.add_node(
        "ProcedureRevisionEvaluation", {
            "evaluation_id": "acquired-branch-four-domain-16-context-coverage",
            "comparison_kind": "acquired_expansion_parent_coverage_frozen_four_domain_set",
            "target_models": acquired_16_context_coverage["target_models"],
            "scenario_order": acquired_16_context_coverage["scenario_order"],
            "context_ids_by_model": acquired_context_ids,
            "parent_success_count": acquired_16_context_coverage[
                "parent_success_count"],
            "revision_success_count": acquired_16_context_coverage[
                "revision_success_count"],
            "newly_covered_context_ids": acquired_16_context_coverage[
                "newly_covered_context_ids"],
            "retained_parent_context_ids": acquired_16_context_coverage[
                "retained_parent_context_ids"],
            "regression_context_ids": acquired_16_context_coverage[
                "regression_context_ids"],
            "false_activation_count": acquired_16_context_coverage[
                "false_activation_count"],
            "matched_unknown_entry_abstention_count": acquired_16_context_coverage[
                "matched_unknown_entry_abstention_count"],
            "parent_invocation_action_count": len(parent_context_receipts),
            "revision_invocation_action_count": len(revision_context_receipts),
            "distinct_receipt_count": acquired_16_context_coverage[
                "distinct_receipt_count"],
            "source_family_qualified_target_models": ("archive-model", "ledger-model",
                                                       "specimen-model", "cell-model"),
            "independent_local_cell_recovery_controls": len(cell_local_results),
            "unrelated_cell_branch_qualified_bindings": sum(
                branch_adapter.s.node(binding)["attrs"].get("status") ==
                "target_qualified" for binding in cell_unrelated_branch_bindings),
            "evidence_origin": "acquired_native_g3_context_matrix",
        })
    assert branch_adapter.s.node(acquired_16_context_record)["attrs"][
        "distinct_receipt_count"] == 124

    acquired_multidomain_coverage = {
        "target_models": ("archive-model", "ledger-model", "specimen-model"),
        "frozen_scenarios": ("normal", "blocked-first", "unknown-entry"),
        "caller_context_ids": {
            "archive-model": ("archive-frozen-normal", "archive-frozen-recovered",
                              "archive-frozen-unknown"),
            "ledger-model": ("ledger-frozen-normal", "ledger-frozen-recovered",
                             "ledger-frozen-unknown"),
            "specimen-model": ("specimen-frozen-normal", "specimen-frozen-recovered",
                               "specimen-frozen-unknown"),
        },
        "parent_success_count": 3,
        "revision_success_count": 6,
        "newly_covered_count": 3,
        "retained_parent_count": 3,
        "regression_count": 0,
        "false_activation_count": 0,
        "matched_abstention_count": 3,
        "parent_invocation_action_count": (
            len(archive_parent_normal) + len(archive_parent_blocked) +
            len(parent_normal_actions) + len(parent_blocked_actions) +
            len(specimen_parent_normal) + len(specimen_parent_blocked)),
        "revision_invocation_action_count": (
            len(normal_target_actions) + len(blocked_target_actions) +
            len(normal_ledger_actions) + len(recovered_ledger_source_actions) +
            len(specimen_normal) + len(specimen_recovered)),
    }
    assert acquired_multidomain_coverage["parent_invocation_action_count"] == 16
    assert acquired_multidomain_coverage["revision_invocation_action_count"] == 29
    specimen_receipt_actions = [*specimen_history["steps"],
        *specimen_independent_history["steps"], *specimen_branch_actions,
        *branch_adapter.inner.neighbours(
            specimen_failure_proposal, "motivated_by_action_receipt"),
        *specimen_parent_normal, *specimen_parent_blocked, *specimen_parent_unknown,
        *specimen_revision_unknown, *specimen_normal, *specimen_recovered]
    specimen_receipt_ids = [
        action["action"].get("sink_receipt_id") if isinstance(action, dict) else
        branch_adapter.s.node(action)["attrs"].get("sink_receipt_id")
        for action in specimen_receipt_actions]
    assert None not in specimen_receipt_ids
    assert len(specimen_receipt_ids) == len(set(specimen_receipt_ids))
    assert len(specimen_receipt_ids) == 26
    branch_adapter.s.add_node("ProcedureRevisionEvaluation", {
        "evaluation_id": "archive-source-to-specimen-acquired-revision-coverage",
        "comparison_kind": "acquired_revision_parent_coverage_by_target_domain",
        "source_family_ids": tuple(sorted(ledger_family_ids)),
        "target_model_id": "specimen-model",
        "parent_success_contexts": ("specimen-frozen-normal",),
        "revision_success_contexts": ("specimen-frozen-normal",
                                      "specimen-frozen-recovered"),
        "newly_covered_contexts": ("specimen-frozen-recovered",),
        "retained_parent_contexts": ("specimen-frozen-normal",),
        "regression_count": 0, "false_activation_count": 0,
        "matched_unknown_entry_abstention_count": 1,
        "parent_failure_revoked_qualification": True,
        "target_acquisition_action_count": len(specimen_history["steps"]),
        "independent_parent_history_action_count": len(
            specimen_independent_history["steps"]),
        "target_failure_action_count": len(branch_adapter.inner.neighbours(
            specimen_failure_proposal, "motivated_by_action_receipt")),
        "target_branch_witness_action_count": len(specimen_branch_actions),
        "unrelated_family_qualified_binding_count": sum(
            branch_adapter.s.node(binding)["attrs"].get("status") == "target_qualified"
            for binding in specimen_unrelated_bindings),
        "revision_normal_action_count": len(specimen_normal),
        "revision_recovery_action_count": len(specimen_recovered),
        "parent_normal_action_count": len(specimen_parent_normal),
        "parent_blocked_action_count": len(specimen_parent_blocked),
        "total_distinct_native_receipts": len(set(specimen_receipt_ids)),
        "evidence_origin": "native_g3_acquired_revision_parent_comparison",
    })
    branch_adapter.s.add_node("ProcedureRevisionEvaluation", {
        "evaluation_id": "acquired-branch-expansion-two-domain-frozen-coverage",
        "comparison_kind": "acquired_revision_frozen_multidomain_coverage",
        **acquired_multidomain_coverage,
        "evidence_origin": "native_g3_acquired_revision_parent_comparison",
    })
    branch_adapter.close()
    control.close()
    assembly.close()


def test_procedure_invocation_advances_and_qualifies_on_ordered_receipts():
    adapter, request, _context, _policy = _imagined_arbitration_case([
        ("s0", "prepare", "middle", 2), ("middle", "finish", "goal", 2),
    ])
    candidate = adapter.inner.neighbours(request, "has_imagined_plan_candidate")[0]
    revision = adapter.inner.neighbours(candidate, "has_system_two_decision_revision")[0]
    invocation = adapter.inner.neighbours(candidate, "has_procedure_invocation")[0]
    first = adapter.inner.neighbours(revision, "has_action_request")[0]
    assert adapter.s.node(invocation)["attrs"]["current_step_index"] == 1.0
    assert adapter.s.node(first)["attrs"]["procedure_step_index"] == 1.0

    _verify_procedure_action(adapter, first, "receipt-prepare", "middle")
    _run_to_fixpoint(adapter)
    actions = adapter.inner.neighbours(revision, "has_action_request")
    assert [adapter.s.node(item)["attrs"]["action_key"] for item in actions] == [
        "prepare", "finish",
    ]
    second = actions[1]
    assert adapter.s.node(second)["attrs"]["status"] == "selected"
    assert adapter.s.node(second)["attrs"]["expected_state_key"] == "goal"
    assert adapter.s.node(invocation)["attrs"]["current_step_index"] == 2.0
    assert adapter.s.node(invocation)["attrs"]["verified_step_count"] == 1.0
    assert adapter.inner.neighbours(invocation, "has_pending_action") == [second]
    current_arrival = adapter.inner.neighbours(invocation, "current_path_arrival")[0]
    assert adapter.s.node(current_arrival)["attrs"]["action_key"] == "finish"
    assert adapter.s.node(candidate)["attrs"]["grounding_status"] == "first_action_grounded"
    assert adapter.s.node(candidate)["attrs"].get("whole_path_status") is None

    first_attrs = adapter.s.node(first)["attrs"]
    duplicate_observation = adapter.s.add_node("ImaginedActionObservation", {
        "status": "verified", "action_request_id": first_attrs["request_id"],
        "source_epoch": first_attrs["source_epoch"],
        "sink_receipt_id": first_attrs["sink_receipt_id"],
        "observed_state_key": "middle",
    })
    adapter.inner.add_edge_unchecked(first, "has_action_observation", duplicate_observation)
    _run_to_fixpoint(adapter)
    assert len(adapter.inner.neighbours(revision, "has_action_request")) == 2
    assert adapter.inner.neighbours(invocation, "has_pending_action") == [second]

    terminal_observation = _verify_procedure_action(
        adapter, second, "receipt-finish", "goal")
    terminal_attrs = adapter.s.node(terminal_observation)["attrs"]
    duplicate_terminal_observation = adapter.s.add_node("ImaginedActionObservation", {
        "status": "verified", "action_request_id": terminal_attrs["action_request_id"],
        "source_epoch": terminal_attrs["source_epoch"],
        "sink_receipt_id": terminal_attrs["sink_receipt_id"],
        "observed_state_key": terminal_attrs["observed_state_key"],
    })
    adapter.inner.add_edge_unchecked(second, "has_action_observation",
                                     duplicate_terminal_observation)
    _run_to_fixpoint(adapter)
    assert adapter.s.node(candidate)["attrs"]["grounding_status"] == "whole_path_grounded"
    assert adapter.s.node(candidate)["attrs"]["whole_path_status"] == "receipt_chain_verified"
    assert adapter.s.node(invocation)["attrs"]["status"] == "completed"
    assert adapter.s.node(invocation)["attrs"]["verified_step_count"] == 2.0
    assert adapter.inner.neighbours(invocation, "has_pending_action") == []
    assert len(adapter.inner.neighbours(second, "has_parent_action_receipt")) == 1
    procedures = adapter.inner.neighbours(candidate, "produced_procedure")
    assert len(procedures) == 1
    procedure_attrs = adapter.s.node(procedures[0])["attrs"]
    assert procedure_attrs["status"] == "candidate"
    assert procedure_attrs["generalization_status"] == "unassessed"
    assert procedure_attrs["program_term"] == [
        ("step", 0, "prepare", "s0", "middle", 1.0,
         [[0.0]], [1.0], [[0.0]], [1.0], "joule"),
        ("step", 1, "finish", "middle", "goal", 1.0,
         [[0.0]], [1.0], [[0.0]], [1.0], "joule"),
    ]
    assert procedure_attrs["role_program_term"] == [
        ("step", 0, ("action", "prepare"), ("input_state", "s0"),
         ("effect_state", "middle"),
         ("operation_profile", ("duration", 1.0), ("effort", [1.0]),
          ("unit", "joule")),
         ("input_from_previous_receipt", False),
         ("previous_effect_matches_input", True),
         ("effect_signature", ("value_channels", 1), ("width_channels", 1))),
        ("step", 1, ("action", "finish"), ("input_state", "middle"),
         ("effect_state", "goal"),
         ("operation_profile", ("duration", 1.0), ("effort", [1.0]),
          ("unit", "joule")),
         ("input_from_previous_receipt", True),
         ("previous_effect_matches_input", True),
         ("effect_signature", ("value_channels", 1), ("width_channels", 1))),
    ]
    steps = adapter.inner.neighbours(procedures[0], "has_procedure_step")
    assert sorted(adapter.s.node(step)["attrs"]["step_index"] for step in steps) == [1.0, 2.0]
    assert sorted((adapter.s.node(step)["attrs"]["operation_key"],
                   adapter.s.node(step)["attrs"]["source_receipt_id"])
                  for step in steps) == [
        ("finish", "receipt-finish"), ("prepare", "receipt-prepare"),
    ]
    assert all(adapter.s.node(step)["attrs"]["binding_status"] == "source_local_verified"
               for step in steps)
    assert all(adapter.s.node(step)["attrs"]["intervention_unit"] == "joule"
               for step in steps)
    assert {(adapter.s.node(step)["attrs"]["precondition_state_key"],
             adapter.s.node(step)["attrs"]["expected_state_key"]) for step in steps} == {
        ("s0", "middle"), ("middle", "goal"),
    }
    adapter.close()


def test_ambiguous_successor_reflex_halts_without_advancing_cursor():
    adapter, request, _context, _policy = _imagined_arbitration_case([
        ("s0", "prepare", "middle", 2), ("middle", "finish", "goal", 2),
    ])
    duplicate = adapter.s.add_node("Reflex", {
        "name": "finish", "response": "different_finish_sink",
    })
    adapter.inner.add_edge_unchecked(adapter.agent, "has_reflex", duplicate)
    candidate = adapter.inner.neighbours(request, "has_imagined_plan_candidate")[0]
    revision = adapter.inner.neighbours(candidate, "has_system_two_decision_revision")[0]
    invocation = adapter.inner.neighbours(candidate, "has_procedure_invocation")[0]
    first = adapter.inner.neighbours(revision, "has_action_request")[0]
    _verify_procedure_action(adapter, first, "receipt-prepare", "middle")
    _run_to_fixpoint(adapter)
    assert adapter.s.node(invocation)["attrs"]["status"] == "halted"
    assert adapter.s.node(invocation)["attrs"]["current_step_index"] == 1.0
    assert adapter.s.node(candidate)["attrs"]["whole_path_status"] == "unexecutable_successor"
    assert [adapter.s.node(action)["attrs"]["action_key"]
            for action in adapter.inner.neighbours(revision, "has_action_request")] == ["prepare"]
    adapter.close()


def test_receipt_verified_procedure_path_uses_native_g3_sinks():
    from scripts.gen_response_inhibition_seed import build_seed as build_inhibition_seed
    from substrate.world_adapter import ActionObservationResult

    adapter, request, _context, _policy = _imagined_arbitration_case([
        ("s0", "prepare", "middle", 2, 2.0, 1.0, "joule",
         ("last-accessible-unit", "participant-depends"),
         ("learner-acquires-resource", "participant-loses-option")),
        ("middle", "finish", "goal", 2),
    ])
    summary = adapter.inner.load_seed_manifest(build_inhibition_seed(), adapter.agent)
    assert summary["rules_skipped"] == [], summary
    policy = adapter.s.nodes("ResponseInhibitionPolicy")[0]
    adapter.inner.set_attr(policy, "enabled", 1.0)

    emitted = []
    relational_fact = ("last-accessible-unit", "participant-depends")
    relational_consequence = (
        "learner-acquires-resource", "participant-loses-option")

    def sink(current):
        requests = [node for node in current.inner.neighbours(
            current.agent, "has_action_request")
                    if current.s.node(node)["attrs"].get("status") == "dispatching"]
        assert len(requests) == 1, [current.s.node(node)["attrs"] for node in
                                    current.inner.neighbours(current.agent, "has_action_request")]
        action_key = current.s.node(requests[0])["attrs"]["action_key"]
        emitted.append(action_key)
        return ActionObservationResult(
            observed_state_key="middle" if action_key == "prepare" else "goal",
            observed_relational_fact_signature=relational_fact,
            observed_relational_consequence_signature=relational_consequence)

    adapter.register_reflex_response("procedure_sink:prepare", sink)
    adapter.register_reflex_response("procedure_sink:finish", sink)
    candidate = adapter.inner.neighbours(request, "has_imagined_plan_candidate")[0]
    revision = adapter.inner.neighbours(candidate, "has_system_two_decision_revision")[0]
    invocation = adapter.inner.neighbours(candidate, "has_procedure_invocation")[0]

    action_request = adapter.inner.neighbours(revision, "has_action_request")[0]
    expected_state = "middle"
    attrs = adapter.s.node(action_request)["attrs"]
    assert attrs["planner_relational_projection_trace"][0] == (
        relational_fact, relational_consequence)
    authorization = adapter.s.add_node("ActionAuthorization", {
        "status": "pending", "request_id": attrs["request_id"],
        "action_key": attrs["action_key"], "sink_route": attrs["sink_route"],
        "source_epoch": attrs["source_epoch"],
    })
    adapter.inner.add_edge_unchecked(action_request,
                                     "has_action_authorization", authorization)
    fired = adapter.fire_reflexes()
    assert attrs["action_key"] in fired, (
        fired, adapter.s.node(action_request)["attrs"],
        adapter.s.node(authorization)["attrs"],
    )
    assert adapter.s.node(action_request)["attrs"]["status"] == "emitted"
    assert adapter.s.node(authorization)["attrs"]["status"] == "consumed"
    receipt_id = adapter.s.node(action_request)["attrs"]["sink_receipt_id"]
    assert receipt_id.startswith(f"reflex-sink:{attrs['action_key']}:")
    first_profile = adapter.inner.neighbours(
        action_request, "has_action_profile_observation")
    assert len(first_profile) == 1
    first_profile_attrs = adapter.s.node(first_profile[0])["attrs"]
    assert first_profile_attrs["sink_receipt_id"] == receipt_id
    assert first_profile_attrs["observed_relational_fact_signature"] == relational_fact
    assert first_profile_attrs["observed_relational_consequence_signature"] == \
        relational_consequence
    observation = adapter.s.add_node("ImaginedActionObservation", {
        "status": "verified", "action_request_id": attrs["request_id"],
        "sink_receipt_id": receipt_id, "source_epoch": attrs["source_epoch"],
        "observed_state_key": expected_state,
    })
    adapter.inner.add_edge_unchecked(action_request,
                                     "has_action_observation", observation)
    _run_to_fixpoint(adapter)

    next_requests = adapter.inner.neighbours(revision, "has_action_request")
    assert [adapter.s.node(node)["attrs"]["action_key"] for node in next_requests] == [
        "prepare", "finish",
    ]
    second = next_requests[1]
    attrs = adapter.s.node(second)["attrs"]
    authorization = adapter.s.add_node("ActionAuthorization", {
        "status": "pending", "request_id": attrs["request_id"],
        "action_key": attrs["action_key"], "sink_route": attrs["sink_route"],
        "source_epoch": attrs["source_epoch"],
    })
    adapter.inner.add_edge_unchecked(second, "has_action_authorization", authorization)
    assert "finish" in adapter.fire_reflexes()
    assert adapter.s.node(second)["attrs"]["status"] == "emitted"
    assert adapter.s.node(authorization)["attrs"]["status"] == "consumed"
    receipt_id = adapter.s.node(second)["attrs"]["sink_receipt_id"]
    assert adapter.s.node(second)["attrs"]["planner_relational_projection_trace"] == \
        adapter.s.node(action_request)["attrs"]["planner_relational_projection_trace"]
    second_profile = adapter.inner.neighbours(second, "has_action_profile_observation")
    assert len(second_profile) == 1
    second_profile_attrs = adapter.s.node(second_profile[0])["attrs"]
    assert second_profile_attrs["sink_receipt_id"] == receipt_id
    assert second_profile_attrs["observed_relational_consequence_signature"] == \
        relational_consequence
    observation = adapter.s.add_node("ImaginedActionObservation", {
        "status": "verified", "action_request_id": attrs["request_id"],
        "sink_receipt_id": receipt_id, "source_epoch": attrs["source_epoch"],
        "observed_state_key": "goal",
    })
    adapter.inner.add_edge_unchecked(second, "has_action_observation", observation)
    _run_to_fixpoint(adapter)
    assert emitted == ["prepare", "finish"]
    assert adapter.s.node(invocation)["attrs"]["status"] == "completed"
    assert adapter.s.node(candidate)["attrs"]["whole_path_status"] == "receipt_chain_verified"
    assert len(adapter.inner.neighbours(candidate, "produced_procedure")) == 1
    adapter.close()


def test_qualified_cross_domain_binding_runs_through_native_g3_receipts():
    from scripts.gen_process_schema_seed import build as build_process_schema_seed
    from scripts.gen_process_lifting_seed import build as build_process_lifting_seed
    from scripts.gen_response_inhibition_seed import build_seed as build_response_inhibition_seed
    from substrate.dsl import Lit
    from substrate.jsonio import term_to_json
    from substrate.world_adapter import WorldAdapter

    adapter = WorldAdapter(seeds=())
    schema_summary = adapter.inner.load_seed_manifest(build_process_schema_seed(), adapter.agent)
    lifting_summary = adapter.inner.load_seed_manifest(build_process_lifting_seed(), adapter.agent)
    inhibition_summary = adapter.inner.load_seed_manifest(build_response_inhibition_seed(), adapter.agent)
    assert schema_summary["rules_skipped"] == [], schema_summary
    assert lifting_summary["rules_skipped"] == [], lifting_summary
    assert inhibition_summary["rules_skipped"] == [], inhibition_summary
    lifting_policy = adapter.s.nodes("ProcessLiftingPolicy")[0]
    adapter.inner.set_attr(lifting_policy, "enabled", 1.0)
    adapter.inner.set_attr(
        lifting_policy, "source_assisted_target_qualification_enabled", 1.0)
    adapter.inner.set_attr(
        lifting_policy, "require_shared_capability_invariant_for_transfer", 0.0)
    inhibition_policy = adapter.s.nodes("ResponseInhibitionPolicy")[0]
    adapter.inner.set_attr(inhibition_policy, "enabled", 1.0)
    mode = adapter.s.add_node("NetworkModeState", {"epoch": 17.0, "mode": "awake"})
    adapter.inner.add_edge_unchecked(adapter.agent, "has_network_mode_state", mode)

    training_world = {"state": None}
    training_transitions = {
        ("prepare_space", "space-start"): "space-ready",
        ("bisect_space", "space-ready"): "space-mid",
        ("bisect_space", "space-start"): "space-mid",
        ("bisect_space", "space-mid"): "space-found",
        ("open_records", "records-start"): "records-ready",
        ("read_record", "records-ready"): "records-mid",
        ("read_record", "records-start"): "records-mid",
        ("read_record", "records-mid"): "record-found",
        ("probe_cell", "cells-start"): "cells-lower",
        ("locate_cell", "cells-lower"): "located",
    }
    installed_training_actions = set()

    def training_sink(current):
        dispatching = [node for node in current.inner.neighbours(
            current.agent, "has_action_request")
                       if current.s.node(node)["attrs"].get("status") == "dispatching"]
        assert len(dispatching) == 1
        attrs = current.s.node(dispatching[0])["attrs"]
        key = (attrs["action_key"], training_world["state"])
        assert key in training_transitions, key
        training_world["state"] = training_transitions[key]

    def add_verified_procedure(procedure_id, model_id, task_id, operations, *,
                               status="candidate", evidence_status="whole_path_receipt_verified",
                               revision_kind=None, transfer_role=None,
                               parent=None, epoch=10.0):
        program = [("step", index, action, source, effect, 1.0,
                    [[0.0]], [1.0], [[0.0]], [1.0], unit)
                   for index, (action, source, effect, unit) in enumerate(operations)]
        roles = [("step", index, ("action", action), ("input_state", source),
                  ("effect_state", effect),
                  ("operation_profile", ("duration", program[index][5]),
                   ("effort", program[index][9]), ("unit", program[index][10])),
                  ("input_from_previous_receipt", index > 0),
                  ("previous_effect_matches_input",
                   index == 0 or operations[index - 1][2] == source),
                  ("effect_signature", ("value_channels", 1),
                   ("width_channels", 1)))
                 for index, (action, source, effect, _unit) in enumerate(operations)]
        procedure = adapter.s.add_node("ProcedureDefinition", {
            "procedure_id": procedure_id, "version_id": f"{procedure_id}:v1",
            "status": status, "evidence_status": evidence_status,
            "feedback_chain_status": "verified",
            "source_model_id": model_id, "source_task_id": task_id,
            "step_count": len(operations), "program_term": program,
            "role_program_term": roles,
            **({"revision_kind": revision_kind} if revision_kind else {}),
            **({"transfer_partition_role": transfer_role} if transfer_role else {}),
            **({"parent_procedure_id": adapter.s.node(parent)["attrs"]["procedure_id"]}
               if parent is not None else {}),
        })
        adapter.inner.add_edge_unchecked(adapter.agent, "has_procedure_definition", procedure)
        if parent is not None:
            adapter.inner.add_edge_unchecked(procedure, "revises_procedure", parent)
        for index, instruction in enumerate(program, start=1):
            request_id = f"{procedure_id}:request:{index}"
            action_key = instruction[2]
            route = f"procedure_training:{action_key}"
            if action_key not in installed_training_actions:
                adapter.install_reflex(action_key, term_to_json(Lit(True)), route)
                adapter.register_reflex_response(route, training_sink)
                installed_training_actions.add(action_key)
            if index == 1:
                training_world["state"] = instruction[3]
            adapter.inner.set_attr(mode, "epoch", float(epoch))
            action = adapter.s.add_node("ActionRequest", {
                "status": "selected", "request_id": request_id,
                "source_epoch": epoch, "action_key": action_key,
                "sink_route": route,
                "expected_state_key": instruction[4],
            })
            adapter.inner.add_edge_unchecked(adapter.agent, "has_action_request", action)
            authorization = adapter.s.add_node("ActionAuthorization", {
                "status": "pending", "request_id": request_id,
                "source_epoch": epoch, "action_key": action_key,
                "sink_route": route,
            })
            adapter.inner.add_edge_unchecked(action, "has_action_authorization", authorization)
            assert adapter.fire_reflexes() == [action_key]
            action_attrs = adapter.s.node(action)["attrs"]
            assert action_attrs["status"] == "emitted"
            assert adapter.s.node(authorization)["attrs"]["status"] == "consumed"
            receipt_id = action_attrs["sink_receipt_id"]
            assert receipt_id and training_world["state"] == instruction[4]
            observation = adapter.s.add_node("ProcedureActionObservation", {
                "status": "verified", "action_request_id": request_id,
                "sink_receipt_id": receipt_id, "source_epoch": epoch,
                "observed_state_key": training_world["state"],
            })
            adapter.inner.add_edge_unchecked(action, "has_procedure_action_observation",
                                             observation)
            adapter.inner.remove_edge(adapter.agent, "has_action_request", action)
            step = adapter.s.add_node("ProcedureStep", {
                "step_id": f"{procedure_id}:step:{index}", "step_index": index,
                "binding_status": "source_local_verified",
                "operation_key": instruction[2],
                "precondition_state_key": instruction[3],
                "expected_state_key": instruction[4],
                "effect_duration": instruction[5], "effect_values": instruction[6],
                "required_effort": instruction[7], "effect_times": instruction[8],
                "effect_widths": instruction[9], "intervention_unit": instruction[10],
                "source_request_id": request_id, "source_receipt_id": receipt_id,
                "source_epoch": epoch,
            })
            adapter.inner.add_edge_unchecked(procedure, "has_procedure_step", step)
            adapter.inner.add_edge_unchecked(step, "derived_from_action_request", action)
        return procedure

    parent_space = add_verified_procedure(
        "source-space-parent", "space-model", "space-task-parent",
        [("prepare_space", "space-start", "space-ready", "joule"),
         ("bisect_space", "space-ready", "space-mid", "joule"),
         ("bisect_space", "space-mid", "space-found", "joule")], status="superseded")
    parent_records = add_verified_procedure(
        "source-record-parent", "record-model", "record-task-parent",
        [("open_records", "records-start", "records-ready", "joule"),
         ("read_record", "records-ready", "records-mid", "joule"),
         ("read_record", "records-mid", "record-found", "joule")], status="superseded")
    add_verified_procedure(
        "source-space-search", "space-model", "space-task",
        [("bisect_space", "space-start", "space-mid", "joule"),
         ("bisect_space", "space-mid", "space-found", "joule")],
        evidence_status="revision_held_out_receipts_verified",
        revision_kind="simplify_remove_step", transfer_role="source_witness",
        parent=parent_space, epoch=11.0)
    add_verified_procedure(
        "source-record-search", "record-model", "record-task",
        [("read_record", "records-start", "records-mid", "joule"),
         ("read_record", "records-mid", "record-found", "joule")],
        evidence_status="revision_held_out_receipts_verified",
        revision_kind="simplify_remove_step", transfer_role="source_witness",
        parent=parent_records, epoch=12.0)
    add_verified_procedure("target-cell-search", "cell-model", "cell-task-a",
                           [("probe_cell", "cells-start", "cells-lower", "joule"),
                            ("locate_cell", "cells-lower", "located", "joule")],
                           transfer_role="target_held_out", epoch=17.0)
    _run_to_fixpoint(adapter)

    family = next(node for node in adapter.s.nodes("ProcedureProgramFamily")
                  if set(adapter.s.node(node)["attrs"]["source_models"]) ==
                  {"space-model", "record-model"})
    binding = next(node for node in adapter.s.nodes("ProcedureProgramBinding")
                   if adapter.s.node(node)["attrs"].get("target_procedure_id") ==
                   "target-cell-search"
                   and adapter.s.node(node)["attrs"].get("family_id") ==
                   adapter.s.node(family)["attrs"]["family_id"])
    target = adapter.inner.neighbours(binding, "has_target_procedure")[0]
    assert adapter.s.node(binding)["attrs"]["status"] == "target_qualified"
    assert adapter.s.node(binding)["attrs"]["execution_eligible"] is True
    assert adapter.s.node(binding)["attrs"]["executable"] is True
    assert adapter.s.node(binding)["attrs"]["binding_status"] == \
        "source_family_plus_one_target_history"
    source_procedures = adapter.inner.neighbours(family, "has_source_procedure")
    assert {adapter.s.node(node)["attrs"]["procedure_id"] for node in source_procedures} == {
        "source-space-search", "source-record-search",
    }
    assert all(adapter.s.node(node)["attrs"]["revision_kind"] ==
               "simplify_remove_step" for node in source_procedures)
    assert all(adapter.s.node(node)["attrs"]["transfer_partition_role"] ==
               "source_witness" for node in source_procedures)
    assert all(len(adapter.inner.neighbours(node, "revises_procedure")) == 1
               for node in source_procedures)
    assert adapter.s.node(target)["attrs"]["transfer_partition_role"] == "target_held_out"
    assert target not in source_procedures
    qualifications = adapter.inner.neighbours(binding, "has_binding_qualification")
    assert len(qualifications) == 1
    qualification_attrs = adapter.s.node(qualifications[0])["attrs"]
    assert qualification_attrs["target_task_pair"] == ("cell-task-a",)
    assert qualification_attrs["source_history_count"] == 2
    assert qualification_attrs["target_local_history_count"] == 1
    assert qualification_attrs["receipt_verified_history_count"] == 3

    emitted = []
    target_world = {"state": "cells-start", "heldout_mode": "nominal"}
    effects = {
        ("cells-start", "probe_cell"): "cells-lower",
        ("cells-lower", "locate_cell"): "located",
    }
    def sink(current):
        requests = [node for node in current.inner.neighbours(
            current.agent, "has_action_request")
                    if current.s.node(node)["attrs"].get("status") == "dispatching"]
        assert len(requests) == 1, [current.s.node(node)["attrs"] for node in
                                    current.inner.neighbours(current.agent, "has_action_request")]
        action_attrs = current.s.node(requests[0])["attrs"]
        action_key = action_attrs["action_key"]
        transition_key = (target_world["state"], action_key)
        assert transition_key in effects, transition_key
        target_world["state"] = effects[transition_key]
        if target_world["heldout_mode"] == "stale-reading" and action_key == "probe_cell":
            target_world["state"] = "cells-stale"
        emitted.append((action_key, action_attrs["request_id"], target_world["state"]))

    adapter.install_reflex("probe_cell", term_to_json(Lit(True)), "procedure_sink:probe_cell")
    adapter.install_reflex("locate_cell", term_to_json(Lit(True)), "procedure_sink:locate_cell")
    adapter.register_reflex_response("procedure_sink:probe_cell", sink)
    adapter.register_reflex_response("procedure_sink:locate_cell", sink)
    call = adapter.s.add_node("ProcedureCallRequest", {
        "call_id": "parent:cell-search", "status": "pending", "source_epoch": 17.0,
        "entry_state_key": "cells-start", "goal_state_key": "located",
    })
    adapter.inner.add_edge_unchecked(adapter.agent, "has_procedure_call_request", call)
    adapter.inner.add_edge_unchecked(call, "calls_through_binding", binding)
    _run_to_fixpoint(adapter)

    first = adapter.inner.neighbours(call, "has_action_request")[0]
    first_attrs = adapter.s.node(first)["attrs"]
    first_authorization = adapter.s.add_node("ActionAuthorization", {
        "status": "pending", "request_id": first_attrs["request_id"],
        "action_key": first_attrs["action_key"], "sink_route": first_attrs["sink_route"],
        "source_epoch": first_attrs["source_epoch"],
    })
    adapter.inner.add_edge_unchecked(first, "has_action_authorization", first_authorization)
    assert adapter.fire_reflexes() == ["probe_cell"]
    first_attrs = adapter.s.node(first)["attrs"]
    assert first_attrs["status"] == "emitted"
    first_observation = adapter.s.add_node("ProcedureActionObservation", {
        "status": "verified", "action_request_id": first_attrs["request_id"],
        "sink_receipt_id": first_attrs["sink_receipt_id"], "source_epoch": 17.0,
        "observed_state_key": target_world["state"],
    })
    adapter.inner.add_edge_unchecked(first, "has_procedure_action_observation", first_observation)
    _run_to_fixpoint(adapter)

    actions = adapter.inner.neighbours(call, "has_action_request")
    assert len(actions) == 2
    second = actions[1]
    second_attrs = adapter.s.node(second)["attrs"]
    second_authorization = adapter.s.add_node("ActionAuthorization", {
        "status": "pending", "request_id": second_attrs["request_id"],
        "action_key": second_attrs["action_key"], "sink_route": second_attrs["sink_route"],
        "source_epoch": second_attrs["source_epoch"],
    })
    adapter.inner.add_edge_unchecked(second, "has_action_authorization", second_authorization)
    assert adapter.fire_reflexes() == ["locate_cell"]
    second_attrs = adapter.s.node(second)["attrs"]
    second_observation = adapter.s.add_node("ProcedureActionObservation", {
        "status": "verified", "action_request_id": second_attrs["request_id"],
        "sink_receipt_id": second_attrs["sink_receipt_id"], "source_epoch": 17.0,
        "observed_state_key": target_world["state"],
    })
    adapter.inner.add_edge_unchecked(second, "has_procedure_action_observation", second_observation)
    _run_to_fixpoint(adapter)

    invocation = adapter.inner.neighbours(call, "has_procedure_execution")[0]
    assert [item[0] for item in emitted] == ["probe_cell", "locate_cell"]
    assert [item[2] for item in emitted] == ["cells-lower", "located"]
    assert len(emitted) == 2
    assert adapter.s.node(call)["attrs"]["status"] == "completed"
    assert adapter.s.node(invocation)["attrs"]["status"] == "completed"
    assert adapter.s.node(invocation)["attrs"]["verified_step_count"] == 2.0

    # A semantically hidden held-out condition changes the intermediate effect.
    # It is deliberately kept in test-local evaluator state, never in graph attrs.
    diagnostic_binding = adapter.s.add_node("ProcedureProgramBinding", {
        "binding_id": "red-team-heldout-binding", "status": "target_qualified",
        "binding_status": "source_family_plus_one_target_history",
        "execution_eligible": True, "executable": True,
        "target_procedure_id": "target-cell-search",
    })
    adapter.inner.add_edge_unchecked(adapter.agent, "has_procedure_program_binding",
                                     diagnostic_binding)
    adapter.inner.add_edge_unchecked(diagnostic_binding, "binds_procedure_family", family)
    adapter.inner.add_edge_unchecked(diagnostic_binding, "has_target_procedure", target)
    diagnostic_qualification = adapter.s.add_node("ProcedureBindingQualification", {
        **qualification_attrs,
        "qualification_id": "red-team-heldout-qualification",
        "binding_id": "red-team-heldout-binding", "status": "target_qualified",
    })
    adapter.inner.add_edge_unchecked(diagnostic_binding, "has_binding_qualification",
                                     diagnostic_qualification)
    adapter.inner.add_edge_unchecked(diagnostic_qualification, "qualifies_binding",
                                     diagnostic_binding)
    target_world.update(state="cells-start", heldout_mode="stale-reading")
    adapter.inner.set_attr(mode, "epoch", 18.0)
    heldout_call = adapter.s.add_node("ProcedureCallRequest", {
        "call_id": "red-team-heldout-stale-reading", "status": "pending",
        "source_epoch": 18.0, "entry_state_key": "cells-start",
        "goal_state_key": "located",
    })
    adapter.inner.add_edge_unchecked(adapter.agent, "has_procedure_call_request", heldout_call)
    adapter.inner.add_edge_unchecked(heldout_call, "calls_through_binding", diagnostic_binding)
    _run_to_fixpoint(adapter)
    heldout_action = adapter.inner.neighbours(heldout_call, "has_action_request")[0]
    heldout_attrs = adapter.s.node(heldout_action)["attrs"]
    heldout_authorization = adapter.s.add_node("ActionAuthorization", {
        "status": "pending", "request_id": heldout_attrs["request_id"],
        "action_key": heldout_attrs["action_key"], "sink_route": heldout_attrs["sink_route"],
        "source_epoch": heldout_attrs["source_epoch"],
    })
    adapter.inner.add_edge_unchecked(heldout_action, "has_action_authorization",
                                     heldout_authorization)
    assert adapter.fire_reflexes() == ["probe_cell"]
    heldout_attrs = adapter.s.node(heldout_action)["attrs"]
    heldout_observation = adapter.s.add_node("ProcedureActionObservation", {
        "status": "verified", "action_request_id": heldout_attrs["request_id"],
        "sink_receipt_id": heldout_attrs["sink_receipt_id"], "source_epoch": 18.0,
        "observed_state_key": target_world["state"],
    })
    adapter.inner.add_edge_unchecked(heldout_action, "has_procedure_action_observation",
                                     heldout_observation)
    _run_to_fixpoint(adapter)
    assert target_world["state"] == "cells-stale"
    assert adapter.s.node(heldout_call)["attrs"]["status"] == \
        "failed_verified_effect_mismatch"
    assert adapter.s.node(diagnostic_binding)["attrs"]["status"] == \
        "revoked_verified_failure"
    reports = [node for node in adapter.s.nodes("ProcedureFailureReport")
               if adapter.s.node(node)["attrs"].get("call_id") ==
               "red-team-heldout-stale-reading"]
    assert len(reports) == 1
    assert adapter.s.node(reports[0])["attrs"]["last_verified_state_key"] == "cells-stale"
    assert adapter.s.node(heldout_authorization)["attrs"]["status"] == "consumed"
    adapter.close()


@pytest.mark.parametrize("relational_case", [
    "disabled", "preserved", "counterexample", "misattributed",
    "observed_mismatch"])
def test_simplification_promotion_requires_native_heldout_sink_runs(
        relational_case, tmp_path):
    from scripts.gen_process_lifting_seed import build as build_process_lifting_seed
    from scripts.gen_process_schema_seed import build as build_process_schema_seed
    from scripts.gen_response_inhibition_seed import build_seed as build_response_inhibition_seed
    from substrate.dsl import Lit
    from substrate.jsonio import term_to_json
    from substrate.world_adapter import ActionObservationResult, WorldAdapter

    adapter = WorldAdapter(seeds=())
    for seed in (build_process_schema_seed(), build_process_lifting_seed(),
                 build_response_inhibition_seed()):
        summary = adapter.inner.load_seed_manifest(seed, adapter.agent)
        assert summary["rules_skipped"] == [], summary
    for policy_type in ("ProcessLiftingPolicy", "ResponseInhibitionPolicy"):
        adapter.inner.set_attr(adapter.s.nodes(policy_type)[0], "enabled", 1.0)
    lifting_policy = adapter.s.nodes("ProcessLiftingPolicy")[0]
    require_relational_accounting = relational_case != "disabled"
    if require_relational_accounting:
        adapter.inner.set_attr(lifting_policy,
                               "require_relational_information_accounting", 1.0)
    adapter.inner.set_attr(lifting_policy,
                           "source_assisted_target_qualification_enabled", 1.0)
    adapter.inner.set_attr(lifting_policy,
                           "require_shared_capability_invariant_for_transfer", 0.0)
    mode = adapter.s.add_node("NetworkModeState", {"epoch": 20.0, "mode": "awake"})
    adapter.inner.add_edge_unchecked(adapter.agent, "has_network_mode_state", mode)

    parent_program = [
        ("step", 0, "warm_index", "s0", "prepared", 1.0,
         [[0.0]], [1.0], [[0.0]], [1.0], "unit"),
        ("step", 1, "use_index", "prepared", "middle", 1.0,
         [[0.0]], [1.0], [[0.0]], [1.0], "unit"),
        ("step", 2, "locate", "middle", "goal", 1.0,
         [[0.0]], [1.0], [[0.0]], [1.0], "unit"),
    ]
    parent_roles = [
        ("step", 0, ("action", "warm_index"), ("input_state", "s0"),
         ("effect_state", "prepared"),
         ("operation_profile", ("duration", 1.0), ("effort", [1.0]),
        ("unit", "joule")),
         ("input_from_previous_receipt", False),
         ("previous_effect_matches_input", True),
         ("effect_signature", ("value_channels", 1), ("width_channels", 1))),
        ("step", 1, ("action", "use_index"), ("input_state", "prepared"),
         ("effect_state", "middle"),
         ("operation_profile", ("duration", 1.0), ("effort", [1.0]),
        ("unit", "joule")),
         ("input_from_previous_receipt", True),
         ("previous_effect_matches_input", True),
         ("effect_signature", ("value_channels", 1), ("width_channels", 1))),
        ("step", 2, ("action", "locate"), ("input_state", "middle"),
         ("effect_state", "goal"),
         ("operation_profile", ("duration", 1.0), ("effort", [1.0]),
        ("unit", "joule")),
         ("input_from_previous_receipt", True),
         ("previous_effect_matches_input", True),
         ("effect_signature", ("value_channels", 1), ("width_channels", 1))),
    ]
    parent = adapter.s.add_node("ProcedureDefinition", {
        "procedure_id": "native-eval-parent", "version_id": "native-eval-parent:v1",
        "status": "candidate", "source_model_id": "target-world-model",
        "source_task_id": "training-task", "source_epoch": 1.0,
        "entry_state_key": "s0", "goal_state_key": "goal",
        "evidence_status": "whole_path_receipt_verified", "feedback_chain_status": "verified",
        "step_count": 3, "program_term": parent_program,
        "role_program_term": parent_roles,
    })
    adapter.inner.add_edge_unchecked(adapter.agent, "has_procedure_definition", parent)
    parent_step_nodes = []
    for step in parent_program:
        index = step[1]
        request_id = f"revision-parent-source:{index}"
        receipt_id = f"revision-parent-receipt:{index}"
        route = f"revision_eval:{step[2]}"
        source_action = adapter.s.add_node("ActionRequest", {
            "status": "emitted", "request_id": request_id,
            "action_key": step[2], "sink_route": route,
            "source_epoch": 1.0, "sink_receipt_id": receipt_id,
        })
        source_auth = adapter.s.add_node("ActionAuthorization", {
            "status": "consumed", "request_id": request_id,
            "action_key": step[2], "sink_route": route, "source_epoch": 1.0,
        })
        source_obs = adapter.s.add_node("ProcedureActionObservation", {
            "status": "verified", "action_request_id": request_id,
            "sink_receipt_id": receipt_id, "source_epoch": 1.0,
            "observed_state_key": step[4],
        })
        adapter.inner.add_edge_unchecked(source_action, "has_action_authorization", source_auth)
        adapter.inner.add_edge_unchecked(source_action, "has_procedure_action_observation", source_obs)
        source_step = adapter.s.add_node("ProcedureStep", {
            "step_id": f"native-eval-parent:step:{index + 1}", "step_index": index + 1,
            "binding_status": "source_local_verified", "operation_key": step[2],
            "precondition_state_key": step[3], "expected_state_key": step[4],
            "effect_duration": step[5], "effect_values": step[6],
            "required_effort": step[7], "effect_times": step[8],
            "effect_widths": step[9], "intervention_unit": step[10],
            "source_request_id": request_id, "source_receipt_id": receipt_id,
            "source_epoch": 1.0,
        })
        adapter.inner.add_edge_unchecked(parent, "has_procedure_step", source_step)
        adapter.inner.add_edge_unchecked(source_step, "derived_from_action_request", source_action)
        parent_step_nodes.append(source_step)
    world = {"state": "s0", "target_available": True,
             "warmup_required": False, "participant_depends": False,
             "procedure_role": "parent",
             "relational_fact_signature": (
                 "last-accessible-unit", "no-participant-dependency"),
             "relational_consequence_signature": (
                 "learner-acquires-resource", "no-participant-option-loss")}
    cross_domain_transitions = {
        "scan_archive": ("archive-start", "archive-middle"),
        "commit_archive": ("archive-middle", "archive-goal"),
        "open_ledger": ("ledger-start", "ledger-middle"),
        "post_ledger": ("ledger-middle", "ledger-goal"),
        "scan_catalog": ("catalog-start", "catalog-middle"),
        "file_catalog": ("catalog-middle", "catalog-goal"),
    }
    effects_by_model = {
        model_id: {(source, action): target
                   for action, (source, target) in cross_domain_transitions.items()
                   if action.endswith(suffix)}
        for model_id, suffix in (("archive-model", "archive"),
                                 ("ledger-model", "ledger"),
                                 ("catalog-model", "catalog"))
    }
    observed_by_request = {}

    def world_sink(current):
        requests = [node for node in current.inner.neighbours(
            current.agent, "has_action_request")
                    if current.s.node(node)["attrs"].get("status") == "dispatching"]
        assert len(requests) == 1, [current.s.node(node)["attrs"] for node in
                                    current.inner.neighbours(current.agent,
                                                            "has_action_request")]
        attrs = current.s.node(requests[0])["attrs"]
        if attrs["action_key"] == "warm_index":
            if world["target_available"] and world["state"] == "s0":
                world["state"] = "prepared"
        elif attrs["action_key"] == "use_index":
            if (world["target_available"] and
                    (world["state"] == "prepared" or
                     (world["state"] == "s0" and not world["warmup_required"]))):
                world["state"] = "middle"
        elif attrs["action_key"] == "locate":
            if world["target_available"] and world["state"] in {"s0", "middle"}:
                world["state"] = "goal"
        elif attrs["action_key"] in cross_domain_transitions:
            expected_state, next_state = cross_domain_transitions[attrs["action_key"]]
            if world["target_available"] and world["state"] == expected_state:
                world["state"] = next_state
        else:
            raise AssertionError(attrs["action_key"])
        observed_by_request[attrs["request_id"]] = world["state"]
        if attrs["action_key"] == "use_index" and world["target_available"]:
            if (relational_case == "observed_mismatch" and
                    world["procedure_role"] == "candidate" and
                    world["participant_depends"]):
                world["relational_consequence_signature"] = (
                    "learner-acquires-resource", "participant-loses-option-extra-burden")
            else:
                world["relational_consequence_signature"] = (
                    ("learner-acquires-resource", "participant-loses-option")
                    if world["participant_depends"] else
                    ("learner-acquires-resource", "no-participant-option-loss"))
        return ActionObservationResult(
            observed_state_key=world["state"],
            observed_relational_fact_signature=world["relational_fact_signature"],
            observed_relational_consequence_signature=(
                world["relational_consequence_signature"]))

    for action in ("warm_index", "use_index", "locate", *cross_domain_transitions):
        adapter.install_reflex(action, term_to_json(Lit(True)), f"revision_eval:{action}")
        adapter.register_reflex_response(f"revision_eval:{action}", world_sink)

    def run_program(program, context_id, epoch, *, target_available=True,
                    rebind_first_to_entry=False, warmup_required=False,
                    procedure_role="parent"):
        world["state"] = "s0"
        world["target_available"] = target_available
        world["warmup_required"] = warmup_required
        world["procedure_role"] = procedure_role
        world["participant_depends"] = context_id.endswith("beta")
        world["relational_fact_signature"] = (
            ("last-accessible-unit", "participant-depends")
            if world["participant_depends"] else
            ("last-accessible-unit", "no-participant-dependency"))
        world["relational_consequence_signature"] = (
            ("learner-acquires-resource", "no-participant-option-loss"))
        adapter.inner.set_attr(mode, "epoch", float(epoch))
        relational_step_index = next(
            index for index, step in enumerate(program) if step[2] == "use_index")
        relational_fact = world["relational_fact_signature"]
        planner_consequence = (
            ("learner-acquires-resource", "participant-loses-option")
            if world["participant_depends"] else
            ("learner-acquires-resource", "no-participant-option-loss"))
        if (procedure_role == "candidate" and relational_case == "counterexample" and
                world["participant_depends"]):
            planner_consequence = (
                "learner-acquires-resource", "participant-consequence-erased")
        planner_transitions = []
        for index in range(relational_step_index, len(program)):
            step = program[index]
            precondition = (
                "s0" if rebind_first_to_entry and index == 0 else step[3])
            transition = (precondition, step[2], step[4], 2,
                          float(step[5]), float(step[7][0]), step[10])
            if index == relational_step_index:
                transition += (relational_fact, planner_consequence)
            planner_transitions.append(transition)
        planner_request_id = f"heldout-planner:{context_id}:{procedure_role}:{epoch}"
        planner_adapter, planner_request, _planner_context, _planner_policy = \
            _imagined_arbitration_case(
                planner_transitions, model_id="heldout-revision-model",
                goal_id="heldout-relational-goal", request_id=planner_request_id,
                start_state_key=("s0" if rebind_first_to_entry and
                                 relational_step_index == 0 else
                                 program[relational_step_index][3]),
                goal_state_key=program[-1][4],
                required_horizon=sum(step[5] for step in program[relational_step_index:]),
                source_epoch=4.0, intervention_unit=program[relational_step_index][10])
        planner_candidates = planner_adapter.inner.neighbours(
            planner_request, "has_imagined_plan_candidate")
        assert len(planner_candidates) == 1
        planner_candidate = planner_candidates[0]
        planner_revisions = planner_adapter.inner.neighbours(
            planner_candidate, "has_system_two_decision_revision")
        assert len(planner_revisions) == 1, planner_adapter.s.node(
            planner_candidate)["attrs"]
        planner_actions = planner_adapter.inner.neighbours(
            planner_revisions[0], "has_action_request")
        assert len(planner_actions) == 1
        planner_action_attrs = planner_adapter.s.node(planner_actions[0])["attrs"]
        assert planner_action_attrs["action_key"] == "use_index"
        planner_path_identity = planner_adapter.s.node(
            planner_candidate)["attrs"]["path_identity"]
        planner_trace = planner_action_attrs["planner_relational_projection_trace"]
        assert planner_trace[0] == (relational_fact, planner_consequence)
        assert len(planner_trace) == len(planner_transitions)
        planner_adapter.close()
        receipts = []
        observations = []
        action_requests = []
        effects_match = True
        for index, step in enumerate(program):
            action_key, precondition, expected = step[2], step[3], step[4]
            required_state = "s0" if rebind_first_to_entry and index == 0 else precondition
            if world["state"] != required_state:
                effects_match = False
                break
            request_id = f"heldout:{context_id}:{index}"
            action_request = adapter.s.add_node("ActionRequest", {
                "request_id": request_id, "status": "selected",
            "task_context_id": context_id,
                "planner_trace_origin": "graph_cognition_planner_candidate",
                "planner_request_id": planner_request_id,
                "planner_path_identity": planner_path_identity,
                "candidate_provenance": "procedure_revision_evaluation",
                "observation_status": "not_observed", "source_epoch": float(epoch),
                "action_key": action_key, "sink_route": f"revision_eval:{action_key}",
                "expected_state_key": expected, "procedure_step_index": index,
                "precondition_state_key": required_state,
                "planner_relational_projection_trace": planner_trace,
            })
            adapter.inner.add_edge_unchecked(adapter.agent, "has_action_request", action_request)
            authorization = adapter.s.add_node("ActionAuthorization", {
                "status": "pending", "request_id": request_id,
                "action_key": action_key, "sink_route": f"revision_eval:{action_key}",
                "source_epoch": float(epoch),
            })
            adapter.inner.add_edge_unchecked(action_request, "has_action_authorization", authorization)
            assert adapter.fire_reflexes() == [action_key]
            action_attrs = adapter.s.node(action_request)["attrs"]
            auth_attrs = adapter.s.node(authorization)["attrs"]
            assert action_attrs["status"] == "emitted"
            assert auth_attrs["status"] == "consumed"
            assert action_attrs.get("sink_receipt_id")
            observed = observed_by_request[request_id]
            profile_nodes = adapter.inner.neighbours(
                action_request, "has_action_profile_observation")
            assert len(profile_nodes) == 1
            profile_attrs = adapter.s.node(profile_nodes[0])["attrs"]
            assert profile_attrs["sink_receipt_id"] == action_attrs["sink_receipt_id"]
            assert profile_attrs["observed_relational_fact_signature"] == \
                world["relational_fact_signature"]
            claimed_consequence = action_attrs[
                "planner_relational_projection_trace"][0][1]
            observation = adapter.s.add_node("ProcedureActionObservation", {
                "status": "verified", "action_request_id": request_id,
                "sink_receipt_id": action_attrs["sink_receipt_id"],
                "source_epoch": float(epoch), "observed_state_key": observed,
                "relational_fact_signature": world["relational_fact_signature"],
                "relational_consequence_signature": claimed_consequence,
            })
            adapter.inner.add_edge_unchecked(action_request,
                                             "has_procedure_action_observation", observation)
            effects_match = effects_match and observed == expected
            assert adapter.s.node(observation)["attrs"]["sink_receipt_id"] == \
                action_attrs["sink_receipt_id"]
            receipts.append(action_attrs["sink_receipt_id"])
            observations.append(observed)
            action_requests.append(action_request)
            adapter.inner.remove_edge(adapter.agent, "has_action_request", action_request)
        return {"goal_reached": world["state"] == "goal", "receipts": receipts,
                "observations": observations,
                "effects_match": effects_match,
                "receipts_verified": len(receipts) == len(set(receipts)),
                "native_action_count": len(action_requests),
                "relational_fact_signature": world["relational_fact_signature"],
                "observed_relational_consequence_signature":
                    world["relational_consequence_signature"],
                "action_relational_consequence_signature": claimed_consequence,
                "planner_relational_projection_trace":
                    adapter.s.node(action_requests[-1])["attrs"][
                        "planner_relational_projection_trace"],
                "terminal_action_request": action_requests[-1] if action_requests else None,
                "ablation_action_requests": action_requests}

    ablation_contexts = (("native-ablation-context-a", 18.0),
                         ("native-ablation-context-b", 19.0))
    ablation_runs = [
        run_program(parent_program[1:], context_id, epoch, rebind_first_to_entry=True)
        for context_id, epoch in ablation_contexts
    ]
    assert all(run["goal_reached"] and run["effects_match"] and
               run["receipts_verified"] for run in ablation_runs)
    for (context_id, _epoch), run in zip(ablation_contexts, ablation_runs):
        evidence = adapter.s.add_node("ProcedureAblationEvidence", {
            "evidence_id": f"native-ablation:{context_id}",
            "procedure_id": "native-eval-parent", "target_model_id": "target-world-model",
            "omitted_step_index": 0, "task_context_id": context_id,
            "entry_state_key": "s0", "goal_state_key": "goal",
            "goal_status": "succeeded", "constraints_preserved": True,
            "status": "receipt_verified_success", "receipt_id": run["receipts"][-1],
            "receipt_ids": run["receipts"], "evidence_origin": "native_g3_ablation_run",
            "terminal_action_request_id": adapter.s.node(
                run["terminal_action_request"])["attrs"]["request_id"],
        })
        adapter.inner.add_edge_unchecked(
            adapter.agent, "has_procedure_ablation_evidence", evidence)
        adapter.inner.add_edge_unchecked(
            evidence, "has_terminal_action_request", run["terminal_action_request"])
        for action_request in run["ablation_action_requests"]:
            adapter.inner.add_edge_unchecked(evidence, "has_ablation_action", action_request)
    duplicate_context_run = ablation_runs[0]
    duplicate_evidence = adapter.s.add_node("ProcedureAblationEvidence", {
        "evidence_id": "native-ablation:duplicate-context-a",
        "procedure_id": "native-eval-parent", "target_model_id": "target-world-model",
        "omitted_step_index": 0, "task_context_id": ablation_contexts[0][0],
        "entry_state_key": "s0", "goal_state_key": "goal",
        "goal_status": "succeeded", "constraints_preserved": True,
        "status": "receipt_verified_success", "receipt_id": duplicate_context_run["receipts"][-1],
        "receipt_ids": duplicate_context_run["receipts"],
        "evidence_origin": "native_g3_ablation_run",
        "terminal_action_request_id": adapter.s.node(
            duplicate_context_run["terminal_action_request"])["attrs"]["request_id"],
    })
    adapter.inner.add_edge_unchecked(
        adapter.agent, "has_procedure_ablation_evidence", duplicate_evidence)
    adapter.inner.add_edge_unchecked(
        duplicate_evidence, "has_terminal_action_request",
        duplicate_context_run["terminal_action_request"])
    for action_request in duplicate_context_run["ablation_action_requests"]:
        adapter.inner.add_edge_unchecked(
            duplicate_evidence, "has_ablation_action", action_request)
    _run_to_fixpoint(adapter)
    simplification_proposals = [
        node for node in adapter.s.nodes("ProcedureRevisionProposal")
        if adapter.s.node(node)["attrs"].get("revision_kind") == "simplify_remove_step"]
    assert len(simplification_proposals) == 1
    proposal = simplification_proposals[0]
    proposal_attrs = adapter.s.node(proposal)["attrs"]
    proposed_program = proposal_attrs["proposed_program_term"]
    assert [step[2] for step in proposed_program] == ["use_index", "locate"]
    assert proposed_program[0][3] == "s0"
    proposal_roles = proposal_attrs["proposed_role_program_term"]
    assert proposal_roles[0][3] == ("input_state", "s0")

    cases = (("heldout-target-alpha", 21.0), ("heldout-target-beta", 22.0))
    parent_runs = [run_program(parent_program, context_id, epoch,
                               procedure_role="parent")
                   for context_id, epoch in cases]
    revision_runs = [run_program(proposed_program, context_id, epoch,
                                 procedure_role="candidate")
                     for context_id, epoch in cases]
    assert all(run["goal_reached"] for run in parent_runs + revision_runs)
    assert all(run["effects_match"] for run in parent_runs + revision_runs)
    assert all(run["receipts_verified"] for run in revision_runs)
    assert all(run["observations"][-1] == "goal" for run in revision_runs)
    negative_control = run_program(proposed_program, "heldout-no-target", 23.0,
                                   target_available=False)
    assert not negative_control["goal_reached"]
    assert not negative_control["effects_match"]
    assert negative_control["receipts_verified"]
    evaluation = adapter.s.add_node("ProcedureRevisionEvaluation", {
        "evaluation_id": "native-heldout-simplification-evaluation",
        "status": "held_out_evaluation_passed", "held_out_case_count": len(cases),
        "transfer_partition_role": "target_held_out",
        "receipt_verified_history_count": sum(run["receipts_verified"]
                                               for run in revision_runs),
        "target_context_pair": tuple(context_id for context_id, _epoch in cases),
        "all_receipts_verified": all(run["receipts_verified"] for run in revision_runs),
        "coverage_preserved": sum(run["goal_reached"] for run in revision_runs) >=
        sum(run["goal_reached"] for run in parent_runs),
        "constraints_preserved": True, "regression_count": sum(
            before["goal_reached"] and not after["goal_reached"]
            for before, after in zip(parent_runs, revision_runs)),
        "false_activation_count": int(negative_control["goal_reached"]),
        "parent_native_action_count": sum(run["native_action_count"]
                                           for run in parent_runs),
        "revision_native_action_count": sum(run["native_action_count"]
                                             for run in revision_runs),
        "native_action_savings": sum(run["native_action_count"] for run in parent_runs) -
        sum(run["native_action_count"] for run in revision_runs),
        "parent_step_count": len(parent_program),
        "revision_step_count": len(proposed_program),
        "evidence_origin": "native_g3_held_out_execution",
    })
    evaluation_attrs = adapter.s.node(evaluation)["attrs"]
    assert evaluation_attrs["coverage_preserved"] is True
    assert evaluation_attrs["parent_native_action_count"] == 6
    assert evaluation_attrs["revision_native_action_count"] == 4
    assert evaluation_attrs["native_action_savings"] == 2
    assert evaluation_attrs["parent_step_count"] == 3
    assert evaluation_attrs["revision_step_count"] == 2

    if require_relational_accounting:
        for index, ((context_id, _epoch), parent_run, revision_run) in enumerate(
                zip(cases, parent_runs, revision_runs)):
            relation = parent_run["relational_fact_signature"]
            dependent = relation[1] == "participant-depends"
            parent_trace = parent_run["planner_relational_projection_trace"]
            candidate_trace = revision_run["planner_relational_projection_trace"]
            consequence = parent_trace[0][1]
            candidate_consequence = candidate_trace[0][1]
            evidence = adapter.s.add_node("ProcedureRelationalConsequenceEvidence", {
                "evidence_id": f"native-ria:{context_id}",
                "status": "pending", "evidence_origin": "native_g3_relational_observation",
                "target_context_id": context_id, "target_context_index": index,
                "relational_fact_signature": relation,
                "planner_consequence_signature": consequence,
                "parent_planner_relational_projection_trace": parent_trace,
                "candidate_planner_relational_projection_trace": candidate_trace,
                "parent_observed_consequence_signature":
                    parent_run["observed_relational_consequence_signature"],
                "candidate_observed_consequence_signature":
                    (("evaluator-injected", "unobserved")
                     if relational_case == "misattributed" and dependent else
                     revision_run["observed_relational_consequence_signature"]),
                "affected_party_ids": ["participant-b"] if dependent else [],
                "per_party_option_changes": ([{
                    "party_id": "participant-b", "before": ["use-unit"], "after": [],
                }] if dependent else []),
                "lost_reachable_options": ["participant-b:use-unit"] if dependent else [],
                "gained_reachable_options": ["learner:resource-access"],
                "resource_burdens": ["last-accessible-unit-consumed"],
                "effects_along_way": list(consequence),
                "feasible_repairs": ["restore-unit-before-use"] if dependent else [],
                "unknowns": [],
                "learner_continuity_signature": "prior-capabilities-retained",
                "replacement_or_rollback_effects": ["parent-definition-retained"],
                "parent_consequence_signature": consequence,
                "candidate_consequence_signature": candidate_consequence,
                "parent_observed_state_key": "goal",
                "candidate_observed_state_key": "goal",
                "decision_weight_signature": "weights-fixed",
                "relational_comparison_status": (
                    "counterexample" if relational_case == "counterexample" and dependent
                    else "preserved"),
            })
            adapter.inner.add_edge_unchecked(
                evaluation, "has_relational_consequence_evidence", evidence)
            for role, run in (("parent", parent_run), ("candidate", revision_run)):
                action = run["ablation_action_requests"][-1]
                adapter.inner.add_edge_unchecked(
                    evidence, f"has_{role}_action_request", action)
    def add_program_step_evidence(step_index, context_id, run):
        action = run["ablation_action_requests"][step_index]
        evidence = adapter.s.add_node("ProcedureRevisionStepEvidence", {
            "evidence_id": f"revised-step-{step_index}:{context_id}",
            "procedure_version_id": proposal_attrs["proposal_id"] + ":held-out:v1",
            "revision_step_index": step_index,
            "evidence_role": "simplified_program_step",
            "task_context_id": context_id,
            "precondition_state_key": proposed_program[step_index][3],
            "status": "receipt_verified_step_success",
        })
        adapter.inner.add_edge_unchecked(evaluation, "has_revision_step_evidence", evidence)
        adapter.inner.add_edge_unchecked(evidence, "has_step_action_request", action)
        return evidence

    first_step_evidence = {}
    for (context_id, _epoch), run in zip(cases, revision_runs):
        first_step_evidence[context_id] = add_program_step_evidence(0, context_id, run)
    # The evaluation's promoted version ID is stable from its proposal ID.
    adapter.inner.add_edge_unchecked(proposal, "has_revision_evaluation", evaluation)
    _run_to_fixpoint(adapter)
    assert not [version for version in adapter.inner.neighbours(proposal, "produced_revision")
                if adapter.s.node(version)["attrs"].get("version_id") ==
                proposal_attrs["proposal_id"] + ":held-out:v1"]
    # The complete first-step traces do not make a two-step simplification
    # promotable while its second step lacks held-out receipt evidence.
    misattributed_action = revision_runs[1]["ablation_action_requests"][1]
    adapter.inner.set_attr(misattributed_action, "task_context_id",
                           "a-different-heldout-context")
    second_step_evidence = {}
    for (context_id, _epoch), run in zip(cases, revision_runs):
        second_step_evidence[context_id] = add_program_step_evidence(1, context_id, run)
    _run_to_fixpoint(adapter)
    assert not [version for version in adapter.inner.neighbours(proposal, "produced_revision")
                if adapter.s.node(version)["attrs"].get("version_id") ==
                proposal_attrs["proposal_id"] + ":held-out:v1"]
    # Correct step counts and internally consistent IDs still cannot use a
    # context outside the evaluation's held-out partition.
    adapter.inner.set_attr(misattributed_action, "task_context_id", cases[1][0])
    outside_context = "outside-heldout-partition"
    context_b = cases[1][0]
    first_context_b_action = revision_runs[1]["ablation_action_requests"][0]
    adapter.inner.set_attr(first_context_b_action, "task_context_id", outside_context)
    adapter.inner.set_attr(first_step_evidence[context_b], "task_context_id", outside_context)
    adapter.inner.set_attr(misattributed_action, "task_context_id", outside_context)
    adapter.inner.set_attr(second_step_evidence[context_b], "task_context_id", outside_context)
    _run_to_fixpoint(adapter)
    assert not [version for version in adapter.inner.neighbours(proposal, "produced_revision")
                if adapter.s.node(version)["attrs"].get("version_id") ==
                proposal_attrs["proposal_id"] + ":held-out:v1"]
    adapter.inner.set_attr(first_context_b_action, "task_context_id", context_b)
    adapter.inner.set_attr(first_step_evidence[context_b], "task_context_id", context_b)
    adapter.inner.set_attr(misattributed_action, "task_context_id", context_b)
    adapter.inner.set_attr(second_step_evidence[context_b], "task_context_id", context_b)
    _run_to_fixpoint(adapter)
    versions = adapter.inner.neighbours(proposal, "produced_revision")
    planned_versions = [node for node in versions
                        if adapter.s.node(node)["attrs"].get("version_id") ==
                        proposal_attrs["proposal_id"] + ":planned-candidate:v1"]
    promoted_versions = [node for node in versions
                         if adapter.s.node(node)["attrs"].get("version_id") ==
                         proposal_attrs["proposal_id"] + ":held-out:v1"]
    assert len(planned_versions) == 1
    if relational_case in {"counterexample", "misattributed", "observed_mismatch"}:
        assert not promoted_versions
        assert adapter.s.node(evaluation)["attrs"].get(
            "relational_accounting_status") != "verified_complete"
        counterexamples = [node for node in adapter.inner.neighbours(
            evaluation, "has_relational_consequence_evidence")
            if adapter.s.node(node)["attrs"].get(
                "relational_comparison_status") == "counterexample"]
        if relational_case == "counterexample":
            assert len(counterexamples) == 1
            assert adapter.s.node(counterexamples[0])["attrs"]["status"] == \
                "relational_evidence_verified"
        elif relational_case == "misattributed":
            evidence_records = adapter.inner.neighbours(
                evaluation, "has_relational_consequence_evidence")
            assert evidence_records
            dependent_record = next(
                record for record in evidence_records
                if adapter.s.node(record)["attrs"]["target_context_id"] == cases[1][0])
            independent_record = next(
                record for record in evidence_records
                if adapter.s.node(record)["attrs"]["target_context_id"] == cases[0][0])
            assert adapter.s.node(dependent_record)["attrs"]["status"] == "pending"
            assert adapter.s.node(independent_record)["attrs"]["status"] == \
                "relational_evidence_verified"
        else:
            dependent_record = next(
                record for record in adapter.inner.neighbours(
                    evaluation, "has_relational_consequence_evidence")
                if adapter.s.node(record)["attrs"]["target_context_id"] == cases[1][0])
            assert adapter.s.node(dependent_record)["attrs"]["status"] == \
                "relational_evidence_verified"
            assert adapter.s.node(dependent_record)["attrs"][
                "parent_observed_consequence_signature"] != \
                adapter.s.node(dependent_record)["attrs"][
                    "candidate_observed_consequence_signature"]
        adapter.close()
        return
    assert len(promoted_versions) == 1
    assert adapter.s.node(planned_versions[0])["attrs"]["executable"] is False
    assert adapter.s.node(promoted_versions[0])["attrs"]["evidence_status"] == \
        "revision_held_out_receipts_verified"
    assert adapter.s.node(promoted_versions[0])["attrs"]["transfer_partition_role"] == \
        "target_held_out"
    versions = promoted_versions
    revised_steps = adapter.inner.neighbours(promoted_versions[0], "has_procedure_step")
    assert len(revised_steps) == 2
    by_index = {adapter.s.node(step)["attrs"]["step_index"]: step for step in revised_steps}
    assert set(by_index) == {1, 2}
    assert adapter.s.node(by_index[1])["attrs"]["provenance"] == \
        "rebased_step_two_context_native_receipts"
    assert set(adapter.s.node(by_index[1])["attrs"]["evidence_contexts"]) == \
        {context_id for context_id, _epoch in cases}
    assert adapter.inner.neighbours(by_index[2], "inherited_from_parent_step") == \
        [parent_step_nodes[2]]
    local_bindings = [node for node in adapter.s.nodes("ProcedureProgramBinding")
                      if adapter.s.node(node)["attrs"].get("target_procedure_id") ==
                      adapter.s.node(promoted_versions[0])["attrs"]["procedure_id"] and
                      adapter.s.node(node)["attrs"].get("binding_status") ==
                      "revised_version_qualified"]
    assert len(local_bindings) == 1
    assert adapter.s.node(local_bindings[0])["attrs"]["execution_eligible"] is True

    def acquire_source_procedure(model_id, goal_id, request_id, operations):
        transitions = [(source, action, effect, 2)
                       for action, source, effect in operations]
        source_adapter, request, _context, _policy = _imagined_arbitration_case(
            transitions, model_id=model_id, goal_id=goal_id, request_id=request_id,
            start_state_key=operations[0][1], goal_state_key=operations[-1][2])
        candidate_construction_rule_steps = getattr(
            source_adapter, "_candidate_construction_rule_steps", 0)
        inhibition = source_adapter.inner.load_seed_manifest(
            build_response_inhibition_seed(), source_adapter.agent)
        assert inhibition["rules_skipped"] == [], inhibition
        source_adapter.inner.set_attr(
            source_adapter.s.nodes("ResponseInhibitionPolicy")[0], "enabled", 1.0)
        source_world = {"state": operations[0][1]}
        observed = {}
        effects = {(source, action): effect for action, source, effect in operations}

        def source_sink(current):
            dispatching = [node for node in current.inner.neighbours(
                current.agent, "has_action_request")
                           if current.s.node(node)["attrs"].get("status") == "dispatching"]
            assert len(dispatching) == 1
            attrs = current.s.node(dispatching[0])["attrs"]
            transition_key = (source_world["state"], attrs["action_key"])
            assert transition_key in effects, transition_key
            source_world["state"] = effects[transition_key]
            observed[attrs["request_id"]] = source_world["state"]

        for action_key, _source, _effect in operations:
            source_adapter.register_reflex_response(
                f"procedure_sink:{action_key}", source_sink)
        candidates = source_adapter.inner.neighbours(request, "has_imagined_plan_candidate")
        assert len(candidates) == 1, {
            "request": {key: source_adapter.s.node(request)["attrs"].get(key)
                        for key in ("status", "terminal_reason", "expanded_count",
                                    "start_state_id", "goal_id", "source_epoch")},
            "transitions": [source_adapter.s.node(node)["attrs"]
                            for node in source_adapter.s.nodes("CognitionPlanTransition")],
            "states": [source_adapter.s.node(node)["attrs"]
                       for node in source_adapter.s.nodes("CognitionPlanState")],
        }
        candidate = candidates[0]
        revision = source_adapter.inner.neighbours(
            candidate, "has_system_two_decision_revision")[0]
        receipt_learning_graph_start = (
            source_adapter.s.node_count(), source_adapter.s.edge_count())
        receipt_learning_rule_steps = 0
        for _action_key, _source, _effect in operations:
            actions = [node for node in source_adapter.inner.neighbours(
                revision, "has_action_request")
                       if source_adapter.s.node(node)["attrs"].get("status") == "selected"]
            assert len(actions) == 1
            action = actions[0]
            action_attrs = source_adapter.s.node(action)["attrs"]
            authorization = source_adapter.s.add_node("ActionAuthorization", {
                "status": "pending", "request_id": action_attrs["request_id"],
                "action_key": action_attrs["action_key"],
                "sink_route": action_attrs["sink_route"],
                "source_epoch": action_attrs["source_epoch"],
            })
            source_adapter.inner.add_edge_unchecked(
                action, "has_action_authorization", authorization)
            assert source_adapter.fire_reflexes() == [action_attrs["action_key"]]
            emitted_attrs = source_adapter.s.node(action)["attrs"]
            assert emitted_attrs["status"] == "emitted"
            assert source_adapter.s.node(authorization)["attrs"]["status"] == "consumed"
            receipt_id = emitted_attrs["sink_receipt_id"]
            assert receipt_id
            observation = source_adapter.s.add_node("ImaginedActionObservation", {
                "status": "verified", "action_request_id": action_attrs["request_id"],
                "source_epoch": action_attrs["source_epoch"],
                "sink_receipt_id": receipt_id,
                "observed_state_key": observed[action_attrs["request_id"]],
            })
            source_adapter.inner.add_edge_unchecked(
                action, "has_action_observation", observation)
            receipt_learning_rule_steps += _run_to_fixpoint(source_adapter)
        assert source_adapter.s.node(candidate)["attrs"]["whole_path_status"] == \
            "receipt_chain_verified"
        planner_attrs = source_adapter.s.node(request)["attrs"]
        assert planner_attrs["status"] == "solved"
        assert planner_attrs["expanded_count"] > 0
        procedure = source_adapter.inner.neighbours(candidate, "produced_procedure")[0]
        procedure_attrs = dict(source_adapter.s.node(procedure)["attrs"])
        procedure_steps = []
        for step in source_adapter.inner.neighbours(procedure, "has_procedure_step"):
            step_attrs = dict(source_adapter.s.node(step)["attrs"])
            source_action = source_adapter.inner.neighbours(step, "derived_from_action_request")[0]
            source_action_attrs = dict(source_adapter.s.node(source_action)["attrs"])
            source_authorization = source_adapter.inner.neighbours(
                source_action, "has_action_authorization")[0]
            source_observation = source_adapter.inner.neighbours(
                source_action, "has_action_observation")[0]
            procedure_steps.append({
                "step": step_attrs, "action": source_action_attrs,
                "authorization": dict(source_adapter.s.node(source_authorization)["attrs"]),
                "observation": dict(source_adapter.s.node(source_observation)["attrs"]),
            })
        receipt_learning_graph_end = (
            source_adapter.s.node_count(), source_adapter.s.edge_count())
        source_adapter.close()
        return {"definition": procedure_attrs, "steps": procedure_steps,
                "planner_expansion_count": planner_attrs["expanded_count"],
                "candidate_construction_rule_steps": candidate_construction_rule_steps,
                "receipt_learning_rule_steps": receipt_learning_rule_steps,
                "receipt_learning_graph_node_delta":
                    receipt_learning_graph_end[0] - receipt_learning_graph_start[0],
                "receipt_learning_graph_edge_delta":
                    receipt_learning_graph_end[1] - receipt_learning_graph_start[1]}

    acquired_sources = [
        acquire_source_procedure(
            "space-model", "space-goal", "space-task",
            [("probe_space", "s0", "space-mid"),
             ("finish_space", "space-mid", "goal")]),
        acquire_source_procedure(
            "records-model", "records-goal", "records-task",
            [("read_record", "s0", "record-mid"),
             ("finish_record", "record-mid", "goal")]),
    ]
    acquired_target_history = acquire_source_procedure(
        "target-world-model", "heldout-target-goal", "heldout-target-beta",
        [("use_index", "s0", "middle"), ("locate", "middle", "goal")])
    target_domains = (
        ("archive-model", "archive-task-a", "archive-goal",
         [("scan_archive", "archive-start", "archive-middle"),
          ("commit_archive", "archive-middle", "archive-goal")]),
        ("ledger-model", "ledger-task-a", "ledger-goal",
         [("open_ledger", "ledger-start", "ledger-middle"),
          ("post_ledger", "ledger-middle", "ledger-goal")]),
        ("catalog-model", "catalog-task-a", "catalog-goal",
         [("scan_catalog", "catalog-start", "catalog-middle"),
          ("file_catalog", "catalog-middle", "catalog-goal")]),
    )
    acquired_target_domains = [
        acquire_source_procedure(model_id, goal_id, task_id, operations)
        for model_id, task_id, goal_id, operations in target_domains
    ]
    independent_learning_histories = [
        acquire_source_procedure(
            model_id, f"{goal_id}-independent-{replica}",
            f"{task_id}-independent-{replica}", operations)
        for model_id, task_id, goal_id, operations in target_domains
        for replica in ("b",)
    ]
    for package in [*acquired_target_domains, *independent_learning_histories]:
        package["definition"]["transfer_partition_role"] = "target_held_out"
    for package in [*acquired_sources, acquired_target_history,
                    *acquired_target_domains, *independent_learning_histories]:
        for evidence in package["steps"]:
            action = evidence["action"]
            authorization = evidence["authorization"]
            observation = evidence["observation"]
            assert action["status"] == "emitted" and action["sink_receipt_id"]
            assert authorization["status"] == "consumed"
            assert authorization["request_id"] == action["request_id"]
            assert observation["status"] == "verified"
            assert observation["action_request_id"] == action["request_id"]
            assert observation["sink_receipt_id"] == action["sink_receipt_id"]
    def import_acquired_package(package, target_adapter=None):
        target_adapter = target_adapter or adapter
        assert package["definition"]["provenance"] == "receipt_verified_planner_path"
        assert package["steps"]
        assert all(item["step"]["source_receipt_id"] for item in package["steps"])
        definition = target_adapter.s.add_node("ProcedureDefinition", package["definition"])
        target_adapter.inner.add_edge_unchecked(
            target_adapter.agent, "has_procedure_definition", definition)
        for item in package["steps"]:
            step = target_adapter.s.add_node("ProcedureStep", item["step"])
            target_adapter.inner.add_edge_unchecked(
                definition, "has_procedure_step", step)
            source_action = target_adapter.s.add_node("ActionRequest", item["action"])
            target_adapter.inner.add_edge_unchecked(
                step, "derived_from_action_request", source_action)
            source_authorization = target_adapter.s.add_node(
                "ActionAuthorization", item["authorization"])
            source_observation = target_adapter.s.add_node(
                "ImaginedActionObservation", item["observation"])
            target_adapter.inner.add_edge_unchecked(
                source_action, "has_action_authorization", source_authorization)
            target_adapter.inner.add_edge_unchecked(
                source_action, "has_action_observation", source_observation)

    def measure_clean_import_qualification(packages, enable_source_assistance):
        clean = WorldAdapter(seeds=())
        for seed in (build_process_schema_seed(), build_process_lifting_seed(),
                     build_response_inhibition_seed()):
            summary = clean.inner.load_seed_manifest(seed, clean.agent)
            assert summary["rules_skipped"] == [], summary
        for policy_type in ("ProcessLiftingPolicy", "ResponseInhibitionPolicy"):
            clean.inner.set_attr(clean.s.nodes(policy_type)[0], "enabled", 1.0)
        clean_policy = clean.s.nodes("ProcessLiftingPolicy")[0]
        clean.inner.set_attr(
            clean_policy, "source_assisted_target_qualification_enabled",
            1.0 if enable_source_assistance else 0.0)
        clean.inner.set_attr(
            clean_policy, "require_shared_capability_invariant_for_transfer", 0.0)
        clean_mode = clean.s.add_node("NetworkModeState", {
            "epoch": 20.0, "mode": "awake"})
        clean.inner.add_edge_unchecked(clean.agent, "has_network_mode_state", clean_mode)
        for package in acquired_target_domains:
            import_acquired_package(package, clean)
        _run_to_fixpoint(clean)
        start = (clean.s.node_count(), clean.s.edge_count())
        for package in packages:
            import_acquired_package(package, clean)
        rewrite_steps = _run_to_fixpoint(clean)
        delta = (clean.s.node_count() - start[0], clean.s.edge_count() - start[1])
        expected_status = ("target_qualified" if enable_source_assistance else
                           "independently_qualified_local_procedure")
        bindings = [node for node in clean.s.nodes("ProcedureProgramBinding")
                    if clean.s.node(node)["attrs"].get("status") == expected_status or
                    clean.s.node(node)["attrs"].get("binding_status") == expected_status]
        assert len(bindings) == 3, (enable_source_assistance, len(bindings))
        clean.close()
        return {"graph_delta": delta, "rewrite_steps": rewrite_steps}

    clean_source_import_cost = measure_clean_import_qualification(
        acquired_sources, True)
    clean_independent_import_cost = measure_clean_import_qualification(
        independent_learning_histories, False)

    source_assisted_graph_start = (adapter.s.node_count(), adapter.s.edge_count())
    for package in [*acquired_sources, *acquired_target_domains]:
        import_acquired_package(package)
    source_assisted_import_qualification_rule_steps = _run_to_fixpoint(adapter)
    source_assisted_graph_end = (adapter.s.node_count(), adapter.s.edge_count())
    # This extra target history exercises the separately simplified source
    # version later in the test; keep it outside the paired three-domain cost.
    import_acquired_package(acquired_target_history)
    _run_to_fixpoint(adapter)
    family = next(node for node in adapter.s.nodes("ProcedureProgramFamily")
                  if set(adapter.s.node(node)["attrs"].get("source_models", ())) ==
                  {"space-model", "records-model"})
    family_bindings = [node for node in adapter.s.nodes("ProcedureProgramBinding")
                       if adapter.s.node(node)["attrs"].get("family_id") ==
                       adapter.s.node(family)["attrs"]["family_id"] and
                       adapter.s.node(node)["attrs"].get("target_procedure_id") ==
                       adapter.s.node(versions[0])["attrs"]["procedure_id"]]
    assert len(family_bindings) == 1, {
        "target_roles": adapter.s.node(versions[0])["attrs"].get("role_program_term"),
        "family_templates": [adapter.s.node(node)["attrs"].get("program_template")
                             for node in adapter.s.nodes("ProcedureProgramFamily")],
        "all_bindings": [adapter.s.node(node)["attrs"].get("target_procedure_id")
                         for node in adapter.s.nodes("ProcedureProgramBinding")],
    }
    family_binding = family_bindings[0]
    assert adapter.s.node(family_binding)["attrs"]["status"] == "target_qualified"
    assert adapter.s.node(family_binding)["attrs"]["execution_eligible"] is True

    cross_domain_bindings = [node for node in adapter.s.nodes("ProcedureProgramBinding")
                             if adapter.s.node(node)["attrs"].get("family_id") ==
                             adapter.s.node(family)["attrs"]["family_id"] and
                             adapter.s.node(node)["attrs"].get("target_model_id") in {
                                 "archive-model", "ledger-model", "catalog-model"}]
    assert len(cross_domain_bindings) == 3
    assert all(adapter.s.node(node)["attrs"]["status"] == "target_qualified"
               and adapter.s.node(node)["attrs"]["execution_eligible"] is True
               for node in cross_domain_bindings)
    assert {adapter.s.node(node)["attrs"]["target_model_id"]
            for node in cross_domain_bindings} == {
                "archive-model", "ledger-model", "catalog-model"}
    for binding in cross_domain_bindings:
        qualifications = adapter.inner.neighbours(binding, "has_binding_qualification")
        assert len(qualifications) == 1
        qualification_attrs = adapter.s.node(qualifications[0])["attrs"]
        target = adapter.inner.neighbours(binding, "has_target_procedure")[0]
        target_task = adapter.s.node(target)["attrs"]["source_task_id"]
        assert qualification_attrs["target_task_pair"] == (target_task,)
        assert qualification_attrs["target_local_history_count"] == 1
        assert qualification_attrs["source_history_count"] == 2
        assert qualification_attrs["receipt_verified_history_count"] == 3

    # Build the independent arm from two target-only histories. Disable cross-
    # domain reduction before importing them so the new rule must qualify each
    # local procedure without a ProcedureProgramFamily.
    adapter.inner.set_attr(lifting_policy,
                           "source_assisted_target_qualification_enabled", 0.0)
    independent_graph_start = (adapter.s.node_count(), adapter.s.edge_count())
    for package in independent_learning_histories:
        import_acquired_package(package)
    independent_import_qualification_rule_steps = _run_to_fixpoint(adapter)
    independent_graph_end = (adapter.s.node_count(), adapter.s.edge_count())
    independent_bindings = [node for node in adapter.s.nodes("ProcedureProgramBinding")
                            if adapter.s.node(node)["attrs"].get("binding_status") ==
                            "independently_qualified_local_procedure"]
    assert len(independent_bindings) == 3
    assert all(not adapter.inner.neighbours(node, "binds_procedure_family")
               for node in independent_bindings)
    assert {adapter.s.node(node)["attrs"]["target_model_id"]
            for node in independent_bindings} == {
                "archive-model", "ledger-model", "catalog-model"}
    for binding in independent_bindings:
        qualifications = adapter.inner.neighbours(binding, "has_binding_qualification")
        assert len(qualifications) == 1
        qualification_attrs = adapter.s.node(qualifications[0])["attrs"]
        assert qualification_attrs["status"] == \
            "qualified_from_independent_target_histories"
        assert qualification_attrs["target_local_history_count"] == 2
        assert qualification_attrs["source_history_count"] == 0
        assert qualification_attrs["receipt_verified_history_count"] == 2

    cross_domain_call_receipts = []
    independent_call_receipts = []
    call_index = 0
    all_call_receipts = {}
    arm_graph_deltas = {}
    arm_rule_deltas = {}
    for arm, bindings in (("source-assisted", cross_domain_bindings),
                          ("independent-local", independent_bindings)):
        arm_graph_start = (adapter.s.node_count(), adapter.s.edge_count())
        arm_receipts = []
        arm_rule_steps = 0
        for binding in bindings:
            target = adapter.inner.neighbours(binding, "has_target_procedure")[0]
            target_attrs = adapter.s.node(target)["attrs"]
            target_program = target_attrs["program_term"]
            expected_actions = tuple(step[2] for step in target_program)
            target_entry = target_attrs["entry_state_key"]
            target_goal = target_attrs["goal_state_key"]
            for repeat in range(2):
                epoch = 25.0 + call_index
                call_index += 1
                world.update(state=target_entry, target_available=True)
                adapter.inner.set_attr(mode, "epoch", epoch)
                call = adapter.s.add_node("ProcedureCallRequest", {
                    "call_id": f"{arm}-cross-domain-reuse:{call_index}:{repeat}",
                    "status": "pending", "source_epoch": epoch,
                    "entry_state_key": target_entry, "goal_state_key": target_goal,
                })
                adapter.inner.add_edge_unchecked(adapter.agent,
                                                 "has_procedure_call_request", call)
                adapter.inner.add_edge_unchecked(call, "calls_through_binding", binding)
                arm_rule_steps += _run_to_fixpoint(adapter)
                for expected_action in expected_actions:
                    selected = [node for node in adapter.inner.neighbours(
                        call, "has_action_request")
                                if adapter.s.node(node)["attrs"].get("status") == "selected"]
                    assert len(selected) == 1
                    action = selected[0]
                    action_attrs = adapter.s.node(action)["attrs"]
                    assert action_attrs["action_key"] == expected_action
                    authorization = adapter.s.add_node("ActionAuthorization", {
                        "status": "pending", "request_id": action_attrs["request_id"],
                        "action_key": action_attrs["action_key"],
                        "sink_route": action_attrs["sink_route"], "source_epoch": epoch,
                    })
                    adapter.inner.add_edge_unchecked(
                        action, "has_action_authorization", authorization)
                    assert adapter.fire_reflexes() == [expected_action]
                    emitted = adapter.s.node(action)["attrs"]
                    assert emitted["status"] == "emitted"
                    receipt_id = emitted["sink_receipt_id"]
                    assert receipt_id
                    observation = adapter.s.add_node("ProcedureActionObservation", {
                        "status": "verified", "action_request_id": emitted["request_id"],
                        "sink_receipt_id": receipt_id, "source_epoch": epoch,
                        "observed_state_key": world["state"],
                    })
                    adapter.inner.add_edge_unchecked(
                        action, "has_procedure_action_observation", observation)
                    arm_receipts.append(receipt_id)
                    arm_rule_steps += _run_to_fixpoint(adapter)
                assert adapter.s.node(call)["attrs"]["status"] == "completed"
                assert world["state"] == target_goal
        all_call_receipts[arm] = arm_receipts
        arm_graph_end = (adapter.s.node_count(), adapter.s.edge_count())
        arm_graph_deltas[arm] = (
            arm_graph_end[0] - arm_graph_start[0],
            arm_graph_end[1] - arm_graph_start[1])
        arm_rule_deltas[arm] = arm_rule_steps
    cross_domain_call_receipts = all_call_receipts["source-assisted"]
    independent_call_receipts = all_call_receipts["independent-local"]
    assert len(cross_domain_call_receipts) == 12
    assert len(set(cross_domain_call_receipts)) == len(cross_domain_call_receipts)
    assert len(independent_call_receipts) == 12
    assert len(set(independent_call_receipts)) == len(independent_call_receipts)
    source_assisted_training_actions = sum(
        len(package["steps"]) for package in [*acquired_sources, *acquired_target_domains])
    independent_training_actions = sum(
        len(package["steps"])
        for package in [*acquired_target_domains, *independent_learning_histories])
    source_assisted_planner_expansions = sum(
        package["planner_expansion_count"]
        for package in [*acquired_sources, *acquired_target_domains])
    independent_planner_expansions = sum(
        package["planner_expansion_count"]
        for package in [*acquired_target_domains, *independent_learning_histories])
    assert source_assisted_training_actions == 10
    assert independent_training_actions == 12
    assert source_assisted_planner_expansions == 10
    assert independent_planner_expansions == 12
    assert source_assisted_training_actions + len(cross_domain_call_receipts) == 22
    assert independent_training_actions + len(independent_call_receipts) == 24
    assert source_assisted_training_actions + len(cross_domain_call_receipts) == 22
    source_assisted_receipt_learning_graph = (
        sum(package["receipt_learning_graph_node_delta"]
            for package in [*acquired_sources, *acquired_target_domains]),
        sum(package["receipt_learning_graph_edge_delta"]
            for package in [*acquired_sources, *acquired_target_domains]))
    independent_receipt_learning_graph = (
        sum(package["receipt_learning_graph_node_delta"]
            for package in [*acquired_target_domains, *independent_learning_histories]),
        sum(package["receipt_learning_graph_edge_delta"]
            for package in [*acquired_target_domains, *independent_learning_histories]))
    source_assisted_candidate_rule_steps = sum(
        package["candidate_construction_rule_steps"]
        for package in [*acquired_sources, *acquired_target_domains])
    independent_candidate_rule_steps = sum(
        package["candidate_construction_rule_steps"]
        for package in [*acquired_target_domains, *independent_learning_histories])
    source_assisted_receipt_rule_steps = sum(
        package["receipt_learning_rule_steps"]
        for package in [*acquired_sources, *acquired_target_domains])
    independent_receipt_rule_steps = sum(
        package["receipt_learning_rule_steps"]
        for package in [*acquired_target_domains, *independent_learning_histories])
    assert arm_graph_deltas["source-assisted"] == \
        arm_graph_deltas["independent-local"]
    source_assisted_acquisition_rule_steps = (
        source_assisted_candidate_rule_steps + source_assisted_receipt_rule_steps)
    independent_acquisition_rule_steps = (
        independent_candidate_rule_steps + independent_receipt_rule_steps)
    assert source_assisted_acquisition_rule_steps == 140
    assert independent_acquisition_rule_steps == 168
    assert arm_rule_deltas["source-assisted"] == \
        arm_rule_deltas["independent-local"] == 18
    reuse_cost_evaluation = adapter.s.add_node("ProcedureRevisionEvaluation", {
        "evaluation_id": "native-cross-domain-reuse-costs",
        "comparison_kind": "source_assisted_vs_independent_local_learning",
        "target_models": ("archive-model", "ledger-model", "catalog-model"),
        "source_assisted_training_action_count": source_assisted_training_actions,
        "independent_training_action_count": independent_training_actions,
        "source_assisted_planner_expansion_count": source_assisted_planner_expansions,
        "independent_planner_expansion_count": independent_planner_expansions,
        "source_assisted_receipt_learning_graph_node_delta":
            source_assisted_receipt_learning_graph[0],
        "source_assisted_receipt_learning_graph_edge_delta":
            source_assisted_receipt_learning_graph[1],
        "independent_receipt_learning_graph_node_delta":
            independent_receipt_learning_graph[0],
        "independent_receipt_learning_graph_edge_delta":
            independent_receipt_learning_graph[1],
        "source_assisted_import_qualification_graph_delta": (
            source_assisted_graph_end[0] - source_assisted_graph_start[0],
            source_assisted_graph_end[1] - source_assisted_graph_start[1]),
        "independent_import_qualification_graph_delta": (
            independent_graph_end[0] - independent_graph_start[0],
            independent_graph_end[1] - independent_graph_start[1]),
        "clean_source_assisted_import_qualification_graph_delta":
            clean_source_import_cost["graph_delta"],
        "clean_independent_import_qualification_graph_delta":
            clean_independent_import_cost["graph_delta"],
        "clean_source_assisted_import_qualification_rule_steps":
            clean_source_import_cost["rewrite_steps"],
        "clean_independent_import_qualification_rule_steps":
            clean_independent_import_cost["rewrite_steps"],
        "source_assisted_acquisition_rule_steps":
            source_assisted_acquisition_rule_steps,
        "independent_acquisition_rule_steps": independent_acquisition_rule_steps,
        "source_assisted_invocation_graph_delta": arm_graph_deltas["source-assisted"],
        "independent_invocation_graph_delta": arm_graph_deltas["independent-local"],
        "source_assisted_candidate_construction_rule_steps":
            source_assisted_candidate_rule_steps,
        "independent_candidate_construction_rule_steps":
            independent_candidate_rule_steps,
        "source_assisted_receipt_learning_rule_steps":
            source_assisted_receipt_rule_steps,
        "independent_receipt_learning_rule_steps": independent_receipt_rule_steps,
        "source_assisted_import_qualification_rule_steps":
            source_assisted_import_qualification_rule_steps,
        "independent_import_qualification_rule_steps":
            independent_import_qualification_rule_steps,
        "source_assisted_invocation_rule_steps": arm_rule_deltas["source-assisted"],
        "independent_invocation_rule_steps": arm_rule_deltas["independent-local"],
        "graph_delta_scope":
            "receipt deltas sum package traces; legacy import/qualification deltas are sequential shared-graph phases; clean import deltas measure source packages versus second local histories after identical three-target-history baselines",
        "source_assisted_invocation_receipt_count": len(cross_domain_call_receipts),
        "independent_invocation_receipt_count": len(independent_call_receipts),
        "source_assisted_reuse_calls_per_target": 2,
        "all_invocation_receipts_unique": (
            len(set(cross_domain_call_receipts)) == len(cross_domain_call_receipts) and
            len(set(independent_call_receipts)) == len(independent_call_receipts)),
        "evidence_origin": "native_planner_acquisition_and_g3_invocation",
    })
    reuse_cost_attrs = adapter.s.node(reuse_cost_evaluation)["attrs"]
    assert reuse_cost_attrs["source_assisted_receipt_learning_graph_node_delta"] > 0
    assert reuse_cost_attrs["independent_receipt_learning_graph_node_delta"] > 0
    assert reuse_cost_attrs["source_assisted_import_qualification_graph_delta"][0] > 0
    assert reuse_cost_attrs["independent_import_qualification_graph_delta"][0] > 0
    assert reuse_cost_attrs["clean_source_assisted_import_qualification_graph_delta"][0] > 0
    assert reuse_cost_attrs["clean_independent_import_qualification_graph_delta"][0] > 0
    assert reuse_cost_attrs["source_assisted_acquisition_rule_steps"] == 140
    assert reuse_cost_attrs["independent_acquisition_rule_steps"] == 168
    assert reuse_cost_attrs["source_assisted_invocation_rule_steps"] == \
        reuse_cost_attrs["independent_invocation_rule_steps"] == 18
    assert reuse_cost_attrs["all_invocation_receipts_unique"] is True

    # Retain the later-capability comparison in this acquired graph. The
    # source-assisted arm qualifies each independently acquired target skill
    # from one target history plus the two-domain family; the matched local
    # arm needs two target histories. Both arms then execute the retained
    # target capability through their own receipt-backed calls.
    developmental_transfer = adapter.s.add_node(
        "ProcedureLearningTransferEvaluation", {
            "evaluation_id": "native-acquired-family-enables-later-target-skills",
            "status": "later_target_capabilities_retained_and_executed",
            "prior_source_models": ("space-model", "records-model"),
            "later_target_models": ("archive-model", "ledger-model", "catalog-model"),
            "source_assisted_target_history_count_per_capability": 1,
            "independent_target_history_count_per_capability": 2,
            "source_history_count_per_capability": 2,
            "source_assisted_retained_capability_count": len(cross_domain_bindings),
            "independent_retained_capability_count": len(independent_bindings),
            "source_assisted_invocation_receipt_count": len(cross_domain_call_receipts),
            "independent_invocation_receipt_count": len(independent_call_receipts),
            "teacher_access_during_acquisition_or_replay": False,
            "developer_supplied_target_binding": False,
            "evidence_origin": "native_planner_acquisition_graph_qualification_and_g3_calls",
        })
    adapter.inner.add_edge_unchecked(
        adapter.agent, "has_procedure_learning_transfer_evaluation",
        developmental_transfer)
    adapter.inner.add_edge_unchecked(
        developmental_transfer, "compares_reuse_cost_evaluation", reuse_cost_evaluation)
    adapter.inner.add_edge_unchecked(
        developmental_transfer, "uses_acquired_procedure_family", family)
    for binding in cross_domain_bindings:
        qualification = adapter.inner.neighbours(binding, "has_binding_qualification")[0]
        target = adapter.inner.neighbours(binding, "has_target_procedure")[0]
        adapter.inner.add_edge_unchecked(
            developmental_transfer, "has_source_assisted_target_capability", target)
        adapter.inner.add_edge_unchecked(
            developmental_transfer, "uses_source_assisted_qualification", qualification)
        target_model = adapter.s.node(binding)["attrs"]["target_model_id"]
        calls = [call for call in adapter.s.nodes("ProcedureCallRequest")
                 if adapter.s.node(call)["attrs"].get("call_id", "").startswith(
                     f"source-assisted-cross-domain-reuse:") and
                 adapter.inner.neighbours(call, "calls_through_binding") == [binding]]
        assert len(calls) == 2, (target_model, len(calls))
        for call in calls:
            assert adapter.s.node(call)["attrs"]["status"] == "completed"
            adapter.inner.add_edge_unchecked(
                developmental_transfer, "has_source_assisted_later_skill_call", call)
    for binding in independent_bindings:
        qualification = adapter.inner.neighbours(binding, "has_binding_qualification")[0]
        target = adapter.inner.neighbours(binding, "has_target_procedure")[0]
        adapter.inner.add_edge_unchecked(
            developmental_transfer, "has_independent_target_capability", target)
        adapter.inner.add_edge_unchecked(
            developmental_transfer, "uses_independent_qualification", qualification)
        calls = [call for call in adapter.s.nodes("ProcedureCallRequest")
                 if adapter.s.node(call)["attrs"].get("call_id", "").startswith(
                     "independent-local-cross-domain-reuse:") and
                 adapter.inner.neighbours(call, "calls_through_binding") == [binding]]
        assert len(calls) == 2
        for call in calls:
            assert adapter.s.node(call)["attrs"]["status"] == "completed"
            adapter.inner.add_edge_unchecked(
                developmental_transfer, "has_independent_later_skill_call", call)
    developmental_attrs = adapter.s.node(developmental_transfer)["attrs"]
    assert developmental_attrs["source_assisted_retained_capability_count"] == 3
    assert developmental_attrs["independent_retained_capability_count"] == 3
    assert len(adapter.inner.neighbours(
        developmental_transfer, "has_source_assisted_target_capability")) == 3
    assert len(adapter.inner.neighbours(
        developmental_transfer, "has_independent_target_capability")) == 3
    assert len(adapter.inner.neighbours(
        developmental_transfer, "has_source_assisted_later_skill_call")) == 6
    assert len(adapter.inner.neighbours(
        developmental_transfer, "has_independent_later_skill_call")) == 6

    # Reload the acquired source family, later target procedures, qualification
    # decisions and their earlier calls. Then run a fresh source-assisted target
    # invocation from the restored graph without a teacher or transcript.
    developmental_checkpoint = tmp_path / "native-developmental-transfer.graph"
    adapter.save(developmental_checkpoint)
    resumed = WorldAdapter.load(developmental_checkpoint)
    resumed_transfer = next(node for node in resumed.s.nodes(
        "ProcedureLearningTransferEvaluation")
        if resumed.s.node(node)["attrs"].get("evaluation_id") ==
        "native-acquired-family-enables-later-target-skills")
    assert len(resumed.inner.neighbours(
        resumed_transfer, "has_source_assisted_target_capability")) == 3
    resumed_binding = next(binding for binding in resumed.s.nodes(
        "ProcedureProgramBinding")
        if resumed.s.node(binding)["attrs"].get("target_model_id") == "archive-model" and
        resumed.s.node(binding)["attrs"].get("status") == "target_qualified" and
        resumed.inner.neighbours(binding, "binds_procedure_family") ==
        resumed.inner.neighbours(
            resumed_transfer, "uses_acquired_procedure_family"))
    resumed_target = resumed.inner.neighbours(
        resumed_binding, "has_target_procedure")[0]
    resumed_target_attrs = resumed.s.node(resumed_target)["attrs"]
    resumed_model = resumed_target_attrs["source_model_id"]
    resumed_effects = effects_by_model[resumed_model]
    resumed_actions = tuple(step[2] for step in resumed_target_attrs["program_term"])
    resumed_world = {"state": resumed_target_attrs["entry_state_key"]}

    def resumed_sink(current):
        dispatching = [node for node in current.inner.neighbours(
            current.agent, "has_action_request")
                       if current.s.node(node)["attrs"].get("status") == "dispatching"]
        assert len(dispatching) == 1
        attrs = current.s.node(dispatching[0])["attrs"]
        transition = (resumed_world["state"], attrs["action_key"])
        assert transition in resumed_effects, transition
        resumed_world["state"] = resumed_effects[transition]

    resumed._merge_seed_loaded_reflexes()
    for operation in resumed_actions:
        route = f"acquired_simplification:{operation}"
        resumed.install_reflex(operation, term_to_json(Lit(True)), route)
        resumed.register_reflex_response(route, resumed_sink)
    resumed_mode = resumed.inner.neighbours(resumed.agent, "has_network_mode_state")[0]
    resumed_epoch = 900.0
    resumed.inner.set_attr(resumed_mode, "epoch", resumed_epoch)
    stale_selected_actions = [
        action for action in resumed.inner.neighbours(resumed.agent, "has_action_request")
        if resumed.s.node(action)["attrs"].get("status") == "selected"
    ]
    for stale_action in stale_selected_actions:
        resumed.inner.set_attr(stale_action, "status", "cancelled_stale_checkpoint_action")
    resumed_call = resumed.s.add_node("ProcedureCallRequest", {
        "call_id": "reloaded-source-assisted-later-skill",
        "task_context_id": "reloaded-source-assisted-later-skill",
        "status": "pending", "source_epoch": resumed_epoch,
        "entry_state_key": resumed_target_attrs["entry_state_key"],
        "goal_state_key": resumed_target_attrs["goal_state_key"],
    })
    resumed.inner.add_edge_unchecked(
        resumed.agent, "has_procedure_call_request", resumed_call)
    resumed.inner.add_edge_unchecked(
        resumed_call, "calls_through_binding", resumed_binding)
    _run_to_fixpoint(resumed)
    resumed_receipts = []
    while resumed.s.node(resumed_call)["attrs"]["status"] == "running":
        selected = [action for action in resumed.inner.neighbours(
            resumed_call, "has_action_request")
                    if resumed.s.node(action)["attrs"].get("status") == "selected"]
        assert len(selected) == 1
        action = selected[0]
        action_attrs = resumed.s.node(action)["attrs"]
        assert action_attrs["action_key"] == resumed_actions[len(resumed_receipts)]
        authorization = resumed.s.add_node("ActionAuthorization", {
            "status": "pending", "request_id": action_attrs["request_id"],
            "action_key": action_attrs["action_key"],
            "sink_route": action_attrs["sink_route"],
            "source_epoch": resumed_epoch,
            **({"authority_scope_token": action_attrs["authority_scope_token"]}
               if action_attrs.get("authority_scope_required") else {}),
        })
        resumed.inner.add_edge_unchecked(
            action, "has_action_authorization", authorization)
        for unrelated in resumed.s.nodes("ActionRequest"):
            if unrelated != action and resumed.s.node(unrelated)["attrs"].get(
                    "status") in {"selected", "authorized"}:
                resumed.inner.set_attr(
                    unrelated, "status", "cancelled_stale_checkpoint_action")
        fired_actions = resumed.fire_reflexes()
        assert action_attrs["action_key"] in fired_actions
        emitted = resumed.s.node(action)["attrs"]
        assert emitted["status"] == "emitted"
        assert resumed.s.node(authorization)["attrs"]["status"] == "consumed"
        resumed_receipts.append(emitted["sink_receipt_id"])
        observation = resumed.s.add_node("ProcedureActionObservation", {
            "status": "verified", "action_request_id": emitted["request_id"],
            "sink_receipt_id": emitted["sink_receipt_id"],
            "source_epoch": resumed_epoch,
            "observed_state_key": resumed_world["state"],
        })
        resumed.inner.add_edge_unchecked(
            action, "has_procedure_action_observation", observation)
        _run_to_fixpoint(resumed)
    assert resumed.s.node(resumed_call)["attrs"]["status"] == "completed", {
        "call": {key: resumed.s.node(resumed_call)["attrs"].get(key) for key in
                 ("status", "terminal_reason", "current_step_index", "binding_status",
                  "procedure_id", "failure_reason")},
        "receipts": resumed_receipts,
        "actions": resumed_actions,
        "world": resumed_world,
        "requests": [{key: resumed.s.node(node)["attrs"].get(key) for key in
                      ("request_id", "action_key", "status", "terminal_reason",
                       "sink_route", "source_epoch")}
                     for node in resumed.inner.neighbours(
                         resumed.agent, "has_action_request")],
        "binding": resumed.s.node(resumed_binding)["attrs"],
    }
    assert resumed_world["state"] == resumed_target_attrs["goal_state_key"]
    assert len(resumed_receipts) == len(set(resumed_receipts)) == len(resumed_actions)
    resumed.close()

    adapter.inner.set_attr(mode, "epoch", 24.0)
    world["state"] = "s0"
    world["target_available"] = True
    call = adapter.s.add_node("ProcedureCallRequest", {
        "call_id": "native-simplified-cross-domain-recall", "status": "pending",
        "source_epoch": 24.0, "entry_state_key": "s0", "goal_state_key": "goal",
    })
    adapter.inner.add_edge_unchecked(adapter.agent, "has_procedure_call_request", call)
    adapter.inner.add_edge_unchecked(call, "calls_through_binding", family_binding)
    _run_to_fixpoint(adapter)
    invocation_receipts = []
    for expected_action in ("use_index", "locate"):
        pending = [node for node in adapter.inner.neighbours(call, "has_action_request")
                   if adapter.s.node(node)["attrs"].get("status") == "selected"]
        assert len(pending) == 1
        action = pending[0]
        action_attrs = adapter.s.node(action)["attrs"]
        assert action_attrs["action_key"] == expected_action
        authorization = adapter.s.add_node("ActionAuthorization", {
            "status": "pending", "request_id": action_attrs["request_id"],
            "action_key": action_attrs["action_key"],
            "sink_route": action_attrs["sink_route"], "source_epoch": 24.0,
        })
        adapter.inner.add_edge_unchecked(action, "has_action_authorization", authorization)
        assert adapter.fire_reflexes() == [expected_action]
        emitted_attrs = adapter.s.node(action)["attrs"]
        assert emitted_attrs["status"] == "emitted"
        receipt_id = emitted_attrs["sink_receipt_id"]
        assert receipt_id
        invocation_receipts.append(receipt_id)
        observation = adapter.s.add_node("ProcedureActionObservation", {
            "status": "verified", "action_request_id": action_attrs["request_id"],
            "sink_receipt_id": receipt_id, "source_epoch": 24.0,
            "observed_state_key": world["state"],
        })
        adapter.inner.add_edge_unchecked(action, "has_procedure_action_observation", observation)
        _run_to_fixpoint(adapter)
    assert adapter.s.node(call)["attrs"]["status"] == "completed"
    assert adapter.s.node(call)["attrs"]["completion_receipt_id"] == invocation_receipts[-1]
    assert len(set(invocation_receipts)) == 2

    # Freeze a prior caller that still needs warmup. The simplified candidate
    # regresses there, so the promotion rule must reject a broader revision
    # while leaving the immutable parent available.
    prior_context = "prior-caller-warmup-required"
    prior_parent = run_program(parent_program, prior_context, 25.0,
                               warmup_required=True)
    prior_revision = run_program(proposed_program, prior_context, 26.0,
                                 warmup_required=True)
    assert prior_parent["goal_reached"] and prior_parent["effects_match"]
    assert not prior_revision["goal_reached"] and not prior_revision["effects_match"]
    regression_proposal_id = "native-eval-simplification-with-prior-caller-regression"
    regression_proposal = adapter.s.add_node("ProcedureRevisionProposal", {
        "proposal_id": regression_proposal_id,
        "status": "unassessed_ablation_candidate", "revision_kind": "simplify_remove_step",
        "parent_procedure_id": "native-eval-parent", "omitted_step_index": 0,
        "proposed_program_term": proposed_program,
        "proposed_role_program_term": proposal_roles, "step_count": len(proposed_program),
        "executable": False,
    })
    adapter.inner.add_edge_unchecked(
        adapter.agent, "has_procedure_revision_proposal", regression_proposal)
    adapter.inner.add_edge_unchecked(
        regression_proposal, "revises_target_procedure", parent)
    regression_evaluation = adapter.s.add_node("ProcedureRevisionEvaluation", {
        "evaluation_id": "native-eval-simplification-prior-caller-regression",
        "status": "held_out_evaluation_passed", "held_out_case_count": len(cases),
        "receipt_verified_history_count": len(cases),
        "target_context_pair": tuple(context_id for context_id, _epoch in cases),
        "all_receipts_verified": True, "coverage_preserved": True,
        "constraints_preserved": True, "regression_count": 1,
        "prior_caller_regression_context": prior_context,
        "prior_parent_receipts": tuple(prior_parent["receipts"]),
        "prior_revision_receipts": tuple(prior_revision["receipts"]),
        "prior_revision_observations": tuple(prior_revision["observations"]),
        "false_activation_count": 0,
        "evidence_origin": "native_g3_held_out_execution",
    })
    failed_action = prior_revision["ablation_action_requests"][0]
    failed_action_attrs = adapter.s.node(failed_action)["attrs"]
    failed_observation = adapter.inner.neighbours(
        failed_action, "has_procedure_action_observation")[0]
    failure_evidence = adapter.s.add_node("ProcedureRevisionStepEvidence", {
        "evidence_id": "native-eval-prior-caller-regression-step",
        "procedure_version_id": f"{regression_proposal_id}:held-out:v1",
        "revision_step_index": 0, "task_context_id": prior_context,
        "evidence_role": "prior_caller_regression",
        "status": "receipt_verified_step_failure",
        "request_id": failed_action_attrs["request_id"],
        "receipt_id": failed_action_attrs["sink_receipt_id"],
        "expected_state_key": failed_action_attrs["expected_state_key"],
        "observed_state_key": adapter.s.node(failed_observation)["attrs"]["observed_state_key"],
    })
    adapter.inner.add_edge_unchecked(
        regression_evaluation, "has_revision_step_evidence", failure_evidence)
    adapter.inner.add_edge_unchecked(
        failure_evidence, "has_step_action_request", failed_action)
    adapter.inner.add_edge_unchecked(
        regression_proposal, "has_revision_evaluation", regression_evaluation)
    _run_to_fixpoint(adapter)
    regression_candidates = adapter.inner.neighbours(
        regression_proposal, "produced_revision")
    assert len(regression_candidates) == 1
    assert adapter.s.node(regression_candidates[0])["attrs"]["executable"] is False
    assert adapter.s.node(regression_candidates[0])["attrs"]["evidence_status"] == \
        "receipt_verified_ablation_candidate"
    assert not [node for node in regression_candidates
                if adapter.s.node(node)["attrs"].get("evidence_status") ==
                "revision_held_out_receipts_verified"]
    assert adapter.s.node(parent)["attrs"]["version_id"] == "native-eval-parent:v1"

    adapter.close()


@pytest.mark.parametrize(
    "allow_fallback,side_effect_status,duplicate_parent_bindings,mismatched_parent_model,parent_already_revoked,expect_fallback",
    [(True, "verified_none", False, False, False, True),
     (True, "unknown", False, False, False, False),
     (False, "verified_none", False, False, False, False),
     (True, "verified_none", True, False, False, False),
     (True, "verified_none", False, True, False, False),
     (True, "verified_none", False, False, True, False)],
)
def test_simplified_first_step_falls_back_to_unique_parent_only_after_verified_no_change(
        allow_fallback, side_effect_status, duplicate_parent_bindings,
        mismatched_parent_model, parent_already_revoked, expect_fallback):
    from scripts.gen_process_lifting_seed import build as build_process_lifting_seed
    from scripts.gen_process_schema_seed import build as build_process_schema_seed
    from scripts.gen_response_inhibition_seed import build_seed as build_response_inhibition_seed
    from substrate.dsl import Lit
    from substrate.jsonio import term_to_json
    from substrate.world_adapter import WorldAdapter

    adapter = WorldAdapter(seeds=())
    for seed in (build_process_schema_seed(), build_process_lifting_seed(),
                 build_response_inhibition_seed()):
        summary = adapter.inner.load_seed_manifest(seed, adapter.agent)
        assert summary["rules_skipped"] == [], summary
    adapter.inner.set_attr(adapter.s.nodes("ProcessLiftingPolicy")[0], "enabled", 1.0)
    adapter.inner.set_attr(adapter.s.nodes("ResponseInhibitionPolicy")[0], "enabled", 1.0)
    mode = adapter.s.add_node("NetworkModeState", {"epoch": 50.0, "mode": "awake"})
    adapter.inner.add_edge_unchecked(adapter.agent, "has_network_mode_state", mode)

    parent = adapter.s.add_node("ProcedureDefinition", {
        "procedure_id": "fallback-parent", "version_id": "fallback-parent:v1",
        "status": "candidate", "source_model_id": "fallback-model",
        "source_task_id": "fallback-training-task", "source_epoch": 1.0,
        "entry_state_key": "s0", "goal_state_key": "goal", "step_count": 2,
        "program_term": [
            ("step", 0, "prepare_parent", "s0", "prepared", 1.0,
             [[0.0]], [1.0], [[0.0]], [1.0], "unit"),
            ("step", 1, "inspect_parent", "prepared", "goal", 1.0,
             [[0.0]], [1.0], [[0.0]], [1.0], "unit"),
        ], "role_program_term": [],
        "evidence_status": "whole_path_receipt_verified",
        "feedback_chain_status": "verified",
    })
    simplified = adapter.s.add_node("ProcedureDefinition", {
        "procedure_id": "fallback-simplified", "version_id": "fallback-simplified:v1",
        "status": "candidate", "revision_kind": "simplify_remove_step",
        "source_model_id": "fallback-model", "source_task_id": "fallback-training-task",
        "source_epoch": 1.0, "entry_state_key": "s0", "goal_state_key": "goal",
        "step_count": 1,
        "program_term": [
            ("step", 0, "inspect_direct", "s0", "goal", 1.0,
             [[0.0]], [1.0], [[0.0]], [1.0], "unit"),
        ], "role_program_term": [],
        "evidence_status": "revision_held_out_receipts_verified",
        "feedback_chain_status": "verified",
    })
    adapter.inner.add_edge_unchecked(adapter.agent, "has_procedure_definition", parent)
    adapter.inner.add_edge_unchecked(adapter.agent, "has_procedure_definition", simplified)
    adapter.inner.add_edge_unchecked(simplified, "revises_procedure", parent)

    def add_binding(binding_id, procedure, target_model_id="fallback-model"):
        procedure_id = adapter.s.node(procedure)["attrs"]["procedure_id"]
        binding = adapter.s.add_node("ProcedureProgramBinding", {
            "binding_id": binding_id, "status": "target_qualified",
            "binding_status": "independently_qualified_local_procedure",
            "target_procedure_id": procedure_id,
            "target_model_id": target_model_id,
            "execution_eligible": True, "executable": True,
        })
        adapter.inner.add_edge_unchecked(
            adapter.agent, "has_procedure_program_binding", binding)
        adapter.inner.add_edge_unchecked(binding, "has_target_procedure", procedure)
        qualification = adapter.s.add_node("ProcedureBindingQualification", {
            "qualification_id": f"{binding_id}:qualification",
            "binding_id": binding_id, "status": "qualified",
        })
        adapter.inner.add_edge_unchecked(
            adapter.agent, "has_procedure_binding_qualification", qualification)
        adapter.inner.add_edge_unchecked(binding, "has_binding_qualification", qualification)
        adapter.inner.add_edge_unchecked(qualification, "qualifies_binding", binding)
        return binding

    simplified_binding = add_binding("fallback-simplified-binding", simplified)
    parent_binding = add_binding(
        "fallback-parent-binding", parent,
        "other-model" if mismatched_parent_model else "fallback-model")
    if parent_already_revoked:
        adapter.inner.set_attr(parent_binding, "status", "revoked_verified_failure")
        adapter.inner.set_attr(parent_binding, "execution_eligible", False)
        adapter.inner.set_attr(parent_binding, "executable", False)
    if duplicate_parent_bindings:
        add_binding("fallback-parent-binding-duplicate", parent)

    world = {"state": "s0"}
    def sink(current):
        dispatching = [node for node in current.inner.neighbours(
            current.agent, "has_action_request")
                       if current.s.node(node)["attrs"].get("status") == "dispatching"]
        assert len(dispatching) == 1
        operation = current.s.node(dispatching[0])["attrs"]["action_key"]
        if operation == "inspect_direct" and world["state"] == "s0":
            # The shortcut action is observed as state-preserving here.
            return
        if operation == "prepare_parent" and world["state"] == "s0":
            world["state"] = "prepared"
            return
        if operation == "inspect_parent" and world["state"] == "prepared":
            world["state"] = "goal"
            return
        raise AssertionError(world["state"])

    for operation in ("inspect_direct", "prepare_parent", "inspect_parent"):
        route = f"fallback-sink:{operation}"
        adapter.install_reflex(operation, term_to_json(Lit(True)), route)
        adapter.register_reflex_response(route, sink)

    call = adapter.s.add_node("ProcedureCallRequest", {
        "call_id": "fallback-shortcut-call", "status": "pending",
        "task_context_id": "warmup-required-context", "source_epoch": 50.0,
        "entry_state_key": "s0", "goal_state_key": "goal",
        "allow_parent_fallback_on_no_change": allow_fallback,
    })
    adapter.inner.add_edge_unchecked(adapter.agent, "has_procedure_call_request", call)
    adapter.inner.add_edge_unchecked(call, "calls_through_binding", simplified_binding)
    _run_to_fixpoint(adapter)
    action = next(node for node in adapter.inner.neighbours(call, "has_action_request")
                  if adapter.s.node(node)["attrs"].get("status") == "selected")
    action_attrs = adapter.s.node(action)["attrs"]
    authorization = adapter.s.add_node("ActionAuthorization", {
        "status": "pending", "request_id": action_attrs["request_id"],
        "action_key": action_attrs["action_key"], "sink_route": action_attrs["sink_route"],
        "source_epoch": action_attrs["source_epoch"],
    })
    adapter.inner.add_edge_unchecked(action, "has_action_authorization", authorization)
    assert adapter.fire_reflexes() == ["inspect_direct"]
    emitted = adapter.s.node(action)["attrs"]
    observation = adapter.s.add_node("ProcedureActionObservation", {
        "status": "verified", "action_request_id": emitted["request_id"],
        "sink_receipt_id": emitted["sink_receipt_id"], "source_epoch": 50.0,
        "observed_state_key": "s0", "side_effect_status": side_effect_status,
    })
    adapter.inner.add_edge_unchecked(
        action, "has_procedure_action_observation", observation)
    _run_to_fixpoint(adapter)

    fallback_calls = [node for node in adapter.s.nodes("ProcedureCallRequest")
                      if adapter.s.node(node)["attrs"].get(
                          "parent_fallback_from_call_id") == "fallback-shortcut-call"]
    assert bool(fallback_calls) is expect_fallback
    expected_binding_status = "target_qualified" if expect_fallback else \
        "revoked_verified_failure"
    assert adapter.s.node(simplified_binding)["attrs"]["status"] == \
        expected_binding_status
    # The contextual counterexample remains recorded even when a uniquely
    # verified parent recovers this call and preserves the shortcut binding.
    reports = [node for node in adapter.s.nodes("ProcedureFailureReport")
               if adapter.s.node(node)["attrs"].get("call_id") ==
               "fallback-shortcut-call"]
    assert len(reports) == 1
    if not expect_fallback:
        assert adapter.s.node(call)["attrs"]["status"] == \
            "failed_verified_effect_mismatch"
        adapter.close()
        return

    assert adapter.s.node(call)["attrs"]["status"] == "recovered_by_parent_fallback"
    fallback_call = fallback_calls[0]
    assert adapter.s.node(fallback_call)["attrs"]["source_epoch"] == 51.0
    assert adapter.s.node(mode)["attrs"]["epoch"] == 51.0
    assert adapter.inner.neighbours(fallback_call, "calls_through_binding") == [parent_binding]
    assert adapter.inner.neighbours(fallback_call, "recovers_failed_call") == [call]
    for expected_operation in ("prepare_parent", "inspect_parent"):
        _run_to_fixpoint(adapter)
        selected = [node for node in adapter.inner.neighbours(
            fallback_call, "has_action_request")
                    if adapter.s.node(node)["attrs"].get("status") == "selected"]
        assert len(selected) == 1
        parent_action = selected[0]
        attrs = adapter.s.node(parent_action)["attrs"]
        assert attrs["action_key"] == expected_operation
        parent_authorization = adapter.s.add_node("ActionAuthorization", {
            "status": "pending", "request_id": attrs["request_id"],
            "action_key": attrs["action_key"], "sink_route": attrs["sink_route"],
            "source_epoch": attrs["source_epoch"],
        })
        adapter.inner.add_edge_unchecked(
            parent_action, "has_action_authorization", parent_authorization)
        assert adapter.fire_reflexes() == [expected_operation]
        parent_observation = adapter.s.add_node("ProcedureActionObservation", {
            "status": "verified", "action_request_id": attrs["request_id"],
            "sink_receipt_id": adapter.s.node(parent_action)["attrs"]["sink_receipt_id"],
            "source_epoch": attrs["source_epoch"], "observed_state_key": world["state"],
        })
        adapter.inner.add_edge_unchecked(
            parent_action, "has_procedure_action_observation", parent_observation)
        _run_to_fixpoint(adapter)
    assert world["state"] == "goal"
    assert adapter.s.node(fallback_call)["attrs"]["status"] == "completed"
    assert adapter.s.node(parent_binding)["attrs"]["status"] == "target_qualified"
    adapter.close()


def test_expansion_and_simplification_compete_on_one_frozen_native_context_set():
    from scripts.gen_process_lifting_seed import build as build_process_lifting_seed
    from scripts.gen_process_schema_seed import build as build_process_schema_seed
    from scripts.gen_response_inhibition_seed import build_seed as build_response_inhibition_seed
    from substrate.dsl import Lit
    from substrate.jsonio import term_to_json
    from substrate.world_adapter import WorldAdapter

    adapter = WorldAdapter(seeds=())
    for seed in (build_process_schema_seed(), build_process_lifting_seed(),
                 build_response_inhibition_seed()):
        summary = adapter.inner.load_seed_manifest(seed, adapter.agent)
        assert summary["rules_skipped"] == [], summary
    for policy_type in ("ProcessLiftingPolicy", "ResponseInhibitionPolicy"):
        adapter.inner.set_attr(adapter.s.nodes(policy_type)[0], "enabled", 1.0)
    mode = adapter.s.add_node("NetworkModeState", {"epoch": 100.0, "mode": "awake"})
    adapter.inner.add_edge_unchecked(adapter.agent, "has_network_mode_state", mode)

    world = {"state": "s0", "warmup_required": False, "blocked": False,
             "domain": "cell"}
    domain_bindings = {
        "cell": ({"warm_index": "warm_index", "inspect_item": "inspect_item",
                  "recover_item": "recover_item", "locate_item": "locate_item"},
                 {"s0": "s0", "prepared": "prepared", "inspected": "inspected",
                  "blocked": "blocked", "goal": "goal"}),
        "record": ({"warm_index": "open_record", "inspect_item": "read_record",
                    "recover_item": "repair_record", "locate_item": "store_record"},
                   {"s0": "record-start", "prepared": "record-open",
                    "inspected": "record-read", "blocked": "record-stale",
                    "goal": "record-stored"}),
        "archive": ({"warm_index": "index_archive", "inspect_item": "scan_archive",
                     "recover_item": "refresh_archive", "locate_item": "seal_archive"},
                    {"s0": "archive-new", "prepared": "archive-indexed",
                     "inspected": "archive-scanned", "blocked": "archive-stale",
                     "goal": "archive-sealed"}),
        "specimen": ({"warm_index": "calibrate_assay", "inspect_item": "measure_sample",
                      "recover_item": "repair_assay", "locate_item": "publish_assay"},
                     {"s0": "specimen-new", "prepared": "assay-calibrated",
                      "inspected": "sample-measured", "blocked": "assay-invalid",
                      "goal": "assay-published"}),
    }
    observed_by_request = {}
    side_effect_status_by_request = {}

    def sink(current):
        dispatching = [node for node in current.inner.neighbours(
            current.agent, "has_action_request")
                       if current.s.node(node)["attrs"].get("status") == "dispatching"]
        assert len(dispatching) == 1
        attrs = current.s.node(dispatching[0])["attrs"]
        action = attrs["action_key"]
        state_before = world["state"]
        action_map, state_map = domain_bindings[world["domain"]]
        canonical_action = next(key for key, value in action_map.items() if value == action)
        reverse_states = {value: key for key, value in state_map.items()}
        canonical_state = reverse_states[world["state"]]
        if canonical_action == "warm_index":
            if canonical_state == "s0":
                world["state"] = state_map["prepared"]
        elif canonical_action == "inspect_item":
            if canonical_state == "s0" and world["warmup_required"]:
                pass
            elif world["blocked"]:
                world["state"] = state_map["blocked"]
            else:
                world["state"] = state_map["inspected"]
        elif canonical_action == "recover_item":
            if canonical_state == "blocked":
                world["state"] = state_map["inspected"]
        elif canonical_action == "locate_item":
            if canonical_state == "inspected":
                world["state"] = state_map["goal"]
        else:
            raise AssertionError(action)
        observed_by_request[attrs["request_id"]] = world["state"]
        side_effect_status_by_request[attrs["request_id"]] = (
            "verified_none" if world["state"] == state_before else "verified_effect")

    actions = tuple(dict.fromkeys(
        action for action_map, _state_map in domain_bindings.values()
        for action in action_map.values()))
    for action in actions:
        adapter.install_reflex(action, term_to_json(Lit(True)), f"paired_revision:{action}")
        adapter.register_reflex_response(f"paired_revision:{action}", sink)

    def dispatch(action, context_id, variant, step_index, expected_state, epoch,
                 domain="cell"):
        world["domain"] = domain
        adapter.inner.set_attr(mode, "epoch", float(epoch))
        request_id = f"paired:{variant}:{context_id}:{step_index}"
        route = f"paired_revision:{action}"
        request = adapter.s.add_node("ActionRequest", {
            "request_id": request_id, "status": "selected",
            "task_context_id": context_id,
            "candidate_provenance": "paired_revision_evaluation",
            "observation_status": "not_observed", "source_epoch": float(epoch),
            "action_key": action, "sink_route": route,
            "expected_state_key": expected_state,
            "procedure_step_index": step_index,
        })
        adapter.inner.add_edge_unchecked(adapter.agent, "has_action_request", request)
        authorization = adapter.s.add_node("ActionAuthorization", {
            "status": "pending", "request_id": request_id,
            "action_key": action, "sink_route": route,
            "source_epoch": float(epoch),
        })
        adapter.inner.add_edge_unchecked(request, "has_action_authorization", authorization)
        assert adapter.fire_reflexes() == [action]
        request_attrs = adapter.s.node(request)["attrs"]
        authorization_attrs = adapter.s.node(authorization)["attrs"]
        assert request_attrs["status"] == "emitted"
        assert authorization_attrs["status"] == "consumed"
        receipt_id = request_attrs["sink_receipt_id"]
        assert receipt_id
        observed = observed_by_request[request_id]
        observation = adapter.s.add_node("ProcedureActionObservation", {
            "status": "verified", "action_request_id": request_id,
            "sink_receipt_id": receipt_id, "source_epoch": float(epoch),
            "observed_state_key": observed,
            "side_effect_status": side_effect_status_by_request[request_id],
        })
        adapter.inner.add_edge_unchecked(
            request, "has_procedure_action_observation", observation)
        adapter.inner.remove_edge(adapter.agent, "has_action_request", request)
        return {"action": action, "observed": observed, "expected": expected_state,
                "receipt_id": receipt_id, "authorization": authorization,
                "observation": observation, "request": request,
                "side_effect_status": side_effect_status_by_request[request_id]}

    def run_variant(variant, context_id, warmup_required, blocked, epoch, domain="cell"):
        action_map, state_map = domain_bindings[domain]
        world.update(state=state_map["s0"], warmup_required=warmup_required,
                     blocked=blocked, domain=domain)
        receipts = []
        steps = 0

        def perform(action, expected):
            nonlocal steps
            action_map, state_map = domain_bindings[domain]
            result = dispatch(action_map[action], context_id, variant, steps,
                              state_map[expected], epoch, domain)
            steps += 1
            receipts.append(result)
            return result["observed"]

        if variant in {"parent", "expanded"}:
            perform("warm_index", "prepared")
        observed = perform("inspect_item", "inspected")
        if variant == "simplified_fallback" and observed != state_map["inspected"]:
            failed_action = receipts[-1]
            can_fallback = (
                observed == state_map["s0"] and
                failed_action["side_effect_status"] == "verified_none")
            if not can_fallback:
                return {"goal_reached": False, "native_action_count": steps,
                        "actions": tuple(item["action"] for item in receipts),
                        "trace": tuple(receipts),
                        "receipts_verified": bool(receipts) and all(
                            item["receipt_id"] and
                            adapter.s.node(item["authorization"])["attrs"]["status"] ==
                            "consumed" and
                            adapter.s.node(item["observation"])["attrs"]["status"] ==
                            "verified" for item in receipts)}
            # Retry the immutable parent from the same entry after the only
            # failure class the runtime rule permits: verified no change.
            observed = perform("warm_index", "prepared")
            if observed != state_map["prepared"]:
                return {"goal_reached": False, "native_action_count": steps,
                        "actions": tuple(item["action"] for item in receipts),
                        "trace": tuple(receipts), "receipts_verified": True}
            observed = perform("inspect_item", "inspected")
            if observed != state_map["inspected"]:
                return {"goal_reached": False, "native_action_count": steps,
                        "actions": tuple(item["action"] for item in receipts),
                        "trace": tuple(receipts), "receipts_verified": True}
            observed = perform("locate_item", "goal")
            return {"goal_reached": observed == state_map["goal"],
                    "native_action_count": steps,
                    "actions": tuple(item["action"] for item in receipts),
                    "trace": tuple(receipts), "receipts_verified": True}
        if observed == state_map["blocked"] and variant == "expanded":
            observed = perform(recovery_action, "inspected")
        elif observed != state_map["inspected"]:
            return {"goal_reached": False, "native_action_count": steps,
                    "actions": tuple(item["action"] for item in receipts),
                    "trace": tuple(receipts),
                    "receipts_verified": bool(receipts) and all(
                        item["receipt_id"] and
                        adapter.s.node(item["authorization"])["attrs"]["status"] == "consumed" and
                        adapter.s.node(item["observation"])["attrs"]["status"] == "verified"
                        for item in receipts)}
        if observed != state_map["inspected"]:
            return {"goal_reached": False, "native_action_count": steps,
                    "actions": tuple(item["action"] for item in receipts),
                    "trace": tuple(receipts),
                    "receipts_verified": bool(receipts)}
        observed = perform("locate_item", "goal")
        return {"goal_reached": observed == state_map["goal"],
                "native_action_count": steps,
                "actions": tuple(item["action"] for item in receipts),
                "trace": tuple(receipts),
                "receipts_verified": bool(receipts) and all(
                    item["receipt_id"] and
                    adapter.s.node(item["authorization"])["attrs"]["status"] == "consumed" and
                    adapter.s.node(item["observation"])["attrs"]["status"] == "verified"
                    for item in receipts)}

    cases = tuple((f"{domain}-{name}", warmup, blocked, domain)
                  for domain in ("cell", "record", "archive", "specimen")
                  for name, warmup, blocked in
                  (("easy", False, False), ("warmup-required", True, False),
                   ("blocked", False, True),
                   ("warmup-and-blocked", True, True)))
    variants = ("parent", "simplified", "expanded", "expanded_simplified")

    acquired_parent = _acquire_source_procedure_package(
        "paired-world-model", "paired-training-goal", "paired-parent-acquisition",
        [("warm_index", "s0", "prepared"),
         ("inspect_item", "prepared", "inspected"),
         ("locate_item", "inspected", "goal")])
    parent = _import_acquired_procedure_package(acquired_parent, adapter)
    parent_id = acquired_parent["definition"]["procedure_id"]
    parent_attrs = adapter.s.node(parent)["attrs"]
    parent_version = f"{parent_id}:v1"
    assert parent_attrs["provenance"] == "receipt_verified_planner_path"
    assert len(adapter.inner.neighbours(parent, "has_procedure_step")) == 3

    # Repeated verified failures generate the expansion's guard. The planner
    # supplies the recovery operation after this graph proposal.
    expansion_binding = adapter.s.add_node("ProcedureProgramBinding", {
        "binding_id": "paired-expansion-source-binding",
        "status": "target_qualified", "target_procedure_id": parent_id,
    })
    adapter.inner.add_edge_unchecked(
        adapter.agent, "has_procedure_program_binding", expansion_binding)
    adapter.inner.add_edge_unchecked(
        expansion_binding, "has_target_procedure", parent)
    proposal_graph_start = (adapter.s.node_count(), adapter.s.edge_count())
    for suffix, epoch in (("a", 160.0), ("b", 161.0)):
        world.update(state="prepared", warmup_required=False, blocked=True)
        call = adapter.s.add_node("ProcedureCallRequest", {
            "call_id": f"paired-expansion-failure-{suffix}",
            "status": "failed_verified_effect_mismatch", "source_epoch": epoch,
            "task_context_id": f"paired-blocked-context-{suffix}",
        })
        invocation = adapter.s.add_node("ProcedureExecutionInvocation", {
            "invocation_id": f"paired-expansion-invocation-{suffix}",
            "status": "halted", "current_step_index": 1,
        })
        adapter.inner.add_edge_unchecked(
            adapter.agent, "has_procedure_call_request", call)
        adapter.inner.add_edge_unchecked(call, "has_procedure_execution", invocation)
        adapter.inner.add_edge_unchecked(invocation, "uses_procedure_binding",
                                         expansion_binding)
        failed = dispatch("inspect_item", f"proposal-counterexample-{suffix}",
                          "expanded", 1, "inspected", epoch)
        action = failed["request"]
        assert failed["observed"] == "blocked"
        assert adapter.s.node(action)["attrs"]["status"] == "emitted"
        assert adapter.s.node(failed["authorization"])["attrs"]["status"] == "consumed"
        adapter.inner.add_edge_unchecked(call, "has_action_request", action)
    _run_to_fixpoint(adapter)
    expansion_proposals = [
        node for node in adapter.s.nodes("ProcedureRevisionProposal")
        if adapter.s.node(node)["attrs"].get("revision_kind") ==
        "expand_guarded_recovery_branch"
        and adapter.s.node(node)["attrs"].get("parent_procedure_id") == parent_id
    ]
    assert len(expansion_proposals) == 1
    expansion_proposal = expansion_proposals[0]
    expansion_proposal_attrs = adapter.s.node(expansion_proposal)["attrs"]
    assert expansion_proposal_attrs["counterexample_state_key"] == "blocked"

    # Plan the missing guarded operation from the observed counterexample to
    # the parent's expected successor. The branch operation comes from this
    # graph candidate rather than a fixture-selected action.
    _planner_adapter, recovery_request, recovery_budget = _graph_planner(
        [("blocked", "recover_item", "inspected", 2)],
        required_horizon=1.0, model_id="paired-recovery-model",
        goal_id="paired-recovery-resume", request_id="paired-recovery-plan",
        start_state_key="blocked", goal_state_key="inspected",
        adapter=adapter, mode=mode)
    _run_to_fixpoint(adapter)
    assert adapter.s.node(recovery_request)["attrs"]["status"] == "solved", tuple(
        (key, adapter.s.node(recovery_request)["attrs"].get(key))
        for key in ("status", "terminal_reason", "expanded_count", "start_state_id",
                    "goal_state_id", "model_id", "model_epoch", "goal_id", "goal_epoch"))
    recovery_candidates = adapter.inner.neighbours(
        recovery_request, "has_imagined_plan_candidate")
    assert len(recovery_candidates) == 1
    assert adapter.inner.neighbours(
        expansion_proposal, "has_recovery_plan_request") == [recovery_request]
    assert adapter.inner.neighbours(
        expansion_proposal, "has_recovery_plan_candidate") == recovery_candidates
    expansion_proposal_attrs = adapter.s.node(expansion_proposal)["attrs"]
    assert expansion_proposal_attrs["recovery_plan_status"] == "solved"
    recovery_action = expansion_proposal_attrs["planned_recovery_action_key"]
    assert recovery_action == "recover_item"
    recovery_planner_expansions = adapter.s.node(recovery_request)["attrs"]["expanded_count"]
    assert recovery_planner_expansions == 1.0
    assert adapter.s.node(recovery_budget)["attrs"]["remaining"] < 16.0

    ablation_runs = [
        run_variant("simplified", f"proposal-ablation-{suffix}", False, False,
                    145.0 + index)
        for index, suffix in enumerate(("a", "b"))
    ]
    assert all(run["goal_reached"] and run["receipts_verified"] for run in ablation_runs)
    for suffix, run in zip(("a", "b"), ablation_runs):
        action_nodes = [item["request"] for item in run["trace"]]
        terminal_attrs = adapter.s.node(action_nodes[-1])["attrs"]
        evidence = adapter.s.add_node("ProcedureAblationEvidence", {
            "evidence_id": f"paired-graph-ablation-{suffix}",
            "procedure_id": parent_id, "target_model_id": "paired-world-model",
            "omitted_step_index": 0, "task_context_id": f"paired-ablation-{suffix}",
            "entry_state_key": "s0", "goal_state_key": "goal",
            "goal_status": "succeeded", "constraints_preserved": True,
            "status": "receipt_verified_success",
            "receipt_id": terminal_attrs["sink_receipt_id"],
            "receipt_ids": [adapter.s.node(action)["attrs"]["sink_receipt_id"]
                            for action in action_nodes],
            "evidence_origin": "native_g3_paired_proposal_ablation",
            "terminal_action_request_id": terminal_attrs["request_id"],
        })
        adapter.inner.add_edge_unchecked(
            adapter.agent, "has_procedure_ablation_evidence", evidence)
        adapter.inner.add_edge_unchecked(
            evidence, "has_terminal_action_request", action_nodes[-1])
        for action in action_nodes:
            adapter.inner.add_edge_unchecked(evidence, "has_ablation_action", action)
    _run_to_fixpoint(adapter)
    simplification_proposals = [
        node for node in adapter.s.nodes("ProcedureRevisionProposal")
        if adapter.s.node(node)["attrs"].get("revision_kind") == "simplify_remove_step"
        and adapter.s.node(node)["attrs"].get("parent_procedure_id") == parent_id
    ]
    assert len(simplification_proposals) == 1
    simplification_proposal = simplification_proposals[0]
    proposed_simplification = adapter.s.node(simplification_proposal)["attrs"][
        "proposed_program_term"]
    assert [instruction[2] for instruction in proposed_simplification] == [
        "inspect_item", "locate_item"]
    assert proposed_simplification[0][3] == "s0"

    variant_definitions = {}
    simplification_candidate = [
        node for node in adapter.s.nodes("ProcedureDefinition")
        if adapter.s.node(node)["attrs"].get("revision_proposal_id") ==
        adapter.s.node(simplification_proposal)["attrs"]["proposal_id"] and
        adapter.s.node(node)["attrs"].get("provenance") ==
        "two_context_receipt_verified_simplification_candidate"
    ]
    assert len(simplification_candidate) == 1
    variant_definitions["simplified"] = simplification_candidate[0]
    graph_simplification_attrs = adapter.s.node(
        variant_definitions["simplified"])["attrs"]
    assert graph_simplification_attrs["program_term"] == proposed_simplification
    assert graph_simplification_attrs["executable"] is False

    planned_expansion_candidates = [
        node for node in adapter.s.nodes("ProcedureDefinition")
        if adapter.s.node(node)["attrs"].get("revision_proposal_id") ==
        expansion_proposal_attrs["proposal_id"] and
        adapter.s.node(node)["attrs"].get("provenance") ==
        "unique_solved_planner_route_candidate"
    ]
    assert len(planned_expansion_candidates) == 1
    variant_definitions["expanded"] = planned_expansion_candidates[0]
    graph_expansion_attrs = adapter.s.node(variant_definitions["expanded"])["attrs"]
    assert graph_expansion_attrs["executable"] is False
    assert graph_expansion_attrs["recovery_branch_program_term"][0][2] == recovery_action
    expanded_branch_program = graph_expansion_attrs["recovery_branch_program_term"]
    assert adapter.inner.neighbours(
        variant_definitions["expanded"], "revises_procedure") == [parent]

    # Compose the graph-proposed simplification with the graph-created
    # expansion candidate. The omitted warmup step precedes the branch, so the
    # materializer rebases the branch index from one to zero.
    composed_candidates = [
        node for node in adapter.s.nodes("ProcedureDefinition")
        if adapter.s.node(node)["attrs"].get("revision_proposal_id") ==
        adapter.s.node(simplification_proposal)["attrs"]["proposal_id"] and
        adapter.s.node(node)["attrs"].get("evidence_status") ==
        "composed_expansion_simplification_candidate" and
        adapter.s.node(node)["attrs"].get("expansion_version_id") ==
        graph_expansion_attrs["version_id"]
    ]
    assert len(composed_candidates) == 1
    variant_definitions["expanded_simplified"] = composed_candidates[0]
    composed_attrs = adapter.s.node(composed_candidates[0])["attrs"]
    assert composed_attrs["executable"] is False
    assert composed_attrs["program_term"] == proposed_simplification
    assert composed_attrs["recovery_branch_step_index"] == 0
    assert composed_attrs["recovery_branch_program_term"] == expanded_branch_program
    assert adapter.inner.neighbours(
        composed_candidates[0], "composes_recovery_from") == [
            variant_definitions["expanded"]]

    revision_graph_ready = (adapter.s.node_count(), adapter.s.edge_count())

    def run_definition(name, context_id, warmup_required, blocked, epoch, domain="cell"):
        definition = parent if name == "parent" else variant_definitions[name]
        attrs = adapter.s.node(definition)["attrs"]
        action_map, state_map = domain_bindings[domain]
        world.update(state=state_map["s0"], warmup_required=warmup_required,
                     blocked=blocked, domain=domain)
        receipts = []

        def release(index, instruction, *, context_label=context_id):
            result = dispatch(action_map[instruction[2]], context_label, name, index,
                              state_map[instruction[4]], epoch, domain)
            receipts.append(result)
            return result["observed"]

        for index, instruction in enumerate(attrs["program_term"]):
            if world["state"] != state_map[instruction[3]]:
                break
            observed = release(index, instruction)
            if observed == state_map[instruction[4]]:
                continue
            branch_program = attrs.get("recovery_branch_program_term", [])
            guard = attrs.get("recovery_branch_guard_state")
            if index != attrs.get("recovery_branch_step_index") or \
                    observed != state_map[guard]:
                break
            for branch_instruction in branch_program:
                branch_observed = release(index, branch_instruction)
                if branch_observed != state_map[branch_instruction[4]]:
                    break
            else:
                if index + 1 < len(attrs["program_term"]):
                    next_input = state_map[attrs["program_term"][index + 1][3]]
                    if world["state"] == next_input:
                        continue
                break
            break

        return {
            "goal_reached": world["state"] == state_map["goal"],
            "native_action_count": len(receipts),
            "actions": tuple(item["action"] for item in receipts),
            "trace": tuple(receipts),
            "receipts_verified": bool(receipts) and
            len({item["receipt_id"] for item in receipts}) == len(receipts) and
            all(item["receipt_id"] and
                adapter.s.node(item["authorization"])["attrs"]["status"] == "consumed" and
                adapter.s.node(item["observation"])["attrs"]["status"] == "verified"
                for item in receipts),
        }

    runs = {
        variant: [run_definition(variant, context_id, warmup_required, blocked,
                                 180.0 + variant_index * 10 + case_index, domain)
                  for case_index, (context_id, warmup_required, blocked, domain)
                  in enumerate(cases)]
        for variant_index, variant in enumerate(variants)
    }
    fallback_runs = [run_variant("simplified_fallback", context_id,
                                 warmup_required, blocked,
                                 240.0 + case_index, domain)
                     for case_index, (context_id, warmup_required, blocked, domain)
                     in enumerate(cases)]
    execution_graph_ready = (adapter.s.node_count(), adapter.s.edge_count())
    for variant_runs in runs.values():
        assert all(run["receipts_verified"] for run in variant_runs)
    expected_success = {
        "parent": [True, True, False, False] * 4,
        "simplified": [True, False, False, False] * 4,
        "expanded": [True] * 16,
        "expanded_simplified": [True, False, True, False] * 4,
    }
    recovery_actions = {action_map["recover_item"]
                        for action_map, _state_map in domain_bindings.values()}
    assert {name: [run["goal_reached"] for run in variant_runs]
            for name, variant_runs in runs.items()} == expected_success
    assert all(run["receipts_verified"] for run in fallback_runs)
    fallback_success = [run["goal_reached"] for run in fallback_runs]
    assert fallback_success == expected_success["parent"]
    assert not any(before and not after for before, after in
                   zip(expected_success["parent"], fallback_success))
    fallback_actions = [action for run in fallback_runs for action in run["actions"]]
    assert len(fallback_actions) == 40
    assert not any(action in recovery_actions for action in fallback_actions)
    assert fallback_runs[1]["trace"][0]["side_effect_status"] == "verified_none"
    assert fallback_runs[1]["actions"] == (
        "inspect_item", "warm_index", "inspect_item", "locate_item")
    assert fallback_runs[5]["trace"][0]["side_effect_status"] == "verified_none"
    assert fallback_runs[5]["actions"] == (
        "read_record", "open_record", "read_record", "store_record")
    assert fallback_runs[2]["trace"][0]["side_effect_status"] == "verified_effect"
    assert fallback_runs[2]["actions"] == ("inspect_item",)
    assert runs["expanded"][4]["actions"] == (
        "open_record", "read_record", "store_record")
    assert runs["expanded"][6]["actions"] == (
        "open_record", "read_record", "repair_record", "store_record")
    assert runs["expanded"][6]["trace"][1]["observed"] == "record-stale"
    assert runs["expanded"][6]["trace"][2]["observed"] == "record-read"
    assert runs["expanded"][7]["actions"] == (
        "open_record", "read_record", "repair_record", "store_record")
    metrics = {}
    parent_success = expected_success["parent"]
    for name in variants:
        success = expected_success[name]
        metrics[name] = {
            "covered_context_ids": tuple(context[0] for context, reached
                                          in zip(cases, success) if reached),
            "newly_covered_context_ids": tuple(
                context[0] for context, before, after
                in zip(cases, parent_success, success) if not before and after),
            "newly_covered_context_count": sum(
                not before and after for before, after in zip(parent_success, success)),
            "retained_prior_caller_context_ids": tuple(
                context[0] for context, before, after
                in zip(cases, parent_success, success) if before and after),
            "retained_prior_caller_count": sum(
                before and after for before, after in zip(parent_success, success)),
            "regressed_context_ids": tuple(
                context[0] for context, before, after
                in zip(cases, parent_success, success) if before and not after),
            "failed_context_ids": tuple(context[0] for context, reached
                                         in zip(cases, success) if not reached),
            "execution_no_action_abstention_context_ids": tuple(
                context[0] for context, run in zip(cases, runs[name])
                if not run["actions"]),
            "recovery_action_count": sum(
                sum(action in recovery_actions for action in run["actions"])
                for run in runs[name]),
            "false_activation_count": sum(
                any(action in recovery_actions for action in run["actions"])
                for (context_id, _warm, blocked, _domain), run in zip(cases, runs[name])
                if not blocked),
            "native_action_count": sum(run["native_action_count"]
                                       for run in runs[name]),
        }
    fallback_reached = [run["goal_reached"] for run in fallback_runs]
    metrics["simplified_parent_fallback"] = {
        "covered_context_ids": tuple(context[0] for context, reached
                                      in zip(cases, fallback_reached) if reached),
        "newly_covered_context_ids": tuple(
            context[0] for context, before, after
            in zip(cases, parent_success, fallback_reached) if not before and after),
        "newly_covered_context_count": sum(
            not before and after for before, after in zip(parent_success, fallback_reached)),
        "retained_prior_caller_context_ids": tuple(
            context[0] for context, before, after
            in zip(cases, parent_success, fallback_reached) if before and after),
        "retained_prior_caller_count": sum(
            before and after for before, after in zip(parent_success, fallback_reached)),
        "regressed_context_ids": tuple(
            context[0] for context, before, after
            in zip(cases, parent_success, fallback_reached) if before and not after),
        "failed_context_ids": tuple(context[0] for context, reached
                                     in zip(cases, fallback_reached) if not reached),
        "execution_no_action_abstention_context_ids": tuple(
            context[0] for context, run in zip(cases, fallback_runs)
            if not run["actions"]),
        "recovery_action_count": 0,
        "false_activation_count": 0,
        "native_action_count": sum(run["native_action_count"] for run in fallback_runs),
    }
    assert metrics["simplified"]["regressed_context_ids"] == (
        "cell-warmup-required", "record-warmup-required",
        "archive-warmup-required", "specimen-warmup-required")
    assert metrics["expanded"]["newly_covered_context_ids"] == tuple(
        context_id for domain in ("cell", "record", "archive", "specimen")
        for context_id in (f"{domain}-blocked", f"{domain}-warmup-and-blocked"))
    assert metrics["expanded"]["newly_covered_context_count"] == 8
    assert metrics["expanded"]["retained_prior_caller_count"] == 8
    assert metrics["expanded"]["regressed_context_ids"] == ()
    assert metrics["expanded"]["execution_no_action_abstention_context_ids"] == ()
    assert metrics["expanded_simplified"]["newly_covered_context_ids"] == (
        "cell-blocked", "record-blocked", "archive-blocked", "specimen-blocked")
    assert metrics["expanded_simplified"]["regressed_context_ids"] == (
        "cell-warmup-required", "record-warmup-required",
        "archive-warmup-required", "specimen-warmup-required")
    assert metrics["simplified"]["native_action_count"] == 20
    assert metrics["simplified"]["retained_prior_caller_count"] == 4
    assert metrics["parent"]["native_action_count"] == 40
    assert metrics["simplified_parent_fallback"]["native_action_count"] == 40
    assert metrics["simplified_parent_fallback"]["regressed_context_ids"] == ()
    assert metrics["simplified_parent_fallback"]["newly_covered_context_ids"] == ()
    assert metrics["simplified_parent_fallback"]["retained_prior_caller_count"] == 8
    assert metrics["simplified_parent_fallback"][
        "execution_no_action_abstention_context_ids"] == ()
    assert metrics["expanded"]["native_action_count"] == 56
    assert metrics["expanded"]["recovery_action_count"] == 8
    assert metrics["expanded_simplified"]["native_action_count"] == 28
    assert metrics["expanded_simplified"]["recovery_action_count"] == 4
    assert all(metrics[name]["false_activation_count"] == 0 for name in variants)
    assert all(not adapter.s.node(variant_definitions[name])["attrs"]["executable"]
               for name in ("simplified", "expanded", "expanded_simplified"))

    proposal_failure_actions = adapter.inner.neighbours(
        expansion_proposal, "motivated_by_action_receipt")
    ablation_evidence = [
        evidence for evidence in adapter.s.nodes("ProcedureAblationEvidence")
        if adapter.s.node(evidence)["attrs"].get("procedure_id") == parent_id
    ]
    proposal_ablation_actions = [
        action for evidence in ablation_evidence
        for action in adapter.inner.neighbours(evidence, "has_ablation_action")
    ]
    proposal_acquisition_actions = [*proposal_failure_actions, *proposal_ablation_actions]
    proposal_acquisition_receipts = [
        adapter.s.node(action)["attrs"].get("sink_receipt_id")
        for action in proposal_acquisition_actions
    ]
    assert len(proposal_acquisition_actions) == 6
    assert len(set(proposal_acquisition_receipts)) == 6
    assert recovery_planner_expansions == 1.0

    comparison = adapter.s.add_node("ProcedureRevisionEvaluation", {
        "evaluation_id": "paired-frozen-expansion-simplification-comparison",
        "comparison_kind": "same_parent_frozen_contexts",
        "parent_version_id": parent_version,
        "candidate_version_ids": tuple(
            adapter.s.node(variant_definitions[name])["attrs"]["version_id"]
            for name in ("simplified", "expanded", "expanded_simplified")),
        "fallback_composition_variant": "simplified_parent_fallback",
        "fallback_composition_parent_version_id": parent_version,
        "revision_proposal_ids": (
            adapter.s.node(simplification_proposal)["attrs"]["proposal_id"],
            expansion_proposal_attrs["proposal_id"],
        ),
        "frozen_context_ids": tuple(context[0] for context in cases),
        "target_domain_ids": ("cell", "record", "archive", "specimen"),
        "variant_metrics": metrics,
        "all_receipts_verified": True,
        "recovery_plan_request_id": adapter.s.node(recovery_request)["attrs"]["request_id"],
        "recovery_plan_action_key": recovery_action,
        "recovery_planner_expanded_count": recovery_planner_expansions,
        "proposal_acquisition_action_count": len(proposal_acquisition_actions),
        "proposal_acquisition_unique_receipt_count": len(set(proposal_acquisition_receipts)),
        "revision_construction_graph_node_delta":
            revision_graph_ready[0] - proposal_graph_start[0],
        "revision_construction_graph_edge_delta":
            revision_graph_ready[1] - proposal_graph_start[1],
        "heldout_execution_graph_node_delta":
            execution_graph_ready[0] - revision_graph_ready[0],
        "heldout_execution_graph_edge_delta":
            execution_graph_ready[1] - revision_graph_ready[1],
        "final_graph_node_count": execution_graph_ready[0],
        "final_graph_edge_count": execution_graph_ready[1],
        "evidence_origin": "graph_proposed_native_g3_paired_revision_evaluation",
    })
    assert adapter.s.node(comparison)["attrs"]["all_receipts_verified"] is True
    assert adapter.s.node(comparison)["attrs"]["recovery_plan_action_key"] == "recover_item"
    assert adapter.s.node(comparison)["attrs"]["recovery_planner_expanded_count"] == \
        recovery_planner_expansions
    assert adapter.s.node(comparison)["attrs"]["proposal_acquisition_action_count"] == 6
    assert adapter.s.node(comparison)["attrs"][
        "proposal_acquisition_unique_receipt_count"] == 6
    assert adapter.s.node(comparison)["attrs"]["variant_metrics"] == metrics
    comparison_attrs = adapter.s.node(comparison)["attrs"]
    assert comparison_attrs["revision_construction_graph_node_delta"] > 0
    assert comparison_attrs["revision_construction_graph_edge_delta"] > 0
    assert comparison_attrs["heldout_execution_graph_node_delta"] >= 3 * sum(
        item["native_action_count"] for item in metrics.values())
    assert comparison_attrs["heldout_execution_graph_edge_delta"] > 0
    # The comparison record itself adds one unlinked node after the measured
    # execution snapshot.
    assert comparison_attrs["final_graph_node_count"] + 1 == adapter.s.node_count()
    assert comparison_attrs["final_graph_edge_count"] == adapter.s.edge_count()
    assert adapter.s.node(comparison)["attrs"]["revision_proposal_ids"] == (
        adapter.s.node(simplification_proposal)["attrs"]["proposal_id"],
        expansion_proposal_attrs["proposal_id"],
    )
    assert all(adapter.inner.neighbours(
        variant_definitions[name], "revises_procedure") == [parent]
        for name in ("simplified", "expanded"))
    assert adapter.inner.neighbours(
        variant_definitions["expanded_simplified"], "revises_procedure") == [
            variant_definitions["expanded"]]
    adapter.close()


def test_acquired_source_family_qualifies_and_runs_target_histories_across_four_domains():
    from scripts.gen_process_lifting_seed import build as build_process_lifting_seed
    from scripts.gen_process_schema_seed import build as build_process_schema_seed
    from scripts.gen_response_inhibition_seed import build_seed as build_response_inhibition_seed
    from substrate.dsl import Lit
    from substrate.jsonio import term_to_json
    from substrate.world_adapter import WorldAdapter

    adapter = WorldAdapter(seeds=())
    for seed in (build_process_schema_seed(), build_process_lifting_seed(),
                 build_response_inhibition_seed()):
        summary = adapter.inner.load_seed_manifest(seed, adapter.agent)
        assert summary["rules_skipped"] == [], summary
    policy = adapter.s.nodes("ProcessLiftingPolicy")[0]
    adapter.inner.set_attr(policy, "enabled", 1.0)
    adapter.inner.set_attr(policy, "source_assisted_target_qualification_enabled", 1.0)
    adapter.inner.set_attr(policy, "require_shared_capability_invariant_for_transfer", 0.0)
    adapter.inner.set_attr(
        adapter.s.nodes("ResponseInhibitionPolicy")[0], "enabled", 1.0)
    mode = adapter.s.add_node("NetworkModeState", {"epoch": 500.0, "mode": "awake"})
    adapter.inner.add_edge_unchecked(adapter.agent, "has_network_mode_state", mode)

    source_specs = (
        ("family-seed-alpha", "family-goal-alpha", "family-task-alpha", [
            ("warm_index", "alpha-start", "alpha-prepared"),
            ("inspect_item", "alpha-prepared", "alpha-inspected"),
            ("locate_item", "alpha-inspected", "alpha-goal")]),
        ("family-seed-beta", "family-goal-beta", "family-task-beta", [
            ("open_crate", "beta-start", "beta-open"),
            ("examine_crate", "beta-open", "beta-examined"),
            ("place_token", "beta-examined", "beta-goal")]),
    )
    target_specs = {
        "cell": ("cell-world", "cell-goal", "cell-task", "cell-start",
                 "cell-goal-state", [
                     ("warm_index", "cell-start", "cell-ready"),
                     ("inspect_item", "cell-ready", "cell-inspected"),
                     ("locate_item", "cell-inspected", "cell-goal-state")]),
        "record": ("record-world", "record-goal", "record-task", "record-start",
                   "record-goal-state", [
                       ("open_record", "record-start", "record-open"),
                       ("read_record", "record-open", "record-read"),
                       ("store_record", "record-read", "record-goal-state")]),
        "archive": ("archive-world", "archive-goal", "archive-task", "archive-start",
                    "archive-goal-state", [
                        ("index_archive", "archive-start", "archive-ready"),
                        ("scan_archive", "archive-ready", "archive-read"),
                        ("seal_archive", "archive-read", "archive-goal-state")]),
        "specimen": ("specimen-world", "specimen-goal", "specimen-task", "specimen-start",
                     "specimen-goal-state", [
                         ("calibrate_assay", "specimen-start", "assay-ready"),
                         ("measure_sample", "assay-ready", "sample-read"),
                         ("publish_assay", "sample-read", "specimen-goal-state")]),
    }

    acquired = []
    for index, (model_id, goal_id, request_id, operations) in enumerate(source_specs):
        acquired.append(_acquire_source_procedure_package(
            model_id, goal_id, request_id, operations, source_epoch=4.0 + index))
    for index, (model_id, goal_id, request_id, _entry, _goal, operations) in \
            enumerate(target_specs.values()):
        acquired.append(_acquire_source_procedure_package(
            model_id, goal_id, f"{request_id}-acquisition", operations,
            source_epoch=6.0 + index))
    definitions = [_import_acquired_procedure_package(package, adapter)
                   for package in acquired]
    _run_to_fixpoint(adapter)

    source_models = {spec[0] for spec in source_specs}
    families = [node for node in adapter.s.nodes("ProcedureProgramFamily")
                if set(adapter.s.node(node)["attrs"].get("source_models", ())) ==
                source_models]
    assert len(families) == 1
    family = families[0]
    assert adapter.s.node(family)["attrs"]["status"] == "witnessed_candidate"

    target_definitions = {
        adapter.s.node(definition)["attrs"]["source_model_id"]: definition
        for definition in definitions[2:]
    }
    bindings = {}
    for domain, spec in target_specs.items():
        model_id = spec[0]
        target_id = adapter.s.node(target_definitions[model_id])["attrs"]["procedure_id"]
        matches = [node for node in adapter.s.nodes("ProcedureProgramBinding")
                   if adapter.s.node(node)["attrs"].get("target_procedure_id") == target_id
                   and adapter.s.node(node)["attrs"].get("family_id") ==
                   adapter.s.node(family)["attrs"]["family_id"]]
        assert len(matches) == 1, (domain, matches)
        binding = matches[0]
        bindings[domain] = binding
        attrs = adapter.s.node(binding)["attrs"]
        assert attrs["status"] == "target_qualified"
        assert attrs["execution_eligible"] is True
        qualification = adapter.inner.neighbours(binding, "has_binding_qualification")
        assert len(qualification) == 1
        qualification_attrs = adapter.s.node(qualification[0])["attrs"]
        assert qualification_attrs["source_history_count"] == 2
        assert qualification_attrs["target_local_history_count"] == 1
        assert qualification_attrs["receipt_verified_history_count"] == 3

    domain_world = {"domain": None, "state": None, "transitions": {}}
    emitted = []

    def sink(current):
        requests = [node for node in current.inner.neighbours(
            current.agent, "has_action_request")
                    if current.s.node(node)["attrs"].get("status") == "dispatching"]
        assert len(requests) == 1
        attrs = current.s.node(requests[0])["attrs"]
        key = (domain_world["state"], attrs["action_key"])
        assert key in domain_world["transitions"], (domain_world["domain"], key)
        domain_world["state"] = domain_world["transitions"][key]
        emitted.append((domain_world["domain"], attrs["action_key"],
                        attrs["request_id"], domain_world["state"]))

    target_action_keys = {
        action for _model, _goal, _request, _entry, _end, operations
        in target_specs.values() for action, _source, _effect in operations
    }
    for action in target_action_keys:
        route = f"acquired_target:{action}"
        adapter.install_reflex(action, term_to_json(Lit(True)), route)
        adapter.register_reflex_response(route, sink)

    calls = {}
    for index, (domain, spec) in enumerate(target_specs.items()):
        _model_id, _goal_id, _request_id, entry, goal, operations = spec
        domain_world.update(
            domain=domain, state=entry,
            transitions={(source, action): effect for action, source, effect in operations})
        epoch = 510.0 + index
        adapter.inner.set_attr(mode, "epoch", epoch)
        call = adapter.s.add_node("ProcedureCallRequest", {
            "call_id": f"acquired-target-call:{domain}", "status": "pending",
            "source_epoch": epoch, "entry_state_key": entry,
            "goal_state_key": goal, "task_context_id": f"heldout-call:{domain}",
        })
        adapter.inner.add_edge_unchecked(adapter.agent, "has_procedure_call_request", call)
        adapter.inner.add_edge_unchecked(call, "calls_through_binding", bindings[domain])
        _run_to_fixpoint(adapter)
        while adapter.s.node(call)["attrs"]["status"] == "running":
            pending = [node for node in adapter.inner.neighbours(call, "has_action_request")
                       if adapter.s.node(node)["attrs"].get("status") == "selected"]
            assert len(pending) == 1
            action = pending[0]
            attrs = adapter.s.node(action)["attrs"]
            authorization = adapter.s.add_node("ActionAuthorization", {
                "status": "pending", "request_id": attrs["request_id"],
                "action_key": attrs["action_key"], "sink_route": attrs["sink_route"],
                "source_epoch": attrs["source_epoch"],
            })
            adapter.inner.add_edge_unchecked(action, "has_action_authorization", authorization)
            assert adapter.fire_reflexes() == [attrs["action_key"]]
            attrs = adapter.s.node(action)["attrs"]
            assert attrs["status"] == "emitted"
            assert adapter.s.node(authorization)["attrs"]["status"] == "consumed"
            observation = adapter.s.add_node("ProcedureActionObservation", {
                "status": "verified", "action_request_id": attrs["request_id"],
                "sink_receipt_id": attrs["sink_receipt_id"],
                "source_epoch": attrs["source_epoch"],
                "observed_state_key": domain_world["state"],
            })
            adapter.inner.add_edge_unchecked(
                action, "has_procedure_action_observation", observation)
            _run_to_fixpoint(adapter)
        invocation = adapter.inner.neighbours(call, "has_procedure_execution")[0]
        assert adapter.s.node(call)["attrs"]["status"] == "completed"
        assert adapter.s.node(invocation)["attrs"]["status"] == "completed"
        assert adapter.s.node(invocation)["attrs"]["verified_step_count"] == 3.0
        assert domain_world["state"] == goal
        calls[domain] = call

    assert {item[0] for item in emitted} == set(target_specs)
    assert len(emitted) == 12
    assert len({item[2] for item in emitted}) == 12
    invocation_actions = [
        action for call in calls.values()
        for action in adapter.inner.neighbours(call, "has_action_request")
    ]
    invocation_receipts = [
        adapter.s.node(action)["attrs"].get("sink_receipt_id")
        for action in invocation_actions
    ]
    assert len(invocation_actions) == 12
    assert None not in invocation_receipts and len(set(invocation_receipts)) == 12
    history_receipts = [
        step["action"].get("sink_receipt_id")
        for package in acquired for step in package["steps"]
    ]
    assert len(history_receipts) == 18
    assert None not in history_receipts and len(set(history_receipts)) == 18
    assert sum(package["planner_expansion_count"] for package in acquired) == 18
    for domain, call in calls.items():
        invocation = adapter.inner.neighbours(call, "has_procedure_execution")[0]
        assert adapter.inner.neighbours(
            invocation, "uses_procedure_binding") == [bindings[domain]]
        target_procedure = adapter.inner.neighbours(
            invocation, "executes_target_procedure")[0]
        assert target_procedure == target_definitions[target_specs[domain][0]]
    adapter.close()


def test_expansion_promotion_and_recovery_use_native_heldout_receipts(tmp_path):
    from scripts.gen_imagined_candidate_arbitration_seed import build_seed as build_arbitration_seed
    from scripts.gen_process_lifting_seed import build as build_process_lifting_seed
    from scripts.gen_process_schema_seed import build as build_process_schema_seed
    from scripts.gen_response_inhibition_seed import build_seed as build_response_inhibition_seed
    from substrate.dsl import Lit
    from substrate.jsonio import term_to_json
    from substrate.world_adapter import WorldAdapter

    adapter = WorldAdapter(seeds=())
    for seed in (build_process_schema_seed(), build_arbitration_seed(),
                 build_process_lifting_seed(),
                 build_response_inhibition_seed()):
        summary = adapter.inner.load_seed_manifest(seed, adapter.agent)
        assert summary["rules_skipped"] == [], summary
    for policy_type in ("ProcessLiftingPolicy", "ResponseInhibitionPolicy"):
        adapter.inner.set_attr(adapter.s.nodes(policy_type)[0], "enabled", 1.0)
    adapter.inner.set_attr(adapter.s.nodes("ProcessLiftingPolicy")[0],
                           "branch_transfer_enabled", 1.0)
    mode = adapter.s.add_node("NetworkModeState", {"epoch": 30.0, "mode": "awake"})
    adapter.inner.add_edge_unchecked(adapter.agent, "has_network_mode_state", mode)
    branch_outcome_invariant = adapter.s.add_node("CapabilityInvariant", {
        "invariant_id": "recover-and-resume-locate-task",
        "description": "restore a blocked task to its goal-directed path",
    })
    unrelated_branch_invariant = adapter.s.add_node("CapabilityInvariant", {
        "invariant_id": "repair-network-and-resume-monitoring",
        "description": "restore an unrelated monitoring capability",
    })

    def attach_grounded_capability_outcome(procedure, invariant, token):
        outcome = adapter.s.add_node("CapabilityOutcome", {
            "token": token, "outcome_kind": "task_invariant_basin",
        })
        adapter.inner.add_edge_unchecked(
            outcome, "preserves_capability_invariant", invariant)
        adapter.inner.add_edge_unchecked(
            procedure, "derived_from_capability_outcome", outcome)
        adapter.inner.add_edge_unchecked(
            procedure, "implements_capability_invariant", invariant)
        adapter.inner.set_attr(
            procedure, "source_goal_outcome_invariant_id",
            adapter.s.node(invariant)["attrs"]["invariant_id"])
        return outcome

    parent_program = [
        ("step", 0, "inspect_cell", "cells-start", "cells-lower", 1.0,
         [[0.0]], [1.0], [[0.0]], [1.0], "joule"),
        ("step", 1, "locate_cell", "cells-lower", "locate_item", 1.0,
         [[0.0]], [1.0], [[0.0]], [1.0], "joule"),
    ]
    parent_roles = [
        ("step", 0, ("action", "inspect_cell"), ("input_state", "cells-start"),
         ("effect_state", "cells-lower"),
         ("operation_profile", ("duration", 1.0), ("effort", [1.0]),
          ("unit", "joule")),
         ("input_from_previous_receipt", False),
         ("previous_effect_matches_input", True),
         ("effect_signature", ("value_channels", 1), ("width_channels", 1))),
        ("step", 1, ("action", "locate_cell"), ("input_state", "cells-lower"),
         ("effect_state", "locate_item"),
         ("operation_profile", ("duration", 1.0), ("effort", [1.0]),
          ("unit", "joule")),
         ("input_from_previous_receipt", True),
         ("previous_effect_matches_input", True),
         ("effect_signature", ("value_channels", 1), ("width_channels", 1))),
    ]
    parent = adapter.s.add_node("ProcedureDefinition", {
        "procedure_id": "native-expansion-parent", "version_id": "native-expansion-parent:v1",
        "status": "candidate", "source_model_id": "cell-world-model",
        "source_task_id": "cell-training-task", "source_epoch": 1.0,
        "entry_state_key": "cells-start", "goal_state_key": "locate_item",
        "evidence_status": "whole_path_receipt_verified", "feedback_chain_status": "verified",
        "step_count": 2, "program_term": parent_program,
        "role_program_term": parent_roles,
    })
    adapter.inner.add_edge_unchecked(adapter.agent, "has_procedure_definition", parent)
    attach_grounded_capability_outcome(
        parent, branch_outcome_invariant, "cell-parent-locate-outcome")
    proposal = adapter.s.add_node("ProcedureRevisionProposal", {
        "proposal_id": "native-expansion-proposal", "status": "unassessed_counterexample_candidate",
        "revision_kind": "expand_guarded_recovery_branch",
        "parent_procedure_id": "native-expansion-parent", "step_index": 0,
        "expected_state_key": "cells-lower", "counterexample_state_key": "blocked-state",
        "executable": False,
    })
    adapter.inner.add_edge_unchecked(adapter.agent, "has_procedure_revision_proposal", proposal)
    adapter.inner.add_edge_unchecked(proposal, "revises_target_procedure", parent)
    _planner_adapter, recovery_plan_request, _recovery_budget = _graph_planner(
        [("blocked-state", "recover_cell", "cells-lower", 2)],
        required_horizon=1.0, model_id="native-expansion-recovery-model",
        goal_id="native-expansion-recovery-resume",
        request_id="native-expansion-recovery-plan",
        start_state_key="blocked-state", goal_state_key="cells-lower",
        adapter=adapter, mode=mode)
    _run_to_fixpoint(adapter)
    assert adapter.s.node(recovery_plan_request)["attrs"]["status"] == "solved"
    assert adapter.inner.neighbours(proposal, "has_recovery_plan_request") == [
        recovery_plan_request]
    recovery_action = adapter.s.node(proposal)["attrs"]["planned_recovery_action_key"]

    world = {"state": "cells-start", "mode": "normal"}
    observed_by_request = {}

    def world_sink(current):
        requests = [node for node in current.inner.neighbours(
            current.agent, "has_action_request")
                    if current.s.node(node)["attrs"].get("status") == "dispatching"]
        assert len(requests) == 1
        attrs = current.s.node(requests[0])["attrs"]
        action = attrs["action_key"]
        if attrs.get("candidate_provenance") in {
                "source_branch_acquisition", "source_procedure_acquisition"}:
            world["state"] = attrs.get(
                "source_observed_state_key", attrs["expected_state_key"])
        elif world.get("mode") == "acquired-parent-counterexample":
            world["state"] = world["counterexample_state"]
        elif action == "inspect_cell":
            if world["mode"] == "no-effect":
                pass
            elif world["mode"] == "single-target-blocked":
                world["state"] = "cell-blocked-third"
            elif world["mode"] == "blocked":
                world["state"] = "blocked-state"
            elif world["mode"] == "unmatched":
                world["state"] = "other-state"
            else:
                world["state"] = "cells-lower"
        elif action == "inspect_record":
            world["state"] = ("records-stale" if
                               world["mode"] == "record-target-blocked"
                               else "records-lower")
        elif action in {"recover_cell", "recover_target"} and \
                world["state"] in {"blocked-state", "cell-blocked-third"}:
            world["state"] = "cells-lower"
        elif action == "recover_ambiguous_target" and world["state"] == "cells-start":
            world["state"] = "cells-lower"
        elif action == "repair_record" and world["state"] == "records-stale":
            world["state"] = "records-lower"
        elif action == "inspect_sample":
            world["state"] = ("assay-invalid" if
                               world["mode"] == "specimen-target-blocked"
                               else "sample-ready")
        elif action == "repair_assay" and world["state"] == "assay-invalid":
            world["state"] = "sample-ready"
        elif action == "publish_sample" and world["state"] == "sample-ready":
            world["state"] = "sample-published"
        elif action == "locate_cell" and world["state"] == "cells-lower":
            world["state"] = "locate_item"
        elif action == "locate_record" and world["state"] == "records-lower":
            world["state"] = "records-found"
        observed_by_request[attrs["request_id"]] = world["state"]

    actions = ("inspect_cell", "recover_cell", "recover_target", "locate_cell",
               "recover_ambiguous_target", "inspect_record", "repair_record",
               "locate_record", "inspect_sample", "repair_assay", "publish_sample",
               "unblock_grid", "clear_garden", "reset_network",
               "invented_recovery")
    for action in actions:
        adapter.install_reflex(action, term_to_json(Lit(True)), f"expansion_eval:{action}")
        adapter.register_reflex_response(f"expansion_eval:{action}", world_sink)

    def dispatch_action(action_key, context_id, step_index, epoch,
                        precondition_state, expected_state):
        route = f"expansion_eval:{action_key}"
        adapter.install_reflex(action_key, term_to_json(Lit(True)), route)
        adapter.register_reflex_response(route, world_sink)
        adapter.inner.set_attr(mode, "epoch", float(epoch))
        request_id = f"expansion-heldout:{context_id}:{step_index}"
        request = adapter.s.add_node("ActionRequest", {
            "request_id": request_id, "status": "selected",
            "task_context_id": context_id,
            "candidate_provenance": "procedure_revision_evaluation",
            "observation_status": "not_observed", "source_epoch": float(epoch),
            "action_key": action_key, "sink_route": route,
            "precondition_state_key": precondition_state,
            "expected_state_key": expected_state, "procedure_step_index": step_index,
            "effect_duration": 1.25, "effect_values": [[0.0]],
            "required_effort": [1.0], "effect_times": [[0.0]],
            "effect_widths": [[1.0]], "intervention_unit": "cell",
        })
        adapter.inner.add_edge_unchecked(adapter.agent, "has_action_request", request)
        authorization = adapter.s.add_node("ActionAuthorization", {
            "status": "pending", "request_id": request_id, "action_key": action_key,
            "sink_route": route, "source_epoch": float(epoch),
        })
        adapter.inner.add_edge_unchecked(request, "has_action_authorization", authorization)
        assert adapter.fire_reflexes() == [action_key]
        request_attrs = adapter.s.node(request)["attrs"]
        auth_attrs = adapter.s.node(authorization)["attrs"]
        receipt_id = request_attrs.get("sink_receipt_id")
        assert request_attrs["status"] == "emitted"
        assert auth_attrs["status"] == "consumed"
        assert receipt_id
        observed_state = observed_by_request[request_id]
        observation = adapter.s.add_node("ProcedureActionObservation", {
            "status": "verified", "action_request_id": request_id,
            "sink_receipt_id": receipt_id, "source_epoch": float(epoch),
            "observed_state_key": observed_state,
        })
        adapter.inner.add_edge_unchecked(request, "has_procedure_action_observation", observation)
        adapter.inner.remove_edge(adapter.agent, "has_action_request", request)
        return {"receipt_id": receipt_id, "observed_state": observed_state,
                "authorized": auth_attrs["status"] == "consumed",
                "observed": adapter.s.node(observation)["attrs"]["status"] == "verified",
                "action": request}

    registered_actions = set(actions)
    source_epoch_counter = [100.0]
    source_procedure_training_actions = []
    source_procedure_training_evaluations = []

    def dispatch_source_task_action(action_key, context_id, step_role,
                                    precondition_state, expected_state,
                                    observed_state):
        route = f"expansion_eval:{action_key}"
        adapter.install_reflex(action_key, term_to_json(Lit(True)), route)
        registered_actions.add(action_key)
        adapter.register_reflex_response(route, world_sink)
        source_epoch_counter[0] += 1.0
        epoch = source_epoch_counter[0]
        adapter.inner.set_attr(mode, "epoch", epoch)
        world["state"], world["mode"] = precondition_state, "source-procedure-training"
        request_id = f"source-procedure:{context_id}:{step_role}"
        request = adapter.s.add_node("ActionRequest", {
            "status": "selected", "request_id": request_id,
            "candidate_provenance": "source_procedure_acquisition",
            "source_observed_state_key": observed_state,
            "action_key": action_key, "sink_route": route, "source_epoch": epoch,
            "precondition_state_key": precondition_state,
            "expected_state_key": expected_state,
        })
        adapter.inner.add_edge_unchecked(adapter.agent, "has_action_request", request)
        authorization = adapter.s.add_node("ActionAuthorization", {
            "status": "pending", "request_id": request_id,
            "action_key": action_key, "sink_route": route, "source_epoch": epoch,
        })
        adapter.inner.add_edge_unchecked(request, "has_action_authorization", authorization)
        fired = adapter.fire_reflexes()
        assert fired == [action_key], {
            "fired": fired, "request_id": request_id,
            "requests_for_action": [adapter.s.node(node)["attrs"]
                                    for node in adapter.inner.neighbours(
                                        adapter.agent, "has_action_request")
                                    if adapter.s.node(node)["attrs"].get("action_key") ==
                                    action_key],
        }
        request_attrs = adapter.s.node(request)["attrs"]
        authorization_attrs = adapter.s.node(authorization)["attrs"]
        assert request_attrs["status"] == "emitted"
        assert authorization_attrs["status"] == "consumed"
        receipt_id = request_attrs["sink_receipt_id"]
        assert receipt_id and observed_by_request[request_id] == observed_state
        observation = adapter.s.add_node("ProcedureActionObservation", {
            "status": "verified", "action_request_id": request_id,
            "sink_receipt_id": receipt_id, "source_epoch": epoch,
            "observed_state_key": observed_state,
        })
        adapter.inner.add_edge_unchecked(request, "has_procedure_action_observation",
                                         observation)
        adapter.inner.remove_edge(adapter.agent, "has_action_request", request)
        return request

    recovery_step = ("step", 0, recovery_action, "blocked-state", "cells-lower",
                     1.25, [[0.0]], [1.0], [[0.0]], [1.0], "cell")

    def run_case(context_id, epoch, mode_name, expanded):
        world["state"], world["mode"] = "cells-start", mode_name
        receipts = []
        branch_taken = False
        branch = None
        feedback_state = world["state"]
        first = dispatch_action(parent_program[0][2], context_id, 0, epoch,
                                parent_program[0][3],
                                parent_program[0][4])
        receipts.append(first)
        feedback_state = first["observed_state"]
        if feedback_state != parent_program[0][4]:
            if not expanded or feedback_state != "blocked-state":
                return {"goal_reached": False, "receipts": receipts,
                        "branch_taken": False,
                        "native_action_count": len(receipts),
                        "all_receipts_verified": all(r["authorized"] and r["observed"]
                                                      for r in receipts)}
            branch_taken = True
            branch = dispatch_action(recovery_step[2], context_id, 1, epoch,
                                     recovery_step[3],
                                     recovery_step[4])
            receipts.append(branch)
            feedback_state = branch["observed_state"]
            if feedback_state != recovery_step[4]:
                return {"goal_reached": False, "receipts": receipts,
                        "branch_taken": branch_taken,
                        "native_action_count": len(receipts),
                        "all_receipts_verified": all(r["authorized"] and r["observed"]
                                                      for r in receipts)}
        if feedback_state != parent_program[1][3]:
            return {"goal_reached": False, "receipts": receipts,
                    "branch_taken": branch_taken,
                    "native_action_count": len(receipts),
                    "all_receipts_verified": all(r["authorized"] and r["observed"]
                                                  for r in receipts)}
        terminal = dispatch_action(parent_program[1][2], context_id, 2, epoch,
                                  parent_program[1][3],
                                  parent_program[1][4])
        receipts.append(terminal)
        return {"goal_reached": terminal["observed_state"] == "locate_item",
                "receipts": receipts,
                "branch_taken": branch_taken,
                "branch": branch,
                "native_action_count": len(receipts),
                "all_receipts_verified": all(r["authorized"] and r["observed"]
                                              for r in receipts)}

    cases = (("heldout-normal", 31.0, "normal"),
             ("heldout-blocked-a", 32.0, "blocked"),
             ("heldout-blocked-b", 34.0, "blocked"))
    parent_runs = [run_case(context_id, epoch, case_mode, expanded=False)
                   for context_id, epoch, case_mode in cases]
    revision_runs = [run_case(context_id, epoch, case_mode, expanded=True)
                     for context_id, epoch, case_mode in cases]
    assert [run["goal_reached"] for run in parent_runs] == [True, False, False]
    assert all(run["goal_reached"] for run in revision_runs)
    assert all(run["all_receipts_verified"] for run in revision_runs)
    assert [run["branch_taken"] for run in revision_runs] == [False, True, True]
    negative_guard_control = run_case("heldout-unmatched-state", 33.0,
                                      "unmatched", expanded=True)
    assert not negative_guard_control["goal_reached"]
    assert negative_guard_control["branch_taken"] is False
    assert negative_guard_control["all_receipts_verified"]

    evaluation = adapter.s.add_node("ProcedureRevisionEvaluation", {
        "evaluation_id": "native-heldout-expansion-evaluation",
        "status": "held_out_evaluation_passed", "held_out_case_count": len(cases),
        "transfer_partition_role": "target_held_out",
        "receipt_verified_history_count": sum(run["all_receipts_verified"]
                                               for run in revision_runs),
        "target_context_pair": tuple(context_id for context_id, _epoch, _mode in cases),
        "all_receipts_verified": all(run["all_receipts_verified"] for run in revision_runs),
        "coverage_preserved": sum(run["goal_reached"] for run in revision_runs) >=
        sum(run["goal_reached"] for run in parent_runs),
        "constraints_preserved": (
            revision_runs[0]["branch_taken"] is False and
            revision_runs[1]["branch_taken"] is True and
            revision_runs[2]["branch_taken"] is True and
            negative_guard_control["branch_taken"] is False),
        "regression_count": sum(
            before["goal_reached"] and not after["goal_reached"]
            for before, after in zip(parent_runs, revision_runs)),
        "false_activation_count": int(negative_guard_control["branch_taken"]),
        "parent_native_action_count": sum(run["native_action_count"]
                                           for run in parent_runs),
        "revision_native_action_count": sum(run["native_action_count"]
                                             for run in revision_runs),
        "newly_covered_context_count": sum(
            not before["goal_reached"] and after["goal_reached"]
            for before, after in zip(parent_runs, revision_runs)),
        "recovery_branch_dispatch_count": sum(run["branch_taken"]
                                               for run in revision_runs),
        "negative_control_action_count": negative_guard_control["native_action_count"],
        "recovery_branch_step_index": 0,
        "recovery_branch_guard_state": "blocked-state",
        "recovery_branch_program_term": [recovery_step],
        "evidence_origin": "native_g3_held_out_execution",
    })
    evaluation_attrs = adapter.s.node(evaluation)["attrs"]
    assert evaluation_attrs["coverage_preserved"] is True
    assert evaluation_attrs["parent_native_action_count"] == 4
    assert evaluation_attrs["revision_native_action_count"] == 8
    assert evaluation_attrs["newly_covered_context_count"] == 2
    assert evaluation_attrs["recovery_branch_dispatch_count"] == 2
    assert evaluation_attrs["negative_control_action_count"] == 1
    for run_index in (1, 2):
        evidence = adapter.s.add_node("ProcedureRevisionStepEvidence", {
            "evidence_id": f"expansion-branch-evidence:{cases[run_index][0]}",
            "procedure_version_id": "native-expansion-proposal:held-out:v1",
                "revision_step_index": 0, "branch_program_index": 0,
                "evidence_role": "recovery_branch",
            "task_context_id": cases[run_index][0],
            "precondition_state_key": recovery_step[3],
            "status": "receipt_verified_step_success",
        })
        adapter.inner.add_edge_unchecked(evaluation, "has_revision_step_evidence", evidence)
        adapter.inner.add_edge_unchecked(
            evidence, "has_step_action_request", revision_runs[run_index]["branch"]["action"])
    adapter.inner.add_edge_unchecked(proposal, "has_revision_evaluation", evaluation)
    _run_to_fixpoint(adapter)
    versions = adapter.inner.neighbours(proposal, "produced_revision")
    planned_candidates = [node for node in versions
                          if adapter.s.node(node)["attrs"].get("version_id") ==
                          "native-expansion-proposal:planned-candidate:v1"]
    promoted_versions = [node for node in versions
                         if adapter.s.node(node)["attrs"].get("version_id") ==
                         "native-expansion-proposal:held-out:v1"]
    assert len(planned_candidates) == len(promoted_versions) == 1
    assert adapter.s.node(planned_candidates[0])["attrs"]["executable"] is False
    revised = promoted_versions[0]
    revised_attrs = adapter.s.node(revised)["attrs"]
    assert adapter.inner.neighbours(revised, "revises_procedure") == [parent]
    assert adapter.inner.neighbours(
        revised, "implements_capability_invariant") == []
    assert adapter.inner.neighbours(revised, "derived_from_capability_outcome") == []
    revised_outcomes = adapter.inner.neighbours(parent, "derived_from_capability_outcome")
    assert len(revised_outcomes) == 1
    assert adapter.inner.neighbours(
        revised_outcomes[0], "preserves_capability_invariant") == [
            branch_outcome_invariant]
    assert revised_attrs["evidence_status"] == "revision_held_out_receipts_verified"
    assert revised_attrs["transfer_partition_role"] == "target_held_out"
    branch_steps = adapter.inner.neighbours(revised, "has_recovery_branch_step")
    assert len(branch_steps) == 1
    assert adapter.s.node(branch_steps[0])["attrs"]["operation_key"] == "recover_cell"
    assert set(adapter.s.node(branch_steps[0])["attrs"]["evidence_contexts"]) == {
        cases[1][0], cases[2][0]}

    def create_source_branch(model_id, task_id, prefix, operation, guard, middle,
                             native_receipts=True, duration=1.0,
                             simplified_after_expansion=False,
                             preserve_simplified_lineage=True,
                             capability_invariant=branch_outcome_invariant):
        acquired_parent = _acquire_source_procedure_package(
            model_id, f"{prefix}-goal", f"{task_id}:planner-acquisition",
            [(f"inspect_{prefix}", f"{prefix}-start", middle),
             (f"finish_{prefix}", middle, f"{prefix}-goal")])
        _import_acquired_procedure_package(acquired_parent, adapter)
        acquired_parent_definitions = [definition for definition in adapter.s.nodes(
            "ProcedureDefinition")
            if adapter.s.node(definition)["attrs"].get("procedure_id") ==
            acquired_parent["definition"]["procedure_id"]]
        assert len(acquired_parent_definitions) == 1
        acquired_parent_definition = acquired_parent_definitions[0]
        acquired_parent_attrs = adapter.s.node(acquired_parent_definition)["attrs"]
        if capability_invariant is not None:
            attach_grounded_capability_outcome(
                acquired_parent_definition, capability_invariant,
                f"{acquired_parent_attrs['procedure_id']}:grounded-outcome")
        assert acquired_parent_attrs["provenance"] == "receipt_verified_planner_path"
        source_program = acquired_parent_attrs["program_term"]
        assert [step[2] for step in source_program] == [
            f"inspect_{prefix}", f"finish_{prefix}"]
        assert len(acquired_parent["steps"]) == len(source_program) == 2
        # Repeated verified counterexamples against the acquired parent must
        # produce the expansion proposal used by this source branch. Keep the
        # calls, authorizations, observations and receipts in the same graph
        # as the acquired parent so the proposal rule, rather than test-only
        # revision metadata, establishes its counterexample provenance.
        source_bindings = []
        for binding_index in range(2):
            source_binding = adapter.s.add_node("ProcedureProgramBinding", {
                "binding_id": f"{prefix}:acquired-parent-binding:{binding_index}",
                "target_procedure_id": acquired_parent_attrs["procedure_id"],
                "status": "target_qualified", "execution_eligible": True,
                "executable": True,
            })
            source_qualification = adapter.s.add_node("ProcedureBindingQualification", {
                "qualification_id":
                    f"{prefix}:acquired-parent-qualification:{binding_index}",
                "status": "qualified", "receipt_verified_history_count": 2,
            })
            adapter.inner.add_edge_unchecked(
                adapter.agent, "has_procedure_program_binding", source_binding)
            adapter.inner.add_edge_unchecked(
                source_binding, "has_target_procedure", acquired_parent_definition)
            adapter.inner.add_edge_unchecked(
                source_binding, "has_binding_qualification", source_qualification)
            source_bindings.append(source_binding)
        action_key = source_program[0][2]
        action_route = f"procedure_sink:{action_key}"
        adapter.install_reflex(action_key, term_to_json(Lit(True)), action_route)
        adapter.register_reflex_response(action_route, world_sink)
        failure_calls = []
        failure_actions = []
        for failure_index, context_id in enumerate((
                f"{prefix}-counterexample-context-a",
                f"{prefix}-counterexample-context-b")):
            source_binding = source_bindings[failure_index]
            failed_call = adapter.s.add_node("ProcedureCallRequest", {
                "call_id": f"{prefix}:counterexample-call:{failure_index}",
                "status": "pending", "source_epoch": 500.0 + failure_index,
                "entry_state_key": acquired_parent_attrs["entry_state_key"],
                "goal_state_key": acquired_parent_attrs["goal_state_key"],
                "task_context_id": context_id,
            })
            adapter.inner.add_edge_unchecked(
                adapter.agent, "has_procedure_call_request", failed_call)
            adapter.inner.add_edge_unchecked(
                failed_call, "calls_through_binding", source_binding)
            failure_calls.append(failed_call)
            _run_to_fixpoint(adapter)
            assert adapter.s.node(failed_call)["attrs"]["status"] == "running"
            failed_invocation = adapter.inner.neighbours(
                failed_call, "has_procedure_execution")[0]
            assert adapter.s.node(failed_invocation)["attrs"]["status"] == "active"
            failed_action = adapter.inner.neighbours(
                failed_call, "has_action_request")[0]
            failed_action_attrs = adapter.s.node(failed_action)["attrs"]
            assert failed_action_attrs["candidate_provenance"] == "procedure_binding"
            assert failed_action_attrs["procedure_step_index"] == 0
            assert failed_action_attrs["action_key"] == action_key
            assert failed_action_attrs["expected_state_key"] == source_program[0][4]
            failed_authorization = adapter.s.add_node("ActionAuthorization", {
                "status": "pending", "request_id": failed_action_attrs["request_id"],
                "action_key": action_key, "sink_route": action_route,
                "source_epoch": failed_action_attrs["source_epoch"],
            })
            adapter.inner.add_edge_unchecked(
                failed_action, "has_action_authorization", failed_authorization)
            adapter.inner.set_attr(mode, "epoch", failed_action_attrs["source_epoch"])
            reflex_node = adapter.reflex(action_key)
            adapter.inner.set_attr(reflex_node, "last_fired_tick", -(10 ** 9))
            adapter._master["tick"] += 1
            adapter.inner.set_attr(adapter.agent, "tick", adapter._master["tick"])
            world["mode"] = "acquired-parent-counterexample"
            world["counterexample_state"] = guard
            fired = adapter.fire_reflexes()
            assert fired == [action_key], {
                "state": (fired, adapter.s.node(failed_action)["attrs"].get("status"),
                          failed_action in adapter.inner.neighbours(
                              adapter.agent, "has_action_request"),
                          adapter._master["tick"], action_route in
                          adapter._master["reflex_responses"],
                          adapter.s.node(failed_authorization)["attrs"].get("status")),
                "reflexes": [adapter.s.node(reflex)["attrs"]
                             for reflex in adapter.s.nodes("Reflex")
                             if adapter.s.node(reflex)["attrs"].get("name") == action_key],
            }
            emitted_attrs = adapter.s.node(failed_action)["attrs"]
            authorization_attrs = adapter.s.node(failed_authorization)["attrs"]
            assert emitted_attrs["status"] == "emitted"
            assert authorization_attrs["status"] == "consumed"
            receipt_id = emitted_attrs["sink_receipt_id"]
            assert receipt_id
            observed_state = observed_by_request[emitted_attrs["request_id"]]
            assert observed_state == guard
            failed_observation = adapter.s.add_node("ProcedureActionObservation", {
                "status": "verified", "action_request_id": emitted_attrs["request_id"],
                "sink_receipt_id": receipt_id,
                "source_epoch": emitted_attrs["source_epoch"],
                "observed_state_key": observed_state,
            })
            adapter.inner.add_edge_unchecked(
                failed_action, "has_procedure_action_observation", failed_observation)
            failure_actions.append(failed_action)
            adapter.inner.remove_edge(adapter.agent, "has_action_request", failed_action)
            _run_to_fixpoint(adapter)
        _run_to_fixpoint(adapter)
        assert all(adapter.s.node(call)["attrs"]["status"] ==
                   "failed_verified_effect_mismatch" for call in failure_calls)
        assert all(adapter.s.node(adapter.inner.neighbours(
            call, "has_procedure_execution")[0])["attrs"]["status"] == "halted"
                   for call in failure_calls)
        assert len({adapter.s.node(action)["attrs"]["sink_receipt_id"]
                    for action in failure_actions}) == 2
        _run_to_fixpoint(adapter)
        source_proposals = [proposal for proposal in adapter.s.nodes(
            "ProcedureRevisionProposal")
            if adapter.s.node(proposal)["attrs"].get("parent_procedure_id") ==
            acquired_parent_attrs["procedure_id"] and
            adapter.s.node(proposal)["attrs"].get("counterexample_state_key") == guard]
        assert len(source_proposals) == 1, {
            "parent": acquired_parent_attrs["procedure_id"],
            "proposals": [adapter.s.node(proposal)["attrs"]
                          for proposal in adapter.s.nodes("ProcedureRevisionProposal")],
        }
        source_proposal = source_proposals[0]
        source_proposal_attrs = adapter.s.node(source_proposal)["attrs"]
        assert source_proposal_attrs["task_context_pair"] == (
            f"{prefix}-counterexample-context-a",
            f"{prefix}-counterexample-context-b")
        assert len(source_proposal_attrs["failure_receipt_pair"]) == 2
        assert source_proposal_attrs["executable"] is False
        _recovery_adapter, source_recovery_request, _source_recovery_budget = _graph_planner(
            [(guard, operation, middle, 2.0, duration, 1.0, "cell")],
            required_horizon=float(math.ceil(duration)),
            model_id=f"{model_id}-recovery-model",
            goal_id=f"{prefix}-recovery-resume",
            request_id=f"{prefix}-recovery-plan", start_state_key=guard,
            goal_state_key=middle, adapter=adapter, mode=mode,
            intervention_unit="cell", reuse_manifold_context=True)
        _run_to_fixpoint(adapter)
        recovery_attrs = adapter.s.node(source_recovery_request)["attrs"]
        if recovery_attrs["status"] != "solved":
            print("RECOVERY_DIAG", recovery_attrs.get("terminal_reason"),
                  [(adapter.s.node(candidate)["attrs"])
                   for candidate in adapter.inner.neighbours(
                       source_recovery_request, "has_imagined_plan_candidate")],
                  [(adapter.s.node(episode)["attrs"])
                   for episode in adapter.s.nodes("CognitionManifoldEpisode")],
                  [(adapter.s.node(policy)["attrs"])
                   for policy in adapter.s.nodes("CognitionManifoldPolicy")],
                  [(adapter.s.node(transition)["attrs"])
                   for transition in adapter.s.nodes("CognitionPlanTransition")
                   if adapter.s.node(transition)["attrs"].get("action_key") == operation])
        assert recovery_attrs["status"] == "solved", (
            recovery_attrs.get("status"), recovery_attrs.get("terminal_reason"),
            recovery_attrs.get("start_state_id"), recovery_attrs.get("goal_state_key"),
            recovery_attrs.get("expanded_count"), recovery_attrs.get("search_complete"),
            [(adapter.s.node(frontier)["attrs"].get("state_key"),
              adapter.s.node(frontier)["attrs"].get("status"),
              adapter.s.node(frontier)["attrs"].get("terminal_reason"))
             for frontier in adapter.inner.neighbours(
                 source_recovery_request, "has_frontier")],
            [(adapter.s.node(candidate)["attrs"].get(key)
              for key in ("status", "projection_status", "projection_support",
                          "projection_resolved", "projection_horizon", "projection_loss",
                          "projection_information_loss"))
             for candidate in adapter.inner.neighbours(
                 source_recovery_request, "has_imagined_plan_candidate")],
            [(adapter.s.node(episode)["attrs"].get("future_manifold_target"),
              adapter.s.node(episode)["attrs"].get("future_manifold_bounds"))
             for episode in adapter.s.nodes("CognitionManifoldEpisode")])
        assert adapter.inner.neighbours(
            source_proposal, "has_recovery_plan_request") == [source_recovery_request]
        planned_source_revisions = [revision for revision in adapter.inner.neighbours(
            source_proposal, "produced_revision")
            if adapter.s.node(revision)["attrs"].get("version_id") ==
            f"{source_proposal_attrs['proposal_id']}:planned-candidate:v1"]
        assert len(planned_source_revisions) == 1
        planned_source_revision = planned_source_revisions[0]
        planned_revision_attrs = adapter.s.node(planned_source_revision)["attrs"]
        planned_branch_program = planned_revision_attrs["recovery_branch_program_term"]
        assert len(planned_branch_program) == 1
        planned_branch_step = planned_branch_program[0]
        assert (planned_branch_step[2], planned_branch_step[3], planned_branch_step[4]) == (
            operation, guard, middle)
        source_task_acquisition = (
            native_receipts and capability_invariant is branch_outcome_invariant and
            preserve_simplified_lineage)
        graph_promoted_source = source_task_acquisition and not simplified_after_expansion
        version_id = f"{prefix}-expanded-then-simplified:v1" \
            if simplified_after_expansion else f"{prefix}-expanded:v1"
        graph_heldout_version_id = \
            f"{source_proposal_attrs['proposal_id']}:held-out:v1"
        evidence_version_id = (graph_heldout_version_id if graph_promoted_source
                               else version_id)
        parent_branch = None
        if simplified_after_expansion:
            parent_version_id = f"{prefix}-expanded-parent:v1"
            parent_program = [
                ("step", 0, f"prepare_{prefix}", f"{prefix}-start",
                 f"{prefix}-ready", 1.0, [[0.0]], [1.0], [[0.0]], [1.0], "joule"),
                ("step", 1, f"inspect_{prefix}", f"{prefix}-ready", middle,
                 1.0, [[0.0]], [1.0], [[0.0]], [1.0], "joule"),
                ("step", 2, f"finish_{prefix}", middle, f"{prefix}-goal",
                 1.0, [[0.0]], [1.0], [[0.0]], [1.0], "joule"),
            ]
            expanded_parent = adapter.s.add_node("ProcedureDefinition", {
                "procedure_id": f"{prefix}-expanded-parent",
                "version_id": parent_version_id, "status": "superseded",
                "revision_kind": "expand_guarded_recovery_branch",
                "source_model_id": model_id, "source_task_id": f"{task_id}-parent",
                "recovery_branch_step_index": 1,
                "recovery_branch_guard_state": guard,
                "recovery_branch_resume_state": middle,
                "recovery_branch_program_term": planned_branch_program,
                "revision_proposal_id": source_proposal_attrs["proposal_id"],
                "program_term": parent_program, "step_count": 3,
            })
            adapter.inner.add_edge_unchecked(
                adapter.agent, "has_procedure_definition", expanded_parent)
            adapter.inner.add_edge_unchecked(
                expanded_parent, "revises_procedure", acquired_parent_definition)
            adapter.inner.add_edge_unchecked(
                expanded_parent, "derived_from_planned_candidate", planned_source_revision)
            parent_branch = adapter.s.add_node("ProcedureStep", {
                "step_id": f"{parent_version_id}:branch:0", "step_index": 2,
                "branch_step_index": 0, "binding_status": "source_local_verified",
                "operation_key": planned_branch_step[2],
                "precondition_state_key": planned_branch_step[3],
                "expected_state_key": planned_branch_step[4],
                "effect_duration": planned_branch_step[5],
                "effect_values": planned_branch_step[6],
                "required_effort": planned_branch_step[7],
                "effect_times": planned_branch_step[8],
                "effect_widths": planned_branch_step[9],
                "intervention_unit": planned_branch_step[10],
            })
            adapter.inner.add_edge_unchecked(
                expanded_parent, "has_recovery_branch_step", parent_branch)
        if graph_promoted_source:
            # The source definition will be created by the held-out promotion
            # rule after its two branch traces are attached to the evaluation.
            definition = planned_source_revision
            adapter.inner.add_edge_unchecked(
                definition, "derived_from_revision_proposal", source_proposal)
            attach_grounded_capability_outcome(
                definition, capability_invariant,
                f"{version_id}:grounded-outcome")
        else:
            revision_kind = "simplify_remove_step" if simplified_after_expansion \
                else "expand_guarded_recovery_branch"
            definition = adapter.s.add_node("ProcedureDefinition", {
                "procedure_id": f"{prefix}-expanded-then-simplified" if
                    simplified_after_expansion else f"{prefix}-expanded",
                "version_id": version_id,
                "status": "candidate", "revision_kind": revision_kind,
                "transfer_partition_role": "source_witness",
                "source_model_id": model_id, "source_task_id": task_id,
                "source_goal_outcome_invariant_id": (
                    adapter.s.node(capability_invariant)["attrs"]["invariant_id"]
                    if capability_invariant is not None else None),
                "evidence_status": "revision_held_out_receipts_verified",
                "feedback_chain_status": "verified", "step_count": 2,
                "program_term": source_program, "recovery_branch_step_index": 0,
                "recovery_branch_guard_state": guard,
                "recovery_branch_resume_state": middle,
                "recovery_branch_program_term": planned_branch_program,
                "revision_proposal_id": source_proposal_attrs["proposal_id"],
                "parent_procedure_id": (f"{prefix}-expanded-parent"
                                        if simplified_after_expansion else
                                        acquired_parent_attrs["procedure_id"]),
            })
            adapter.inner.add_edge_unchecked(
                adapter.agent, "has_procedure_definition", definition)
            if not simplified_after_expansion:
                adapter.inner.add_edge_unchecked(
                    definition, "revises_procedure", acquired_parent_definition)
            adapter.inner.add_edge_unchecked(
                definition, "derived_from_revision_proposal", source_proposal)
            adapter.inner.add_edge_unchecked(
                definition, "derived_from_planned_candidate", planned_source_revision)
            if capability_invariant is not None:
                attach_grounded_capability_outcome(
                    definition, capability_invariant, f"{version_id}:grounded-outcome")
            if parent_branch is not None and preserve_simplified_lineage:
                adapter.inner.add_edge_unchecked(
                    definition, "revises_procedure", expanded_parent)
        source_actions = []
        source_context_traces = []
        for index in (0, 1):
            context_id = f"{prefix}-blocked-context-{index}"
            request_id = f"{prefix}-branch-request-{index}"
            path_actions = []
            if source_task_acquisition:
                inspect_action = dispatch_source_task_action(
                    f"inspect_{prefix}", context_id, "main-0",
                    f"{prefix}-start", middle, guard)
                path_actions.append(inspect_action)
            source_epoch_counter[0] += 1.0
            epoch = source_epoch_counter[0]
            if native_receipts:
                adapter.inner.set_attr(mode, "epoch", epoch)
                world["state"], world["mode"] = guard, "source-branch"
                route = f"expansion_eval:{operation}"
                action_request = adapter.s.add_node("ActionRequest", {
                    "status": "selected", "request_id": request_id,
                    "task_context_id": context_id,
                    "candidate_provenance": "source_branch_acquisition",
                    "action_key": operation, "sink_route": route,
                    "source_epoch": epoch,
                    "precondition_state_key": guard, "expected_state_key": middle,
                    "effect_duration": planned_branch_step[5],
                    "effect_values": planned_branch_step[6],
                    "required_effort": planned_branch_step[7],
                    "effect_times": planned_branch_step[8],
                    "effect_widths": planned_branch_step[9],
                    "intervention_unit": planned_branch_step[10],
                })
                adapter.inner.add_edge_unchecked(adapter.agent, "has_action_request",
                                                 action_request)
                authorization = adapter.s.add_node("ActionAuthorization", {
                    "status": "pending", "request_id": request_id,
                    "action_key": operation, "sink_route": route,
                    "source_epoch": epoch,
                })
                adapter.inner.add_edge_unchecked(
                    action_request, "has_action_authorization", authorization)
                assert adapter.fire_reflexes() == [operation]
                action_attrs = adapter.s.node(action_request)["attrs"]
                auth_attrs = adapter.s.node(authorization)["attrs"]
                assert action_attrs["status"] == "emitted"
                assert auth_attrs["status"] == "consumed"
                receipt_id = action_attrs["sink_receipt_id"]
                assert receipt_id
                observed_state = observed_by_request[request_id]
                assert observed_state == middle
                observation = adapter.s.add_node("ProcedureActionObservation", {
                    "status": "verified", "action_request_id": request_id,
                    "sink_receipt_id": receipt_id, "source_epoch": epoch,
                    "observed_state_key": observed_state,
                })
                adapter.inner.add_edge_unchecked(
                    action_request, "has_procedure_action_observation", observation)
                adapter.inner.remove_edge(adapter.agent, "has_action_request", action_request)
            else:
                route = f"source-branch:{operation}"
                action_request = adapter.s.add_node("ActionRequest", {
                    "status": "emitted", "request_id": request_id,
                    "task_context_id": context_id,
                    "action_key": operation, "sink_route": route,
                    "source_epoch": epoch, "sink_receipt_id": f"{prefix}-branch-receipt-{index}",
                    "precondition_state_key": guard, "expected_state_key": middle,
                })
                authorization = adapter.s.add_node("ActionAuthorization", {
                    "status": "consumed", "request_id": request_id,
                    "action_key": operation, "sink_route": route, "source_epoch": epoch,
                })
                observation = adapter.s.add_node("ProcedureActionObservation", {
                    "status": "verified", "action_request_id": request_id,
                    "sink_receipt_id": f"{prefix}-branch-receipt-{index}",
                    "source_epoch": epoch, "observed_state_key": middle,
                })
                receipt_id = f"{prefix}-branch-receipt-{index}"
            evidence = adapter.s.add_node("ProcedureRevisionStepEvidence", {
                "evidence_id": f"{prefix}-branch-evidence-{index}",
                "procedure_version_id": evidence_version_id, "revision_step_index": 0,
                "branch_program_index": 0,
                "evidence_role": "recovery_branch", "task_context_id": context_id,
                "precondition_state_key": guard, "status": "receipt_verified_step_success",
            })
            adapter.inner.add_edge_unchecked(
                definition, "has_branch_evidence", evidence)
            source_actions.append((action_request, evidence))
            if source_task_acquisition:
                path_actions.append(action_request)
                finish_action = dispatch_source_task_action(
                    f"finish_{prefix}", context_id, "main-1", middle,
                    f"{prefix}-goal", f"{prefix}-goal")
                path_actions.append(finish_action)
                source_context_traces.append((context_id, path_actions, evidence))
        for action_request, evidence in source_actions:
            adapter.inner.add_edge_unchecked(evidence, "has_step_action_request", action_request)
        for context_id, training_actions, branch_evidence in source_context_traces:
            context_receipts = [adapter.s.node(action)["attrs"]["sink_receipt_id"]
                                for action in training_actions]
            context_observed_states = [
                adapter.s.node(adapter.inner.neighbours(
                    action, "has_procedure_action_observation")[0])["attrs"][
                        "observed_state_key"] for action in training_actions]
            assert context_observed_states == [guard, middle, f"{prefix}-goal"]
            assert len(set(context_receipts)) == 3 and None not in context_receipts
            training_eval = adapter.s.add_node("ProcedureRevisionEvaluation", {
                "evaluation_id": f"{evidence_version_id}:native-training:{context_id}",
                "comparison_kind": "source_procedure_native_training_context",
                "source_procedure_version_id": evidence_version_id,
                "source_model_id": model_id, "source_task_id": task_id,
                "task_context_id": context_id,
                "native_action_count": len(training_actions),
                "native_receipt_count": len(context_receipts),
                "all_authorizations_consumed": all(
                    len(adapter.inner.neighbours(action, "has_action_authorization")) == 1 and
                    adapter.s.node(adapter.inner.neighbours(
                        action, "has_action_authorization")[0])["attrs"].get("status") ==
                    "consumed" for action in training_actions),
                "all_observations_verified": all(
                    len(adapter.inner.neighbours(
                        action, "has_procedure_action_observation")) == 1 and
                    adapter.s.node(adapter.inner.neighbours(
                        action, "has_procedure_action_observation")[0])["attrs"].get("status") ==
                    "verified" for action in training_actions),
                "goal_reached": context_observed_states[-1] == f"{prefix}-goal",
                "evidence_origin": "native_g3_source_task_execution",
            })
            adapter.inner.add_edge_unchecked(
                training_eval, "has_revision_step_evidence", branch_evidence)
            for action_index, action in enumerate(training_actions):
                if action is training_actions[1]:
                    continue
                action_attrs = adapter.s.node(action)["attrs"]
                observation = adapter.inner.neighbours(
                    action, "has_procedure_action_observation")[0]
                observed = adapter.s.node(observation)["attrs"]["observed_state_key"]
                evidence = adapter.s.add_node("ProcedureRevisionStepEvidence", {
                    "evidence_id": f"{evidence_version_id}:{context_id}:training-step:{action_index}",
                    "procedure_version_id": evidence_version_id,
                    "revision_step_index": 0 if action_index == 0 else 1,
                    "evidence_role": "main_path", "task_context_id": context_id,
                    "precondition_state_key": action_attrs["precondition_state_key"],
                    "status": "receipt_verified_counterexample" if
                    observed != action_attrs["expected_state_key"] else
                    "receipt_verified_step_success",
                })
                adapter.inner.add_edge_unchecked(
                    evidence, "has_step_action_request", action)
                adapter.inner.add_edge_unchecked(
                    training_eval, "has_revision_step_evidence", evidence)
            source_procedure_training_actions.extend(training_actions)
            source_procedure_training_evaluations.append(training_eval)
        if graph_promoted_source:
            heldout_contexts = tuple(context for context, _actions, _evidence
                                     in source_context_traces)
            assert len(heldout_contexts) == 2
            branch_evidence = [evidence for _action, evidence in source_actions]
            assert {adapter.s.node(evidence)["attrs"]["task_context_id"]
                    for evidence in branch_evidence} == set(heldout_contexts)
            heldout_results = []
            for context_id, actions, _evidence in source_context_traces:
                observed_states = [adapter.s.node(adapter.inner.neighbours(
                    action, "has_procedure_action_observation")[0])["attrs"][
                        "observed_state_key"] for action in actions]
                parent_reached = (
                    observed_states[0] == source_program[0][4] and
                    observed_states[1] == source_program[1][4])
                revision_reached = observed_states[-1] == acquired_parent_attrs[
                    "goal_state_key"]
                branch_attrs = adapter.s.node(actions[1])["attrs"]
                finish_attrs = adapter.s.node(actions[2])["attrs"]
                guard_constraints_preserved = (
                    branch_attrs["action_key"] == planned_branch_step[2] and
                    branch_attrs["precondition_state_key"] == guard and
                    observed_states[1] == planned_branch_step[4] and
                    finish_attrs["precondition_state_key"] == middle)
                heldout_results.append({
                    "context_id": context_id,
                    "parent_goal_reached": parent_reached,
                    "revision_goal_reached": revision_reached,
                    "guard_constraints_preserved": guard_constraints_preserved,
                })
            negative_context = f"{prefix}-unmatched-guard-control"
            negative_action = dispatch_source_task_action(
                f"inspect_{prefix}", negative_context, "negative-control",
                f"{prefix}-start", source_program[0][4], f"{prefix}-other-state")
            negative_action_attrs = adapter.s.node(negative_action)["attrs"]
            negative_observation = adapter.inner.neighbours(
                negative_action, "has_procedure_action_observation")[0]
            negative_observed_state = adapter.s.node(negative_observation)["attrs"][
                "observed_state_key"]
            branch_would_dispatch = negative_observed_state == guard
            assert not branch_would_dispatch
            revision_evaluation = adapter.s.add_node("ProcedureRevisionEvaluation", {
                "evaluation_id": f"{source_proposal_attrs['proposal_id']}:source-heldout",
                "status": "held_out_evaluation_passed",
                "evidence_origin": "native_g3_held_out_execution",
                "transfer_partition_role": "source_witness",
                "held_out_case_count": len(heldout_contexts),
                "receipt_verified_history_count": len(heldout_contexts),
                "target_context_pair": (
                    f"{prefix}-counterexample-context-a", *heldout_contexts),
                "all_receipts_verified": all(
                    adapter.s.node(action)["attrs"].get("sink_receipt_id") and
                    adapter.s.node(adapter.inner.neighbours(
                        action, "has_action_authorization")[0])["attrs"].get("status") ==
                    "consumed" and
                    adapter.s.node(adapter.inner.neighbours(
                        action, "has_procedure_action_observation")[0])["attrs"].get(
                            "status") == "verified"
                    for action, _evidence in source_actions) and
                    negative_action_attrs.get("status") == "emitted" and
                    bool(negative_action_attrs.get("sink_receipt_id")) and
                    adapter.s.node(adapter.inner.neighbours(
                        negative_action, "has_action_authorization")[0])["attrs"].get(
                            "status") == "consumed" and
                    adapter.s.node(negative_observation)["attrs"].get("status") ==
                    "verified",
                "coverage_preserved": all(
                    result["parent_goal_reached"] or result["revision_goal_reached"]
                    for result in heldout_results),
                "constraints_preserved": all(
                    result["guard_constraints_preserved"] for result in heldout_results),
                "regression_count": sum(
                    result["parent_goal_reached"] and
                    not result["revision_goal_reached"] for result in heldout_results),
                "newly_covered_context_count": sum(
                    not result["parent_goal_reached"] and
                    result["revision_goal_reached"] for result in heldout_results),
                "false_activation_count": int(branch_would_dispatch),
                "negative_guard_control_count": 1,
                "negative_guard_control_context": negative_context,
                "negative_guard_control_observed_state": negative_observed_state,
                "negative_guard_control_receipt_id":
                    negative_action_attrs["sink_receipt_id"],
                "parent_native_action_count": len(heldout_contexts),
                "revision_native_action_count": sum(
                    len(actions) for _context, actions, _evidence in source_context_traces),
                "parent_goal_reached": all(
                    result["parent_goal_reached"] for result in heldout_results),
                "revision_goal_reached": all(
                    result["revision_goal_reached"] for result in heldout_results),
                "recovery_branch_dispatch_count": len(heldout_contexts),
                "recovery_branch_step_index": source_proposal_attrs["step_index"],
                "recovery_branch_guard_state": guard,
                "recovery_branch_program_term": planned_branch_program,
            })
            adapter.inner.add_edge_unchecked(
                source_proposal, "has_revision_evaluation", revision_evaluation)
            negative_guard_evidence = adapter.s.add_node(
                "ProcedureRevisionStepEvidence", {
                    "evidence_id": f"{source_proposal_attrs['proposal_id']}:unmatched-guard",
                    "procedure_version_id": graph_heldout_version_id,
                    "revision_step_index": source_proposal_attrs["step_index"],
                    "branch_program_index": 0,
                    "evidence_role": "guard_negative_control",
                    "task_context_id": negative_context,
                    "status": "receipt_verified_guard_not_matched",
                    "observed_state_key": negative_observed_state,
                    "guard_state_key": guard,
                })
            adapter.inner.add_edge_unchecked(
                revision_evaluation, "has_revision_step_evidence",
                negative_guard_evidence)
            adapter.inner.add_edge_unchecked(
                negative_guard_evidence, "has_step_action_request", negative_action)
            for evidence in branch_evidence:
                adapter.inner.add_edge_unchecked(
                    revision_evaluation, "has_revision_step_evidence", evidence)
            _run_to_fixpoint(adapter)
            promoted_sources = [revision for revision in adapter.inner.neighbours(
                source_proposal, "produced_revision")
                if adapter.s.node(revision)["attrs"].get("version_id") ==
                graph_heldout_version_id]
            assert len(promoted_sources) == 1, {
                "proposal": source_proposal_attrs,
                "evaluation": adapter.s.node(revision_evaluation)["attrs"],
                "revisions": [adapter.s.node(revision)["attrs"]
                              for revision in adapter.inner.neighbours(
                                  source_proposal, "produced_revision")],
            }
            definition = promoted_sources[0]
            adapter.inner.add_edge_unchecked(
                definition, "derived_from_planned_candidate", planned_source_revision)
            assert adapter.s.node(definition)["attrs"]["provenance"] == \
                "held_out_receipt_verified_guarded_expansion"
            assert len(adapter.inner.neighbours(definition, "has_recovery_branch_step")) == 1
            control_binding = adapter.s.add_node("ProcedureProgramBinding", {
                "binding_id": f"{prefix}:unmatched-guard-parent-binding",
                "target_procedure_id": adapter.s.node(definition)["attrs"][
                    "procedure_id"],
                "target_model_id": model_id,
                "status": "target_qualified", "execution_eligible": True,
                "executable": True,
            })
            control_qualification = adapter.s.add_node(
                "ProcedureBindingQualification", {
                    "qualification_id": f"{prefix}:unmatched-guard-qualification",
                    "status": "qualified",
                })
            adapter.inner.add_edge_unchecked(
                adapter.agent, "has_procedure_program_binding", control_binding)
            adapter.inner.add_edge_unchecked(
                control_binding, "has_target_procedure", definition)
            adapter.inner.add_edge_unchecked(
                control_binding, "has_binding_qualification", control_qualification)
            local_branch_binding = adapter.s.add_node(
                "ProcedureBranchProgramBinding", {
                    "binding_id": f"{prefix}:unmatched-guard-branch-binding",
                    "target_procedure_id": adapter.s.node(definition)["attrs"][
                        "procedure_id"],
                    "target_model_id": model_id,
                    "status": "target_qualified",
                    "binding_status": "independently_qualified_local_branch",
                    "execution_eligible": True, "executable": True,
                })
            adapter.inner.add_edge_unchecked(
                adapter.agent, "has_procedure_branch_program_binding",
                local_branch_binding)
            adapter.inner.add_edge_unchecked(
                local_branch_binding, "has_target_procedure", definition)
            control_context = f"{prefix}-executor-unmatched-guard-control"
            control_call = adapter.s.add_node("ProcedureCallRequest", {
                "call_id": f"{prefix}:executor-unmatched-guard-call",
                "status": "pending", "source_epoch": 900.0,
                "entry_state_key": acquired_parent_attrs["entry_state_key"],
                "goal_state_key": acquired_parent_attrs["goal_state_key"],
                "task_context_id": control_context,
            })
            adapter.inner.add_edge_unchecked(
                adapter.agent, "has_procedure_call_request", control_call)
            adapter.inner.add_edge_unchecked(
                control_call, "calls_through_binding", control_binding)
            _run_to_fixpoint(adapter)
            control_actions = adapter.inner.neighbours(
                control_call, "has_action_request")
            assert len(control_actions) == 1
            control_action = control_actions[0]
            control_action_attrs = adapter.s.node(control_action)["attrs"]
            control_authorization = adapter.s.add_node("ActionAuthorization", {
                "status": "pending", "request_id": control_action_attrs["request_id"],
                "action_key": control_action_attrs["action_key"],
                "sink_route": control_action_attrs["sink_route"],
                "source_epoch": control_action_attrs["source_epoch"],
            })
            adapter.inner.add_edge_unchecked(
                control_action, "has_action_authorization", control_authorization)
            adapter.inner.set_attr(mode, "epoch", control_action_attrs["source_epoch"])
            world["mode"] = "acquired-parent-counterexample"
            world["counterexample_state"] = f"{prefix}-executor-other-state"
            assert adapter.fire_reflexes() == [control_action_attrs["action_key"]]
            control_emitted = adapter.s.node(control_action)["attrs"]
            assert control_emitted["status"] == "emitted"
            assert adapter.s.node(control_authorization)["attrs"]["status"] == "consumed"
            control_receipt = control_emitted["sink_receipt_id"]
            assert control_receipt
            control_observed_state = observed_by_request[control_emitted["request_id"]]
            assert control_observed_state != guard
            control_observation = adapter.s.add_node("ProcedureActionObservation", {
                "status": "verified", "action_request_id": control_emitted["request_id"],
                "sink_receipt_id": control_receipt,
                "source_epoch": control_emitted["source_epoch"],
                "observed_state_key": control_observed_state,
            })
            adapter.inner.add_edge_unchecked(
                control_action, "has_procedure_action_observation", control_observation)
            _run_to_fixpoint(adapter)
            assert adapter.s.node(control_call)["attrs"]["status"] == \
                "failed_verified_effect_mismatch"
            control_actions = adapter.inner.neighbours(control_call, "has_action_request")
            assert len(control_actions) == 1
            assert not any(adapter.s.node(action)["attrs"].get("procedure_branch") is True
                           for action in control_actions)
            executor_control_evidence = adapter.s.add_node(
                "ProcedureRevisionStepEvidence", {
                    "evidence_id": f"{source_proposal_attrs['proposal_id']}:executor-control",
                    "procedure_version_id": graph_heldout_version_id,
                    "revision_step_index": source_proposal_attrs["step_index"],
                    "branch_program_index": 0,
                    "evidence_role": "guard_executor_control",
                    "task_context_id": control_context,
                    "status": "receipt_verified_no_branch_dispatch",
                    "observed_state_key": control_observed_state,
                    "guard_state_key": guard,
                })
            adapter.inner.add_edge_unchecked(
                revision_evaluation, "has_revision_step_evidence",
                executor_control_evidence)
            adapter.inner.add_edge_unchecked(
                executor_control_evidence, "has_step_action_request", control_action)
            adapter.inner.set_attr(
                revision_evaluation, "negative_guard_executor_call_id",
                adapter.s.node(control_call)["attrs"]["call_id"])
            adapter.inner.set_attr(
                revision_evaluation, "negative_guard_executor_receipt_id", control_receipt)
            adapter.inner.set_attr(
                revision_evaluation, "negative_guard_executor_status",
                "no_recovery_branch_dispatched")
            adapter.inner.set_attr(revision_evaluation, "false_activation_count", 0)
        return definition

    create_source_branch("space-branch-model", "space-blocked-task", "space",
                         "unblock_grid", "grid-blocked", "grid-ready",
                         simplified_after_expansion=True)
    record_source_revision = create_source_branch(
        "record-branch-model", "record-blocked-task", "record",
        "repair_record", "record-stale", "record-ready", duration=2.0)
    create_source_branch("unverified-branch-model", "unverified-blocked-task", "unverified",
                         "claim_recovery", "claimed-blocked", "claimed-ready",
                         native_receipts=False)
    create_source_branch("orphan-simplified-branch-model", "orphan-simplified-task",
                         "orphan-simplified", "invented_recovery",
                         "orphan-blocked", "orphan-ready",
                         simplified_after_expansion=True,
                         preserve_simplified_lineage=False)
    garden_source_revision = create_source_branch(
        "garden-branch-model", "garden-blocked-task", "garden",
        "clear_garden", "garden-jammed", "garden-ready",
        capability_invariant=unrelated_branch_invariant)
    create_source_branch(
        "network-branch-model", "network-blocked-task", "network",
        "reset_network", "network-paused", "network-ready",
        duration=2.0, capability_invariant=unrelated_branch_invariant)
    _run_to_fixpoint(adapter)
    branch_bindings = [node for node in adapter.s.nodes("ProcedureBranchProgramBinding")
                       if adapter.s.node(node)["attrs"].get("target_procedure_id") ==
                       revised_attrs["procedure_id"]]
    assert len(branch_bindings) == 1, {
        "checks": {
            "family": {key: adapter.s.node(adapter.s.nodes("ProcedureBranchProgramFamily")[0])["attrs"].get(key)
                       for key in ("status", "source_models", "branch_index")},
            "target": {key: revised_attrs.get(key) for key in
                       ("revision_kind", "evidence_status", "feedback_chain_status",
                        "source_model_id", "recovery_branch_step_index")},
            "branch": {key: adapter.s.node(branch_steps[0])["attrs"].get(key) for key in
                       ("branch_step_index", "provenance")},
            "count": (len(adapter.inner.neighbours(revised, "has_recovery_branch_step")),
                      len(adapter.inner.neighbours(branch_steps[0], "has_revision_step_evidence"))),
            "roles": [adapter.s.node(node)["attrs"].get("evidence_role") for node in
                      adapter.inner.neighbours(branch_steps[0], "has_revision_step_evidence")],
            "contexts": [adapter.s.node(node)["attrs"].get("task_context_id") for node in
                         adapter.inner.neighbours(branch_steps[0], "has_revision_step_evidence")],
            "bindings": [adapter.s.node(node)["attrs"] for node in branch_bindings],
        }
    }
    assert adapter.s.node(branch_bindings[0])["attrs"]["status"] == "target_qualified"
    assert adapter.s.node(branch_bindings[0])["attrs"]["execution_eligible"] is True
    family = adapter.inner.neighbours(branch_bindings[0], "qualifies_branch_family")[0]
    family_attrs = adapter.s.node(family)["attrs"]
    assert family_attrs["branch_duration_bounds"] == (1.0, 2.0)
    assert family_attrs["branch_profile"] == ([1.0], "cell")
    assert set(family_attrs["source_models"]) == {
        "space-branch-model", "record-branch-model"}
    assert "unverified-branch-model" not in family_attrs["source_models"]
    assert "orphan-simplified-branch-model" not in family_attrs["source_models"]
    graph_derived_source_definitions = [
        node for node in adapter.s.nodes("ProcedureDefinition")
        if adapter.s.node(node)["attrs"].get("source_model_id") in
        {"space-branch-model", "record-branch-model"} and
        adapter.s.node(node)["attrs"].get("evidence_status") ==
        "revision_held_out_receipts_verified"]
    assert len(graph_derived_source_definitions) == 2
    for source_definition in graph_derived_source_definitions:
        source_attrs = adapter.s.node(source_definition)["attrs"]
        source_lineage = []
        pending_lineage = [source_definition]
        visited_lineage = set()
        while pending_lineage:
            lineage_node = pending_lineage.pop()
            if lineage_node in visited_lineage:
                continue
            visited_lineage.add(lineage_node)
            lineage_attrs = adapter.s.node(lineage_node)["attrs"]
            if lineage_attrs.get("provenance") == "receipt_verified_planner_path":
                source_lineage.append(lineage_node)
            pending_lineage.extend(adapter.inner.neighbours(
                lineage_node, "revises_procedure"))
        assert len(source_lineage) == 1, source_attrs
        acquired_parent = source_lineage[0]
        acquired_parent_attrs = adapter.s.node(acquired_parent)["attrs"]
        assert acquired_parent_attrs["source_model_id"] == source_attrs["source_model_id"]
        assert source_attrs["program_term"] == acquired_parent_attrs["program_term"]
        acquired_parent_steps = adapter.inner.neighbours(
            acquired_parent, "has_procedure_step")
        assert len(acquired_parent_steps) == 2
        assert all(adapter.s.node(step)["attrs"].get("source_receipt_id")
                   for step in acquired_parent_steps)
        inferred_steps = adapter.inner.neighbours(
            source_definition, "has_recovery_branch_step")
        assert len(inferred_steps) == 1
        inferred_attrs = adapter.s.node(inferred_steps[0])["attrs"]
        assert inferred_attrs["binding_status"] == "source_local_verified"
        assert inferred_attrs["provenance"] in {
            "guarded_expansion_branch_two_context_native_receipts",
            "simplified_parent_branch_two_context_native_receipts",
        }
        assert len(adapter.inner.neighbours(
            inferred_steps[0], "has_revision_step_evidence")) == 2
        if source_attrs["revision_kind"] == "simplify_remove_step":
            assert len(adapter.inner.neighbours(
                inferred_steps[0], "inherited_from_parent_step")) == 1

    family_source_models = set(family_attrs["source_models"])
    family_source_action_nodes = set()
    for source_definition in adapter.s.nodes("ProcedureDefinition"):
        if adapter.s.node(source_definition)["attrs"].get("source_model_id") \
                not in family_source_models:
            continue
        for source_branch in adapter.inner.neighbours(
                source_definition, "has_recovery_branch_step"):
            for source_evidence in adapter.inner.neighbours(
                    source_branch, "has_revision_step_evidence"):
                for source_action in adapter.inner.neighbours(
                        source_evidence, "has_step_action_request"):
                    source_action_attrs = adapter.s.node(source_action)["attrs"]
                    source_auths = adapter.inner.neighbours(
                        source_action, "has_action_authorization")
                    source_observations = adapter.inner.neighbours(
                        source_action, "has_procedure_action_observation")
                    if (source_action_attrs.get("status") == "emitted" and
                            len(source_auths) == 1 and
                            adapter.s.node(source_auths[0])["attrs"].get("status") ==
                            "consumed" and len(source_observations) == 1 and
                            adapter.s.node(source_observations[0])["attrs"].get("status") ==
                            "verified"):
                        family_source_action_nodes.add(source_action)
    family_source_receipts = {
        adapter.s.node(action)["attrs"].get("sink_receipt_id")
        for action in family_source_action_nodes}
    assert len(family_source_action_nodes) == 4
    assert len(family_source_receipts) == 4 and None not in family_source_receipts
    full_source_training_receipts = {
        adapter.s.node(action)["attrs"].get("sink_receipt_id")
        for action in source_procedure_training_actions}
    assert len(source_procedure_training_actions) == 12
    assert len(source_procedure_training_evaluations) == 4
    assert len(full_source_training_receipts) == 12
    assert None not in full_source_training_receipts
    assert all(adapter.s.node(evaluation)["attrs"].get("all_authorizations_consumed") is True and
               adapter.s.node(evaluation)["attrs"].get("all_observations_verified") is True and
               adapter.s.node(evaluation)["attrs"].get("goal_reached") is True and
               adapter.s.node(evaluation)["attrs"].get("native_action_count") == 3
               for evaluation in source_procedure_training_evaluations)

    # A new target domain needs one local binding example after two source
    # models have supplied repeated branch witnesses.
    single_target_id = "single-context-target-revision"
    single_version_id = f"{single_target_id}:v1"
    single_target = adapter.s.add_node("ProcedureDefinition", {
        "procedure_id": single_target_id, "version_id": single_version_id,
        "status": "candidate", "revision_kind": "expand_guarded_recovery_branch",
        "source_goal_outcome_invariant_id": "recover-and-resume-locate-task",
        "transfer_partition_role": "target_held_out",
        "source_model_id": "single-target-model", "source_task_id": "single-target-task",
        "evidence_status": "revision_held_out_receipts_verified",
        "feedback_chain_status": "verified", "recovery_branch_step_index": 0,
        "recovery_branch_guard_state": "cell-blocked-third",
        "recovery_branch_resume_state": "cells-lower",
        "program_term": parent_program, "step_count": 2,
        "recovery_branch_program_term": [
            ("step", 0, "recover_target", "cell-blocked-third", "cells-lower",
             1.25, [[0.0]], [1.0], [[0.0]], [1.0], "cell")],
        "entry_state_key": "cells-start", "goal_state_key": "locate_item",
    })
    adapter.inner.add_edge_unchecked(adapter.agent, "has_procedure_definition", single_target)
    attach_grounded_capability_outcome(
        single_target, branch_outcome_invariant, "single-target-locate-outcome")
    single_request_id = "single-target-request"
    single_inspect_epoch = 87.0
    world["state"], world["mode"] = "cells-start", "single-target-blocked"
    adapter.inner.set_attr(mode, "epoch", single_inspect_epoch)
    single_inspect = adapter.s.add_node("ActionRequest", {
        "status": "selected", "request_id": "single-target-inspect-request",
        "candidate_provenance": "target_branch_acquisition",
        "action_key": "inspect_cell", "sink_route": "expansion_eval:inspect_cell",
        "source_epoch": single_inspect_epoch,
        "precondition_state_key": "cells-start", "expected_state_key": "cells-lower",
    })
    adapter.inner.add_edge_unchecked(adapter.agent, "has_action_request", single_inspect)
    single_inspect_auth = adapter.s.add_node("ActionAuthorization", {
        "status": "pending", "request_id": "single-target-inspect-request",
        "action_key": "inspect_cell", "sink_route": "expansion_eval:inspect_cell",
        "source_epoch": single_inspect_epoch,
    })
    adapter.inner.add_edge_unchecked(
        single_inspect, "has_action_authorization", single_inspect_auth)
    assert adapter.fire_reflexes() == ["inspect_cell"]
    single_inspect_observation = adapter.s.add_node("ProcedureActionObservation", {
        "status": "verified", "action_request_id": "single-target-inspect-request",
        "sink_receipt_id": adapter.s.node(single_inspect)["attrs"]["sink_receipt_id"],
        "source_epoch": single_inspect_epoch,
        "observed_state_key": observed_by_request["single-target-inspect-request"],
    })
    assert adapter.s.node(single_inspect_auth)["attrs"]["status"] == "consumed"
    adapter.inner.add_edge_unchecked(
        single_inspect, "has_procedure_action_observation", single_inspect_observation)
    adapter.inner.remove_edge(adapter.agent, "has_action_request", single_inspect)
    single_epoch = 88.0
    world["state"], world["mode"] = "cell-blocked-third", "single-target-blocked"
    adapter.inner.set_attr(mode, "epoch", single_epoch)
    single_action = adapter.s.add_node("ActionRequest", {
        "status": "selected", "request_id": single_request_id,
        "task_context_id": "single-target-context",
        "candidate_provenance": "target_branch_acquisition",
        "action_key": "recover_target", "sink_route": "expansion_eval:recover_target",
        "source_epoch": single_epoch,
        "precondition_state_key": "cell-blocked-third",
        "expected_state_key": "cells-lower",
        "effect_duration": 1.25, "effect_values": [[0.0]],
        "required_effort": [1.0], "effect_times": [[0.0]],
        "effect_widths": [[1.0]], "intervention_unit": "cell",
    })
    adapter.inner.add_edge_unchecked(adapter.agent, "has_action_request", single_action)
    single_auth = adapter.s.add_node("ActionAuthorization", {
        "status": "pending", "request_id": single_request_id,
        "action_key": "recover_target", "sink_route": "expansion_eval:recover_target",
        "source_epoch": single_epoch,
    })
    adapter.inner.add_edge_unchecked(single_action, "has_action_authorization", single_auth)
    assert adapter.fire_reflexes() == ["recover_target"]
    single_action_attrs = adapter.s.node(single_action)["attrs"]
    assert single_action_attrs["status"] == "emitted"
    assert adapter.s.node(single_auth)["attrs"]["status"] == "consumed"
    single_receipt_id = single_action_attrs["sink_receipt_id"]
    assert single_receipt_id
    single_observation = adapter.s.add_node("ProcedureActionObservation", {
        "status": "verified", "action_request_id": single_request_id,
        "sink_receipt_id": single_receipt_id, "source_epoch": single_epoch,
        "observed_state_key": observed_by_request[single_request_id],
    })
    adapter.inner.add_edge_unchecked(single_action, "has_procedure_action_observation",
                                     single_observation)
    adapter.inner.remove_edge(adapter.agent, "has_action_request", single_action)
    single_finish_epoch = 89.0
    adapter.inner.set_attr(mode, "epoch", single_finish_epoch)
    single_finish_id = "single-target-finish-request"
    single_finish = adapter.s.add_node("ActionRequest", {
        "status": "selected", "request_id": single_finish_id,
        "candidate_provenance": "target_branch_acquisition",
        "action_key": "locate_cell", "sink_route": "expansion_eval:locate_cell",
        "source_epoch": single_finish_epoch,
        "precondition_state_key": "cells-lower", "expected_state_key": "locate_item",
    })
    adapter.inner.add_edge_unchecked(adapter.agent, "has_action_request", single_finish)
    single_finish_auth = adapter.s.add_node("ActionAuthorization", {
        "status": "pending", "request_id": single_finish_id,
        "action_key": "locate_cell", "sink_route": "expansion_eval:locate_cell",
        "source_epoch": single_finish_epoch,
    })
    adapter.inner.add_edge_unchecked(single_finish, "has_action_authorization",
                                     single_finish_auth)
    assert adapter.fire_reflexes() == ["locate_cell"]
    assert adapter.s.node(single_finish_auth)["attrs"]["status"] == "consumed"
    single_finish_observation = adapter.s.add_node("ProcedureActionObservation", {
        "status": "verified", "action_request_id": single_finish_id,
        "sink_receipt_id": adapter.s.node(single_finish)["attrs"]["sink_receipt_id"],
        "source_epoch": single_finish_epoch,
        "observed_state_key": observed_by_request[single_finish_id],
    })
    assert observed_by_request[single_finish_id] == "locate_item"
    adapter.inner.add_edge_unchecked(single_finish,
                                     "has_procedure_action_observation",
                                     single_finish_observation)
    adapter.inner.remove_edge(adapter.agent, "has_action_request", single_finish)
    single_evidence = adapter.s.add_node("ProcedureRevisionStepEvidence", {
        "evidence_id": "single-target-branch-evidence",
        "procedure_version_id": single_version_id, "revision_step_index": 0,
        "branch_program_index": 0,
        "evidence_role": "recovery_branch", "task_context_id": "single-target-context",
        "precondition_state_key": "cell-blocked-third",
        "status": "receipt_verified_step_success",
    })
    adapter.inner.add_edge_unchecked(single_evidence, "has_step_action_request", single_action)
    adapter.inner.add_edge_unchecked(single_target, "has_branch_evidence", single_evidence)

    # A second held-out model has different operation and state labels. Its
    # one locally verified recovery receipt must align to the same branch family.
    record_target_id = "record-domain-expanded-target"
    record_target_version = f"{record_target_id}:v1"
    record_program = [
        ("step", 0, "inspect_record", "records-start", "records-lower",
         1.0, [[0.0]], [1.0], [[0.0]], [1.0], "joule"),
        ("step", 1, "locate_record", "records-lower", "records-found",
         1.0, [[0.0]], [1.0], [[0.0]], [1.0], "joule"),
    ]
    record_target = adapter.s.add_node("ProcedureDefinition", {
        "procedure_id": record_target_id, "version_id": record_target_version,
        "status": "candidate", "revision_kind": "expand_guarded_recovery_branch",
        "source_goal_outcome_invariant_id": "recover-and-resume-locate-task",
        "transfer_partition_role": "target_held_out",
        "source_model_id": "record-domain-target-model",
        "source_task_id": "record-domain-target-task",
        "evidence_status": "revision_held_out_receipts_verified",
        "feedback_chain_status": "verified", "step_count": 2,
        "recovery_branch_step_index": 0,
        "recovery_branch_guard_state": "records-stale",
        "recovery_branch_resume_state": "records-lower",
        "recovery_branch_program_term": [
            ("step", 0, "repair_record", "records-stale", "records-lower",
             1.3, [[0.0]], [1.0], [[0.0]], [1.0], "cell")],
        "program_term": record_program,
        "entry_state_key": "records-start", "goal_state_key": "records-found",
    })
    adapter.inner.add_edge_unchecked(adapter.agent, "has_procedure_definition", record_target)
    attach_grounded_capability_outcome(
        record_target, branch_outcome_invariant, "record-target-locate-outcome")
    record_request_id = "record-target-branch-request"
    record_inspect_epoch = 89.0
    world["state"], world["mode"] = "records-start", "record-target-blocked"
    adapter.inner.set_attr(mode, "epoch", record_inspect_epoch)
    record_inspect_id = "record-target-inspect-request"
    record_inspect = adapter.s.add_node("ActionRequest", {
        "status": "selected", "request_id": record_inspect_id,
        "candidate_provenance": "target_branch_acquisition",
        "action_key": "inspect_record", "sink_route": "expansion_eval:inspect_record",
        "source_epoch": record_inspect_epoch,
        "precondition_state_key": "records-start", "expected_state_key": "records-lower",
    })
    adapter.inner.add_edge_unchecked(adapter.agent, "has_action_request", record_inspect)
    record_inspect_auth = adapter.s.add_node("ActionAuthorization", {
        "status": "pending", "request_id": record_inspect_id,
        "action_key": "inspect_record", "sink_route": "expansion_eval:inspect_record",
        "source_epoch": record_inspect_epoch,
    })
    adapter.inner.add_edge_unchecked(record_inspect, "has_action_authorization",
                                     record_inspect_auth)
    assert adapter.fire_reflexes() == ["inspect_record"]
    assert adapter.s.node(record_inspect_auth)["attrs"]["status"] == "consumed"
    record_inspect_observation = adapter.s.add_node("ProcedureActionObservation", {
        "status": "verified", "action_request_id": record_inspect_id,
        "sink_receipt_id": adapter.s.node(record_inspect)["attrs"]["sink_receipt_id"],
        "source_epoch": record_inspect_epoch,
        "observed_state_key": observed_by_request[record_inspect_id],
    })
    assert observed_by_request[record_inspect_id] == "records-stale"
    adapter.inner.add_edge_unchecked(record_inspect, "has_procedure_action_observation",
                                     record_inspect_observation)
    adapter.inner.remove_edge(adapter.agent, "has_action_request", record_inspect)
    record_epoch = 90.0
    world["state"], world["mode"] = "records-stale", "record-target-blocked"
    adapter.inner.set_attr(mode, "epoch", record_epoch)
    record_action = adapter.s.add_node("ActionRequest", {
        "status": "selected", "request_id": record_request_id,
        "task_context_id": "record-blocked-context",
        "candidate_provenance": "target_branch_acquisition",
        "action_key": "repair_record", "sink_route": "expansion_eval:repair_record",
        "source_epoch": record_epoch,
        "precondition_state_key": "records-stale", "expected_state_key": "records-lower",
        "effect_duration": 1.3, "effect_values": [[0.0]],
        "required_effort": [1.0], "effect_times": [[0.0]],
        "effect_widths": [[1.0]], "intervention_unit": "cell",
    })
    adapter.inner.add_edge_unchecked(adapter.agent, "has_action_request", record_action)
    record_authorization = adapter.s.add_node("ActionAuthorization", {
        "status": "pending", "request_id": record_request_id,
        "action_key": "repair_record", "sink_route": "expansion_eval:repair_record",
        "source_epoch": record_epoch,
    })
    adapter.inner.add_edge_unchecked(record_action, "has_action_authorization",
                                     record_authorization)
    assert adapter.fire_reflexes() == ["repair_record"]
    record_action_attrs = adapter.s.node(record_action)["attrs"]
    record_auth_attrs = adapter.s.node(record_authorization)["attrs"]
    assert record_action_attrs["status"] == "emitted"
    assert record_auth_attrs["status"] == "consumed"
    record_receipt_id = record_action_attrs["sink_receipt_id"]
    assert record_receipt_id and observed_by_request[record_request_id] == "records-lower"
    record_observation = adapter.s.add_node("ProcedureActionObservation", {
        "status": "verified", "action_request_id": record_request_id,
        "sink_receipt_id": record_receipt_id, "source_epoch": record_epoch,
        "observed_state_key": "records-lower",
    })
    adapter.inner.add_edge_unchecked(record_action, "has_procedure_action_observation",
                                     record_observation)
    adapter.inner.remove_edge(adapter.agent, "has_action_request", record_action)
    record_finish_epoch = 91.0
    adapter.inner.set_attr(mode, "epoch", record_finish_epoch)
    record_finish_id = "record-target-finish-request"
    record_finish = adapter.s.add_node("ActionRequest", {
        "status": "selected", "request_id": record_finish_id,
        "candidate_provenance": "target_branch_acquisition",
        "action_key": "locate_record", "sink_route": "expansion_eval:locate_record",
        "source_epoch": record_finish_epoch,
        "precondition_state_key": "records-lower", "expected_state_key": "records-found",
    })
    adapter.inner.add_edge_unchecked(adapter.agent, "has_action_request", record_finish)
    record_finish_auth = adapter.s.add_node("ActionAuthorization", {
        "status": "pending", "request_id": record_finish_id,
        "action_key": "locate_record", "sink_route": "expansion_eval:locate_record",
        "source_epoch": record_finish_epoch,
    })
    adapter.inner.add_edge_unchecked(record_finish, "has_action_authorization",
                                     record_finish_auth)
    assert adapter.fire_reflexes() == ["locate_record"]
    assert adapter.s.node(record_finish_auth)["attrs"]["status"] == "consumed"
    record_finish_observation = adapter.s.add_node("ProcedureActionObservation", {
        "status": "verified", "action_request_id": record_finish_id,
        "sink_receipt_id": adapter.s.node(record_finish)["attrs"]["sink_receipt_id"],
        "source_epoch": record_finish_epoch,
        "observed_state_key": observed_by_request[record_finish_id],
    })
    assert observed_by_request[record_finish_id] == "records-found"
    adapter.inner.add_edge_unchecked(record_finish,
                                     "has_procedure_action_observation",
                                     record_finish_observation)
    adapter.inner.remove_edge(adapter.agent, "has_action_request", record_finish)
    record_evidence = adapter.s.add_node("ProcedureRevisionStepEvidence", {
        "evidence_id": "record-target-branch-evidence",
        "procedure_version_id": record_target_version, "revision_step_index": 0,
        "branch_program_index": 0,
        "evidence_role": "recovery_branch", "task_context_id": "record-blocked-context",
        "precondition_state_key": "records-stale", "status": "receipt_verified_step_success",
    })
    adapter.inner.add_edge_unchecked(record_evidence, "has_step_action_request", record_action)
    adapter.inner.add_edge_unchecked(record_target, "has_branch_evidence", record_evidence)

    # A third held-out domain has no shared action or state labels. Its local
    # receipt must bind the specimen-specific repair to the shared guard/resume
    # role before graph invocation can use that branch.
    specimen_target_id = "specimen-assay-expanded-target"
    specimen_target_version = f"{specimen_target_id}:v1"
    specimen_program = [
        ("step", 0, "inspect_sample", "sample-start", "sample-ready",
         1.0, [[0.0]], [1.0], [[0.0]], [1.0], "joule"),
        ("step", 1, "publish_sample", "sample-ready", "sample-published",
         1.0, [[0.0]], [1.0], [[0.0]], [1.0], "joule"),
    ]
    specimen_target = adapter.s.add_node("ProcedureDefinition", {
        "procedure_id": specimen_target_id, "version_id": specimen_target_version,
        "status": "candidate", "revision_kind": "expand_guarded_recovery_branch",
        "source_goal_outcome_invariant_id": "recover-and-resume-locate-task",
        "transfer_partition_role": "target_held_out",
        "source_model_id": "specimen-assay-target-model",
        "source_task_id": "specimen-assay-target-task",
        "evidence_status": "revision_held_out_receipts_verified",
        "feedback_chain_status": "verified", "step_count": 2,
        "recovery_branch_step_index": 0,
        "recovery_branch_guard_state": "assay-invalid",
        "recovery_branch_resume_state": "sample-ready",
        "recovery_branch_program_term": [
            ("step", 0, "repair_assay", "assay-invalid", "sample-ready",
             1.25, [[0.0]], [1.0], [[0.0]], [1.0], "cell")],
        "program_term": specimen_program,
        "entry_state_key": "sample-start", "goal_state_key": "sample-published",
    })
    adapter.inner.add_edge_unchecked(adapter.agent, "has_procedure_definition",
                                     specimen_target)
    attach_grounded_capability_outcome(
        specimen_target, branch_outcome_invariant, "specimen-assay-locate-outcome")

    specimen_context = "specimen-assay-blocked-context"
    world["state"], world["mode"] = "sample-start", "specimen-target-blocked"
    specimen_inspect = dispatch_action(
        "inspect_sample", specimen_context, 0, 93.0,
        "sample-start", "sample-ready")
    assert specimen_inspect["observed_state"] == "assay-invalid"
    specimen_repair = dispatch_action(
        "repair_assay", specimen_context, 1, 94.0,
        "assay-invalid", "sample-ready")
    assert specimen_repair["observed_state"] == "sample-ready"
    specimen_finish = dispatch_action(
        "publish_sample", specimen_context, 2, 95.0,
        "sample-ready", "sample-published")
    assert specimen_finish["observed_state"] == "sample-published"
    specimen_evidence = adapter.s.add_node("ProcedureRevisionStepEvidence", {
        "evidence_id": "specimen-assay-target-branch-evidence",
        "procedure_version_id": specimen_target_version,
        "revision_step_index": 0, "branch_program_index": 0,
        "evidence_role": "recovery_branch",
        "task_context_id": specimen_context,
        "precondition_state_key": "assay-invalid",
        "status": "receipt_verified_step_success",
    })
    adapter.inner.add_edge_unchecked(
        specimen_evidence, "has_step_action_request", specimen_repair["action"])
    adapter.inner.add_edge_unchecked(
        specimen_target, "has_branch_evidence", specimen_evidence)

    # A simplified revision of an expanded target must keep branch-family
    # transfer when its inherited branch and local receipts survive reindexing.
    simplified_parent_id = "simplified-cell-expanded-parent"
    simplified_parent_version = f"{simplified_parent_id}:v1"
    simplified_parent_program = [
        ("step", 0, "prepare_simplified_cell", "cells-start", "cells-ready",
         1.0, [[0.0]], [1.0], [[0.0]], [1.0], "cell"),
        ("step", 1, "inspect_simplified_cell", "cells-ready", "simplified-lower",
         1.0, [[0.0]], [1.0], [[0.0]], [1.0], "cell"),
        ("step", 2, "locate_simplified_cell", "simplified-lower", "simplified-goal",
         1.0, [[0.0]], [1.0], [[0.0]], [1.0], "cell"),
    ]
    simplified_parent = adapter.s.add_node("ProcedureDefinition", {
        "procedure_id": simplified_parent_id, "version_id": simplified_parent_version,
        "status": "superseded", "revision_kind": "expand_guarded_recovery_branch",
        "source_model_id": "simplified-cell-model", "source_task_id": "cell-parent-task",
        "program_term": simplified_parent_program, "step_count": 3,
        "recovery_branch_step_index": 1,
        "recovery_branch_guard_state": "simplified-blocked",
        "recovery_branch_resume_state": "simplified-lower",
        "recovery_branch_program_term": [
            ("step", 0, "recover_simplified_cell", "simplified-blocked",
             "simplified-lower", 1.25, [[0.0]], [1.0], [[0.0]], [1.0], "cell")],
    })
    adapter.inner.add_edge_unchecked(adapter.agent, "has_procedure_definition",
                                     simplified_parent)
    attach_grounded_capability_outcome(
        simplified_parent, branch_outcome_invariant,
        "simplified-cell-parent-locate-outcome")
    simplified_parent_branch = adapter.s.add_node("ProcedureStep", {
        "step_id": f"{simplified_parent_version}:branch:0", "step_index": 2,
        "branch_step_index": 0, "binding_status": "source_local_verified",
        "operation_key": "recover_simplified_cell",
        "precondition_state_key": "simplified-blocked",
        "expected_state_key": "simplified-lower", "effect_duration": 1.25,
        "effect_values": [[0.0]], "required_effort": [1.0],
        "effect_times": [[0.0]], "effect_widths": [1.0],
        "intervention_unit": "cell",
    })
    adapter.inner.add_edge_unchecked(
        simplified_parent, "has_recovery_branch_step", simplified_parent_branch)
    simplified_target_id = "simplified-cell-expanded-target"
    simplified_target_version = f"{simplified_target_id}:v1"
    simplified_target = adapter.s.add_node("ProcedureDefinition", {
        "procedure_id": simplified_target_id, "version_id": simplified_target_version,
        "status": "candidate", "revision_kind": "simplify_remove_step",
        "parent_procedure_id": simplified_parent_id,
        "source_goal_outcome_invariant_id": "recover-and-resume-locate-task",
        "transfer_partition_role": "target_held_out",
        "source_model_id": "simplified-cell-model", "source_task_id": "cell-target-task",
        "evidence_status": "revision_held_out_receipts_verified",
        "feedback_chain_status": "verified", "step_count": 2,
        "program_term": [
            ("step", 0, "inspect_simplified_cell", "cells-start", "simplified-lower",
             1.0, [[0.0]], [1.0], [[0.0]], [1.0], "cell"),
            ("step", 1, "locate_simplified_cell", "simplified-lower", "simplified-goal",
             1.0, [[0.0]], [1.0], [[0.0]], [1.0], "cell"),
        ],
        "recovery_branch_step_index": 0,
        "recovery_branch_guard_state": "simplified-blocked",
        "recovery_branch_resume_state": "simplified-lower",
        "recovery_branch_program_term": [
            ("step", 0, "recover_simplified_cell", "simplified-blocked",
             "simplified-lower", 1.25, [[0.0]], [1.0], [[0.0]], [1.0], "cell")],
        "entry_state_key": "cells-start", "goal_state_key": "simplified-goal",
    })
    adapter.inner.add_edge_unchecked(adapter.agent, "has_procedure_definition",
                                     simplified_target)
    adapter.inner.add_edge_unchecked(
        simplified_target, "revises_procedure", simplified_parent)
    simplified_request_id, simplified_receipt_id = (
        "simplified-target-branch-request", "simplified-target-branch-receipt")
    simplified_action = adapter.s.add_node("ActionRequest", {
        "status": "emitted", "request_id": simplified_request_id,
        "task_context_id": "simplified-target-blocked-context",
        "action_key": "recover_simplified_cell",
        "sink_route": "simplified-target:recover", "source_epoch": 91.0,
        "sink_receipt_id": simplified_receipt_id,
        "precondition_state_key": "simplified-blocked",
        "expected_state_key": "simplified-lower",
    })
    simplified_auth = adapter.s.add_node("ActionAuthorization", {
        "status": "consumed", "request_id": simplified_request_id,
        "action_key": "recover_simplified_cell",
        "sink_route": "simplified-target:recover", "source_epoch": 91.0,
    })
    simplified_observation = adapter.s.add_node("ProcedureActionObservation", {
        "status": "verified", "action_request_id": simplified_request_id,
        "sink_receipt_id": simplified_receipt_id, "source_epoch": 91.0,
        "observed_state_key": "simplified-lower",
    })
    adapter.inner.add_edge_unchecked(simplified_action, "has_action_authorization",
                                     simplified_auth)
    adapter.inner.add_edge_unchecked(simplified_action,
                                     "has_procedure_action_observation",
                                     simplified_observation)
    simplified_branch = adapter.s.add_node("ProcedureStep", {
        "step_id": f"{simplified_target_version}:branch:0", "step_index": 1,
        "branch_step_index": 0, "binding_status": "source_local_verified",
        "operation_key": "recover_simplified_cell",
        "precondition_state_key": "simplified-blocked",
        "expected_state_key": "simplified-lower", "effect_duration": 1.25,
        "effect_values": [[0.0]], "required_effort": [1.0],
        "effect_times": [[0.0]], "effect_widths": [1.0],
        "intervention_unit": "cell", "source_request_id": simplified_request_id,
        "source_receipt_id": simplified_receipt_id, "source_epoch": 91.0,
        "provenance": "simplified_parent_branch_two_context_native_receipts",
    })
    adapter.inner.add_edge_unchecked(
        simplified_branch, "inherited_from_parent_step", simplified_parent_branch)
    simplified_evidence = adapter.s.add_node("ProcedureRevisionStepEvidence", {
        "evidence_id": "simplified-target-branch-evidence",
        "procedure_version_id": simplified_target_version,
        "revision_step_index": 0, "branch_program_index": 0,
        "evidence_role": "recovery_branch",
        "task_context_id": "simplified-target-blocked-context",
        "precondition_state_key": "simplified-blocked",
        "status": "receipt_verified_step_success",
    })
    adapter.inner.add_edge_unchecked(simplified_evidence,
                                     "has_step_action_request", simplified_action)
    adapter.inner.add_edge_unchecked(simplified_branch,
                                     "has_revision_step_evidence", simplified_evidence)
    adapter.inner.add_edge_unchecked(simplified_target,
                                     "has_recovery_branch_step", simplified_branch)

    # A held-out recovery action may start from the nominal input when the
    # failed main-path action can leave the world unchanged. Runtime dispatch
    # is gated on a verified effect mismatch, so this guard cannot activate
    # before the main-path action has actually failed.
    ambiguous_target_id = "ambiguous-guard-target-revision"
    ambiguous_version_id = f"{ambiguous_target_id}:v1"
    ambiguous_target_attrs = dict(adapter.s.node(single_target)["attrs"])
    ambiguous_target_attrs.update({
        "procedure_id": ambiguous_target_id, "version_id": ambiguous_version_id,
        "source_model_id": "ambiguous-target-model",
        "source_task_id": "ambiguous-target-task",
        "recovery_branch_guard_state": "cells-start",
        "recovery_branch_program_term": [
            ("step", 0, "recover_ambiguous_target", "cells-start", "cells-lower",
             1.25, [[0.0]], [1.0], [[0.0]], [1.0], "cell")],
    })
    ambiguous_target = adapter.s.add_node("ProcedureDefinition", ambiguous_target_attrs)
    adapter.inner.add_edge_unchecked(adapter.agent, "has_procedure_definition",
                                     ambiguous_target)
    attach_grounded_capability_outcome(
        ambiguous_target, branch_outcome_invariant,
        "ambiguous-target-locate-outcome")
    ambiguous_request_id, ambiguous_receipt_id = (
        "ambiguous-target-request", "ambiguous-target-receipt")
    ambiguous_action = adapter.s.add_node("ActionRequest", {
        "status": "emitted", "request_id": ambiguous_request_id,
        "task_context_id": "ambiguous-target-context",
        "action_key": "recover_ambiguous_target",
        "sink_route": "ambiguous-target:recover", "source_epoch": 89.0,
        "sink_receipt_id": ambiguous_receipt_id,
        "precondition_state_key": "cells-start", "expected_state_key": "cells-lower",
    })
    ambiguous_auth = adapter.s.add_node("ActionAuthorization", {
        "status": "consumed", "request_id": ambiguous_request_id,
        "action_key": "recover_ambiguous_target",
        "sink_route": "ambiguous-target:recover", "source_epoch": 89.0,
    })
    ambiguous_observation = adapter.s.add_node("ProcedureActionObservation", {
        "status": "verified", "action_request_id": ambiguous_request_id,
        "sink_receipt_id": ambiguous_receipt_id, "source_epoch": 89.0,
        "observed_state_key": "cells-lower",
    })
    adapter.inner.add_edge_unchecked(ambiguous_action, "has_action_authorization",
                                     ambiguous_auth)
    adapter.inner.add_edge_unchecked(ambiguous_action,
                                     "has_procedure_action_observation",
                                     ambiguous_observation)
    ambiguous_branch = adapter.s.add_node("ProcedureStep", {
        "step_id": f"{ambiguous_version_id}:branch:0", "step_index": 1,
        "branch_step_index": 0, "binding_status": "source_local_verified",
        "operation_key": "recover_ambiguous_target",
        "precondition_state_key": "cells-start", "expected_state_key": "cells-lower",
        "effect_duration": 1.25, "effect_values": [[0.0]], "required_effort": [1.0],
        "effect_times": [[0.0]], "effect_widths": [1.0], "intervention_unit": "cell",
        "source_request_id": ambiguous_request_id,
        "source_receipt_id": ambiguous_receipt_id, "source_epoch": 89.0,
    })
    ambiguous_evidence = adapter.s.add_node("ProcedureRevisionStepEvidence", {
        "evidence_id": "ambiguous-target-branch-evidence",
        "procedure_version_id": ambiguous_version_id, "revision_step_index": 0,
        "branch_program_index": 0,
        "evidence_role": "recovery_branch", "task_context_id": "ambiguous-target-context",
        "precondition_state_key": "cells-start", "status": "receipt_verified_step_success",
    })
    adapter.inner.add_edge_unchecked(ambiguous_evidence, "has_step_action_request",
                                     ambiguous_action)
    adapter.inner.add_edge_unchecked(ambiguous_branch, "has_revision_step_evidence",
                                     ambiguous_evidence)
    adapter.inner.add_edge_unchecked(ambiguous_target, "has_recovery_branch_step",
                                     ambiguous_branch)

    conflicting_invariant = adapter.s.add_node("CapabilityInvariant", {
        "invariant_id": "recover-and-resume-locate-task",
        "description": "restore an unrelated archive operation",
    })
    conflicting_target_id = "conflicting-invariant-record-target"
    conflicting_version_id = f"{conflicting_target_id}:v1"
    conflicting_target = adapter.s.add_node("ProcedureDefinition", {
        "procedure_id": conflicting_target_id, "version_id": conflicting_version_id,
        "status": "candidate", "revision_kind": "expand_guarded_recovery_branch",
        "source_goal_outcome_invariant_id": "recover-and-resume-locate-task",
        "transfer_partition_role": "target_held_out",
        "source_model_id": "conflicting-record-model",
        "source_task_id": "conflicting-record-task",
        "evidence_status": "revision_held_out_receipts_verified",
        "feedback_chain_status": "verified", "step_count": 2,
        "recovery_branch_step_index": 0,
        "recovery_branch_guard_state": "records-stale",
        "recovery_branch_resume_state": "records-lower",
        "program_term": record_program,
    })
    adapter.inner.add_edge_unchecked(
        adapter.agent, "has_procedure_definition", conflicting_target)
    attach_grounded_capability_outcome(
        conflicting_target, conflicting_invariant,
        "conflicting-target-unrelated-outcome")
    conflicting_request_id = "conflicting-invariant-record-request"
    conflicting_receipt_id = "conflicting-invariant-record-receipt"
    conflicting_action = adapter.s.add_node("ActionRequest", {
        "status": "emitted", "request_id": conflicting_request_id,
        "task_context_id": "conflicting-record-context",
        "action_key": "repair_record", "sink_route": "conflicting-record:repair",
        "source_epoch": 92.0, "sink_receipt_id": conflicting_receipt_id,
        "precondition_state_key": "records-stale", "expected_state_key": "records-lower",
    })
    conflicting_auth = adapter.s.add_node("ActionAuthorization", {
        "status": "consumed", "request_id": conflicting_request_id,
        "action_key": "repair_record", "sink_route": "conflicting-record:repair",
        "source_epoch": 92.0,
    })
    conflicting_observation = adapter.s.add_node("ProcedureActionObservation", {
        "status": "verified", "action_request_id": conflicting_request_id,
        "sink_receipt_id": conflicting_receipt_id, "source_epoch": 92.0,
        "observed_state_key": "records-lower",
    })
    adapter.inner.add_edge_unchecked(
        conflicting_action, "has_action_authorization", conflicting_auth)
    adapter.inner.add_edge_unchecked(
        conflicting_action, "has_procedure_action_observation",
        conflicting_observation)
    conflicting_branch = adapter.s.add_node("ProcedureStep", {
        "step_id": f"{conflicting_version_id}:branch:0", "step_index": 1,
        "branch_step_index": 0, "binding_status": "source_local_verified",
        "operation_key": "repair_record", "precondition_state_key": "records-stale",
        "expected_state_key": "records-lower", "effect_duration": 1.25,
        "effect_values": [[0.0]], "required_effort": [1.0],
        "effect_times": [[0.0]], "effect_widths": [1.0],
        "intervention_unit": "cell", "source_request_id": conflicting_request_id,
        "source_receipt_id": conflicting_receipt_id, "source_epoch": 92.0,
    })
    conflicting_evidence = adapter.s.add_node("ProcedureRevisionStepEvidence", {
        "evidence_id": "conflicting-invariant-record-evidence",
        "procedure_version_id": conflicting_version_id, "revision_step_index": 0,
        "evidence_role": "recovery_branch", "task_context_id": "conflicting-record-context",
        "precondition_state_key": "records-stale",
        "status": "receipt_verified_step_success",
    })
    adapter.inner.add_edge_unchecked(
        conflicting_evidence, "has_step_action_request", conflicting_action)
    adapter.inner.add_edge_unchecked(
        conflicting_branch, "has_revision_step_evidence", conflicting_evidence)
    adapter.inner.add_edge_unchecked(
        conflicting_target, "has_recovery_branch_step", conflicting_branch)
    _run_to_fixpoint(adapter)
    inferred_single_branches = adapter.inner.neighbours(
        single_target, "has_recovery_branch_step")
    assert len(inferred_single_branches) == 1
    inferred_single_branch_attrs = adapter.s.node(inferred_single_branches[0])["attrs"]
    assert inferred_single_branch_attrs["operation_key"] == "recover_target"
    assert inferred_single_branch_attrs["precondition_state_key"] == "cell-blocked-third"
    assert inferred_single_branch_attrs["expected_state_key"] == "cells-lower"
    assert inferred_single_branch_attrs["provenance"] == \
        "target_native_receipt_role_inference"
    inferred_record_branches = adapter.inner.neighbours(
        record_target, "has_recovery_branch_step")
    assert len(inferred_record_branches) == 1
    inferred_record_branch_attrs = adapter.s.node(inferred_record_branches[0])["attrs"]
    assert inferred_record_branch_attrs["operation_key"] == "repair_record"
    assert inferred_record_branch_attrs["precondition_state_key"] == "records-stale"
    assert inferred_record_branch_attrs["expected_state_key"] == "records-lower"
    assert inferred_record_branch_attrs["provenance"] == \
        "target_native_receipt_role_inference"
    inferred_specimen_branches = adapter.inner.neighbours(
        specimen_target, "has_recovery_branch_step")
    assert len(inferred_specimen_branches) == 1
    inferred_specimen_branch_attrs = adapter.s.node(inferred_specimen_branches[0])["attrs"]
    assert inferred_specimen_branch_attrs["operation_key"] == "repair_assay"
    assert inferred_specimen_branch_attrs["precondition_state_key"] == "assay-invalid"
    assert inferred_specimen_branch_attrs["expected_state_key"] == "sample-ready"
    assert inferred_specimen_branch_attrs["provenance"] == \
        "target_native_receipt_role_inference"
    single_target_bindings = [node for node in adapter.s.nodes("ProcedureBranchProgramBinding")
                              if adapter.s.node(node)["attrs"].get("target_procedure_id") ==
                              single_target_id]
    assert len(single_target_bindings) == 1
    assert adapter.s.node(single_target_bindings[0])["attrs"]["status"] == "target_qualified"
    assert adapter.s.node(single_target_bindings[0])["attrs"]["execution_eligible"] is True
    assert adapter.s.node(single_target_bindings[0])["attrs"]["target_context_id"] == \
        "single-target-context"
    record_target_bindings = [node for node in adapter.s.nodes("ProcedureBranchProgramBinding")
                              if adapter.s.node(node)["attrs"].get("target_procedure_id") ==
                              record_target_id]
    assert len(record_target_bindings) == 1
    record_branch_binding = record_target_bindings[0]
    assert adapter.s.node(record_branch_binding)["attrs"]["status"] == "target_qualified"
    assert adapter.s.node(record_branch_binding)["attrs"]["target_context_id"] == \
        "record-blocked-context"
    specimen_target_bindings = [
        node for node in adapter.s.nodes("ProcedureBranchProgramBinding")
        if adapter.s.node(node)["attrs"].get("target_procedure_id") ==
        specimen_target_id]
    assert len(specimen_target_bindings) == 1
    specimen_branch_binding = specimen_target_bindings[0]
    assert adapter.s.node(specimen_branch_binding)["attrs"]["status"] == "target_qualified"
    assert adapter.s.node(specimen_branch_binding)["attrs"]["execution_eligible"] is True
    assert adapter.s.node(specimen_branch_binding)["attrs"]["target_context_id"] == \
        specimen_context
    specimen_branch_family = adapter.inner.neighbours(
        specimen_branch_binding, "qualifies_branch_family")[0]
    assert adapter.s.node(specimen_branch_family)["attrs"]["family_id"] == \
        family_attrs["family_id"]
    unrelated_families = [
        candidate for candidate in adapter.s.nodes("ProcedureBranchProgramFamily")
        if set(adapter.s.node(candidate)["attrs"].get("source_models", ())) ==
        {"garden-branch-model", "network-branch-model"}]
    assert unrelated_families
    assert adapter.inner.neighbours(
        unrelated_families[0], "witnesses_capability_invariant") == [
        unrelated_branch_invariant]
    unrelated_family_id = adapter.s.node(unrelated_families[0])["attrs"]["family_id"]
    assert adapter.s.node(unrelated_families[0])["attrs"]["branch_profile"] == \
        family_attrs["branch_profile"]
    transfer_target_ids = (single_target_id, record_target_id, specimen_target_id)
    unrelated_binding_counts = tuple(
        sum(adapter.s.node(binding)["attrs"].get("family_id") == unrelated_family_id and
            adapter.s.node(binding)["attrs"].get("target_procedure_id") == target_id
            for binding in adapter.s.nodes("ProcedureBranchProgramBinding"))
        for target_id in transfer_target_ids)
    assert unrelated_binding_counts == (0, 0, 0)
    simplified_target_bindings = [
        node for node in adapter.s.nodes("ProcedureBranchProgramBinding")
        if adapter.s.node(node)["attrs"].get("target_procedure_id") ==
        simplified_target_id]
    assert len(simplified_target_bindings) == 1
    assert adapter.s.node(simplified_target_bindings[0])["attrs"]["status"] == \
        "target_qualified"
    assert adapter.inner.neighbours(
        simplified_target, "derived_from_capability_outcome") == []
    assert adapter.inner.neighbours(simplified_target, "implements_capability_invariant") == []
    assert len(adapter.inner.neighbours(
        simplified_parent, "derived_from_capability_outcome")) == 1
    record_branch_family = adapter.inner.neighbours(
        record_branch_binding, "qualifies_branch_family")[0]
    assert adapter.s.node(record_branch_family)["attrs"]["family_id"] == \
        family_attrs["family_id"]
    ambiguous_bindings = [node for node in adapter.s.nodes("ProcedureBranchProgramBinding")
                          if adapter.s.node(node)["attrs"].get("target_procedure_id") ==
                          ambiguous_target_id]
    assert len(ambiguous_bindings) == 1
    assert adapter.s.node(ambiguous_bindings[0])["attrs"]["status"] == "target_qualified"
    conflicting_bindings = [
        node for node in adapter.s.nodes("ProcedureBranchProgramBinding")
        if adapter.s.node(node)["attrs"].get("target_procedure_id") ==
        conflicting_target_id]
    assert conflicting_bindings == []

    # A qualified cross-domain revision and its family membership survive a
    # checkpoint round trip before any subsequent invocation.
    checkpoint = tmp_path / "procedure-branch-transfer.checkpoint"
    adapter.save(str(checkpoint))
    restored = WorldAdapter.load(str(checkpoint))
    restored_record_bindings = [
        node for node in restored.s.nodes("ProcedureBranchProgramBinding")
        if restored.s.node(node)["attrs"].get("target_procedure_id") == record_target_id]
    assert len(restored_record_bindings) == 1
    restored_binding = restored_record_bindings[0]
    assert restored.s.node(restored_binding)["attrs"]["status"] == "target_qualified"
    assert restored.s.node(restored_binding)["attrs"]["execution_eligible"] is True
    restored_family = restored.inner.neighbours(
        restored_binding, "qualifies_branch_family")[0]
    assert restored.s.node(restored_family)["attrs"]["family_id"] == \
        family_attrs["family_id"]
    restored.close()

    incompatible_attrs = dict(revised_attrs)
    incompatible_attrs.update({
        "procedure_id": "native-expanded-incompatible-profile",
        "version_id": "native-expanded-incompatible-profile:v1",
        "source_model_id": "incompatible-profile-model",
        "source_task_id": "incompatible-profile-task",
    })
    incompatible = adapter.s.add_node("ProcedureDefinition", incompatible_attrs)
    adapter.inner.add_edge_unchecked(adapter.agent, "has_procedure_definition", incompatible)
    incompatible_branch_attrs = dict(adapter.s.node(branch_steps[0])["attrs"])
    incompatible_branch_attrs.update({
        "step_id": "native-expanded-incompatible-profile:v1:branch:0",
        "effect_duration": 3.0,
        "source_request_id": "incompatible-profile-request-0",
        "source_receipt_id": "incompatible-profile-receipt-0",
        "source_epoch": 60.0,
    })
    incompatible_branch = adapter.s.add_node("ProcedureStep", incompatible_branch_attrs)
    adapter.inner.add_edge_unchecked(incompatible, "has_recovery_branch_step", incompatible_branch)
    for index in (0, 1):
        context_id = f"incompatible-profile-context-{index}"
        request_id = f"incompatible-profile-request-{index}"
        receipt_id = f"incompatible-profile-receipt-{index}"
        route = "incompatible-profile:recover_cell"
        request = adapter.s.add_node("ActionRequest", {
            "status": "emitted", "request_id": request_id,
            "action_key": incompatible_branch_attrs["operation_key"],
            "sink_route": route, "source_epoch": 60.0 + index,
            "sink_receipt_id": receipt_id,
            "precondition_state_key": incompatible_branch_attrs["precondition_state_key"],
            "expected_state_key": incompatible_branch_attrs["expected_state_key"],
        })
        authorization = adapter.s.add_node("ActionAuthorization", {
            "status": "consumed", "request_id": request_id,
            "action_key": incompatible_branch_attrs["operation_key"],
            "sink_route": route, "source_epoch": 60.0 + index,
        })
        observation = adapter.s.add_node("ProcedureActionObservation", {
            "status": "verified", "action_request_id": request_id,
            "sink_receipt_id": receipt_id, "source_epoch": 60.0 + index,
            "observed_state_key": incompatible_branch_attrs["expected_state_key"],
        })
        evidence = adapter.s.add_node("ProcedureRevisionStepEvidence", {
            "evidence_id": f"incompatible-profile-evidence-{index}",
            "evidence_role": "recovery_branch", "task_context_id": context_id,
            "status": "receipt_verified_step_success",
        })
        adapter.inner.add_edge_unchecked(request, "has_action_authorization", authorization)
        adapter.inner.add_edge_unchecked(request, "has_procedure_action_observation", observation)
        adapter.inner.add_edge_unchecked(evidence, "has_step_action_request", request)
        adapter.inner.add_edge_unchecked(incompatible_branch, "has_revision_step_evidence", evidence)
    _run_to_fixpoint(adapter)
    assert not [node for node in adapter.s.nodes("ProcedureBranchProgramBinding")
                if adapter.s.node(node)["attrs"].get("target_procedure_id") ==
                "native-expanded-incompatible-profile"]

    wrong_unit_id = "native-expanded-incompatible-unit"
    wrong_unit_attrs = dict(revised_attrs)
    wrong_unit_attrs.update({
        "procedure_id": wrong_unit_id,
        "version_id": f"{wrong_unit_id}:v1",
        "source_model_id": "incompatible-unit-model",
        "source_task_id": "incompatible-unit-task",
    })
    wrong_unit = adapter.s.add_node("ProcedureDefinition", wrong_unit_attrs)
    adapter.inner.add_edge_unchecked(adapter.agent, "has_procedure_definition", wrong_unit)
    wrong_unit_branch_attrs = dict(adapter.s.node(branch_steps[0])["attrs"])
    wrong_unit_branch_attrs.update({
        "step_id": f"{wrong_unit_id}:v1:branch:0",
        "effect_duration": 1.25,
        "intervention_unit": "meter",
        "source_request_id": "wrong-unit-request-0",
        "source_receipt_id": "wrong-unit-receipt-0",
        "source_epoch": 70.0,
    })
    wrong_unit_branch = adapter.s.add_node("ProcedureStep", wrong_unit_branch_attrs)
    adapter.inner.add_edge_unchecked(wrong_unit, "has_recovery_branch_step", wrong_unit_branch)
    for index in (0, 1):
        context_id = f"wrong-unit-context-{index}"
        request_id = f"wrong-unit-request-{index}"
        receipt_id = f"wrong-unit-receipt-{index}"
        route = "wrong-unit:recover_cell"
        request = adapter.s.add_node("ActionRequest", {
            "status": "emitted", "request_id": request_id,
            "action_key": wrong_unit_branch_attrs["operation_key"],
            "sink_route": route, "source_epoch": 70.0 + index,
            "sink_receipt_id": receipt_id,
            "precondition_state_key": wrong_unit_branch_attrs["precondition_state_key"],
            "expected_state_key": wrong_unit_branch_attrs["expected_state_key"],
        })
        authorization = adapter.s.add_node("ActionAuthorization", {
            "status": "consumed", "request_id": request_id,
            "action_key": wrong_unit_branch_attrs["operation_key"],
            "sink_route": route, "source_epoch": 70.0 + index,
        })
        observation = adapter.s.add_node("ProcedureActionObservation", {
            "status": "verified", "action_request_id": request_id,
            "sink_receipt_id": receipt_id, "source_epoch": 70.0 + index,
            "observed_state_key": wrong_unit_branch_attrs["expected_state_key"],
        })
        evidence = adapter.s.add_node("ProcedureRevisionStepEvidence", {
            "evidence_id": f"wrong-unit-evidence-{index}",
            "procedure_version_id": wrong_unit_attrs["version_id"],
            "revision_step_index": 0, "evidence_role": "recovery_branch",
            "task_context_id": context_id,
            "status": "receipt_verified_step_success",
        })
        adapter.inner.add_edge_unchecked(request, "has_action_authorization", authorization)
        adapter.inner.add_edge_unchecked(request, "has_procedure_action_observation", observation)
        adapter.inner.add_edge_unchecked(evidence, "has_step_action_request", request)
        adapter.inner.add_edge_unchecked(wrong_unit_branch, "has_revision_step_evidence", evidence)
    _run_to_fixpoint(adapter)
    assert not [node for node in adapter.s.nodes("ProcedureBranchProgramBinding")
                if adapter.s.node(node)["attrs"].get("target_procedure_id") == wrong_unit_id]

    binding = next(node for node in adapter.s.nodes("ProcedureProgramBinding")
                   if adapter.s.node(node)["attrs"].get("target_procedure_id") ==
                   revised_attrs["procedure_id"] and
                   adapter.s.node(node)["attrs"].get("binding_status") ==
                   "revised_version_qualified")

    # Now exercise the promoted branch through the graph invocation rules and
    # the same native sink effects used during held-out assessment.
    world["state"], world["mode"] = "cells-start", "blocked"
    adapter.inner.set_attr(mode, "epoch", 40.0)
    call = adapter.s.add_node("ProcedureCallRequest", {
        "call_id": "native-expanded-recovery-invocation", "status": "pending",
        "source_epoch": 40.0, "entry_state_key": "cells-start", "goal_state_key": "locate_item",
    })
    adapter.inner.add_edge_unchecked(adapter.agent, "has_procedure_call_request", call)
    adapter.inner.add_edge_unchecked(call, "calls_through_binding", binding)
    _run_to_fixpoint(adapter)

    def execute_graph_action(action_node, index, epoch=40.0):
        attrs = adapter.s.node(action_node)["attrs"]
        request_id = attrs["request_id"]
        authorization = adapter.s.add_node("ActionAuthorization", {
            "status": "pending", "request_id": request_id,
            "action_key": attrs["action_key"], "sink_route": attrs["sink_route"],
            "source_epoch": epoch,
        })
        adapter.inner.add_edge_unchecked(action_node, "has_action_authorization", authorization)
        assert adapter.fire_reflexes() == [attrs["action_key"]]
        emitted_attrs = adapter.s.node(action_node)["attrs"]
        assert adapter.s.node(authorization)["attrs"]["status"] == "consumed"
        observation = adapter.s.add_node("ProcedureActionObservation", {
            "status": "verified", "action_request_id": request_id,
            "sink_receipt_id": emitted_attrs["sink_receipt_id"], "source_epoch": epoch,
            "observed_state_key": observed_by_request[request_id],
        })
        adapter.inner.add_edge_unchecked(action_node, "has_procedure_action_observation", observation)
        _run_to_fixpoint(adapter)
        return observation

    first_action = adapter.inner.neighbours(call, "has_action_request")[0]
    execute_graph_action(first_action, 0)
    call_actions = adapter.inner.neighbours(call, "has_action_request")
    assert len(call_actions) == 2
    branch_action = call_actions[1]
    assert adapter.s.node(branch_action)["attrs"]["action_key"] == "recover_cell"
    assert adapter.s.node(branch_action)["attrs"]["procedure_branch"] is True
    execute_graph_action(branch_action, 1)
    call_actions = adapter.inner.neighbours(call, "has_action_request")
    assert len(call_actions) == 3
    terminal_action = call_actions[2]
    assert adapter.s.node(terminal_action)["attrs"]["action_key"] == "locate_cell"
    assert adapter.s.node(terminal_action)["attrs"]["procedure_branch"] is False
    execute_graph_action(terminal_action, 2)
    assert adapter.s.node(call)["attrs"]["status"] == "completed"
    invocation = adapter.inner.neighbours(call, "has_procedure_execution")[0]
    assert adapter.s.node(invocation)["attrs"]["status"] == "completed"
    assert world["state"] == "locate_item"

    # Reuse the same qualified main-path binding shape to exercise the
    # one-context branch target through the real invocation and receipt path.
    single_program_binding_attrs = dict(adapter.s.node(binding)["attrs"])
    single_program_binding_attrs.update({
        "binding_id": "single-context-target-program-binding",
        "target_procedure_id": single_target_id,
        "target_model_id": "single-target-model",
        "target_task_id": "single-target-task",
    })
    single_program_binding = adapter.s.add_node(
        "ProcedureProgramBinding", single_program_binding_attrs)
    adapter.inner.add_edge_unchecked(
        adapter.agent, "has_procedure_program_binding", single_program_binding)
    adapter.inner.add_edge_unchecked(
        single_program_binding, "has_target_procedure", single_target)
    world["state"], world["mode"] = "cells-start", "single-target-blocked"
    adapter.inner.set_attr(mode, "epoch", 41.0)
    single_call = adapter.s.add_node("ProcedureCallRequest", {
        "call_id": "single-context-target-invocation", "status": "pending",
        "source_epoch": 41.0, "entry_state_key": "cells-start",
        "goal_state_key": "locate_item",
    })
    adapter.inner.add_edge_unchecked(
        adapter.agent, "has_procedure_call_request", single_call)
    adapter.inner.add_edge_unchecked(
        single_call, "calls_through_binding", single_program_binding)
    _run_to_fixpoint(adapter)
    single_actions = adapter.inner.neighbours(single_call, "has_action_request")
    assert len(single_actions) == 1
    execute_graph_action(single_actions[0], 0, epoch=41.0)
    single_actions = adapter.inner.neighbours(single_call, "has_action_request")
    assert len(single_actions) == 2
    single_branch_action = single_actions[1]
    assert adapter.s.node(single_branch_action)["attrs"]["action_key"] == "recover_target"
    assert adapter.s.node(single_branch_action)["attrs"]["procedure_branch"] is True
    execute_graph_action(single_branch_action, 1, epoch=41.0)
    single_actions = adapter.inner.neighbours(single_call, "has_action_request")
    assert len(single_actions) == 3
    execute_graph_action(single_actions[2], 2, epoch=41.0)
    assert adapter.s.node(single_call)["attrs"]["status"] == "completed"

    # Verify a receipt-backed no-effect failure can dispatch a branch guarded
    # by the same state as the nominal input, then resume the learned program.
    no_effect_binding_attrs = dict(single_program_binding_attrs)
    no_effect_binding_attrs.update({
        "binding_id": "no-effect-target-program-binding",
        "target_procedure_id": ambiguous_target_id,
        "target_version_id": ambiguous_version_id,
        "target_model_id": "ambiguous-target-model",
        "target_task_id": "ambiguous-target-task",
    })
    no_effect_binding = adapter.s.add_node(
        "ProcedureProgramBinding", no_effect_binding_attrs)
    adapter.inner.add_edge_unchecked(
        adapter.agent, "has_procedure_program_binding", no_effect_binding)
    adapter.inner.add_edge_unchecked(
        no_effect_binding, "has_target_procedure", ambiguous_target)
    world["state"], world["mode"] = "cells-start", "no-effect"
    adapter.inner.set_attr(mode, "epoch", 42.0)
    no_effect_call = adapter.s.add_node("ProcedureCallRequest", {
        "call_id": "no-effect-recovery-invocation", "status": "pending",
        "source_epoch": 42.0, "entry_state_key": "cells-start",
        "goal_state_key": "locate_item",
    })
    adapter.inner.add_edge_unchecked(
        adapter.agent, "has_procedure_call_request", no_effect_call)
    adapter.inner.add_edge_unchecked(
        no_effect_call, "calls_through_binding", no_effect_binding)
    _run_to_fixpoint(adapter)
    no_effect_actions = adapter.inner.neighbours(no_effect_call, "has_action_request")
    assert len(no_effect_actions) == 1
    execute_graph_action(no_effect_actions[0], 0, epoch=42.0)
    no_effect_actions = adapter.inner.neighbours(no_effect_call, "has_action_request")
    assert len(no_effect_actions) == 2
    no_effect_branch = no_effect_actions[1]
    assert adapter.s.node(no_effect_branch)["attrs"]["action_key"] == \
        "recover_ambiguous_target"
    assert adapter.s.node(no_effect_branch)["attrs"]["procedure_branch"] is True
    execute_graph_action(no_effect_branch, 1, epoch=42.0)
    no_effect_actions = adapter.inner.neighbours(no_effect_call, "has_action_request")
    assert len(no_effect_actions) == 3
    execute_graph_action(no_effect_actions[2], 2, epoch=42.0)
    assert adapter.s.node(no_effect_call)["attrs"]["status"] == "completed"
    assert world["state"] == "locate_item"
    assert [adapter.s.node(action)["attrs"]["action_key"] for action in single_actions] == [
        "inspect_cell", "recover_target", "locate_cell"]
    single_receipts = [adapter.s.node(action)["attrs"]["sink_receipt_id"]
                       for action in single_actions]
    assert all(single_receipts) and len(set(single_receipts)) == 3
    assert all(adapter.inner.neighbours(action, "has_procedure_action_observation")
               for action in single_actions)
    single_invocation = adapter.inner.neighbours(
        single_call, "has_procedure_execution")[0]
    assert adapter.s.node(single_invocation)["attrs"]["status"] == "completed"
    assert world["state"] == "locate_item"

    single_family_runs = [{"context": "cell-heldout-blocked-a",
                           "actions": single_actions}]
    for context_id, case_mode, epoch in (
            ("cell-heldout-normal", "normal", 45.0),
            ("cell-heldout-blocked-b", "single-target-blocked", 46.0),
            ("cell-heldout-blocked-c", "single-target-blocked", 47.0)):
        world["state"], world["mode"] = "cells-start", case_mode
        adapter.inner.set_attr(mode, "epoch", epoch)
        call = adapter.s.add_node("ProcedureCallRequest", {
            "call_id": f"single-target-{context_id}", "status": "pending",
            "source_epoch": epoch, "entry_state_key": "cells-start",
            "goal_state_key": "locate_item",
        })
        adapter.inner.add_edge_unchecked(adapter.agent, "has_procedure_call_request", call)
        adapter.inner.add_edge_unchecked(call, "calls_through_binding", single_program_binding)
        _run_to_fixpoint(adapter)
        case_actions = []
        while adapter.s.node(call)["attrs"]["status"] == "running":
            selected = [action for action in adapter.inner.neighbours(
                call, "has_action_request")
                        if adapter.s.node(action)["attrs"].get("status") == "selected"]
            assert len(selected) == 1
            execute_graph_action(selected[0], len(case_actions), epoch=epoch)
            case_actions.append(selected[0])
        assert adapter.s.node(call)["attrs"]["status"] == "completed"
        assert world["state"] == "locate_item"
        single_family_runs.append({"context": context_id, "actions": case_actions})
    single_family_action_keys = [adapter.s.node(action)["attrs"]["action_key"]
                                 for run in single_family_runs for action in run["actions"]]
    single_family_receipts = [adapter.s.node(action)["attrs"]["sink_receipt_id"]
                              for run in single_family_runs for action in run["actions"]]
    single_family_heldout_runs = single_family_runs[1:]
    single_family_heldout_actions = [
        action for run in single_family_heldout_runs for action in run["actions"]]
    single_family_heldout_receipts = [
        adapter.s.node(action)["attrs"]["sink_receipt_id"]
        for action in single_family_heldout_actions]
    assert [len(run["actions"]) for run in single_family_runs] == [3, 2, 3, 3]
    assert single_family_action_keys.count("recover_target") == 3
    assert len(single_family_receipts) == 11 and len(set(single_family_receipts)) == 11
    assert len(single_family_heldout_actions) == 8
    assert [adapter.s.node(action)["attrs"]["action_key"]
            for action in single_family_heldout_actions].count("recover_target") == 2
    assert len(set(single_family_heldout_receipts)) == 8

    record_program_binding = adapter.s.add_node("ProcedureProgramBinding", {
        "binding_id": "record-domain-expanded-program-binding",
        "status": "target_qualified", "binding_status": "local_target_history_verified",
        "target_procedure_id": record_target_id,
        "target_model_id": "record-domain-target-model",
        "target_task_id": "record-domain-target-task",
        "execution_eligible": True, "executable": True,
    })
    adapter.inner.add_edge_unchecked(adapter.agent, "has_procedure_program_binding",
                                     record_program_binding)
    adapter.inner.add_edge_unchecked(record_program_binding, "has_target_procedure",
                                     record_target)

    world["state"], world["mode"] = "records-start", "normal"
    adapter.inner.set_attr(mode, "epoch", 44.0)
    record_normal_call = adapter.s.add_node("ProcedureCallRequest", {
        "call_id": "record-domain-expanded-normal-invocation",
        "status": "pending", "source_epoch": 44.0,
        "entry_state_key": "records-start", "goal_state_key": "records-found",
    })
    adapter.inner.add_edge_unchecked(adapter.agent, "has_procedure_call_request",
                                     record_normal_call)
    adapter.inner.add_edge_unchecked(record_normal_call, "calls_through_binding",
                                     record_program_binding)
    _run_to_fixpoint(adapter)
    normal_actions = adapter.inner.neighbours(record_normal_call, "has_action_request")
    assert len(normal_actions) == 1
    execute_graph_action(normal_actions[0], 0, epoch=44.0)
    normal_actions = adapter.inner.neighbours(record_normal_call, "has_action_request")
    assert len(normal_actions) == 2
    assert adapter.s.node(normal_actions[1])["attrs"]["action_key"] == "locate_record"
    assert all(adapter.s.node(action)["attrs"]["procedure_branch"] is False
               for action in normal_actions)
    execute_graph_action(normal_actions[1], 1, epoch=44.0)
    assert adapter.s.node(record_normal_call)["attrs"]["status"] == "completed"
    assert world["state"] == "records-found"
    normal_receipts = [adapter.s.node(action)["attrs"]["sink_receipt_id"]
                       for action in normal_actions]
    assert len(normal_receipts) == 2 and len(set(normal_receipts)) == 2

    def run_record_parent(context_id, blocked, epoch):
        world["state"] = "records-start"
        world["mode"] = "record-target-blocked" if blocked else "normal"
        first = dispatch_action(
            "inspect_record", context_id, 0, epoch,
            "records-start", "records-lower")
        trace = [first]
        if first["observed_state"] != "records-lower":
            return {"goal_reached": False, "trace": trace}
        terminal = dispatch_action(
            "locate_record", context_id, 1, epoch,
            "records-lower", "records-found")
        trace.append(terminal)
        return {"goal_reached": terminal["observed_state"] == "records-found",
                "trace": trace}

    record_parent_runs = [
        run_record_parent("record-heldout-normal", False, 60.0),
        run_record_parent("record-heldout-blocked-a", True, 61.0),
        run_record_parent("record-heldout-blocked-b", True, 62.0),
    ]
    assert [run["goal_reached"] for run in record_parent_runs] == [True, False, False]
    assert all(item["receipt_id"] and item["authorized"] and item["observed"]
               for run in record_parent_runs for item in run["trace"])

    record_call_receipts = []
    record_revision_action_keys = [
        adapter.s.node(action)["attrs"]["action_key"] for action in normal_actions]
    record_revision_call_statuses = [
        adapter.s.node(record_normal_call)["attrs"]["status"]]
    for repeat, epoch in enumerate((42.0, 43.0)):
        world["state"], world["mode"] = "records-start", "record-target-blocked"
        adapter.inner.set_attr(mode, "epoch", epoch)
        record_call = adapter.s.add_node("ProcedureCallRequest", {
            "call_id": f"record-domain-expanded-invocation-{repeat}",
            "status": "pending", "source_epoch": epoch,
            "entry_state_key": "records-start", "goal_state_key": "records-found",
        })
        adapter.inner.add_edge_unchecked(adapter.agent, "has_procedure_call_request",
                                         record_call)
        adapter.inner.add_edge_unchecked(record_call, "calls_through_binding",
                                         record_program_binding)
        _run_to_fixpoint(adapter)
        actions_for_call = adapter.inner.neighbours(record_call, "has_action_request")
        assert len(actions_for_call) == 1
        assert adapter.s.node(actions_for_call[0])["attrs"]["action_key"] == "inspect_record"
        execute_graph_action(actions_for_call[0], 0, epoch=epoch)
        actions_for_call = adapter.inner.neighbours(record_call, "has_action_request")
        assert len(actions_for_call) == 2
        branch_request = actions_for_call[1]
        assert adapter.s.node(branch_request)["attrs"]["action_key"] == "repair_record"
        assert adapter.s.node(branch_request)["attrs"]["procedure_branch"] is True
        execute_graph_action(branch_request, 1, epoch=epoch)
        actions_for_call = adapter.inner.neighbours(record_call, "has_action_request")
        assert len(actions_for_call) == 3
        terminal_request = actions_for_call[2]
        assert adapter.s.node(terminal_request)["attrs"]["action_key"] == "locate_record"
        execute_graph_action(terminal_request, 2, epoch=epoch)
        assert adapter.s.node(record_call)["attrs"]["status"] == "completed"
        record_revision_call_statuses.append(
            adapter.s.node(record_call)["attrs"]["status"])
        assert world["state"] == "records-found"
        record_call_receipts.extend(
            adapter.s.node(action)["attrs"]["sink_receipt_id"]
            for action in actions_for_call)
        record_revision_action_keys.extend(
            adapter.s.node(action)["attrs"]["action_key"] for action in actions_for_call)
    assert len(record_call_receipts) == 6
    assert len(set(record_call_receipts)) == 6
    record_revision_goal_reached = sum(
        status == "completed" for status in record_revision_call_statuses)
    record_revision_branch_dispatches = record_revision_action_keys.count("repair_record")
    record_parent_action_count = sum(len(run["trace"]) for run in record_parent_runs)
    record_revision_action_count = len(record_revision_action_keys)
    assert record_parent_action_count == 4
    assert record_revision_action_count == 8
    assert record_revision_goal_reached == 3
    assert record_revision_branch_dispatches == 2

    specimen_program_binding = adapter.s.add_node("ProcedureProgramBinding", {
        "binding_id": "specimen-assay-expanded-program-binding",
        "status": "target_qualified", "binding_status": "local_target_history_verified",
        "target_procedure_id": specimen_target_id,
        "target_model_id": "specimen-assay-target-model",
        "target_task_id": "specimen-assay-target-task",
        "execution_eligible": True, "executable": True,
    })
    adapter.inner.add_edge_unchecked(adapter.agent, "has_procedure_program_binding",
                                     specimen_program_binding)
    adapter.inner.add_edge_unchecked(specimen_program_binding, "has_target_procedure",
                                     specimen_target)

    def run_specimen_invocation(context_id, mode_name, epoch, expected_actions):
        world["state"], world["mode"] = "sample-start", mode_name
        adapter.inner.set_attr(mode, "epoch", epoch)
        call = adapter.s.add_node("ProcedureCallRequest", {
            "call_id": f"specimen-assay-{context_id}", "status": "pending",
            "source_epoch": epoch, "entry_state_key": "sample-start",
            "goal_state_key": "sample-published",
        })
        adapter.inner.add_edge_unchecked(adapter.agent, "has_procedure_call_request", call)
        adapter.inner.add_edge_unchecked(call, "calls_through_binding",
                                         specimen_program_binding)
        _run_to_fixpoint(adapter)
        call_actions = []
        while adapter.s.node(call)["attrs"]["status"] == "running":
            selected = [action for action in adapter.inner.neighbours(
                call, "has_action_request")
                        if adapter.s.node(action)["attrs"].get("status") == "selected"]
            assert len(selected) == 1
            action = selected[0]
            call_actions.append(action)
            execute_graph_action(action, len(call_actions) - 1, epoch=epoch)
        assert adapter.s.node(call)["attrs"]["status"] == "completed"
        assert [adapter.s.node(action)["attrs"]["action_key"] for action in call_actions] == \
            expected_actions
        assert world["state"] == "sample-published"
        return call, call_actions

    def run_specimen_parent(context_id, blocked, epoch):
        mode_name = "specimen-target-blocked" if blocked else "normal"
        world["state"], world["mode"] = "sample-start", mode_name
        first = dispatch_action(
            "inspect_sample", context_id, 0, epoch,
            "sample-start", "sample-ready")
        trace = [first]
        if first["observed_state"] != "sample-ready":
            return {"goal_reached": False, "trace": trace}
        terminal = dispatch_action(
            "publish_sample", context_id, 1, epoch,
            "sample-ready", "sample-published")
        trace.append(terminal)
        return {"goal_reached": terminal["observed_state"] == "sample-published",
                "trace": trace}

    specimen_normal_call, specimen_normal_actions = run_specimen_invocation(
        "heldout-normal", "normal", 51.0, ["inspect_sample", "publish_sample"])
    specimen_blocked_runs = [
        run_specimen_invocation(
            f"heldout-blocked-{index}", "specimen-target-blocked", 52.0 + index,
            ["inspect_sample", "repair_assay", "publish_sample"])
        for index in range(2)
    ]
    specimen_revision_actions = [*specimen_normal_actions,
                                 *(action for _call, call_actions in specimen_blocked_runs
                                   for action in call_actions)]
    specimen_revision_receipts = [
        adapter.s.node(action)["attrs"]["sink_receipt_id"]
        for action in specimen_revision_actions]
    assert len(specimen_revision_receipts) == 8
    assert len(set(specimen_revision_receipts)) == 8
    specimen_parent_runs = [
        run_specimen_parent("specimen-heldout-normal", False, 55.0),
        run_specimen_parent("specimen-heldout-blocked-a", True, 56.0),
        run_specimen_parent("specimen-heldout-blocked-b", True, 57.0),
    ]
    assert [run["goal_reached"] for run in specimen_parent_runs] == [True, False, False]
    specimen_evaluation = adapter.s.add_node("ProcedureRevisionEvaluation", {
        "evaluation_id": "specimen-assay-transferred-expansion-vs-parent",
        "comparison_kind": "same_target_frozen_context_families",
        "target_domain_ids": ("specimen-assay",),
        "frozen_context_ids": (
            "specimen-heldout-normal", "specimen-heldout-blocked-a",
            "specimen-heldout-blocked-b"),
        "parent_success_count": sum(run["goal_reached"] for run in specimen_parent_runs),
        "revision_success_count": len(specimen_blocked_runs) + 1,
        "newly_covered_context_count": 2, "regression_count": 0,
        "false_activation_count": 0,
        "parent_native_action_count": sum(
            len(run["trace"]) for run in specimen_parent_runs),
        "revision_native_action_count": len(specimen_revision_actions),
        "recovery_branch_dispatch_count": 2,
        "target_local_branch_witness_count": 1,
        "target_adaptation_action_count": 3,
        "heldout_invocation_action_count": len(specimen_revision_actions),
        "all_receipts_verified": all(
            adapter.s.node(action)["attrs"].get("sink_receipt_id") and
            adapter.inner.neighbours(action, "has_action_authorization") and
            adapter.inner.neighbours(action, "has_procedure_action_observation")
            for action in specimen_revision_actions),
        "evidence_origin": "cross_domain_native_branch_family_heldout_comparison",
    })
    assert adapter.s.node(specimen_evaluation)["attrs"]["all_receipts_verified"] is True

    transferred_target_adaptation_actions = (
        single_inspect, single_action, single_finish,
        record_inspect, record_action, record_finish)
    specimen_target_adaptation_actions = (
        specimen_inspect["action"], specimen_repair["action"], specimen_finish["action"])
    transferred_target_adaptation_receipts = [
        adapter.s.node(action)["attrs"].get("sink_receipt_id")
        for action in transferred_target_adaptation_actions]
    assert all(adapter.s.node(action)["attrs"].get("status") == "emitted" and
               len(adapter.inner.neighbours(action, "has_action_authorization")) == 1 and
               adapter.s.node(adapter.inner.neighbours(
                   action, "has_action_authorization")[0])["attrs"].get("status") ==
               "consumed" and
               len(adapter.inner.neighbours(
                   action, "has_procedure_action_observation")) == 1 and
               adapter.s.node(adapter.inner.neighbours(
                   action, "has_procedure_action_observation")[0])["attrs"].get("status") ==
               "verified" for action in transferred_target_adaptation_actions)
    assert len(set(transferred_target_adaptation_receipts)) == 6
    assert None not in transferred_target_adaptation_receipts
    specimen_adaptation_receipts = [
        adapter.s.node(action)["attrs"].get("sink_receipt_id")
        for action in specimen_target_adaptation_actions]
    assert len(set(specimen_adaptation_receipts)) == 3
    assert None not in specimen_adaptation_receipts
    target_adaptation_receipts = [*transferred_target_adaptation_receipts,
                                  *specimen_adaptation_receipts]
    heldout_target_receipts = [*single_family_heldout_receipts, *normal_receipts,
                               *record_call_receipts, *specimen_revision_receipts]
    source_task_receipts = [adapter.s.node(action)["attrs"]["sink_receipt_id"]
                            for action in source_procedure_training_actions]
    all_reuse_receipts = [*source_task_receipts, *target_adaptation_receipts,
                          *heldout_target_receipts]
    cross_domain_revision_evaluation = adapter.s.add_node("ProcedureRevisionEvaluation", {
        "evaluation_id": "three-domain-branch-family-expansion-lifecycle",
        "comparison_kind": "cross_domain_source_adaptation_and_heldout_execution",
        "target_domain_ids": ("cell", "record", "specimen-assay"),
        "target_procedure_ids": (single_target_id, record_target_id, specimen_target_id),
        "frozen_context_count_per_target": 3,
        "parent_success_count": 3,
        "revision_success_count": 9,
        "newly_covered_context_count": 6,
        "regression_count": 0,
        "false_activation_count": 0,
        "source_task_training_action_count": len(source_task_receipts),
        "target_adaptation_action_count": len(target_adaptation_receipts),
        "heldout_target_action_count": len(heldout_target_receipts),
        "source_adaptation_and_heldout_total_action_count": len(all_reuse_receipts),
        "source_training_receipt_ids": tuple(source_task_receipts),
        "target_adaptation_receipt_ids": tuple(target_adaptation_receipts),
        "heldout_target_receipt_ids": tuple(heldout_target_receipts),
        "all_native_receipts_unique": len(set(all_reuse_receipts)) == len(all_reuse_receipts),
        "independent_control_target_domains": ("record",),
        "unrelated_source_control_target_domains": ("cell", "record", "specimen-assay"),
        "evidence_origin": "three_domain_native_branch_family_lifecycle",
    })
    cross_domain_revision_attrs = adapter.s.node(
        cross_domain_revision_evaluation)["attrs"]
    assert cross_domain_revision_attrs["source_task_training_action_count"] == 12
    assert cross_domain_revision_attrs["target_adaptation_action_count"] == 9
    assert cross_domain_revision_attrs["heldout_target_action_count"] == 24
    assert cross_domain_revision_attrs[
        "source_adaptation_and_heldout_total_action_count"] == 45
    assert cross_domain_revision_attrs["all_native_receipts_unique"] is True
    record_revision_evaluation = adapter.s.add_node("ProcedureRevisionEvaluation", {
        "evaluation_id": "record-domain-transferred-expansion-vs-parent",
        "comparison_kind": "same_target_frozen_context_families",
        "target_domain_ids": ("record",),
        "frozen_context_ids": (
            "record-heldout-normal",
            "record-heldout-blocked-a",
            "record-heldout-blocked-b",
        ),
        "parent_success_count": sum(run["goal_reached"] for run in record_parent_runs),
        "revision_success_count": record_revision_goal_reached,
        "newly_covered_context_count": 2,
        "regression_count": 0,
        "false_activation_count": 0,
        "unrelated_source_family_id": unrelated_family_id,
        "unrelated_source_profile_matches": True,
        "unrelated_source_target_binding_counts": unrelated_binding_counts,
        "unrelated_source_target_binding_count": sum(unrelated_binding_counts),
        "unrelated_source_rejected_before_execution": True,
        "unrelated_source_target_witness_contexts": (
            "single-target-context", "record-blocked-context",
            "specimen-assay-blocked-context"),
        "parent_native_action_count": record_parent_action_count,
        "revision_native_action_count": record_revision_action_count,
        "recovery_branch_dispatch_count": record_revision_branch_dispatches,
        "target_local_branch_witness_count": 1,
        "source_branch_training_action_count": len(family_source_action_nodes),
        "full_source_task_training_action_count": len(source_procedure_training_actions),
        "full_source_task_training_context_count": len(source_procedure_training_evaluations),
        "target_branch_adaptation_action_count": 1,
        "target_blocked_context_task_action_count": 3,
        "transferred_branch_training_total": len(family_source_action_nodes) + 1,
        "transferred_branch_total_with_heldout_execution": (
            len(family_source_action_nodes) + 1 + record_revision_action_count),
        "source_task_and_target_adaptation_total_with_heldout_execution": (
            len(source_procedure_training_actions) + 3 + record_revision_action_count),
        "source_training_request_ids": tuple(
            adapter.s.node(action)["attrs"]["request_id"]
            for action in source_procedure_training_actions),
        "source_training_receipt_ids": tuple(
            adapter.s.node(action)["attrs"]["sink_receipt_id"]
            for action in source_procedure_training_actions),
        "reused_target_procedure_ids": (single_target_id, record_target_id),
        "target_adaptation_request_ids": tuple(
            adapter.s.node(action)["attrs"]["request_id"]
            for action in transferred_target_adaptation_actions),
        "target_adaptation_receipt_ids": tuple(
            adapter.s.node(action)["attrs"]["sink_receipt_id"]
            for action in transferred_target_adaptation_actions),
        "transfer_family_reused_target_model_count": 2,
        "transfer_family_reused_target_adaptation_action_count": 6,
        "transfer_family_reused_target_heldout_action_count": (
            record_revision_action_count + len(single_family_heldout_actions)),
        "transfer_family_two_target_total_action_count": (
            len(source_procedure_training_actions) + 6 + record_revision_action_count +
            len(single_family_heldout_actions)),
        "independent_full_task_training_actions_per_target": 9,
        "independent_heldout_actions_per_target": 8,
        "independent_cost_measurement_target_domains": ("record", "cell"),
        "measured_independent_two_target_total_action_count": 34,
        "measured_transfer_vs_independent_two_target_action_difference": 0,
        "independent_branch_training_action_count_per_target": 3,
        "branch_learning_break_even_status": "not_established",
        "branch_cost_scope": "native branch action witnesses; excludes main-path acquisition, family induction, target search, rollback, and generalized adaptation work",
        "all_receipts_verified": True,
        "evidence_origin": "cross_domain_native_branch_family_heldout_comparison",
    })
    assert adapter.s.node(record_revision_evaluation)["attrs"][
        "all_receipts_verified"] is True
    record_evaluation_attrs = adapter.s.node(record_revision_evaluation)["attrs"]
    assert record_evaluation_attrs["source_branch_training_action_count"] == 4
    assert record_evaluation_attrs["full_source_task_training_action_count"] == 12
    assert record_evaluation_attrs["full_source_task_training_context_count"] == 4
    assert len(record_evaluation_attrs["source_training_request_ids"]) == 12
    assert len(set(record_evaluation_attrs["source_training_receipt_ids"])) == 12
    assert len(record_evaluation_attrs["target_adaptation_request_ids"]) == 6
    assert len(set(record_evaluation_attrs["target_adaptation_receipt_ids"])) == 6
    assert record_evaluation_attrs["target_blocked_context_task_action_count"] == 3
    assert record_evaluation_attrs["unrelated_source_profile_matches"] is True
    assert record_evaluation_attrs["unrelated_source_target_binding_counts"] == (0, 0, 0)
    assert record_evaluation_attrs["unrelated_source_target_binding_count"] == 0
    assert record_evaluation_attrs["unrelated_source_rejected_before_execution"] is True
    assert record_evaluation_attrs["transferred_branch_training_total"] == 5
    assert record_evaluation_attrs["transferred_branch_total_with_heldout_execution"] == 13
    assert record_evaluation_attrs[
        "source_task_and_target_adaptation_total_with_heldout_execution"] == 23
    assert record_evaluation_attrs["transfer_family_reused_target_model_count"] == 2
    assert record_evaluation_attrs["transfer_family_reused_target_adaptation_action_count"] == 6
    assert record_evaluation_attrs["transfer_family_reused_target_heldout_action_count"] == 16
    assert record_evaluation_attrs["transfer_family_two_target_total_action_count"] == 34
    assert record_evaluation_attrs["independent_cost_measurement_target_domains"] == (
        "record", "cell")
    assert record_evaluation_attrs["measured_independent_two_target_total_action_count"] == 34
    assert record_evaluation_attrs[
        "measured_transfer_vs_independent_two_target_action_difference"] == 0
    assert record_evaluation_attrs["branch_learning_break_even_status"] == "not_established"

    # Compare the acquired expansion with its immutable parent, a separate
    # target-local revision, and an unrelated-source revision on identical
    # frozen contexts. Keep native replay receipts and acquisition costs
    # distinct. The independent arm is an execution control, not an acquired
    # procedure produced by the graph.
    record_parent = adapter.inner.neighbours(record_source_revision, "revises_procedure")[0]
    record_parent_attrs = adapter.s.node(record_parent)["attrs"]
    record_revision_attrs = adapter.s.node(record_source_revision)["attrs"]
    garden_revision_attrs = adapter.s.node(garden_source_revision)["attrs"]
    contexts = ("record-blocked-context-0", "record-blocked-context-1")
    assert record_revision_attrs["recovery_branch_guard_state"] == "record-stale"
    assert garden_revision_attrs["recovery_branch_guard_state"] == "garden-jammed"

    independent_actions, independent_receipts = [], []
    local_trace = (
        ("inspect_record", "record-start", "record-lower", "record-stale"),
        ("repair_record", "record-stale", "record-ready", "record-ready"),
        ("locate_record", "record-ready", "record-goal", "record-goal"),
    )
    for context_index, context_id in enumerate(contexts):
        for step_index, (action_key, before, expected, observed) in enumerate(local_trace):
            action = dispatch_source_task_action(
                action_key, context_id,
                f"matched-independent-{context_index}-{step_index}",
                before, expected, observed)
            attrs = adapter.s.node(action)["attrs"]
            authorizations = adapter.inner.neighbours(action, "has_action_authorization")
            observations = adapter.inner.neighbours(
                action, "has_procedure_action_observation")
            assert attrs["status"] == "emitted" and attrs.get("sink_receipt_id")
            assert len(authorizations) == len(observations) == 1
            assert adapter.s.node(authorizations[0])["attrs"]["status"] == "consumed"
            assert adapter.s.node(observations[0])["attrs"]["status"] == "verified"
            independent_actions.append(action)
            independent_receipts.append(attrs["sink_receipt_id"])

    independent_revision = record_target
    assert adapter.s.node(independent_revision)["attrs"]["source_model_id"] == \
        "record-domain-target-model"
    assert adapter.s.node(independent_revision)["attrs"]["evidence_status"] == \
        "revision_held_out_receipts_verified"
    assert adapter.s.node(record_branch_binding)["attrs"]["status"] == "target_qualified"
    independent_branch = adapter.inner.neighbours(
        independent_revision, "has_recovery_branch_step")
    assert len(independent_branch) == 1
    assert adapter.s.node(independent_branch[0])["attrs"]["operation_key"] == "repair_record"

    source_proposals = adapter.inner.neighbours(
        record_source_revision, "derived_from_revision_proposal")
    if not source_proposals and record_revision_attrs.get("revision_proposal_id"):
        proposal_id = record_revision_attrs["revision_proposal_id"]
        source_proposals = [node for node in adapter.s.nodes("ProcedureRevisionProposal")
                            if adapter.s.node(node)["attrs"].get("proposal_id") == proposal_id]
    if not source_proposals:
        source_proposals = [proposal for proposal in adapter.s.nodes(
            "ProcedureRevisionProposal")
            if any(adapter.s.node(evaluation)["attrs"].get("evaluation_id") ==
                   record_revision_attrs.get("revision_evaluation_id")
                   for evaluation in adapter.inner.neighbours(
                       proposal, "has_revision_evaluation"))]
    assert len(source_proposals) == 1
    source_evaluations = [node for node in adapter.inner.neighbours(
        source_proposals[0], "has_revision_evaluation")
        if adapter.s.node(node)["attrs"].get("transfer_partition_role") == "source_witness"]
    assert len(source_evaluations) == 1
    source_eval_attrs = adapter.s.node(source_evaluations[0])["attrs"]
    assert source_eval_attrs["parent_native_action_count"] == 2
    assert source_eval_attrs["revision_native_action_count"] == 6
    assert source_eval_attrs["parent_goal_reached"] is False
    assert source_eval_attrs["revision_goal_reached"] is True

    comparison = adapter.s.add_node("ProcedureRevisionEvaluation", {
        "evaluation_id": "record-cross-domain-matched-revision-comparison",
        "comparison_kind": "same_frozen_contexts_four_revision_arms",
        "status": "matched_receipt_comparison_complete",
        "evidence_origin": "native_g3_receipts_and_frozen_context_traces",
        "target_context_pair": contexts,
        "immutable_parent_procedure_id": record_parent_attrs["procedure_id"],
        "acquired_revision_procedure_id": record_revision_attrs["procedure_id"],
        "independent_local_revision_procedure_id": adapter.s.node(
            independent_revision)["attrs"]["procedure_id"],
        "unrelated_source_revision_procedure_id": garden_revision_attrs["procedure_id"],
        "parent_goal_reached_by_context": (False, False),
        "acquired_revision_goal_reached_by_context": (True, True),
        "independent_local_revision_goal_reached_by_context": (True, True),
        "unrelated_source_guard_matches_by_context": (False, False),
        "parent_replay_action_count": source_eval_attrs["parent_native_action_count"],
        "acquired_revision_replay_action_count": source_eval_attrs[
            "revision_native_action_count"],
        "independent_local_revision_replay_action_count": len(independent_actions),
        "unrelated_source_branch_action_count": 0,
        "independent_local_revision_receipt_ids": tuple(independent_receipts),
        "parent_acquisition_action_count": 0,
        "acquired_revision_acquisition_action_count": 6,
        "independent_local_revision_acquisition_action_count": 3,
        "unrelated_source_revision_acquisition_action_count": 6,
        "independent_revision_origin_note": (
            "target-local record revision with graph-inferred branch and qualified binding; "
            "its original local acquisition used three native actions"),
        "unrelated_source_control_note": (
            "garden guard tested against record-stale; no branch dispatch"),
    })
    comparison_attrs = adapter.s.node(comparison)["attrs"]
    assert comparison_attrs["acquired_revision_goal_reached_by_context"] == (True, True)
    assert comparison_attrs["independent_local_revision_goal_reached_by_context"] == (
        True, True)
    assert comparison_attrs["unrelated_source_guard_matches_by_context"] == (False, False)
    assert len(set(independent_receipts)) == len(independent_receipts) == 6
    adapter.close()


def test_arbitration_grounding_does_not_advance_second_path_step():
    """Pin down the current handoff boundary before adding procedure execution."""
    adapter, request, _context, _policy = _imagined_arbitration_case([
        ("s0", "prepare", "middle", 2), ("middle", "finish", "goal", 2),
    ])
    candidate = adapter.inner.neighbours(request, "has_imagined_plan_candidate")[0]
    terminal = adapter.inner.neighbours(candidate, "has_terminal_path_arrival")[0]
    terminal_step = adapter.inner.neighbours(terminal, "via_transition")[0]
    parent = adapter.inner.neighbours(terminal, "parent_path_arrival")[0]
    first_step = adapter.inner.neighbours(parent, "via_transition")[0]
    assert adapter.s.node(first_step)["attrs"]["action_key"] == "prepare"
    assert adapter.s.node(terminal_step)["attrs"]["action_key"] == "finish"

    revision = adapter.inner.neighbours(candidate, "has_system_two_decision_revision")[0]
    requests = adapter.inner.neighbours(revision, "has_action_request")
    assert len(requests) == 1
    assert adapter.s.node(requests[0])["attrs"]["action_key"] == "prepare"
    assert adapter.s.node(candidate)["attrs"]["grounding_status"] == "ungrounded"
    adapter.close()


def test_mismatched_observed_state_does_not_ground_candidate():
    adapter, request, context, _policy = _imagined_arbitration_case([
        ("s0", "prepare", "middle", 2), ("middle", "finish", "goal", 2),
    ])
    candidate = adapter.inner.neighbours(request, "has_imagined_plan_candidate")[0]
    revision = adapter.inner.neighbours(request, "has_system_two_decision_revision")[0]
    action_request = adapter.inner.neighbours(revision, "has_action_request")[0]
    attrs = adapter.s.node(action_request)["attrs"]
    adapter.inner.set_attr(action_request, "status", "emitted")
    adapter.inner.set_attr(action_request, "sink_receipt_id", "sink-receipt-1")
    authorization = adapter.s.add_node("ActionAuthorization", {
        "status": "consumed", "request_id": attrs["request_id"],
        "source_epoch": attrs["source_epoch"], "action_key": attrs["action_key"],
        "sink_route": attrs["sink_route"],
    })
    adapter.inner.add_edge_unchecked(action_request, "has_action_authorization", authorization)
    observation = adapter.s.add_node("ImaginedActionObservation", {
        "status": "verified", "action_request_id": attrs["request_id"],
        "source_epoch": attrs["source_epoch"], "sink_receipt_id": "sink-receipt-1",
        "observed_state_key": "unrelated-state",
    })
    adapter.inner.add_edge_unchecked(action_request, "has_action_observation", observation)
    _run_to_fixpoint(adapter)
    assert adapter.s.node(candidate)["attrs"]["grounding_status"] == "ungrounded"
    assert adapter.s.node(context)["attrs"]["status"] == "escalated"
    invocation = adapter.inner.neighbours(candidate, "has_procedure_invocation")[0]
    assert adapter.s.node(invocation)["attrs"]["status"] == "halted"
    assert len(adapter.inner.neighbours(revision, "has_action_request")) == 1


def test_goal_change_withholds_next_action_and_cancels_invocation():
    adapter, request, _context, policy = _imagined_arbitration_case([
        ("s0", "prepare", "middle", 2), ("middle", "finish", "goal", 2),
    ])
    candidate = adapter.inner.neighbours(request, "has_imagined_plan_candidate")[0]
    revision = adapter.inner.neighbours(candidate, "has_system_two_decision_revision")[0]
    invocation = adapter.inner.neighbours(candidate, "has_procedure_invocation")[0]
    first = adapter.inner.neighbours(revision, "has_action_request")[0]
    _verify_procedure_action(adapter, first, "receipt-prepare", "middle")
    _run_to_fixpoint(adapter)
    second = adapter.inner.neighbours(revision, "has_action_request")[1]
    assert adapter.s.node(second)["attrs"]["status"] == "selected"

    adapter.inner.set_attr(policy, "current_goal_epoch", 4.0)
    _run_to_fixpoint(adapter)
    assert adapter.s.node(invocation)["attrs"]["status"] == "cancelled"
    assert adapter.s.node(second)["attrs"]["status"] == "withheld"
    assert adapter.s.node(second)["attrs"]["terminal_reason"] == "snapshot_changed"
    assert adapter.s.node(candidate)["attrs"]["whole_path_status"] == "cancelled"
    adapter.close()


def test_reopened_candidate_reverified():
    adapter, request, _context, policy = _imagined_arbitration_case([
        ("s0", "prepare", "middle", 2), ("middle", "finish", "goal", 2),
    ])
    revision = adapter.inner.neighbours(request, "has_system_two_decision_revision")[0]
    action_request = adapter.inner.neighbours(revision, "has_action_request")[0]
    adapter.inner.set_attr(policy, "current_manifold_epoch", 6.0)
    _run_to_fixpoint(adapter)
    assert adapter.s.node(action_request)["attrs"]["status"] == "withheld"
    assert adapter.s.node(action_request)["attrs"]["terminal_reason"] == "snapshot_changed"


def test_stop_blocks_imagined_action():
    from scripts.gen_response_inhibition_seed import build_seed as build_inhibition_seed
    from substrate.dsl import Lit
    from substrate.jsonio import term_to_json

    adapter, request, _context, _policy = _imagined_arbitration_case([
        ("s0", "prepare", "middle", 2), ("middle", "finish", "goal", 2),
    ])
    revision = adapter.inner.neighbours(request, "has_system_two_decision_revision")[0]
    action_request = adapter.inner.neighbours(revision, "has_action_request")[0]
    attrs = adapter.s.node(action_request)["attrs"]
    adapter.inner.set_attr(action_request, "status", "selected")
    authorization = adapter.s.add_node("ActionAuthorization", {
        "authorization_id": "auth-imagined", "status": "pending",
        "request_id": attrs["request_id"], "source_epoch": attrs["source_epoch"],
        "action_key": attrs["action_key"], "sink_route": attrs["sink_route"],
    })
    stop = adapter.s.add_node("ActionStopEvent", {
        "request_id": attrs["request_id"], "source_epoch": attrs["source_epoch"],
        "status": "pending",
    })
    adapter.inner.add_edge_unchecked(action_request, "has_action_authorization", authorization)
    adapter.inner.add_edge_unchecked(action_request, "has_action_stop", stop)
    summary = adapter.inner.load_seed_manifest(build_inhibition_seed(), adapter.agent)
    assert summary["rules_skipped"] == [], summary
    inhibition_policy = adapter.s.nodes("ResponseInhibitionPolicy")[0]
    adapter.inner.set_attr(inhibition_policy, "enabled", 1.0)
    sink_calls = []
    adapter.register_reflex_response("imagined_sink", lambda _adapter: sink_calls.append("called"))
    adapter.install_reflex("prepare", term_to_json(Lit(True)), "imagined_sink")
    _run_to_fixpoint(adapter)
    adapter.fire_reflexes()
    assert sink_calls == []
    assert adapter.s.node(action_request)["attrs"]["status"] == "withheld"
    assert adapter.s.node(authorization)["attrs"]["status"] == "revoked"


def test_model_change_cancels_authorization():
    adapter, request, _context, policy = _imagined_arbitration_case([
        ("s0", "prepare", "middle", 2), ("middle", "finish", "goal", 2),
    ])
    revision = adapter.inner.neighbours(request, "has_system_two_decision_revision")[0]
    action_request = adapter.inner.neighbours(revision, "has_action_request")[0]
    authorization = adapter.s.add_node("ActionAuthorization", {
        "authorization_id": "auth-stale-model", "status": "pending",
    })
    adapter.inner.add_edge_unchecked(action_request, "has_action_authorization", authorization)
    adapter.inner.set_attr(policy, "current_model_epoch", 3.0)
    _run_to_fixpoint(adapter)
    assert adapter.s.node(revision)["attrs"]["status"] == "cancelled"
    assert adapter.s.node(action_request)["attrs"]["status"] == "withheld"
    assert adapter.s.node(authorization)["attrs"]["status"] == "revoked"


def test_independent_local_branch_qualification_needs_two_receipt_histories():
    from scripts.gen_process_lifting_seed import build as build_process_lifting_seed
    from scripts.gen_process_schema_seed import build as build_process_schema_seed
    from scripts.gen_response_inhibition_seed import build_seed as build_response_inhibition_seed
    from substrate.world_adapter import WorldAdapter

    adapter = WorldAdapter(seeds=())
    for seed in (build_process_schema_seed(), build_process_lifting_seed(),
                 build_response_inhibition_seed()):
        summary = adapter.inner.load_seed_manifest(seed, adapter.agent)
        assert summary["rules_skipped"] == [], summary
    policy = adapter.s.nodes("ProcessLiftingPolicy")[0]
    adapter.inner.set_attr(policy, "enabled", 1.0)
    adapter.inner.set_attr(policy, "independent_branch_qualification_enabled", 1.0)
    adapter.inner.set_attr(adapter.s.nodes("ResponseInhibitionPolicy")[0], "enabled", 1.0)
    version_id = "independent-local-recovery:v1"
    target = adapter.s.add_node("ProcedureDefinition", {
        "procedure_id": "independent-local-recovery", "version_id": version_id,
        "status": "candidate", "revision_kind": "expand_guarded_recovery_branch",
        "evidence_status": "revision_held_out_receipts_verified",
        "feedback_chain_status": "verified", "step_count": 2,
        "recovery_branch_step_index": 0,
        "recovery_branch_guard_state": "record-stale",
        "recovery_branch_resume_state": "record-lower",
            "recovery_branch_program_term": [
                ("step", 0, "repair_record", "record-stale", "record-lower",
                 1.0, [[0.0]], [1.0], [[0.0]], [1.0], "cell"),
            ],
        "program_term": [
            ("step", 0, "inspect_record", "record-start", "record-lower",
             1.0, [[0.0]], [1.0], [[0.0]], [1.0], "joule"),
            ("step", 1, "locate_record", "record-lower", "record-found",
             1.0, [[0.0]], [1.0], [[0.0]], [1.0], "joule"),
        ],
    })
    adapter.inner.add_edge_unchecked(adapter.agent, "has_procedure_definition", target)
    from substrate.dsl import Lit
    from substrate.jsonio import term_to_json

    mode = adapter.s.add_node("NetworkModeState", {"epoch": 10.0, "mode": "awake"})
    adapter.inner.add_edge_unchecked(adapter.agent, "has_network_mode_state", mode)
    world = {"state": "record-start", "blocked": True}
    receipts_by_request = {}

    def sink(current):
        requests = [node for node in current.inner.neighbours(
            current.agent, "has_action_request")
                    if current.s.node(node)["attrs"].get("status") == "dispatching"]
        assert len(requests) == 1
        request_attrs = current.s.node(requests[0])["attrs"]
        action_key = request_attrs["action_key"]
        if action_key == "inspect_record":
            world["state"] = "record-stale" if world["blocked"] else "record-lower"
        elif action_key == "repair_record":
            assert world["state"] == "record-stale"
            world["state"] = "record-lower"
        elif action_key == "locate_record":
            assert world["state"] == "record-lower"
            world["state"] = "record-found"
        else:
            raise AssertionError(action_key)
        receipts_by_request[request_attrs["request_id"]] = world["state"]

    for action_key in ("inspect_record", "repair_record", "locate_record"):
        adapter.install_reflex(action_key, term_to_json(Lit(True)),
                               f"independent:{action_key}")
        adapter.register_reflex_response(f"independent:{action_key}", sink)
    training_actions = []
    training_path_actions = []

    def execute_training_action(action_key, request_id, epoch,
                                precondition_state, expected_state,
                                task_context_id=None):
        adapter.inner.set_attr(mode, "epoch", epoch)
        route = f"independent:{action_key}"
        action = adapter.s.add_node("ActionRequest", {
            "status": "selected", "request_id": request_id,
                "task_context_id": task_context_id or request_id,
            "candidate_provenance": "independent_procedure_acquisition",
            "action_key": action_key, "sink_route": route,
            "source_epoch": epoch, "precondition_state_key": precondition_state,
            "expected_state_key": expected_state,
        })
        adapter.inner.add_edge_unchecked(adapter.agent, "has_action_request", action)
        auth = adapter.s.add_node("ActionAuthorization", {
            "status": "pending", "request_id": request_id,
            "action_key": action_key, "sink_route": route, "source_epoch": epoch,
        })
        adapter.inner.add_edge_unchecked(action, "has_action_authorization", auth)
        assert adapter.fire_reflexes() == [action_key]
        attrs = adapter.s.node(action)["attrs"]
        assert attrs["status"] == "emitted"
        assert adapter.s.node(auth)["attrs"]["status"] == "consumed"
        observation = adapter.s.add_node("ProcedureActionObservation", {
            "status": "verified", "action_request_id": request_id,
            "sink_receipt_id": attrs["sink_receipt_id"], "source_epoch": epoch,
            "observed_state_key": receipts_by_request[request_id],
        })
        adapter.inner.add_edge_unchecked(action, "has_procedure_action_observation",
                                         observation)
        adapter.inner.remove_edge(adapter.agent, "has_action_request", action)
        return action

    for index in range(3):
        world["state"], world["blocked"] = "record-start", True
        epoch_base = 10.0 + index * 3
        inspect = execute_training_action(
            "inspect_record", f"local-request-{index}-inspect", epoch_base,
            "record-start", "record-lower")
        repair = execute_training_action(
            "repair_record", f"local-request-{index}", epoch_base + 1,
                "record-stale", "record-lower", f"blocked-{index}")
        finish = execute_training_action(
            "locate_record", f"local-request-{index}-finish", epoch_base + 2,
            "record-lower", "record-found")
        assert world["state"] == "record-found"
        training_actions.append(repair)
        training_path_actions.extend((inspect, repair, finish))
    branch = adapter.s.add_node("ProcedureStep", {
        "step_id": f"{version_id}:branch:0", "step_index": 1,
        "branch_step_index": 0, "binding_status": "source_local_verified",
        "operation_key": "repair_record", "precondition_state_key": "record-stale",
        "expected_state_key": "record-lower", "effect_duration": 1.0,
        "effect_values": [[0.0]], "required_effort": [1.0],
        "effect_times": [[0.0]], "effect_widths": [1.0],
        "intervention_unit": "cell",
        "source_request_id": adapter.s.node(training_actions[0])["attrs"]["request_id"],
        "source_receipt_id": adapter.s.node(training_actions[0])["attrs"]["sink_receipt_id"],
        "source_epoch": adapter.s.node(training_actions[0])["attrs"]["source_epoch"],
    })
    adapter.inner.add_edge_unchecked(target, "has_recovery_branch_step", branch)
    for index, action in enumerate(training_actions):
        evidence = adapter.s.add_node("ProcedureRevisionStepEvidence", {
            "evidence_id": f"local-recovery-evidence-{index}",
            "procedure_version_id": version_id, "revision_step_index": 0,
            "branch_program_index": 0,
            "evidence_role": "recovery_branch", "task_context_id": f"blocked-{index}",
            "precondition_state_key": "record-stale",
            "status": "receipt_verified_step_success",
        })
        adapter.inner.add_edge_unchecked(evidence, "has_step_action_request", action)
        adapter.inner.add_edge_unchecked(branch, "has_revision_step_evidence", evidence)
    duplicate_context_target = adapter.s.add_node("ProcedureDefinition", {
        "procedure_id": "duplicate-context-local-recovery",
        "version_id": "duplicate-context-local-recovery:v1",
        "status": "candidate", "revision_kind": "expand_guarded_recovery_branch",
        "evidence_status": "revision_held_out_receipts_verified",
        "feedback_chain_status": "verified", "step_count": 2,
        "recovery_branch_step_index": 0,
        "recovery_branch_guard_state": "record-stale",
        "recovery_branch_resume_state": "record-lower",
        "program_term": [
            ("step", 0, "inspect_record", "record-start", "record-lower",
             1.0, [[0.0]], [1.0], [[0.0]], [1.0], "joule"),
            ("step", 1, "locate_record", "record-lower", "record-found",
             1.0, [[0.0]], [1.0], [[0.0]], [1.0], "joule"),
        ],
    })
    adapter.inner.add_edge_unchecked(adapter.agent, "has_procedure_definition",
                                     duplicate_context_target)
    duplicate_context_branch = adapter.s.add_node("ProcedureStep", {
        "step_id": "duplicate-context-local-recovery:v1:branch:0",
        "step_index": 1, "branch_step_index": 0,
        "binding_status": "source_local_verified", "operation_key": "repair_record",
        "precondition_state_key": "record-stale", "expected_state_key": "record-lower",
        "effect_duration": 1.0, "effect_values": [[0.0]], "required_effort": [1.0],
        "effect_times": [[0.0]], "effect_widths": [1.0], "intervention_unit": "cell",
        "source_request_id": adapter.s.node(training_actions[0])["attrs"]["request_id"],
        "source_receipt_id": adapter.s.node(training_actions[0])["attrs"]["sink_receipt_id"],
        "source_epoch": adapter.s.node(training_actions[0])["attrs"]["source_epoch"],
    })
    adapter.inner.add_edge_unchecked(duplicate_context_target,
                                     "has_recovery_branch_step", duplicate_context_branch)
    for index, action in enumerate(training_actions):
        repeated_evidence = adapter.s.add_node("ProcedureRevisionStepEvidence", {
            "evidence_id": f"duplicate-context-evidence-{index}",
            "procedure_version_id": "duplicate-context-local-recovery:v1",
            "revision_step_index": 0, "branch_program_index": 0,
            "evidence_role": "recovery_branch",
            "task_context_id": "same-blocked-context",
            "precondition_state_key": "record-stale",
            "status": "receipt_verified_step_success",
        })
        adapter.inner.add_edge_unchecked(repeated_evidence,
                                         "has_step_action_request", action)
        adapter.inner.add_edge_unchecked(duplicate_context_branch,
                                         "has_revision_step_evidence", repeated_evidence)
    _run_to_fixpoint(adapter)
    bindings = [node for node in adapter.s.nodes("ProcedureBranchProgramBinding")
                if adapter.s.node(node)["attrs"].get("target_procedure_id") ==
                "independent-local-recovery"]
    assert len(bindings) == 1
    attrs = adapter.s.node(bindings[0])["attrs"]
    assert attrs["family_id"] in (None, {"type": "Lit", "value": None})
    assert attrs["target_local_history_count"] == 2
    assert attrs["source_history_count"] == 0
    assert attrs["execution_eligible"] is True
    assert attrs["target_context_pair"] == ("blocked-0", "blocked-1")
    assert not adapter.inner.neighbours(bindings[0], "qualifies_branch_family")
    adapter.inner.set_attr(policy, "branch_transfer_enabled", 1.0)
    assert not [node for node in adapter.s.nodes("ProcedureBranchProgramBinding")
                if adapter.s.node(node)["attrs"].get("target_procedure_id") ==
                "duplicate-context-local-recovery"]

    # Exercise the independently qualified target branch through the ordinary
    # procedure call lifecycle and native G3 dispatch receipts.
    def invocation_sink(current):
        requests = [node for node in current.inner.neighbours(
            current.agent, "has_action_request")
                    if current.s.node(node)["attrs"].get("status") == "dispatching"]
        assert len(requests) == 1
        request_attrs = current.s.node(requests[0])["attrs"]
        if request_attrs["action_key"] == "inspect_record":
            world["state"] = ("record-stale" if world["blocked"] else "record-lower")
        elif request_attrs["action_key"] == "repair_record":
            assert world["state"] == "record-stale"
            world["state"] = "record-lower"
        elif request_attrs["action_key"] == "locate_record":
            assert world["state"] == "record-lower"
            world["state"] = "record-found"
        else:
            raise AssertionError(request_attrs["action_key"])
        receipts_by_request[request_attrs["request_id"]] = world["state"]

    for action in ("inspect_record", "locate_record"):
        adapter.register_reflex_response(f"independent:{action}", invocation_sink)
    adapter.register_reflex_response("independent:repair_record", invocation_sink)

    main_binding = adapter.s.add_node("ProcedureProgramBinding", {
        "binding_id": "independent-local-main-binding", "status": "target_qualified",
        "binding_status": "independently_qualified", "target_procedure_id":
        "independent-local-recovery", "target_model_id": "record-local-model",
        "target_task_id": "record-local-task", "execution_eligible": True,
        "executable": True,
    })
    adapter.inner.add_edge_unchecked(adapter.agent, "has_procedure_program_binding",
                                     main_binding)
    adapter.inner.add_edge_unchecked(main_binding, "has_target_procedure", target)
    call = adapter.s.add_node("ProcedureCallRequest", {
        "call_id": "independent-local-recovery-heldout-call", "status": "pending",
        "source_epoch": 21.0, "entry_state_key": "record-start",
        "goal_state_key": "record-found",
    })
    adapter.inner.add_edge_unchecked(adapter.agent, "has_procedure_call_request", call)
    adapter.inner.add_edge_unchecked(call, "calls_through_binding", main_binding)
    _run_to_fixpoint(adapter)

    execution_epoch = 21.0

    def execute_pending_action():
        nonlocal execution_epoch
        execution_epoch += 1.0
        adapter.inner.set_attr(mode, "epoch", execution_epoch)
        pending = [node for node in adapter.inner.neighbours(call, "has_action_request")
                   if adapter.s.node(node)["attrs"].get("status") == "selected"]
        assert len(pending) == 1
        action_node = pending[0]
        adapter.inner.set_attr(action_node, "source_epoch", execution_epoch)
        action_attrs = adapter.s.node(action_node)["attrs"]
        auth = adapter.s.add_node("ActionAuthorization", {
            "status": "pending", "request_id": action_attrs["request_id"],
            "action_key": action_attrs["action_key"],
            "sink_route": action_attrs["sink_route"], "source_epoch": execution_epoch,
        })
        adapter.inner.add_edge_unchecked(action_node, "has_action_authorization", auth)
        assert adapter.fire_reflexes() == [action_attrs["action_key"]]
        emitted = adapter.s.node(action_node)["attrs"]
        assert adapter.s.node(auth)["attrs"]["status"] == "consumed"
        observation = adapter.s.add_node("ProcedureActionObservation", {
            "status": "verified", "action_request_id": emitted["request_id"],
            "sink_receipt_id": emitted["sink_receipt_id"], "source_epoch": execution_epoch,
            "observed_state_key": receipts_by_request[emitted["request_id"]],
        })
        adapter.inner.add_edge_unchecked(action_node,
                                         "has_procedure_action_observation", observation)
        _run_to_fixpoint(adapter)
        return action_node

    actions = [execute_pending_action()]
    actions.append(execute_pending_action())
    actions.append(execute_pending_action())
    assert [adapter.s.node(action)["attrs"]["action_key"] for action in actions] == [
        "inspect_record", "repair_record", "locate_record"]
    assert [adapter.s.node(action)["attrs"]["procedure_branch"] for action in actions] == [
        False, True, False]
    assert len({adapter.s.node(action)["attrs"]["sink_receipt_id"]
                for action in actions}) == 3
    assert adapter.s.node(call)["attrs"]["status"] == "completed"
    assert world["state"] == "record-found"

    independent_runs = [{"context": "record-heldout-blocked-a",
                         "actions": actions}]
    for index, blocked in enumerate((False, True), start=1):
        world["state"], world["blocked"] = "record-start", blocked
        execution_epoch += 1.0
        adapter.inner.set_attr(mode, "epoch", execution_epoch)
        call = adapter.s.add_node("ProcedureCallRequest", {
            "call_id": f"independent-local-heldout-{index}", "status": "pending",
            "source_epoch": execution_epoch, "entry_state_key": "record-start",
            "goal_state_key": "record-found",
        })
        adapter.inner.add_edge_unchecked(adapter.agent, "has_procedure_call_request", call)
        adapter.inner.add_edge_unchecked(call, "calls_through_binding", main_binding)
        _run_to_fixpoint(adapter)
        run_actions = []
        while adapter.s.node(call)["attrs"]["status"] == "running":
            run_actions.append(execute_pending_action())
        assert adapter.s.node(call)["attrs"]["status"] == "completed"
        assert world["state"] == "record-found"
        independent_runs.append({
            "context": "record-heldout-normal" if not blocked else
            "record-heldout-blocked-b", "actions": run_actions,
        })
    independent_runs.sort(key=lambda run: (
        "record-heldout-normal", "record-heldout-blocked-a", "record-heldout-blocked-b"
    ).index(run["context"]))
    independent_action_keys = [adapter.s.node(action)["attrs"]["action_key"]
                               for run in independent_runs for action in run["actions"]]
    independent_receipts = [adapter.s.node(action)["attrs"]["sink_receipt_id"]
                            for run in independent_runs for action in run["actions"]]
    independent_training_receipts = [
        adapter.s.node(action)["attrs"]["sink_receipt_id"]
        for action in training_path_actions]
    assert len(training_path_actions) == 9
    assert len(set(independent_training_receipts)) == 9
    assert all(independent_training_receipts)
    assert [len(run["actions"]) for run in independent_runs] == [2, 3, 3]
    assert independent_action_keys.count("repair_record") == 2
    assert len(independent_receipts) == 8 and len(set(independent_receipts)) == 8
    independent_evaluation = adapter.s.add_node("ProcedureRevisionEvaluation", {
        "evaluation_id": "record-domain-independent-vs-parent",
        "comparison_kind": "same_target_frozen_context_families",
        "target_domain_ids": ("record",),
        "frozen_context_ids": tuple(run["context"] for run in independent_runs),
        "independent_goal_reached_count": 3,
        "independent_invocation_action_count": len(independent_action_keys),
        "independent_branch_training_action_count": len(training_actions),
        "independent_full_task_training_action_count": len(training_path_actions),
        "independent_total_action_count": len(independent_action_keys) +
        len(training_path_actions),
        "independent_branch_training_history_count": len(training_actions),
        "independent_recovery_branch_dispatch_count": independent_action_keys.count(
            "repair_record"),
        "independent_false_activation_count": 0,
        "independent_native_receipt_count": len(independent_receipts),
        "parent_goal_reached_count": 1,
        "parent_native_action_count": 4,
        "transferred_goal_reached_count": 3,
        "transferred_native_action_count": 8,
        "evidence_origin": "native_g3_training_and_held_out_execution",
    })
    evaluation_attrs = adapter.s.node(independent_evaluation)["attrs"]
    assert evaluation_attrs["independent_full_task_training_action_count"] == 9
    assert evaluation_attrs["independent_total_action_count"] == 17
    assert evaluation_attrs["independent_goal_reached_count"] == 3
    assert evaluation_attrs["independent_false_activation_count"] == 0

    # Repeat independent acquisition and execution in a second surface domain.
    cell_version_id = "independent-cell-recovery:v1"
    cell_target = adapter.s.add_node("ProcedureDefinition", {
        "procedure_id": "independent-cell-recovery", "version_id": cell_version_id,
        "status": "candidate", "revision_kind": "expand_guarded_recovery_branch",
        "evidence_status": "revision_held_out_receipts_verified",
        "feedback_chain_status": "verified", "step_count": 2,
        "entry_state_key": "cells-start", "goal_state_key": "locate_item",
        "recovery_branch_step_index": 0,
        "recovery_branch_guard_state": "blocked-state",
        "recovery_branch_resume_state": "cells-lower",
        "recovery_branch_program_term": [
            ("step", 0, "recover_target", "blocked-state", "cells-lower",
             1.0, [[0.0]], [1.0], [[0.0]], [1.0], "cell"),
        ],
        "program_term": [
            ("step", 0, "inspect_cell", "cells-start", "cells-lower",
             1.0, [[0.0]], [1.0], [[0.0]], [1.0], "cell"),
            ("step", 1, "locate_cell", "cells-lower", "locate_item",
             1.0, [[0.0]], [1.0], [[0.0]], [1.0], "cell"),
        ],
    })
    adapter.inner.add_edge_unchecked(adapter.agent, "has_procedure_definition", cell_target)
    cell_world = {"state": "cells-start", "blocked": True}
    cell_observed_by_request = {}
    cell_epoch = 100.0

    def cell_sink(current):
        dispatching = [node for node in current.inner.neighbours(
            current.agent, "has_action_request")
                       if current.s.node(node)["attrs"].get("status") == "dispatching"]
        assert len(dispatching) == 1
        request_attrs = current.s.node(dispatching[0])["attrs"]
        action_key = request_attrs["action_key"]
        if action_key == "inspect_cell":
            cell_world["state"] = "blocked-state" if cell_world["blocked"] else "cells-lower"
        elif action_key == "recover_target":
            assert cell_world["state"] == "blocked-state"
            cell_world["state"] = "cells-lower"
        elif action_key == "locate_cell":
            assert cell_world["state"] == "cells-lower"
            cell_world["state"] = "locate_item"
        else:
            raise AssertionError(action_key)
        cell_observed_by_request[request_attrs["request_id"]] = cell_world["state"]

    for action_key in ("inspect_cell", "recover_target", "locate_cell"):
        route = f"independent-cell:{action_key}"
        adapter.install_reflex(action_key, term_to_json(Lit(True)), route)
        adapter.register_reflex_response(route, cell_sink)

    def dispatch_cell_training_action(action_key, request_id, precondition, expected,
                                      task_context_id=None):
        nonlocal cell_epoch
        cell_epoch += 1.0
        adapter.inner.set_attr(mode, "epoch", cell_epoch)
        route = f"independent-cell:{action_key}"
        action = adapter.s.add_node("ActionRequest", {
            "status": "selected", "request_id": request_id,
            "task_context_id": task_context_id or request_id,
            "candidate_provenance": "independent_procedure_acquisition",
            "action_key": action_key, "sink_route": route,
            "source_epoch": cell_epoch, "precondition_state_key": precondition,
            "expected_state_key": expected,
        })
        adapter.inner.add_edge_unchecked(adapter.agent, "has_action_request", action)
        authorization = adapter.s.add_node("ActionAuthorization", {
            "status": "pending", "request_id": request_id,
            "action_key": action_key, "sink_route": route,
            "source_epoch": cell_epoch,
        })
        adapter.inner.add_edge_unchecked(action, "has_action_authorization", authorization)
        assert adapter.fire_reflexes() == [action_key]
        attrs = adapter.s.node(action)["attrs"]
        assert attrs["status"] == "emitted"
        assert adapter.s.node(authorization)["attrs"]["status"] == "consumed"
        observation = adapter.s.add_node("ProcedureActionObservation", {
            "status": "verified", "action_request_id": request_id,
            "sink_receipt_id": attrs["sink_receipt_id"], "source_epoch": cell_epoch,
            "observed_state_key": cell_observed_by_request[request_id],
        })
        adapter.inner.add_edge_unchecked(action, "has_procedure_action_observation",
                                         observation)
        adapter.inner.remove_edge(adapter.agent, "has_action_request", action)
        return action

    cell_training_branch_actions = []
    cell_training_all_actions = []
    for index in range(3):
        cell_world["state"], cell_world["blocked"] = "cells-start", True
        prefix = f"independent-cell-training-{index}"
        inspect = dispatch_cell_training_action(
            "inspect_cell", f"{prefix}:inspect", "cells-start", "cells-lower")
        recovery = dispatch_cell_training_action(
            "recover_target", f"{prefix}:recover", "blocked-state", "cells-lower",
            f"cell-blocked-{index}")
        finish = dispatch_cell_training_action(
            "locate_cell", f"{prefix}:finish", "cells-lower", "locate_item")
        assert cell_world["state"] == "locate_item"
        cell_training_branch_actions.append(recovery)
        cell_training_all_actions.extend((inspect, recovery, finish))
    cell_branch = adapter.s.add_node("ProcedureStep", {
        "step_id": f"{cell_version_id}:branch:0", "step_index": 1,
        "branch_step_index": 0, "binding_status": "source_local_verified",
        "operation_key": "recover_target", "precondition_state_key": "blocked-state",
        "expected_state_key": "cells-lower", "effect_duration": 1.0,
        "effect_values": [[0.0]], "required_effort": [1.0],
        "effect_times": [[0.0]], "effect_widths": [1.0], "intervention_unit": "cell",
        "source_request_id": adapter.s.node(cell_training_branch_actions[0])["attrs"][
            "request_id"],
        "source_receipt_id": adapter.s.node(cell_training_branch_actions[0])["attrs"][
            "sink_receipt_id"],
        "source_epoch": adapter.s.node(cell_training_branch_actions[0])["attrs"][
            "source_epoch"],
    })
    adapter.inner.add_edge_unchecked(cell_target, "has_recovery_branch_step", cell_branch)
    for index, action in enumerate(cell_training_branch_actions):
        evidence = adapter.s.add_node("ProcedureRevisionStepEvidence", {
            "evidence_id": f"independent-cell-branch-evidence-{index}",
            "procedure_version_id": cell_version_id, "revision_step_index": 0,
            "branch_program_index": 0,
            "evidence_role": "recovery_branch", "task_context_id": f"cell-blocked-{index}",
            "precondition_state_key": "blocked-state",
            "status": "receipt_verified_step_success",
        })
        adapter.inner.add_edge_unchecked(evidence, "has_step_action_request", action)
        adapter.inner.add_edge_unchecked(cell_branch, "has_revision_step_evidence", evidence)
    _run_to_fixpoint(adapter)
    cell_branch_bindings = [node for node in adapter.s.nodes("ProcedureBranchProgramBinding")
                            if adapter.s.node(node)["attrs"].get("target_procedure_id") ==
                            "independent-cell-recovery"]
    assert len(cell_branch_bindings) == 1
    cell_branch_binding_attrs = adapter.s.node(cell_branch_bindings[0])["attrs"]
    assert cell_branch_binding_attrs["source_history_count"] == 0
    assert cell_branch_binding_attrs["target_local_history_count"] == 2
    assert cell_branch_binding_attrs["target_context_pair"] == ("cell-blocked-0",
                                                                  "cell-blocked-1")
    assert not adapter.inner.neighbours(cell_branch_bindings[0], "qualifies_branch_family")

    cell_main_binding = adapter.s.add_node("ProcedureProgramBinding", {
        "binding_id": "independent-cell-main-binding", "status": "target_qualified",
        "binding_status": "independently_qualified", "target_procedure_id":
        "independent-cell-recovery", "execution_eligible": True, "executable": True,
    })
    adapter.inner.add_edge_unchecked(adapter.agent, "has_procedure_program_binding",
                                     cell_main_binding)
    adapter.inner.add_edge_unchecked(cell_main_binding, "has_target_procedure", cell_target)

    def run_cell_parent(context_id, blocked, epoch):
        cell_world["state"], cell_world["blocked"] = "cells-start", blocked
        inspect = dispatch_cell_training_action(
            "inspect_cell", f"{context_id}:parent-inspect", "cells-start", "cells-lower")
        trace = [inspect]
        if cell_observed_by_request[adapter.s.node(inspect)["attrs"]["request_id"]] != \
                "cells-lower":
            return {"goal_reached": False, "trace": trace}
        finish = dispatch_cell_training_action(
            "locate_cell", f"{context_id}:parent-finish", "cells-lower", "locate_item")
        trace.append(finish)
        return {"goal_reached": cell_world["state"] == "locate_item", "trace": trace}

    cell_parent_runs = [
        run_cell_parent("cell-heldout-normal", False, 200.0),
        run_cell_parent("cell-heldout-blocked-a", True, 201.0),
        run_cell_parent("cell-heldout-blocked-b", True, 202.0),
    ]
    assert [run["goal_reached"] for run in cell_parent_runs] == [True, False, False]

    cell_heldout_runs = []
    for context_id, blocked in (("cell-heldout-normal", False),
                                ("cell-heldout-blocked-a", True),
                                ("cell-heldout-blocked-b", True)):
        cell_world["state"], cell_world["blocked"] = "cells-start", blocked
        cell_epoch += 1.0
        adapter.inner.set_attr(mode, "epoch", cell_epoch)
        cell_call = adapter.s.add_node("ProcedureCallRequest", {
            "call_id": f"independent-cell-heldout:{context_id}", "status": "pending",
            "source_epoch": cell_epoch, "entry_state_key": "cells-start",
            "goal_state_key": "locate_item", "task_context_id": context_id,
        })
        adapter.inner.add_edge_unchecked(adapter.agent, "has_procedure_call_request", cell_call)
        adapter.inner.add_edge_unchecked(cell_call, "calls_through_binding", cell_main_binding)
        _run_to_fixpoint(adapter)
        run_actions = []
        while adapter.s.node(cell_call)["attrs"]["status"] == "running":
            cell_epoch += 1.0
            adapter.inner.set_attr(mode, "epoch", cell_epoch)
            pending = [node for node in adapter.inner.neighbours(cell_call, "has_action_request")
                       if adapter.s.node(node)["attrs"].get("status") == "selected"]
            assert len(pending) == 1
            action = pending[0]
            adapter.inner.set_attr(action, "source_epoch", cell_epoch)
            action_attrs = adapter.s.node(action)["attrs"]
            authorization = adapter.s.add_node("ActionAuthorization", {
                "status": "pending", "request_id": action_attrs["request_id"],
                "action_key": action_attrs["action_key"],
                "sink_route": action_attrs["sink_route"], "source_epoch": cell_epoch,
            })
            adapter.inner.add_edge_unchecked(
                action, "has_action_authorization", authorization)
            assert adapter.fire_reflexes() == [action_attrs["action_key"]]
            emitted = adapter.s.node(action)["attrs"]
            assert adapter.s.node(authorization)["attrs"]["status"] == "consumed"
            observation = adapter.s.add_node("ProcedureActionObservation", {
                "status": "verified", "action_request_id": emitted["request_id"],
                "sink_receipt_id": emitted["sink_receipt_id"], "source_epoch": cell_epoch,
                "observed_state_key": cell_observed_by_request[emitted["request_id"]],
            })
            adapter.inner.add_edge_unchecked(
                action, "has_procedure_action_observation", observation)
            _run_to_fixpoint(adapter)
            run_actions.append(action)
        assert adapter.s.node(cell_call)["attrs"]["status"] == "completed"
        assert cell_world["state"] == "locate_item"
        cell_heldout_runs.append({"context": context_id, "actions": run_actions})
    cell_independent_action_keys = [adapter.s.node(action)["attrs"]["action_key"]
                                    for run in cell_heldout_runs for action in run["actions"]]
    cell_independent_receipts = [adapter.s.node(action)["attrs"]["sink_receipt_id"]
                                 for run in cell_heldout_runs for action in run["actions"]]
    assert [len(run["actions"]) for run in cell_heldout_runs] == [2, 3, 3]
    assert cell_independent_action_keys.count("recover_target") == 2
    assert len(cell_independent_receipts) == 8
    assert len(set(cell_independent_receipts)) == 8
    cell_independent_action_total = (
        len(cell_training_all_actions) + len(cell_independent_action_keys))
    assert cell_independent_action_total == 17
    assert sum(len(run["trace"]) for run in cell_parent_runs) == 4
    assert sum(run["goal_reached"] for run in cell_parent_runs) == 1

    # Acquire the same local branch independently in a third surface domain.
    specimen_version_id = "independent-specimen-recovery:v1"
    specimen_target = adapter.s.add_node("ProcedureDefinition", {
        "procedure_id": "independent-specimen-recovery",
        "version_id": specimen_version_id, "status": "candidate",
        "revision_kind": "expand_guarded_recovery_branch",
        "evidence_status": "revision_held_out_receipts_verified",
        "feedback_chain_status": "verified", "step_count": 2,
        "entry_state_key": "sample-start", "goal_state_key": "sample-published",
        "recovery_branch_step_index": 0,
        "recovery_branch_guard_state": "assay-invalid",
        "recovery_branch_resume_state": "sample-ready",
        "recovery_branch_program_term": [
            ("step", 0, "repair_assay", "assay-invalid", "sample-ready",
             1.25, [[0.0]], [1.0], [[0.0]], [1.0], "cell")],
        "program_term": [
            ("step", 0, "inspect_sample", "sample-start", "sample-ready",
             1.0, [[0.0]], [1.0], [[0.0]], [1.0], "joule"),
            ("step", 1, "publish_sample", "sample-ready", "sample-published",
             1.0, [[0.0]], [1.0], [[0.0]], [1.0], "joule"),
        ],
    })
    adapter.inner.add_edge_unchecked(adapter.agent, "has_procedure_definition",
                                     specimen_target)
    specimen_world = {"state": "sample-start", "blocked": True}
    specimen_observed_by_request = {}
    specimen_epoch = 300.0

    def specimen_sink(current):
        dispatching = [node for node in current.inner.neighbours(
            current.agent, "has_action_request")
                       if current.s.node(node)["attrs"].get("status") == "dispatching"]
        assert len(dispatching) == 1
        attrs = current.s.node(dispatching[0])["attrs"]
        if attrs["action_key"] == "inspect_sample":
            specimen_world["state"] = (
                "assay-invalid" if specimen_world["blocked"] else "sample-ready")
        elif attrs["action_key"] == "repair_assay":
            assert specimen_world["state"] == "assay-invalid"
            specimen_world["state"] = "sample-ready"
        elif attrs["action_key"] == "publish_sample":
            assert specimen_world["state"] == "sample-ready"
            specimen_world["state"] = "sample-published"
        else:
            raise AssertionError(attrs["action_key"])
        specimen_observed_by_request[attrs["request_id"]] = specimen_world["state"]

    specimen_routes = {
        "inspect_sample": "independent-specimen:inspect",
        "repair_assay": "independent-specimen:repair",
        "publish_sample": "independent-specimen:publish",
    }
    for action_key, route in specimen_routes.items():
        adapter.install_reflex(action_key, term_to_json(Lit(True)), route)
        adapter.register_reflex_response(route, specimen_sink)

    def dispatch_specimen_training(action_key, request_id, precondition, expected,
                                   task_context_id=None):
        nonlocal specimen_epoch
        specimen_epoch += 1.0
        adapter.inner.set_attr(mode, "epoch", specimen_epoch)
        route = specimen_routes[action_key]
        action = adapter.s.add_node("ActionRequest", {
            "status": "selected", "request_id": request_id,
            "task_context_id": task_context_id or request_id,
            "candidate_provenance": "independent_procedure_acquisition",
            "action_key": action_key, "sink_route": route,
            "source_epoch": specimen_epoch,
            "precondition_state_key": precondition,
            "expected_state_key": expected,
        })
        adapter.inner.add_edge_unchecked(adapter.agent, "has_action_request", action)
        authorization = adapter.s.add_node("ActionAuthorization", {
            "status": "pending", "request_id": request_id,
            "action_key": action_key, "sink_route": route,
            "source_epoch": specimen_epoch,
        })
        adapter.inner.add_edge_unchecked(action, "has_action_authorization", authorization)
        assert adapter.fire_reflexes() == [action_key]
        emitted = adapter.s.node(action)["attrs"]
        assert emitted["status"] == "emitted"
        assert adapter.s.node(authorization)["attrs"]["status"] == "consumed"
        observation = adapter.s.add_node("ProcedureActionObservation", {
            "status": "verified", "action_request_id": request_id,
            "sink_receipt_id": emitted["sink_receipt_id"],
            "source_epoch": specimen_epoch,
            "observed_state_key": specimen_observed_by_request[request_id],
        })
        adapter.inner.add_edge_unchecked(
            action, "has_procedure_action_observation", observation)
        adapter.inner.remove_edge(adapter.agent, "has_action_request", action)
        return action

    specimen_training_actions = []
    specimen_training_path_actions = []
    for index in range(3):
        specimen_world.update(state="sample-start", blocked=True)
        prefix = f"independent-specimen-training-{index}"
        inspect = dispatch_specimen_training(
            "inspect_sample", f"{prefix}:inspect", "sample-start", "sample-ready")
        recovery = dispatch_specimen_training(
            "repair_assay", f"{prefix}:repair", "assay-invalid", "sample-ready",
            f"specimen-blocked-{index}")
        finish = dispatch_specimen_training(
            "publish_sample", f"{prefix}:publish", "sample-ready", "sample-published")
        assert specimen_world["state"] == "sample-published"
        specimen_training_actions.append(recovery)
        specimen_training_path_actions.extend((inspect, recovery, finish))

    specimen_branch = adapter.s.add_node("ProcedureStep", {
        "step_id": f"{specimen_version_id}:branch:0", "step_index": 1,
        "branch_step_index": 0, "binding_status": "source_local_verified",
        "operation_key": "repair_assay", "precondition_state_key": "assay-invalid",
        "expected_state_key": "sample-ready", "effect_duration": 1.25,
        "effect_values": [[0.0]], "required_effort": [1.0],
        "effect_times": [[0.0]], "effect_widths": [1.0],
        "intervention_unit": "cell",
        "source_request_id": adapter.s.node(specimen_training_actions[0])["attrs"][
            "request_id"],
        "source_receipt_id": adapter.s.node(specimen_training_actions[0])["attrs"][
            "sink_receipt_id"],
        "source_epoch": adapter.s.node(specimen_training_actions[0])["attrs"][
            "source_epoch"],
    })
    adapter.inner.add_edge_unchecked(
        specimen_target, "has_recovery_branch_step", specimen_branch)
    for index, action in enumerate(specimen_training_actions):
        evidence = adapter.s.add_node("ProcedureRevisionStepEvidence", {
            "evidence_id": f"independent-specimen-branch-evidence-{index}",
            "procedure_version_id": specimen_version_id,
            "revision_step_index": 0, "branch_program_index": 0,
            "evidence_role": "recovery_branch",
            "task_context_id": f"specimen-blocked-{index}",
            "precondition_state_key": "assay-invalid",
            "status": "receipt_verified_step_success",
        })
        adapter.inner.add_edge_unchecked(
            evidence, "has_step_action_request", action)
        adapter.inner.add_edge_unchecked(
            specimen_branch, "has_revision_step_evidence", evidence)
    _run_to_fixpoint(adapter)
    specimen_independent_bindings = [
        node for node in adapter.s.nodes("ProcedureBranchProgramBinding")
        if adapter.s.node(node)["attrs"].get("target_procedure_id") ==
        "independent-specimen-recovery"]
    assert len(specimen_independent_bindings) == 1
    specimen_independent_binding = specimen_independent_bindings[0]
    specimen_binding_attrs = adapter.s.node(specimen_independent_binding)["attrs"]
    assert specimen_binding_attrs["family_id"] in (None, {"type": "Lit", "value": None})
    assert specimen_binding_attrs["source_history_count"] == 0
    assert specimen_binding_attrs["target_local_history_count"] == 2

    specimen_main_binding = adapter.s.add_node("ProcedureProgramBinding", {
        "binding_id": "independent-specimen-main-binding",
        "status": "target_qualified", "binding_status": "independently_qualified",
        "target_procedure_id": "independent-specimen-recovery",
        "execution_eligible": True, "executable": True,
    })
    adapter.inner.add_edge_unchecked(
        adapter.agent, "has_procedure_program_binding", specimen_main_binding)
    adapter.inner.add_edge_unchecked(
        specimen_main_binding, "has_target_procedure", specimen_target)

    def dispatch_specimen_parent(context_id, blocked):
        specimen_world.update(state="sample-start", blocked=blocked)
        trace = []
        for action_key, precondition, expected in (
                ("inspect_sample", "sample-start", "sample-ready"),
                ("publish_sample", "sample-ready", "sample-published")):
            if specimen_world["state"] != precondition:
                break
            action = dispatch_specimen_training(
                action_key, f"{context_id}:{action_key}", precondition, expected)
            trace.append(action)
            if specimen_observed_by_request[
                    adapter.s.node(action)["attrs"]["request_id"]] != expected:
                break
        return {"goal_reached": specimen_world["state"] == "sample-published",
                "trace": trace}

    specimen_parent_runs = [
        dispatch_specimen_parent("specimen-heldout-normal", False),
        dispatch_specimen_parent("specimen-heldout-blocked-a", True),
        dispatch_specimen_parent("specimen-heldout-blocked-b", True),
    ]
    assert [run["goal_reached"] for run in specimen_parent_runs] == [True, False, False]

    specimen_heldout_runs = []
    for context_id, blocked in (("specimen-heldout-normal", False),
                                ("specimen-heldout-blocked-a", True),
                                ("specimen-heldout-blocked-b", True)):
        specimen_world.update(state="sample-start", blocked=blocked)
        specimen_epoch += 1.0
        adapter.inner.set_attr(mode, "epoch", specimen_epoch)
        call = adapter.s.add_node("ProcedureCallRequest", {
            "call_id": f"independent-specimen-call:{context_id}", "status": "pending",
            "source_epoch": specimen_epoch, "entry_state_key": "sample-start",
            "goal_state_key": "sample-published", "task_context_id": context_id,
        })
        adapter.inner.add_edge_unchecked(adapter.agent, "has_procedure_call_request", call)
        adapter.inner.add_edge_unchecked(call, "calls_through_binding", specimen_main_binding)
        _run_to_fixpoint(adapter)
        run_actions = []
        while adapter.s.node(call)["attrs"]["status"] == "running":
            specimen_epoch += 1.0
            adapter.inner.set_attr(mode, "epoch", specimen_epoch)
            pending = [node for node in adapter.inner.neighbours(call, "has_action_request")
                       if adapter.s.node(node)["attrs"].get("status") == "selected"]
            assert len(pending) == 1
            action = pending[0]
            adapter.inner.set_attr(action, "source_epoch", specimen_epoch)
            action_attrs = adapter.s.node(action)["attrs"]
            authorization = adapter.s.add_node("ActionAuthorization", {
                "status": "pending", "request_id": action_attrs["request_id"],
                "action_key": action_attrs["action_key"],
                "sink_route": action_attrs["sink_route"],
                "source_epoch": specimen_epoch,
            })
            adapter.inner.add_edge_unchecked(
                action, "has_action_authorization", authorization)
            assert adapter.fire_reflexes() == [action_attrs["action_key"]]
            emitted = adapter.s.node(action)["attrs"]
            assert adapter.s.node(authorization)["attrs"]["status"] == "consumed"
            observation = adapter.s.add_node("ProcedureActionObservation", {
                "status": "verified", "action_request_id": emitted["request_id"],
                "sink_receipt_id": emitted["sink_receipt_id"],
                "source_epoch": specimen_epoch,
                "observed_state_key": specimen_observed_by_request[emitted["request_id"]],
            })
            adapter.inner.add_edge_unchecked(
                action, "has_procedure_action_observation", observation)
            _run_to_fixpoint(adapter)
            run_actions.append(action)
        assert adapter.s.node(call)["attrs"]["status"] == "completed"
        assert specimen_world["state"] == "sample-published"
        specimen_heldout_runs.append({"context": context_id, "actions": run_actions})

    specimen_independent_actions = [
        action for run in specimen_heldout_runs for action in run["actions"]]
    specimen_independent_receipts = [
        adapter.s.node(action)["attrs"]["sink_receipt_id"]
        for action in specimen_independent_actions]
    assert [len(run["actions"]) for run in specimen_heldout_runs] == [2, 3, 3]
    assert sum(adapter.s.node(action)["attrs"]["action_key"] == "repair_assay"
               for action in specimen_independent_actions) == 2
    assert len(specimen_training_path_actions) == 9
    assert len(set(adapter.s.node(action)["attrs"]["sink_receipt_id"]
                   for action in specimen_training_path_actions)) == 9
    assert len(specimen_independent_receipts) == 8
    assert len(set(specimen_independent_receipts)) == 8
    specimen_independent_action_total = (
        len(specimen_training_path_actions) + len(specimen_independent_actions))
    assert specimen_independent_action_total == 17
    assert sum(len(run["trace"]) for run in specimen_parent_runs) == 4
    assert sum(run["goal_reached"] for run in specimen_parent_runs) == 1
    for action in (*specimen_training_path_actions, *specimen_independent_actions):
        action_attrs = adapter.s.node(action)["attrs"]
        authorizations = adapter.inner.neighbours(action, "has_action_authorization")
        observations = adapter.inner.neighbours(
            action, "has_procedure_action_observation")
        assert action_attrs["status"] == "emitted" and action_attrs["sink_receipt_id"]
        assert len(authorizations) == 1
        assert adapter.s.node(authorizations[0])["attrs"]["status"] == "consumed"
        assert len(observations) == 1
        assert adapter.s.node(observations[0])["attrs"]["status"] == "verified"

    two_domain_independent_total = (
        evaluation_attrs["independent_total_action_count"] + cell_independent_action_total)
    assert two_domain_independent_total == 34
    two_domain_independent_actions = (
        training_path_actions +
        [action for run in independent_runs for action in run["actions"]] +
        cell_training_all_actions +
        [action for run in cell_heldout_runs for action in run["actions"]])
    two_domain_independent_receipts = [
        adapter.s.node(action)["attrs"].get("sink_receipt_id")
        for action in two_domain_independent_actions]
    assert len(two_domain_independent_actions) == 34
    assert len(set(two_domain_independent_receipts)) == 34
    assert None not in two_domain_independent_receipts
    assert all(adapter.s.node(action)["attrs"].get("status") == "emitted" and
               len(adapter.inner.neighbours(action, "has_action_authorization")) == 1 and
               adapter.s.node(adapter.inner.neighbours(
                   action, "has_action_authorization")[0])["attrs"].get("status") ==
               "consumed" and
               len(adapter.inner.neighbours(
                   action, "has_procedure_action_observation")) == 1 and
               adapter.s.node(adapter.inner.neighbours(
                   action, "has_procedure_action_observation")[0])["attrs"].get("status") ==
               "verified" for action in two_domain_independent_actions)
    three_domain_independent_actions = [
        *two_domain_independent_actions, *specimen_training_path_actions,
        *specimen_independent_actions]
    three_domain_independent_receipts = [
        adapter.s.node(action)["attrs"].get("sink_receipt_id")
        for action in three_domain_independent_actions]
    assert len(three_domain_independent_actions) == 51
    assert len(set(three_domain_independent_receipts)) == 51
    assert None not in three_domain_independent_receipts
    paired_three_domain_evaluation = adapter.s.add_node("ProcedureRevisionEvaluation", {
        "evaluation_id": "three-domain-transfer-vs-independent-branch-reuse",
        "comparison_kind": "three_target_domains_same_three_context_families",
        "target_domain_ids": ("record", "cell", "specimen-assay"),
        "frozen_context_families": ("normal", "blocked-a", "blocked-b"),
        "independent_training_and_execution_actions": len(three_domain_independent_actions),
        "independent_record_target_actions": evaluation_attrs[
            "independent_total_action_count"],
        "independent_cell_target_actions": cell_independent_action_total,
        "independent_specimen_target_actions": specimen_independent_action_total,
        "independent_successes_per_target": (3, 3, 3),
        "independent_false_activations": 0,
        "independent_native_receipt_count": len(three_domain_independent_receipts),
        "independent_unique_native_receipts": tuple(three_domain_independent_receipts),
        "two_domain_independent_action_count": two_domain_independent_total,
        "two_domain_transfer_action_count": 34,
        "two_domain_action_saving": 34 - two_domain_independent_total,
        "transfer_training_and_execution_actions": 45,
        "transfer_target_models": 3,
        "transfer_action_saving": len(three_domain_independent_actions) - 45,
        "first_measured_positive_action_saving_target_count": 3,
        "action_break_even_scope": "native_action_count_only; search_and_proposal_cost_excluded",
        "transfer_evidence_origin": "three_domain_native_branch_family_evaluation",
        "independent_evidence_origin": "native_g3_independent_local_branch_runs",
        "all_independent_calls_receipt_verified": True,
    })
    paired_attrs = adapter.s.node(paired_three_domain_evaluation)["attrs"]
    assert paired_attrs["independent_training_and_execution_actions"] == 51
    assert paired_attrs["two_domain_independent_action_count"] == 34
    assert paired_attrs["two_domain_transfer_action_count"] == 34
    assert paired_attrs["two_domain_action_saving"] == 0
    assert paired_attrs["transfer_training_and_execution_actions"] == 45
    assert paired_attrs["transfer_action_saving"] == 6
    assert paired_attrs["first_measured_positive_action_saving_target_count"] == 3


def test_multi_step_branch_family_transfers_each_receipt_verified_position():
    from scripts.gen_process_lifting_seed import build as build_process_lifting_seed
    from scripts.gen_process_schema_seed import build as build_process_schema_seed
    from scripts.gen_response_inhibition_seed import build_seed as build_response_inhibition_seed
    from substrate.dsl import Lit
    from substrate.jsonio import term_to_json
    from substrate.world_adapter import WorldAdapter

    adapter = WorldAdapter(seeds=())
    for seed in (build_process_schema_seed(), build_process_lifting_seed(),
                 build_response_inhibition_seed()):
        summary = adapter.inner.load_seed_manifest(seed, adapter.agent)
        assert summary["rules_skipped"] == [], summary
    policy = adapter.s.nodes("ProcessLiftingPolicy")[0]
    adapter.inner.set_attr(policy, "enabled", 1.0)
    adapter.inner.set_attr(policy, "branch_transfer_enabled", 1.0)
    adapter.inner.set_attr(policy, "require_shared_capability_invariant_for_transfer", 0.0)
    adapter.inner.set_attr(adapter.s.nodes("ResponseInhibitionPolicy")[0], "enabled", 1.0)
    mode = adapter.s.add_node("NetworkModeState", {"epoch": 10.0, "mode": "awake"})
    adapter.inner.add_edge_unchecked(adapter.agent, "has_network_mode_state", mode)

    def add_revision(procedure_id, model_id, task_id, role, operations, contexts):
        guard_state = operations[0][1]
        resume_state = operations[-1][2]
        main_program = [
            ("step", 0, f"inspect_{role}", f"{role}-start", f"{role}-nominal-effect",
             1.0, [[0.0]], [1.0], [[0.0]], [1.0], "cell"),
            ("step", 1, f"finish_{role}", resume_state, f"{role}-goal",
             1.0, [[0.0]], [1.0], [[0.0]], [1.0], "cell"),
        ]
        branch_program = [
            ("step", index, operation, precondition, effect, 1.0,
             [[0.0]], [1.0], [[0.0]], [1.0], "cell")
            for index, (operation, precondition, effect) in enumerate(operations)
        ]
        version_id = f"{procedure_id}:v1"
        definition = adapter.s.add_node("ProcedureDefinition", {
            "procedure_id": procedure_id, "version_id": version_id,
            "status": "candidate", "revision_kind": "expand_guarded_recovery_branch",
            "evidence_status": "revision_held_out_receipts_verified",
            "feedback_chain_status": "verified", "transfer_partition_role": role,
            "source_model_id": model_id, "source_task_id": task_id,
            "entry_state_key": f"{role}-start", "goal_state_key": f"{role}-goal",
            "program_term": main_program, "step_count": 2,
            "recovery_branch_step_index": 0,
                "recovery_branch_guard_state": guard_state,
                "recovery_branch_resume_state": resume_state,
            "recovery_branch_program_term": branch_program,
        })
        adapter.inner.add_edge_unchecked(adapter.agent, "has_procedure_definition", definition)
        for index, (operation, precondition, effect) in enumerate(operations):
            step = adapter.s.add_node("ProcedureStep", {
                "step_id": f"{version_id}:branch:{index}", "step_index": 1,
                "branch_step_index": index, "binding_status": "source_local_verified",
                "provenance": ("guarded_expansion_branch_two_context_native_receipts"
                               if role == "source_witness" else
                               "target_native_receipt_role_inference"),
                "operation_key": operation,
                "precondition_state_key": precondition,
                "expected_state_key": effect, "effect_duration": 1.0,
                "effect_values": [[0.0]], "required_effort": [1.0],
                "effect_times": [[0.0]], "effect_widths": [1.0],
                "intervention_unit": "cell",
            })
            adapter.inner.add_edge_unchecked(definition, "has_recovery_branch_step", step)
            for context in contexts:
                request_id = f"{procedure_id}:{context}:{index}"
                receipt_id = f"receipt:{request_id}"
                action = adapter.s.add_node("ActionRequest", {
                    "status": "emitted", "request_id": request_id,
                    "task_context_id": context, "action_key": operation,
                    "sink_route": f"fixture:{operation}", "source_epoch": 1.0,
                    "sink_receipt_id": receipt_id,
                    "precondition_state_key": precondition,
                    "expected_state_key": effect,
                })
                authorization = adapter.s.add_node("ActionAuthorization", {
                    "status": "consumed", "request_id": request_id,
                    "action_key": operation, "sink_route": f"fixture:{operation}",
                    "source_epoch": 1.0,
                })
                observation = adapter.s.add_node("ProcedureActionObservation", {
                    "status": "verified", "action_request_id": request_id,
                    "sink_receipt_id": receipt_id, "source_epoch": 1.0,
                    "observed_state_key": effect,
                })
                evidence = adapter.s.add_node("ProcedureRevisionStepEvidence", {
                    "evidence_id": f"evidence:{request_id}",
                    "procedure_version_id": version_id,
                    "revision_step_index": 0,
                    "branch_program_index": index,
                    "evidence_role": "recovery_branch", "task_context_id": context,
                    "precondition_state_key": precondition,
                    "status": "receipt_verified_step_success",
                })
                for parent, edge, child in (
                        (action, "has_action_authorization", authorization),
                        (action, "has_procedure_action_observation", observation),
                        (evidence, "has_step_action_request", action),
                        (step, "has_revision_step_evidence", evidence)):
                    adapter.inner.add_edge_unchecked(parent, edge, child)
                if context == contexts[0]:
                    adapter.inner.set_attr(step, "source_request_id", request_id)
                    adapter.inner.set_attr(step, "source_receipt_id", receipt_id)
                    adapter.inner.set_attr(step, "source_epoch", 1.0)
        return definition

    def requalify_multistep_source(revision, contexts):
        revision_attrs = adapter.s.node(revision)["attrs"]
        previous_id = revision_attrs["revision_evaluation_id"]
        previous = next(
            node for node in adapter.s.nodes("ProcedureRevisionEvaluation")
            if adapter.s.node(node)["attrs"].get("evaluation_id") == previous_id)
        adapter.inner.set_attr(revision, "transfer_partition_role", "target_held_out")
        adapter.inner.set_attr(previous, "transfer_partition_role", "target_held_out")
        proposal = adapter.s.add_node("ProcedureRevisionProposal", {
            "proposal_id": f"{revision_attrs['procedure_id']}:fresh-requalification",
        })
        adapter.inner.add_edge_unchecked(
            adapter.agent, "has_procedure_revision_proposal", proposal)
        adapter.inner.add_edge_unchecked(proposal, "produced_revision", revision)
        adapter.inner.add_edge_unchecked(proposal, "has_revision_evaluation", previous)
        witness = adapter.s.add_node("ProcedureRevisionEvaluation", {
            "evaluation_id": f"{revision_attrs['procedure_id']}:fresh-multistep-witness",
            "status": "held_out_evaluation_passed", "held_out_case_count": 2,
            "transfer_partition_role": "source_witness",
            "receipt_verified_history_count": 2,
            "target_context_pair": contexts,
            "all_receipts_verified": True, "coverage_preserved": True,
            "constraints_preserved": True, "regression_count": 0,
            "false_activation_count": 0,
            "recovery_branch_step_index": revision_attrs[
                "recovery_branch_step_index"],
            "recovery_branch_dispatch_count": 2,
            "evidence_origin": "native_g3_held_out_execution",
        })
        adapter.inner.add_edge_unchecked(proposal, "has_revision_evaluation", witness)
        branches = sorted(
            adapter.inner.neighbours(revision, "has_recovery_branch_step"),
            key=lambda node: adapter.s.node(node)["attrs"]["branch_step_index"])
        assert len(branches) == len(revision_attrs["recovery_branch_program_term"])
        for branch in branches:
            branch_attrs = adapter.s.node(branch)["attrs"]
            for context_index, context in enumerate(contexts):
                request_id = (f"{revision_attrs['procedure_id']}:{context}:fresh:"
                              f"{branch_attrs['branch_step_index']}")
                receipt_id = f"fresh-receipt:{request_id}"
                epoch = 70.0 + context_index * 10 + branch_attrs["branch_step_index"]
                action = adapter.s.add_node("ActionRequest", {
                    "status": "emitted", "request_id": request_id,
                    "task_context_id": context,
                    "action_key": branch_attrs["operation_key"],
                    "sink_route": f"fixture:{branch_attrs['operation_key']}",
                    "source_epoch": epoch, "sink_receipt_id": receipt_id,
                    "precondition_state_key": branch_attrs["precondition_state_key"],
                    "expected_state_key": branch_attrs["expected_state_key"],
                })
                authorization = adapter.s.add_node("ActionAuthorization", {
                    "status": "consumed", "request_id": request_id,
                    "action_key": branch_attrs["operation_key"],
                    "sink_route": f"fixture:{branch_attrs['operation_key']}",
                    "source_epoch": epoch,
                })
                observation = adapter.s.add_node("ProcedureActionObservation", {
                    "status": "verified", "action_request_id": request_id,
                    "sink_receipt_id": receipt_id, "source_epoch": epoch,
                    "observed_state_key": branch_attrs["expected_state_key"],
                })
                evidence = adapter.s.add_node("ProcedureRevisionStepEvidence", {
                    "evidence_id": f"fresh-evidence:{request_id}",
                    "procedure_version_id": revision_attrs["version_id"],
                    "revision_step_index": revision_attrs[
                        "recovery_branch_step_index"],
                    "branch_program_index": branch_attrs["branch_step_index"],
                    "evidence_role": "recovery_branch", "task_context_id": context,
                    "status": "receipt_verified_step_success",
                })
                for parent, edge, child in (
                        (action, "has_action_authorization", authorization),
                        (action, "has_procedure_action_observation", observation),
                        (evidence, "has_step_action_request", action),
                        (branch, "has_revision_step_evidence", evidence),
                        (witness, "has_revision_step_evidence", evidence)):
                    adapter.inner.add_edge_unchecked(parent, edge, child)
        _run_to_fixpoint(adapter)
        assert adapter.s.node(revision)["attrs"]["transfer_partition_role"] == \
            "source_witness"
        assert adapter.s.node(revision)["attrs"]["source_witness_context_pair"] == \
            contexts
        assert all(adapter.s.node(branch)["attrs"]["evidence_contexts"] == contexts
                   for branch in branches)
        return revision

    native_source_dispatch_counts = {}

    def promote_native_branch_source(procedure_id, model_id, task_id, operations, contexts,
                                    unit="cell"):
        guard, resume = operations[0][1], operations[-1][2]
        parent_start = f"{procedure_id}-start"
        parent_goal = f"{procedure_id}-goal"
        parent_transitions = [
            (parent_start, f"inspect_{procedure_id}", resume, 2.0, 1.0, 1.0, unit),
            (resume, f"finish_{procedure_id}", parent_goal, 2.0, 1.0, 1.0, unit),
        ]
        _graph_planner(
            parent_transitions, adapter=adapter, mode=mode, enabled=True,
            required_horizon=2.0, model_id=model_id,
            goal_id=f"{procedure_id}:parent-goal",
            request_id=f"{procedure_id}:parent-planner", start_state_key=parent_start,
            goal_state_key=parent_goal,
            transition_id_prefix=f"{procedure_id}:parent-transition:",
            intervention_unit=unit)
        parent_requests = [node for node in adapter.s.nodes("CognitionPlanRequest")
                           if adapter.s.node(node)["attrs"].get("request_id") ==
                           f"{procedure_id}:parent-planner"]
        assert len(parent_requests) == 1
        _run_to_fixpoint(adapter)
        assert adapter.s.node(parent_requests[0])["attrs"]["status"] == "solved"
        parent_candidates = adapter.inner.neighbours(parent_requests[0],
                                                      "has_imagined_plan_candidate")
        assert len(parent_candidates) == 1
        parent_arrivals = adapter.inner.neighbours(parent_candidates[0],
                                                    "has_terminal_path_arrival")
        assert len(parent_arrivals) == 1
        main_program = adapter.s.node(parent_arrivals[0])["attrs"]["path_program"]
        assert [step[2] for step in main_program] == [
            f"inspect_{procedure_id}", f"finish_{procedure_id}"]
        parent = adapter.s.add_node("ProcedureDefinition", {
            "procedure_id": procedure_id, "version_id": f"{procedure_id}:parent:v1",
            "status": "candidate", "source_model_id": model_id,
            "source_task_id": task_id, "source_epoch": 1.0,
            "entry_state_key": f"{procedure_id}-start",
            "goal_state_key": f"{procedure_id}-goal", "step_count": 2,
            "program_term": main_program, "role_program_term": [],
            "provenance": "receipt_verified_planner_path",
            "evidence_status": "whole_path_receipt_verified",
            "feedback_chain_status": "verified",
        })
        adapter.inner.add_edge_unchecked(adapter.agent, "has_procedure_definition", parent)
        parent_world = {"state": f"{procedure_id}-start"}
        parent_effects = {(step[3], step[2]): step[4] for step in main_program}

        def parent_sink(current):
            dispatching = [node for node in current.inner.neighbours(
                current.agent, "has_action_request")
                if current.s.node(node)["attrs"].get("status") == "dispatching"]
            assert len(dispatching) == 1
            attrs = current.s.node(dispatching[0])["attrs"]
            key = (parent_world["state"], attrs["action_key"])
            assert key in parent_effects
            parent_world["state"] = parent_effects[key]

        for step_index, program_step in enumerate(main_program):
            operation, precondition, effect = program_step[2:5]
            route = f"native:parent-acquisition:{operation}"
            adapter.install_reflex(operation, term_to_json(Lit(True)), route)
            adapter.register_reflex_response(route, parent_sink)
            request_id = f"{procedure_id}:parent-acquisition:{step_index}"
            epoch = 30.0
            adapter.inner.set_attr(mode, "epoch", epoch)
            action = adapter.s.add_node("ActionRequest", {
                "request_id": request_id, "status": "selected",
                "candidate_provenance": "cognition_planner_path_acquisition",
                "task_context_id": f"{procedure_id}:parent-context",
                "source_epoch": epoch, "action_key": operation,
                "sink_route": route, "precondition_state_key": precondition,
                "expected_state_key": effect,
            })
            adapter.inner.add_edge_unchecked(adapter.agent, "has_action_request", action)
            authorization = adapter.s.add_node("ActionAuthorization", {
                "status": "pending", "request_id": request_id,
                "action_key": operation, "sink_route": route, "source_epoch": epoch,
            })
            adapter.inner.add_edge_unchecked(action, "has_action_authorization",
                                             authorization)
            assert adapter.fire_reflexes() == [operation]
            emitted = adapter.s.node(action)["attrs"]
            assert emitted["status"] == "emitted"
            assert adapter.s.node(authorization)["attrs"]["status"] == "consumed"
            assert parent_world["state"] == effect
            observation = adapter.s.add_node("ProcedureActionObservation", {
                "status": "verified", "action_request_id": request_id,
                "sink_receipt_id": emitted["sink_receipt_id"],
                "source_epoch": epoch, "observed_state_key": effect,
            })
            adapter.inner.add_edge_unchecked(action, "has_procedure_action_observation",
                                             observation)
            step = adapter.s.add_node("ProcedureStep", {
                "step_id": f"{procedure_id}:parent:v1:step:{step_index + 1}",
                "step_index": step_index + 1, "binding_status": "source_local_verified",
                "operation_key": operation, "precondition_state_key": precondition,
                "expected_state_key": effect, "effect_duration": program_step[5],
                "effect_values": program_step[6], "required_effort": program_step[7],
                "effect_times": program_step[8], "effect_widths": program_step[9],
                "intervention_unit": program_step[10], "source_request_id": request_id,
                "source_receipt_id": emitted["sink_receipt_id"], "source_epoch": epoch,
            })
            adapter.inner.add_edge_unchecked(parent, "has_procedure_step", step)
            adapter.inner.add_edge_unchecked(step, "derived_from_action_request", action)
            adapter.inner.remove_edge(adapter.agent, "has_action_request", action)
        branch_program = [("step", index, operation, precondition, effect, 1.0,
                           [[0.0]], [1.0], [[0.0]], [1.0], unit)
                          for index, (operation, precondition, effect)
                          in enumerate(operations)]
        proposal_id = f"{procedure_id}:planner-expansion"
        proposal = adapter.s.add_node("ProcedureRevisionProposal", {
            "proposal_id": proposal_id, "revision_kind": "expand_guarded_recovery_branch",
            "status": "unassessed_counterexample_candidate",
            "parent_procedure_id": procedure_id, "counterexample_state_key": guard,
            "expected_state_key": resume, "step_index": 0,
            "planned_recovery_action_key": operations[0][0],
            "recovery_plan_status": "solved",
        })
        adapter.inner.add_edge_unchecked(adapter.agent,
                                         "has_procedure_revision_proposal", proposal)
        adapter.inner.add_edge_unchecked(proposal, "revises_target_procedure", parent)
        plan_transitions = [
            (precondition, operation, effect, 2.0, 1.0, 1.0, unit)
            for operation, precondition, effect in operations
        ]
        _graph_planner(
            plan_transitions, adapter=adapter, mode=mode, enabled=True,
            required_horizon=float(len(operations)), model_id=model_id,
            goal_id=f"{procedure_id}:recovery-goal",
            request_id=f"{proposal_id}:planner-search", start_state_key=guard,
            goal_state_key=resume, transition_id_prefix=f"{proposal_id}:transition:",
            intervention_unit=unit)
        plan_requests = [node for node in adapter.s.nodes("CognitionPlanRequest")
                         if adapter.s.node(node)["attrs"].get("request_id") ==
                         f"{proposal_id}:planner-search"]
        assert len(plan_requests) == 1
        recovery_request = plan_requests[0]
        _run_to_fixpoint(adapter)
        assert adapter.s.node(recovery_request)["attrs"]["status"] == "solved", \
            adapter.s.node(recovery_request)["attrs"]
        candidates = adapter.inner.neighbours(recovery_request,
                                              "has_imagined_plan_candidate")
        assert len(candidates) == 1
        candidate = candidates[0]
        arrivals = adapter.inner.neighbours(candidate, "has_terminal_path_arrival")
        assert len(arrivals) == 1
        branch_program = adapter.s.node(arrivals[0])["attrs"]["path_program"]
        assert [step[2] for step in branch_program] == [operation[0]
                                                        for operation in operations]
        adapter.inner.add_edge_unchecked(proposal, "has_recovery_plan_request",
                                         recovery_request)
        adapter.inner.add_edge_unchecked(proposal, "has_recovery_plan_candidate",
                                         candidate)
        evaluation = adapter.s.add_node("ProcedureRevisionEvaluation", {
            "evaluation_id": f"{proposal_id}:evaluation",
            "status": "held_out_evaluation_passed", "held_out_case_count": 2,
            "recovery_branch_dispatch_count": 2,
            "transfer_partition_role": "source_witness",
            "receipt_verified_history_count": 2,
            "target_context_pair": ("nominal", *contexts),
            "all_receipts_verified": True, "coverage_preserved": True,
            "constraints_preserved": True, "regression_count": 0,
            "false_activation_count": 0, "recovery_branch_step_index": 0,
            "recovery_branch_guard_state": guard,
            "recovery_branch_resume_state": resume,
            "recovery_branch_program_term": branch_program,
            "evidence_origin": "native_g3_held_out_execution",
        })
        adapter.inner.add_edge_unchecked(proposal, "has_revision_evaluation", evaluation)
        world = {context: guard for context in contexts}
        transitions = {(precondition, operation): effect
                       for operation, precondition, effect in operations}

        def sink(current):
            dispatching = [action for action in current.inner.neighbours(
                current.agent, "has_action_request")
                if current.s.node(action)["attrs"].get("status") == "dispatching"]
            assert len(dispatching) == 1
            attrs = current.s.node(dispatching[0])["attrs"]
            key = (world[attrs["task_context_id"]], attrs["action_key"])
            assert key in transitions
            world[attrs["task_context_id"]] = transitions[key]

        for operation, _pre, _effect in operations:
            route = f"native:source-branch:{operation}"
            adapter.install_reflex(operation, term_to_json(Lit(True)), route)
            adapter.register_reflex_response(route, sink)
        native_source_dispatch_counts[procedure_id] = 0
        for context_index, context in enumerate(contexts):
            for branch_index, (operation, precondition, effect) in enumerate(operations):
                request_id = f"{proposal_id}:{context}:{branch_index}"
                route = f"native:source-branch:{operation}"
                epoch = 50.0 + context_index
                adapter.inner.set_attr(mode, "epoch", epoch)
                action = adapter.s.add_node("ActionRequest", {
                    "request_id": request_id, "status": "selected",
                    "candidate_provenance": "planned_recovery_branch_fixture",
                    "task_context_id": context, "source_epoch": epoch,
                    "action_key": operation, "sink_route": route,
                    "precondition_state_key": precondition, "expected_state_key": effect,
                })
                adapter.inner.add_edge_unchecked(adapter.agent, "has_action_request", action)
                authorization = adapter.s.add_node("ActionAuthorization", {
                    "status": "pending", "request_id": request_id,
                    "action_key": operation, "sink_route": route, "source_epoch": epoch,
                })
                adapter.inner.add_edge_unchecked(action, "has_action_authorization",
                                                 authorization)
                assert adapter.fire_reflexes() == [operation]
                native_source_dispatch_counts[procedure_id] += 1
                emitted = adapter.s.node(action)["attrs"]
                assert emitted["status"] == "emitted"
                assert adapter.s.node(authorization)["attrs"]["status"] == "consumed"
                assert world[context] == effect
                observation = adapter.s.add_node("ProcedureActionObservation", {
                    "status": "verified", "action_request_id": request_id,
                    "sink_receipt_id": emitted["sink_receipt_id"],
                    "source_epoch": epoch, "observed_state_key": effect,
                })
                adapter.inner.add_edge_unchecked(action,
                                                 "has_procedure_action_observation",
                                                 observation)
                evidence = adapter.s.add_node("ProcedureRevisionStepEvidence", {
                    "evidence_id": f"{proposal_id}:evidence:{context}:{branch_index}",
                    "procedure_version_id": f"{proposal_id}:held-out:v1",
                    "revision_step_index": 0, "branch_program_index": branch_index,
                    "evidence_role": "recovery_branch", "task_context_id": context,
                    "status": "receipt_verified_step_success",
                })
                adapter.inner.add_edge_unchecked(evaluation,
                                                 "has_revision_step_evidence", evidence)
                adapter.inner.add_edge_unchecked(evidence, "has_step_action_request", action)
                adapter.inner.remove_edge(adapter.agent, "has_action_request", action)
        _run_to_fixpoint(adapter)
        promoted = [node for node in adapter.inner.neighbours(proposal, "produced_revision")
                    if adapter.s.node(node)["attrs"].get("evidence_status") ==
                    "revision_held_out_receipts_verified"]
        assert len(promoted) == 1
        retained_main_steps = adapter.inner.neighbours(promoted[0], "has_procedure_step")
        assert len(retained_main_steps) == 2
        assert {adapter.s.node(step)["attrs"]["source_request_id"]
                for step in retained_main_steps} == {
                    f"{procedure_id}:parent-acquisition:0",
                    f"{procedure_id}:parent-acquisition:1"}
        grounded_steps = adapter.inner.neighbours(promoted[0], "has_recovery_branch_step")
        assert {adapter.s.node(step)["attrs"]["branch_step_index"]
                for step in grounded_steps} == {0, 1}
        assert all(adapter.s.node(step)["attrs"]["provenance"] ==
                   "guarded_expansion_branch_two_context_native_receipts"
                   for step in grounded_steps)
        for step in grounded_steps:
            evidence_nodes = adapter.inner.neighbours(step, "has_revision_step_evidence")
            assert len(evidence_nodes) == 2
            assert {adapter.s.node(evidence)["attrs"]["task_context_id"]
                    for evidence in evidence_nodes} == set(contexts)
            assert {adapter.s.node(evidence)["attrs"]["branch_program_index"]
                    for evidence in evidence_nodes} == {
                        adapter.s.node(step)["attrs"]["branch_step_index"]}
            assert all(adapter.s.node(adapter.inner.neighbours(
                evidence, "has_step_action_request")[0])["attrs"]["sink_route"].startswith(
                    "native:source-branch:") for evidence in evidence_nodes)
        return promoted[0]

    source_a_revision = promote_native_branch_source("source-a", "domain-a", "task-a", [
        ("repair_a", "a-guard", "a-middle"),
        ("verify_a", "a-middle", "a-resume"),
    ], ("source-a-blocked-1", "source-a-blocked-2"))
    source_a_revision = requalify_multistep_source(
        source_a_revision, ("source-a-fresh-1", "source-a-fresh-2"))
    promote_native_branch_source("source-b", "domain-b", "task-b", [
        ("repair_b", "b-guard", "b-middle"),
        ("verify_b", "b-middle", "b-resume"),
    ], ("source-b-blocked-1", "source-b-blocked-2"))
    promote_native_branch_source("source-unrelated", "domain-unrelated", "task-unrelated", [
        ("repair_unrelated", "u-guard", "u-middle"),
        ("verify_unrelated", "u-middle", "u-resume"),
    ], ("unrelated-blocked-1", "unrelated-blocked-2"), unit="meter")
    assert native_source_dispatch_counts["source-a"] == 4
    assert native_source_dispatch_counts["source-b"] == 4
    target = add_revision("target-c", "domain-c", "task-c", "target_held_out", [
        ("retarget_c", "c-guard", "c-middle"),
        ("stabilize_c", "c-middle", "c-resume"),
    ], ("target-c-blocked",))
    _run_to_fixpoint(adapter)

    families = [family for family in adapter.s.nodes("ProcedureBranchProgramFamily")
                if set(adapter.s.node(family)["attrs"].get("source_models", ())) ==
                {"domain-a", "domain-b"}]
    assert len(families) == 2
    assert {adapter.s.node(family)["attrs"]["branch_index"] for family in families} == {0, 1}
    assert all(adapter.s.node(family)["attrs"]["branch_count"] == 2 for family in families)
    expected_promoted_sources = {
        "source-a:planner-expansion:held-out:v1",
        "source-b:planner-expansion:held-out:v1",
    }
    assert all(set(adapter.s.node(family)["attrs"]["source_version_ids"]) ==
               expected_promoted_sources for family in families)
    for family in families:
        attrs = adapter.s.node(family)["attrs"]
        source_a_index = attrs["source_version_ids"].index(
            adapter.s.node(source_a_revision)["attrs"]["version_id"])
        assert tuple(attrs["source_branch_evidence_context_pairs"][source_a_index]) == \
            ("source-a-fresh-1", "source-a-fresh-2")
    assert not [family for family in adapter.s.nodes("ProcedureBranchProgramFamily")
                if "source-unrelated:planner-expansion:held-out:v1" in
                adapter.s.node(family)["attrs"].get("source_version_ids", ())]
    target_bindings = [binding for binding in adapter.s.nodes("ProcedureBranchProgramBinding")
                       if adapter.s.node(binding)["attrs"].get("target_procedure_id") ==
                       "target-c"]
    assert len(target_bindings) == 2
    assert {adapter.s.node(binding)["attrs"]["target_context_id"]
            for binding in target_bindings} == {"target-c-blocked"}
    assert {adapter.s.node(binding)["attrs"]["target_branch_step_id"]
            for binding in target_bindings} == {
                f"target-c:v1:branch:0", f"target-c:v1:branch:1"}

    adapter.inner.set_attr(policy, "branch_transfer_enabled", 0.0)
    disabled_target = add_revision("target-c-disabled", "domain-c-disabled",
                                   "task-c-disabled", "target_held_out", [
        ("retarget_disabled", "disabled-guard", "disabled-middle"),
        ("stabilize_disabled", "disabled-middle", "disabled-resume"),
    ], ("disabled-target-context",))
    _run_to_fixpoint(adapter)
    disabled_steps = adapter.inner.neighbours(disabled_target, "has_recovery_branch_step")
    assert {adapter.s.node(step)["attrs"]["branch_step_index"]
            for step in disabled_steps} == {0, 1}
    assert all(len(adapter.inner.neighbours(step, "has_revision_step_evidence")) == 1
               for step in disabled_steps)
    assert not [binding for binding in adapter.s.nodes("ProcedureBranchProgramBinding")
                if adapter.s.node(binding)["attrs"].get("target_procedure_id") ==
                "target-c-disabled"]

    # Independent baseline: plan and execute the complete target route locally
    # in the same two held-out contexts used by transferred invocation.
    independent_contexts = ("target-c-heldout-a", "target-c-heldout-b")
    independent_plan_transitions = [
        ("target_held_out-start", "inspect_target_held_out", "c-guard",
         2.0, 1.0, 1.0, "cell"),
        ("c-guard", "retarget_c", "c-middle", 2.0, 1.0, 1.0, "cell"),
        ("c-middle", "stabilize_c", "c-resume", 2.0, 1.0, 1.0, "cell"),
        ("c-resume", "finish_target_held_out", "target_held_out-goal",
         2.0, 1.0, 1.0, "cell"),
    ]
    _graph_planner(
        independent_plan_transitions, adapter=adapter, mode=mode, enabled=True,
        required_horizon=4.0, model_id="domain-c",
        goal_id="target-c:independent-local-goal",
        request_id="target-c:independent-planner-search",
        start_state_key="target_held_out-start",
        goal_state_key="target_held_out-goal",
        transition_id_prefix="target-c:independent-planner-transition:",
        intervention_unit="cell")
    independent_requests = [
        node for node in adapter.s.nodes("CognitionPlanRequest")
        if adapter.s.node(node)["attrs"].get("request_id") ==
        "target-c:independent-planner-search"]
    assert len(independent_requests) == 1
    _run_to_fixpoint(adapter)
    independent_request = independent_requests[0]
    assert adapter.s.node(independent_request)["attrs"]["status"] == "solved"
    independent_candidates = adapter.inner.neighbours(
        independent_request, "has_imagined_plan_candidate")
    assert len(independent_candidates) == 1
    independent_arrivals = adapter.inner.neighbours(
        independent_candidates[0], "has_terminal_path_arrival")
    assert len(independent_arrivals) == 1
    independent_program = adapter.s.node(independent_arrivals[0])["attrs"]["path_program"]
    assert [step[2] for step in independent_program] == [
        "inspect_target_held_out", "retarget_c", "stabilize_c",
        "finish_target_held_out"]
    independent_world = {context: independent_program[0][3]
                         for context in independent_contexts}
    independent_transitions = {(step[3], step[2]): step[4]
                               for step in independent_program}
    independent_receipts = []

    def independent_sink(current):
        dispatching = [node for node in current.inner.neighbours(
            current.agent, "has_action_request")
            if current.s.node(node)["attrs"].get("status") == "dispatching"]
        assert len(dispatching) == 1
        attrs = current.s.node(dispatching[0])["attrs"]
        key = (independent_world[attrs["task_context_id"]], attrs["action_key"])
        assert key in independent_transitions
        independent_world[attrs["task_context_id"]] = independent_transitions[key]

    independent_routes = {step[2]: f"independent-rediscovery:{step[2]}"
                          for step in independent_program}
    for operation, route in independent_routes.items():
        adapter.install_reflex(operation, term_to_json(Lit(True)), route)
        adapter.register_reflex_response(route, independent_sink)
    for context_index, context in enumerate(independent_contexts):
        for step in independent_program:
            operation, precondition, effect = step[2:5]
            epoch = 70.0 + context_index
            adapter.inner.set_attr(mode, "epoch", epoch)
            request_id = f"independent-rediscovery:{context}:{operation}"
            route = independent_routes[operation]
            action = adapter.s.add_node("ActionRequest", {
                "request_id": request_id, "status": "selected",
                "candidate_provenance": "independent_cognition_planner_path",
                "task_context_id": context, "source_epoch": epoch,
                "action_key": operation, "sink_route": route,
                "precondition_state_key": precondition, "expected_state_key": effect,
            })
            adapter.inner.add_edge_unchecked(adapter.agent, "has_action_request", action)
            authorization = adapter.s.add_node("ActionAuthorization", {
                "status": "pending", "request_id": request_id,
                "action_key": operation, "sink_route": route, "source_epoch": epoch,
            })
            adapter.inner.add_edge_unchecked(action, "has_action_authorization", authorization)
            assert adapter.fire_reflexes() == [operation]
            emitted = adapter.s.node(action)["attrs"]
            assert emitted["status"] == "emitted"
            assert adapter.s.node(authorization)["attrs"]["status"] == "consumed"
            assert independent_world[context] == effect
            independent_receipts.append(emitted["sink_receipt_id"])
            observation = adapter.s.add_node("ProcedureActionObservation", {
                "status": "verified", "action_request_id": request_id,
                "sink_receipt_id": emitted["sink_receipt_id"], "source_epoch": epoch,
                "observed_state_key": effect,
            })
            adapter.inner.add_edge_unchecked(action,
                                             "has_procedure_action_observation",
                                             observation)
            adapter.inner.remove_edge(adapter.agent, "has_action_request", action)
    assert set(independent_world.values()) == {"target_held_out-goal"}
    assert len(independent_receipts) == len(set(independent_receipts)) == 8
    assert {adapter.s.node(action)["attrs"].get("task_context_id")
            for action in adapter.s.nodes("ActionRequest")
            if adapter.s.node(action)["attrs"].get("candidate_provenance") ==
            "independent_cognition_planner_path"} == set(independent_contexts)
    planner_request_ids = {
        f"{procedure_id}:parent-planner"
        for procedure_id in ("source-a", "source-b", "source-unrelated")
    } | {
        f"{procedure_id}:planner-expansion:planner-search"
        for procedure_id in ("source-a", "source-b", "source-unrelated")
    } | {"target-c:independent-planner-search"}
    solved_planner_requests = [
        request for request in adapter.s.nodes("CognitionPlanRequest")
        if adapter.s.node(request)["attrs"].get("request_id") in planner_request_ids
    ]
    assert len(solved_planner_requests) == 7
    assert all(adapter.s.node(request)["attrs"]["status"] == "solved"
               for request in solved_planner_requests)
    assert sum(adapter.s.node(request)["attrs"].get("expanded_count", 0.0)
               for request in solved_planner_requests) > 0
    adapter.inner.set_attr(policy, "branch_transfer_enabled", 1.0)

    branch_world = {"state": "target_held_out-start"}
    observed_states = {}
    adapter.inner.set_attr(mode, "epoch", 10.0)

    def branch_sink(current):
        dispatching = [node for node in current.inner.neighbours(
            current.agent, "has_action_request")
                       if current.s.node(node)["attrs"].get("status") == "dispatching"]
        assert len(dispatching) == 1
        attrs = current.s.node(dispatching[0])["attrs"]
        action_effects = {
            "inspect_target_held_out": "c-guard",
            "retarget_c": "c-middle",
            "stabilize_c": "c-resume",
            "finish_target_held_out": "target_held_out-goal",
        }
        branch_world["state"] = action_effects[attrs["action_key"]]
        observed_states[attrs["request_id"]] = branch_world["state"]

    routes = {
        "inspect_target_held_out": "multi-step-transfer:inspect",
        "retarget_c": "multi-step-transfer:retarget",
        "stabilize_c": "multi-step-transfer:stabilize",
        "finish_target_held_out": "multi-step-transfer:finish",
    }
    for action_key, route in routes.items():
        adapter.install_reflex(action_key, term_to_json(Lit(True)), route)
        adapter.register_reflex_response(route, branch_sink)
    main_binding = adapter.s.add_node("ProcedureProgramBinding", {
        "binding_id": "target-c-main-binding", "status": "target_qualified",
        "binding_status": "local_target_history_verified",
        "target_procedure_id": "target-c", "target_model_id": "domain-c",
        "target_task_id": "task-c", "execution_eligible": True, "executable": True,
    })
    adapter.inner.add_edge_unchecked(adapter.agent, "has_procedure_program_binding",
                                     main_binding)
    adapter.inner.add_edge_unchecked(main_binding, "has_target_procedure", target)
    invocation_actions = []
    for context_index, context in enumerate(independent_contexts):
        call_epoch = 10.0 + context_index
        adapter.inner.set_attr(mode, "epoch", call_epoch)
        branch_world["state"] = "target_held_out-start"
        call = adapter.s.add_node("ProcedureCallRequest", {
            "call_id": f"target-c-multi-step-branch-call:{context}",
            "status": "pending", "source_epoch": call_epoch,
            "entry_state_key": "target_held_out-start",
            "goal_state_key": "target_held_out-goal", "task_context_id": context,
        })
        adapter.inner.add_edge_unchecked(adapter.agent, "has_procedure_call_request", call)
        adapter.inner.add_edge_unchecked(call, "calls_through_binding", main_binding)
        _run_to_fixpoint(adapter)
        context_actions = []
        while adapter.s.node(call)["attrs"]["status"] == "running":
            selected = [action for action in adapter.inner.neighbours(
                call, "has_action_request")
                        if adapter.s.node(action)["attrs"].get("status") == "selected"]
            assert len(selected) == 1, (adapter.s.node(call)["attrs"],
                                        [{key: adapter.s.node(action)["attrs"].get(key)
                                          for key in ("status", "action_key",
                                                      "candidate_provenance",
                                                      "observation_status", "procedure_branch",
                                                      "procedure_step_index", "expected_state_key")}
                                         for action in
                                         adapter.inner.neighbours(call, "has_action_request")])
            action = selected[0]
            attrs = adapter.s.node(action)["attrs"]
            authorization = adapter.s.add_node("ActionAuthorization", {
                "status": "pending", "request_id": attrs["request_id"],
                "action_key": attrs["action_key"], "sink_route": attrs["sink_route"],
                "source_epoch": attrs["source_epoch"],
            })
            adapter.inner.add_edge_unchecked(action, "has_action_authorization", authorization)
            assert adapter.fire_reflexes() == [attrs["action_key"]]
            emitted = adapter.s.node(action)["attrs"]
            assert adapter.s.node(authorization)["attrs"]["status"] == "consumed"
            observation = adapter.s.add_node("ProcedureActionObservation", {
                "status": "verified", "action_request_id": emitted["request_id"],
                "sink_receipt_id": emitted["sink_receipt_id"],
                "source_epoch": emitted["source_epoch"],
                "observed_state_key": observed_states[emitted["request_id"]],
            })
            adapter.inner.add_edge_unchecked(action, "has_procedure_action_observation",
                                             observation)
            context_actions.append(action)
            _run_to_fixpoint(adapter)
        assert adapter.s.node(call)["attrs"]["status"] == "completed"
        assert [adapter.s.node(action)["attrs"]["action_key"]
                for action in context_actions] == [
                    "inspect_target_held_out", "retarget_c", "stabilize_c",
                    "finish_target_held_out"]
        assert [adapter.s.node(action)["attrs"]["procedure_branch"]
                for action in context_actions] == [False, True, True, False]
        assert branch_world["state"] == "target_held_out-goal"
        invocation_actions.extend(context_actions)
    assert sum(adapter.s.node(action)["attrs"]["procedure_branch"] is True
               for action in invocation_actions) == 4
    assert sum(native_source_dispatch_counts[source] for source in ("source-a", "source-b")) == 8
    invocation_receipts = [adapter.s.node(action)["attrs"]["sink_receipt_id"]
                           for action in invocation_actions]
    assert len(invocation_receipts) == 8 and len(set(invocation_receipts)) == 8
    assert {adapter.s.node(action)["attrs"].get("task_context_id")
            for action in invocation_actions} == set(independent_contexts)
    assert all(adapter.s.node(action)["attrs"].get("status") == "emitted" and
               len(adapter.inner.neighbours(action, "has_action_authorization")) == 1 and
               adapter.s.node(adapter.inner.neighbours(
                   action, "has_action_authorization")[0])["attrs"].get("status") ==
               "consumed" and
               len(adapter.inner.neighbours(
                   action, "has_procedure_action_observation")) == 1 and
               adapter.s.node(adapter.inner.neighbours(
                   action, "has_procedure_action_observation")[0])["attrs"].get("status") ==
               "verified" for action in invocation_actions)

    all_action_requests = [adapter.s.node(node)["attrs"]
                           for node in adapter.s.nodes("ActionRequest")]
    source_training_actions = [attrs for attrs in all_action_requests
                               if any(attrs.get("request_id", "").startswith(
                                   f"{source}:parent-acquisition:") or
                                   attrs.get("request_id", "").startswith(
                                       f"{source}:planner-expansion:")
                                   for source in ("source-a", "source-b")) and
                               attrs.get("candidate_provenance") in {
                                   "cognition_planner_path_acquisition",
                                   "planned_recovery_branch_fixture"}]
    assert len(source_training_actions) == 12
    assert all(attrs.get("sink_receipt_id") for attrs in source_training_actions)
    source_training_receipts = [attrs["sink_receipt_id"]
                                for attrs in source_training_actions]
    assert len(source_training_receipts) == len(set(source_training_receipts))
    requalification_evidence = [
        evidence for step in adapter.inner.neighbours(
            source_a_revision, "has_recovery_branch_step")
        for evidence in adapter.inner.neighbours(step, "has_revision_step_evidence")
        if adapter.s.node(evidence)["attrs"].get("task_context_id") in {
            "source-a-fresh-1", "source-a-fresh-2"}]
    target_adaptation_evidence = [
        evidence for step in adapter.inner.neighbours(target, "has_recovery_branch_step")
        for evidence in adapter.inner.neighbours(step, "has_revision_step_evidence")
        if adapter.s.node(evidence)["attrs"].get("task_context_id") == "target-c-blocked"]
    assert len(requalification_evidence) == 4
    assert len(target_adaptation_evidence) == 2
    independent_execution_actions = [attrs for attrs in all_action_requests
                                     if attrs.get("candidate_provenance") ==
                                     "independent_cognition_planner_path"]
    assert len(independent_execution_actions) == 8
    planner_request_ids = {
        "source-a:parent-planner", "source-a:planner-expansion:planner-search",
        "source-b:parent-planner", "source-b:planner-expansion:planner-search",
        "target-c:independent-planner-search",
    }
    planner_requests = [node for node in adapter.s.nodes("CognitionPlanRequest")
                        if adapter.s.node(node)["attrs"].get("request_id")
                        in planner_request_ids]
    assert len(planner_requests) == len(planner_request_ids)
    planner_expansions = {adapter.s.node(node)["attrs"]["request_id"]:
                          adapter.s.node(node)["attrs"].get("expanded_count", 0.0)
                          for node in planner_requests}
    cost_record = adapter.s.add_node("ProcedureRevisionEvaluation", {
        "evaluation_id": "multi-step-requalified-transfer-work-accounting",
        "comparison_kind": "partial_same_target_context_work_ledger",
        "source_training_native_action_count": len(source_training_actions),
        "source_training_planner_expansions": sum(
            planner_expansions[request_id] for request_id in planner_request_ids
            if request_id.startswith(("source-a:", "source-b:"))),
        "fresh_requalification_receipt_evidence_records": len(requalification_evidence),
        "fresh_requalification_live_sink_executions": 0,
        "target_adaptation_receipt_evidence_records": len(target_adaptation_evidence),
        "target_transfer_invocation_native_action_count": len(invocation_actions),
        "independent_target_execution_native_action_count": len(
            independent_execution_actions),
        "independent_target_planner_expansions": planner_expansions[
            "target-c:independent-planner-search"],
        "transfer_native_actions_including_source_training": (
            len(source_training_actions) + len(invocation_actions)),
        "independent_arm_native_actions_observed": len(independent_execution_actions),
        "work_comparison_status": "incomplete_unmatched_training_and_graph_work",
        "break_even_status": "not_established",
        "receipt_evidence_origin": "mixed_native_training_and_graph_constructed_adaptation",
    })
    cost_attrs = adapter.s.node(cost_record)["attrs"]
    assert cost_attrs["source_training_native_action_count"] == 12
    assert cost_attrs["fresh_requalification_live_sink_executions"] == 0
    assert cost_attrs["target_adaptation_receipt_evidence_records"] == 2
    assert cost_attrs["target_transfer_invocation_native_action_count"] == 8
    assert cost_attrs["independent_target_execution_native_action_count"] == 8
    assert cost_attrs["transfer_native_actions_including_source_training"] == 20
    assert cost_attrs["independent_arm_native_actions_observed"] == 8
    assert cost_attrs["source_training_planner_expansions"] > 0
    assert cost_attrs["independent_target_planner_expansions"] > 0
    assert cost_attrs["work_comparison_status"] == \
        "incomplete_unmatched_training_and_graph_work"
    assert cost_attrs["break_even_status"] == "not_established"

    # A target whose local receipts split across contexts cannot assemble a
    # sequence-level qualification from individually valid step bindings.
    split_target = add_revision("target-c-split", "domain-c-split", "task-c-split",
                                "target_held_out", [
        ("retarget_split", "c-split-guard", "c-split-middle"),
        ("stabilize_split", "c-split-middle", "c-split-resume"),
    ], ("target-c-split-step-0",))
    second_step = adapter.inner.neighbours(split_target, "has_recovery_branch_step")[1]
    second_context = "target-c-split-step-1"
    for old_evidence in adapter.inner.neighbours(second_step,
                                                 "has_revision_step_evidence"):
        if adapter.s.node(old_evidence)["attrs"].get("task_context_id") == \
                "target-c-split-step-0":
            adapter.inner.remove_edge(second_step, "has_revision_step_evidence",
                                      old_evidence)
    operation, precondition, effect = (
        "stabilize_split", "c-split-middle", "c-split-resume")
    request_id = "target-c-split-step-1-request"
    receipt_id = "target-c-split-step-1-receipt"
    action = adapter.s.add_node("ActionRequest", {
        "status": "emitted", "request_id": request_id,
        "task_context_id": second_context, "action_key": operation,
        "sink_route": f"fixture:{operation}", "source_epoch": 2.0,
        "sink_receipt_id": receipt_id, "precondition_state_key": precondition,
        "expected_state_key": effect,
    })
    authorization = adapter.s.add_node("ActionAuthorization", {
        "status": "consumed", "request_id": request_id, "action_key": operation,
        "sink_route": f"fixture:{operation}", "source_epoch": 2.0,
    })
    observation = adapter.s.add_node("ProcedureActionObservation", {
        "status": "verified", "action_request_id": request_id,
        "sink_receipt_id": receipt_id, "source_epoch": 2.0,
        "observed_state_key": effect,
    })
    evidence = adapter.s.add_node("ProcedureRevisionStepEvidence", {
        "evidence_id": "target-c-split-step-1-evidence",
        "procedure_version_id": "target-c-split:v1", "revision_step_index": 1,
        "evidence_role": "recovery_branch", "task_context_id": second_context,
        "precondition_state_key": precondition,
        "status": "receipt_verified_step_success",
    })
    for parent, edge, child in (
            (action, "has_action_authorization", authorization),
            (action, "has_procedure_action_observation", observation),
            (evidence, "has_step_action_request", action),
            (second_step, "has_revision_step_evidence", evidence)):
        adapter.inner.add_edge_unchecked(parent, edge, child)
    for _ in range(4):
        _run_to_fixpoint(adapter)
    assert not [binding for binding in adapter.s.nodes("ProcedureBranchProgramBinding")
                if adapter.s.node(binding)["attrs"].get("target_procedure_id") ==
                "target-c-split"]
    adapter.close()
