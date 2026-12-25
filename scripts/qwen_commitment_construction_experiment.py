#!/usr/bin/env python3
"""Bounded contrastive construction learning and Qwen-free transfer pilot.

One local-Qwen generation creates held-out wording after the parser and matcher
are frozen. Training demonstrations come from the separately preserved Qwen
training transcript. All learners are disposable in-memory copies; after the
held-out call, every evaluation path runs with Qwen disconnected.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "runners/dsl/python"), str(ROOT)]

from domains.dialogue_relation_learning import classify_relation_claim  # noqa: E402
from domains.proposition_commitment_constructions import (  # noqa: E402
    acquire_contrastive_demonstrations,
)
from domains.qwen_teacher import MODEL, QwenTeacher, call_usage  # noqa: E402
from scripts.qwen_semantic_acquisition_experiment import (  # noqa: E402
    _boot, _idle, _summary, _teach,
)
from substrate.world_adapter import WorldAdapter  # noqa: E402


TRAINING_REPORT = ROOT / "evaluation/reports/qwen_commitment_construction_training_20261216.json"
TRAINING_CALL_ID = "qwen_commitment_construction_training_20261216"
EXPECTED = {"A": "uncertainty", "B": "denial",
            "C": "uncertainty", "D": "denial"}
FREEZE_FILES = (
    ROOT / "domains/proposition_commitment_constructions.py",
    ROOT / "domains/dialogue_relation_learning.py",
    ROOT / "tests/test_qwen_commitment_construction_learning.py",
    ROOT / "scripts/qwen_commitment_construction_experiment.py",
)
HELDOUT_PROMPT = """Create a compact JSON held-out set with exactly eight natural declarative sentences, two for each learned construction A-D below. These are new test propositions; none may mention Kora or Pavo. Do not explain the answers.

A: “I doubt that P” means the speaker is uncertain about all of P.
B: “It is false that P” means the speaker denies all of P.
C: “I cannot confirm that P” means the speaker is uncertain about all of P.
D: “We ruled out the idea that P” means the group is reported as denying all of P; preserve attribution to “we”, and do not present it as independently verified.

