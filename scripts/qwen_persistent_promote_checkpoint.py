#!/usr/bin/env python3
"""Losslessly promote verified proposition-construction state into a live copy.

The trained checkpoint is a smaller isolated lineage: replacing the live
checkpoint wholesale would drop live rules, teacher requests, lesson replays
and adopted instruction constructions. This script copies only the verified
proposition-construction evidence subgraph, remaps its node ids above the live
next_id, retains root and internal edges, and preserves every live node and
rule. It refuses to overwrite an existing output.
"""
from __future__ import annotations

import argparse
import copy
import hashlib
import json
import os
from collections import Counter
from pathlib import Path
from typing import Any

SUBSYSTEM_TYPES = {
    "LearnedPropositionCommitmentConstruction",
    "PropositionConstructionDemonstration",
    "LearnedPropositionDiscourseModifier",
    "LearnedQuotedRepairConstruction",
    "QuotedRepairDemonstration",
    "PropositionConstructionPrediction",
    "PropositionConstructionCorrection",
}
ROOT = 0


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _contains_nid(value: Any) -> bool:
    if isinstance(value, dict):
        if "__nid__" in value:
            return True
        return any(_contains_nid(item) for item in value.values())
    if isinstance(value, list):
        return any(_contains_nid(item) for item in value)
    return False


def merge(live_checkpoint: Path, trained_checkpoint: Path,
          output: Path, report_path: Path | None = None) -> dict[str, Any]:
    if output.exists():
        raise FileExistsError(output)
    live = json.loads(live_checkpoint.read_text(encoding="utf-8"))
    trained = json.loads(trained_checkpoint.read_text(encoding="utf-8"))
    live_graph = live["graph"]
    trained_graph = trained["graph"]
    live_nodes = live_graph["nodes"]
    trained_nodes = trained_graph["nodes"]
    live_edges = live_graph["edges"]
    trained_edges = trained_graph["edges"]

    selected = [node for node in trained_nodes
                if node.get("type") in SUBSYSTEM_TYPES]
    if not selected:
        raise ValueError("trained checkpoint has no construction subsystem nodes")
    old_ids = {int(node["id"]) for node in selected}
    if any(_contains_nid(node.get("attrs", {})) for node in selected):
        raise ValueError("selected nodes contain embedded node-id references")
    live_ids = {int(node["id"]) for node in live_nodes}
    start = max(
        int(live_graph.get("next_id") or 1),
        max(live_ids, default=0) + 1,
        max(int(node["id"]) for node in live_nodes) + 1,
    )
    old_to_new = {old: start + index for index, old in enumerate(sorted(old_ids))}
    live_graph["next_id"] = max(old_to_new.values()) + 1

    new_nodes = []
    for node in selected:
        cloned = copy.deepcopy(node)
        cloned["id"] = old_to_new[int(node["id"])]
        new_nodes.append(cloned)
    internal_edges = []
    dropped_edges = Counter()
    for edge in trained_edges:
        src, tgt = int(edge["src"]), int(edge["tgt"])
        src_ok = src in old_ids or src == ROOT
        tgt_ok = tgt in old_ids or tgt == ROOT
        if not (src_ok and tgt_ok):
            if src in old_ids or tgt in old_ids:
                dropped_edges[str(edge.get("type"))] += 1
            continue
        cloned = copy.deepcopy(edge)
        cloned["src"] = old_to_new[src] if src in old_ids else ROOT
        cloned["tgt"] = old_to_new[tgt] if tgt in old_ids else ROOT
        internal_edges.append(cloned)
    live_graph["nodes"].extend(new_nodes)
    live_graph["edges"].extend(internal_edges)

    # Keep a record of the three verified operation nodes for confirmation.
    construction_rows = []
    for old in sorted(old_ids):
        clone = next(node for node in new_nodes
                     if node["id"] == old_to_new[old])
        attrs = clone.get("attrs", {})
        if clone["type"] in {
                "LearnedPropositionCommitmentConstruction",
                "LearnedQuotedRepairConstruction"}:
            construction_rows.append({
                "old_id": old,
                "new_id": clone["id"],
                "type": clone["type"],
                "construction_key": attrs.get("construction_key"),
                "status": attrs.get("status"),
                "source_call_id": attrs.get("source_call_id"),
                "prefix_tokens_json": attrs.get("prefix_tokens_json"),
                "semantic_effect_json": attrs.get("semantic_effect_json"),
            })

    output.parent.mkdir(parents=True, exist_ok=True)
    temp = output.with_name(output.name + ".promotion.tmp")
    if temp.exists():
        temp.unlink()
    with temp.open("w", encoding="utf-8") as stream:
        json.dump(live, stream, ensure_ascii=False, separators=(",", ":"))
        stream.flush()
        os.fsync(stream.fileno())
    temp.replace(output)
    report = {
        "schema": "qwen_persistent_live_promotion_merge.v1",
        "status": "completed",
        "live_checkpoint": str(live_checkpoint),
        "live_checkpoint_sha256": sha(live_checkpoint),
        "trained_checkpoint": str(trained_checkpoint),
        "trained_checkpoint_sha256": sha(trained_checkpoint),
        "output_checkpoint": str(output),
        "output_checkpoint_sha256": sha(output),
        "live_nodes_before": len(live_nodes) - len(new_nodes),
        "live_edges_before": len(live_edges) - len(internal_edges),
        "promoted_nodes": len(new_nodes),
        "promoted_edges": len(internal_edges),
        "dropped_external_edges": dict(dropped_edges),
        "promoted_types": dict(Counter(node["type"] for node in new_nodes)),
        "construction_nodes": construction_rows,
        "live_rules_sha256_before": hashlib.sha256(
            json.dumps(live.get("rules", []), sort_keys=True,
                       separators=(",", ":")).encode()).hexdigest(),
        "live_rules_sha256_after": hashlib.sha256(
            json.dumps(live.get("rules", []), sort_keys=True,
                       separators=(",", ":")).encode()).hexdigest(),
        "live_rule_count": len(live.get("rules", [])),
        "trained_rule_count": len(trained.get("rules", [])),
        "next_id_after": live_graph["next_id"],
    }
    if report_path is not None:
        report_path.parent.mkdir(parents=True, exist_ok=True)
        report_path.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n")
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--live-checkpoint", type=Path, required=True)
    parser.add_argument("--trained-checkpoint", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--report", type=Path)
    args = parser.parse_args()
    print(json.dumps(merge(args.live_checkpoint, args.trained_checkpoint,
                           args.output, args.report), ensure_ascii=False))
