"""Registered Qwen program candidates stay bounded and become learner-readable."""
from __future__ import annotations

import json
import hashlib
import os
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
for path in (ROOT, os.path.join(ROOT, "runners", "dsl", "python"),
             os.path.join(ROOT, "scripts")):
    if path not in sys.path:
        sys.path.insert(0, path)

pytest.importorskip("substrate_rs")

from domains import code_write_growth as cwg  # noqa: E402
from domains import code_writing as cw  # noqa: E402
from domains.conversation_action import satisfiable_reply  # noqa: E402
from domains import qwen_program_replay as replay  # noqa: E402
from domains.teacher_construction_replay import evaluate_pending as evaluate_conversation_construction  # noqa: E402
from domains.qwen_teacher import _code_write_instruction  # noqa: E402
from domains.teacher_dispatch import _questions_from_request  # noqa: E402
from substrate.boot_all import load_all_seeds  # noqa: E402
from substrate.world_adapter import WorldAdapter  # noqa: E402


@pytest.fixture(autouse=True)
def _disable_real_seed_writes(monkeypatch):
    monkeypatch.setenv("OZMA_SEED_PERSIST_DISABLED", "1")


def _scalar_evaluator():
    return {
        "evaluator_id": "scalar_multiplication.v1",
        "evaluator_version": 1,
        "program_shape": "scalar_multiplication.v1",
        "function_name": "double_value",
        "multiplier": 2,
        "cases": [
            {"id": "positive_integer", "inputs": {"value": 3}, "expected": 6},
            {"id": "negative_integer", "inputs": {"value": -4}, "expected": -8},
            {"id": "zero", "inputs": {"value": 0}, "expected": 0},
            {"id": "fractional_value", "inputs": {"value": 2.5}, "expected": 5.0},
        ],
    }


def test_scalar_multiplier_program_candidate_is_typed_and_shape_bounded(
        tmp_path, monkeypatch):
    registry = tmp_path / "evaluators"
    registry.mkdir()
    (registry / "scalar_multiplication.v1.json").write_text(
        json.dumps(_scalar_evaluator()), encoding="utf-8")
    monkeypatch.setenv("OCELOT_QWEN_EVALUATOR_DIR", str(registry))

    evaluator = replay._load_evaluator("scalar_multiplication.v1")
    assert len(evaluator["cases"]) == 4
    assert replay._safe_candidate(
        "def double_value(y):\n    return y * 2\n",
        "double_value", evaluator["program_shape"])
    assert replay._safe_candidate(
        "def double_value(y):\n    return 2.0 * y\n",
        "double_value", evaluator["program_shape"])
    assert not replay._safe_candidate(
        "def double_value(y):\n    return y + 2\n",
        "double_value", evaluator["program_shape"])
    assert not replay._safe_candidate(
        "def double_value(y):\n    return y * 2 + 1\n",
        "double_value", evaluator["program_shape"])
    assert not replay._safe_candidate(
        "def another_name(y):\n    return y * 2\n",
        "double_value", evaluator["program_shape"])


def test_scalar_multiplier_teacher_instruction_uses_the_registered_task():
    instruction = _code_write_instruction({
        "evaluator_id": "scalar_multiplication.v1",
        "program_task_content": "Write double_value(y) returning twice y.",
        "question_content": "The double_value subtask has no held shape.",
    })
    assert "scalar_multiplication.v1" in instruction
    assert "double_value(y) returning twice y" in instruction
    assert "code-write construction" in instruction
    assert "best-effort" in instruction


def test_teacher_question_projection_preserves_registered_program_task():
    _, question = _questions_from_request({
        "question_kind": "generalize_code_write_capability",
        "question_predicate": "multi-ask code request: double_value",
        "question_content": "The second code shape is missing.",
        "program_task_content": "Write double_value(y) returning twice y.",
        "evaluator_id": "scalar_multiplication.v1",
    })
    assert question.candidate_interpretation["program_task_content"] == (
        "Write double_value(y) returning twice y.")
    assert "Write double_value(y) returning twice y." in _code_write_instruction(
        question.candidate_interpretation)


