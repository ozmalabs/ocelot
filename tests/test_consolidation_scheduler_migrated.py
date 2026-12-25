"""Execution gates for consolidation_scheduler (P1.B1)."""
from __future__ import annotations

from pathlib import Path
import subprocess
import sys

import pytest


ROOT = Path(__file__).resolve().parents[1]
SEED = ROOT / "seeds" / "consolidation_scheduler.json"
GENERATOR = ROOT / "scripts" / "gen_consolidation_scheduler_seed.py"

for path in (ROOT, ROOT / "runners" / "dsl" / "python"):
    if str(path) not in sys.path:
        sys.path.insert(0, str(path))

pytest.importorskip("substrate_rs")

from substrate.world_adapter import WorldAdapter


def _edge(agent, src, edge_type, tgt):
    try:
        agent.inner.add_edge_unchecked(src, edge_type, tgt, {})
    except TypeError:
        agent.inner.add_edge_unchecked(src, edge_type, tgt)


def _nodes(agent, node_type):
    return [
        nid for nid in agent.s.nodes()
        if agent.s.node(nid)["type"] == node_type
    ]


def _attrs(agent, node):
    return agent.s.node(node)["attrs"]


def _fresh(*, enabled=False):
    agent = WorldAdapter(seeds=(
        "affective_state_core",
        "dual_process_core",
        "default_mode_core",
        "episodic_working_memory_core",
        "consolidation_scheduler",
    ))
    policies = _nodes(agent, "ConsolidationSchedulerPolicy")
    assert len(policies) == 1
    if enabled:
        agent.s.set_attr(policies[0], "enabled", 1.0)
    return agent


def _sample(agent, epoch, *, external=0.0, task=0.0, urgency=0.0,
            uncertainty=0.0, idle=8.0):
    sample = agent.s.add_node("NetworkModeSample", {
        "epoch": float(epoch),
        "exteroceptive_load": float(external),
        "task_demand": float(task),
        "interoceptive_urgency": float(urgency),
        "uncertainty": float(uncertainty),
        "idle_duration": float(idle),
        "status": "raw",
    })
    _edge(agent, agent.agent, "has_network_mode_sample", sample)
    return sample


def _experience(
    agent,
    *,
    event_key,
    cue_key,
    context_key="doom-room",
    schema_name="safe_route",
    epoch=1.0,
    salience=0.5,
    surprise=0.5,
    value=0.5,
):
    context = agent.s.add_node("MemoryContext", {"context_key": context_key})
    schema = agent.s.add_node("MemorySchema", {"name": schema_name})
    event = agent.s.add_node(
        "EpisodicEvent",
        {
            "event_key": event_key,
            "cue_key": cue_key,
            "epoch": float(epoch),
            "salience": float(salience),
            "surprise": float(surprise),
            "value": float(value),
            "observation_status": "observed",
            "provenance_kind": "perceived",
            "state_kind": "world_state",
            "state_summary": "experienced world state",
        },
    )
    _edge(agent, agent.agent, "experienced_event", event)
    _edge(agent, event, "in_context", context)
    _edge(agent, event, "instantiates_schema", schema)
    return event, context, schema


def _gate(agent, operation, epoch, *, content=None, slot=None, task="doom", priority=0.5):
    gate = agent.s.add_node(
        "WorkingMemoryGate",
        {
            "status": "pending",
            "operation": operation,
            "epoch": float(epoch),
            "task_context_key": task,
            "priority": float(priority),
        },
    )
    _edge(agent, agent.agent, "has_working_memory_gate", gate)
    if content is not None:
        _edge(agent, gate, "targets_content", content)
    if slot is not None:
        _edge(agent, gate, "targets_slot", slot)
    return gate


def test_generator_reproduces_committed_seed_exactly():
    before = SEED.read_bytes()
    subprocess.run(
        [sys.executable, str(GENERATOR)],
        cwd=ROOT,
        check=True,
        capture_output=True,
        text=True,
    )
    assert SEED.read_bytes() == before


def test_disabled_policy_produces_no_memory_cycle():
    agent = _fresh(enabled=False)
    _experience(agent, event_key="ev1", cue_key="c1")
    _sample(agent, 1, idle=8.0)

    agent.tick()

    assert _nodes(agent, "MemoryCycle") == []
    assert list(agent.inner.neighbours(agent.agent, "has_memory_clock")) == []


