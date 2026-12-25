#!/usr/bin/env python3
"""Run the first bounded developmental-dialogue wiring diagnostic.

It copies a conversation-profile checkpoint into two isolated Jabberwock
clones, verifies each daemon resumed that exact snapshot, records a disposable
Qwen-free baseline, then runs one Qwen-partner exchange. It stops immediately
if ordinary conversation does not reach typed episodic learning and retrieval.
Production services and checkpoints are read-only inputs.
"""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import shutil
import sys
import subprocess
from datetime import datetime, timezone
from urllib.parse import urlencode

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "runners" / "dsl" / "python"))
sys.path.insert(1, str(ROOT))

from domains.qwen_teacher import MODEL, QwenTeacher
from scripts.qwen_bulk_conversation_panel import _Clone

DEFAULT_CHECKPOINT_DIR = Path.home() / ".local/state/jabberwock-local-qwen/checkpoints"
DEFAULT_OUTPUT = Path.home() / ".cache/ocelot/qwen-developmental-pilot"
MANIFEST = ROOT / "data/curricula/qwen_developmental_conversation_v1.json"


def digest(path: Path) -> str:
    value = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            value.update(block)
    return value.hexdigest()


def classify_path(counts: dict[str, int]) -> str:
    """Classify newly produced ordinary-dialogue wiring from graph deltas."""
    if counts.get("episodic_events", 0) > 0 and counts.get("memory_retrieval_requests", 0) > 0:
        return "typed_experience_and_retrieval_present"
    if counts.get("episodic_events", 0) > 0:
        return "blocked_after_typed_experience_storage"
    if counts.get("legacy_message_episodes", 0) > 0:
        return "blocked_after_legacy_episode_storage"
    if counts.get("messages", 0) > 0:
        return "blocked_after_message_recording"
    return "blocked_before_turn_recording"


def _nodes(clone: _Clone, node_type: str) -> list[dict]:
    rows = []
    offset = 0
    total = None
    while total is None or offset < total:
        query = urlencode({"type": node_type, "offset": offset, "limit": 1000})
        report = clone.get("/api/debug/graph/nodes?" + query, timeout=30)
        if not report.get("ok"):
            raise RuntimeError(f"graph node read failed for {node_type}: {report!r}")
        page = list(report.get("nodes") or [])
        total = int(report.get("total") or 0)
        rows.extend(page)
        if not page:
            break
        offset += len(page)
    return rows


def graph_evidence(clone: _Clone) -> dict:
    episodes = _nodes(clone, "Episode")
    messages = _nodes(clone, "Message")
    events = _nodes(clone, "EpisodicEvent")
    requests = _nodes(clone, "MemoryRetrievalRequest")
    supports = _nodes(clone, "SemanticSupport")
    recalls = _nodes(clone, "RecallCandidate")
    recall_receipts = _nodes(clone, "ConversationRecallReceipt")
    memory_policies = _nodes(clone, "EpisodicMemoryPolicy")
    optional_policies = {
        node_type: _nodes(clone, node_type)
        for node_type in (
            "SleepRegimePolicy", "ConsolidationSchedulerPolicy",
            "PersistentConsolidationPolicy", "LearningMemoryBudgetPolicy",
        )
    }
    rule_history = _nodes(clone, "RuleFiringHistory")
    return {
        "counts": {
            "messages": len(messages),
            "legacy_message_episodes": sum(
                row.get("attrs", {}).get("memory_architecture") == "legacy_message_episode"
                for row in episodes
            ),
            "episodic_events": len(events),
            "memory_retrieval_requests": len(requests),
            "semantic_supports": len(supports),
            "recall_candidates": len(recalls),
            "conversation_recall_receipts": len(recall_receipts),
            "episodic_memory_policies": len(memory_policies),
            "rule_firing_history_nodes": len(rule_history),
            **{node_type: len(rows) for node_type, rows in optional_policies.items()},
        },
        "episode_ids": [int(row["id"]) for row in episodes],
        "rule_firing_history": [row.get("attrs", {}) for row in rule_history],
        "path_status": None,
        "latest_messages": [
            {"id": row.get("id"), "from": row.get("attrs", {}).get("from"),
             "text": str(row.get("attrs", {}).get("text") or "")[:1000],
             "reply_source": row.get("attrs", {}).get("reply_source"),
             "communication_route": row.get("attrs", {}).get("communication_route")}
            for row in messages[-8:]
        ],
        "policy_attrs": [row.get("attrs", {}) for row in memory_policies],
        "conversation_recall_receipts": [
            row.get("attrs", {}) for row in recall_receipts
        ],
        "optional_policy_attrs": {
            node_type: [row.get("attrs", {}) for row in rows]
            for node_type, rows in optional_policies.items()
        },
    }


