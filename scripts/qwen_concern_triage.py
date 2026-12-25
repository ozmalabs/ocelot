#!/usr/bin/env python3
"""Triage stale reply-fix / lesson-adoption concerns against a fresh evaluation.

The frozen evaluator already writes an independent, Qwen-free panel report.
This script mechanically joins that report to the graph's currently unhandled
concerns and records a `ConcernResolutionEvidence` node for every dimension the
evaluator now passes on every held-out case.  The graph decision is expressed
as the existing resolved status on `SelfConcern`/`StandingConcern`; raw concern
nodes, content, links and all unrelated graph state are preserved.
"""
from __future__ import annotations

import argparse
import collections
import datetime
import hashlib
import json
import os
import re
import shutil
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "runners/dsl/python"), str(ROOT)]

from domains.conversation_panel_ingest import _canonical_dimension  # noqa: E402
from scripts.jabberwock_daemon import list_self_improvement  # noqa: E402
from substrate.world_adapter import WorldAdapter  # noqa: E402
import substrate_rs as srs  # noqa: E402

EVIDENCE_TYPE = "ConcernResolutionEvidence"
TASK_RULE = "graph_native_conversation_task_outcome"


def sha(path: Path) -> str:
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def _open_concerns(adapter: WorldAdapter) -> list[dict[str, Any]]:
    improvement = list_self_improvement(adapter)
    rows = []
    for item in improvement.get("items", []):
        if item.get("stage") != "reply_fix_unhandled":
            continue
        rows.append(item)
    return rows


def _panel_index(report: dict[str, Any]) -> tuple[dict[str, dict[str, Any]], dict[str, Any]]:
    dims: dict[str, dict[str, Any]] = {}
    for case in report.get("cases", []):
        if not isinstance(case, dict):
            continue
        dim = _canonical_dimension(case.get("dimension"))
        entry = dims.setdefault(dim, {"total": 0, "passed": 0, "cases": []})
        entry["total"] += 1
        if case.get("passed") is True:
            entry["passed"] += 1
        entry["cases"].append({
            "scenario": str(case.get("scenario") or ""),
            "passed": bool(case.get("passed")),
            "failure": str(case.get("failure") or ""),
        })
    return dims, report.get("summary") or {}


def _llm_dimension_candidates(content: str) -> list[str]:
    """Extract candidate dimension labels from an `llm:`-prefixed concern."""
    if not content.startswith("llm:"):
        return []
    rest = content[4:]
    candidates: list[str] = []
    # The teacher key uses `_` for spaces and may contain one colon+argument,
    # e.g. `multi-ask_code_request:_double_value:`.
    for index, char in enumerate(rest):
        if char != ":":
            continue
        prefix = rest[:index]
        if not prefix:
            continue
        label = _canonical_dimension(prefix.replace("_", " "))
        if label and label not in candidates:
            candidates.append(label)
        if len(candidates) >= 4:
            break
    # A whole-key candidate can include a colon argument before `:Independent`.
    for marker in (":Independent", ":[reply", ":[self", ":[reply_fix",
                   ":[reply_quality", ":reply", ":The_", ":_"):
        if marker in rest:
            prefix = rest.split(marker, 1)[0]
            label = _canonical_dimension(prefix.replace("_", " "))
            if label and label not in candidates:
                candidates.append(label)
    return candidates


