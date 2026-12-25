#!/usr/bin/env python3
"""Qwen-free post-reload transfer check for the evidence-grounded live cycle.

Supports the pre-frozen multi-operation manifest.  The newly adopted
construction(s) are identified by diffing the post-cycle checkpoint against
the pre-cycle base checkpoint; every arm is an isolated reload with the teacher
disabled.  Positive cases must pass in trained/restored/transcript-only and
must strictly regress in no-teaching/withdrawn/consolidation-disabled controls.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import tempfile
import time
from pathlib import Path

from domains.comprehend_text import comprehend_text
from domains.teacher_construction_replay import _code_request_clauses
from substrate.world_adapter import WorldAdapter

ROOT = Path(__file__).resolve().parents[1]
ARMS = ("trained", "no_teaching", "restored", "withdrawn",
        "transcript_only", "consolidation_disabled")


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _construction_keys(agent: WorldAdapter) -> dict[str, dict]:
    out = {}
    for node in agent.s.nodes("LearnedInstructionConstruction"):
        if not agent.s.has_node(node):
            continue
        attrs = agent.s.node(node)["attrs"]
        key = f"{attrs.get('operation')}|{attrs.get('evaluator_id')}|{attrs.get('name')}"
        out[key] = {"node_id": int(node.value), **attrs}
    return out


def _new_constructions(source: WorldAdapter, base: WorldAdapter) -> list[dict]:
    base_keys = set(_construction_keys(base))
    rows = []
    for key, attrs in _construction_keys(source).items():
        if key in base_keys:
            continue
        rows.append({"key": key, **attrs})
    return rows


def _prepare_arm(source: Path, base: Path | None, arm: str,
                 new_keys: set[str], scratch: Path) -> tuple[WorldAdapter, dict]:
    chosen = base if (arm == "no_teaching" and base is not None) else source
    agent = WorldAdapter.load(str(chosen))
    agent.s.set_attr(agent.agent, "local_qwen_teacher_enabled", 0)
    changed = 0
    targets = []
    for node in agent.s.nodes("LearnedInstructionConstruction"):
        if not agent.s.has_node(node):
            continue
        attrs = agent.s.node(node)["attrs"]
        key = f"{attrs.get('operation')}|{attrs.get('evaluator_id')}|{attrs.get('name')}"
        if key in new_keys:
            targets.append(node)
    if arm == "withdrawn":
        for node in targets:
            agent.s.set_attr(node, "status", "withdrawn")
            changed += 1
    elif arm == "consolidation_disabled":
        for node in targets:
            agent.s.set_attr(node, "status", "pending_consolidation")
            changed += 1
    elif arm == "transcript_only":
        for node in list(agent.s.nodes("Message")):
            if agent.s.has_node(node) and agent.s.node(node)["attrs"].get("text"):
                agent.s.set_attr(node, "text", "")
                changed += 1
    path = scratch / f"arm-{arm}.save"
    agent.save(str(path))
    resumed = WorldAdapter.load(str(path))
    resumed.s.set_attr(resumed.agent, "local_qwen_teacher_enabled", 0)
    resumed_targets = [
        n for n in resumed.s.nodes("LearnedInstructionConstruction")
        if resumed.s.has_node(n)
        and f"{resumed.s.node(n)['attrs'].get('operation')}|"
            f"{resumed.s.node(n)['attrs'].get('evaluator_id')}|"
            f"{resumed.s.node(n)['attrs'].get('name')}" in new_keys
    ]
    return resumed, {
        "arm": arm, "checkpoint": str(path),
        "source_checkpoint": str(chosen),
        "changed": changed,
        "target_construction_count": len(resumed_targets),
        "target_constructions_adopted": sum(
            1 for n in resumed_targets
            if resumed.s.node(n)["attrs"].get("status") == "adopted"),
        "reloaded": True,
    }


def _turn(agent: WorldAdapter, prompt: str) -> str:
    mid = agent.ingest_turn(prompt, speaker="user")
    reply = None
    for _ in range(20):
        agent.tick(max_steps=200)
        agent.comprehend()
        agent.settle_post_comprehension_authority([int(mid.value)])
        reply = agent.release_graph_selected_response(mid)
        if reply:
            break
    return str(reply or "")


def _case_result(agent: WorldAdapter, operation: str, case: dict) -> dict:
    prompt = str(case["prompt"])
    failures = []
    comp = comprehend_text(agent, prompt)
    dispatch = comp.dispatch or {}
    dispatch_label = f"{dispatch.get('path')}:{dispatch.get('target')}"
    if case.get("expected_dispatch") and dispatch_label != case["expected_dispatch"]:
        failures.append(f"dispatch:{dispatch_label}!={case['expected_dispatch']}")
    if case.get("forbidden_dispatch") and dispatch_label == case["forbidden_dispatch"]:
        failures.append(f"forbidden_dispatch:{dispatch_label}")
    reply = _turn(agent, prompt)
    folded = reply.casefold()
    required_any = case.get("required_reply_any") or []
    if required_any and not any(str(x).casefold() in folded for x in required_any):
        failures.append(f"missing_any:{required_any}")
    for needle in case.get("required_reply_substrings") or []:
        if str(needle).casefold() not in folded:
            failures.append(f"missing_reply:{needle}")
    for needle in case.get("forbidden_reply_any") or []:
        if str(needle).casefold() in folded:
            failures.append(f"forbidden_reply:{needle}")
    for needle in case.get("forbidden_reply_substrings") or []:
        if str(needle).casefold() in folded:
            failures.append(f"forbidden_reply:{needle}")
    if operation == "extend_code_clause_sentence_boundary":
        clauses = _code_request_clauses(prompt, agent)
        if len(clauses) != int(case["expected_clause_count"]):
            failures.append(f"clause_count:{len(clauses)}!={case['expected_clause_count']}")
        joined = " ".join(clauses).casefold()
        for name in case.get("expected_functions") or []:
            if str(name).casefold() not in joined:
                failures.append(f"missing_clause_function:{name}")
    return {
        "id": case["id"], "kind": case["kind"], "prompt": prompt,
        "dispatch": dispatch_label, "reply": reply,
        "passed": not failures, "failures": failures,
    }


def run(checkpoint: Path, base: Path | None, manifest: Path, output: Path) -> dict:
    if output.exists():
        raise FileExistsError(output)
    if base is None:
        raise ValueError("base checkpoint is required for matched controls")
    data = json.loads(manifest.read_text())
    started = time.monotonic()
    source_agent = WorldAdapter.load(str(checkpoint))
    base_agent = WorldAdapter.load(str(base))
    try:
        new_constructions = _new_constructions(source_agent, base_agent)
    finally:
        source_agent.close()
        base_agent.close()
    operations = []
    for row in new_constructions:
        operation = str(row.get("operation") or "")
        if operation and operation not in operations:
            operations.append(operation)
    selected_ops = [op for op in operations if op in (data.get("operations") or {})]
    if not selected_ops:
        report = {
            "schema": "qwen_live_transfer_generic.v1",
            "status": "no_adoption",
            "passed": False,
            "reason": "no newly adopted construction matches a frozen transfer operation",
            "new_constructions": new_constructions,
            "operations": operations,
            "manifest": str(manifest), "manifest_sha256": sha(manifest),
            "checkpoint": str(checkpoint), "checkpoint_sha256": sha(checkpoint),
            "base_checkpoint": str(base), "base_checkpoint_sha256": sha(base),
            "arms": {}, "checks": {},
            "wall_seconds": round(time.monotonic() - started, 3),
        }
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n")
        return report
    new_keys = {row["key"] for row in new_constructions}
    arms = {}
    with tempfile.TemporaryDirectory(prefix="qwen-live-transfer-generic-") as td:
        scratch = Path(td)
        for arm in ARMS:
            agent, meta = _prepare_arm(checkpoint, base, arm, new_keys, scratch)
            try:
                rows = []
                for op in selected_ops:
                    spec = (data.get("operations") or {})[op]
                    for case in spec.get("cases") or []:
                        rows.append(_case_result(agent, op, case))
            finally:
                agent.close()
            positives = [row for row in rows if row["kind"] == "positive"]
            negatives = [row for row in rows if row["kind"] == "negative"]
            arms[arm] = {
                **meta,
                "operations": selected_ops,
                "cases": rows,
                "positive_passed": sum(row["passed"] for row in positives),
                "positive_total": len(positives),
                "negative_passed": sum(row["passed"] for row in negatives),
                "negative_total": len(negatives),
                "all_passed": all(row["passed"] for row in rows),
            }
    trained_pos = arms["trained"]["positive_passed"]
    checks = {}
    for arm in ("trained", "restored", "transcript_only"):
        checks[f"{arm}_positives_passed"] = (
            arms[arm]["positive_passed"] == arms[arm]["positive_total"])
    for arm in ("no_teaching", "withdrawn", "consolidation_disabled"):
        checks[f"{arm}_positives_regressed"] = (
            arms[arm]["positive_passed"] < trained_pos)
    checks["all_arms_negative_controls_pass"] = all(
        arms[arm]["negative_passed"] == arms[arm]["negative_total"]
        for arm in ARMS)
    report = {
        "schema": "qwen_live_transfer_generic.v1",
        "status": "passed" if all(checks.values()) else "failed",
        "qwen_connected": False, "qwen_calls": 0,
        "manifest": str(manifest), "manifest_sha256": sha(manifest),
        "checkpoint": str(checkpoint), "checkpoint_sha256": sha(checkpoint),
        "base_checkpoint": str(base), "base_checkpoint_sha256": sha(base),
        "new_constructions": new_constructions,
        "selected_operations": selected_ops,
        "arms": arms, "checks": checks, "passed": all(checks.values()),
        "wall_seconds": round(time.monotonic() - started, 3),
    }
    output.parent.mkdir(parents=True, exist_ok=True)
    temp = output.with_name(output.name + ".tmp")
    temp.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n")
    os.replace(temp, output)
    return report


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--checkpoint", type=Path, required=True)
    parser.add_argument("--base-checkpoint", type=Path, required=True)
    parser.add_argument("--manifest", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    report = run(args.checkpoint, args.base_checkpoint, args.manifest, args.output)
    print(json.dumps({
        "status": report["status"], "passed": report["passed"],
        "selected_operations": report.get("selected_operations"),
        "wall_seconds": report["wall_seconds"],
        "arms": {arm: {
            "positive": f"{row['positive_passed']}/{row['positive_total']}",
            "negative": f"{row['negative_passed']}/{row['negative_total']}",
        } for arm, row in report.get("arms", {}).items()},
        "checks": report.get("checks"),
    }, ensure_ascii=False, indent=2))
    return 0 if report.get("passed") else 1


if __name__ == "__main__":
    raise SystemExit(main())