def test_idle_samples_mint_cooldown_paced_offline_cycles_and_semantic_support():
    agent = _fresh(enabled=True)
    # Disable DMN episode context minting so we measure consolidation_scheduler cleanly,
    # or leave DMN enabled (both share NetworkModeState).
    _experience(
        agent,
        event_key="routine",
        cue_key="corridor",
        schema_name="safe_route",
        salience=0.4,
        surprise=0.1,
        value=0.3,
    )
    _experience(
        agent,
        event_key="surprising",
        cue_key="secret-door",
        schema_name="secret_route",
        salience=0.7,
        surprise=1.0,
        value=0.8,
    )
    agent.tick()
    episodes = _nodes(agent, "Episode")
    assert len(episodes) == 2

    minted_cycle_epochs = []
    for epoch in range(1, 17):
        _sample(agent, epoch, idle=8.0, task=0.0, external=0.0)
        agent.tick()
        for cyc in _nodes(agent, "MemoryCycle"):
            c_attrs = _attrs(agent, cyc)
            if c_attrs["epoch"] == float(epoch):
                minted_cycle_epochs.append(epoch)
                assert c_attrs["status"] == "completed"
                assert c_attrs["mode"] == "offline"
                assert c_attrs["source"] == "consolidation_scheduler"
                replays = list(agent.inner.neighbours(cyc, "selected_replay"))
                assert len(replays) == 1

    # With cooldown_epochs == 4.0, cycles mint at epochs 1, 5, 9, 13 (4 total in 1..16).
    assert minted_cycle_epochs == [1, 5, 9, 13]
    total_replays = sum(_attrs(agent, ep)["replay_count"] for ep in episodes)
    assert total_replays == 4.0

    supports = _nodes(agent, "SemanticSupport")
    assert len(supports) >= 1
    assert sum(_attrs(agent, s)["support_count"] for s in supports) == 4.0


def test_ordinary_dialogue_replays_without_mutating_missing_legacy_surprise():
    """The replay score treats absent legacy surprise as zero, in place."""
    agent = _fresh(enabled=True)
    for text in (
        "The blue tent sleeps four people.",
        "The green shelter sleeps three hikers.",
        "The orange pod sleeps two campers.",
    ):
        agent.converse(text, speaker="Qwen")

    native = [e for e in _nodes(agent, "Episode")
              if _attrs(agent, e).get("memory_architecture")
              == "episodic_working_memory_v1"]
    legacy = [e for e in _nodes(agent, "Episode")
              if _attrs(agent, e).get("memory_architecture")
              == "legacy_message_episode"]
    assert len(native) == 3
    assert len(legacy) == 3
    assert all("surprise" not in _attrs(agent, e) for e in legacy)

    selected_types = []
    for epoch in range(1, 65):
        _sample(agent, epoch, idle=8.0, task=0.0, external=0.0)
        agent.tick()
        for cycle in _nodes(agent, "MemoryCycle"):
            ca = _attrs(agent, cycle)
            if ca.get("epoch") != float(epoch) or ca.get("status") != "completed":
                continue
            replay = list(agent.inner.neighbours(cycle, "selected_replay"))
            episode = list(agent.inner.neighbours(replay[0], "replays_episode"))
            selected_types.append(_attrs(agent, episode[0]).get("memory_architecture"))

    assert selected_types.count("episodic_working_memory_v1") == 13
    assert selected_types.count("legacy_message_episode") == 3
    assert all("surprise" not in _attrs(agent, e) for e in legacy)
    assert len(_nodes(agent, "SemanticSupport")) == 1
    assert _attrs(agent, _nodes(agent, "SemanticSupport")[0])["support_count"] == 13.0


def test_recorded_legacy_surprise_is_preserved_and_can_win_replay():
    agent = _fresh(enabled=True)
    agent.converse("The blue tent sleeps four people.", speaker="Qwen")
    legacy = [e for e in _nodes(agent, "Episode")
              if _attrs(agent, e).get("memory_architecture")
              == "legacy_message_episode"]
    assert legacy
    selected = legacy[0]
    agent.s.set_attr(selected, "surprise", 9.0)

    _sample(agent, 1, idle=8.0, task=0.0, external=0.0)
    agent.tick()

    cycles = [c for c in _nodes(agent, "MemoryCycle")
              if _attrs(agent, c).get("epoch") == 1.0]
    assert len(cycles) == 1
    replay = list(agent.inner.neighbours(cycles[0], "selected_replay"))[0]
    chosen = list(agent.inner.neighbours(replay, "replays_episode"))[0]
    assert chosen == selected
    assert _attrs(agent, selected)["surprise"] == 9.0