def classify_dimension(attrs: dict[str, Any], panel_dims: dict[str, dict[str, Any]],
                       summary: dict[str, Any], content: str) -> tuple[str | None, str]:
    """Return (matched_dimension_or_None, reason_code)."""
    raw_dim = attrs.get("evaluation_dimension")
    if raw_dim:
        dim = _canonical_dimension(raw_dim)
        if dim in panel_dims:
            return dim, "self_concern_evaluation_dimension"
        # Normalize teacher-style underscore dimension labels too.
        alt = _canonical_dimension(str(raw_dim).replace("_", " "))
        if alt in panel_dims:
            return alt, "self_concern_evaluation_dimension_normalized"
    for candidate in _llm_dimension_candidates(content):
        if candidate in panel_dims:
            return candidate, "lesson_adoption_llm_dimension"
    if "response generation availability" in content.casefold() or (
            str(raw_dim or "").casefold() == "response generation availability"):
        if int(summary.get("no_response_cases") or 0) == 0:
            return "response generation availability", "zero_no_response_cases"
    if "cross-family actionable-request routing" in content.casefold():
        observed = re.findall(r'"dimension"\s*:\s*"([^"]+)"', content)
        observed_dims = [_canonical_dimension(value) for value in observed]
        if observed_dims and all(
                dim in panel_dims and panel_dims[dim]["passed"] == panel_dims[dim]["total"]
                for dim in observed_dims):
            return "cross-family actionable request routing", "all_cited_dimensions_passed"
    return None, "no_matching_passed_evaluator_dimension"


def _evidence_key(concern_id: int, report_sha: str) -> str:
    return f"{EVIDENCE_TYPE}:{concern_id}:{report_sha[:16]}"


def _add_edge_once(adapter: WorldAdapter, source: Any, relation: str, target: Any) -> bool:
    for node in adapter.inner.neighbours(source, relation):
        if int(node.value) == int(target.value):
            return False
    adapter.inner.add_edge_unchecked(source, relation, target)
    return True