def test_scalar_multiplier_example_round_trips_after_reload_without_qwen(
        tmp_path, monkeypatch):
    agent = WorldAdapter(seeds=())
    report = load_all_seeds(agent)
    assert not report["failed"]
    source = "def double_value(y):\n    return y * 2\n"
    contract = [
        {"inputs": {"y": 3}, "expected": 6},
        {"inputs": {"y": -4}, "expected": -8},
        {"inputs": {"y": 0}, "expected": 0},
        {"inputs": {"y": 2.5}, "expected": 5.0},
    ]
    learned = cwg.teach_write_shape_from_example(
        agent, source,
        request_text="Write a Python function double_value(y) that returns twice y.",
        func_name="double_value", contract_examples=contract,
        seeds_dir=tmp_path)
    assert learned["ok"], learned

    monkeypatch.setenv("OCELOT_QWEN_LEARNED_SEEDS_DIR", str(tmp_path))
    reloaded = WorldAdapter(seeds=())
    report = load_all_seeds(reloaded)
    assert not report["failed"]
    assert replay.load_saved_code_write_shapes(reloaded) == 1
    generated = cw.write_function_from_request(
        reloaded,
        "Write a Python function double_value(count) returning two times count.")
    assert generated["ok"], generated
    namespace = {}
    exec(generated["source"], namespace)  # noqa: S102 - isolated generated function
    assert [namespace["double_value"](value)
            for value in (7, -3, 0, 1.25)] == [14, -6, 0, 2.5]


def test_selected_double_value_gap_uses_graph_owned_program_teacher_path():
    agent = WorldAdapter(seeds=())
    report = load_all_seeds(agent, seed_ids=["self_curriculum_teacher_dispatch"])
    assert not report["failed"]
    selection = agent.s.add_node("SelfCurriculumSelection", {
        "status": "selected",
        "operation": "generalize_conversation_skill_across_batch",
        "teacher_dispatch_contract": "jabberwock_selection_to_teacher.v1",
        "teacher_request_minted": False,
        "selected_evaluation_dimension": "multi-ask code request: double_value",
    })
    concern = agent.s.add_node("SelfConcern", {
        "status": "promoted", "kind": "reply_fix",
        "content": "Independent replay found a missing double_value code shape.",
    })
    agent.inner.add_edge_unchecked(
        agent.agent, "has_self_curriculum_selection", selection)
    agent.inner.add_edge_unchecked(selection, "opened_concern", concern)

    agent.tick()

    requests = list(agent.s.nodes("TeacherRequest"))
    assert len(requests) == 1
    attrs = agent.s.node(requests[0])["attrs"]
    assert attrs["question_kind"] == "generalize_code_write_capability"
    assert attrs["evaluator_id"] == "scalar_multiplication.v1"
    assert attrs["program_task_content"] == (
        "Write a Python function double_value(y) that returns twice y.")
    assert "code shape" in attrs["instruction_context"]


def test_reflective_learning_selector_operation_mints_linked_teacher_request():
    """The live conversation_profile learner operation must match the seeded
    Jabberwock-to-Qwen dispatch contract, without waiting for a duplicate
    standing-concern bridge."""
    from domains.teacher_construction_replay import SELF_CURRICULUM_OPERATION

    agent = WorldAdapter(seeds=())
    report = load_all_seeds(agent, seed_ids=["self_curriculum_teacher_dispatch"])
    assert not report["failed"]
    selection = agent.s.add_node("SelfCurriculumSelection", {
        "status": "selected",
        "operation": SELF_CURRICULUM_OPERATION,
        "teacher_dispatch_contract": "jabberwock_selection_to_teacher.v1",
        "teacher_request_minted": False,
        "selected_evaluation_dimension": "whole-turn rotating cross-family completion",
        "selected_kinds": ["reply_quality"],
    })
    concern = agent.s.add_node("SelfConcern", {
        "status": "noted", "source": "self_curriculum", "kind": "reply_fix",
        "content": "A retained whole-turn cross-family completion failure.",
        "curriculum_teacher_request_minted": True,
        "task_dialogue_required": True,
        "task_dialogue": [
            {"role": "user", "text": "Compare the ferry and train."},
            {"role": "assistant", "text": "The ferry is cheaper."},
            {"role": "user", "text": "Speed matters more now."},
            {"role": "assistant", "text": "The train is faster."},
        ],
    })
    agent.inner.add_edge_unchecked(
        agent.agent, "has_self_curriculum_selection", selection)
    agent.inner.add_edge_unchecked(selection, "opened_concern", concern)

    agent.tick()

    requests = list(agent.inner.neighbours(selection, "seeks_teacher"))
    assert len(requests) == 1
    request = requests[0]
    attrs = agent.s.node(request)["attrs"]
    assert agent.s.node(request)["type"] == "TeacherRequest"
    assert attrs["status"] == "requested"
    assert attrs["origin"] == "jabberwock_selected_conversation_curriculum"
    assert attrs["question_predicate"] == (
        "whole-turn rotating cross-family completion")
    assert attrs["task_dialogue_required"] is True
    assert attrs["task_dialogue"] == agent.s.node(concern)["attrs"]["task_dialogue"]
    assert request in set(agent.inner.neighbours(concern, "seeks_teacher"))
    assert agent.s.node(selection)["attrs"]["teacher_request_minted"] is True


