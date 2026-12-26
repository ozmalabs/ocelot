#!/usr/bin/env python3
"""Validate and adopt the bounded orchard paraphrase lesson on an isolated copy."""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
import time
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "runners/dsl/python"), str(ROOT)]
from domains.dialogue_relation_learning import (  # noqa: E402
    _NATURAL_QUOTED_SELF_REPAIR,
)
from domains.proposition_commitment_constructions import (  # noqa: E402
    _POSSESSIVE_BINDINGS, _PRONOUN_BINDINGS, _PRONOUN_SURFACES,
    acquire_quoted_repair_construction, apply_construction_correction,
)
from substrate.world_adapter import WorldAdapter  # noqa: E402

PREDICTION_REPORT = (
    ROOT / "evaluation/reports/qwen_persistent_orchard_paraphrase_20261217-prediction.json")
PREDICTED_CHECKPOINT = (
    ROOT / "evaluation/reports/qwen_persistent_orchard_paraphrase_20261217-predicted.save")
OBSERVED_SOURCES = {"tessa", "hugo", "maren"}
OBSERVED_CONTENT_TERMS = ("north store", "cooling unit")


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _tokens(text: str) -> list[str]:
    normalized = str(text or "").replace("’", "'").replace("‘", "'")
    return [token.casefold() for token in
            re.findall(r"[\w'-]+", normalized, flags=re.UNICODE)]


def _json_object(response: str) -> dict:
    start = response.find("{")
    if start < 0:
        raise ValueError("Qwen response contains no JSON object")
    value, _ = json.JSONDecoder().raw_decode(response, start)
    if not isinstance(value, dict):
        raise ValueError("Qwen response root must be an object")
    return value