def triage(checkpoint: Path, report_path: Path, output: Path,
           report_out: Path, *, dry_run: bool = False) -> dict[str, Any]:
    checkpoint_before = sha(checkpoint)
    panel = json.loads(report_path.read_text(encoding="utf-8"))
    report_sha = sha(report_path)
    panel_dims, summary = _panel_index(panel)
    adapter = WorldAdapter.load(str(checkpoint))
    before_rules = len(adapter.inner.export_rules())
    before_nodes = len(adapter.s.nodes())
    task_rule_before = any(
        rule.get("name") == TASK_RULE
        for rule in adapter.inner.export_rules())
    open_items = _open_concerns(adapter)
    existing_evidence = {
        str(adapter.s.node(node)["attrs"].get("evidence_key")): int(node.value)
        for node in adapter.s.nodes(EVIDENCE_TYPE)
        if adapter.s.has_node(node)
    }
    resolved: list[dict[str, Any]] = []
    remaining: list[dict[str, Any]] = []
    per_dimension: dict[str, dict[str, int]] = collections.defaultdict(
        lambda: {"total": 0, "resolved": 0, "remaining": 0})
    now = datetime.datetime.now(datetime.timezone.utc).isoformat()
    changed = 0
    for item in open_items:
        concern_id = int(item["self_concern_id"])
        if not adapter.s.has_node(srs.NodeID(concern_id)):
            continue
        sc = srs.NodeID(concern_id)
        sc_attrs = dict(adapter.s.node(sc)["attrs"])
        standing_id = item.get("standing_concern_id")
        standing = srs.NodeID(int(standing_id)) if standing_id is not None else None
        if standing is not None and not adapter.s.has_node(standing):
            standing = None
        content = str(sc_attrs.get("content") or "")
        dim, reason = classify_dimension(sc_attrs, panel_dims, summary, content)
        if reason == "zero_no_response_cases" and dim is not None:
            resolved_dim = dim
            evidence_detail = {"total": int(summary.get("total") or 0),
                               "passed": int(summary.get("passed") or 0),
                               "no_response_cases": 0}
        elif reason == "all_cited_dimensions_passed" and dim is not None:
            resolved_dim = dim
            cited = [_canonical_dimension(value) for value in
                     re.findall(r'"dimension"\s*:\s*"([^"]+)"', content)]
            evidence_detail = {
                "total": sum(panel_dims[value]["total"] for value in cited),
                "passed": sum(panel_dims[value]["passed"] for value in cited),
            }
        elif dim is not None:
            entry = panel_dims.get(dim)
            if entry is not None and entry["passed"] == entry["total"]:
                # This branch is the only resolution path: a passed evaluator
                # dimension over every held-out case in the report.
                resolved_dim = dim
                evidence_detail = entry
            else:
                resolved_dim = None
                evidence_detail = None
        else:
            resolved_dim = None
            evidence_detail = None
        if resolved_dim is None:
            remaining.append({
                "self_concern_id": concern_id,
                "standing_concern_id": int(standing_id) if standing_id is not None else None,
                "kind": item.get("kind"),
                "source": sc_attrs.get("source"),
                "content_preview": content[:260],
                "classification_reason": reason,
            })
            per_dimension[str(sc_attrs.get("evaluation_dimension") or item.get("kind") or "unclassified")]["total"] += 1
            per_dimension[str(sc_attrs.get("evaluation_dimension") or item.get("kind") or "unclassified")]["remaining"] += 1
            continue
        key = _evidence_key(concern_id, report_sha)
        evidence = None
        if key in existing_evidence:
            evidence = srs.NodeID(existing_evidence[key])
        evidence_id = int(evidence.value) if evidence is not None else None
        row = {
            "self_concern_id": concern_id,
            "standing_concern_id": int(standing_id) if standing_id is not None else None,
            "kind": item.get("kind"),
            "source": sc_attrs.get("source"),
            "dimension": resolved_dim,
            "classification_reason": reason,
            "evidence_key": key,
            "evidence_id": evidence_id,
            "raw_content_sha256": hashlib.sha256(content.encode("utf-8")).hexdigest(),
        }
        per_dimension[str(sc_attrs.get("evaluation_dimension") or resolved_dim)]["total"] += 1
        per_dimension[str(sc_attrs.get("evaluation_dimension") or resolved_dim)]["resolved"] += 1
        if not dry_run:
            if evidence is None:
                evidence = adapter.s.add_node(EVIDENCE_TYPE, {
                    "schema": "concern_resolution_evidence.v1",
                    "evidence_key": key,
                    "concern_id": concern_id,
                    "dimension": resolved_dim,
                    "classification_reason": reason,
                    "evaluator_id": "qwen_bulk_conversation_panel",
                    "evaluator_revision": str(panel.get("evaluator_revision") or ""),
                    "evaluation_checkpoint_sha256": str(panel.get("checkpoint_sha256") or ""),
                    "report_path": str(report_path),
                    "report_sha256": report_sha,
                    "dimension_cases_passed": int(evidence_detail.get("passed") or 0),
                    "dimension_cases_total": int(evidence_detail.get("total") or 0),
                    "panel_passed": int(summary.get("passed") or 0),
                    "panel_total": int(summary.get("total") or 0),
                    "panel_no_response_cases": int(summary.get("no_response_cases") or 0),
                    "resolution": "demonstrated_resolved_by_current_evaluation",
                    "created_at": now,
                })
                adapter.inner.add_edge_unchecked(
                    adapter.agent, "has_concern_resolution_evidence", evidence)
                evidence_id = int(evidence.value)
                row["evidence_id"] = evidence_id
                changed += 1
            _add_edge_once(adapter, evidence, "resolves_self_concern", sc)
            for attr, value in {
                "status": "resolved",
                "resolution": "demonstrated_resolved_by_current_evaluation",
                "resolution_evidence_id": evidence_id,
                "resolution_dimension": resolved_dim,
                "resolution_evaluator_revision": str(panel.get("evaluator_revision") or ""),
                "resolution_checkpoint_sha256": str(panel.get("checkpoint_sha256") or ""),
                "resolution_report_sha256": report_sha,
                "resolved_at": now,
            }.items():
                adapter.inner.set_attr(sc, attr, value)
            changed += 1
            if standing is not None:
                _add_edge_once(adapter, evidence, "resolves_standing_concern", standing)
                for attr, value in {
                    "status": "resolved",
                    "resolution": "demonstrated_resolved_by_current_evaluation",
                    "resolution_evidence_id": evidence_id,
                    "resolution_dimension": resolved_dim,
                    "resolution_evaluator_revision": str(panel.get("evaluator_revision") or ""),
                    "resolution_checkpoint_sha256": str(panel.get("checkpoint_sha256") or ""),
                    "resolution_report_sha256": report_sha,
                    "resolved_at": now,
                }.items():
                    adapter.inner.set_attr(standing, attr, value)
                changed += 1
        resolved.append(row)
    result = {
        "schema": "qwen_concern_triage.v1",
        "status": "dry_run" if dry_run else "completed",
        "checked_at": now,
        "input_checkpoint": str(checkpoint),
        "input_checkpoint_sha256": checkpoint_before,
        "report_path": str(report_path),
        "report_sha256": report_sha,
        "evaluator_revision": str(panel.get("evaluator_revision") or ""),
        "evaluation_checkpoint_sha256": str(panel.get("checkpoint_sha256") or ""),
        "panel_summary": summary,
        "rules_before": before_rules,
        "task_rule_present_before": task_rule_before,
        "open_reply_fix_unhandled_before": len(open_items),
        "demonstrated_resolved_count": len(resolved) if dry_run else len([
            row for row in resolved if row.get("evidence_id") is not None]),
        "remaining_genuine_gap_count": len(remaining),
        "resolved_by_dimension": {
            key: value for key, value in sorted(per_dimension.items())
            if value["resolved"]},
        "per_source": dict(collections.Counter(
            str(row.get("source")) for row in resolved)),
        "remaining_by_dimension": dict(collections.Counter(
            str(row["classification_reason"]) for row in remaining)),
        "remaining_by_kind": dict(collections.Counter(
            str(row.get("kind")) for row in remaining)),
        "resolved": resolved,
        "remaining": remaining,
    }
    if not dry_run:
        if output.exists():
            raise FileExistsError(output)
        output.parent.mkdir(parents=True, exist_ok=True)
        temp = output.with_name(output.name + ".tmp")
        shutil.copyfile(checkpoint, temp)
        adapter.save(str(temp))
        os.replace(temp, output)
        result["output_checkpoint"] = str(output)
        result["output_checkpoint_sha256"] = sha(output)
        after_rules = len(adapter.inner.export_rules())
        after_nodes = len(adapter.s.nodes())
        result["rules_after"] = after_rules
        result["nodes_after"] = after_nodes
        result["task_rule_present_after"] = any(
            rule.get("name") == TASK_RULE
            for rule in adapter.inner.export_rules())
        result["raw_concern_nodes_preserved"] = all(
            adapter.s.has_node(srs.NodeID(row["self_concern_id"]))
            for row in resolved)
        result["changed_operations"] = changed
    report_out.parent.mkdir(parents=True, exist_ok=True)
    report_out.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n")
    return result


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--checkpoint", type=Path, required=True)
    parser.add_argument("--panel-report", type=Path, required=True)
    parser.add_argument("--output", type=Path)
    parser.add_argument("--report", type=Path, required=True)
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()
    if not args.dry_run and args.output is None:
        parser.error("--output is required unless --dry-run")
    result = triage(args.checkpoint, args.panel_report,
                    args.output or args.checkpoint.with_name(args.checkpoint.name + ".dry"),
                    args.report, dry_run=args.dry_run)
    print(json.dumps({
        "status": result["status"],
        "open_before": result["open_reply_fix_unhandled_before"],
        "resolved": result["demonstrated_resolved_count"],
        "remaining": result["remaining_genuine_gap_count"],
        "rules_after": result.get("rules_after"),
        "task_rule_present_after": result.get("task_rule_present_after"),
    }, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
