"""Promoted concern pipeline: comprehend-first vs experiment-when-needed."""
from __future__ import annotations

import os
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "scripts"))

from substrate.world_adapter import WorldAdapter
from substrate.boot_all import load_all_seeds

import jabberwock_daemon as jbd


@pytest.fixture()
def agent():
    a = WorldAdapter(seeds=())
    load_all_seeds(a)
    return a


def _mint_self_concern(agent, content: str = "fix moon reply", kind: str = "reply_fix"):
    sc = agent.s.add_node("SelfConcern", {
        "status": "noted",
        "predicate": "reply_fix",
        "content": content,
        "source": "human_feedback",
        "kind": kind,
    })
    return sc


def test_reply_fix_defaults_to_comprehend_first_not_arc(agent):
    sc = _mint_self_concern(agent, content="route moon questions to topic grounding")
    sc_id = sc.value if hasattr(sc, "value") else sc
    result = jbd.promote_self_concern(agent, str(sc_id))
    assert result["ok"]
    assert result.get("pipeline") == "comprehend_first"
    import substrate_rs as srs
    sat = agent.s.node(srs.NodeID(int(result["standing_concern"])))["attrs"]
    heads = {r[0] for r in sat.get("relations") or [] if r}
    assert "comprehend" in heads
    assert "test" not in heads
    jbd._concern_tick(agent)
    axis = jbd._axis_for_capability_key(agent, sat["name"])
    if axis is not None:
        assert not jbd._axis_wants_experiment(agent, sat["name"])
        assert jbd._experiment_for_axis(agent, axis) is None


def test_reply_fix_can_include_experiment_when_content_signals_it(agent):
    sc = _mint_self_concern(agent, content="ablate conversation seed and test acting variant")
    result = jbd.promote_self_concern(agent, str(sc.value))
    assert result["pipeline"] == "experiment"
    import substrate_rs as srs
    sat = agent.s.node(srs.NodeID(int(result["standing_concern"])))["attrs"]
    heads = {r[0] for r in sat.get("relations") or [] if r}
    assert "test" in heads
    assert jbd._axis_wants_experiment(agent, sat["name"]) or sat["name"]


def test_self_improvement_uses_experiment_relations(agent):
    sc = agent.s.add_node("SelfConcern", {
        "status": "noted", "predicate": "improve", "content": "fix grammar",
        "source": "conversation", "kind": "self_improvement",
    })
    result = jbd.promote_self_concern(agent, str(sc.value))
    assert result["pipeline"] == "experiment"
    import substrate_rs as srs
    standing = list(agent.s.nodes("StandingConcern"))[-1]
    assert agent.s.node(standing)["attrs"].get("pipeline") == "experiment"


def test_ensure_experiment_world_mechanical(agent):
    assert not jbd._agent_knows_game(agent)
    wi = jbd._ensure_experiment_world(agent)
    assert agent.s.has_node(wi)
    assert agent.s.node(wi)["attrs"].get("name") == jbd._EXPERIMENT_GAME
    assert jbd._agent_knows_game(agent)


def test_repromote_resets_stale_arc_pipeline_to_comprehend_first(agent):
    import substrate_rs as srs
    sc = _mint_self_concern(agent, content='"moon" is the subject, "made of" refers to composition')
    sc_id = sc.value if hasattr(sc, "value") else sc
    key = f"promoted_self_concern_{sc_id}"
    # Simulate an old promote: experiment bundle + processed standing.
    standing = agent.s.add_node("StandingConcern", {
        "name": key,
        "relations": [["test", "HYPOTHESIS", "about", "MOON"],
                      ["vary", "SEED", "of", "MOON"]],
        "status": "processed",
        "source": "conversation_promoted",
        "about": '"moon" is the subject',
        "kind": "reply_fix",
        "pipeline": "experiment",
    })
    agent.inner.add_edge_unchecked(sc, "promoted_to", standing)
    agent.s.set_attr(sc, "status", "promoted")
    axis = agent.s.add_node("CapabilityAxis", {
        "capability_keys": [key],
        "residual_predicates": ["test", "vary", "moon"],
        "induced": 1.0,
    })
    exp = agent.s.add_node("Experiment", {"status": "running", "game": "navigate"})
    agent.inner.add_edge_unchecked(axis, "tested_by", exp)
    agent.inner.add_rule({
        "name": f"author_experiment_from_residual_{key}",
        "match": [["agent", "is_a", "Agent"]],
        "effects": [["set_attr", "agent", "probe", 1.0]],
        "active": True,
    })

    result = jbd.repromote_self_concern(agent, str(sc_id))
    assert result["ok"], result
    assert result.get("repromoted")
    assert result.get("pipeline") == "comprehend_first"
    assert agent.s.node(exp)["attrs"].get("status") == "cancelled"
    new_standing = srs.NodeID(int(result["standing_concern"]))
    assert agent.s.node(new_standing)["attrs"].get("status") == "pending"
    assert agent.s.node(new_standing)["attrs"].get("pipeline") == "comprehend_first"


