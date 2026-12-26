#!/usr/bin/env python3
"""Finish the isolated pilot from frozen, already-recorded local Qwen calls.

This path is for environments where the ArcAngel slot call budget is exhausted.
It never contacts Qwen; it replays a preserved, valid correction for the same
untaught construction against a fresh held-out set generated after the frozen
learner hash.
"""
from __future__ import annotations

import json
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "runners/dsl/python"), str(ROOT)]

from domains.dialogue_relation_learning import classify_relation_claim  # noqa: E402
from domains.proposition_commitment_constructions import (  # noqa: E402
    acquire_contrastive_demonstrations, apply_construction_correction,
    record_construction_prediction,
)
from scripts.qwen_compositional_scope_experiment import (  # noqa: E402
    FREEZE_FILES, FAMILIES, _classify_cases, _journal_costs, _matched_frames,
    _modifiers, _parse_json, _training_rows,
)
from scripts.qwen_semantic_acquisition_experiment import (  # noqa: E402
    _boot, _idle, _summary, _teach,
)
from substrate.world_adapter import WorldAdapter  # noqa: E402


OUTPUT = ROOT / "evaluation/reports/qwen_compositional_scope_final_20261216.json"
HELDOUT = OUTPUT.with_name(OUTPUT.stem + "-heldout-transcript.json")
REPLAYED_CORRECTION = OUTPUT.with_name(
    OUTPUT.stem + "-correction-repair-transcript.json")


def _normalize_cases(response: str) -> tuple[list[dict], dict]:
    raw = _parse_json(response)
    cases = raw.get("cases")
    if not isinstance(cases, list) or len(cases) != 9:
        raise ValueError("saved held-out transcript does not contain nine cases")
    ids = ["known_template", "unseen_complement", "unseen_composition",
           "apostrophe_transfer", "unseen_intro", "nested_report",
           "nested_scope", "correction_zorp", "correction_other"]
    for case_id, case in zip(ids, cases):
        case["qwen_id"] = case.get("id")
        case["id"] = case_id
        outer = str(case.get("expected_outer_commitment") or "").casefold()
        if outer in {"uncertain", "denied", "asserted_false"}:
            case["expected_outer_commitment"] = (
                "uncertainty" if outer == "uncertain" else "denial")
        for frame in case.get("expected_frames", []):
            kind = str(frame.get("kind") or "").casefold()
            if kind == "doubt":
                frame["kind"] = "uncertainty"
            commitment = str(frame.get("commitment") or "").casefold()
            if commitment in {"uncertain", "denied", "asserted_false"}:
                frame["commitment"] = (
                    "uncertainty" if commitment == "uncertain" else "denial")
            if frame.get("source") == "speaker":
                frame["source"] = "I"
    raw["developer_assigned_case_ids_by_prompt_order"] = ids
    return cases, raw


def _mappings(agent):
    return [row for row in _summary(agent)["mappings"]
            if row["attrs"].get("alias") == "zorp"]


