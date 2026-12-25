#!/usr/bin/env python3
"""Request one bounded contrastive language lesson from local Qwen."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "runners/dsl/python"), str(ROOT)]
from domains.qwen_teacher import CALL_JOURNAL_ENV, MODEL, QwenTeacher  # noqa: E402

FAILURE = (
    "Actually, my partner Jordan thinks we shouldn't bother with the stairs at all "
    "since they're too steep for anyone with mobility issues — says we should just "
    "wait until Marcus confirms the lift is actually working before heading out."
)
FAILURE_REPLY = "ERROR: no communicative response could be generated."
SOURCE_FAILURE_MESSAGE_ID = 42982

SYSTEM = """You are Qwen teaching a persistent conversational learner from one actual failure.
Reason independently. You may disagree with the proposed interpretation where the
evidence is ambiguous. Do not claim hidden thoughts or world facts. Return only one
JSON object; do not call tools or discuss code. Give at least two distinct, minimal
contrastive examples if the utterance supports a reusable linguistic operation.
Use different people and propositions in the examples. Include one explicit new
reporter contrast and one non-report control. Keep the teaching data under 1,100
tokens. Do not merely paraphrase the observed sentence."""


def prompt() -> str:
    return f"""Jabberwock received this ordinary turn and returned the failure below.

Observed turn: {FAILURE}
Jabberwock: {FAILURE_REPLY}

In this context, the speaker appears to attribute one claim to Jordan's belief and
then continue with a subject-omitted reporting verb ('says'). It is important to
represent the continuation as a distinct report attributed to Jordan only when
the grammar and discourse support that; the report's content is not thereby true.
The phrase about waiting for Marcus to confirm the lift does not establish that
Marcus has confirmed anything or that the lift works. The correction marker
'Actually' may have no resolvable earlier target; say so rather than inventing one.

Teach the smallest reusable operation that explains the failure. Respond as JSON:
{{"analysis":{{"supported_reading":"...","ambiguity_or_disagreement":"...","non_entailments":["..."]}},
"examples":[
 {{"construction":"SUBJECT_INHERITED_REPORT","context_before":"Asha thinks the footpath is closed.","assertion":"the ranger changed the route","wrapped":"says the ranger changed the route","source":"Asha","commitment":"reported_speech","source_binding":"inherit_previous_clause_subject","explanation":"..."}},
 {{"construction":"SUBJECT_INHERITED_REPORT","context_before":"Ravi doubts the north gate is open.","assertion":"the west gate opens at dawn","wrapped":"says the west gate opens at dawn","source":"Ravi","commitment":"reported_speech","source_binding":"inherit_previous_clause_subject","explanation":"..."}}
],
"explicit_source_contrast":{{"context_before":"Asha thinks the footpath is closed.","wrapped":"Omar says the ranger changed the route","source":"Omar","reason":"..."}},
"non_report_control":{{"context_before":"Asha thinks the footpath is closed.","wrapped":"and hopes the ranger changed the route","source":null,"reason":"..."}},
"limits":["..."],"independent_practice":"..."}}

These examples are requests for reusable distinctions, not answer keys. If the
context does not license the same-subject interpretation, explain why and leave
examples empty rather than forcing a rule. Do not see or infer any evaluation cases."""


def sha(value: bytes) -> str:
    return hashlib.sha256(value).hexdigest()


def run(output: Path, journal: Path) -> dict:
    if output.exists() or journal.exists():
        raise FileExistsError(output if output.exists() else journal)
    output.parent.mkdir(parents=True, exist_ok=True)
    journal.parent.mkdir(parents=True, exist_ok=True)
    teacher = QwenTeacher()
    teacher.call_journal_path = str(journal)
    teacher.verify_model()
    prompt_text = prompt()
    payload = {
        "model": MODEL,
        "messages": [
            {"role": "system", "content": SYSTEM},
            {"role": "user", "content": prompt_text},
        ],
        "temperature": 0.15,
        "max_tokens": 1400,
        "reasoning_effort": "off",
        "stream": False,
    }
    before = time.monotonic()
    response = teacher._complete(payload)
    elapsed = round(time.monotonic() - before, 3)
    choice = (response.get("choices") or [{}])[0]
    message = choice.get("message") or {}
    content = str(message.get("content") or "")
    record = {
        "schema": "qwen_persistent_reported_scope_teacher.v1",
        "status": "completed" if content else "empty_response",
        "model": MODEL,
        "source_failure": {"message_id": SOURCE_FAILURE_MESSAGE_ID,
                           "utterance": FAILURE, "reply": FAILURE_REPLY},
        "prompt_sha256": sha(prompt_text.encode("utf-8")),
        "system_sha256": sha(SYSTEM.encode("utf-8")),
        "prompt_tokens": ((response.get("usage") or {}).get("prompt_tokens")),
        "completion_tokens": ((response.get("usage") or {}).get("completion_tokens")),
        "finish_reason": choice.get("finish_reason"),
        "elapsed_seconds": elapsed,
        "call_journal": str(journal),
        "response": content,
    }
    output.write_text(json.dumps(record, ensure_ascii=False, indent=2) + "\n")
    return record


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--journal", type=Path, required=True)
    parser.add_argument("--read-timeout", type=int, default=300)
    args = parser.parse_args()
    os.environ["OCELOT_QWEN_READ_TIMEOUT"] = str(args.read_timeout)
    print(json.dumps(run(args.output, args.journal), ensure_ascii=False))
