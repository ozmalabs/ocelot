#!/usr/bin/env python3
"""Validate a Qwen lesson and consolidate it on an isolated learner copy."""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "runners/dsl/python"), str(ROOT)]
from domains.dialogue_relation_learning import classify_relation_claim  # noqa: E402
from domains.proposition_commitment_constructions import (  # noqa: E402
    apply_construction_correction,
    match_learned_commitment,
    record_construction_prediction,
)
from substrate.world_adapter import WorldAdapter  # noqa: E402
from scripts.qwen_persistent_reported_scope_eval import run as run_evaluation  # noqa: E402
from scripts.qwen_persistent_reported_scope_teacher import (  # noqa: E402
    FAILURE, SOURCE_FAILURE_MESSAGE_ID,
)


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _json_object(response: str) -> dict:
    start = response.find("{")
    if start < 0:
        raise ValueError("Qwen response contains no JSON object")
    value, _ = json.JSONDecoder().raw_decode(response, start)
    if not isinstance(value, dict):
        raise ValueError("Qwen response root must be an object")
    return value


def _tokens(text: str) -> list[str]:
    return [token.casefold() for token in re.findall(r"[\w'-]+", text or "")]


def validate_lesson(record: dict) -> tuple[dict, list[dict]]:
    response = str(record.get("response") or "")
    data = _json_object(response)
    examples = data.get("examples")
    if not isinstance(examples, list) or len(examples) < 2:
        raise ValueError("Qwen lesson needs two complete contrastive examples")
    normalized = []
    for row in examples:
        if not isinstance(row, dict):
            raise ValueError("Qwen example must be an object")
        construction = str(row.get("construction") or "").strip()
        source = str(row.get("source") or "").strip()
        assertion = str(row.get("assertion") or "").strip()
        wrapped = str(row.get("wrapped") or "").strip()
        context = str(row.get("context_before") or "").strip()
        binding = str(row.get("source_binding") or "")
        if (not construction or not source or not assertion or not wrapped or not context
                or row.get("commitment") != "reported_speech"
                or binding != "inherit_previous_clause_subject"):
            raise ValueError("Qwen example misses the requested operation contract")
        assertion_tokens, wrapped_tokens = _tokens(assertion), _tokens(wrapped)
        if (not assertion_tokens or wrapped_tokens.count(assertion_tokens[0]) < 1
                or _tokens(context).count(source.casefold()) == 0):
            raise ValueError("Qwen example has no source-anchored context/content")
        matches = [i for i in range(len(wrapped_tokens) - len(assertion_tokens) + 1)
                   if wrapped_tokens[i:i + len(assertion_tokens)] == assertion_tokens]
        if len(matches) != 1:
            raise ValueError("wrapped example must contain its assertion exactly once")
        prefix = wrapped_tokens[:matches[0]]
        if not prefix or source.casefold() in prefix:
            raise ValueError("example must demonstrate omitted-source continuation")
        normalized.append({
            "construction": construction,
            "proposition": assertion,
            "assertion": assertion,
            "wrapped": wrapped,
            "commitment": "reported_speech",
            "source": source,
            "source_binding": binding,
            "explanation": str(row.get("explanation") or ""),
            "semantic_effect": {
                "scope_operation": "reported_speech",
                "source_binding": binding,
            },
            "experience_message_ids": [SOURCE_FAILURE_MESSAGE_ID],
            "context_before": context,
        })
    if len({row["construction"] for row in normalized}) != 1:
        raise ValueError("Qwen examples disagree on the learned construction")
    if len({row["source"].casefold() for row in normalized}) < 2:
        raise ValueError("Qwen examples need distinct contextual sources")
    if len({" ".join(_tokens(row["proposition"])) for row in normalized}) < 2:
        raise ValueError("Qwen examples need distinct propositions")
    explicit = data.get("explicit_source_contrast")
    control = data.get("non_report_control")
    if not isinstance(explicit, dict) or not str(explicit.get("source") or "").strip():
        raise ValueError("Qwen lesson lacks the explicit different-source contrast")
    if not isinstance(control, dict) or control.get("source") is not None:
        raise ValueError("Qwen lesson lacks a non-report negative control")
    return data, normalized


