"""Append batch heartbeats and publish an atomic Qwen status file."""
import argparse
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import select
import subprocess
import sys
from time import monotonic

from domains.qwen_teacher import CALL_JOURNAL_ENV, QwenTeacher
from scripts.qwen_relation_batch import publish_receipt

HEARTBEAT_SECONDS = 30
SUMMARY_SECONDS = 300
STATUS_LOG_MAX_BYTES = 5 * 1024 * 1024


def snapshot(directory, requested, state):
    slots = []
    for slot in sorted(directory.glob("episode-*"))[:requested]:
        receipt = slot / "receipt.json"
        status = json.loads(receipt.read_text())["status"] if receipt.is_file() else "in_progress"
        if status == "in_progress" and state != "running":
            status = "interrupted"
        slots.append({"slot": slot.name, "status": status})
    language = directory / "language-000" / "receipt.json"
    language_dir = directory / "language-000"
    if language_dir.exists():
        status = json.loads(language.read_text()).get("status", "in_progress") if language.is_file() else "in_progress"
        if status == "in_progress" and state != "running":
            status = "interrupted"
        slots.append({"slot": "language-000", "status": status})
    return {
        "updated_at": datetime.now(timezone.utc).isoformat(), "state": state,
        "requested_slots": requested, "slots": slots,
        "completed_slots": sum(slot["status"] in {
            "completed", "verified_learning", "program_not_synthesized",
            "held_out_failed", "no_agreement", "curriculum_complete",
            "verified_language_learning", "language_held_out_failed", "language_no_agreement",
            "interrupted",
        } for slot in slots),
        "stop_requested": (directory / "STOP").exists(),
    }


def append_status(directory, current):
    path = (directory / "status.log").resolve()
    if path.exists() and path.stat().st_size >= STATUS_LOG_MAX_BYTES:
        backup = path.with_name("status.log.1")
        if backup.exists():
            backup.unlink()
        path.replace(backup)
    with path.open("a", encoding="utf-8") as log:
        log.write(json.dumps(current, separators=(",", ":")) + "\n")
        log.flush()
        os.fsync(log.fileno())


def learning_evidence(directory, current):
    verified = []
    language_verified = []
    failures = []
    for slot in current["slots"]:
        name, status = slot["slot"], slot["status"]
        if status == "in_progress":
            continue
        receipt_path = directory / name / "receipt.json"
        if not receipt_path.is_file():
            failures.append({"slot": name, "status": status,
                             "domain": "language" if name.startswith("language-") else "programming",
                             "reason": "episode ended before a receipt was written"})
            continue
        receipt = json.loads(receipt_path.read_text())
        outcome = receipt.get("status", status)
        if outcome == "verified_language_learning":
            score = receipt.get("independent_evaluation", {})
            language_verified.append({"skill": receipt.get("skill"),
                                      "cycle": receipt.get("cycle"),
                                      "rule": receipt.get("retained_rule"),
                                      "score": {"passed": score.get("passed"),
                                                "total": score.get("total")}})
            continue
        if outcome == "language_no_agreement":
            failures.append({"slot": name, "domain": "language",
                             "status": "negotiation disagreement",
                             "model_calls": receipt.get("model_calls")})
            continue
        if outcome == "language_held_out_failed":
            failures.append({"slot": name, "domain": "language",
                             "status": "held-out evaluation failed",
                             "score": receipt.get("independent_evaluation", {}).get("passed")})
            continue
        if outcome == "language_worker_failed":
            failures.append({"slot": name, "domain": "language",
                             "status": "worker failed", "reason": receipt.get("reason"),
                             "model_calls": receipt.get("model_calls")})
            continue
        if outcome not in {"verified_learning", "completed", "program_not_synthesized",
                           "held_out_failed", "no_agreement", "curriculum_complete"}:
            failures.append({"slot": name, "status": status, "model_calls": receipt.get("model_calls")})
            continue
        if outcome == "verified_learning":
            verified.append({
                "skill": receipt.get("skill"), "stage": receipt.get("stage"),
                "score": receipt.get("independent_evaluation", {}).get("score"),
            })
    latest_checkpoint = (directory / "language-000" / "episode.graph"
                         if (directory / "language-000" / "episode.graph").is_file() else
                         next((directory / slot["slot"] / "episode.graph"
                               for slot in reversed(current["slots"])
                               if (directory / slot["slot"] / "episode.graph").is_file()), None))
    cumulative = []
    cumulative_language = []
    language_attempts = []
    if latest_checkpoint:
        nodes = json.loads(latest_checkpoint.read_text())["graph"]["nodes"]
        records = [node["attrs"] for node in nodes
                   if node["type"] == "QwenCurriculumRecord"
                   and node["attrs"].get("status") == "verified"]
        by_skill = {}
        for record in records:
            skill = record.get("skill", "unknown")
            item = by_skill.setdefault(skill, {
                "skill": skill, "verified_records": 0,
                "latest_stage": record.get("stage"), "latest_score": None,
            })
            item["verified_records"] += 1
            item["latest_stage"] = record.get("stage")
            item["latest_score"] = {"passed": record.get("held_out_passed"),
                                    "total": record.get("held_out_total")}
        cumulative = {"total_records": len(records), "by_skill": list(by_skill.values())}

        language_records = [node["attrs"] for node in nodes
                            if node["type"] == "QwenLanguageRecord"
                            and node["attrs"].get("status") == "verified"]
        if language_records:
            last = language_records[-1]
            cumulative_language = [{
                "skill": last.get("skill"), "verified_cycles": len(language_records),
                "latest_cycle": last.get("cycle"),
                "latest_score": {"passed": last.get("held_out_passed"),
                                 "total": last.get("held_out_total")},
                "rule": last.get("rule"),
            }]
        attempts = [node["attrs"] for node in nodes if node["type"] == "QwenLanguageAttempt"]
        language_attempts = [{
            "outcome": item.get("outcome"), "skill": item.get("skill"),
            "failure_reason": item.get("failure_reason"),
            "proposed_rule": item.get("proposed_rule"),
        } for item in attempts[-5:]]
    return {
        "verified_learning_this_run": verified,
        "verified_language_learning_this_run": language_verified,
        "cumulative_verified_skills": cumulative,
        "cumulative_verified_language_skills": cumulative_language,
        "language_attempts": language_attempts,
        "failed_slots": failures,
    }


