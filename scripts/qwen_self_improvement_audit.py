#!/usr/bin/env python3
"""Audit self-improvement lesson closure and non-supported experiment logs."""
from __future__ import annotations

import argparse
import collections
import hashlib
import json
from pathlib import Path

DEFAULT_CHECKPOINT = Path(
    "evaluation/reports/qwen_persistent_profile_promoted_live_20261217.save")
DEFAULT_OUTPUT = Path(
    "evaluation/reports/qwen_self_improvement_audit_20261217.json")


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _run_detail(run_dir: str | None) -> dict:
    if not run_dir:
        return {"run_dir": None, "result_present": False}
    root = Path(run_dir)
    detail = {"run_dir": run_dir, "result_present": False}
    result = root / "result.json"
    if result.is_file():
        try:
            data = json.loads(result.read_text(encoding="utf-8"))
            detail["result_present"] = True
            detail["result"] = {
                key: data.get(key) for key in (
                    "status", "score", "won", "frames", "flagged",
                    "flagged_changed", "regressions", "repaired",
                    "quality_delta", "final_graph_written")}
        except (OSError, ValueError):
            detail["result_present"] = False
    trace = root / "trace.jsonl"
    if trace.is_file():
        try:
            lines = trace.read_text(encoding="utf-8").splitlines()
            reasons = []
            for line in lines[:40]:
                item = json.loads(line)
                if item.get("reasoning"):
                    reasons.append(str(item["reasoning"])[:240])
            detail["reason_samples"] = reasons[:3]
            detail["trace_frames"] = len(lines)
        except (OSError, ValueError):
            pass
    delta = root / "delta.json"
    if delta.is_file():
        try:
            d = json.loads(delta.read_text(encoding="utf-8"))
            detail["delta"] = {
                "add_rules": d.get("add_rules"),
                "remove_rules": d.get("remove_rules"),
                "rule_literal_edit": d.get("rule_literal_edit"),
                "witness_kind": d.get("witness_kind"),
            }
        except (OSError, ValueError):
            pass
    return detail