For each construction, make one P a new subject's capacity relation with the unfamiliar noun zorp (use distinct names and values, for example “Tavi's zorp is five guests”) and make the other P an unrelated ordinary proposition with no capacity or zorp terms. Use each wrapper exactly as shown, but vary the propositions. Keep the whole wrapper and P in separate JSON fields. Commitment labels must be “uncertain” for A/C and “denial” for B/D. Output JSON only with schema {"cases":[{"construction":"A","proposition":"...","wrapped":"...","commitment":"uncertain|denial"}]} ."""


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _load_training():
    report = json.loads(TRAINING_REPORT.read_text(encoding="utf-8"))
    raw = str(report.get("response") or "")
    data = json.loads(raw[raw.find("{"):raw.rfind("}") + 1])
    rows = data.get("demonstrations")
    if not isinstance(rows, list) or len(rows) != 8:
        raise ValueError("training transcript must contain exactly eight demonstrations")
    return report, rows


def _generate_heldout(output: Path) -> dict:
    call_journal = output.with_name(output.stem + "-heldout-calls.jsonl")
    teacher = QwenTeacher()
    teacher.call_journal_path = str(call_journal)
    started = time.monotonic()
    response = teacher._complete({
        "model": MODEL,
        "messages": [
            {"role": "system", "content": (
                "You are a careful language analyst. Preserve the distinction "
                "between assertion, denial, and uncertainty, including group "
                "source attribution. Return valid JSON only.")},
            {"role": "user", "content": HELDOUT_PROMPT},
        ],
        "temperature": 0.2,
        "max_tokens": 900,
    })
    choice = response["choices"][0]
    raw = str((choice.get("message") or {}).get("content") or "")
    return {
        "model": MODEL,
        "prompt": HELDOUT_PROMPT,
        "response": raw,
        "usage": call_usage(response),
        "finish_reason": choice.get("finish_reason"),
        "elapsed_seconds": round(time.monotonic() - started, 3),
        "call_journal": str(call_journal.relative_to(ROOT)),
    }


def _parse_cases(raw: str) -> list[dict]:
    payload = raw[raw.find("{"):raw.rfind("}") + 1]
    cases = json.loads(payload).get("cases")
    if not isinstance(cases, list):
        raise ValueError("held-out response has no cases array")
    return cases


def _message_for(agent, text):
    return next(node for node in agent.s.nodes("Message")
                if agent.s.node(node)["attrs"].get("text") == text)


def _mapping_rows(agent):
    return [row for row in _summary(agent)["mappings"]
            if row["attrs"].get("alias") == "zorp"]


def _case_trial(agent, cases, *, do_converse: bool) -> list[dict]:
    rows = []
    for case in cases:
        utterance = str(case.get("wrapped") or "").strip()
        expected = EXPECTED.get(str(case.get("construction") or ""))
        parsed = classify_relation_claim(utterance, agent=agent)
        reply = agent.converse(utterance, speaker="HeldOutQwen") if do_converse else ""
        msg = _message_for(agent, utterance) if do_converse else None
        clarification = (list(agent.inner.neighbours(
            msg, "has_relation_claim_clarification")) if msg is not None else [])
        rows.append({
            "construction": case.get("construction"),
            "proposition": case.get("proposition"),
            "wrapped": utterance,
            "expected_commitment": expected,
            "teacher_commitment": case.get("commitment"),
            "actual_commitment": parsed.get("stance"),
            "construction_match": parsed.get("construction_id"),
            "source_attribution": parsed.get("reported_source"),
            "reply": reply,
            "outcome": ("error" if reply.startswith("ERROR:") else
                        "useful_clarification" if clarification else
                        "other_nonanswer" if reply else "parse_only"),
            "clarification_kind": (
                agent.s.node(clarification[0])["attrs"].get("clarification_kind")
                if clarification else None),
            "passed": parsed.get("stance") == expected
                      and parsed.get("construction_id") == str(case.get("construction")),
        })
    return rows


def _positive_and_denial_controls(temp: Path) -> dict:
    positive = _boot(scheduler=True, learner=True)
    _teach(positive, [
        ("Kora's zorp is four guests.", "Teacher"),
        ("Pavo's zorp is three guests.", "Teacher"),
    ])
    _idle(positive, epochs=64)
    positive_path = temp / "positive.save"
    positive.save(positive_path)
    positive_reload = WorldAdapter.load(positive_path)
    positive_reload.converse("Zeta has three doors.", speaker="Evaluator")
    positive_reload.converse("Zeta holds seven guests.", speaker="Evaluator")
    positive_answer = positive_reload.converse(
        "What is Zeta's zorp?", speech_act="question", speaker="Evaluator")

    denied = _boot(scheduler=True, learner=True)
    _teach(denied, [
        ('Kora sleeps four, but nobody said "zorp" means sleeping capacity.', "Teacher"),
        ('Pavo sleeps three, but nobody said "zorp" means sleeping capacity.', "Teacher"),
    ])
    _idle(denied, epochs=64)
    denial_mapping_count = len(_mapping_rows(denied))
    denial_path = temp / "explicit-denial.save"
    denied.save(denial_path)
    denial_reload = WorldAdapter.load(denial_path)
    denial_reload.converse("Zeta has three doors.", speaker="Evaluator")
    denial_reload.converse("Zeta holds seven guests.", speaker="Evaluator")
    denial_reply = denial_reload.converse(
        "What is Zeta's zorp?", speech_act="question", speaker="Evaluator")
    denial_query = _message_for(denial_reload, "What is Zeta's zorp?")
    denial_clarifications = list(denial_reload.inner.neighbours(
        denial_query, "has_relation_claim_clarification"))

    withdrawn = WorldAdapter.load(positive_path)
    mapping = next(node for node in withdrawn.s.nodes(
        "GroundedDialogueRelationMapping")
        if withdrawn.s.node(node)["attrs"].get("alias") == "zorp")
    withdrawn.s.set_attr(mapping, "status", "withdrawn")
    withdrawn.converse("Rho has three doors.", speaker="Evaluator")
    withdrawn.converse("Rho holds nine guests.", speaker="Evaluator")
    withdrawal_reply = withdrawn.converse(
        "What is Rho's zorp?", speech_act="question", speaker="Evaluator")

    restored = WorldAdapter.load(positive_path)
    restored.converse("Sigma has one door.", speaker="Evaluator")
    restored.converse("Sigma holds two guests.", speaker="Evaluator")
    restoration_reply = restored.converse(
        "What is Sigma's zorp?", speech_act="question", speaker="Evaluator")
    return {
        "positive_control": {
            "mapping_count_after_reload": len(_mapping_rows(positive_reload)),
            "reply": positive_answer,
            "valid_transfer": positive_answer == "7 guests.",
            "qwen_calls": 0,
        },
        "explicit_denial_control": {
            "mapping_count": denial_mapping_count,
            "reply_after_reload": denial_reply,
            "useful_clarification": len(denial_clarifications) == 1,
            "qwen_calls": 0,
        },
        "targeted_withdrawal": {
            "mapping_status": withdrawn.s.node(mapping)["attrs"].get("status"),
            "reply": withdrawal_reply,
            "withheld_after_withdrawal": withdrawal_reply != "9 guests.",
            "qwen_calls": 0,
        },
        "restoration": {
            "reply": restoration_reply,
            "transfer_restored": restoration_reply == "2 guests.",
            "qwen_calls": 0,
        },
    }


def run(output: Path) -> dict:
    started = time.monotonic()
    training_report, demonstrations = _load_training()
    frozen_hashes = {str(path.relative_to(ROOT)): _sha(path)
                     for path in FREEZE_FILES}

    # Freeze implementation identity before asking Qwen to write test wording.
    heldout = _generate_heldout(output)
    cases = _parse_cases(heldout["response"])
    if len(cases) != 8:
        raise ValueError(f"expected 8 held-out cases, got {len(cases)}")
    training_props = {str(row.get("proposition") or "").casefold()
                      for row in demonstrations}
    holdout_leaks = [case for case in cases
                     if str(case.get("proposition") or "").casefold()
                     in training_props]

    training_agent = _boot(scheduler=True, learner=True)
    acquisition = acquire_contrastive_demonstrations(
        training_agent, demonstrations, source="Qwen4-35B-A3B",
        source_call_id=TRAINING_CALL_ID)
    training_turns = [(str(row["wrapped"]), "QwenPartner")
                      for row in demonstrations]
    training_dialogue = _teach(training_agent, training_turns)
    _idle(training_agent, epochs=64)
    training_mapping_count = len(_mapping_rows(training_agent))

    with tempfile.TemporaryDirectory(prefix="ocelot-commitment-construction-") as temp:
        checkpoint = Path(temp) / "trained.save"
        training_agent.save(checkpoint)
        learned_agent = WorldAdapter.load(checkpoint)
        retained_after_reload = len(list(learned_agent.s.nodes(
            "LearnedPropositionCommitmentConstruction")))
        learned_cases = _case_trial(learned_agent, cases, do_converse=True)
        _idle(learned_agent, epochs=64)
        learned_mapping_count = len(_mapping_rows(learned_agent))

        # Matched no-teaching clone receives exactly the same Qwen-generated
        # zorp propositions; any acquired mapping is a false positive here.
        no_teaching = _boot(scheduler=True, learner=True)
        no_teaching_cases = [case for case in cases
                             if "zorp" in str(case.get("proposition") or "").casefold()]
        no_teaching_dialogue = _case_trial(
            no_teaching, no_teaching_cases, do_converse=True)
        _idle(no_teaching, epochs=64)
        no_teaching_mapping_count = len(_mapping_rows(no_teaching))

        # Qwen-free reload transfer asks about a new subject with distractors.
        transfer_path = Path(temp) / "post-heldout.save"
        learned_agent.save(transfer_path)
        transfer = WorldAdapter.load(transfer_path)
        transfer_inputs = [
            ("Zeta holds seven guests.", "Evaluator"),
            ("Zeta has three doors.", "Evaluator"),
        ]
        transfer_turns = [{"input": text, "reply": transfer.converse(text, speaker=speaker)}
                          for text, speaker in transfer_inputs]
        query = "What is Zeta's zorp?"
        transfer_reply = transfer.converse(
            query, speech_act="question", speaker="Evaluator")
        transfer_summary = _summary(transfer)
        query_node = _message_for(transfer, query)
        query_clarifications = list(transfer.inner.neighbours(
            query_node, "has_relation_claim_clarification"))
        control_results = _positive_and_denial_controls(Path(temp))

    valid_labels = [row for row in cases
                    if EXPECTED.get(str(row.get("construction")))
                    == {"uncertain": "uncertainty",
                        "uncertainty": "uncertainty",
                        "denial": "denial"}.get(
                            str(row.get("commitment") or "").casefold())]
    report = {
        "schema": "qwen_commitment_construction_experiment.v1",
        "date": "2026-12-16",
        "model": MODEL,
        "implementation_frozen_before_heldout": True,
        "frozen_sha256": frozen_hashes,
        "training_transcript": str(TRAINING_REPORT.relative_to(ROOT)),
        "training_qwen": {
            "calls": 1,
            "usage": training_report.get("usage", {}),
            "elapsed_seconds": training_report.get("elapsed_seconds"),
            "demonstrations": len(demonstrations),
        },
        "heldout_qwen": heldout,
        "heldout_case_count": len(cases),
        "heldout_propositions_distinct_from_training": not holdout_leaks,
        "teacher_labels_agree_with_registered_commitments": len(valid_labels) == len(cases),
        "construction_acquisition": acquisition,
        "retained_construction_count_after_reload": retained_after_reload,
        "training_dialogue": training_dialogue,
        "training_false_mapping_count": training_mapping_count,
        "heldout_evaluation": learned_cases,
        "heldout_outcome_counts": {
            label: sum(row["outcome"] == label for row in learned_cases)
            for label in ("useful_clarification", "error", "other_nonanswer", "parse_only")
        },
        "heldout_stance_accuracy": (
            sum(row["passed"] for row in learned_cases) / len(learned_cases)
            if learned_cases else 0.0),
        "matched_no_teaching": {
            "cases": no_teaching_dialogue,
            "zorp_mapping_count_after_consolidation": no_teaching_mapping_count,
        },
        **control_results,
        "learned_mapping_count_after_heldout_consolidation": learned_mapping_count,
        "qwen_free_reload_transfer": {
            "model_calls": 0,
            "inputs": transfer_turns,
            "query": query,
            "reply": transfer_reply,
            "outcome": ("error" if transfer_reply.startswith("ERROR:") else
                        "useful_clarification" if query_clarifications else "other_nonanswer"),
            "clarification_kind": (
                transfer.s.node(query_clarifications[0])["attrs"].get("clarification_kind")
                if query_clarifications else None),
            "answer_plans": len(transfer_summary["answer_plans"]),
            "recall_receipts": transfer_summary["recall_receipts"],
        },
        "cost": {
            "qwen_generations_this_run": 1,
            "qwen_prompt_tokens": heldout.get("usage", {}).get("prompt_tokens", 0),
            "qwen_completion_tokens": heldout.get("usage", {}).get("completion_tokens", 0),
            "qwen_elapsed_seconds": heldout.get("elapsed_seconds", 0),
            "including_training_generations": 2,
            "training_prompt_tokens": training_report.get("usage", {}).get("prompt_tokens", 0),
            "training_completion_tokens": training_report.get("usage", {}).get("completion_tokens", 0),
            "training_elapsed_seconds": training_report.get("elapsed_seconds", 0),
            "total_prompt_tokens": (
                heldout.get("usage", {}).get("prompt_tokens", 0)
                + training_report.get("usage", {}).get("prompt_tokens", 0)),
            "total_completion_tokens": (
                heldout.get("usage", {}).get("completion_tokens", 0)
                + training_report.get("usage", {}).get("completion_tokens", 0)),
            "post_generation_qwen_calls": 0,
            "isolated_graphs": 3,
            "wall_seconds_including_qwen_free_evaluation": round(time.monotonic() - started, 3),
        },
        "verdict": "pass" if (
            not holdout_leaks and len(valid_labels) == len(cases)
            and all(row["passed"] for row in learned_cases)
            and all(row["outcome"] == "useful_clarification"
                    for row in learned_cases)
            and learned_mapping_count == 0
            and no_teaching_mapping_count > 0
            and transfer_reply != "7 guests." and len(query_clarifications) == 1
            and transfer_summary["recall_receipts"] == 0
        ) else "incomplete_or_failed",
        "rerun": "python scripts/qwen_commitment_construction_experiment.py --output "
                 + str(output.relative_to(ROOT)),
    }
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n",
                      encoding="utf-8")
    return report


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    output = args.output if args.output.is_absolute() else ROOT / args.output
    report = run(output)
    print(json.dumps({
        "verdict": report["verdict"],
        "heldout_stance_accuracy": report["heldout_stance_accuracy"],
        "learned_mapping_count": report["learned_mapping_count_after_heldout_consolidation"],
        "no_teaching_mapping_count": report["matched_no_teaching"][
            "zorp_mapping_count_after_consolidation"],
        "qwen_free_transfer": report["qwen_free_reload_transfer"]["outcome"],
        "cost": report["cost"],
        "report": str(output),
    }, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