def publish_text(directory, summary):
    paths = [directory / "qwen-status.txt", directory.parent.parent / "qwen-status.txt"]
    for path in paths:
        temporary = path.with_suffix(".txt.tmp")
        with temporary.open("w", encoding="utf-8") as output:
            output.write(summary.strip() + "\n")
            output.flush()
            os.fsync(output.fileno())
        temporary.replace(path)


def update_summary(directory, current, model):
    evidence = learning_evidence(directory, current)
    report = {**current, "learning": evidence, "summary": None, "summary_source": "unavailable"}
    if model:
        environment = dict(os.environ)
        environment.pop(CALL_JOURNAL_ENV, None)
        try:
            result = subprocess.run(
                [sys.executable, "-m", "scripts.qwen_batch_status", "--summarize"],
                input=json.dumps({**current, "learning": evidence}), env=environment, capture_output=True,
                text=True, check=True, timeout=45,
            )
            report.update(summary=json.loads(result.stdout), summary_source="qwen4")
        except (OSError, ValueError, subprocess.SubprocessError):
            report["summary_source"] = "qwen_unavailable"
    else:
        report["summary_source"] = "disabled"
    publish_text(directory, report["summary"] or "Qwen learning summary unavailable. See qwen-status.json for the recorded learning evidence.")
    publish_receipt(directory / "qwen-status.json", report)


def monitor(directory, requested, model):
    next_summary = monotonic() + SUMMARY_SECONDS
    current = snapshot(directory, requested, "running")
    append_status(directory, current)
    fixed_status = directory.parent.parent / "qwen-status.txt"
    if not fixed_status.exists():
        publish_text(directory, "Learning summary pending. No results have been summarized for this run yet.")
    publish_receipt(directory / "qwen-status.json", {
        **current, "summary": None, "summary_source": "pending" if model else "disabled",
    })
    while True:
        ready, _, _ = select.select([sys.stdin], [], [], HEARTBEAT_SECONDS)
        if ready:
            line = sys.stdin.readline()
            state = line.strip() if line else "interrupted"
            current = snapshot(directory, requested, state)
            append_status(directory, current)
            update_summary(directory, current, model)
            return
        current = snapshot(directory, requested, "running")
        append_status(directory, current)
        if monotonic() >= next_summary:
            update_summary(directory, current, model)
            next_summary = monotonic() + SUMMARY_SECONDS


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path, nargs="?")
    parser.add_argument("--episodes", type=int)
    parser.add_argument("--no-model", action="store_true")
    parser.add_argument("--summarize", action="store_true")
    args = parser.parse_args()
    if args.summarize:
        print(json.dumps(QwenTeacher().summarize_status(json.load(sys.stdin))))
        return
    monitor(args.directory, args.episodes, not args.no_model)


if __name__ == "__main__":
    main()
