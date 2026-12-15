"""Graph-owned clarification lineage is sent as real Qwen dialogue turns."""
from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
for path in (ROOT, ROOT / "runners" / "dsl" / "python"):
    if str(path) not in sys.path:
        sys.path.insert(0, str(path))

from domains.openai_teacher import TeacherQuestion, TeacherTransportError  # noqa: E402
from domains.qwen_teacher import MODEL, QwenTeacher  # noqa: E402


def _evidence_json():
    return json.dumps({
        "verdict": "ambiguous", "semantic_differences": [],
        "candidate_concepts": [], "candidate_relations": [],
        "candidate_frames": [], "candidate_constructions": [],
        "missing_assumptions": [], "clarification_propositions": [], "evidence": [],
    })


def test_qwen_receives_jabberwock_and_qwen_as_alternating_messages():
    teacher = QwenTeacher.__new__(QwenTeacher)
    captured = []

    def complete(payload):
        captured.append(payload)
        return {"model": MODEL, "choices": [{
            "finish_reason": "stop", "message": {"content": _evidence_json()},
        }]}

    teacher._complete = complete
    question = TeacherQuestion(
        instruction="Jabberwock asks Qwen to resolve the remaining uncertainty.",
        candidate_interpretation={"question_kind": "generalize_reply_fix_capability"},
        context_projection={"origin": "standing_concern"},
    )
    history = [
        {"role": "user", "content": "Jabberwock's original learning request."},
        {"role": "assistant", "content": '{"verdict":"ambiguous"}'},
    ]

    teacher.ask(question, dialogue_history=history)

    messages = captured[0]["messages"]
    assert [message["role"] for message in messages] == [
        "system", "user", "assistant", "user"]
    assert messages[1]["content"] == history[0]["content"]
    assert messages[2]["content"] == history[1]["content"]
    assert "remaining uncertainty" in messages[3]["content"]


def test_tool_enabled_teacher_keeps_the_same_dialogue_history():
    teacher = QwenTeacher.__new__(QwenTeacher)
    teacher.last_tool_receipts = []
    captured = []
    responses = [
        {"model": MODEL, "choices": [{"finish_reason": "stop",
                                      "message": {"content": "no tools needed"}}]},
        {"model": MODEL, "choices": [{"finish_reason": "stop",
                                      "message": {"content": _evidence_json()}}]},
    ]

    def complete(payload):
        captured.append(payload)
        return responses.pop(0)

    teacher._complete = complete
    history = [
        {"role": "user", "content": "Jabberwock's opening request."},
        {"role": "assistant", "content": '{"verdict":"ambiguous"}'},
    ]
    teacher.ask_with_tools(
        TeacherQuestion("Jabberwock's clarification", {}, {}),
        lambda _name, _arguments: ("", None), dialogue_history=history)

    assert len(captured) == 2
    for payload in captured:
        messages = payload["messages"]
        assert messages[1:3] == history
        assert messages[-1]["role"] == "user"
        assert "Jabberwock's clarification" in messages[-1]["content"]


@pytest.mark.parametrize("history", [
    [{"role": "assistant", "content": "no initiating request"}],
    [{"role": "user", "content": "unanswered request"}],
    [{"role": "user", "content": "x" * 8_001},
     {"role": "assistant", "content": "answer"}],
])
def test_qwen_rejects_incomplete_or_oversized_dialogue_history(history):
    teacher = QwenTeacher.__new__(QwenTeacher)
    question = TeacherQuestion("follow-up", {}, {})
    with pytest.raises(TeacherTransportError):
        teacher.ask(question, dialogue_history=history)
