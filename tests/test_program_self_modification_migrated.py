"""Gates for the unified programming -> metacognition -> self-change path."""
from __future__ import annotations

import json
from pathlib import Path

from substrate.world_adapter import WorldAdapter
from scripts.gen_program_self_modification_seed import manifest


ROOT = Path(__file__).resolve().parents[1]


def attrs(agent, node):
    return agent.s.node(node)["attrs"]


def out(agent, node, edge):
    return list(agent.inner.neighbours(node, edge))


def floats(value, path=()):
    found = []
    if isinstance(value, dict):
        for key, child in value.items():
            found.extend(floats(child, path + (key,)))
    elif isinstance(value, list):
        for index, child in enumerate(value):
            found.extend(floats(child, path + (index,)))
    elif isinstance(value, float):
        found.append((path, value))
    return found


def agent_with_faculties():
    agent = WorldAdapter(seeds=())
    for seed_id in (
        "dual_process_core", "cognitive_pareto", "metacognitive_learning",
        "self_repair", "self_change_reasoning", "program_self_modification",
    ):
        payload = json.loads((ROOT / "seeds" / f"{seed_id}.json").read_text())
        agent.inner.load_seed_manifest(payload, agent.agent)
    return agent


def test_program_self_modification_and_self_change_are_integer_only():
    for seed_id in ("program_self_modification", "self_change_reasoning"):
        payload = json.loads((ROOT / "seeds" / f"{seed_id}.json").read_text())
        assert floats(payload) == []


def test_program_self_modification_seed_regenerates_identically():
    committed = json.loads(
        (ROOT / "seeds" / "program_self_modification.json").read_text()
    )
    assert manifest() == committed


def test_program_gap_opens_plan_and_measured_probe_enters_self_change():
    agent = agent_with_faculties()
    concern = agent.s.add_node("SelfConcern", {
        "status": "noted", "source": "implicit", "kind": "code_write",
        "content": "learn a missing deterministic program transformation",
    })
    agent.inner.add_edge_unchecked(agent.agent, "has_self_concern", concern)
    agent.s.tick()

    plans = out(agent, concern, "has_program_self_change_plan")
    requests = out(agent, concern, "requests_program_self_change_probe")
    assert len(plans) == len(requests) == 1
    plan = plans[0]
    assert attrs(agent, plan)["integer_native"] == 1
    assert out(agent, plan, "has_active_metacognitive_learning_policy")
    # The plan is waiting for evidence. Neither a synthesis request nor
    # an observed fault exists yet. A second admission would be phantom work.
    idle = agent.dual_process_tick()
    assert idle["system_two_escalations"] == 0
    assert attrs(agent, requests[0])["status"] == "requested"
    assert not out(agent, requests[0], "materialized_as_fault_probe")
    assert not agent.s.nodes("SelfChange")

    measurement = agent.s.add_node("ProgramGapMeasurement", {
        "status": "observed", "materialized": 0,
        "case_id": "program_gap_1", "target_uid": 1001,
        "expected_revision": 0, "baseline_hash": 12345,
        "live_clause": {"type": "Lit", "value": True},
        "false_negative": 2, "threshold_sensitivity": 1,
        "threshold_adjustment_clause": {
            "type": "Gte",
            "a": {"type": "Attr", "node": {"type": "Var", "name": "x"},
                  "key": "signal"},
            "b": {"type": "Lit", "value": 1},
        },
    })
    agent.inner.add_edge_unchecked(
        requests[0], "has_program_gap_measurement", measurement
    )
    # The faculties are independently scheduled: bridge -> self-change ->
    # bridge binding may occupy successive fixpoint cycles.
    for _ in range(3):
        agent.s.tick()

    probes = out(agent, requests[0], "materialized_as_fault_probe")
    changes = out(agent, plan, "has_program_self_change")
    assert len(probes) == len(changes) == 1
    assert attrs(agent, probes[0])["integer_native"] == 1
    assert attrs(agent, changes[0])["status"] == "diagnosing"
    wake, = out(agent, measurement, "requests_program_work")
    assert attrs(agent, wake)["reason"] == "program_gap_measurement"
    assert attrs(agent, wake)["status"] == "serviced"
    assert attrs(agent, wake)["output_authority"] == 0
    assert out(agent, wake, "about_context") == [measurement]
    assert attrs(agent, requests[0])["measurement_count"] == 1


def test_program_plan_waits_for_its_own_budget_and_survives_restart(tmp_path):
    from contextlib import closing

    saved = tmp_path / "plan.save"
    with closing(WorldAdapter(seeds=("program_self_modification",))) as agent:
        concern = agent.s.add_node("SelfConcern", {
            "status": "noted", "kind": "prog_read", "content": "unread branch",
        })
        agent.inner.add_edge_unchecked(agent.agent, "has_self_concern", concern)
        first = agent.dual_process_tick(max_steps=1)
        assert first["steps"] == 1 and not first["system_two_steps"]
        assert not out(agent, concern, "has_program_self_change_plan")
        wake, = out(agent, concern, "requests_program_work")
        assert attrs(agent, wake)["status"] == "requested"
        assert attrs(agent, wake)["output_authority"] == 0
        task, = out(agent, wake, "recruits_task_set")
        assert attrs(agent, task)["area"] == "program_self_modification"
        agent.save(saved)

    with closing(WorldAdapter.load(saved)) as agent:
        resumed = agent.dual_process_tick()
        assert resumed["system_two_escalations"] == 1 and resumed["system_two_steps"]
        assert attrs(agent, wake)["status"] == "serviced"
        assert len(out(agent, concern, "has_program_self_change_plan")) == 1
        request, = out(agent, concern, "requests_program_self_change_probe")
        assert attrs(agent, request)["output_authority"] == 0
        pending = agent.s.add_node("ProgramGapMeasurement", {"status": "scheduled"})
        agent.inner.add_edge_unchecked(request, "has_program_gap_measurement", pending)
        agent.tick()
        assert agent.tick() == 0
        assert out(agent, concern, "requests_program_work") == [wake]
        assert not out(agent, pending, "requests_program_work")
        assert not out(agent, request, "materialized_as_fault_probe")
        assert not agent.s.nodes("SelfChange")


def test_unrelated_closed_and_detached_concerns_do_not_recruit_program_work():
    agent = agent_with_faculties()
    for kind, status in (("knowledge", "noted"), ("code_write", "resolved")):
        concern = agent.s.add_node("SelfConcern", {"status": status, "kind": kind})
        agent.inner.add_edge_unchecked(agent.agent, "has_self_concern", concern)
    agent.s.add_node("SelfConcern", {"status": "noted", "kind": "code_write"})
    agent.s.add_node("ProgramGapMeasurement", {"status": "observed"})
    assert not agent.dual_process_tick()["system_two_escalations"]
    assert not agent.s.nodes("SystemTwoEscalation")
    assert not agent.s.nodes("LearningPlan")
    agent.close()
