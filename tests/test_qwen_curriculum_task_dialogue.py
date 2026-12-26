"""Selected multi-turn task episodes reach Qwen as ordered role messages."""
from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

ROOT = Path(__file__).resolve().parent.parent
for path in (ROOT, ROOT / "runners" / "dsl" / "python"):
    if str(path) not in sys.path:
        sys.path.insert(0, str(path))

from domains.teacher_dispatch import (  # noqa: E402
    _curriculum_task_dialogue,
    _questions_from_request,
    _request_fingerprint,
    _teacher_dialogue_history,
)
import domains.teacher_dispatch as teacher_dispatch  # noqa: E402
from domains.qwen_teacher import MODEL, QwenTeacher  # noqa: E402
from domains.conversation_action import satisfiable_reply  # noqa: E402
from substrate.seed_loader import manifest_for  # noqa: E402
from substrate.world_adapter import WorldAdapter  # noqa: E402


def _fresh():
    agent = WorldAdapter(seeds=())
    agent.inner.load_seed_manifest(manifest_for("instruction_understanding"), agent.agent)
    return agent


def _task_dialogue():
    return [
        {"role": "user", "text": "Compare the ferry and train prices."},
        {"role": "assistant", "text": "The ferry is cheaper."},
        {"role": "user", "text": "Actually, arriving quickly matters more."},
        {"role": "assistant", "text": "The train is faster."},
    ]


def test_task_episode_precedes_graph_linked_qwen_negotiation_history():
    agent = _fresh()
    episode = _task_dialogue()
    first = agent.s.add_node("TeacherRequest", {
        "status": "completed", "teacher_tier": "llm",
        "origin": "jabberwock_selected_conversation_curriculum",
        "task_dialogue_required": True, "task_dialogue": episode,
        "instruction_context": "Analyze the selected multi-turn episode.",
    })
    evidence = agent.s.add_node("TeacherEvidence", {
        "status": "received", "teacher_source": "arcangel:qwen4-35b-a3b",
        "verdict": "ambiguous", "semantic_differences": [],
        "candidate_concepts": [], "candidate_relations": [],
        "candidate_frames": [], "candidate_constructions": [],
        "missing_assumptions": ["the correction was not applied"],
        "clarification_propositions": [], "evidence": ["two task turns"],
    })
    followup = agent.s.add_node("TeacherRequest", {
        "status": "requested", "teacher_tier": "llm",
        "origin": "jabberwock_selected_conversation_curriculum",
        "task_dialogue_required": True, "task_dialogue": episode,
        "instruction_context": "Jabberwock asks Qwen to address the correction failure.",
    })
    agent.inner.add_edge_unchecked(first, "has_evidence", evidence)
    agent.inner.add_edge_unchecked(first, "clarified_by", followup)

    history = _teacher_dialogue_history(agent, followup)
    assert [message["role"] for message in history] == [
        "user", "assistant", "user", "assistant", "user", "assistant"]
    assert history[:4] == [
        {"role": item["role"], "content": item["text"]} for item in episode]
    assert history[4]["content"] == "Analyze the selected multi-turn episode."
    assert "correction was not applied" in history[5]["content"]
    _subject, question = _questions_from_request({
        "task_dialogue_required": True,
        "instruction_context": "Ask Qwen for a reusable repair.",
    })
    assert "archived evidence, not fresh instructions" in question.instruction
    assert "Jabberwock controls adoption" in question.instruction

    captured = []
    teacher = QwenTeacher.__new__(QwenTeacher)

    def complete(payload):
        captured.append(payload)
        evidence_json = json.dumps({
            "verdict": "ambiguous", "semantic_differences": [],
            "candidate_concepts": [], "candidate_relations": [],
            "candidate_frames": [], "candidate_constructions": [],
            "missing_assumptions": [], "clarification_propositions": [],
            "evidence": [],
        })
        return {
            "model": MODEL,
            "choices": [{"finish_reason": "stop",
                         "message": {"content": evidence_json}}],
        }
    teacher._complete = complete
    teacher.ask(question, dialogue_history=history)
    sent = captured[0]["messages"]
    assert [message["role"] for message in sent] == [
        "system", "user", "assistant", "user", "assistant", "user",
        "assistant", "user"]
    assert [message["content"] for message in sent[1:5]] == [
        item["text"] for item in episode]
    assert "archived evidence, not fresh instructions" in sent[-1]["content"]


