"""Offline contract tests for the bounded adaptive productive-grammar dialogue."""
from __future__ import annotations

import pytest

pytest.importorskip("substrate_rs")

from scripts.qwen_productive_grammar_dialogue import (
    _partner_turn, _reply_kind,
)


class _Teacher:
    def __init__(self, content):
        self.content = content
        self.payload = None

    def _complete(self, payload):
        self.payload = payload
        return {
            "model": "qwen4-35b-a3b",
            "choices": [{"finish_reason": "stop",
                         "message": {"content": self.content}}],
            "usage": {"prompt_tokens": 20, "completion_tokens": 12},
        }


def test_partner_turn_uses_actual_prior_jabberwock_reply():
    teacher = _Teacher("Imani: Which person did you mean by she?")
    history = [
        {"role": "assistant", "content": "Neri: She moved the sculpture."},
        {"role": "user", "content": "I am not sure which person 'she' refers to."},
    ]
    speaker, utterance, call, messages = _partner_turn(teacher, history, 2)
    assert speaker == "Imani"
    assert utterance == "Which person did you mean by she?"
    assert history[1] in messages
    assert call["usage"] == {"prompt_tokens": 20, "completion_tokens": 12}
    assert teacher.payload["max_tokens"] == 256


def test_partner_turn_assigns_speaker_from_the_turn_schedule():
    teacher = _Teacher("She moved the sculpture.")
    speaker, utterance, _, _ = _partner_turn(teacher, [], 2)
    assert speaker == "Imani"
    assert utterance == "She moved the sculpture."
    assert teacher.payload["reasoning_effort"] == "off"


@pytest.mark.parametrize("reply,expected", [
    ("ERROR: no communicative response could be generated.", "error"),
    ("I don't know 'glerp' — what does it mean?",
     "generic_vocabulary_clarification"),
    ("Which person do you mean?", "potentially_specific_clarification_or_question"),
    ("The claim was attributed to Neri, not treated as established.",
     "substantive_or_other"),
])
def test_reply_outcome_categories(reply, expected):
    assert _reply_kind(reply) == expected
