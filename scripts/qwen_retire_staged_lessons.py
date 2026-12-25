#!/usr/bin/env python3
"""Retire pre-cycle staged lesson candidates without deleting raw records.

The continuation cycle left two staged proposals whose blocker was a missing
replay compiler.  After the compiler repair those old proposals must not be
silently replayed/adopted during a later cycle: they are marked superseded with
explicit provenance, while every original node, pattern and blocker is kept.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import tempfile
import time
from pathlib import Path

from substrate.world_adapter import WorldAdapter
import substrate_rs as srs


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def retire_staged_lessons(adapter: WorldAdapter, *, lesson_ids: list[int] | None = None,
                          reason: str = "pre_cycle_superseded_after_compiler_repair",
                          source: str = "qwen_next_bounded_plan_20261218") -> dict:
    selected = []
    for lesson in adapter.s.nodes("LessonCandidate"):
        if not adapter.inner.has_node(lesson):
            continue
        attrs = adapter.s.node(lesson)["attrs"]
        if lesson_ids is not None and int(lesson.value) not in set(lesson_ids):
            continue
        if attrs.get("status") != "staged":
            continue
        selected.append(lesson)
    records = []
    now = time.time()
    for lesson in selected:
        lesson_attrs = adapter.s.node(lesson)["attrs"]
        proposals = []
        for proposal in adapter.inner.neighbours(lesson, "tests_construction_proposal"):
            if adapter.inner.has_node(proposal) and adapter.s.node(proposal)["type"] == "TeacherConstructionCandidate":
                proposals.append(proposal)
        # Also find proposals through grounded evidence if the direct edge is absent.
        for evidence in adapter.inner.neighbours(lesson, "grounded_in_evidence"):
            if not adapter.inner.has_node(evidence):
                continue
            for proposal in adapter.inner.neighbours(evidence, "proposes_construction"):
                if (adapter.inner.has_node(proposal)
                        and adapter.s.node(proposal)["type"] == "TeacherConstructionCandidate"
                        and proposal not in proposals):
                    proposals.append(proposal)
        record = adapter.s.add_node("RetiredLessonRecord", {
            "status": "retired", "reason": reason, "source": source,
            "retired_at": now,
            "lesson_id": int(lesson.value),
            "original_lesson_status": lesson_attrs.get("status"),
            "original_lesson_key": str(lesson_attrs.get("lesson_key") or ""),
            "proposal_ids": [int(p.value) for p in proposals],
            "raw_records_preserved": True,
        })
        adapter.inner.add_edge_unchecked(record, "retires_lesson", lesson)
        adapter.inner.set_attr(lesson, "status", "superseded")
        adapter.inner.set_attr(lesson, "superseded_reason", reason)
        adapter.inner.set_attr(lesson, "superseded_at", now)
        adapter.inner.set_attr(lesson, "superseded_by_record", int(record.value))
        for proposal in proposals:
            adapter.inner.add_edge_unchecked(record, "retired_proposal", proposal)
            adapter.inner.set_attr(proposal, "status", "superseded")
            adapter.inner.set_attr(proposal, "superseded_reason", reason)
            adapter.inner.set_attr(proposal, "superseded_at", now)
            adapter.inner.set_attr(proposal, "superseded_by_record", int(record.value))
        records.append({
            "record_id": int(record.value), "lesson_id": int(lesson.value),
            "proposal_ids": [int(p.value) for p in proposals],
            "lesson_key": str(lesson_attrs.get("lesson_key") or ""),
        })
    return {"retired_count": len(records), "records": records,
            "raw_records_preserved": True}


def retire_failed_cycle_artifacts(adapter: WorldAdapter, *,
                                  selection_ids: list[int] | None = None,
                                  concern_ids: list[int] | None = None,
                                  reason: str = "pre_cycle_superseded_failed_bundle",
                                  source: str = "qwen_next_bounded_plan_20261218") -> dict:
    """Supersede a failed bundle selection and its wrapper concern.

    The raw selection/concern nodes and their content remain in the graph; only
    their status changes so the genuine underlying concerns are eligible again
    for a single-concern cycle.  A multi-concern wrapper must not recurse.
    """
    retired = []
    now = time.time()
    for artifact_type, ids in (
            ("SelfCurriculumSelection", selection_ids or []),
            ("SelfConcern", concern_ids or [])):
        for node_id in ids:
            node = srs.NodeID(int(node_id))
            if not adapter.inner.has_node(node):
                continue
            attrs = adapter.s.node(node)["attrs"]
            if attrs.get("status") == "superseded":
                continue
            record = adapter.s.add_node("RetiredCycleArtifact", {
                "status": "retired", "reason": reason, "source": source,
                "retired_at": now, "artifact_type": artifact_type,
                "artifact_id": int(node_id),
                "original_status": attrs.get("status"),
                "raw_record_preserved": True,
            })
            adapter.inner.add_edge_unchecked(record, "retires_artifact", node)
            adapter.inner.set_attr(node, "status", "superseded")
            adapter.inner.set_attr(node, "superseded_reason", reason)
            adapter.inner.set_attr(node, "superseded_at", now)
            adapter.inner.set_attr(node, "superseded_by_record", int(record.value))
            retired.append({"record_id": int(record.value),
                            "artifact_type": artifact_type,
                            "artifact_id": int(node_id),
                            "original_status": attrs.get("status")})
    return {"retired_artifact_count": len(retired), "records": retired,
            "raw_records_preserved": True}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--checkpoint", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--lesson-ids", default="")
    parser.add_argument("--selection-ids", default="")
    parser.add_argument("--concern-ids", default="")
    parser.add_argument("--reason", default="pre_cycle_superseded_after_compiler_repair")
    args = parser.parse_args()
    lesson_ids = [int(x) for x in args.lesson_ids.split(",") if x.strip()] or None
    selection_ids = [int(x) for x in args.selection_ids.split(",") if x.strip()] or None
    concern_ids = [int(x) for x in args.concern_ids.split(",") if x.strip()] or None
    if args.output.exists():
        raise FileExistsError(args.output)
    adapter = WorldAdapter.load(str(args.checkpoint))
    before_rules = len(adapter.inner.export_rules())
    result = retire_staged_lessons(adapter, lesson_ids=lesson_ids, reason=args.reason)
    if selection_ids or concern_ids:
        result["retired_artifacts"] = retire_failed_cycle_artifacts(
            adapter, selection_ids=selection_ids, concern_ids=concern_ids,
            reason=args.reason)
    result["checkpoint_before_sha256"] = sha(args.checkpoint)
    result["rules_before"] = before_rules
    args.output.parent.mkdir(parents=True, exist_ok=True)
    temp = args.output.with_name(args.output.name + ".tmp")
    shutil.copyfile(args.checkpoint, temp)
    adapter.save(str(temp))
    os.replace(temp, args.output)
    result["output_checkpoint"] = str(args.output)
    result["output_checkpoint_sha256"] = sha(args.output)
    result["rules_after"] = len(adapter.inner.export_rules())
    result["raw_nodes_preserved"] = all(
        adapter.s.has_node(srs.NodeID(row["lesson_id"]))
        for row in result["records"])
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