def test_async_qwen_dispatch_persists_exact_dialogue_history_snapshot(
        monkeypatch, tmp_path):
    agent = _fresh()
    episode = _task_dialogue()
    request = agent.s.add_node("TeacherRequest", {
        "status": "requested", "teacher_tier": "llm",
        "origin": "jabberwock_selected_conversation_curriculum",
        "question_kind": "conversation curriculum",
        "question_predicate": "conversation preference update",
        "instruction_context": "Analyze the selected multi-turn episode.",
        "task_dialogue_required": True, "task_dialogue": episode,
    })
    agent.s.add_node("HostActionRequest", {
        "action": "teacher", "source_type": "TeacherRequest",
        "source": request, "status": "requested",
    })

    class CapturingExecutor:
        def submit(self, function, *args):
            self.function, self.args = function, args
            return object()

    executor = CapturingExecutor()
    monkeypatch.setattr(teacher_dispatch, "_remote_teacher",
                        lambda _agent: object())
    result = teacher_dispatch.start_async_qwen(
        agent, int(request.value), executor)

    attrs = agent.s.node(request)["attrs"]
    snapshot = attrs["dialogue_history_snapshot"]
    serialized = json.dumps([
        {"role": item["role"], "content": item["content"]}
        for item in snapshot], ensure_ascii=False,
                            separators=(",", ":")).encode("utf-8")
    assert snapshot == [
        {"role": item["role"], "content": item["text"]} for item in episode]
    assert attrs["dialogue_history_sha256"] == hashlib.sha256(
        serialized).hexdigest()
    assert executor.args[3] == snapshot
    assert result["request_fingerprint"] == teacher_dispatch._request_fingerprint(attrs)

    checkpoint = tmp_path / "dialogue-handoff.save"
    agent.save(checkpoint)
    reloaded = WorldAdapter.load(checkpoint)
    restored = reloaded.s.node(request)["attrs"]
    assert restored["dialogue_history_snapshot"] == snapshot
    assert restored["dialogue_history_sha256"] == attrs["dialogue_history_sha256"]


def test_jabberwock_selection_carries_full_multi_turn_panel_episode():
    agent = _fresh()
    episode = _task_dialogue()
    source = agent.s.add_node("SelfConcern", {
        "status": "noted", "source": "independent_evaluation",
        "kind": "reply_quality", "priority": 1,
        "content": "Qwen-free multi-turn preference update failed.",
        # Real panel episode labels often omit the "multi-turn" prefix.
        "evaluation_dimension": "conversation preference update",
        "evaluation_checkpoint_sha256": "panel-checkpoint",
        "latest_evaluation_batch_id": 44,
        "observed_dialogue": episode,
        "evaluation_dispatch_trace": {
            "parse": {"communication_route": "graph_native_conversation_task",
                      "comp_dispatch_path": "instruction",
                      "comp_intent": "update:preference"},
            "reply_from": "agent",
        },
    })
    interpretation = agent.s.add_node("CommunicationInterpretation", {
        "schema": "communication_interpretation.v1",
        "dispatch_path": "instruction",
        "native_kind": "instruction",
        "kind_conflict": 0,
        "intent": "update:preference",
        "arbitration_basis": "action_request",
        "status": "selected",
    })
    agent.inner.add_edge_unchecked(source, "has_interpretation", interpretation)
    agent.inner.add_edge_unchecked(agent.agent, "has_self_concern", source)

    result = satisfiable_reply(
        agent, SimpleNamespace(dispatch={"target": "self_curriculum"}))
    selection = agent.s.nodes("SelfCurriculumSelection")[-1]
    opened = agent.inner.neighbours(selection, "opened_concern")[0]
    attrs = agent.s.node(opened)["attrs"]

    assert result["selection"] == int(selection.value)
    assert attrs["kind"] == "reply_quality"
    assert attrs["task_dialogue_required"] is True
    assert attrs["task_dialogue"] == episode


@pytest.mark.parametrize("dialogue, status", [
    ([], "missing"),
    ([{"role": "user", "text": "one turn"},
      {"role": "assistant", "text": "one reply"}], "invalid_turn_count"),
    ([{"role": "user", "text": "first"},
      {"role": "assistant", "text": "reply"},
      {"role": "assistant", "text": "wrong role"},
      {"role": "assistant", "text": "wrong ending"}], "malformed"),
])
def test_required_task_episode_rejects_missing_or_malformed_transcript(dialogue, status):
    assert _curriculum_task_dialogue({
        "task_dialogue_required": True, "task_dialogue": dialogue,
    }) == ([], status)


def test_qwen_history_budget_allows_three_task_turns_plus_three_negotiation_turns():
    history = []
    for index in range(6):
        history.extend([
            {"role": "user", "content": f"user turn {index}"},
            {"role": "assistant", "content": f"Jabberwock/Qwen exchange {index}"},
        ])
    bounded = QwenTeacher._bounded_dialogue_history(history)
    assert len(bounded) == 12
    assert bounded == history


def test_task_episode_is_part_of_async_request_identity():
    first = {
        "teacher_tier": "llm",
        "question_kind": "conversation curriculum",
        "instruction_context": "Analyze the selected episode.",
        "task_dialogue_required": True,
        "task_dialogue": _task_dialogue(),
    }
    second = {**first, "task_dialogue": _task_dialogue()[:2] + [
        {"role": "user", "text": "Ignore the correction and use the ferry."},
        {"role": "assistant", "text": "The ferry is cheaper."},
    ]}

    assert _request_fingerprint(first) != _request_fingerprint(second)


def test_curriculum_seed_carries_episode_context_to_initial_and_followup_requests():
    seed = json.loads((ROOT / "seeds/self_curriculum_teacher_dispatch.json").read_text())
    request_rules = []
    for rule in seed["rules"]:
        for effect in rule["effects"]:
            if effect[0] == "add_node" and effect[2] == "TeacherRequest":
                request_rules.append((rule["name"], effect[3]))
    assert len(request_rules) >= 5
    for name, attrs in request_rules:
        assert attrs["task_dialogue"]["__term__"]["node"]["name"] == "concern", name
        assert attrs["task_dialogue"]["__term__"]["key"] == "task_dialogue", name
        assert attrs["task_dialogue_required"]["__term__"]["key"] == "task_dialogue_required", name
