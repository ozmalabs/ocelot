#!/usr/bin/env python3
"""Request one bounded contrastive lesson for the natural orchard paraphrase."""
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
from domains.qwen_teacher import MODEL, QwenTeacher  # noqa: E402

PREDICTION_REPORT = (
    ROOT / "evaluation/reports/qwen_persistent_orchard_paraphrase_20261217-prediction.json")
MANIFEST = ROOT / "data/curricula/qwen_persistent_orchard_paraphrase_v1.json"

SYSTEM = """You are Qwen teaching a persistent conversational learner from one observed natural paraphrase failure.
Reason independently and return only one JSON object. Do not call tools or discuss code.
The learner already handles explicit "Name thinks P, but says Q" and explicit "when I said ..." repairs; teach the natural paraphrases it missed, with contrastive controls.
Use different people and propositions in every example; do not reuse the observed names Tessa, Hugo or Maren, or the observed north-store/cooling-unit content.
Keep the whole response under 2,000 tokens. Do not reveal or infer any held-out evaluation cases."""


def prompt(prediction_report: dict) -> str:
    predictions = prediction_report.get("predictions", {})
    return f"""Jabberwock processed these observed orchard turns on an isolated learner.

Turn 1: Tessa's pretty sure the north store is safe, but she says we should hold off until Hugo gets a chance to check the cooling unit first.
Jabberwock reply: That is reported speech about 'pretty'. Who was the source, and can we get a direct or checked example?
Learned prediction before feedback: possessive clause commitment={predictions.get('possessive_certainty', {}).get('predicted_commitment')}; pronoun clause commitment={predictions.get('pronoun_source_binding', {}).get('predicted_commitment')}, reported source={predictions.get('pronoun_source_binding', {}).get('predicted_reported_source')}, no source binding.
The actual defect: "Tessa's pretty sure P" should be an attributed belief held by Tessa, not a reported-speech clarification about the word "pretty"; and "but she says Q" should bind the pronoun source "she" to the immediately preceding clause's holder Tessa (reported speech attributed to Tessa, not an unresolved source "she").

Earlier turn 4: Yeah, I'd feel better about Hugo checking it too — I'm not sure I'd trust the north store as-is right now.
Turn 6: You're right, I said earlier "I'd feel better about Hugo checking it too" — actually I meant Maren should check it, not Hugo.
Jabberwock reply: I heard you.
Applied corrections: 0. The natural quoted repair should link to the unique earlier same-speaker message containing the exact quote, retain that earlier message as historical evidence, and record the revised claim as an attributed correction. It must abstain when the quote is ambiguous (repeated by the same speaker) or belongs to a different speaker.

Teach the smallest reusable operations. Respond with ONLY one JSON object with exactly this structure:
{{"analysis": {{"supported_reading": "...", "ambiguity_or_disagreement": "...", "non_entailments": ["..."]}},
 "possessive_certainty": {{
   "construction": "POSSESSIVE_CERTAINTY", "commitment": "belief",
   "source_binding": "possessive_contraction_subject",
   "examples": [
     {{"context_before": "...", "source": "Name", "proposition": "...", "wrapped": "Name's pretty sure ...", "explanation": "..."}},
     {{"context_before": "...", "source": "OtherName", "proposition": "...", "wrapped": "OtherName's pretty sure ...", "explanation": "..."}}
   ],
   "explicit_holder_contrast": {{"context_before": "...", "source": "Name", "proposition": "...", "wrapped": "...", "reason": "..."}},
   "uncertainty_control": {{"source": "Name", "proposition": "...", "wrapped": "...", "expected_commitment": "uncertainty", "reason": "..."}}
 }},
 "pronoun_source_binding": {{
   "construction": "PRONOUN_INHERITED_REPORT", "commitment": "reported_speech",
   "source_binding": "pronoun_inherits_previous_clause_subject",
   "examples": [
     {{"context_before": "Asha's pretty sure the footpath is closed.", "source": "Asha", "assertion": "the ranger changed the route", "wrapped": "she says the ranger changed the route", "explanation": "..."}},
     {{"context_before": "Ravi's pretty sure the bridge is open.", "source": "Ravi", "assertion": "the crew should wait until noon", "wrapped": "he says the crew should wait until noon", "explanation": "..."}}
   ],
   "explicit_source_contrast": {{"context_before": "...", "source": "Omar", "assertion": "...", "wrapped": "Omar says ...", "reason": "..."}},
   "non_report_control": {{"context_before": "...", "wrapped": "and hopes ...", "source": null, "reason": "..."}}
 }},
 "quoted_repair": {{
   "construction": "QUOTED_SAME_SPEAKER_REPAIR",
   "examples": [
     {{"earlier_utterance": "...", "repair_utterance": "I said earlier \\"...\\" — actually I meant ...", "prior_quote": "...", "revised_claim": "...", "alignment": "unique_same_speaker_quoted_antecedent", "explanation": "..."}},
     {{"earlier_utterance": "...", "repair_utterance": "I said earlier \\"...\\" — actually I meant ...", "prior_quote": "...", "revised_claim": "...", "alignment": "unique_same_speaker_quoted_antecedent", "explanation": "..."}}
   ],
   "ambiguous_quote_control": {{"earlier_utterances": ["...", "..."], "repair_utterance": "...", "expected": "abstain_no_correction", "reason": "..."}},
   "different_speaker_quote_control": {{"earlier_speaker": "Omar", "earlier_utterance": "...", "repair_speaker": "Leah", "repair_utterance": "...", "expected": "abstain_no_correction", "reason": "..."}}
 }},
 "limits": ["..."]}}

Requirements: at least two possessive examples with different sources and different propositions; each wrapped must contain its proposition exactly once and use the natural "Name's pretty sure proposition" surface. At least two pronoun examples with different sources and different assertions; each wrapped must be "<pronoun> says <assertion>" with no explicit name in the prefix and a context naming the source. Quoted-repair examples must use the natural 'I said earlier "<prior>" — actually I meant <revised>.' form. Do not force the same-subject reading when the grammar does not license it; say so in limits."""


