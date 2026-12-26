#!/usr/bin/env python3
"""Prepare the live checkpoint for the bounded wordplay-boundary cycle.

The prior evidence-grounded cycle selected concern 136018 but ended in an
honest null.  This script retires only that failed cycle's selection/wrapper
with explicit provenance (raw nodes preserved) so the same genuine concern is
eligible again for the newly validated self-curriculum/wordplay boundary
contract, then verifies the graph-owned selector targets 136018 with complete
utterance + trace + CommunicationInterpretation + evaluation evidence.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
from pathlib import Path

from domains.conversation_action import (
    concern_replayable_evidence, select_curriculum_concerns)
from scripts.qwen_live_cycle_bounded import target_concern_for_snapshot
from scripts.qwen_retire_staged_lessons import (
    retire_failed_cycle_artifacts, retire_staged_lessons)
from substrate.world_adapter import WorldAdapter
import substrate_rs as srs

SELECTION_ID = 215453
WRAPPER_ID = 215454
TARGET_CONCERN = 136018
TASK_RULE = "graph_native_conversation_task_outcome"


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def prepare(checkpoint: Path, output: Path) -> dict:
    if output.exists():
        raise FileExistsError(output)
    adapter = WorldAdapter.load(str(checkpoint))
    try:
        before_rules = len(adapter.inner.export_rules())
        before_nodes = len(list(adapter.s.nodes()))
        selection = srs.NodeID(SELECTION_ID)
        wrapper = srs.NodeID(WRAPPER_ID)
        selection_status_before = (
            adapter.s.node(selection)["attrs"].get("status")
            if adapter.inner.has_node(selection) else None)
        wrapper_status_before = (
            adapter.s.node(wrapper)["attrs"].get("status")
            if adapter.inner.has_node(wrapper) else None)
        retired = retire_failed_cycle_artifacts(
            adapter, selection_ids=[SELECTION_ID], concern_ids=[WRAPPER_ID],
            reason=("pre_cycle_superseded_after_evidence_null; retry same genuine "
                    "concern with strict self-curriculum/wordplay boundary contract"),
            source="qwen_wordplay_boundary_cycle_20261218")
        # No old staged candidate tied to the failed cycle may poison replay.
        stale_lessons = []
        for lesson in adapter.s.nodes("LessonCandidate"):
            if not adapter.inner.has_node(lesson):
                continue
            attrs = adapter.s.node(lesson)["attrs"]
            if attrs.get("status") != "staged":
                continue
            linked = any(
                int(node.value) == TARGET_CONCERN
                for node in adapter.inner.neighbours(lesson, "reviewed_by")
                if adapter.inner.has_node(node))
            if linked:
                stale_lessons.append(int(lesson.value))
        retired_lessons = (
            retire_staged_lessons(
                adapter, lesson_ids=stale_lessons,
                reason="pre_cycle_superseded_old_staged_candidate",
                source="qwen_wordplay_boundary_cycle_20261218")
            if stale_lessons else {"retired_count": 0, "records": [],
                                   "raw_records_preserved": True})
        adapter.save(str(output))
        after_rules = len(adapter.inner.export_rules())
        after_nodes = len(list(adapter.s.nodes()))
        task_rule_active = any(
            r.get("name") == TASK_RULE and r.get("active") is not False
            for r in adapter.inner.export_rules())
    finally:
        adapter.close()
    target = target_concern_for_snapshot(output)
    if target is None:
        raise RuntimeError("graph-owned selector has no eligible target")
    if target.get("concern_id") != TARGET_CONCERN:
        raise RuntimeError(
            f"expected target concern {TARGET_CONCERN}, got {target.get('concern_id')}")
    if target.get("selected_concern_ids") != [TARGET_CONCERN]:
        raise RuntimeError(
            f"single-target check failed: {target.get('selected_concern_ids')}")
    evidence = target.get("replayable_evidence") or {}
    ci = evidence.get("communication_interpretation") or {}
    required_ci = {
        "node_id": 39081, "dispatch_path": "wordplay",
        "native_kind": "instruction", "kind_conflict": 1,
        "intent": "wordplay:recognize",
        "arbitration_basis": "declarative_force",
    }
    for key, expected in required_ci.items():
        if ci.get(key) != expected:
            raise RuntimeError(
                f"CommunicationInterpretation {key} mismatch: "
                f"{ci.get(key)!r} != {expected!r}")
    if not target.get("evidence_complete"):
        raise RuntimeError("target evidence is not complete")
    if before_rules != after_rules:
        raise RuntimeError(
            f"rule count changed during preparation: {before_rules} -> {after_rules}")
    return {
        "schema": "qwen_wordplay_boundary_live_preparation.v1",
        "status": "prepared",
        "input_checkpoint": str(checkpoint),
        "input_sha256": sha(checkpoint),
        "output_checkpoint": str(output),
        "output_sha256": sha(output),
        "nodes_before": before_nodes,
        "nodes_after": after_nodes,
        "rules_before": before_rules,
        "rules_after": after_rules,
        "task_rule_active": task_rule_active,
        "selection_status_before": selection_status_before,
        "wrapper_status_before": wrapper_status_before,
        "retired_artifacts": retired,
        "retired_lessons": retired_lessons,
        "target": target,
        "raw_records_preserved": all(
            adapter_node for adapter_node in (
                selection_status_before is not None,
                wrapper_status_before is not None)),
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--checkpoint", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--report", type=Path, required=True)
    args = parser.parse_args()
    result = prepare(args.checkpoint, args.output)
    args.report.parent.mkdir(parents=True, exist_ok=True)
    temp = args.report.with_name(args.report.name + ".tmp")
    temp.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n")
    os.replace(temp, args.report)
    print(json.dumps({
        "status": result["status"],
        "target_concern_id": result["target"]["concern_id"],
        "selected_concern_ids": result["target"]["selected_concern_ids"],
        "evidence_complete": result["target"]["evidence_complete"],
        "communication_interpretation_node_id": result["target"][
            "replayable_evidence"]["communication_interpretation"]["node_id"],
        "rules_before": result["rules_before"],
        "rules_after": result["rules_after"],
    }, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
