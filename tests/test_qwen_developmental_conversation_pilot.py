"""Focused gates for the bounded Qwen dialogue wiring diagnostic."""
from __future__ import annotations

import json
from pathlib import Path

import pytest

from scripts.qwen_developmental_conversation_pilot import (
    MANIFEST, _qwen_partner_turn, classify_path,
)


def test_curriculum_is_versioned_bounded_and_has_linked_situations():
    manifest = json.loads(MANIFEST.read_text(encoding="utf-8"))
    situations = manifest["situations"]
    assert manifest["schema"] == "qwen_developmental_conversation_curriculum.v1"
    assert manifest["limits"]["diagnostic_exchanges"] == 1
    assert manifest["limits"]["maximum_qwen_generations"] == 30
    assert [item["id"] for item in situations] == [
        "trip_tent_capacity", "attendance_privacy_correction",
        "workshop_room_constraints",
    ]
    assert situations[1]["prerequisites"] == ["trip_tent_capacity"]
    assert situations[2]["prerequisites"] == [
        "trip_tent_capacity", "attendance_privacy_correction",
    ]
    assert all("expected" not in item and "answer" not in item for item in situations)


def test_path_classifier_does_not_credit_transcript_as_learning():
    assert classify_path({
        "messages": 1,
        "legacy_message_episodes": 1,
        "episodic_events": 0,
        "memory_retrieval_requests": 0,
    }) == "blocked_after_legacy_episode_storage"
    assert classify_path({
        "episodic_events": 1,
        "memory_retrieval_requests": 1,
    }) == "typed_experience_and_retrieval_present"


def test_qwen_partner_prompt_carries_actual_dialogue_and_bounds_complete_turn(tmp_path):
    class Teacher:
        call_journal_path = None

        def _complete(self, payload):
            self.payload = payload
            return {"choices": [{
                "finish_reason": "stop",
                "message": {"content": "Let us check the four-person tent."},
            }], "usage": {"prompt_tokens": 12, "completion_tokens": 8}}

    teacher = Teacher()
    situation = {"starting_facts": ["Four people are planning a day trip."]}
    history = [
        {"role": "assistant", "content": "Should we bring the larger tent?"},
        {"role": "user", "content": "I think it sleeps four."},
    ]
    utterance, evidence = _qwen_partner_turn(
        teacher, tmp_path / "calls.jsonl", situation, history)

    assert utterance == "Let us check the four-person tent."
    assert teacher.payload["max_tokens"] == 256
    assert teacher.payload["messages"][-2:] == history
    assert evidence["generation_count"] == 1


def test_qwen_partner_truncation_is_rejected(tmp_path):
    class Teacher:
        call_journal_path = None

        def _complete(self, payload):
            return {"choices": [{
                "finish_reason": "length",
                "message": {"content": "This sentence stops"},
            }]}

    with pytest.raises(RuntimeError, match="partner utterance was incomplete"):
        _qwen_partner_turn(
            Teacher(), tmp_path / "calls.jsonl",
            {"starting_facts": ["A group is planning a trip."]})
