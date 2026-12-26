"""Teacher-free local learning: target evidence, origination, replay, controls."""
from __future__ import annotations

import importlib.util
import json
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
pytest.importorskip("substrate_rs")

from domains.comprehend_text import comprehend_text  # noqa: E402
from domains.local_lesson_learning import bounded_turn  # noqa: E402
from substrate.world_adapter import WorldAdapter  # noqa: E402


def _load_script(name: str):
    spec = importlib.util.spec_from_file_location(
        name, ROOT / "scripts/ocelot_independent_learning_experiment.py")
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


pilot = _load_script("ocelot_independent_learning_experiment")


@pytest.fixture(autouse=True)
def _disable_real_seed_writes(monkeypatch):
    monkeypatch.setenv("OZMA_SEED_PERSIST_DISABLED", "1")


@pytest.fixture(scope="module")
def report(tmp_path_factory):
    # Historical v1 artifact preserved for comparison; the corrected v2
    # measurement and the retracted claims live in
    # test_ocelot_independent_learning_v2.py and the v2 report.
    return json.loads((ROOT / "evaluation/reports/"
                       "ocelot_independent_learning_acquisition_20261218.json")
                      .read_text(encoding="utf-8"))


def _message_concerns(agent, mid):
    out = []
    for node in agent.inner.in_neighbours(mid, "about_message"):
        if not agent.s.has_node(node):
            continue
        if agent.s.node(node).get("type") != "SelfConcern":
            continue
        out.append(agent.s.node(node)["attrs"].get("content"))
    return out


def _count(agent, kind):
    return len([node for node in agent.s.nodes(kind) if agent.s.has_node(node)])


def test_learned_binding_is_applied_by_graph_rule_not_parser():
    agent = WorldAdapter(seeds=pilot.SEEDS)
    try:
        agent.inner.set_attr(agent.agent, "local_qwen_teacher_enabled", 0)
        binding = agent.s.add_node("LearnedInstructionConstruction", {
            "status": "adopted",
            "operation": "select_target_candidate_by_learned_shape",
            "binding_role": "content",
            "binding_pos": "noun",
            "binding_nominal_rank": 1,
            "provenance": "local_observation",
        })
        agent.inner.add_edge_unchecked(
            agent.agent, "holds_learned_instruction_construction", binding)
        text = "Fix the error in your reasoning."
        parsed = comprehend_text(agent, text)
        assert parsed.dispatch["object"] == "your"
        mid = agent.ingest_turn(text, speaker="Probe")
        attrs = agent.s.node(mid)["attrs"]
        assert attrs["comp_content"] == "error"
        assert attrs["comp_referent_status"] == "supported"
        assert attrs["comp_learned_binding_applied"] == 1.0
        assert attrs["comp_content_source"] == "learned_binding"
        assert list(agent.inner.neighbours(
            mid, "bound_by_learned_construction")) == [binding]
        rule_names = {r.get("name") for r in agent.inner.export_rules()}
        assert "ll_apply_learned_target_binding" in rule_names
    finally:
        agent.close()