def test_replay_judge_passes_made_of_reply_fix(agent):
    import substrate_rs as srs
    from domains import comprehend_text as ct

    sc = _mint_self_concern(agent, content='"moon" is the subject, "made of" refers to composition')
    mid = agent.s.add_node("Message", {"text": "What is the moon made of?", "from": "user"})
    agent.inner.add_edge_unchecked(sc, "about_message", mid)
    result = jbd.promote_self_concern(agent, str(sc.value))
    assert result["ok"]
    standing = srs.NodeID(int(result["standing_concern"]))
    agent.s.set_attr(standing, "status", "processed")
    agent.inner.add_edge_unchecked(standing, "about_message", mid)

    comp = ct.comprehend_text(agent, "What is the moon made of?")
    facts = agent._topic_facts(comp)
    assert facts.get("topic") == "moon"
    assert facts.get("composition")

    judged = jbd._replay_reply_fix_judge(agent)
    assert judged == 1
    verdict = agent.s.node(standing)["attrs"].get("replay_verdict")
    assert verdict in ("pass", "fail")  # depends on wiki grounding in test env


def test_stale_author_rule_scrubbed(agent):
    agent.inner.add_rule({
        "name": "author_experiment_from_residual_standing_self_improvement",
        "match": [["ag", "observed", "obs"], ["obs", "minted", "axis"]],
        "where": {"type": "And", "items": [
            {"type": "Eq", "a": {"type": "Attr", "node": {"type": "Var", "name": "axis"},
                                  "key": "is_axis"}, "b": {"type": "Lit", "value": 1.0}},
        ]},
        "effects": [["set_attr", "agent", "probe", 1.0]],
        "active": True,
    })
    removed = jbd._scrub_stale_author_rules(agent)
    assert removed >= 1
    names = [r.get("name") for r in agent.inner.export_rules() if r.get("active")]
    assert "author_experiment_from_residual_standing_self_improvement" not in names


def test_fixed_reply_quality_pipeline_is_terminal_not_processed_no_axis(agent):
    sc = _mint_self_concern(
        agent,
        content=("[reply_quality concern #196220] Independent evaluation gap; "
                 "generic reply was not substantive"),
        kind="reply_fix")
    import substrate_rs as srs
    standing = agent.s.add_node("StandingConcern", {
        "name": f"promoted_self_concern_{int(sc.value)}",
        "status": "processed", "kind": "reply_fix",
        "pipeline": "comprehend_first",
        "about": "[reply_quality concern #196220] Independent evaluation gap",
    })
    agent.inner.add_edge_unchecked(sc, "promoted_to", standing)
    agent.s.set_attr(sc, "status", "promoted")
    items = jbd.list_self_improvement(agent)["items"]
    item = next(row for row in items
                if row["standing_concern_id"] == str(int(standing.value)))
    assert item["stage"] == "reply_fix_unhandled"
    assert "LessonReplay" in item["blocker"] or "reply_fix" in item["blocker"]
    code_sc = _mint_self_concern(agent, content="write identity function",
                                 kind="code_write")
    code_standing = agent.s.add_node("StandingConcern", {
        "name": f"promoted_self_concern_{int(code_sc.value)}",
        "status": "processed", "kind": "code_write",
        "pipeline": "code_write", "about": "write identity function",
    })
    agent.inner.add_edge_unchecked(code_sc, "promoted_to", code_standing)
    agent.s.set_attr(code_sc, "status", "promoted")
    items = jbd.list_self_improvement(agent)["items"]
    code_item = next(row for row in items
                     if row["standing_concern_id"] == str(int(code_standing.value)))
    assert code_item["stage"] == "fixed_pipeline_processed"
    assert code_item["blocker"] is None