def _turn(clone: _Clone, text: str) -> dict:
    before = graph_evidence(clone)
    reply = clone.chat(text)
    evidence = graph_evidence(clone)
    deltas = {
        key: evidence["counts"].get(key, 0) - before["counts"].get(key, 0)
        for key in evidence["counts"]
    }
    new_episodes = sorted(set(evidence["episode_ids"]) - set(before["episode_ids"]))
    episode_provenance = []
    for episode_id in new_episodes:
        detail = clone.get(f"/api/debug/graph/nodes/{episode_id}", timeout=30)
        episode_provenance.append(detail)
    turn_id = (clone.trace_events[-1] or {}).get("turn_id") if clone.trace_events else None
    firing = [row for row in evidence["rule_firing_history"]
              if row.get("last_inbound_message_id") == turn_id]
    if not firing:
        firing = [row for row in evidence["rule_firing_history"]
                  if any(row.get("last_inbound_message_id") == int(message["id"])
                         and message.get("attrs", {}).get("from") == "interlocutor"
                         for message in evidence["latest_messages"])]
    evidence["deltas"] = deltas
    evidence["path_status"] = classify_path(deltas)
    return {"input": text, "reply": reply, "before": before["counts"],
            "evidence": evidence, "new_episode_provenance": episode_provenance,
            "current_turn_rule_firing_history": firing,
            "trace": clone.trace_events[-1] if clone.trace_events else None}


def _qwen_partner_turn(teacher: QwenTeacher, journal: Path, situation: dict,
                       dialogue_history: list[dict] | None = None) -> tuple[str, dict]:
    teacher.call_journal_path = str(journal)
    facts = "\n".join(f"- {fact}" for fact in situation["starting_facts"])
    prompt = (
        "You are a person having an ordinary collaborative conversation with a planning partner. "
        "Use the situation below as shared context. Say one complete, natural next utterance adapted "
        "to the partner's last reply, in no more than 35 words. Ask or explain naturally; do not give "
        "a lecture, list hidden tests, or mention that this is an experiment.\n\nSituation:\n" + facts
    )
    messages = [{
        "role": "system",
        "content": "Write one complete spoken sentence in at most 35 words. Never stop mid-sentence.",
    }, {"role": "user", "content": prompt}]
    messages.extend(dialogue_history or [])
    response = teacher._complete({
        "model": MODEL,
        "messages": messages,
        "temperature": 0.5,
        "max_tokens": 256,
    })
    choice = response["choices"][0]
    text = str(choice["message"].get("content") or "").strip()
    if not text:
        raise RuntimeError("Qwen returned an empty partner utterance")
    if choice.get("finish_reason") != "stop":
        raise RuntimeError(
            f"Qwen partner utterance was incomplete ({choice.get('finish_reason')})")
    return text, {
        "model": MODEL,
        "usage": response.get("usage") or {},
        "finish_reason": choice.get("finish_reason"),
        "prompt_sha256": hashlib.sha256(prompt.encode("utf-8")).hexdigest(),
        "generation_count": 1,
    }


