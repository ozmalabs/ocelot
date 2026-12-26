#!/usr/bin/env python3
"""Retire the legacy duplicate self-curriculum teacher-request rule.

The legacy rule
``iu_request_qwen_for_selected_self_curriculum_gap_v2_single_dimension`` minted
a second ``standing_concern`` TeacherRequest with predicate ``bulk conversational
capability`` beside the graph-selected single-concern request.  This script
tombstones that rule on a checkpoint and records a ``RuleRetirement`` node with
the rule's lineage; the exported rule vector keeps the raw tombstoned record.
"""
from __future__ import annotations

import argparse
import datetime
import hashlib
import json
import os
from pathlib import Path

from substrate.world_adapter import WorldAdapter

LEGACY_RULE_NAMES = (
    "iu_request_qwen_for_selected_self_curriculum_gap_v2_single_dimension",
)
RETIREMENT_REASON = (
    "legacy duplicate rule minted a standing_concern TeacherRequest with "
    "conflicting predicate 'bulk conversational capability' beside the "
    "graph-selected single-concern request; one selected-curriculum concern "
    "must produce one request with the single expected predicate"
)


def _sha_json(value) -> str:
    return hashlib.sha256(
        json.dumps(value, sort_keys=True, ensure_ascii=False).encode("utf-8")
    ).hexdigest()


def retire_legacy_curriculum_rules(agent: WorldAdapter, *,
                                   reason: str = RETIREMENT_REASON) -> dict:
    rules = list(agent.inner.export_rules())
    targets = []
    for index, rule in enumerate(rules):
        if (rule.get("active") is not False
                and str(rule.get("name") or "") in LEGACY_RULE_NAMES):
            targets.append((index, rule))
    retired = []
    for index, rule in sorted(targets, key=lambda row: row[0], reverse=True):
        rule_uid = rule.get("rule_uid")
        body_sha = _sha_json(rule)
        node = agent.s.add_node("RuleRetirement", {
            "status": "retired",
            "rule_name": str(rule.get("name") or ""),
            "rule_uid": rule_uid,
            "content_hash": rule.get("content_hash"),
            "raw_rule_body_sha256": body_sha,
            "retired_at": datetime.datetime.now(
                datetime.timezone.utc).isoformat(),
            "reason": reason,
            "raw_rule_record": rule,
            "lineage": "rule vector entry retained as inactive tombstone; "
                       "RuleRetirement node preserves the retired rule body",
        })
        agent.inner.add_edge_unchecked(
            agent.agent, "has_rule_retirement", node)
        ok = bool(agent.inner.remove_rule(index))
        retired.append({
            "rule_uid": rule_uid,
            "rule_name": rule.get("name"),
            "content_hash": rule.get("content_hash"),
            "raw_rule_body_sha256": body_sha,
            "retirement_node_id": int(node.value),
            "removed": ok,
        })
    after = list(agent.inner.export_rules())
    for row in retired:
        retirement_node = next(
            (n for n in agent.s.nodes("RuleRetirement")
             if int(n.value) == row["retirement_node_id"]), None)
        stored = (agent.s.node(retirement_node)["attrs"].get("raw_rule_record")
                  if retirement_node is not None else None)
        row["raw_record_preserved"] = bool(
            stored is not None
            and _sha_json(stored) == row["raw_rule_body_sha256"])
        row["inactive_after"] = any(
            r.get("rule_uid") == row["rule_uid"]
            and r.get("active") is False
            for r in after)
    active_legacy = [
        r.get("rule_uid") for r in after
        if r.get("active") is not False
        and str(r.get("name") or "") in LEGACY_RULE_NAMES
    ]
    return {
        "retired": retired,
        "active_legacy_rule_uids_after": active_legacy,
        "rules_total_after": len(after),
        "active_rules_after": sum(
            1 for r in after if r.get("active") is not False),
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--checkpoint", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--report", type=Path, required=True)
    args = parser.parse_args()
    agent = WorldAdapter.load(str(args.checkpoint))
    try:
        result = retire_legacy_curriculum_rules(agent)
        agent.save(str(args.output))
    finally:
        agent.close()
    result.update({
        "schema": "qwen_legacy_curriculum_rule_guard.v1",
        "source_checkpoint": str(args.checkpoint),
        "source_sha256": hashlib.sha256(args.checkpoint.read_bytes()).hexdigest(),
        "output_checkpoint": str(args.output),
        "output_sha256": hashlib.sha256(args.output.read_bytes()).hexdigest(),
    })
    args.report.parent.mkdir(parents=True, exist_ok=True)
    temp = args.report.with_name(args.report.name + ".tmp")
    temp.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n")
    os.replace(temp, args.report)
    print(json.dumps({
        "retired_count": len(result["retired"]),
        "active_legacy_rule_uids_after": result["active_legacy_rule_uids_after"],
        "rules_total_after": result["rules_total_after"],
        "active_rules_after": result["active_rules_after"],
    }, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