def test_phase_a_target_reply_self_concern_and_distinct_messages():
    agent = WorldAdapter(seeds=pilot.SEEDS)
    try:
        agent.inner.set_attr(agent.agent, "local_qwen_teacher_enabled", 0)
        before_teacher = _count(agent, "TeacherRequest")
        before_host = _count(agent, "HostAction")

        mid, reply = bounded_turn(agent, "Improve your reasoning.", speaker="user")
        attrs = agent.s.node(mid)["attrs"]
        assert attrs["comp_content"] == "reasoning"
        assert "'reasoning'" in reply
        assert _message_concerns(agent, mid) == ["reasoning"]
        candidates = json.loads(attrs["comp_action_target_candidates_json"])
        assert {row["surface"] for row in candidates} == {"your", "reasoning"}
        assert [row["surface"] for row in candidates
                if row.get("selected") == 1] == ["reasoning"]

        mid_bare, reply_bare = bounded_turn(
            agent, "Improve reasoning.", speaker="user")
        assert agent.s.node(mid_bare)["attrs"]["comp_content"] == "reasoning"
        assert "'reasoning'" in reply_bare
        assert _message_concerns(agent, mid_bare) == ["reasoning"]

        mid_it, reply_it = bounded_turn(agent, "Improve it.", speaker="user")
        assert agent.s.node(mid_it)["attrs"]["comp_content"] == "it"
        assert agent.s.node(mid_it)["attrs"]["comp_referent_status"] == "unresolved"
        assert _message_concerns(agent, mid_it) == []
        assert "it" in reply_it.lower()

        mid_amb, reply_amb = bounded_turn(
            agent, "Improve reasoning and understanding.", speaker="user")
        attrs_amb = agent.s.node(mid_amb)["attrs"]
        assert attrs_amb["comp_referent_status"] == "unresolved"
        assert attrs_amb["comp_repair_evidence"] == "ambiguous_action_target"
        assert "Which target do you mean" in reply_amb
        assert "reasoning" in reply_amb and "understanding" in reply_amb
        assert _message_concerns(agent, mid_amb) == []

        original_38638 = (
            "Choose one useful next capability to grow from your retained graph, "
            "beyond the tie-aware max-selection code and after-clause drill. "
            "Inspect your unresolved concerns and recent failures, decide whether "
            "local Qwen can help, and if so create a bounded request through your "
            "existing graph-owned TeacherRequest and replay/adoption path. Do not "
            "invent evidence, repeat a mastered exercise, or claim growth from a "
            "proposal alone.")
        correction_39012 = (
            "Improve your instruction understanding using the failed "
            "self-curriculum turn just recorded. The reusable need is to recognize "
            "a request to choose a learning target from unresolved concerns, not "
            "classify it as wordplay. Decide whether this is a useful concern to "
            "send through your existing learning and teacher path; do not claim "
            "it is fixed.")
        mid_orig, reply_orig = bounded_turn(
            agent, original_38638, speaker="user")
        assert agent.s.node(mid_orig)["attrs"]["comp_dispatch_path"] == "satisfiable"
        assert agent.s.node(mid_orig)["attrs"]["comp_intent"] == (
            "satisfiable:self_curriculum")
        assert "none is eligible" in reply_orig
        assert _message_concerns(agent, mid_orig) == []

        mid_corr, reply_corr = bounded_turn(
            agent, correction_39012, speaker="user")
        corr_attrs = agent.s.node(mid_corr)["attrs"]
        assert corr_attrs["comp_dispatch_path"] == "instruction"
        assert corr_attrs["comp_intent"] == "do:Improve(instruction understanding)"
        assert corr_attrs["comp_content"] == "instruction understanding"
        assert "'instruction understanding'" in reply_corr
        assert "'your'" not in reply_corr
        assert _message_concerns(agent, mid_corr) == ["instruction understanding"]
        assert mid_orig.value != mid_corr.value

        assert _count(agent, "TeacherRequest") == before_teacher
        assert _count(agent, "HostAction") == before_host
    finally:
        agent.close()


