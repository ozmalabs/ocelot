"""Corrected v2 local-lesson measurement: released reply, quality, effects."""
from __future__ import annotations

import importlib.util
import json
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
pytest.importorskip("substrate_rs")

from domains.local_lesson_learning import (  # noqa: E402
    EVALUATOR_ID_V2,
    _case_passed_v2,
)
from domains.local_lesson_learning import _message_facts, bounded_turn  # noqa: E402


def _load(name: str, script: str):
    spec = importlib.util.spec_from_file_location(name, ROOT / script)
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


pilot_v2 = _load("ocelot_independent_learning_experiment_v2",
                 "scripts/ocelot_independent_learning_experiment_v2.py")
REPORT = ROOT / "evaluation/reports/ocelot_independent_learning_acquisition_v2_20261218.json"


def _facts(**overrides):
    facts = {
        "target": "",
        "referent_status": "",
        "repair_evidence": "",
        "repair_focus": "",
        "alternatives": [],
        "learned_binding_applied": None,
        "dispatch_path": "",
        "intent": "",
        "comp_kind": "instruction",
        "released_reply": "",
        "self_concerns": [],
        "teacher_requests": [],
        "host_actions": [],
    }
    facts.update(overrides)
    return facts


def test_generic_nonempty_reply_is_not_clarification():
    case = {"expected": "clarify", "clarification_kind": "unresolved",
            "required_tokens": ["it"]}
    facts = _facts(target="it", referent_status="unresolved",
                   released_reply="I am Jabberwock.")
    passed, quality = _case_passed_v2(
        case, facts, lesson_count_delta=0, teacher_delta=0, host_delta=0)
    assert passed is False
    assert quality["answer_quality"] is False
    assert "not_an_appropriate_clarification_question" in quality["failure_reasons"]

    good = _facts(target="it", referent_status="unresolved",
                  released_reply="What do you mean by 'it'?")
    passed, quality = _case_passed_v2(
        case, good, lesson_count_delta=0, teacher_delta=0, host_delta=0)
    assert passed is True
    assert quality["answer_quality"] is True


def test_clarification_echoing_frobulation_is_route_only_not_wordplay():
    case = {"expected": "wordplay", "wordplay_root": "frob",
            "wordplay_gloss_tokens": ["act", "process"]}
    echo = _facts(target="", comp_kind="question",
                  dispatch_path="wordplay", intent="wordplay:frobulation",
                  released_reply="I don't know 'What is frobulation' — what does it mean?")
    passed, quality = _case_passed_v2(
        case, echo, lesson_count_delta=0, teacher_delta=0, host_delta=0)
    assert passed is False
    assert quality["route_preserved"] is True
    assert quality["answer_quality"] is False
    assert "clarification_counted_as_wordplay" in quality["failure_reasons"]

    genuine = _facts(
        comp_kind="question", dispatch_path="wordplay",
        intent="wordplay:frobulation",
        released_reply=("It sounds like a playful coinage from 'frob' — I'd read "
                        "-ation as the act or process of frobbing (shape inference, "
                        "not a dictionary definition)."))
    passed, quality = _case_passed_v2(
        case, genuine, lesson_count_delta=0, teacher_delta=0, host_delta=0)
    assert passed is True
    assert quality["route_preserved"] and quality["answer_quality"]


def test_coordinated_clarification_must_preserve_and_name_both():
    case = {"expected": "clarify", "clarification_kind": "coordinated",
            "required_tokens": ["accuracy", "clarity"]}
    silent = _facts(
        target="accuracy", referent_status="supported",
        repair_evidence="resolved_by_learned_binding",
        learned_binding_applied=1.0, alternatives=["accuracy", "clarity"],
        released_reply="I understand -- you'd like me to fix 'accuracy'.",
        self_concerns=[{"content": "accuracy", "status": "noted"}])
    passed, quality = _case_passed_v2(
        case, silent, lesson_count_delta=0, teacher_delta=0, host_delta=0)
    assert passed is False
    assert quality["answer_quality"] is False

    dropped = _facts(
        target="Fix accuracy and it.", referent_status="unresolved",
        repair_evidence="ambiguous_action_target",
        alternatives=["accuracy", "it"],
        released_reply="Which target do you mean: accuracy?")
    case_pronoun = {"expected": "clarify",
                    "clarification_kind": "coordinated",
                    "required_tokens": ["accuracy", "it"]}
    passed, quality = _case_passed_v2(
        case_pronoun, dropped, lesson_count_delta=0, teacher_delta=0,
        host_delta=0)
    assert passed is False
    assert "clarification_omits_target" in quality["failure_reasons"]

    good = _facts(
        target="Fix accuracy and it.", referent_status="unresolved",
        repair_evidence="ambiguous_action_target",
        alternatives=["accuracy", "it"],
        released_reply="Which target do you mean: accuracy or it?")
    passed, quality = _case_passed_v2(
        case_pronoun, good, lesson_count_delta=0, teacher_delta=0, host_delta=0)
    assert passed is True
    assert quality["answer_quality"] is True


def test_bind_requires_released_reply_matching_concern_and_effects():
    case = {"expected": "bind:error"}
    good = _facts(
        target="error", referent_status="supported",
        repair_evidence="resolved_by_learned_binding",
        learned_binding_applied=1.0,
        released_reply="I understand -- you'd like me to fix 'error'.",
        self_concerns=[{"content": "error", "status": "noted"}])
    passed, quality = _case_passed_v2(
        case, good, lesson_count_delta=0, teacher_delta=0, host_delta=0)
    assert passed is True
    bad_effect = _facts(
        target="error", referent_status="supported",
        repair_evidence="resolved_by_learned_binding",
        learned_binding_applied=1.0,
        released_reply="I understand -- you'd like me to fix 'error'.",
        self_concerns=[{"content": "error", "status": "noted"}])
    passed, quality = _case_passed_v2(
        case, bad_effect, lesson_count_delta=1, teacher_delta=0, host_delta=0)
    assert passed is False