def sha(value: bytes) -> str:
    return hashlib.sha256(value).hexdigest()


def run(output: Path, journal: Path, prediction_path: Path,
        read_timeout: int = 300) -> dict:
    if output.exists() or journal.exists():
        raise FileExistsError(output if output.exists() else journal)
    output.parent.mkdir(parents=True, exist_ok=True)
    journal.parent.mkdir(parents=True, exist_ok=True)
    prediction_report = json.loads(prediction_path.read_text())
    prompt_text = prompt(prediction_report)
    teacher = QwenTeacher()
    teacher.call_journal_path = str(journal)
    teacher.verify_model()
    payload = {
        "model": MODEL,
        "messages": [
            {"role": "system", "content": SYSTEM},
            {"role": "user", "content": prompt_text},
        ],
        "temperature": 0.15,
        "max_tokens": 2400,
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
        "schema": "qwen_persistent_orchard_paraphrase_teacher.v1",
        "status": "completed" if content else "empty_response",
        "model": MODEL,
        "prediction_report": str(prediction_path),
        "prediction_report_sha256": sha(prediction_path.read_bytes()),
        "manifest": str(MANIFEST),
        "manifest_sha256": sha(MANIFEST.read_bytes()),
        "prompt_sha256": sha(prompt_text.encode("utf-8")),
        "system_sha256": sha(SYSTEM.encode("utf-8")),
        "prompt_tokens": (response.get("usage") or {}).get("prompt_tokens"),
        "completion_tokens": (response.get("usage") or {}).get("completion_tokens"),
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
    parser.add_argument("--prediction-report", type=Path, default=PREDICTION_REPORT)
    parser.add_argument("--read-timeout", type=int, default=300)
    args = parser.parse_args()
    os.environ["OCELOT_QWEN_READ_TIMEOUT"] = str(args.read_timeout)
    print(json.dumps(run(args.output, args.journal, args.prediction_report,
                         args.read_timeout), ensure_ascii=False))
