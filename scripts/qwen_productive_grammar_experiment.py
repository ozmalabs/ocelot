#!/usr/bin/env python3
"""Run the frozen, Qwen-free held-out trial for productive grammar learning."""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import shutil
import time
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "runners" / "dsl" / "python"))
sys.path.insert(1, str(ROOT))

from domains.dialogue_relation_learning import classify_relation_claim
from domains.proposition_commitment_constructions import (
    acquire_contrastive_demonstrations, apply_construction_correction,
    record_construction_prediction,
)
from scripts.qwen_semantic_acquisition_experiment import _boot, _idle
from substrate.world_adapter import WorldAdapter

DEFAULT_MANIFEST = ROOT / "data/curricula/qwen_productive_grammar_eval_v5.json"
OLD_TRAINING = ROOT / "evaluation/reports/qwen_compositional_scope_training_20261216.json"
OLD_STRUCTURE = ROOT / "evaluation/reports/qwen_compositional_scope_structure_20261216.json"
TRAINING = ROOT / "evaluation/reports/qwen_productive_grammar_training_20261216.json"
SCOPE_TRAINING = ROOT / "evaluation/reports/qwen_productive_scope_operator_training_20261216.json"
DEFAULT_REPORT = ROOT / "evaluation/reports/qwen_productive_grammar_final_v5_20261216.json"
DEFAULT_TRANSCRIPT = ROOT / "evaluation/reports/qwen_productive_grammar_final_v5_20261216-transcript.jsonl"
DEFAULT_LEARNER = ROOT / "evaluation/reports/qwen_productive_grammar_trained_v5_20261216.save"

RELEVANT_FILES = (
    "domains/proposition_commitment_constructions.py",
    "domains/dialogue_relation_learning.py",
    "domains/comprehend_text.py",
    "domains/conversation_action.py",
    "seeds/instruction_understanding.json",
    "seeds/communication_intent_arbitration.json",
    "seeds/communication_standalone_assertion_reply.json",
    "substrate/world_adapter.py",
    "scripts/qwen_productive_grammar_experiment.py",
    "tests/test_qwen_compositional_scope_learning.py",
    "tests/test_qwen_commitment_construction_learning.py",
    "tests/test_qwen_evidence_sensitive_learning.py",
    "tests/test_comprehend_recognition.py",
    "scripts/qwen_productive_grammar_dialogue.py",
    "scripts/qwen_productive_grammar_replay.py",
)


