#!/usr/bin/env python3
"""Log Jabberwock's pre-teaching predictions on the observed orchard turns.

Runs on an isolated copy of the supplied checkpoint with Qwen disabled and
records the learner's predictions as graph evidence awaiting teacher review.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "runners/dsl/python"), str(ROOT)]
from domains.dialogue_relation_learning import classify_relation_claim  # noqa: E402
from domains.persistent_conversation import begin_session  # noqa: E402
from domains.proposition_commitment_constructions import (  # noqa: E402
    record_construction_prediction,
)
from substrate.world_adapter import WorldAdapter  # noqa: E402

INPUT = ROOT / "evaluation/reports/qwen_persistent_reported_scope_trained_20261217.save"
TRANSCRIPT = ROOT / "evaluation/reports/qwen_persistent_cross_dialogue_20261217.json"
SESSION = "orchard-paraphrase-prediction"
SPEAKER = "PredictionProbe"

TURN1 = ("Tessa's pretty sure the north store is safe, but she says we should "
         "hold off until Hugo gets a chance to check the cooling unit first.")
TURN4 = ("Yeah, I'd feel better about Hugo checking it too — I'm not sure I'd "
         "trust the north store as-is right now.")
TURN6 = ('You\'re right, I said earlier "I\'d feel better about Hugo checking '
         'it too" — actually I meant Maren should check it, not Hugo. Sorry '
         'for the mix-up. If the cooling unit already failed, moving the '
         'harvest to the east store sounds like the right call either way.')
POSSESSIVE_PROBE = "Tessa's pretty sure the north store is safe"
PRONOUN_PROBE = ("she says we should hold off until Hugo gets a chance to "
                 "check the cooling unit first")


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _message(agent, text):
    return next((m for m in reversed(list(agent.s.nodes("Message")))
                 if agent.s.node(m)["attrs"].get("from") == "interlocutor"
                 and agent.s.node(m)["attrs"].get("text") == text), None)


def _props(agent, message):
    rows = []
    for node in agent.inner.neighbours(message,
                                       "contributes_persistent_proposition"):
        attrs = agent.s.node(node)["attrs"]
        rows.append({
            "id": int(node.value),
            "predicate": attrs.get("predicate"),
            "holder": attrs.get("holder"),
            "commitment": attrs.get("commitment"),
            "frame_kind": attrs.get("frame_kind"),
            "content_surface": attrs.get("content_surface"),
            "source_binding": attrs.get("source_binding"),
            "epistemic_status": attrs.get("epistemic_status"),
            "source_message_id": attrs.get("source_message_id"),
        })
    return rows


def _exchanges(agent, text, speaker):
    reply = agent.converse(text, speaker=speaker)
    message = _message(agent, text)
    attrs = agent.s.node(message)["attrs"] if message else {}
    return {
        "utterance": text,
        "reply": reply,
        "message_id": int(message.value) if message else None,
        "route": attrs.get("communication_route"),
        "stance": attrs.get("relation_claim_stance"),
        "alias": attrs.get("relation_claim_alias"),
        "persistent_proposition_capture": attrs.get(
            "persistent_proposition_capture"),
        "propositions": _props(agent, message) if message else [],
    }


def run(checkpoint_in: Path, checkpoint_out: Path, report_out: Path) -> dict:
    for path in (checkpoint_out, report_out):
        if path.exists():
            raise FileExistsError(path)
    started = time.monotonic()
    agent = WorldAdapter.load(checkpoint_in)
    agent.s.set_attr(agent.agent, "local_qwen_teacher_enabled", 0)
    rules_before = len(agent.inner.export_rules())
    begin_session(agent, SESSION)
    turn1 = _exchanges(agent, TURN1, SPEAKER)
    turn4 = _exchanges(agent, TURN4, SPEAKER)
    turn6 = _exchanges(agent, TURN6, SPEAKER)
    corrections = [dict(agent.s.node(node)["attrs"])
                   for node in agent.s.nodes("PropositionCommitmentCorrection")
                   if agent.s.node(node)["attrs"].get("session_id") == SESSION]
    left_claim = classify_relation_claim(POSSESSIVE_PROBE, agent=agent)
    right_claim = classify_relation_claim(PRONOUN_PROBE, agent=agent)
    quote_claim = classify_relation_claim(TURN6, agent=agent)

    possessive_prediction = record_construction_prediction(
        agent, utterance=POSSESSIVE_PROBE,
        commitment=str(left_claim.get("stance") or "unknown"),
        source="Jabberwock")
    agent.inner.set_attr(possessive_prediction, "prediction_scope",
                         "possessive_certainty")
    pronoun_prediction = record_construction_prediction(
        agent, utterance=PRONOUN_PROBE,
        commitment=str(right_claim.get("stance") or "unknown"),
        source="Jabberwock")
    agent.inner.set_attr(pronoun_prediction, "prediction_scope",
                         "pronoun_source_binding")
    agent.inner.set_attr(
        pronoun_prediction, "predicted_reported_source",
        str(right_claim.get("reported_source") or ""))
    quote_prediction = record_construction_prediction(
        agent, utterance=TURN6,
        commitment=str(quote_claim.get("stance") or "unknown"),
        source="Jabberwock")
    agent.inner.set_attr(quote_prediction, "prediction_scope",
                         "quoted_same_speaker_repair")
    agent.inner.set_attr(quote_prediction, "predicted_correction_alignment", "")

    agent.save(checkpoint_out)
    rules_after = len(agent.inner.export_rules())
    report = {
        "schema": "qwen_persistent_orchard_paraphrase_prediction.v1",
        "status": "completed",
        "qwen_connected": False,
        "qwen_calls": 0,
        "input_checkpoint": str(checkpoint_in),
        "input_checkpoint_sha256": sha(checkpoint_in),
        "output_checkpoint": str(checkpoint_out),
        "output_checkpoint_sha256": sha(checkpoint_out),
        "observed_transcript": str(TRANSCRIPT),
        "observed_transcript_sha256": sha(TRANSCRIPT),
        "session_id": SESSION,
        "prediction_message_ids": {
            "turn1": turn1["message_id"],
            "turn4": turn4["message_id"],
            "turn6": turn6["message_id"],
        },
        "observed_exchanges": {
            "turn1": turn1, "turn4": turn4, "turn6": turn6,
        },
        "observed_corrections": corrections,
        "predictions": {
            "possessive_certainty": {
                "node_id": int(possessive_prediction.value),
                "utterance": POSSESSIVE_PROBE,
                "predicted_commitment": left_claim.get("stance"),
                "marker": left_claim.get("marker"),
                "expected_correction": (
                    "holder=Tessa commitment=belief content=the north store is safe"),
            },
            "pronoun_source_binding": {
                "node_id": int(pronoun_prediction.value),
                "utterance": PRONOUN_PROBE,
                "predicted_commitment": right_claim.get("stance"),
                "predicted_reported_source": right_claim.get("reported_source"),
                "marker": right_claim.get("marker"),
                "expected_correction": (
                    "inherit previous clause subject Tessa as report source"),
            },
            "quoted_same_speaker_repair": {
                "node_id": int(quote_prediction.value),
                "utterance": TURN6,
                "predicted_commitment": quote_claim.get("stance"),
                "predicted_correction_alignment": "",
                "observed_applied_corrections": len(corrections),
                "expected_correction": (
                    "unique same-speaker quoted antecedent targeting the earlier "
                    "message containing the quoted words"),
            },
        },
        "frozen_observed_failure": {
            "turn1_reply": (
                "That is reported speech about 'pretty'. Who was the source, "
                "and can we get a direct or checked example?"),
            "turn6_applied_corrections": 0,
            "source_report": (
                "evaluation/reports/qwen_persistent_cross_dialogue_20261217-replay.json"),
        },
        "rules_before": rules_before,
        "rules_after": rules_after,
        "rule_count_preserved": rules_before == rules_after,
        "elapsed_seconds": round(time.monotonic() - started, 3),
    }
    report_out.parent.mkdir(parents=True, exist_ok=True)
    report_out.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n")
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--checkpoint-in", type=Path, default=INPUT)
    parser.add_argument("--checkpoint-out", type=Path, required=True)
    parser.add_argument("--report-out", type=Path, required=True)
    args = parser.parse_args()
    print(json.dumps(run(args.checkpoint_in, args.checkpoint_out,
                         args.report_out), ensure_ascii=False))