def validate_lesson(record: dict) -> tuple[dict, dict[str, list[dict]]]:
    data = _json_object(str(record.get("response") or ""))
    if not isinstance(data.get("analysis"), dict):
        raise ValueError("teacher lesson lacks analysis")
    if not isinstance(data.get("limits"), list) or not data["limits"]:
        raise ValueError("teacher lesson lacks limits")

    possessive = data.get("possessive_certainty")
    if not isinstance(possessive, dict):
        raise ValueError("teacher lesson lacks possessive_certainty")
    if possessive.get("construction") != "POSSESSIVE_CERTAINTY":
        raise ValueError("possessive lesson has wrong construction key")
    if str(possessive.get("commitment") or "").casefold() != "belief":
        raise ValueError("possessive lesson must correct commitment to belief")
    binding = str(possessive.get("source_binding") or "")
    if binding not in _POSSESSIVE_BINDINGS:
        raise ValueError("possessive lesson has wrong source binding")
    possessive_examples = possessive.get("examples")
    if not isinstance(possessive_examples, list) or len(possessive_examples) < 2:
        raise ValueError("possessive lesson needs two contrastive examples")
    possessive_rows = []
    for row in possessive_examples:
        if not isinstance(row, dict):
            raise ValueError("possessive example must be an object")
        source = str(row.get("source") or "").strip()
        proposition = str(row.get("proposition") or "").strip()
        wrapped = str(row.get("wrapped") or "").strip()
        context = str(row.get("context_before") or "").strip()
        if not source or not proposition or not wrapped or not context:
            raise ValueError("possessive example incomplete")
        if source.casefold() in OBSERVED_SOURCES:
            raise ValueError("possessive example reuses an observed participant")
        if any(term in wrapped.casefold() for term in OBSERVED_CONTENT_TERMS):
            raise ValueError("possessive example reuses observed content")
        if wrapped.casefold().count(proposition.casefold()) != 1:
            raise ValueError("possessive wrapped must contain proposition once")
        start = wrapped.casefold().index(proposition.casefold())
        prefix = wrapped[:start]
        prefix_tokens = _tokens(prefix)
        if not prefix_tokens or prefix_tokens[0] != (
                source.casefold().replace("’", "'") + "'s"):
            raise ValueError("possessive wrapped must bind the source possessive")
        if prefix_tokens[1:] != ["pretty", "sure"]:
            raise ValueError("possessive wrapped must use the observed pretty-sure operator")
        possessive_rows.append({
            "construction": "POSSESSIVE_CERTAINTY",
            "proposition": proposition,
            "assertion": proposition,
            "wrapped": wrapped,
            "commitment": "belief",
            "source": source,
            "source_binding": binding,
            "semantic_effect": {
                "family": "certainty",
                "operator": "pretty_sure",
                "holder_binding": binding,
                "source_binding": binding,
            },
            "explanation": str(row.get("explanation") or ""),
            "context_before": context,
        })
    if len({row["source"].casefold() for row in possessive_rows}) < 2:
        raise ValueError("possessive examples need two distinct sources")
    if len({" ".join(_tokens(row["proposition"])) for row in possessive_rows}) < 2:
        raise ValueError("possessive examples need two distinct propositions")
    contrast = possessive.get("explicit_holder_contrast")
    if (not isinstance(contrast, dict)
            or not str(contrast.get("source") or "").strip()
            or not str(contrast.get("wrapped") or "").strip()):
        raise ValueError("possessive lesson lacks explicit holder contrast")
    uncertainty = possessive.get("uncertainty_control")
    if (not isinstance(uncertainty, dict)
            or str(uncertainty.get("expected_commitment") or "").casefold()
            in {"", "belief"}
            or not str(uncertainty.get("wrapped") or "").strip()):
        raise ValueError("possessive lesson lacks uncertainty negative control")

    pronoun = data.get("pronoun_source_binding")
    if not isinstance(pronoun, dict):
        raise ValueError("teacher lesson lacks pronoun_source_binding")
    if pronoun.get("construction") != "PRONOUN_INHERITED_REPORT":
        raise ValueError("pronoun lesson has wrong construction key")
    if str(pronoun.get("commitment") or "").casefold() != "reported_speech":
        raise ValueError("pronoun lesson must correct commitment to reported_speech")
    pronoun_binding = str(pronoun.get("source_binding") or "")
    if pronoun_binding not in _PRONOUN_BINDINGS:
        raise ValueError("pronoun lesson has wrong source binding")
    pronoun_examples = pronoun.get("examples")
    if not isinstance(pronoun_examples, list) or len(pronoun_examples) < 2:
        raise ValueError("pronoun lesson needs two contrastive examples")
    pronoun_rows = []
    for row in pronoun_examples:
        if not isinstance(row, dict):
            raise ValueError("pronoun example must be an object")
        source = str(row.get("source") or "").strip()
        assertion = str(row.get("assertion") or "").strip()
        wrapped = str(row.get("wrapped") or "").strip()
        context = str(row.get("context_before") or "").strip()
        if not source or not assertion or not wrapped or not context:
            raise ValueError("pronoun example incomplete")
        if source.casefold() in OBSERVED_SOURCES:
            raise ValueError("pronoun example reuses an observed participant")
        if source.casefold() not in context.casefold():
            raise ValueError("pronoun example context does not name its source")
        if wrapped.casefold().count(assertion.casefold()) != 1:
            raise ValueError("pronoun wrapped must contain its assertion once")
        start = wrapped.casefold().index(assertion.casefold())
        prefix_tokens = _tokens(wrapped[:start])
        if (len(prefix_tokens) < 2 or prefix_tokens[0] not in _PRONOUN_SURFACES
                or prefix_tokens[1] != "says"):
            raise ValueError("pronoun example must show pronoun + says without a name")
        if source.casefold() in prefix_tokens:
            raise ValueError("pronoun example must omit the source name from its prefix")
        pronoun_rows.append({
            "construction": "PRONOUN_INHERITED_REPORT",
            "proposition": assertion,
            "assertion": assertion,
            "wrapped": wrapped,
            "commitment": "reported_speech",
            "source": source,
            "source_binding": pronoun_binding,
            "semantic_effect": {
                "scope_operation": "reported_speech",
                "source_binding": pronoun_binding,
            },
            "explanation": str(row.get("explanation") or ""),
            "context_before": context,
        })
    if len({row["source"].casefold() for row in pronoun_rows}) < 2:
        raise ValueError("pronoun examples need two distinct sources")
    if len({" ".join(_tokens(row["proposition"])) for row in pronoun_rows}) < 2:
        raise ValueError("pronoun examples need two distinct assertions")
    explicit = pronoun.get("explicit_source_contrast")
    if (not isinstance(explicit, dict)
            or not str(explicit.get("source") or "").strip()
            or str(explicit.get("source") or "").strip().casefold()
            not in str(explicit.get("wrapped") or "").casefold()):
        raise ValueError("pronoun lesson lacks explicit different-source contrast")
    non_report = pronoun.get("non_report_control")
    if (not isinstance(non_report, dict) or non_report.get("source") is not None
            or not str(non_report.get("wrapped") or "").strip()):
        raise ValueError("pronoun lesson lacks non-report negative control")

    quoted = data.get("quoted_repair")
    if not isinstance(quoted, dict):
        raise ValueError("teacher lesson lacks quoted_repair")
    if quoted.get("construction") != "QUOTED_SAME_SPEAKER_REPAIR":
        raise ValueError("quoted repair lesson has wrong construction key")
    quoted_examples = quoted.get("examples")
    if not isinstance(quoted_examples, list) or len(quoted_examples) < 2:
        raise ValueError("quoted repair lesson needs two contrastive examples")
    quoted_rows = []
    for row in quoted_examples:
        if not isinstance(row, dict):
            raise ValueError("quoted repair example must be an object")
        prior = str(row.get("prior_quote") or "").strip()
        repair = str(row.get("repair_utterance") or "").strip()
        revised = str(row.get("revised_claim") or "").strip()
        alignment = str(row.get("alignment") or "")
        if not prior or not repair or not revised:
            raise ValueError("quoted repair example incomplete")
        if alignment != "unique_same_speaker_quoted_antecedent":
            raise ValueError("quoted repair example has wrong alignment")
        match = _NATURAL_QUOTED_SELF_REPAIR.search(repair)
        if match is None:
            raise ValueError("quoted repair example lacks the natural quoted form")
        matched_prior = match.group("prior").strip(" \t\r\n.,;:!?\"'“”‘’")
        if matched_prior.replace("’", "'").casefold() != (
                prior.strip(" \t\r\n.,;:!?\"'“”‘’").replace("’", "'").casefold()):
            raise ValueError("quoted repair prior quote does not match its wrapper")
        matched_revised = match.group("revised")
        revised_tokens = {token for token in _tokens(revised)
                          if len(token) > 2 and token not in {
                              "the", "and", "should", "that", "this"}}
        revised_group_tokens = {token for token in _tokens(matched_revised)
                                if len(token) > 2 and token not in {
                                    "the", "and", "should", "that", "this"}}
        if len(revised_tokens & revised_group_tokens) < 2:
            raise ValueError("quoted repair revised claim does not match its wrapper")
        if revised.casefold() == prior.casefold():
            raise ValueError("quoted repair revised claim must differ from prior")
        quoted_rows.append({
            "construction": "QUOTED_SAME_SPEAKER_REPAIR",
            "prior_quote": prior,
            "repair_utterance": repair,
            "revised_claim": revised,
            "alignment": alignment,
            "explanation": str(row.get("explanation") or ""),
        })
    if len({row["prior_quote"].casefold() for row in quoted_rows}) < 2:
        raise ValueError("quoted repair examples need distinct prior quotes")
    if len({row["revised_claim"].casefold() for row in quoted_rows}) < 2:
        raise ValueError("quoted repair examples need distinct revised claims")
    ambiguous = quoted.get("ambiguous_quote_control")
    if (not isinstance(ambiguous, dict)
            or len(ambiguous.get("earlier_utterances") or []) < 2
            or _NATURAL_QUOTED_SELF_REPAIR.search(
                str(ambiguous.get("repair_utterance") or "")) is None
            or "abstain" not in str(ambiguous.get("expected") or "").casefold()):
        raise ValueError("quoted repair lesson lacks ambiguous-quote abstention control")
    different = quoted.get("different_speaker_quote_control")
    if (not isinstance(different, dict)
            or not str(different.get("earlier_speaker") or "").strip()
            or not str(different.get("repair_speaker") or "").strip()
            or str(different.get("earlier_speaker")).casefold()
            == str(different.get("repair_speaker")).casefold()
            or _NATURAL_QUOTED_SELF_REPAIR.search(
                str(different.get("repair_utterance") or "")) is None
            or "abstain" not in str(different.get("expected") or "").casefold()):
        raise ValueError("quoted repair lesson lacks different-speaker abstention control")
    return data, {
        "possessive": possessive_rows,
        "pronoun": pronoun_rows,
        "quoted": quoted_rows,
    }