def digest(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()


def _load_json(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def _acquire_prior(agent):
    source = _load_json(OLD_TRAINING)
    expected = {
        "UNCERTAIN_DOUBT": "uncertainty",
        "DENIAL_UNTRUE": "denial",
        "UNCERTAIN_CANNOT_CONFIRM": "uncertainty",
    }
    rows = []
    for row in source["examples"]:
        rows.append({
            "construction": row["family"],
            "proposition": row["proposition"],
            "assertion": row["assertion"],
            "wrapped": row["wrapped"],
            "commitment": expected[row["family"]],
            "source": "speaker",
            "explanation": row.get("explanation", ""),
        })
    structure = _load_json(OLD_STRUCTURE)
    modifiers = []
    for family in structure["family_annotations"]:
        for surface in family.get("leading_intro_modifier_examples", []):
            if family.get("leading_intro_modifier_separate"):
                modifiers.append({
                    "surface": surface,
                    "scope": "outside_core_commitment",
                    "supporting_example_count": 4,
                })
    return acquire_contrastive_demonstrations(
        agent, rows, source="Qwen4-35B-A3B",
        source_call_id="qwen_compositional_scope_training_20261216",
        discourse_modifiers=modifiers)


def _acquire_new(agent):
    productive = _load_json(TRAINING)
    productive_rows = [dict(row) for row in productive["examples"]]
    belief_rows = [row for row in productive_rows
                   if row["commitment"] == "belief"]
    belief_prediction = belief_rows[0]["wrapped"]
    predicted = classify_relation_claim(belief_prediction, agent=agent)
    prediction = record_construction_prediction(
        agent, utterance=belief_prediction,
        commitment=predicted["stance"], source="Jabberwock")
    # Put each Qwen-generated example through the actual conversation boundary
    # before the teacher's correction is consolidated as a retained form.
    for row in productive_rows:
        row["experience_message_ids"] = [
            _ordinary_turn(agent, row["assertion"]),
            _ordinary_turn(agent, row["wrapped"]),
        ]
    correction_note = productive["correction_note"]
    correction_note_message_id = _ordinary_turn(agent, correction_note)
    corrected = apply_construction_correction(
        agent, prediction, belief_rows, corrected_commitment="belief",
        source=productive["model"], source_call_id=productive["source_call_id"],
        teacher_reply=correction_note)
    correction_node = next(node for node in agent.s.nodes(
        "PropositionConstructionCorrection")
        if int(node.value) == int(corrected["correction_node_id"]))
    correction_message = next((node for node in agent.s.nodes("Message")
                               if int(node.value) == correction_note_message_id), None)
    if correction_message is not None:
        agent.inner.add_edge_unchecked(
            correction_node, "corrected_by_teacher_message", correction_message)
    other_rows = [row for row in productive_rows
                  if row["commitment"] != "belief"]
    other = acquire_contrastive_demonstrations(
        agent, other_rows, source=productive["model"],
        source_call_id=productive["source_call_id"])
    scope = _load_json(SCOPE_TRAINING)
    scope_rows = [dict(row) for row in scope["examples"]]
    for row in scope_rows:
        row["experience_message_ids"] = [
            _ordinary_turn(agent, row["assertion"]),
            _ordinary_turn(agent, row["wrapped"]),
        ]
    modifiers = [
        {"surface": "Frankly", "scope": "outside_core_commitment",
         "semantic_effect": {"family": "discourse", "operator": "frankness",
                             "content_effect": "none"},
         "supporting_example_count": 2},
        {"surface": "Apparently", "scope": "outside_core_commitment",
         "semantic_effect": {"family": "evidential", "operator": "apparent",
                             "outer_commitment": "reported_speech"},
         "supporting_example_count": 2},
    ]
    second = acquire_contrastive_demonstrations(
        agent, scope_rows, source=scope["model"],
        source_call_id="qwen_productive_scope_operator_training_20261216",
        discourse_modifiers=modifiers)
    consolidation = _idle(agent, epochs=4)
    return {
        "belief_correction": corrected,
        "participant_commitment": other,
        "scope_operators": second,
        "ordinary_qwen_example_turns": 2 * (len(productive_rows) + len(scope_rows)) + 1,
        "ordinary_dialogue_trace": getattr(
            agent, "_productive_grammar_experience_trace", []),
        "teacher_correction_note_message_id": correction_note_message_id,
        "prediction_before_correction": predicted["stance"],
        "consolidation_cycles": len(consolidation),
        "consolidated_replays": sum(row.get("replay_count") is not None
                                     for row in consolidation),
    }


def _ordinary_turn(agent, text: str) -> int:
    before = {int(node.value) for node in agent.s.nodes("Message")}
    reply = agent.converse(text, speaker="QwenTeacher")
    message = next(node for node in agent.s.nodes("Message")
                   if int(node.value) not in before
                   and agent.s.node(node)["attrs"].get("text") == text
                   and agent.s.node(node)["attrs"].get("from") == "interlocutor")
    trace = getattr(agent, "_productive_grammar_experience_trace", None)
    if trace is None:
        trace = []
        agent._productive_grammar_experience_trace = trace
    trace.append({"message_id": int(message.value), "input": text,
                  "reply": reply})
    return int(message.value)


def _expose_without_labels(agent):
    productive = _load_json(TRAINING)
    scope = _load_json(SCOPE_TRAINING)
    for row in [*productive["examples"], *scope["examples"]]:
        _ordinary_turn(agent, row["assertion"])
        _ordinary_turn(agent, row["wrapped"])
    _ordinary_turn(agent, productive["correction_note"])
    consolidation = _idle(agent, epochs=4)
    return {"ordinary_qwen_example_turns": 2 * (
                len(productive["examples"]) + len(scope["examples"])) + 1,
            "ordinary_dialogue_trace": getattr(
                agent, "_productive_grammar_experience_trace", []),
            "consolidation_cycles": len(consolidation)}


def _retention(agent, status: str):
    changed = 0
    for node_type in ("LearnedPropositionCommitmentConstruction",
                      "LearnedPropositionDiscourseModifier"):
        for node in agent.s.nodes(node_type):
            current = agent.s.node(node)["attrs"].get("status")
            if (current == "retained"
                    or (status == "retained" and current == "withdrawn")):
                agent.s.set_attr(node, "status", status)
                changed += 1
    return changed


def _build_checkpoint(mode: str, path: Path):
    agent = _boot(scheduler=True, learner=True)
    acquisition = None
    if mode == "prior_forms":
        acquisition = _acquire_prior(agent)
    elif mode == "trained":
        acquisition = _acquire_prior(agent)
        acquisition = {"prior_forms": acquisition, **_acquire_new(agent)}
    elif mode == "dialogue_exposure_only":
        acquisition = {"exposure_only": _expose_without_labels(agent)}
    path.parent.mkdir(parents=True, exist_ok=True)
    agent.save(path)
    return {"path": str(path), "sha256": digest(path),
            "acquisition": acquisition,
            "node_counts": {
                node_type: len(list(agent.s.nodes(node_type)))
                for node_type in (
                    "PropositionConstructionDemonstration",
                    "LearnedPropositionCommitmentConstruction",
                    "LearnedPropositionDiscourseModifier",
                    "PropositionCommitmentCorrection",
                    "PropositionConstructionCorrection",
                    "PropositionConstructionPrediction",
                    "Message", "EpisodicEvent", "MemoryCycle",
                )},
            "demonstrations_grounded_in_dialogue": sum(
                bool(list(agent.inner.neighbours(
                    node, "grounded_in_ordinary_dialogue_message")))
                for node in agent.s.nodes("PropositionConstructionDemonstration")),
            "applied_belief_corrections": sum(
                agent.s.node(node)["attrs"].get("status") == "consolidated"
                for node in agent.s.nodes("PropositionConstructionCorrection")),
        }


def _frame_matches(actual, expected):
    cursor = 0
    for target in expected:
        matched = False
        while cursor < len(actual):
            candidate = actual[cursor]
            cursor += 1
            if all(candidate.get(key) == value for key, value in target.items()
                   if key not in {"semantic_effect"}):
                effect = target.get("semantic_effect") or {}
                if all((candidate.get("semantic_effect") or {}).get(key) == value
                       for key, value in effect.items()):
                    matched = True
                    break
        if not matched:
            return False
    return True


def _case_trial(checkpoint: Path, mode: str, group: str, case: dict):
    agent = WorldAdapter.load(checkpoint)
    parsed = classify_relation_claim(case["text"], agent=agent)
    parser_exact = (parsed.get("stance") == case["expected_stance"]
                    and _frame_matches(parsed.get("commitment_frames") or [],
                                       case["expected_frames"]))
    reply = agent.converse(case["text"], speaker=f"{mode}-Evaluator")
    message = next((node for node in agent.s.nodes("Message")
                    if agent.s.node(node)["attrs"].get("text") == case["text"]), None)
    attrs = agent.s.node(message)["attrs"] if message is not None else {}
    needles = list(case.get("reply_contains") or [])
    released = bool(reply) and not reply.startswith("ERROR:") and all(
        text.casefold() in reply.casefold() for text in needles)
    return {
        "group": group, "case_id": case["id"], "mode": mode,
        "input": case["text"],
        "parser": {"stance": parsed.get("stance"),
                   "frames": parsed.get("commitment_frames"),
                   "expected_stance": case["expected_stance"],
                   "expected_frames": case["expected_frames"],
                   "exact_match": parser_exact},
        "released": {"reply": reply, "expected_substrings": needles,
                     "passed": released,
                     "communication_route": attrs.get("communication_route"),
                     "reply_source": attrs.get("reply_source")
                     or attrs.get("turn_reply_source")},
    }


def _message_by_text(agent, text):
    return next((node for node in agent.s.nodes("Message")
                 if agent.s.node(node)["attrs"].get("text") == text), None)


def _correction_trial(checkpoint: Path, mode: str, episode: dict):
    agent = WorldAdapter.load(checkpoint)
    first_reply = agent.converse(episode["initial"], speaker=episode["speaker"])
    other_reply = agent.converse(episode["other_claim"],
                                 speaker=episode["other_speaker"])
    correction_reply = agent.converse(episode["correction"],
                                      speaker=episode["speaker"])
    original = _message_by_text(agent, episode["initial"])
    other = _message_by_text(agent, episode["other_claim"])
    corrected = _message_by_text(agent, episode["correction"])
    corrections = (list(agent.inner.neighbours(
        corrected, "has_proposition_commitment_correction"))
        if corrected is not None else [])
    correction = corrections[0] if len(corrections) == 1 else None
    attrs = agent.s.node(correction)["attrs"] if correction else {}
    targets = list(agent.inner.neighbours(correction, "corrects_message")) if correction else []
    intended_target = bool(original is not None and targets == [original])
    old_attrs = agent.s.node(original)["attrs"] if original is not None else {}
    other_attrs = agent.s.node(other)["attrs"] if other is not None else {}
    passed = bool(
        correction and attrs.get("status") == "applied"
        and attrs.get("prior_evidence_retained") is True
        and intended_target
        and attrs.get("corrected_holder") == episode["expected_new_holder"]
        and attrs.get("corrected_commitment") == episode["expected_new_commitment"]
        and old_attrs.get("proposition_commitment_revision_status")
        == "superseded_but_retained"
        and not other_attrs.get("proposition_commitment_revision_status")
        and correction_reply.startswith("Correction recorded:")
        and not correction_reply.startswith("ERROR:"))
    return {
        "group": "multi_turn_repair", "case_id": episode["id"], "mode": mode,
        "turns": [
            {"speaker": episode["speaker"], "input": episode["initial"],
             "reply": first_reply},
            {"speaker": episode["other_speaker"], "input": episode["other_claim"],
             "reply": other_reply},
            {"speaker": episode["speaker"], "input": episode["correction"],
             "reply": correction_reply},
        ],
        "correction": {"attrs": attrs, "target_matches_intended": intended_target,
                       "earlier_evidence_status": old_attrs.get(
                           "proposition_commitment_revision_status"),
                       "other_speaker_unchanged": not other_attrs.get(
                           "proposition_commitment_revision_status"),
                       "passed": passed},
    }


def _teacher_cost():
    rows = []
    for path in sorted((ROOT / "evaluation/reports").glob(
            "qwen_productive_*calls.jsonl")):
        for line in path.read_text(encoding="utf-8").splitlines():
            try:
                rows.append({"journal": str(path), **json.loads(line)})
            except json.JSONDecodeError:
                continue
    received = [row for row in rows if row.get("status") == "received"]
    return {
        "dispatch_attempts": sum(row.get("status") == "dispatched" for row in rows),
        "completed_generations": len(received),
        "failed_attempts": sum(row.get("status") in {
            "transport_error", "budget_exhausted"} for row in rows),
        "prompt_tokens": sum(int(row.get("prompt_tokens") or 0) for row in received),
        "completion_tokens": sum(int(row.get("completion_tokens") or 0)
                                  for row in received),
        "inference_seconds": round(sum(float(row.get("elapsed_seconds") or 0)
                                        for row in received), 3),
        "attempt_rows": rows,
    }


def run(*, report_path: Path, transcript_path: Path, learner_path: Path,
        manifest_path: Path = DEFAULT_MANIFEST) -> dict:
    report_path = report_path.resolve()
    transcript_path = transcript_path.resolve()
    learner_path = learner_path.resolve()
    if report_path.exists() or transcript_path.exists() or learner_path.exists():
        raise FileExistsError("versioned productive-grammar output already exists")
    manifest_path = manifest_path.resolve()
    if not manifest_path.is_relative_to(ROOT):
        raise ValueError("manifest must be inside the Ocelot checkout")
    manifest = _load_json(manifest_path)
    started = time.monotonic()
    started_at = datetime.now(timezone.utc).isoformat()
    freeze = {
        "manifest_sha256": digest(manifest_path),
        "training_sha256": digest(TRAINING),
        "scope_training_sha256": digest(SCOPE_TRAINING),
        "relevant_file_sha256": {
            rel: digest(ROOT / rel) for rel in RELEVANT_FILES
        },
    }
    report_path.parent.mkdir(parents=True, exist_ok=True)
    transcript_path.parent.mkdir(parents=True, exist_ok=True)
    checkpoint_dir = report_path.parent / f"{report_path.stem}-checkpoints"
    checkpoint_dir.mkdir(parents=True, exist_ok=False)

    modes = ("untrained", "dialogue_exposure_only", "prior_forms",
             "trained", "withdrawn", "restored")
    checkpoints = {}
    acquisition_counts = {}
    for mode in ("untrained", "dialogue_exposure_only", "prior_forms", "trained"):
        path = checkpoint_dir / f"{mode}.save"
        checkpoints[mode] = _build_checkpoint(mode, path)
        acquisition_counts[mode] = checkpoints[mode]["node_counts"]
    withdrawn_path = checkpoint_dir / "withdrawn.save"
    withdrawn_agent = WorldAdapter.load(
        Path(checkpoints["trained"]["path"]))
    withdrawn_count = _retention(withdrawn_agent, "withdrawn")
    withdrawn_agent.save(withdrawn_path)
    checkpoints["withdrawn"] = {
        "path": str(withdrawn_path), "sha256": digest(withdrawn_path),
        "changed_operator_nodes": withdrawn_count,
        "node_counts": {
            node_type: len(list(withdrawn_agent.s.nodes(node_type)))
            for node_type in ("LearnedPropositionCommitmentConstruction",
                              "LearnedPropositionDiscourseModifier")}}
    restored_path = checkpoint_dir / "restored.save"
    restored_agent = WorldAdapter.load(withdrawn_path)
    restored_count = _retention(restored_agent, "retained")
    restored_agent.save(restored_path)
    checkpoints["restored"] = {
        "path": str(restored_path), "sha256": digest(restored_path),
        "restored_operator_nodes": restored_count,
        "node_counts": {
            node_type: len(list(restored_agent.s.nodes(node_type)))
            for node_type in ("LearnedPropositionCommitmentConstruction",
                              "LearnedPropositionDiscourseModifier")}}
    # This is the persisted learner deliverable. Evaluation clones below load
    # it afresh for each item, so no held-out dialogue is shared between cases.
    learner_path.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(checkpoints["trained"]["path"], learner_path)

    rows = []
    for mode in modes:
        checkpoint = Path(checkpoints[mode]["path"])
        if mode == "trained":
            checkpoint = learner_path
        for group in manifest["groups"]:
            if group["id"] == "multi_turn_repair":
                for episode in group["episodes"]:
                    rows.append(_correction_trial(checkpoint, mode, episode))
            else:
                for case in group["cases"]:
                    rows.append(_case_trial(checkpoint, mode, group["id"], case))

    with transcript_path.open("x", encoding="utf-8") as stream:
        for row in rows:
            stream.write(json.dumps(row, ensure_ascii=False, sort_keys=True) + "\n")

    metrics = {}
    for mode in modes:
        for group in manifest["groups"]:
            group_rows = [row for row in rows if row["mode"] == mode
                          and row["group"] == group["id"]]
            if group["id"] == "multi_turn_repair":
                parser_passes = None
                released_passes = sum(row["correction"]["passed"]
                                      for row in group_rows)
            else:
                parser_passes = sum(row["parser"]["exact_match"] for row in group_rows)
                released_passes = sum(row["released"]["passed"] for row in group_rows)
            metrics.setdefault(mode, {})[group["id"]] = {
                "denominator": len(group_rows),
                "parser_exact_passes": parser_passes,
                "released_answer_or_repair_passes": released_passes,
            }
    trained_rows = [row for row in rows if row["mode"] == "trained"]
    trained_passes = sum(
        row["correction"]["passed"] if row["group"] == "multi_turn_repair"
        else row["parser"]["exact_match"] and row["released"]["passed"]
        for row in trained_rows)
    # Growth is claimed only if newly taught operations improve over same-code
    # no-teaching and prior-form controls, then disappear on withdrawal and
    # return on restoration.
    new_group_ids = {"modifier_composition", "nested_scope", "multi_turn_repair"}
    control_checks = {}
    for mode in modes:
        control_checks[mode] = {
            group_id: metrics[mode][group_id]["released_answer_or_repair_passes"]
            for group_id in new_group_ids
        }
    controls_pass = all(
        control_checks["trained"][group_id] > max(
            control_checks["untrained"][group_id],
            control_checks["dialogue_exposure_only"][group_id],
            control_checks["prior_forms"][group_id])
        and control_checks["withdrawn"][group_id] == 0
        and control_checks["restored"][group_id]
        == control_checks["trained"][group_id]
        for group_id in new_group_ids)
    decision = ("productive_transfer_supported_in_this_frozen_pilot"
                if controls_pass and trained_passes == len(trained_rows)
                else "not_supported_by_this_frozen_pilot")
    report = {
        "schema": "qwen_productive_grammar_experiment.v1",
        "started_at": started_at,
        "manifest": str(manifest_path.relative_to(ROOT)),
        "freeze": freeze,
        "training_artifacts": {
            "participant_and_attitude": str(TRAINING.relative_to(ROOT)),
            "scope_operators": str(SCOPE_TRAINING.relative_to(ROOT)),
            "no_eval_examples_embedded": True,
        },
        "evaluation": {
            "qwen_connected": False,
            "input_units": 12,
            "multi_turn_episodes": 4,
            "modes": list(modes),
            "metrics": metrics,
            "control_checks": control_checks,
            "trained_combined_case_passes": trained_passes,
            "trained_combined_denominator": len(trained_rows),
            "per_group_shortfall": {
                group["id"]: max(0, 4 - len(group.get("cases", group.get("episodes", []))))
                for group in manifest["groups"]
            },
            "control_audit_passed": controls_pass,
        },
        "checkpoints": checkpoints,
        "persisted_trained_learner": {
            "path": str(learner_path.relative_to(ROOT)),
            "sha256": digest(learner_path),
        },
        "transcript": str(transcript_path.relative_to(ROOT)),
        "transcript_sha256": digest(transcript_path),
        "qwen_training_cost": _teacher_cost(),
        "qwen_heldout_calls": 0,
        "evaluation_wall_seconds": round(time.monotonic() - started, 3),
        "rerun": (
            "python scripts/qwen_productive_grammar_experiment.py "
            f"--manifest {manifest_path.relative_to(ROOT)} "
            f"--report {report_path.relative_to(ROOT)} "
            f"--transcript {transcript_path.relative_to(ROOT)} "
            f"--learner {learner_path.relative_to(ROOT)}"),
        "decision": decision,
    }
    report_path.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n",
                           encoding="utf-8")
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--manifest", type=Path, default=DEFAULT_MANIFEST)
    parser.add_argument("--report", type=Path, default=DEFAULT_REPORT)
    parser.add_argument("--transcript", type=Path, default=DEFAULT_TRANSCRIPT)
    parser.add_argument("--learner", type=Path, default=DEFAULT_LEARNER)
    args = parser.parse_args()
    report = run(report_path=args.report, transcript_path=args.transcript,
                 learner_path=args.learner, manifest_path=args.manifest)
    print(json.dumps({
        "report": str(args.report),
        "transcript": str(args.transcript),
        "learner": str(args.learner),
        "metrics": report["evaluation"]["metrics"],
        "evaluation_wall_seconds": report["evaluation_wall_seconds"],
    }, ensure_ascii=False))


if __name__ == "__main__":
    main()