def test_local_lesson_origination_replay_and_control_matrix(report):
    assert report["teacher_disconnected"] is True
    assert report["qwen_teacher_calls"] == 0
    assert report["model_calls"] == 0
    assert report["blocked_python_io"] == []
    assert report["result"]["failures_and_limits"] == []

    engineered = report["result"]["engineered_support"]
    assert tuple(engineered["parent_sealed_family1"]) == (0, 3)
    assert tuple(engineered["parent_sealed_family2"]) == (0, 3)
    assert tuple(engineered["learned_sealed_family1"]) == (3, 3)
    assert tuple(engineered["learned_sealed_family2"]) == (3, 3)
    assert tuple(engineered["withdrawn_sealed_family1"]) == (0, 3)
    assert tuple(engineered["withdrawn_sealed_family2"]) == (0, 3)
    assert tuple(engineered["restored_sealed_family1"]) == (3, 3)
    assert tuple(engineered["restored_sealed_family2"]) == (3, 3)

    acquired = report["result"]["acquired"]
    assert acquired["origin_count"] == 1
    assert acquired["lesson_count"] == 1
    assert acquired["binding_count"] == 1
    assert acquired["replay_passed"] == acquired["replay_total"] == 3
    assert acquired["binding_status"] == "adopted"
    assert acquired["binding_selector"] == {
        "role": "content", "pos": "noun", "nominal_rank": 1}
    assert acquired["no_teaching_counts"]["lessons"] == 0
    assert acquired["no_teaching_counts"]["bindings"] == 0
    assert acquired["consolidation_disabled_counts"]["observations"] == 3
    assert acquired["consolidation_disabled_counts"]["corrections"] == 1
    assert acquired["consolidation_disabled_counts"]["lessons"] == 0
    assert acquired["transcript_only_counts"]["observations"] == 3
    assert acquired["transcript_only_counts"]["lessons"] == 0
    assert acquired["bad_evidence_counts"]["origins"] == 1
    assert acquired["bad_evidence_counts"]["lessons"] == 1
    assert acquired["bad_evidence_counts"]["bindings"] == 0

    learned = report["arms"]["learned"]
    origin = learned["origins"][0]
    assert origin["provenance"] == "local_observation"
    assert origin["binding_role"] == "content"
    assert origin["binding_pos"] == "noun"
    assert origin["binding_nominal_rank"] == 1
    assert '"surface":["·?·"]' in origin["binding_template_json"]
    assert "clarity" in origin["witness_json"]
    assert "reasoning" in origin["witness_json"]
    assert learned["replay"][0]["outcome"] == "passed"
    assert learned["replay"][0]["passed_cases"] == 3
    assert learned["bindings"][0]["status"] == "adopted"

    repeat = learned["repeat_suppression"]
    assert repeat["new_origins"] == 0
    assert repeat["new_lessons"] == 0
    assert repeat["new_bindings"] == 0
    assert repeat["final_counts"]["origins"] == 1
    assert repeat["final_counts"]["lessons"] == 1
    assert repeat["final_counts"]["bindings"] == 1

    bad = report["arms"]["bad_evidence"]
    assert bad["origins"][0]["binding_nominal_rank"] == 2
    assert bad["replay"][0]["outcome"] == "failed"
    assert (bad["post_replay_summary"]["lessons"][0]["attrs"]["status"]
            == "blocked")
    assert bad["post_replay_summary"]["counts"]["bindings"] == 0

    for arm in report["arms"].values():
        collected = arm.get("summary") or arm.get("post_replay_summary") or {}
        counts = collected.get("counts") if isinstance(collected, dict) else None
        if counts:
            assert counts["teacher_requests"] == 0
            assert counts["teacher_evidence"] == 0
            assert counts["host_actions"] == 0

    reload_rows = learned["after_reload"]["sealed_and_controls"]
    assert all(row["passed"] for row in reload_rows)
    withdrawal_rows = learned["withdrawal"]["sealed_and_controls"]
    for row in withdrawal_rows:
        if row["family"] in {"postnominal_possessive", "coordinated_target"}:
            assert row["passed"] is False
    restore_rows = learned["restoration"]["sealed_and_controls"]
    assert all(row["passed"] for row in restore_rows)
    for row in reload_rows:
        assert row["teacher_request_delta"] == 0
        assert row["host_action_delta"] == 0
        assert row["lesson_delta"] == 0

    assert report["cost"]["qwen_tokens"] == 0
    assert report["cost"]["qwen_teacher_calls"] == 0
    assert report["cost"]["model_calls"] == 0
    assert report["cost"]["blocked_python_io_attempts"] == 0


def test_phase_a_isolation_report_checks():
    path = (ROOT / "evaluation/reports/"
            "ocelot_phase_a_verify_20261218.json")
    report = json.loads(path.read_text(encoding="utf-8"))
    assert report["teacher_disconnected"] is True
    assert report["qwen_teacher_calls"] == 0
    assert report["blocked_python_io"] == []
    assert all(report["checks"].values()), report["checks"]
    lineage = report["original_lineage"]
    assert lineage["38638"]["id"] != lineage["39012"]["id"]
    assert lineage["38638"]["text"] != lineage["39012"]["text"]