def _predictions(agent) -> dict[str, Any]:
    rows = {}
    for node in agent.s.nodes("PropositionConstructionPrediction"):
        attrs = agent.s.node(node)["attrs"]
        scope = attrs.get("prediction_scope")
        if scope:
            rows[scope] = {"node_id": int(node.value), "attrs": attrs}
    return rows


def run(teacher_path: Path, checkpoint_in: Path, checkpoint_out: Path,
        report_out: Path, prediction_report_path: Path = PREDICTION_REPORT) -> dict:
    for path in (checkpoint_out, report_out):
        if path.exists():
            raise FileExistsError(path)
    started = time.monotonic()
    teacher = json.loads(teacher_path.read_text())
    prediction_report = json.loads(prediction_report_path.read_text())
    data, rows = validate_lesson(teacher)
    agent = WorldAdapter.load(checkpoint_in)
    agent.s.set_attr(agent.agent, "local_qwen_teacher_enabled", 0)
    rules_before = len(agent.inner.export_rules())
    predictions = _predictions(agent)
    if set(predictions) != {
            "possessive_certainty", "pronoun_source_binding",
            "quoted_same_speaker_repair"}:
        raise ValueError("predicted checkpoint lacks the three logged predictions")
    observed_ids = prediction_report.get("prediction_message_ids") or {}
    for name in ("turn1", "turn4", "turn6"):
        match = next((m for m in agent.s.nodes("Message")
                      if observed_ids.get(name) is not None
                      and int(m.value) == int(observed_ids[name])), None)
        if match is None or not agent.s.has_node(match):
            raise ValueError(f"observed prediction message {name} is absent")
    for row in rows["possessive"]:
        row["experience_message_ids"] = [int(observed_ids["turn1"])]
    for row in rows["pronoun"]:
        row["experience_message_ids"] = [int(observed_ids["turn1"])]
    for row in rows["quoted"]:
        row["experience_message_ids"] = [int(observed_ids["turn4"]),
                                         int(observed_ids["turn6"])]
    source_call_id = f"orchard-paraphrase:{teacher_path.stem}"

    possessive_prediction = next(
        node for node in agent.s.nodes("PropositionConstructionPrediction")
        if int(node.value) == predictions["possessive_certainty"]["node_id"])
    pronoun_prediction = next(
        node for node in agent.s.nodes("PropositionConstructionPrediction")
        if int(node.value) == predictions["pronoun_source_binding"]["node_id"])
    quote_prediction = next(
        node for node in agent.s.nodes("PropositionConstructionPrediction")
        if int(node.value) == predictions["quoted_same_speaker_repair"]["node_id"])

    possessive_acquisition = apply_construction_correction(
        agent, possessive_prediction, rows["possessive"],
        corrected_commitment="belief", source="Qwen4-35B-A3B",
        source_call_id=source_call_id,
        teacher_reply=str(teacher.get("response") or ""))
    pronoun_acquisition = apply_construction_correction(
        agent, pronoun_prediction, rows["pronoun"],
        corrected_commitment="reported_speech", source="Qwen4-35B-A3B",
        source_call_id=source_call_id,
        teacher_reply=str(teacher.get("response") or ""))
    quote_acquisition = acquire_quoted_repair_construction(
        agent, rows["quoted"], source="Qwen4-35B-A3B",
        source_call_id=source_call_id,
        teacher_reply=str(teacher.get("response") or ""),
        prediction=quote_prediction)
    # The prediction probe is a logging session, not part of the trained
    # dialogue. Drop its reply plans so a later session cannot continue them
    # as an unrelated clarification; keep prediction + demonstration evidence.
    prediction_ids = {int(observed_ids[name])
                      for name in ("turn1", "turn4", "turn6")}
    stripped_plans = 0
    for node_type in ("DialogueRelationClarificationPlan",
                      "DialogueRelationLearningReplyPlan"):
        for node in list(agent.s.nodes(node_type)):
            if int(agent.s.node(node)["attrs"].get(
                    "source_message_id", -1)) in prediction_ids:
                agent.s.remove_node(node)
                stripped_plans += 1
    agent.save(checkpoint_out)

    resumed = WorldAdapter.load(checkpoint_out)
    resumed.s.set_attr(resumed.agent, "local_qwen_teacher_enabled", 0)
    rules_after = len(resumed.inner.export_rules())
    new_constructions = []
    for node in resumed.s.nodes("LearnedPropositionCommitmentConstruction"):
        attrs = resumed.s.node(node)["attrs"]
        if attrs.get("source_call_id") == source_call_id:
            new_constructions.append({"node_id": int(node.value), **attrs})
    quote_constructions = [
        {"node_id": int(node.value), **resumed.s.node(node)["attrs"]}
        for node in resumed.s.nodes("LearnedQuotedRepairConstruction")
        if resumed.s.node(node)["attrs"].get("source_call_id") == source_call_id]
    predictions_after = {
        scope: {"node_id": row["node_id"],
                **resumed.s.node(next(
                    node for node in resumed.s.nodes(
                        "PropositionConstructionPrediction")
                    if int(node.value) == row["node_id"]))["attrs"]}
        for scope, row in _predictions(resumed).items()
        if scope in predictions
    }
    report = {
        "schema": "qwen_persistent_orchard_paraphrase_training.v1",
        "status": "completed",
        "teacher_response": str(teacher_path),
        "teacher_response_sha256": sha(teacher_path),
        "teacher_tokens": {
            "prompt": teacher.get("prompt_tokens"),
            "completion": teacher.get("completion_tokens"),
        },
        "teacher_elapsed_seconds": teacher.get("elapsed_seconds"),
        "teacher_finish_reason": teacher.get("finish_reason"),
        "teacher_lesson_analysis": data.get("analysis"),
        "teacher_contrasts": {
            "possessive_holder": data["possessive_certainty"].get(
                "explicit_holder_contrast"),
            "possessive_uncertainty": data["possessive_certainty"].get(
                "uncertainty_control"),
            "pronoun_explicit_source": data["pronoun_source_binding"].get(
                "explicit_source_contrast"),
            "pronoun_non_report": data["pronoun_source_binding"].get(
                "non_report_control"),
            "quoted_ambiguous": data["quoted_repair"].get(
                "ambiguous_quote_control"),
            "quoted_different_speaker": data["quoted_repair"].get(
                "different_speaker_quote_control"),
        },
        "prediction_report": str(prediction_report_path),
        "prediction_report_sha256": sha(prediction_report_path),
        "input_checkpoint": str(checkpoint_in),
        "input_checkpoint_sha256": sha(checkpoint_in),
        "output_checkpoint": str(checkpoint_out),
        "output_checkpoint_sha256": sha(checkpoint_out),
        "pre_teaching_predictions": predictions,
        "predictions_after_adoption": predictions_after,
        "acquisition": {
            "possessive": possessive_acquisition,
            "pronoun": pronoun_acquisition,
            "quoted_repair": quote_acquisition,
        },
        "prediction_probe_plans_removed": stripped_plans,
        "new_constructions_after_reload": new_constructions,
        "new_quoted_repair_constructions_after_reload": quote_constructions,
        "rules_before": rules_before,
        "rules_after_reload": rules_after,
        "full_rule_reload_pass": rules_before == rules_after,
        "elapsed_seconds": round(time.monotonic() - started, 3),
        "interpretation_limit": (
            "Qwen examples are teacher proposals. Adoption is graph-local and "
            "independent transfer must be verified Qwen-free after reload."),
    }
    report_out.parent.mkdir(parents=True, exist_ok=True)
    report_out.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n")
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--teacher-response", type=Path, required=True)
    parser.add_argument("--checkpoint-in", type=Path, default=PREDICTED_CHECKPOINT)
    parser.add_argument("--checkpoint-out", type=Path, required=True)
    parser.add_argument("--report-out", type=Path, required=True)
    parser.add_argument("--prediction-report", type=Path,
                        default=PREDICTION_REPORT)
    args = parser.parse_args()
    print(json.dumps(run(args.teacher_response, args.checkpoint_in,
                         args.checkpoint_out, args.report_out,
                         args.prediction_report), ensure_ascii=False))