def test_resume_refresh_updates_legacy_curriculum_rule_before_firing(
        tmp_path, monkeypatch):
    """A checkpoint with the legacy dispatcher body must refresh to the
    current selector operation during the daemon's scoped seed reconciliation."""
    import jabberwock_daemon as jd
    from domains.teacher_construction_replay import SELF_CURRICULUM_OPERATION
    from substrate import seed_loader

    seed_path = os.path.join(ROOT, "seeds", "self_curriculum_teacher_dispatch.json")
    legacy_seed = json.loads(open(seed_path, encoding="utf-8").read())
    legacy_seed["depends_on"] = []
    rule = next(item for item in legacy_seed["rules"]
                if item["name"] == "request_qwen_for_jabberwock_selected_conversation_gap_once")
    operation = rule["where"]["items"][1]
    assert operation["type"] == "Or"
    first_legacy_branch = next(
        item for item in operation["items"]
        if item["b"]["value"] == "generalize_conversation_skill_across_batch")
    rule["where"]["items"][1] = first_legacy_branch
    (tmp_path / "self_curriculum_teacher_dispatch.json").write_text(
        json.dumps(legacy_seed), encoding="utf-8")

    agent = WorldAdapter(seeds=())
    report = load_all_seeds(
        agent, seed_dir=str(tmp_path), seed_ids=["self_curriculum_teacher_dispatch"])
    assert not report["failed"]
    monkeypatch.setattr(seed_loader, "SEED_DIR", os.path.join(ROOT, "seeds"))

    refreshed = jd._reconcile_seed_rules(
        agent, seed_ids={"self_curriculum_teacher_dispatch"})
    assert refreshed >= 1

    selection = agent.s.add_node("SelfCurriculumSelection", {
        "status": "selected", "operation": SELF_CURRICULUM_OPERATION,
        "teacher_dispatch_contract": "jabberwock_selection_to_teacher.v1",
        "teacher_request_minted": False,
        "selected_evaluation_dimension": "whole-turn rotating cross-family completion",
        "selected_kinds": ["reply_quality"],
    })
    concern = agent.s.add_node("SelfConcern", {
        "status": "noted", "source": "self_curriculum", "kind": "reply_fix",
        "content": "A broad selected conversation trajectory.",
        "curriculum_teacher_request_minted": True,
    })
    agent.inner.add_edge_unchecked(
        agent.agent, "has_self_curriculum_selection", selection)
    agent.inner.add_edge_unchecked(selection, "opened_concern", concern)

    agent.tick()

    requests = list(agent.inner.neighbours(selection, "seeks_teacher"))
    assert len(requests) == 1
    assert agent.s.node(requests[0])["type"] == "TeacherRequest"
    assert agent.s.node(requests[0])["attrs"]["origin"] == (
        "jabberwock_selected_conversation_curriculum")