def run(teacher_path: Path, checkpoint_in: Path, checkpoint_out: Path,
        report_out: Path, evaluation_out: Path,
        manifest_path: Path = ROOT / "data/curricula/qwen_persistent_reported_scope_v3.json") -> dict:
    for path in (checkpoint_out, report_out, evaluation_out):
        if path.exists():
            raise FileExistsError(path)
    started = time.monotonic()
    teacher_path = teacher_path.resolve()
    checkpoint_in = checkpoint_in.resolve()
    teacher = json.loads(teacher_path.read_text())
    data, examples = validate_lesson(teacher)
    agent = WorldAdapter.load(checkpoint_in)
    agent.s.set_attr(agent.agent, "local_qwen_teacher_enabled", 0)
    source_message = next((message for message in agent.s.nodes("Message")
                           if int(message.value) == SOURCE_FAILURE_MESSAGE_ID), None)
    if (source_message is None or agent.s.node(source_message)["attrs"].get("text")
            != FAILURE):
        raise ValueError("isolated training copy lacks the original failure message")

    probe_clause = examples[0]["wrapped"]
    baseline = classify_relation_claim(probe_clause, agent=agent)
    if match_learned_commitment(agent, probe_clause, inherited_reporter=examples[0]["source"]):
        raise ValueError("base checkpoint already matches the Qwen-taught report form")
    prediction = record_construction_prediction(
        agent, utterance=probe_clause, commitment=str(baseline.get("stance") or "unknown"),
        source="Jabberwock")
    acquisition = apply_construction_correction(
        agent, prediction, examples, corrected_commitment="reported_speech",
        source="Qwen4-35B-A3B",
        source_call_id=f"reported-scope:{teacher_path.stem}",
        teacher_reply=str(teacher.get("response") or ""))
    correction = next(node for node in agent.s.nodes("PropositionConstructionCorrection")
                      if int(node.value) == acquisition["correction_node_id"])
    agent.inner.add_edge_unchecked(
        correction, "responds_to_dialogue_failure_message", source_message)
    agent.save(checkpoint_out)

    manifest_path = manifest_path.resolve()
    results = run_evaluation({"trained": checkpoint_out,
                              "no_teaching": checkpoint_in}, evaluation_out,
                             manifest_path=manifest_path)
    report = {
        "schema": "qwen_persistent_reported_scope_training.v1",
        "status": "completed",
        "teacher_response": str(teacher_path),
        "teacher_response_sha256": sha(teacher_path),
        "teacher_tokens": {"prompt": teacher.get("prompt_tokens"),
                            "completion": teacher.get("completion_tokens")},
        "teacher_elapsed_seconds": teacher.get("elapsed_seconds"),
        "teacher_finish_reason": teacher.get("finish_reason"),
        "teacher_lesson_analysis": data.get("analysis"),
        "teacher_contrasts": {"explicit_source": data["explicit_source_contrast"],
                              "non_report": data["non_report_control"]},
        "input_checkpoint": str(checkpoint_in),
        "input_checkpoint_sha256": sha(checkpoint_in),
        "output_checkpoint": str(checkpoint_out),
        "output_checkpoint_sha256": sha(checkpoint_out),
        "pre_teaching_prediction": baseline,
        "acquisition": acquisition,
        "construction": next(agent.s.node(node)["attrs"]
            for node in agent.s.nodes("LearnedPropositionCommitmentConstruction")
            if agent.s.node(node)["attrs"].get("construction_key")
            == examples[0]["construction"]),
        "source_failure_message_id": SOURCE_FAILURE_MESSAGE_ID,
        "frozen_evaluation": str(evaluation_out),
        "manifest": str(manifest_path),
        "manifest_sha256": sha(manifest_path),
        "scores": results["scores"],
        "elapsed_seconds": round(time.monotonic() - started, 3),
        "qwen_disconnected_for_all_transfer_and_controls": True,
        "interpretation_limit": "Qwen examples are teacher proposals; only post-reload independent outcomes count. A passing narrow operation does not demonstrate broad conversation competence.",
    }
    report_out.parent.mkdir(parents=True, exist_ok=True)
    report_out.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n")
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--teacher-response", type=Path, required=True)
    parser.add_argument("--checkpoint-in", type=Path, required=True)
    parser.add_argument("--checkpoint-out", type=Path, required=True)
    parser.add_argument("--report-out", type=Path, required=True)
    parser.add_argument("--evaluation-out", type=Path, required=True)
    parser.add_argument("--manifest", type=Path,
                        default=ROOT / "data/curricula/qwen_persistent_reported_scope_v3.json")
    args = parser.parse_args()
    print(json.dumps(run(args.teacher_response, args.checkpoint_in,
                         args.checkpoint_out, args.report_out,
                         args.evaluation_out, args.manifest), ensure_ascii=False))