def test_scheduler_fires_in_isolated_conversation_profile():
    from substrate.boot_core import CORE_SEEDS
    from substrate.boot_profiles import CONVERSATION_SEED_ANCHORS

    # Resolve the complete profile once. Incremental loading duplicates
    # profile rules because frozen core seeds cannot be skipped by that path.
    agent = WorldAdapter(seeds=(
        *CORE_SEEDS, *CONVERSATION_SEED_ANCHORS, "consolidation_scheduler"))
    policies = _nodes(agent, "ConsolidationSchedulerPolicy")
    assert len(policies) == 1
    agent.s.set_attr(policies[0], "enabled", 1.0)

    agent.converse("The blue tent sleeps four people.", speaker="Qwen")
    for epoch in range(1, 5):
        _sample(agent, epoch, idle=8.0, task=0.0, external=0.0)
        agent.tick()
    cycles = [c for c in _nodes(agent, "MemoryCycle")
              if _attrs(agent, c).get("source") == "consolidation_scheduler"]
    assert cycles
    assert any(_attrs(agent, c).get("status") == "completed" for c in cycles)
    assert len(_nodes(agent, "SemanticSupport")) >= 1


def test_relation_induction_deduplicates_symmetric_example_pair():
    from substrate.boot_core import CORE_SEEDS
    from substrate.boot_profiles import CONVERSATION_SEED_ANCHORS

    agent = WorldAdapter(seeds=(
        *CORE_SEEDS, *CONVERSATION_SEED_ANCHORS,
        "consolidation_scheduler", "conversation_relation_learning"))
    scheduler = _nodes(agent, "ConsolidationSchedulerPolicy")
    policy = _nodes(agent, "DialogueRelationLearningPolicy")
    assert len(scheduler) == len(policy) == 1
    agent.s.set_attr(scheduler[0], "enabled", 1.0)
    agent.s.set_attr(policy[0], "enabled", 1.0)
    agent.converse("Kora holds four guests; that is its glim.", speaker="Ada")
    agent.converse("Mira holds six guests; that is its glim.", speaker="Bo")

    for epoch in range(1, 17):
        _sample(agent, epoch, idle=8.0, task=0.0, external=0.0)
        agent.tick()

    mappings = _nodes(agent, "GroundedDialogueRelationMapping")
    assert len(mappings) == 1
    assert _attrs(agent, mappings[0])["alias"] == "glim"
    assert _attrs(agent, mappings[0])["relation_key"] == "capacity:guest"
    assert len(list(agent.inner.neighbours(mappings[0], "supported_by_evidence"))) == 2


def test_high_task_demand_suppresses_offline_cycles():
    agent = _fresh(enabled=True)
    _experience(agent, event_key="ev1", cue_key="c1")
    agent.tick()

    for epoch in range(1, 17):
        _sample(agent, epoch, idle=8.0, task=0.9, external=0.0)
        agent.tick()

    assert _nodes(agent, "MemoryCycle") == []
    assert _nodes(agent, "ReplayTrace") == []


def test_long_64_epoch_stream_keeps_cycles_and_total_nodes_bounded():
    agent = _fresh(enabled=True)
    _experience(agent, event_key="ev1", cue_key="c1", schema_name="route_a")
    _experience(agent, event_key="ev2", cue_key="c2", schema_name="route_b")
    agent.tick()

    for epoch in range(1, 65):
        _sample(agent, epoch, idle=8.0, task=0.0, external=0.0)
        agent.tick()
        # retention_epochs (4.0) / cooldown_epochs (4.0) + 1 == 2
        assert len(_nodes(agent, "MemoryCycle")) <= 2
        assert len(_nodes(agent, "ReplayTrace")) <= 2

    assert len(_nodes(agent, "MemoryCycle")) <= 2
    assert len(agent.s.nodes()) < 50


def test_bound_memory_clock_expires_unmaintained_working_memory_slot():
    agent = _fresh(enabled=True)
    mode = _nodes(agent, "NetworkModeState")[0]

    content = agent.s.add_node("Concept", {"name": "temporary-target"})
    _gate(agent, "input", 1, content=content)
    _sample(agent, 1, idle=8.0)
    agent.tick()

    assert list(agent.inner.neighbours(agent.agent, "has_memory_clock")) == [mode]
    slots = _nodes(agent, "WorkingMemorySlot")
    assert len(slots) == 1
    slot = slots[0]
    assert _attrs(agent, slot)["status"] == "active"

    expires_epoch = _attrs(agent, slot)["expires_epoch"]
    _sample(agent, expires_epoch, idle=8.0)
    agent.tick()

    assert _attrs(agent, slot)["status"] == "expired"
    assert _attrs(agent, slot)["terminal_reason"] == "maintenance_lapsed"
    assert list(agent.inner.neighbours(slot, "holds_content")) == []