def test_selected_curriculum_rule_does_not_duplicate_standing_lineage_request():
    """A promoted selection with an existing standing-concern TeacherRequest
    must not acquire a second direct request during rule refresh."""
    from domains.teacher_construction_replay import SELF_CURRICULUM_OPERATION

    agent = WorldAdapter(seeds=())
    report = load_all_seeds(agent, seed_ids=["self_curriculum_teacher_dispatch"])
    assert not report["failed"]
    selection = agent.s.add_node("SelfCurriculumSelection", {
        "status": "selected", "operation": SELF_CURRICULUM_OPERATION,
        "teacher_dispatch_contract": "jabberwock_selection_to_teacher.v1",
        "teacher_request_minted": False,
        "selected_evaluation_dimension": "whole-turn rotating cross-family completion",
        "selected_kinds": ["reply_quality"],
    })
    concern = agent.s.add_node("SelfConcern", {
        "status": "promoted", "source": "self_curriculum", "kind": "reply_fix",
        "content": "A broad selected conversation trajectory.",
        "curriculum_teacher_request_minted": True,
    })
    standing = agent.s.add_node("StandingConcern", {
        "status": "processed", "source": "conversation_promoted",
    })
    existing = agent.s.add_node("TeacherRequest", {
        "status": "completed", "origin": "standing_concern",
        "teacher_tier": "llm",
        "question_predicate": "whole-turn rotating cross-family completion",
    })
    agent.inner.add_edge_unchecked(
        agent.agent, "has_self_curriculum_selection", selection)
    agent.inner.add_edge_unchecked(selection, "opened_concern", concern)
    agent.inner.add_edge_unchecked(concern, "promoted_to", standing)
    agent.inner.add_edge_unchecked(standing, "seeks_teacher", existing)

    agent.tick()

    assert list(agent.s.nodes("TeacherRequest")) == [existing]
    assert not agent.inner.neighbours(selection, "seeks_teacher")


def test_selected_conversation_curriculum_opens_linked_qwen_clarification():
    agent = WorldAdapter(seeds=())
    report = load_all_seeds(agent, seed_ids=["self_curriculum_teacher_dispatch"])
    assert not report["failed"]
    selection = agent.s.add_node("SelfCurriculumSelection", {
        "status": "selected",
        "operation": "generalize_conversation_skill_across_batch",
        "teacher_dispatch_contract": "jabberwock_selection_to_teacher.v1",
        "teacher_request_minted": False,
        "selected_evaluation_dimension": "conversation context follow-up",
    })
    concern = agent.s.add_node("SelfConcern", {
        "status": "noted", "kind": "reply_fix",
        "content": ("This was a direct request for your assessment, but the reply "
                    "repeated the user turn verbatim. Trace shows comp_kind=statement, "
                    "comp_intent=assert, route=bulk_conversation_intent_preservation, "
                    "semantic_event=acknowledge. Please investigate the parse/dispatch "
                    "cause and decide what the supplied evidence supports. This flag "
                    "concerns failure to answer; it does not penalize disagreement with "
                    "the developer. Do not infer a conclusion or claim learning without "
                    "evidence."),
    })
    agent.inner.add_edge_unchecked(
        agent.agent, "has_self_curriculum_selection", selection)
    agent.inner.add_edge_unchecked(selection, "opened_concern", concern)
    agent.tick()
    first = agent.s.nodes("TeacherRequest")[0]
    assert agent.s.node(first)["attrs"]["clarification_round"] == 0
    assert agent.s.node(first)["attrs"]["question_predicate"] == (
        "conversation context follow-up")
    assert "does not penalize disagreement with the developer" in (
        agent.s.node(first)["attrs"]["question_content"])
    assert "Exact selected capability label: conversation context follow-up" in (
        agent.s.node(first)["attrs"]["instruction_context"])
    agent.inner.set_attr(first, "status", "completed")

    evidence = agent.s.add_node("TeacherEvidence", {
        "status": "received", "teacher_source": "arcangel:qwen4-35b-a3b",
        "verdict": "ambiguous", "missing_assumptions": [
            "which prior turn supplies the date"],
        "candidate_constructions": [{
            "name": "conversation context follow-up",
            "pattern": "retain and resolve prior-turn entities",
        }],
    })
    agent.inner.add_edge_unchecked(first, "has_evidence", evidence)
    agent.tick()

    requests = list(agent.s.nodes("TeacherRequest"))
    assert len(requests) == 2
    followup = next(node for node in requests if node != first)
    attrs = agent.s.node(followup)["attrs"]
    assert attrs["clarification_round"] == 1
    assert attrs["origin"] == "jabberwock_selected_conversation_curriculum"
    assert "which prior turn supplies the date" in attrs["instruction_context"]
    assert "may disagree with Jabberwock's diagnosis" in attrs["instruction_context"]
    assert followup in set(agent.inner.neighbours(first, "clarified_by"))
    assert followup in set(agent.inner.neighbours(
        selection, "seeks_teacher"))
    assert agent.s.node(first)["attrs"]["clarification_minted"] is True

    agent.inner.set_attr(followup, "status", "completed")
    second_evidence = agent.s.add_node("TeacherEvidence", {
        "status": "received", "teacher_source": "arcangel:qwen4-35b-a3b",
        "verdict": "ambiguous", "missing_assumptions": [
            "the evaluator still lacks a transfer case"],
        "semantic_differences": ["the proposal does not cover the original follow-up"],
        "candidate_constructions": [],
    })
    agent.inner.add_edge_unchecked(followup, "has_evidence", second_evidence)
    agent.tick()

    requests = list(agent.s.nodes("TeacherRequest"))
    assert len(requests) == 3
    final_turn = next(node for node in requests if node not in {first, followup})
    final_attrs = agent.s.node(final_turn)["attrs"]
    assert final_attrs["clarification_round"] == 2
    assert "final bounded exchange" in final_attrs["instruction_context"]
    assert final_turn in set(agent.inner.neighbours(followup, "clarified_by"))


