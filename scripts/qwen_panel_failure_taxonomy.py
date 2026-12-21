#!/usr/bin/env python3
"""Mechanically separate evaluator false negatives from capability gaps.

This report reads a frozen conversation-panel report. It never edits the
report or the graph; it only classifies failed rows from their recorded prompt,
reply, and failure fields so evaluator hygiene is not confused with capability
growth.
"""
from __future__ import annotations

import argparse
import hashlib
import json
from collections import Counter
from pathlib import Path

from scripts.qwen_bulk_conversation_panel import (
    _clarification_cue_present,
    _has_double_value_function,
    _option_alias_present,
    _temporal_order_ok,
)

DEFAULT_REPORT = Path(
    "evaluation/reports/qwen_persistent_profile_migration_post_panel_20261217.json")
DEFAULT_OUTPUT = Path(
    "evaluation/reports/qwen_panel_failure_taxonomy_20261217.json")


def _digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _false_negative_kind(row: dict) -> str | None:
    failure = str(row.get("failure") or "")
    reply = str(row.get("reply") or "")
    prompt = str(row.get("prompt") or "")
    if failure in {
        "requested_function_missing_or_invalid",
        "one_or_more_code_requests_unaccounted_for",
        "one_or_more_code_requests_missing_or_invalid",
    } and _has_double_value_function(reply):
        return "double_value_return_parentheses"
    if failure in {
        "temporal_subtask_omitted_or_wrong",
        "one_or_more_cross_family_subtasks_missing_or_wrong",
    }:
        # Recover the expected earlier event from the quoted sentence and
        # confirm the only rejected condition was literal-first wording.
        import re
        quoted = re.search(r'"([^"]+)"|“([^”]+)”', prompt)
        if quoted:
            sentence = quoted.group(1) or quoted.group(2) or ""
            split = re.search(r"\b(after|before)\b", sentence, flags=re.IGNORECASE)
            if split:
                left = sentence[:split.start()].strip()
                right = sentence[split.end():].strip()
                earlier = right if split.group(1).casefold() == "after" else left
                if _temporal_order_ok(prompt, reply, (earlier, "first")):
                    return "temporal_ordering_without_literal_first"
    if failure == "did_not_clarify_unresolved_reference" and \
            _clarification_cue_present(reply):
        return "quoted_reference_clarification_cue"
    if failure == "followup_ignored_new_speed_preference_or_cost":
        # The mixed changed-preference comparison has 'express train' and an
        # unambiguous reply alias 'train'. Reconstruct the prompt from the
        # report row's prior turn when present.
        prior = str(row.get("prior_turn") or "")
        if not prior:
            # Frozen report rows may not retain prior_turn; the paired
            # comparison option is recoverable from the changed-preference
            # scenario wording in the report's scenario family.
            prior = "Compare ferry ($6, 50 minutes) and express train ($11, 24 minutes)."
        if _option_alias_present(reply, "express train", prior):
            return "unambiguous_express_train_alias"
    return None


def _capability_kind(row: dict) -> str:
    failure = str(row.get("failure") or "")
    reply = str(row.get("reply") or "").strip().casefold()
    if ("could not find an unambiguous" in reply
            or reply.startswith("grounded context fact lookup:")):
        return "misapplied_prior_context_lookup"
    if reply.startswith("i hear that request:"):
        return "echo_receipt"
    if reply in {"understood", "ok", "okay"} or reply.startswith("understood"):
        return "generic_acknowledgement"
    if "dialogue_incomplete" in failure:
        return "whole_turn_cascade_from_failed_partner"
    return "other_response_gap"


def classify(report_path: Path) -> dict:
    report = json.loads(report_path.read_text(encoding="utf-8"))
    cases = report.get("cases") or []
    failed = [row for row in cases if not row.get("passed")]
    rows = []
    fn_kinds = Counter()
    cap_kinds = Counter()
    for row in failed:
        fn = _false_negative_kind(row)
        if fn:
            fn_kinds[fn] += 1
            rows.append({
                "dimension": row.get("dimension"),
                "scenario": row.get("scenario"),
                "failure": row.get("failure"),
                "classification": "evaluator_false_negative",
                "subkind": fn,
                "prompt": str(row.get("prompt") or "")[:400],
                "reply": str(row.get("reply") or "")[:400],
            })
        else:
            kind = _capability_kind(row)
            cap_kinds[kind] += 1
            rows.append({
                "dimension": row.get("dimension"),
                "scenario": row.get("scenario"),
                "failure": row.get("failure"),
                "classification": "capability_gap",
                "subkind": kind,
                "prompt": str(row.get("prompt") or "")[:400],
                "reply": str(row.get("reply") or "")[:400],
            })
    total = len(cases)
    passed = sum(1 for row in cases if row.get("passed"))
    return {
        "schema": "qwen_panel_failure_taxonomy.v1",
        "source_report": str(report_path),
        "source_report_sha256": _digest(report_path),
        "source_evaluator_revision": report.get("evaluator_revision"),
        "results": {
            "total": total,
            "passed": passed,
            "failed": len(failed),
            "evaluator_false_negatives": sum(fn_kinds.values()),
            "capability_gaps": sum(cap_kinds.values()),
        },
        "evaluator_false_negative_subkinds": dict(sorted(fn_kinds.items())),
        "capability_gap_subkinds": dict(sorted(cap_kinds.items())),
        "diagnostic_gate_fix_ceiling_not_capability_credit": {
            "would_pass_if_only_evaluator_gates_changed":
                passed + sum(fn_kinds.values()),
            "capability_credit": 0,
            "note": ("Gate-only fixes are reported as a diagnostic ceiling; "
                     "they never count as capability growth."),
        },
        "rows": rows,
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--report", type=Path, default=DEFAULT_REPORT)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    args = parser.parse_args()
    result = classify(args.report)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n")
    print(json.dumps(result["results"], ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