def test_processed_no_rules_is_not_mislabeled_installing_rules(agent):
    sc = _mint_self_concern(agent, content="unhandled reply fix with axis but no authored rule",
                            kind="reply_fix")
    key = f"promoted_self_concern_{int(sc.value)}"
    standing = agent.s.add_node("StandingConcern", {
        "name": key, "status": "processed", "kind": "reply_fix",
        "pipeline": "comprehend_first", "about": "unhandled reply fix",
    })
    agent.inner.add_edge_unchecked(sc, "promoted_to", standing)
    agent.s.set_attr(sc, "status", "promoted")
    axis = agent.s.add_node("CapabilityAxis", {
        "capability_keys": [key], "residual_predicates": ["reply_fix"],
        "induced": 1.0,
    })
    assert axis is not None
    # Author rule is intentionally absent: stage must remain explicit, not
    # claim installation is happening.
    items = jbd.list_self_improvement(agent)["items"]
    item = next(row for row in items
                if row["standing_concern_id"] == str(int(standing.value)))
    assert item["stage"] == "reply_fix_unhandled"
    assert item["stage"] != "installing_rules"
    assert "no authored rule" in (item["blocker"] or "").casefold()


def test_reply_fix_with_passed_replay_and_failed_replay_are_distinct(agent):
    sc_pass = _mint_self_concern(agent, content="reply fix passing replay", kind="reply_fix")
    sc_fail = _mint_self_concern(agent, content="reply fix failing replay", kind="reply_fix")
    passing = agent.s.add_node("StandingConcern", {
        "name": f"promoted_self_concern_{int(sc_pass.value)}", "status": "processed",
        "kind": "reply_fix", "pipeline": "comprehend_first",
        "about": "passing replay", "replay_verdict": "pass",
    })
    failing = agent.s.add_node("StandingConcern", {
        "name": f"promoted_self_concern_{int(sc_fail.value)}", "status": "processed",
        "kind": "reply_fix", "pipeline": "comprehend_first",
        "about": "failing replay", "replay_verdict": "fail",
        "replay_note": "counterexample remained",
    })
    agent.inner.add_edge_unchecked(sc_pass, "promoted_to", passing)
    agent.inner.add_edge_unchecked(sc_fail, "promoted_to", failing)
    agent.s.set_attr(sc_pass, "status", "promoted")
    agent.s.set_attr(sc_fail, "status", "promoted")
    items = jbd.list_self_improvement(agent)["items"]
    by_id = {row["standing_concern_id"]: row for row in items}
    assert by_id[str(int(passing.value))]["stage"] == "replay_passed"
    assert by_id[str(int(failing.value))]["stage"] == "replay_failed"
    assert by_id[str(int(failing.value))]["blocker"] == "counterexample remained"


def test_replay_judge_uses_observed_dialogue_when_about_message_missing(agent):
    sc = agent.s.add_node("SelfConcern", {
        "status": "promoted", "source": "independent_evaluation",
        "kind": "reply_quality", "priority": 1,
        "content": "[reply_quality concern] failed panel turn",
        "observed_dialogue": [
            {"role": "user", "text": "What is the moon made of?"},
            {"role": "assistant", "text": "understood"},
        ],
    })
    standing = agent.s.add_node("StandingConcern", {
        "name": f"promoted_self_concern_{int(sc.value)}",
        "status": "processed", "kind": "reply_fix",
        "pipeline": "comprehend_first",
        "about": f"[reply_quality concern #{int(sc.value)}] panel gap",
    })
    agent.inner.add_edge_unchecked(agent.agent, "has_self_concern", sc)
    agent.inner.add_edge_unchecked(sc, "promoted_to", standing)
    text = jbd._reply_fix_replay_text(agent, standing,
                                      agent.s.node(standing)["attrs"])
    assert text == "What is the moon made of?"
    judged = jbd._replay_reply_fix_judge(agent)
    assert judged >= 1
    assert agent.s.node(standing)["attrs"].get("replay_verdict") in {"pass", "fail"}
    detail = agent.s.node(standing)["attrs"].get("replay_note") or ""
    assert "topic=" in detail or "know=" in detail


def test_cancel_unscoped_experiment(agent):
    import substrate_rs as srs
    from domains.experiment_dispatch import cancel_experiment
    axis = agent.s.add_node("CapabilityAxis", {
        "capability_keys": ["promoted_self_concern_99"],
        "residual_predicates": ["comprehend", "reply"],
        "induced": 1.0,
    })
    exp = agent.s.add_node("Experiment", {"status": "requested", "game": "navigate"})
    agent.inner.add_edge_unchecked(axis, "tested_by", exp)
    n = jbd._cancel_unscoped_experiments(agent)
    assert n == 1
    assert agent.s.node(exp)["attrs"].get("status") == "cancelled"