def audit(checkpoint: Path) -> dict:
    data = json.loads(checkpoint.read_text(encoding="utf-8"))
    nodes = {n["id"]: n for n in data["graph"]["nodes"]}
    out: dict[int, list[tuple[str, int]]] = collections.defaultdict(list)
    inn: dict[int, list[tuple[str, int]]] = collections.defaultdict(list)
    for edge in data["graph"]["edges"]:
        out[int(edge["src"])].append((str(edge["type"]), int(edge["tgt"])))
        inn[int(edge["tgt"])].append((str(edge["type"]), int(edge["src"])))

    def neighbors(nid: int, edge_type: str, node_type: str | None = None):
        result = []
        for et, tgt in out.get(nid, []):
            if et != edge_type or tgt not in nodes:
                continue
            if node_type and nodes[tgt]["type"] != node_type:
                continue
            result.append(tgt)
        return result

    def in_neighbors(nid: int, edge_type: str, node_type: str | None = None):
        result = []
        for et, src in inn.get(nid, []):
            if et != edge_type or src not in nodes:
                continue
            if node_type and nodes[src]["type"] != node_type:
                continue
            result.append(src)
        return result

    experiments = [n for n in data["graph"]["nodes"] if n["type"] == "Experiment"]
    outcomes = collections.Counter(
        str((n.get("attrs") or {}).get("outcome") or "none")
        for n in experiments)
    statuses = collections.Counter(
        str((n.get("attrs") or {}).get("status") or "none")
        for n in experiments)
    non_supported = []
    for n in experiments:
        attrs = n.get("attrs") or {}
        outcome = attrs.get("outcome")
        if outcome not in {"inconclusive", "abstained", "refuted"}:
            continue
        non_supported.append({
            "experiment_id": n["id"],
            "axis_tag": attrs.get("axis_tag"),
            "status": attrs.get("status"),
            "outcome": outcome,
            "error": attrs.get("error"),
            "run_dir": attrs.get("run_dir"),
            "log": _run_detail(attrs.get("run_dir")),
        })
    by_outcome = collections.defaultdict(list)
    for row in non_supported:
        by_outcome[row["outcome"]].append(row)
    log_summary = {}
    for outcome, rows in by_outcome.items():
        with_result = [r for r in rows if r["log"].get("result_present")]
        reasons = []
        for r in with_result:
            reasons.extend(r["log"].get("reason_samples") or [])
        no_change = sum(
            1 for r in with_result
            if (r["log"].get("result") or {}).get("flagged_changed") == 0
            and (r["log"].get("result") or {}).get("quality_delta") == 0)
        log_summary[outcome] = {
            "count": len(rows),
            "with_result_json": len(with_result),
            "without_run_dir_or_result": len(rows) - len(with_result),
            "zero_flagged_change_and_zero_quality_delta": no_change,
            "sample_reasons": reasons[:5],
        }

    adopted = []
    violations = []
    for node in data["graph"]["nodes"]:
        if node["type"] != "LessonCandidate":
            continue
        attrs = node.get("attrs") or {}
        if attrs.get("status") not in {"adopted", "retained"}:
            continue
        nid = node["id"]
        replays = neighbors(nid, "validated_by", "LessonReplay")
        passed_replays = [
            r for r in replays
            if str((nodes[r].get("attrs") or {}).get("outcome")) == "passed"]
        constructions = in_neighbors(nid, "derived_from", "LearnedInstructionConstruction")
        proposals = neighbors(nid, "tests_construction_proposal",
                              "TeacherConstructionCandidate")
        programs = []
        for prop in proposals:
            programs.extend(neighbors(prop, "realizes_as_program",
                                      "TeacherProgramCandidate"))
        witness_passed = False
        for program in programs:
            for witness in neighbors(program, "has_independent_program_witness",
                                     "IndependentProgramReplayWitness"):
                if (nodes[witness].get("attrs") or {}).get("outcome") == "passed":
                    witness_passed = True
        construction_adopted = any(
            (nodes[c].get("attrs") or {}).get("status") == "adopted"
            for c in constructions)
        program_adopted = any(
            (nodes[p].get("attrs") or {}).get("status") in
            {"adopted", "installation_succeeded"}
            for p in programs)
        entry = {
            "lesson_id": nid,
            "status": attrs.get("status"),
            "lesson_key": str(attrs.get("lesson_key") or "")[:180],
            "lesson_replays": [
                (nodes[r].get("attrs") or {}).get("outcome") for r in replays],
            "passed_replay": bool(passed_replays),
            "derived_constructions": [
                {"id": c, "status": (nodes[c].get("attrs") or {}).get("status")}
                for c in constructions],
            "programs": [
                {"id": p, "status": (nodes[p].get("attrs") or {}).get("status")}
                for p in programs],
            "adopted_artifact": construction_adopted or program_adopted,
            "program_witness_passed": witness_passed,
        }
        # Post-reload Qwen-free transfer is audited separately by the matched
        # evaluation reports; this graph audit records whether a transfer
        # receipt attribute is explicitly present.
        entry["qwen_free_transfer_receipt"] = bool(
            attrs.get("qwen_free_transfer_passed")
            or attrs.get("post_reload_transfer_passed"))
        adopted.append(entry)
        if not (passed_replays and entry["adopted_artifact"]):
            violations.append(entry)

    requests = [n for n in data["graph"]["nodes"] if n["type"] == "TeacherRequest"]
    request_statuses = collections.Counter(
        str((n.get("attrs") or {}).get("status") or "none") for n in requests)
    return {
        "schema": "qwen_self_improvement_audit.v1",
        "checkpoint": str(checkpoint),
        "checkpoint_sha256": _sha(checkpoint),
        "experiments": {
            "total": len(experiments),
            "outcomes": dict(sorted(outcomes.items())),
            "statuses": dict(sorted(statuses.items())),
            "non_supported_log_summary": log_summary,
            "non_supported_rows": non_supported,
        },
        "adopted_lessons": {
            "total_considered": len(adopted),
            "all_have_passed_lesson_replay_and_adopted_artifact": not violations,
            "violations": violations,
            "rows": adopted,
        },
        "teacher_requests": {
            "total": len(requests),
            "statuses": dict(sorted(request_statuses.items())),
        },
        "teacher_constraints": {
            "contrast_contract": "domains.qwen_teacher.TEACHER_CONTRAST_CONTRACT",
            "required_chain": [
                "LessonCandidate", "LessonReplay passed", "adoption",
                "Qwen-free post-reload transfer"],
            "live_teacher_traffic_gated_by_STOP": True,
            "new_qwen_calls": 0,
        },
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--checkpoint", type=Path, default=DEFAULT_CHECKPOINT)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    args = parser.parse_args()
    result = audit(args.checkpoint)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n")
    print(json.dumps({
        "experiments": result["experiments"]["outcomes"],
        "adopted_lessons": result["adopted_lessons"]["total_considered"],
        "violations": len(result["adopted_lessons"]["violations"]),
    }, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