def _new_clone(snapshot: Path, root: Path, name: str) -> _Clone:
    directory = root / name
    directory.mkdir(parents=True, exist_ok=False)
    return _Clone(snapshot, directory)


def run(checkpoint_dir: Path, output_dir: Path) -> dict:
    manifest = json.loads(MANIFEST.read_text(encoding="utf-8"))
    output_dir.mkdir(parents=True, exist_ok=False)
    checkpoint_candidates = sorted(
        checkpoint_dir.glob("snapshot-*.save"), key=lambda path: path.stat().st_mtime_ns,
    )
    if not checkpoint_candidates:
        raise RuntimeError(f"no snapshot-*.save found in {checkpoint_dir}")
    source = checkpoint_candidates[-1]
    rollback_dir = output_dir / "rollback"
    rollback_dir.mkdir()
    rollback = rollback_dir / source.name
    shutil.copy2(source, rollback)
    baseline_digest = digest(rollback)
    teacher = QwenTeacher()
    teacher.verify_model()

    report = {
        "schema": "qwen_developmental_conversation_pilot.v1",
        "started_at": datetime.now(timezone.utc).isoformat(),
        "git_revision": subprocess.run(
            ["git", "-C", str(ROOT), "rev-parse", "HEAD"],
            check=True, capture_output=True, text=True,
        ).stdout.strip(),
        "manifest": str(MANIFEST.relative_to(ROOT)),
        "manifest_sha256": digest(MANIFEST),
        "checkpoint_source": str(source),
        "rollback_copy": str(rollback),
        "checkpoint_sha256": baseline_digest,
        "profile": "conversation",
        "model": MODEL,
        "limits": manifest["limits"],
        "baseline": None,
        "teaching_diagnostic": None,
    }

    # Baseline is a disposable clone and its state is never used for teaching.
    baseline = _new_clone(rollback, output_dir, "baseline")
    try:
        baseline.ready()
        baseline_first = _turn(
            baseline,
            "The blue tent fits four people.",
        )
        baseline_probe = _turn(
            baseline, "What did I say about the tent?",
        )
        report["baseline"] = {
            "experience_turn": baseline_first,
            "recall_probe": baseline_probe,
            "resume_receipt": next(
                (line.strip() for line in (output_dir / "baseline/daemon.log").read_text(
                    encoding="utf-8", errors="replace").splitlines()
                 if "resumed <-" in line), None),
        }
    finally:
        baseline.close()

    baseline_status = report["baseline"]["recall_probe"]["evidence"]["path_status"]
    if baseline_status != "typed_experience_and_retrieval_present":
        report["stop_reason"] = (
            "two-turn baseline did not reach typed episodic experience and retrieval; "
            "stopping before Qwen teaching calls"
        )
        report["finished_at"] = datetime.now(timezone.utc).isoformat()
        report_path = output_dir / "report.json"
        report_path.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        return report

    # This branch is intentionally behind the graph-evidence gate. It runs
    # one short interactive dialogue so Qwen adapts its second utterance to
    # Jabberwock's actual first response.
    learner = _new_clone(rollback, output_dir, "teaching")
    try:
        learner.ready()
        situation = next(item for item in manifest["situations"]
                         if item["id"] == "trip_tent_capacity")
        journal = output_dir / "qwen-calls.jsonl"
        partner1, call1 = _qwen_partner_turn(teacher, journal, situation)
        exchange1 = _turn(learner, partner1)
        partner2, call2 = _qwen_partner_turn(
            teacher, journal, situation, [
                {"role": "assistant", "content": partner1},
                {"role": "user", "content": exchange1["reply"]},
            ])
        exchange2 = _turn(learner, partner2)
        report["teaching_diagnostic"] = {
            "dialogue": [
                {"partner_utterance": partner1, "qwen_call": call1,
                 "exchange": exchange1},
                {"partner_utterance": partner2, "qwen_call": call2,
                 "exchange": exchange2},
            ],
            "qwen_generations": 2,
            "resume_receipt": next(
                (line.strip() for line in (output_dir / "teaching/daemon.log").read_text(
                    encoding="utf-8", errors="replace").splitlines()
                 if "resumed <-" in line), None),
        }
    except Exception as exc:
        journal = output_dir / "qwen-calls.jsonl"
        report["teaching_diagnostic"] = {
            "status": "incomplete",
            "error": f"{type(exc).__name__}: {str(exc)[:500]}",
            "call_journal": (journal.read_text(encoding="utf-8")
                             if journal.exists() else ""),
        }
        report["stop_reason"] = (
            "teacher or teaching-clone turn was incomplete; no outcome credited")
        report["finished_at"] = datetime.now(timezone.utc).isoformat()
        (output_dir / "report.json").write_text(
            json.dumps(report, indent=2, ensure_ascii=False) + "\n",
            encoding="utf-8")
        return report
    finally:
        learner.close()

    saved_candidates = sorted(
        (output_dir / "teaching/checkpoints").glob("snapshot-*.save"),
        key=lambda path: path.stat().st_mtime_ns,
    )
    if not saved_candidates:
        report["stop_reason"] = (
            "teaching clone did not save a checkpoint; post-reload recall could not be tested")
        report["finished_at"] = datetime.now(timezone.utc).isoformat()
        (output_dir / "report.json").write_text(
            json.dumps(report, indent=2, ensure_ascii=False) + "\n",
            encoding="utf-8")
        return report
    saved = saved_candidates[-1]
    retained_dir = output_dir / "retained_teaching_checkpoint"
    retained_dir.mkdir()
    retained = retained_dir / saved.name
    shutil.copy2(saved, retained)
    retained_digest = digest(retained)

    # Exercise the retained episode after a real daemon checkpoint/reload with
    # the learner's teacher transport disabled by _Clone's --no-llm profile.
    before_qwen_calls = sum(
        json.loads(line).get("status") == "dispatched"
        for line in (output_dir / "qwen-calls.jsonl").read_text(
            encoding="utf-8").splitlines() if line.strip())
    resumed = _new_clone(retained, output_dir, "post_reload")
    try:
        resumed.ready()
        recall_turn = _turn(resumed, "What did you say about the tent?")
        after_qwen_calls = sum(
            json.loads(line).get("status") == "dispatched"
            for line in (output_dir / "qwen-calls.jsonl").read_text(
                encoding="utf-8").splitlines() if line.strip())
        report["post_reload"] = {
            "checkpoint": str(retained),
            "checkpoint_sha256": retained_digest,
            "resume_receipt": next(
                (line.strip() for line in (output_dir / "post_reload/daemon.log").read_text(
                    encoding="utf-8", errors="replace").splitlines()
                 if "resumed <-" in line), None),
            "qwen_generations_during_probe": after_qwen_calls - before_qwen_calls,
            "probe": recall_turn,
        }
    finally:
        resumed.close()
    report["stop_reason"] = (
        "completed two interactive exchanges and a Qwen-free recall probe after reload; "
        "no curriculum expansion started")
    report["finished_at"] = datetime.now(timezone.utc).isoformat()
    (output_dir / "report.json").write_text(
        json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return report


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--checkpoint-dir", type=Path, default=DEFAULT_CHECKPOINT_DIR)
    parser.add_argument("--output-dir", type=Path, default=None)
    args = parser.parse_args()
    output = args.output_dir or DEFAULT_OUTPUT / datetime.now().strftime("%Y%m%d-%H%M%S")
    report = run(args.checkpoint_dir, output)
    print(json.dumps({
        "output_dir": str(output), "stop_reason": report.get("stop_reason"),
        "baseline_status": (report.get("baseline", {}).get("recall_probe", {})
                            .get("evidence", {}).get("path_status")),
        "qwen_generations": (report.get("teaching_diagnostic") or {})
                            .get("qwen_generations", 0),
        "report": str(output / "report.json"),
    }, indent=2))


if __name__ == "__main__":
    main()