def test_non_panel_curriculum_uses_canonical_label_and_requests_alignment_turn():
    agent = WorldAdapter(seeds=())
    report = load_all_seeds(agent, seed_ids=["self_curriculum_teacher_dispatch"])
    assert not report["failed"]
    selection = agent.s.add_node("SelfCurriculumSelection", {
        "status": "selected",
        "operation": "generalize_conversation_skill_across_batch",
        "teacher_dispatch_contract": "jabberwock_selection_to_teacher.v1",
        "teacher_request_minted": False,
        "selected_evaluation_dimension": None,
        "selected_kinds": ["reply_fix"],
    })
    concern = agent.s.add_node("SelfConcern", {
        "status": "noted", "kind": "reply_fix",
        "content": "A direct request for assessment was echoed verbatim.",
    })
    agent.inner.add_edge_unchecked(
        agent.agent, "has_self_curriculum_selection", selection)
    agent.inner.add_edge_unchecked(selection, "opened_concern", concern)
    agent.tick()
    first = next(node for node in agent.s.nodes("TeacherRequest")
                 if agent.s.node(node)["attrs"].get("origin")
                 == "jabberwock_selected_conversation_curriculum")
    assert agent.s.node(first)["attrs"]["question_predicate"] == (
        "conversation reply-fix capability")
    assert "Exact selected capability label: conversation reply-fix capability" in (
        agent.s.node(first)["attrs"]["instruction_context"])

    agent.inner.set_attr(first, "status", "completed")
    first_evidence = agent.s.add_node("TeacherEvidence", {
        "status": "received", "teacher_source": "arcangel:qwen4-35b-a3b",
        "verdict": "supported", "verification_policy": "independent_witness",
        "candidate_constructions": [{"name": "request_intent_guard",
                                     "pattern": "reclassify direct assessment asks"}],
    })
    first_proposal = agent.s.add_node("TeacherConstructionCandidate", {
        "status": "proposed", "name": "request_intent_guard",
        "pattern": "reclassify direct assessment asks",
    })
    agent.inner.add_edge_unchecked(first, "has_evidence", first_evidence)
    agent.inner.add_edge_unchecked(first_evidence, "proposes_construction", first_proposal)
    agent.tick()
    assert list(agent.s.nodes("LessonCandidate")) == []
    followups = [node for node in agent.s.nodes("TeacherRequest") if node != first]
    assert len(followups) == 1
    second = followups[0]
    assert agent.s.node(second)["attrs"]["clarification_round"] == 1

    agent.inner.set_attr(second, "status", "completed")
    second_evidence = agent.s.add_node("TeacherEvidence", {
        "status": "received", "teacher_source": "arcangel:qwen4-35b-a3b",
        "verdict": "corrected", "verification_policy": "independent_witness",
        "candidate_constructions": [{
            "name": "request_intent_guard_with_answer_fallback",
            "pattern": "reclassify direct assessment asks and route to an answer faculty",
        }],
    })
    second_proposal = agent.s.add_node("TeacherConstructionCandidate", {
        "status": "proposed", "name": "request_intent_guard_with_answer_fallback",
        "pattern": "reclassify direct assessment asks and route to an answer faculty",
    })
    agent.inner.add_edge_unchecked(second, "has_evidence", second_evidence)
    agent.inner.add_edge_unchecked(second_evidence, "proposes_construction", second_proposal)
    agent.tick()
    assert list(agent.s.nodes("LessonCandidate")) == []
    final = [node for node in agent.s.nodes("TeacherRequest")
             if node not in {first, second}]
    assert len(final) == 1
    assert agent.s.node(final[0])["attrs"]["clarification_round"] == 2
    assert agent.s.node(final[0])["attrs"]["question_predicate"] == (
        "conversation reply-fix capability")
    assert "Exact label:" in (
        agent.s.node(final[0])["attrs"]["instruction_context"])
    assert final[0] in set(agent.inner.neighbours(second, "clarified_by"))


