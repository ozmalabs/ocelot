#!/usr/bin/env python3
"""Evaluate fresh graph-native conversation task operations with controls.

The source checkpoint is copied to a temporary directory. Each arm is saved
and reloaded before any fresh case. No Qwen/teacher calls are made.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import tempfile
import time
from pathlib import Path

from substrate.world_adapter import WorldAdapter

ROOT = Path(__file__).resolve().parents[1]
MANIFEST = ROOT / "data/curricula/qwen_conversation_task_families_v1.json"
DEFAULT_CHECKPOINT = ROOT / "evaluation/reports/qwen_persistent_profile_promoted_live_20261217.save"
RULE_NAME = "graph_native_conversation_task_outcome"
ARMS = ("trained", "no_teaching", "restored", "withdrawn",
        "transcript_only", "consolidation_disabled")
LEGACY_TYPES = (
    "LearnedInstructionConstruction",
    "LearnedPropositionCommitmentConstruction",
    "LearnedQuotedRepairConstruction",
)


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _normal(text: str) -> str:
    return " ".join(str(text or "").casefold().split())


def _remove_task_rule(agent) -> int:
    rules = list(agent.inner.export_rules())
    removed = 0
    for index, rule in enumerate(rules):
        if rule.get("name") == RULE_NAME and rule.get("active"):
            if agent.inner.remove_rule(index):
                removed += 1
            else:
                agent.inner.remove_rule(rule.get("rule_uid", index))
    return removed


def _rule_present(agent) -> bool:
    return any(r.get("name") == RULE_NAME and r.get("active", True)
               for r in agent.inner.export_rules())


def _seed_task_rule() -> dict:
    data = json.loads((ROOT / "seeds/conversation_reply.json").read_text())
    return next(r for r in data["rules"] if r.get("name") == RULE_NAME)


def _prepare_arm(source: Path, arm: str, scratch: Path) -> tuple[WorldAdapter, dict]:
    agent = WorldAdapter.load(str(source))
    agent.s.set_attr(agent.agent, "local_qwen_teacher_enabled", 0)
    changed = 0
    if arm != "withdrawn" and not _rule_present(agent):
        # Isolated WorldAdapter.load does not run daemon seed reconciliation;
        # install the current canonical seed rule to match a resumed daemon.
        agent.inner.add_rule(_seed_task_rule())
        changed += 1
    if arm in {"trained", "no_teaching", "restored", "transcript_only"}:
        pass
    elif arm == "withdrawn":
        changed += _remove_task_rule(agent)
    elif arm == "consolidation_disabled":
        for typ in LEGACY_TYPES:
            for node in list(agent.s.nodes(typ)):
                agent.s.set_attr(node, "status", "pending_consolidation")
                changed += 1
    else:
        raise ValueError(arm)
    if arm == "transcript_only":
        # Remove the stored transcript text and legacy learned constructions;
        # the graph-native task rule remains. This tests that answers come
        # from the current turn and rule, not a retained transcript lookup.
        for node in list(agent.s.nodes("Message")):
            if agent.s.has_node(node):
                attrs = agent.s.node(node)["attrs"]
                if attrs.get("text"):
                    agent.s.set_attr(node, "text", "")
                    changed += 1
        for typ in LEGACY_TYPES:
            for node in list(agent.s.nodes(typ)):
                agent.s.set_attr(node, "status", "withdrawn")
                changed += 1
    path = scratch / f"arm-{arm}.save"
    agent.save(str(path))
    resumed = WorldAdapter.load(str(path))
    resumed.s.set_attr(resumed.agent, "local_qwen_teacher_enabled", 0)
    return resumed, {
        "arm": arm, "checkpoint": str(path),
        "changed": changed, "rule_present": _rule_present(resumed),
        "reloaded": True,
    }


def _task_plan_for(agent, text: str):
    messages = [m for m in agent.s.nodes("Message")
                if agent.s.has_node(m)
                and str(agent.s.node(m)["attrs"].get("text") or "") == text]
    if not messages:
        return None
    message = max(messages, key=lambda n: int(n.value))
    plans = [p for p in agent.inner.neighbours(
        message, "has_conversation_task_plan")
        if agent.s.has_node(p)
        and agent.s.node(p)["type"] == "ConversationTaskOperationPlan"]
    return agent.s.node(plans[-1])["attrs"] if plans else None


def _case_passed(case: dict, reply: str, plan: dict | None) -> tuple[bool, list[str]]:
    failures = []
    text = str(reply or "")
    folded = _normal(text)
    if plan is None:
        failures.append("no_task_plan")
    else:
        if not plan.get("reply"):
            failures.append("empty_plan_reply")
        if plan.get("status") != "completed":
            failures.append("plan_not_completed")
        try:
            payload = json.loads(plan.get("plan_json") or "{}")
        except ValueError:
            payload = {}
        if not payload.get("subtasks"):
            failures.append("no_subtasks")
        if not payload.get("disposition_coverage"):
            failures.append("disposition_coverage_false")
        if not payload.get("source_provenance"):
            failures.append("missing_provenance")
    if case.get("json") is not None:
        try:
            parsed = json.loads(text.strip())
        except ValueError:
            parsed = None
        if parsed != case["json"]:
            failures.append("json_mismatch")
    for needle in case.get("contains") or []:
        if _normal(needle) not in folded:
            failures.append(f"missing:{needle}")
    for needle in case.get("forbidden") or []:
        if _normal(needle) in folded:
            failures.append(f"forbidden:{needle}")
    return not failures, failures


def _emit_turn(agent, text: str, prev_mid):
    """Inject an inbound Message and let the loaded graph rules decide.

    The full daemon HTTP path is measured separately by the frozen panel;
    this focused fresh-case evaluator avoids repeating unrelated 20-second
    comprehension passes while still executing the persisted seed rule on
    the live-equivalent graph and releasing through the normal graph bridge.
    """
    mid = agent.s.add_node("Message", {
        "from": "interlocutor", "text": text, "tick": 0,
    })
    agent.inner.add_edge_unchecked(agent.agent, "received", mid)
    if prev_mid is not None:
        agent.inner.add_edge_unchecked(mid, "follows_turn", prev_mid)
    agent.inner.run_rules(200)
    reply = agent.release_graph_selected_conversation_task_reply(mid)
    return mid, reply


def _run_case(agent, case: dict, prev_mid=None) -> tuple[dict, object]:
    setup_reply = None
    if case.get("setup"):
        prev_mid, setup_reply = _emit_turn(
            agent, str(case["setup"]), prev_mid)
    prev_mid, reply = _emit_turn(agent, str(case["prompt"]), prev_mid)
    plan = _task_plan_for(agent, str(case["prompt"]))
    passed, failures = _case_passed(case, reply, plan)
    return {
        "id": case["id"], "family": case["family"],
        "setup_reply": setup_reply, "reply": reply,
        "plan_present": plan is not None,
        "plan": plan,
        "passed": passed, "failures": failures,
    }, prev_mid


def _run_arm(args):
    checkpoint, arm, manifest = args
    with tempfile.TemporaryDirectory(prefix=f"qwen-task-arm-{arm}-") as tmp:
        scratch = Path(tmp)
        agent, meta = _prepare_arm(Path(checkpoint), arm, scratch)
        if arm in {"trained", "no_teaching", "restored",
                   "consolidation_disabled", "transcript_only"}:
            case_rows = []
            prev_mid = None
            for case in manifest["cases"]:
                row, prev_mid = _run_case(agent, case, prev_mid)
                case_rows.append(row)
            negative_rows = []
            for case in manifest.get("negative_controls", []):
                prev_mid, reply = _emit_turn(
                    agent, str(case["prompt"]), prev_mid)
                plan = _task_plan_for(agent, str(case["prompt"]))
                passed = (not case.get("must_not_create_task_plan")
                          or plan is None)
                negative_rows.append({
                    "id": case["id"], "reply": reply,
                    "plan_present": plan is not None,
                    "passed": passed,
                })
            return arm, {
                "meta": meta, "cases": case_rows,
                "negatives": negative_rows,
                "passed": sum(1 for r in case_rows if r["passed"]),
                "total": len(case_rows),
                "negative_passed": sum(1 for r in negative_rows if r["passed"]),
                "negative_total": len(negative_rows),
            }
        case_rows = []
        prev_mid = None
        for case in manifest["cases"]:
            # Call the same path; the rule is absent, so no plan may be
            # minted and no task-family answer is produced.
            if case.get("setup"):
                prev_mid, _setup = _emit_turn(
                    agent, str(case["setup"]), prev_mid)
            prev_mid, reply = _emit_turn(
                agent, str(case["prompt"]), prev_mid)
            plan = _task_plan_for(agent, str(case["prompt"]))
            passed, _failures = _case_passed(case, reply, plan)
            case_rows.append({
                "id": case["id"], "family": case["family"],
                "reply": reply, "plan_present": plan is not None,
                "passed": passed,
            })
        return arm, {
            "meta": meta, "cases": case_rows,
            "passed": sum(1 for r in case_rows if r["passed"]),
            "total": len(case_rows),
            "withdrawn_control_passed": all(
                not r["passed"] and not r["plan_present"]
                for r in case_rows),
        }


def run(checkpoint: Path, output: Path, manifest_path: Path = MANIFEST,
        workers: int | None = None) -> dict:
    if output.exists():
        raise FileExistsError(output)
    manifest = json.loads(manifest_path.read_text())
    started = time.monotonic()
    arms = {}
    if workers is None:
        workers = int(os.environ.get("OCELOT_TASK_FAMILY_WORKERS", "1") or 1)
    tasks = [(str(checkpoint), arm, manifest) for arm in ARMS]
    if workers > 1 and len(tasks) > 1:
        import concurrent.futures
        with concurrent.futures.ProcessPoolExecutor(
                max_workers=min(workers, len(tasks))) as executor:
            for arm, result in executor.map(_run_arm, tasks):
                arms[arm] = result
    else:
        for task in tasks:
            arm, result = _run_arm(task)
            arms[arm] = result
    expected_pass = {"trained", "no_teaching", "restored",
                     "consolidation_disabled", "transcript_only"}
    checks = {}
    for arm in ARMS:
        if arm in expected_pass:
            checks[f"{arm}_all_positive_cases"] = arms[arm]["passed"] == arms[arm]["total"]
            checks[f"{arm}_negative_controls"] = (arms[arm]["negative_passed"]
                                                  == arms[arm]["negative_total"])
        else:
            checks["withdrawn_control_passed"] = arms[arm]["withdrawn_control_passed"]
    result = {
        "schema": "qwen_conversation_task_family_eval.v1",
        "checkpoint": str(checkpoint),
        "checkpoint_sha256": sha(checkpoint),
        "manifest": str(manifest_path),
        "manifest_sha256": sha(manifest_path),
        "qwen_connected": False,
        "qwen_calls": 0,
        "teacher_available": False,
        "post_reload": True,
        "arms": arms,
        "checks": checks,
        "passed": all(checks.values()),
        "elapsed_seconds": round(time.monotonic() - started, 3),
    }
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n")
    return result


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--checkpoint", type=Path, default=DEFAULT_CHECKPOINT)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--manifest", type=Path, default=MANIFEST)
    parser.add_argument("--workers", type=int, default=None)
    args = parser.parse_args()
    result = run(args.checkpoint, args.output, args.manifest, args.workers)
    print(json.dumps({"passed": result["passed"], "checks": result["checks"]},
                     ensure_ascii=False))
    return 0 if result["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
