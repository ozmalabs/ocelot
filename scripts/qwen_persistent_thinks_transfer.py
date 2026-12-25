#!/usr/bin/env python3
"""Apply complete examples from a bounded Qwen response and test offline transfer.

The enclosing teacher response may end at its output-token cap. This runner only
accepts complete, independently decodable example objects from the saved
response, records that provenance, then performs Qwen-free acquisition,
full-rule save/reload, transfer and controls on isolated graphs.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import shlex
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "runners/dsl/python"), str(ROOT)]

from domains.dialogue_relation_learning import classify_relation_claim  # noqa: E402
from domains.persistent_conversation import begin_session  # noqa: E402
from domains.proposition_commitment_constructions import (  # noqa: E402
    acquire_contrastive_demonstrations,
    apply_construction_correction,
    match_learned_commitment,
    record_construction_prediction,
)
from substrate.world_adapter import WorldAdapter  # noqa: E402

DEFAULT_TEACHER = ROOT / "evaluation/reports/qwen_persistent_thinks_teacher_20261217.json"
DEFAULT_INPUT = ROOT / "evaluation/reports/qwen_persistent_conversation_station_continuation_20261217.save"
DEFAULT_REPORT = ROOT / "evaluation/reports/qwen_persistent_thinks_transfer_20261217-experiment.json"
DEFAULT_CHECKPOINT = ROOT / "evaluation/reports/qwen_persistent_thinks_transfer_20261217-trained.save"
DEFAULT_SOURCE_RETEST = ROOT / "evaluation/reports/qwen_persistent_thinks_transfer_20261217-source-retest.save"
DEFAULT_MANIFEST = ROOT / "data/curricula/qwen_persistent_thinks_transfer_v1.json"
SOURCE_MESSAGE_ID = 42982
SOURCE_UTTERANCE = (
    "Actually, my partner Jordan thinks we shouldn't bother with the stairs at all "
    "since they're too steep for anyone with mobility issues — says we should just "
    "wait until Marcus confirms the lift is actually working before heading out.")
POSITIVE = "Mira thinks the library branch opens in spring."


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def display_path(path: Path) -> str:
    """Prefer a checkout-relative artifact path, but allow external outputs."""
    path = path.resolve()
    try:
        return str(path.relative_to(ROOT))
    except ValueError:
        return str(path)


def disable_local_teacher(agent) -> None:
    """Make every isolated evaluation arm explicitly Qwen-free."""
    agent.s.set_attr(agent.agent, "local_qwen_teacher_enabled", 0)


def complete_examples(teacher_path: Path) -> tuple[dict, list[dict]]:
    record = json.loads(teacher_path.read_text())
    response = str(record.get("response") or "")
    marker = re.search(r'"examples"\s*:\s*\[', response)
    if not marker:
        raise ValueError("Qwen response contains no examples array")
    decoder = json.JSONDecoder()
    cursor = marker.end()
    rows = []
    while cursor < len(response):
        while cursor < len(response) and response[cursor] in " \r\n\t,":
            cursor += 1
        if cursor >= len(response) or response[cursor] == "]":
            break
        row, cursor = decoder.raw_decode(response, cursor)
        if not isinstance(row, dict):
            raise ValueError("Qwen example is not an object")
        rows.append(row)
    if len(rows) != 2:
        raise ValueError(f"expected exactly two complete Qwen examples, got {len(rows)}")
    for row in rows:
        if (row.get("construction") != "PARTICIPANT_THINKS"
                or row.get("commitment") != "belief"
                or not row.get("proposition") or not row.get("source")):
            raise ValueError("Qwen example failed the expected operation contract")
    if len({str(row["proposition"]).casefold() for row in rows}) != 2:
        raise ValueError("Qwen examples do not contain distinct propositions")
    return record, rows


def _claim_summary(agent, text: str) -> dict:
    parsed = classify_relation_claim(text, agent=agent)
    frames = [dict(frame) for frame in parsed.get("commitment_frames") or []]
    return {"stance": parsed.get("stance"), "reason": parsed.get("reason"),
            "frames": frames}


def _run_case(agent, text: str, session: str) -> dict:
    begin_session(agent, session)
    prediction = _claim_summary(agent, text)
    reply = agent.converse(text, speaker="ScenarioSource")
    message = next((m for m in reversed(agent.s.nodes("Message"))
                   if agent.s.node(m)["attrs"].get("from") == "interlocutor"
                   and agent.s.node(m)["attrs"].get("text") == text), None)
    attrs = agent.s.node(message)["attrs"] if message is not None else {}
    persisted = []
    if message is not None:
        persisted = [dict(agent.s.node(p)["attrs"])
                     for p in agent.inner.neighbours(
                         message, "contributes_persistent_proposition")]
    return {"text": text, "prediction": prediction, "reply": reply,
            "message_id": int(message.value) if message is not None else None,
            "persistent_proposition_count": attrs.get("persistent_proposition_count", 0),
            "capture_status": attrs.get("persistent_proposition_capture"),
            "persistent_propositions": persisted}


def run(teacher_path: Path, checkpoint_in: Path, manifest_path: Path,
        report_path: Path, checkpoint_out: Path,
        source_retest_checkpoint: Path = DEFAULT_SOURCE_RETEST) -> dict:
    teacher_path, checkpoint_in = teacher_path.resolve(), checkpoint_in.resolve()
    manifest_path, report_path = manifest_path.resolve(), report_path.resolve()
    checkpoint_out = checkpoint_out.resolve()
    source_retest_checkpoint = source_retest_checkpoint.resolve()
    for path in (report_path, checkpoint_out, source_retest_checkpoint):
        if path.exists():
            raise FileExistsError(path)
    started = time.monotonic()
    teacher, examples = complete_examples(teacher_path)
    source = WorldAdapter.load(checkpoint_in)
    disable_local_teacher(source)
    source_message = next((m for m in source.s.nodes("Message")
                           if int(m.value) == SOURCE_MESSAGE_ID), None)
    if source_message is None or source.s.node(source_message)["attrs"].get("text") != SOURCE_UTTERANCE:
        raise ValueError("source dialogue failure message does not match the frozen turn")

    # Record the learner's pre-correction prediction on new content.
    baseline_probe = _claim_summary(source, POSITIVE)
    prediction = record_construction_prediction(
        source, utterance=POSITIVE,
        commitment=str(baseline_probe.get("stance") or "unknown"),
        source="Jabberwock")
    taught = []
    for row in examples:
        taught.append({
            "construction": row["construction"],
            "proposition": row["proposition"],
            "assertion": row["assertion"],
            "wrapped": row["wrapped"],
            "commitment": row["commitment"],
            "source": row["source"],
            "explanation": row.get("explanation", ""),
            "semantic_effect": {},
        })
    correction = apply_construction_correction(
        source, prediction, taught, corrected_commitment="belief",
        source="Qwen4-35B-A3B",
        source_call_id="qwen_persistent_thinks_teacher_20261217_partial_examples",
        teacher_reply=str(teacher.get("response") or ""))
    correction_node = next(n for n in source.s.nodes("PropositionConstructionCorrection")
                           if int(n.value) == correction["correction_node_id"])
    source.inner.add_edge_unchecked(
        correction_node, "responds_to_dialogue_failure_message", source_message)
    construction = next(n for n in source.s.nodes(
        "LearnedPropositionCommitmentConstruction")
        if source.s.node(n)["attrs"].get("construction_key") == "PARTICIPANT_THINKS")
    source.save(checkpoint_out)

    # Full-rule save/reload, then an unfamiliar holder and proposition in a new session.
    trained = WorldAdapter.load(checkpoint_out)
    disable_local_teacher(trained)
    begin_session(trained, "cross_dialogue_transfer")
    positive = _run_case(trained, POSITIVE, "cross_dialogue_transfer")
    trained.converse("The paintbrushes are stored in the shed.", speaker="Neighbor")
    transfer_query = "What does Mira think?"
    transfer_answer = trained.converse(transfer_query, speaker="IndependentEvaluator")
    query_message = next((m for m in reversed(trained.s.nodes("Message"))
                          if trained.s.node(m)["attrs"].get("text") == transfer_query), None)
    query_attrs = trained.s.node(query_message)["attrs"] if query_message else {}

    # Replay the exact utterance that originally produced Jabberwock's ERROR,
    # preserve an unresolved correction as a clarification, then verify the
    # attributed claim survives interruption and a second full save/reload.
    source_retest = WorldAdapter.load(checkpoint_out)
    disable_local_teacher(source_retest)
    begin_session(source_retest, "station_retest")
    source_turn = _run_case(source_retest, SOURCE_UTTERANCE, "station_retest")
    source_retest.converse("The paintbrushes are stored in the shed.",
                           speaker="Neighbor")
    source_retest.save(source_retest_checkpoint)
    source_retest = WorldAdapter.load(source_retest_checkpoint)
    disable_local_teacher(source_retest)
    begin_session(source_retest, "station_retest")
    source_query = "What does Jordan think?"
    source_answer = source_retest.converse(
        source_query, speaker="IndependentEvaluator")
    source_query_message = next((m for m in reversed(source_retest.s.nodes("Message"))
                                 if source_retest.s.node(m)["attrs"].get("text")
                                 == source_query), None)
    source_query_attrs = (source_retest.s.node(source_query_message)["attrs"]
                          if source_query_message else {})

    # Distinct controls: no acquisition; one-example consolidation disabled;
    # withdrawn and restored learned operation.
    no_teaching = WorldAdapter.load(checkpoint_in)
    disable_local_teacher(no_teaching)
    no_teaching_match = match_learned_commitment(no_teaching, POSITIVE)
    disabled = WorldAdapter.load(checkpoint_in)
    disable_local_teacher(disabled)
    one = acquire_contrastive_demonstrations(
        disabled, [taught[0]], source="Qwen4-35B-A3B",
        source_call_id="one-example-consolidation-disabled-control")
    disabled_match = match_learned_commitment(disabled, POSITIVE)

    trained_node = next(n for n in trained.s.nodes(
        "LearnedPropositionCommitmentConstruction")
        if trained.s.node(n)["attrs"].get("construction_key") == "PARTICIPANT_THINKS")
    trained.s.set_attr(trained_node, "status", "withdrawn")
    withdrawn_match = match_learned_commitment(trained, POSITIVE)
    trained.s.set_attr(trained_node, "status", "retained")
    restored_match = match_learned_commitment(trained, POSITIVE)

    manifest = json.loads(manifest_path.read_text())
    controls = []
    for index, case in enumerate(manifest["cases"]):
        arm = WorldAdapter.load(checkpoint_out)
        disable_local_teacher(arm)
        result = _run_case(arm, case["text"], f"frozen:{case['id']}:{index}")
        frame = next((f for f in result["prediction"]["frames"]
                      if f.get("kind") == "learned_commitment"), None)
        if case["control"] == "no_operator":
            passed = not (frame and frame.get("commitment") == "belief")
        elif case["control"] == "different_operator":
            passed = bool(frame and frame.get("commitment")
                          == case.get("expected_commitment")
                          and str(frame.get("source", "")).casefold()
                          == str(case.get("expected_holder", "")).casefold())
        elif case["control"] == "negated_operator_scope":
            passed = not (frame and frame.get("commitment") == "belief"
                          and str(frame.get("source", "")).casefold()
                          == str(case.get("expected_holder", "")).casefold())
        else:
            passed = bool(frame and frame.get("commitment") == case.get("expected_commitment")
                          and frame.get("source", "").casefold()
                          == str(case.get("expected_holder", "")).casefold()
                          and str(case.get("expected_content_contains", "")).casefold()
                          in str(frame.get("surface", "")).casefold())
        controls.append({"case_id": case["id"], "control": case["control"],
                         "prediction": result["prediction"], "reply": result["reply"],
                         "persistent_proposition_count": result["persistent_proposition_count"],
                         "pass": passed})

    source_message_id = source_turn["message_id"]
    source_query_plan_id = source_query_attrs.get(
        "persistent_conversation_answer_plan_id")
    source_query_plan = next((node for node in source_retest.s.nodes(
        "PersistentConversationAnswerPlan")
        if source_query_plan_id is not None
        and int(node.value) == int(source_query_plan_id)), None)
    source_query_evidence = (list(source_retest.inner.neighbours(
        source_query_plan, "based_on_persistent_proposition"))
        if source_query_plan is not None else [])
    source_query_evidence_ids = []
    source_query_evidence_is_linked = bool(source_query_evidence)
    for proposition in source_query_evidence:
        links = list(source_retest.inner.neighbours(
            proposition, "supported_by_source_message"))
        ids = [int(node.value) for node in links]
        source_query_evidence_ids.extend(ids)
        source_query_evidence_is_linked = (
            source_query_evidence_is_linked and len(ids) == 1
            and ids[0] == source_message_id)
    unresolved_scope = next((node for node in source_retest.s.nodes(
        "PersistentConversationUnresolvedRelation")
        if source_retest.s.node(node)["attrs"].get("source_message_id")
        == source_message_id), None)
    source_attitude = next((node for node in source_retest.s.nodes("Proposition")
                            if source_retest.s.node(node)["attrs"].get(
                                "source_message_id") == source_message_id
                            and source_retest.s.node(node)["attrs"].get(
                                "frame_kind") == "learned_commitment"
                            and str(source_retest.s.node(node)["attrs"].get(
                                "holder") or "").casefold() == "jordan"
                            and source_retest.s.node(node)["attrs"].get(
                                "commitment") == "belief"), None)
    opaque_scope_retained = (
        unresolved_scope is not None and source_attitude is not None
        and source_retest.inner.has_edge(
            unresolved_scope, "scope_of_attributed_proposition", source_attitude)
        and source_retest.s.node(unresolved_scope)["attrs"].get(
            "within_attributed_content") == 1)
    original_failure_retest = {
        "utterance": SOURCE_UTTERANCE,
        "first_reply": source_turn["reply"],
        "first_reply_is_error": str(source_turn["reply"] or "").startswith("ERROR:"),
        "persistent_proposition_count": source_turn["persistent_proposition_count"],
        "capture_status": source_turn["capture_status"],
        "learned_holder_frame": next((f for f in source_turn["prediction"]["frames"]
                                       if f.get("kind") == "learned_commitment"), None),
        "opaque_scope_retained_without_causal_edge": opaque_scope_retained
            and not any(source_retest.s.node(node)["attrs"].get("source_message_id")
                        == source_message_id
                        for node in source_retest.s.nodes(
                            "PersistentConversationClauseRelation")),
        "unresolved_scope_operator": (source_retest.s.node(unresolved_scope)["attrs"].get(
            "scope_operator") if unresolved_scope is not None else None),
        "post_interruption_reload_query": source_query,
        "post_interruption_reload_answer": source_answer,
        "answer_route": source_query_attrs.get("communication_route"),
        "answer_evidence_source_message_ids": source_query_evidence_ids,
        "answer_evidence_is_source_linked": source_query_evidence_is_linked,
        "answer_preserves_holder": "jordan" in source_answer.casefold(),
        "answer_preserves_claim_content": "stairs" in source_answer.casefold(),
        "answer_preserves_attribution": (
            "attributed" in source_answer.casefold()
            and "not independent confirmation" in source_answer.casefold()),
        "claim_survives_reload": (
            source_turn["persistent_proposition_count"] >= 2
            and source_query_attrs.get("communication_route")
            == "persistent_conversation_graph"
            and "jordan" in source_answer.casefold()
            and "stairs" in source_answer.casefold()
            and "attributed" in source_answer.casefold()
            and "not independent confirmation" in source_answer.casefold()
            and opaque_scope_retained and source_query_evidence_is_linked),
    }
    cross_dialogue_transfer = {
        "new_holder": "Mira", "new_content": POSITIVE,
        "post_reload_query": transfer_query, "answer": transfer_answer,
        "answer_route": query_attrs.get("communication_route"),
        "proposition_count": positive["persistent_proposition_count"],
        "propositions": positive["persistent_propositions"],
        "attributed_only": "not independent confirmation" in transfer_answer.casefold(),
    }
    cross_dialogue_transfer["passed"] = (
        cross_dialogue_transfer["proposition_count"] >= 2
        and cross_dialogue_transfer["answer_route"] == "persistent_conversation_graph"
        and "Mira" in transfer_answer
        and "library branch opens in spring" in transfer_answer
        and cross_dialogue_transfer["attributed_only"])
    counterfactuals = {
        "no_teaching_has_match": no_teaching_match is not None,
        "one_example_retained_forms": one["retained_forms"],
        "consolidation_disabled_has_match": disabled_match is not None,
        "withdrawn_has_match": withdrawn_match is not None,
        "restored_has_match": restored_match is not None,
    }
    counterfactuals_pass = (
        not counterfactuals["no_teaching_has_match"]
        and counterfactuals["one_example_retained_forms"] == 0
        and not counterfactuals["consolidation_disabled_has_match"]
        and not counterfactuals["withdrawn_has_match"]
        and counterfactuals["restored_has_match"])
    passed = (cross_dialogue_transfer["passed"]
              and original_failure_retest["claim_survives_reload"]
              and len(controls) == len(manifest["cases"])
              and all(row["pass"] for row in controls)
              and counterfactuals_pass)

    rerun_report = report_path.with_name(report_path.stem + "-rerun" + report_path.suffix)
    rerun_checkpoint = checkpoint_out.with_name(
        checkpoint_out.stem + "-rerun" + checkpoint_out.suffix)
    rerun_source_retest = source_retest_checkpoint.with_name(
        source_retest_checkpoint.stem + "-rerun" + source_retest_checkpoint.suffix)
    rerun_args = [
        "env", f"PYTHONPATH={ROOT / 'runners/dsl/python'}:{ROOT}",
        sys.executable, str(ROOT / "scripts/qwen_persistent_thinks_transfer.py"),
        "--teacher-response", display_path(teacher_path),
        "--checkpoint-in", display_path(checkpoint_in),
        "--manifest", display_path(manifest_path),
        "--report", display_path(rerun_report),
        "--checkpoint-out", display_path(rerun_checkpoint),
        "--source-retest-checkpoint", display_path(rerun_source_retest),
    ]
    report = {
        "schema": "qwen_persistent_thinks_transfer_experiment.v1",
        "status": "completed",
        "passed": passed,
        "qwen_connected_during_evaluation": False,
        "local_teacher_graph_flag_disabled_in_all_evaluation_arms": True,
        "runner_sha256": sha(Path(__file__).resolve()),
        "code_hashes": {
            "persistent_conversation": sha(ROOT / "domains/persistent_conversation.py"),
            "dialogue_relation_learning": sha(ROOT / "domains/dialogue_relation_learning.py"),
            "world_adapter": sha(ROOT / "substrate/world_adapter.py"),
        },
        "frozen_manifest": display_path(manifest_path),
        "frozen_manifest_sha256": sha(manifest_path),
        "teacher_response": {"file": display_path(teacher_path),
            "sha256": sha(teacher_path), "finish_reason": teacher.get("finish_reason"),
            "teacher_output_was_truncated": teacher.get("finish_reason") != "stop",
            "complete_example_objects_extracted": len(examples),
            "extraction_policy": "Only independently decodable complete example objects were retained from the token-limited response; incomplete negative-control prose was not used as training data."},
        "training_input_checkpoint": display_path(checkpoint_in),
        "training_input_sha256": sha(checkpoint_in),
        "source_dialogue_report": str((ROOT / "evaluation/reports/qwen_persistent_conversation_station_continuation_20261217.json").relative_to(ROOT)),
        "source_dialogue_report_sha256": sha(ROOT / "evaluation/reports/qwen_persistent_conversation_station_continuation_20261217.json"),
        "source_dialogue_failure": {"message_id": SOURCE_MESSAGE_ID,
            "utterance": SOURCE_UTTERANCE,
            "reply": "ERROR: no communicative response could be generated.",
            "linked_to_correction_node_id": correction["correction_node_id"]},
        "pre_correction_prediction": baseline_probe,
        "teacher_examples": taught,
        "acquisition": {k: v for k, v in correction.items()
                        if k in {"demonstrations", "retained_forms", "correction_node_id",
                                 "corrected_prediction_id"}},
        "construction": dict(source.s.node(construction)["attrs"]),
        "full_rule_reload": {"rules_before_save": len(source.inner.export_rules()),
            "rules_after_reload": len(trained.inner.export_rules()),
            "checkpoint": display_path(checkpoint_out),
            "checkpoint_sha256": sha(checkpoint_out)},
        "cross_dialogue_transfer": cross_dialogue_transfer,
        "original_failure_retest": original_failure_retest,
        "controls": controls,
        "control_scores": {"passed": sum(row["pass"] for row in controls),
                            "total": len(controls)},
        "counterfactuals": counterfactuals,
        "elapsed_seconds": round(time.monotonic() - started, 3),
        "rerun_command": shlex.join(rerun_args),
        "interpretation_limit": "This is one Qwen-taught participant-belief operation from a partial teacher response whose two complete example objects were validated. It does not prove general conversational growth or solve the broader held-out failures."
    }
    report_path.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n")
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--teacher-response", type=Path, default=DEFAULT_TEACHER)
    parser.add_argument("--checkpoint-in", type=Path, default=DEFAULT_INPUT)
    parser.add_argument("--manifest", type=Path, default=DEFAULT_MANIFEST)
    parser.add_argument("--report", type=Path, default=DEFAULT_REPORT)
    parser.add_argument("--checkpoint-out", type=Path, default=DEFAULT_CHECKPOINT)
    parser.add_argument("--source-retest-checkpoint", type=Path,
                        default=DEFAULT_SOURCE_RETEST)
    args = parser.parse_args()
    print(json.dumps(run(args.teacher_response, args.checkpoint_in,
                         args.manifest, args.report, args.checkpoint_out,
                         args.source_retest_checkpoint),
                     ensure_ascii=False))