def test_selected_synthetic_concern_does_not_launch_duplicate_standing_qwen_request():
    agent = WorldAdapter(seeds=())
    report = load_all_seeds(agent, seed_ids=["self_curriculum_teacher_dispatch"])
    assert not report["failed"]
    agent.inner.set_attr(agent.agent, "local_qwen_teacher_enabled", 1)
    selection = agent.s.add_node("SelfCurriculumSelection", {
        "status": "selected",
        "operation": "generalize_conversation_skill_across_batch",
        "teacher_dispatch_contract": "jabberwock_selection_to_teacher.v1",
        "teacher_request_minted": False,
        "selected_evaluation_dimension": "conversation evidence disagreement",
    })
    concern = agent.s.add_node("SelfConcern", {
        "status": "promoted", "source": "self_curriculum", "kind": "reply_fix",
        "content": "Selected open conversation gap.",
        "curriculum_teacher_request_minted": True,
    })
    standing = agent.s.add_node("StandingConcern", {
        "status": "pending", "source": "conversation_promoted",
        "name": "selected_open_conversation_gap", "about": "Selected open gap",
    })
    agent.inner.add_edge_unchecked(
        agent.agent, "has_self_curriculum_selection", selection)
    agent.inner.add_edge_unchecked(agent.agent, "has_self_concern", concern)
    agent.inner.add_edge_unchecked(selection, "opened_concern", concern)
    agent.inner.add_edge_unchecked(concern, "promoted_to", standing)
    agent.tick()
    requests = list(agent.s.nodes("TeacherRequest"))
    assert len(requests) == 1
    assert agent.s.node(requests[0])["attrs"]["origin"] == (
        "jabberwock_selected_conversation_curriculum")


def test_jabberwock_can_select_self_improvement_concern_for_qwen_curriculum():
    from types import SimpleNamespace

    agent = WorldAdapter(seeds=())
    report = load_all_seeds(agent, seed_ids=["self_curriculum_teacher_dispatch"])
    assert not report["failed"]
    agent.inner.set_attr(agent.agent, "local_qwen_teacher_enabled", 1)
    concern = agent.s.add_node("SelfConcern", {
        "status": "noted", "source": "conversation", "kind": "self_improvement",
        "predicate": "improve",
        "content": "Recognize requests to choose a learning target from unresolved concerns.",
    })

    result = satisfiable_reply(
        agent, SimpleNamespace(dispatch={"target": "self_curriculum"}))
    assert result["acted"]
    assert result["selected_concerns"] == [int(concern.value)]
    agent.tick()

    requests = list(agent.s.nodes("TeacherRequest"))
    assert len(requests) == 1
    attrs = agent.s.node(requests[0])["attrs"]
    assert attrs["question_kind"] == "generalize_self_improvement_capability"
    assert attrs["question_predicate"] == "self-directed learning capability"
    assert "Exact selected capability label: self-directed learning capability" in (
        attrs["instruction_context"])


