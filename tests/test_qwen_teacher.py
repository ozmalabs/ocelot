"""Arcangel compatibility and local dispatch regression coverage."""
import json

import pytest

from domains import teacher_dispatch
from domains.openai_teacher import (
    TEACHER_EVIDENCE_SCHEMA, TeacherQuestion, TeacherTransportError,
)
from domains.qwen_teacher import MODEL, QwenTeacher


@pytest.mark.parametrize("finish_reason", ["stop", "length"])
def test_arcangel_parses_only_complete_evidence(monkeypatch, finish_reason):
    monkeypatch.delenv("OZMA_NO_LLM", raising=False)
    evidence = dict.fromkeys(TEACHER_EVIDENCE_SCHEMA["required"], [])
    evidence["verdict"] = "unknown"

    def reply(path, payload):
        assert path == "/chat/completions"
        assert payload["model"] == MODEL
        return {
            "model": MODEL,
            "choices": [{"finish_reason": finish_reason, "message": {
                "content": "```json\n" + json.dumps(evidence) + "\n```",
                "reasoning_content": "Discard this.",
            }}],
        }

    teacher = QwenTeacher()
    monkeypatch.setattr(teacher, "_request", reply)
    question = TeacherQuestion("Compare these tiles.", {}, {})
    if finish_reason == "length":
        with pytest.raises(TeacherTransportError):
            teacher.ask(question)
    else:
        assert teacher.ask(question).verdict == "unknown"


def test_local_dispatch_overrides_hosted_transport_and_obeys_kill_switch(monkeypatch):
    monkeypatch.setenv("OCELOT_TEACHER", "arcangel")
    monkeypatch.delenv("OZMA_NO_LLM", raising=False)

    class Adapter:
        _teacher_transport = object()

    assert isinstance(teacher_dispatch._remote_teacher(Adapter()), QwenTeacher)
    monkeypatch.setenv("OZMA_NO_LLM", "1")
    assert teacher_dispatch._remote_teacher(Adapter()) is None


def test_curriculum_rejects_unregistered_exercise(monkeypatch):
    from domains.openai_teacher import TeacherSchemaError

    monkeypatch.delenv("OZMA_NO_LLM", raising=False)
    teacher = QwenTeacher()
    monkeypatch.setattr(teacher, "_lesson", lambda *_: {"exercise": "../unregistered"})
    with pytest.raises(TeacherSchemaError, match="unknown exercise"):
        teacher.choose_exercise([], {"raise": "Increase the sensor reading"})


def test_batch_call_budget_counts_dispatched_calls_before_transport(monkeypatch, tmp_path):
    import json

    from domains.openai_teacher import TeacherTransportError
    from domains.qwen_teacher import CALL_JOURNAL_ENV, MAX_CALLS_PER_SLOT

    monkeypatch.delenv("OZMA_NO_LLM", raising=False)
    path = tmp_path / "model-calls.jsonl"
    monkeypatch.setenv(CALL_JOURNAL_ENV, str(path))
    dispatched = []

    def transport(_path, _payload):
        event = json.loads(path.read_text().splitlines()[-1])
        assert event["status"] == "dispatched"
        dispatched.append(event["call"])
        raise TeacherTransportError("unavailable")

    teacher = QwenTeacher()
    monkeypatch.setattr(teacher, "_request", transport)
    for _ in range(MAX_CALLS_PER_SLOT):
        with pytest.raises(TeacherTransportError, match="unavailable"):
            teacher._complete({"max_tokens": 1024, "private": "do not log"})
    with pytest.raises(TeacherTransportError, match="budget exhausted"):
        teacher._complete({"max_tokens": 1024})
    assert "do not log" not in path.read_text()
    events = [json.loads(line) for line in path.read_text().splitlines()]
    assert dispatched == list(range(1, MAX_CALLS_PER_SLOT + 1))
    assert [(row["status"], row["call"]) for row in events[:-1]] == [
        (status, call)
        for call in dispatched
        for status in ("dispatched", "transport_error")
    ]
    assert events[-1] == {"status": "budget_exhausted",
                          "used": MAX_CALLS_PER_SLOT, "limit": MAX_CALLS_PER_SLOT}