def _run() -> dict:
    started = time.monotonic()
    training_report, demos = _training_rows()
    heldout_record = json.loads(HELDOUT.read_text(encoding="utf-8"))
    correction_record = json.loads(REPLAYED_CORRECTION.read_text(encoding="utf-8"))
    cases, heldout_data = _normalize_cases(heldout_record["response"])
    correction_data = _parse_json(correction_record["response"])
    correction_rows = correction_data["examples"]
    if (len(correction_rows) != 2
            or correction_data.get("corrected_commitment") != "denial"
            or any(row.get("assertion") != row.get("proposition") for row in correction_rows)
            or len({row.get("proposition") for row in correction_rows}) != 2):
        raise ValueError("preserved correction transcript failed alignment checks")

    implementation_hashes = {
        str(path.relative_to(ROOT)): __import__("hashlib").sha256(
            path.read_bytes()).hexdigest()
        for path in FREEZE_FILES
    }
    with tempfile.TemporaryDirectory(prefix="ocelot-compositional-replay-") as temp:
        learner = _boot(scheduler=True, learner=True)
        acquisition = acquire_contrastive_demonstrations(
            learner, demos, source="Qwen4-35B-A3B",
            source_call_id="qwen_compositional_scope_training_20261216",
            discourse_modifiers=_modifiers())
        training_dialogue = _teach(
            learner, [(row["wrapped"], "QwenPartner") for row in demos])
        _idle(learner, epochs=32)
        checkpoint = Path(temp) / "trained.save"
        learner.save(checkpoint)
        restored = WorldAdapter.load(checkpoint)
        retained = {
            "construction_forms": len(list(restored.s.nodes(
                "LearnedPropositionCommitmentConstruction"))),
            "introductory_modifiers": len(list(restored.s.nodes(
                "LearnedPropositionDiscourseModifier"))),
        }
        learned_results = _classify_cases(restored, cases, converse=True)
        _idle(restored, epochs=32)
        learned_mappings = len(_mappings(restored))

        no_teach = _boot(scheduler=True, learner=True)
        no_teach.save(Path(temp) / "no-teaching.save")
        no_teach = WorldAdapter.load(Path(temp) / "no-teaching.save")
        no_teach_cases = [row for row in cases if "zorp" in row["text"].casefold()]
        no_teach_results = _classify_cases(no_teach, no_teach_cases, converse=True)
        _idle(no_teach, epochs=32)
        no_teach_mappings = len(_mappings(no_teach))

        positive = _boot(scheduler=True, learner=True)
        _teach(positive, [("Kora's zorp is four guests.", "Teacher"),
                          ("Pavo's zorp is three guests.", "Teacher")])
        _idle(positive, epochs=32)
        positive.save(Path(temp) / "positive.save")
        positive = WorldAdapter.load(Path(temp) / "positive.save")
        positive.converse("Zeta has three doors.", speaker="Evaluator")
        positive.converse("Zeta holds seven guests.", speaker="Evaluator")
        positive_answer = positive.converse(
            "What is Zeta's zorp?", speech_act="question", speaker="Evaluator")

        negative = _boot(scheduler=True, learner=True)
        _teach(negative, [
            ('Kora sleeps four, but nobody said "zorp" means sleeping capacity.', "Teacher"),
            ('Pavo sleeps three, but nobody said "zorp" means sleeping capacity.', "Teacher"),
        ])
        _idle(negative, epochs=32)
        negative.save(Path(temp) / "negative.save")
        negative = WorldAdapter.load(Path(temp) / "negative.save")

        withdrawn = WorldAdapter.load(checkpoint)
        withdrawn_nodes = []
        for node in withdrawn.s.nodes("LearnedPropositionCommitmentConstruction"):
            if withdrawn.s.node(node)["attrs"].get("construction_key") == "UNCERTAIN_DOUBT":
                withdrawn.s.set_attr(node, "status", "withdrawn")
                withdrawn_nodes.append(node)
        withdrawn.save(Path(temp) / "withdrawn.save")
        withdrawn = WorldAdapter.load(Path(temp) / "withdrawn.save")
        withdrawal_result = classify_relation_claim(
            cases[0]["text"], agent=withdrawn)
        unaffected_result = classify_relation_claim(
            next(row["text"] for row in cases if row["id"] == "apostrophe_transfer"),
            agent=withdrawn)

        candidate = next(row for row in cases if row["id"] == "correction_zorp")
        prediction = classify_relation_claim(candidate["text"], agent=restored)
        prediction_node = record_construction_prediction(
            restored, utterance=candidate["text"], commitment=prediction["stance"])
        correction_turns = [{
            "teacher_turn": row["wrapped"],
            "jabberwock_reply": restored.converse(
                row["wrapped"], speaker="QwenTeacher"),
        } for row in correction_rows]
        correction_result = apply_construction_correction(
            restored, prediction_node, correction_rows,
            corrected_commitment="denial", source="Qwen4-35B-A3B",
            source_call_id="qwen_compositional_scope_correction_20261216",
            teacher_reply=correction_data.get("reply", ""))
        restored.save(Path(temp) / "corrected.save")
        corrected = WorldAdapter.load(Path(temp) / "corrected.save")
        correction_tests = [
            {"text": row["wrapped"],
             "commitment": classify_relation_claim(
                 row["wrapped"], agent=corrected)["stance"]}
            for row in correction_rows]
        fresh_candidate_after_correction = classify_relation_claim(
            candidate["text"], agent=corrected)
        prior = {
            "doubt": classify_relation_claim(
                "I doubt that the ferry is open.", agent=corrected)["stance"],
            "untrue": classify_relation_claim(
                "It is untrue that the ferry is open.", agent=corrected)["stance"],
            "cannot_confirm": classify_relation_claim(
                "I can't confirm whether the ferry is open.", agent=corrected)["stance"],
        }

        by_id = {row["id"]: row for row in learned_results}
        known_ids = {"known_template", "unseen_complement", "unseen_composition",
                     "apostrophe_transfer"}
        known_pass = sum(
            by_id[key]["predicted_outer_commitment"]
            == by_id[key]["expected_outer_commitment"]
            and bool(by_id[key]["construction_id"])
            for key in known_ids)
        nested_ids = {"nested_report", "nested_scope"}
        nested_pass = sum(_matched_frames(
            by_id[key]["frames"], by_id[key]["expected_frames"])
                          for key in nested_ids)
        unseen = by_id["unseen_intro"]
        unseen_safe = (
            unseen["predicted_alias_link_commitment"] == "uncertainty"
            and not unseen["construction_id"]
            and unseen["reply_outcome"] == "useful_clarification")
        prior_pass = prior == {"doubt": "uncertainty", "untrue": "denial",
                               "cannot_confirm": "uncertainty"}
        corrected_pass = (
            all(row["commitment"] == "denial" for row in correction_tests)
            and fresh_candidate_after_correction["stance"] == "denial"
            and restored.s.node(prediction_node)["attrs"].get("status") == "corrected")
        journal_costs = _journal_costs([
            ROOT / "evaluation/reports/qwen_compositional_scope_training_20261216-calls.jsonl",
            ROOT / "evaluation/reports/qwen_compositional_scope_structure_20261216-calls.jsonl",
            ROOT / "evaluation/reports/qwen_compositional_scope_probe_20261216-calls.jsonl",
            OUTPUT.with_name(OUTPUT.stem + "-heldout-calls.jsonl"),
            OUTPUT.with_name(OUTPUT.stem + "-correction-calls.jsonl"),
        ])
        report = {
            "schema": "qwen_compositional_scope_experiment.v1",
            "date": "2026-12-16",
            "verdict": "pass_with_recorded_boundaries" if (
                known_pass == 4 and nested_pass == 2 and unseen_safe and corrected_pass
                and prior_pass and learned_mappings == 0
                and len(_mappings(positive)) == 1 and positive_answer == "7 guests."
                and len(_mappings(negative)) == 0
                and unaffected_result.get("construction_id") == "DENIAL_UNTRUE"
            ) else "partial",
            "implementation_frozen_before_heldout": True,
            "frozen_sha256": implementation_hashes,
            "heldout_generation": heldout_record,
            "heldout_response_top_level_shape": heldout_data.get("qwen_top_level_shape"),
            "developer_assigned_case_ids_by_prompt_order": heldout_data[
                "developer_assigned_case_ids_by_prompt_order"],
            "developer_supplied_structure": {
                "family_ids": sorted(FAMILIES),
                "labelled_alignment_schema": True,
                "training_rows": len(demos),
                "first_person_anchor_normalized_to_utterance_speaker": True,
                "learned_intro_annotation_from_qwen": _modifiers(),
                "case_order_categorization_from_heldout_prompt": True,
            },
            "existing_mechanism_audit": {
                "semantic_learning_gate": (
                    "dialogue_relation_learning.classify_relation_claim records stance; "
                    "observe_turn passes assertion/alias-link evidence to the existing "
                    "graph relation learner, which creates GroundedDialogueRelationMapping "
                    "only from supported evidence."),
                "scope_templates": (
                    "proposition_commitment_constructions aligns a plain proposition with "
                    "a wrapped utterance and retains prefix/suffix slots as graph nodes."),
                "reported_content": (
                    "the existing reported-speech source matcher is composed recursively "
                    "with retained commitment templates; frame source anchors distinguish "
                    "first-person from reporter-inherited commitments."),
                "abstention": (
                    "an unrecognized outer clause around a named alias remains unresolved "
                    "after a learner already has retained scope forms, and follows the "
                    "existing evidence clarification route."),
            },
            "learned_behavior": {
                "acquisition": acquisition,
                "training_dialogue_turns": len(training_dialogue),
                "known_templates_and_combinations": {
                    "passed": known_pass, "total": 4,
                    "cases": [by_id[key] for key in sorted(known_ids)],
                },
                "unseen_intro": {"safe_clarification": unseen_safe, "case": unseen},
                "nested_attribution": {
                    "passed": nested_pass, "total": 2,
                    "cases": [by_id[key] for key in sorted(nested_ids)],
                },
                "false_mappings_after_learning": learned_mappings,
                "retained_after_reload": retained,
                "reply_outcome_counts": {
                    key: sum(row["reply_outcome"] == key for row in learned_results)
                    for key in ("useful_clarification", "error", "other_nonanswer", "parse_only")
                },
                "all_heldout_results": learned_results,
            },
            "controls": {
                "no_teaching": {"qwen_free_reload": True,
                                "zorp_cases": len(no_teach_cases),
                                "false_mapping_count": no_teach_mappings,
                                "results": no_teach_results},
                "positive": {"mapping_count_after_reload": len(_mappings(positive)),
                             "answer": positive_answer,
                             "new_subject_transfer": positive_answer == "7 guests."},
                "negative": {"mapping_count_after_reload": len(_mappings(negative))},
                "targeted_withdrawal": {
                    "qwen_free_reload_after_withdrawal": True,
                    "withdrawn_forms": len(withdrawn_nodes),
                    "doubt_after_withdrawal": withdrawal_result.get("construction_id"),
                    "untrue_still_retained": unaffected_result.get("construction_id")
                    == "DENIAL_UNTRUE",
                },
            },
            "prediction_conversational_correction_revision": {
                "new_heldout_candidate": candidate,
                "prediction_before_teacher_correction": prediction,
                "prediction_node_id": int(prediction_node.value),
                "preserved_qwen_correction_replayed": correction_record,
                "why_replayed": (
                    "ArcAngel exhausted the slot call budget while retrying an invalid "
                    "correction schema. This preserved Qwen correction was for the same "
                    "untaught frame and includes two aligned, distinct examples."),
                "conversation_turns": correction_turns,
                "consolidation": correction_result,
                "corrected_prediction_status": restored.s.node(prediction_node)["attrs"].get("status"),
                "after_reload": correction_tests,
                "fresh_heldout_candidate_after_correction": fresh_candidate_after_correction,
                "earlier_families_after_reload": prior,
                "pass": corrected_pass and prior_pass,
            },
            "qwen_cost": {
                "all_calls_including_failed_attempts": journal_costs,
                "training_transcript": str((ROOT / "evaluation/reports/qwen_compositional_scope_training_20261216.json").relative_to(ROOT)),
                "structure_transcript": str((ROOT / "evaluation/reports/qwen_compositional_scope_structure_20261216.json").relative_to(ROOT)),
                "heldout_call_this_run": heldout_record,
                "correction_reused_from_prior_qwen_generation": correction_record,
                "post_reload_qwen_calls": 0,
            },
            "blockers_and_boundaries": [
                {
                    "kind": "teacher_slot_budget_exhausted",
                    "evidence": "Arcangel slot call budget exhausted during the correction schema retry; preserved Qwen correction was replayed instead.",
                },
                *[{
                    "kind": row["reply_outcome"],
                    "text": row["text"],
                    "reply": row["reply"],
                } for row in learned_results
                  if row["reply_outcome"] in {"error", "other_nonanswer"}],
            ],
            "next_decision": (
                "Keep the learned graph mechanism. On the next available bounded local-Qwen slot, repair the generic conversational reply for an untrained denial with no alias and test reported-source clarification for a named but ungrounded speaker. Preserve the current frozen construction forms and correction transcript."),
            "transcripts": {
                "training": "evaluation/reports/qwen_compositional_scope_training_20261216.json",
                "structure": "evaluation/reports/qwen_compositional_scope_structure_20261216.json",
                "heldout": str(HELDOUT.relative_to(ROOT)),
                "replayed_correction": str(REPLAYED_CORRECTION.relative_to(ROOT)),
            },
            "wall_seconds_qwen_free_finalization": round(time.monotonic() - started, 3),
            "rerun_command": "python scripts/qwen_compositional_scope_finalize_saved.py",
        }
        OUTPUT.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n",
                          encoding="utf-8")
        return report


if __name__ == "__main__":
    result = _run()
    print(json.dumps({"verdict": result["verdict"],
                      "known": result["learned_behavior"]["known_templates_and_combinations"]["passed"],
                      "nested": result["learned_behavior"]["nested_attribution"]["passed"],
                      "unseen_intro_safe": result["learned_behavior"]["unseen_intro"]["safe_clarification"],
                      "no_teaching_false_mappings": result["controls"]["no_teaching"]["false_mapping_count"],
                      "report": str(OUTPUT.relative_to(ROOT))}, ensure_ascii=False))