@pytest.mark.parametrize(("answer_slot", "expected_outcome"), [
    ("y", "adopted"),
    ("x", "followup"),
])
def test_selected_conversation_proposal_is_replayed_then_adopted_or_challenged(
        answer_slot, expected_outcome):
    agent = WorldAdapter(seeds=())
    report = load_all_seeds(agent, seed_ids=["self_curriculum_teacher_dispatch"])
    assert not report["failed"]
    selection = agent.s.add_node("SelfCurriculumSelection", {
        "status": "selected",
        "operation": "generalize_conversation_skill_across_batch",
        "teacher_dispatch_contract": "jabberwock_selection_to_teacher.v1",
        "teacher_request_minted": False,
        "selected_evaluation_dimension": "conversation after ordering",
    })
    concern = agent.s.add_node("SelfConcern", {
        "status": "noted", "kind": "reply_fix",
        "content": "Independent dialogue replay found an after-ordering gap.",
    })
    agent.inner.add_edge_unchecked(
        agent.agent, "has_self_curriculum_selection", selection)
    agent.inner.add_edge_unchecked(selection, "opened_concern", concern)
    agent.tick()
    request = agent.s.nodes("TeacherRequest")[0]
    agent.inner.set_attr(request, "status", "completed")
    evidence = agent.s.add_node("TeacherEvidence", {
        "status": "received", "teacher_source": "arcangel:qwen4-35b-a3b",
        "verification_policy": "independent_witness", "verdict": "supported",
        "lesson_key": "conversation_after_ordering",
        "semantic_differences": [], "candidate_concepts": [],
        "candidate_relations": [], "candidate_frames": [],
        "candidate_constructions": [], "missing_assumptions": [],
        "clarification_propositions": [], "evidence": ["selected dialogue case"],
    })
    agent.inner.add_edge_unchecked(request, "has_evidence", evidence)
    agent.tick()

    # A supported first response still receives a Jabberwock-authored turn.
    # Nothing is staged for replay until Qwen has answered that challenge.
    assert list(agent.s.nodes("LessonCandidate")) == []
    requests = list(agent.s.nodes("TeacherRequest"))
    assert len(requests) == 2
    negotiation = next(node for node in requests if node != request)
    negotiation_attrs = agent.s.node(negotiation)["attrs"]
    assert negotiation_attrs["clarification_round"] == 1
    assert "Before independent replay" in negotiation_attrs["instruction_context"]
    assert negotiation in set(agent.inner.neighbours(request, "clarified_by"))

    agent.inner.set_attr(negotiation, "status", "completed")
    second_evidence = agent.s.add_node("TeacherEvidence", {
        "status": "received", "teacher_source": "arcangel:qwen4-35b-a3b",
        "verification_policy": "independent_witness", "verdict": "supported",
        "lesson_key": "conversation_after_ordering",
        "semantic_differences": [], "candidate_concepts": [],
        "candidate_relations": [], "candidate_frames": [],
        "candidate_constructions": [{
            "name": "conversation after ordering",
            "pattern": (f"answer: {answer_slot} is the earlier first event after "
                        "the quoted connective after"),
        }], "missing_assumptions": [],
        "clarification_propositions": [], "evidence": ["selected dialogue case"]
    })
    proposal = agent.s.add_node("TeacherConstructionCandidate", {
        "status": "proposed", "name": "conversation after ordering",
        "pattern": (f"answer: {answer_slot} is the earlier first event after "
                    "the quoted connective after"),
    })
    agent.inner.add_edge_unchecked(negotiation, "has_evidence", second_evidence)
    agent.inner.add_edge_unchecked(second_evidence, "proposes_construction", proposal)
    agent.tick()

    lessons = list(agent.s.nodes("LessonCandidate"))
    assert len(lessons) == 1
    lesson = lessons[0]
    assert agent.s.node(lesson)["attrs"]["alignment_status"] == "aligned"
    assert evaluate_conversation_construction(agent) == 1
    for _ in range(5):
        agent.tick()

    if expected_outcome == "adopted":
        assert agent.s.node(lesson)["attrs"]["status"] == "adopted"
        assert agent.s.node(proposal)["attrs"]["status"] == "adopted"
        replay_nodes = list(agent.inner.neighbours(lesson, "validated_by"))
        assert len(replay_nodes) == 1
        assert agent.s.node(replay_nodes[0])["attrs"]["outcome"] == "passed"
        held = list(agent.inner.neighbours(
            agent.agent, "holds_learned_instruction_construction"))
        assert len(held) == 1
        assert agent.s.node(held[0])["attrs"]["name"] == "conversation after ordering"
    else:
        assert agent.s.node(lesson)["attrs"]["status"] == "rejected"
        requests = list(agent.s.nodes("TeacherRequest"))
        assert len(requests) == 3
        followup = next(node for node in requests
                        if node not in {request, negotiation})
        attrs = agent.s.node(followup)["attrs"]
        assert attrs["clarification_round"] == 2
        assert "counterexamples" in attrs["instruction_context"]
        assert followup in set(agent.inner.neighbours(negotiation, "clarified_by"))


