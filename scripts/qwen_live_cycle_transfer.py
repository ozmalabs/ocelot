#!/usr/bin/env python3
"""Qwen-free post-reload transfer check for the bounded live cycle.

The manifest is frozen before the cycle.  Each arm is an isolated copy,
reloaded before any case, with the teacher disabled.  The trained/restored/
transcript-only arms should pass the positive cases; no-teaching/withdrawn/
consolidation-disabled arms should not (while all arms should pass negatives).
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

from domains.teacher_construction_replay import (
    CODE_CLAUSE_BOUNDARY_OPERATION,
    _code_request_clauses,
)
from substrate.world_adapter import WorldAdapter

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_MANIFEST = ROOT / "data/curricula/qwen_live_transfer_20261218.json"
ARMS = ("trained", "no_teaching", "restored", "withdrawn",
        "transcript_only", "consolidation_disabled")


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _target_constructions(agent: WorldAdapter) -> list:
    return [n for n in agent.s.nodes("LearnedInstructionConstruction")
            if agent.s.has_node(n)
            and agent.s.node(n)["attrs"].get("operation")
            == CODE_CLAUSE_BOUNDARY_OPERATION]


def _prepare_arm(source: Path, base: Path | None, arm: str, scratch: Path) -> tuple[WorldAdapter, dict]:
    chosen = base if (arm == "no_teaching" and base is not None) else source
    agent = WorldAdapter.load(str(chosen))
    agent.s.set_attr(agent.agent, "local_qwen_teacher_enabled", 0)
    changed = 0
    targets = _target_constructions(agent)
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
    resumed_targets = _target_constructions(resumed)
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
    """Run one daemon-equivalent graph turn with the teacher disconnected."""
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


def _case_result(agent: WorldAdapter, case: dict) -> dict:
    prompt = str(case["prompt"])
    clauses = _code_request_clauses(prompt, agent)
    reply = _turn(agent, prompt)
    failures = []
    if len(clauses) != int(case["expected_clause_count"]):
        failures.append(
            f"clause_count:{len(clauses)}!={case['expected_clause_count']}")
    joined = " ".join(clauses).casefold()
    for name in case.get("expected_functions") or []:
        if str(name).casefold() not in joined:
            failures.append(f"missing_clause_function:{name}")
    folded = reply.casefold()
    for needle in case.get("required_reply_substrings") or []:
        if str(needle).casefold() not in folded:
            failures.append(f"missing_reply:{needle}")
    for needle in case.get("forbidden_reply_substrings") or []:
        if str(needle).casefold() in folded:
            failures.append(f"forbidden_reply:{needle}")
    return {
        "id": case["id"], "kind": case["kind"], "prompt": prompt,
        "clause_count": len(clauses), "clauses": clauses,
        "reply": reply, "passed": not failures, "failures": failures,
    }


def run(checkpoint: Path, base: Path | None, manifest: Path, output: Path) -> dict:
    if output.exists():
        raise FileExistsError(output)
    data = json.loads(manifest.read_text())
    started = time.monotonic()
    arms = {}
    with tempfile.TemporaryDirectory(prefix="qwen-live-transfer-") as td:
        scratch = Path(td)
        for arm in ARMS:
            agent, meta = _prepare_arm(checkpoint, base, arm, scratch)
            try:
                rows = [_case_result(agent, case) for case in data["cases"]]
            finally:
                agent.close()
            positives = [row for row in rows if row["kind"] == "positive"]
            negatives = [row for row in rows if row["kind"] == "negative"]
            arms[arm] = {
                **meta,
                "cases": rows,
                "positive_passed": sum(row["passed"] for row in positives),
                "positive_total": len(positives),
                "negative_passed": sum(row["passed"] for row in negatives),
                "negative_total": len(negatives),
                "all_passed": all(row["passed"] for row in rows),
            }
    expected_positive = {
        "trained": True, "restored": True, "transcript_only": True,
        "no_teaching": False, "withdrawn": False,
        "consolidation_disabled": False,
    }
    checks = {}
    for arm, expected in expected_positive.items():
        row = arms[arm]
        if expected:
            checks[f"{arm}_positives_passed"] = (
                row["positive_passed"] == row["positive_total"])
        else:
            checks[f"{arm}_positives_failed_as_control"] = (
                row["positive_passed"] == 0)
        checks[f"{arm}_negatives_passed"] = (
            row["negative_passed"] == row["negative_total"])
    checks["all_arms_negative_controls_pass"] = all(
        arms[arm]["negative_passed"] == arms[arm]["negative_total"]
        for arm in ARMS)
    report = {
        "schema": "qwen_live_transfer_result.v1",
        "status": "passed" if all(checks.values()) else "failed",
        "qwen_connected": False,
        "qwen_calls": 0,
        "manifest": str(manifest),
        "manifest_sha256": sha(manifest),
        "checkpoint": str(checkpoint),
        "checkpoint_sha256": sha(checkpoint),
        "base_checkpoint": str(base) if base else None,
        "base_checkpoint_sha256": sha(base) if base else None,
        "arms": arms,
        "checks": checks,
        "passed": all(checks.values()),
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
    parser.add_argument("--base-checkpoint", type=Path, default=None)
    parser.add_argument("--manifest", type=Path, default=DEFAULT_MANIFEST)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    report = run(args.checkpoint, args.base_checkpoint, args.manifest, args.output)
    print(json.dumps({
        "status": report["status"], "passed": report["passed"],
        "wall_seconds": report["wall_seconds"],
        "arms": {arm: {
            "positive": f"{row['positive_passed']}/{row['positive_total']}",
            "negative": f"{row['negative_passed']}/{row['negative_total']}",
            "adopted": row["target_constructions_adopted"],
        } for arm, row in report["arms"].items()},
        "checks": report["checks"],
    }, ensure_ascii=False, indent=2))
    return 0 if report["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