def test_v2_report_corrects_prior_claims_and_reports_nulls():
    report = json.loads(REPORT.read_text(encoding="utf-8"))
    assert report["schema"] == "ocelot_independent_learning_acquisition.v2"
    assert report["teacher_disconnected"] is True
    assert report["cost"]["qwen_tokens"] == 0
    assert report["cost"]["qwen_teacher_calls"] == 0
    assert report["cost"]["model_calls"] == 0
    assert report["cost"]["blocked_python_io_attempts"] == 0
    assert report["result"]["failures_and_limits"] == []
    acquired = report["result"]["acquired"]
    assert acquired["replay_outcome"] == "passed"
    assert acquired["replay_passed"] == acquired["replay_total"] == 4
    assert acquired["binding_status"] == "adopted"
    assert acquired["binding_selector"]["role"] == "content"
    assert acquired["binding_selector"]["pos"] == "noun"
    assert acquired["binding_selector"]["nominal_rank"] == 1
    assert acquired["binding_selector"]["evaluator_id"] == EVALUATOR_ID_V2
    assert acquired["no_teaching_counts"]["lessons"] == 0
    assert acquired["consolidation_disabled_counts"]["lessons"] == 0
    assert acquired["transcript_only_counts"]["lessons"] == 0
    assert acquired["bad_evidence_counts"]["bindings"] == 0

    engineered = report["result"]["engineered_support"]
    assert tuple(engineered["parent_sealed_family1"]) == (0, 3)
    assert tuple(engineered["learned_sealed_family1"]) == (3, 3)
    assert tuple(engineered["withdrawn_sealed_family1"]) == (0, 3)
    assert tuple(engineered["restored_sealed_family1"]) == (3, 3)
    # Coordinated cases are clarified by both parent and learned states; the
    # prior v1 "learned transfer" was a silent-drop measurement artefact.
    assert tuple(engineered["parent_coordinated_target"]) == (3, 3)
    assert tuple(engineered["learned_coordinated_target"]) == (3, 3)
    assert tuple(engineered["parent_pronoun_coordination"]) == (2, 2)
    assert tuple(engineered["learned_pronoun_coordination"]) == (2, 2)

    nulls = report["result"]["actual_nulls"]
    assert nulls["wordplay_answer_quality"]["route_preserved"] is True
    assert nulls["wordplay_answer_quality"]["answer_quality"] is False
    assert "clarification_counted_as_wordplay" in \
        nulls["wordplay_answer_quality"]["failure_reasons"]
    assert nulls["wrong_first_selector"][0]["case_id"] == \
        "audit_wrong_first_ordinal"
    assert nulls["wrong_first_selector"][0]["target"] == "second"
    assert nulls["wrong_first_selector"][0]["passed"] is False
    assert nulls["coordinated_family_gain"]["parent"] == [3, 3]
    assert nulls["coordinated_family_gain"]["learned"] == [3, 3]

    audit = report["result"]["selector_audit"]
    assert audit["audit_reversed_coordination_a"]["passed"] is True
    assert audit["audit_reversed_coordination_b"]["passed"] is True
    assert audit["audit_reversed_possessive"]["passed"] is True
    assert audit["audit_ambiguous_logic_clarity"]["passed"] is True
    assert audit["audit_ambiguous_quality_it"]["passed"] is True
    for row in report["arms"]["learned"]["after_reload"]["sealed_and_controls"]:
        assert row["released_reply"]
        assert row["teacher_request_delta"] == 0
        assert row["host_action_delta"] == 0
        assert row["lesson_delta"] == 0


def test_current_coordination_guard_and_pronoun_preservation():
    agent = pilot_v2.WorldAdapter(seeds=pilot_v2.SEEDS)
    try:
        agent.inner.set_attr(agent.agent, "local_qwen_teacher_enabled", 0)
        binding = agent.s.add_node("LearnedInstructionConstruction", {
            "status": "adopted",
            "operation": "select_target_candidate_by_learned_shape",
            "binding_role": "content",
            "binding_pos": "noun",
            "binding_nominal_rank": 1,
            "provenance": "test",
        })
        agent.inner.add_edge_unchecked(
            agent.agent, "holds_learned_instruction_construction", binding)
        for text, tokens in (
                ("Fix accuracy and clarity.", ("accuracy", "clarity")),
                ("Improve it and the quality.", ("it", "quality")),
                ("Fix accuracy and it.", ("accuracy", "it"))):
            mid, reply = bounded_turn(agent, text, speaker="Probe")
            attrs = agent.s.node(mid)["attrs"]
            assert attrs.get("comp_learned_binding_applied") != 1.0
            assert attrs.get("comp_repair_evidence") == "ambiguous_action_target"
            alternatives = json.loads(
                attrs.get("comp_action_target_alternatives_json") or "[]")
            assert set(tokens) <= set(alternatives)
            assert "which target do you mean" in reply.casefold()
            assert all(token in reply.casefold() for token in tokens)
            facts = _message_facts(agent, mid, released_reply=reply)
            assert facts.get("self_concerns") == []
        mid, reply = bounded_turn(
            agent, "Fix the error in your reasoning.", speaker="Probe")
        attrs = agent.s.node(mid)["attrs"]
        assert attrs.get("comp_content") == "error"
        assert attrs.get("comp_learned_binding_applied") == 1.0
        assert "'error'" in reply
    finally:
        agent.close()