def test_qwen_multiplier_candidate_gets_independent_program_witness(
        tmp_path, monkeypatch):
    registry = tmp_path / "evaluators"
    registry.mkdir()
    (registry / "scalar_multiplication.v1.json").write_text(
        json.dumps(_scalar_evaluator()), encoding="utf-8")
    monkeypatch.setenv("OCELOT_QWEN_EVALUATOR_DIR", str(registry))
    monkeypatch.setenv("OCELOT_QWEN_LEARNED_SEEDS_DIR", str(tmp_path / "learned"))

    agent = WorldAdapter(seeds=())
    report = load_all_seeds(agent)
    assert not report["failed"]
    source = "def double_value(y):\n    return y * 2\n"
    request = agent.s.add_node("TeacherRequest", {
        "status": "completed", "question_kind": "generalize_code_write_capability",
        "evaluator_id": "scalar_multiplication.v1",
        "program_task_content": "Write a Python function double_value(y) that returns twice y.",
    })
    evidence = agent.s.add_node("TeacherEvidence", {
        "status": "received", "verification_policy": "independent_witness",
        "teacher_source": "arcangel:qwen4-35b-a3b",
    })
    proposal = agent.s.add_node("TeacherConstructionCandidate", {
        "status": "proposed", "name": "code-write construction", "pattern": source,
    })
    program = agent.s.add_node("TeacherProgramCandidate", {
        "status": "proposed", "language": "python", "source": source,
        "source_sha256": hashlib.sha256(source.encode("utf-8")).hexdigest(),
        "source_bytes": len(source.encode("utf-8")),
        "teacher_source": "arcangel:qwen4-35b-a3b",
    })
    lesson = agent.s.add_node("LessonCandidate", {
        "status": "staged", "alignment_status": "aligned",
    })
    for left, edge, right in (
            (request, "has_evidence", evidence),
            (evidence, "proposes_construction", proposal),
            (evidence, "proposes_program", program),
            (proposal, "realizes_as_program", program),
            (lesson, "grounded_in_evidence", evidence),
            (lesson, "tests_construction_proposal", proposal)):
        agent.inner.add_edge_unchecked(left, edge, right)

    assert replay.evaluate_pending(agent) == 1
    witnesses = list(agent.inner.neighbours(lesson, "has_program_witness"))
    assert len(witnesses) == 1
    attrs = agent.s.node(witnesses[0])["attrs"]
    assert attrs["outcome"] == "passed", attrs
    assert attrs["passed_cases"] == attrs["total_cases"] == 4
    assert attrs["validation_kind"] == (
        "bounded_execution_and_native_code_write_roundtrip")
    assert agent.s.node(program)["attrs"]["status"] == "proposed"
