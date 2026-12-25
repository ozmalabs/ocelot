#!/usr/bin/env python3
"""Qwen-free ten-exchange dialogue cycle on an isolated promoted live copy.

Session A (8 exchanges) tests retained-fact retrieval in the original orchard
conversation. Session B (2 exchanges + 3 probes) tests learned-operation
transfer to fresh holder/content in a different domain. The two scores are
reported separately; a retained-fact answer is never counted as grammar or
operation transfer.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import tempfile
import time
from pathlib import Path

from domains.persistent_conversation import begin_session
from scripts.qwen_persistent_orchard_paraphrase_eval import (
    _has_attitude, _has_report, _message, _normal, _query, _snapshot,
    _source_linked,
)
from substrate.world_adapter import WorldAdapter

ROOT = Path(__file__).resolve().parents[1]
MANIFEST = ROOT / "data/curricula/qwen_persistent_live_dialogue_cycle_20261217.json"
DEFAULT_CHECKPOINT = ROOT / "evaluation/reports/qwen_persistent_promoted_live_strict_booted_20261217.save"


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _disable_ops(agent):
    for typ in ("LearnedPropositionCommitmentConstruction",
                "LearnedPropositionDiscourseModifier",
                "LearnedQuotedRepairConstruction"):
        for node in agent.s.nodes(typ):
            agent.s.set_attr(node, "status", "withdrawn")


def _session(agent, spec, arm, transcript):
    session_id = spec["id"] + ":" + arm
    begin_session(agent, session_id)
    rows = []
    ids = set()
    for index, turn in enumerate(spec["turns"], start=1):
        speaker = f"{turn.get('speaker') or 'Source'}:{arm}:{session_id}"
        reply = agent.converse(str(turn["text"]), speaker=speaker)
        message = _message(agent, str(turn["text"]))
        ids.add(int(message.value)) if message else None
        rows.append({"turn": index, "text": turn["text"], "reply": reply,
                     "message_id": int(message.value) if message else None})
        transcript.append({"session": session_id, "turn": index,
                           "utterance": turn["text"], "reply": reply})
    return session_id, rows, ids


def _run_arm(checkpoint, arm, manifest, scratch):
    agent = WorldAdapter.load(checkpoint)
    agent.s.set_attr(agent.agent, "local_qwen_teacher_enabled", 0)
    if arm == "withdrawn":
        _disable_ops(agent)
    path = scratch / f"cycle-{arm}.save"
    agent.save(path)
    resumed = WorldAdapter.load(path)
    resumed.s.set_attr(resumed.agent, "local_qwen_teacher_enabled", 0)
    transcript = []
    a_spec = manifest["session_a"]
    b_spec = manifest["session_b"]
    a_begin_session, a_turns, a_ids = _session(resumed, a_spec, arm, transcript)
    resumed.converse(manifest["interruption"], speaker=f"Neighbor:{arm}")
    b_begin_session, b_turns, b_ids = _session(resumed, b_spec, arm, transcript)
    resumed.converse(manifest["interruption"], speaker=f"Neighbor:{arm}")
    rules_before = len(resumed.inner.export_rules())
    resumed.save(path)
    resumed = WorldAdapter.load(path)
    resumed.s.set_attr(resumed.agent, "local_qwen_teacher_enabled", 0)
    rules_after = len(resumed.inner.export_rules())
    begin_session(resumed, a_begin_session)
    a_snapshot = _snapshot(resumed, a_begin_session)
    a_queries = []
    for spec in a_spec["retrieval_queries"]:
        result = _query(resumed, spec["text"], f"Evaluator:{arm}:A")
        result["contains_expected"] = all(
            _normal(n) in _normal(result["answer"]) for n in spec["contains"])
        a_queries.append((spec, result))
    begin_session(resumed, b_begin_session)
    b_snapshot = _snapshot(resumed, b_begin_session)
    b_queries = []
    for spec in b_spec["transfer_queries"]:
        result = _query(resumed, spec["text"], f"Evaluator:{arm}:B")
        result["contains_expected"] = all(
            _normal(n) in _normal(result["answer"]) for n in spec["contains"])
        b_queries.append((spec, result))

    trained_like = arm == "trained"
    checks = {
        "ten_exchanges": len(a_turns) + len(b_turns) == 10,
        "full_rule_reload": rules_before == rules_after,
        "raw_messages_survive": all(resumed.s.has_node(
            next((m for m in resumed.s.nodes("Message")
                  if int(m.value) == row["message_id"]), None))
            for row in a_turns + b_turns if row["message_id"] is not None),
    }
    retrieval_checks = {}
    transfer_checks = {}
    if trained_like:
        retrieval_checks["a_tessa_belief"] = (
            _has_attitude(a_snapshot, {"holder": "Tessa",
                                      "commitment": "belief",
                                      "content_contains": "north store is safe"})
            and _source_linked(a_snapshot, "Tessa", "north store is safe", a_ids))
        retrieval_checks["a_tessa_report"] = (
            _has_report(a_snapshot, {
                "holder": "Tessa",
                "content_contains": "hold off until Hugo gets a chance",
                "source_binding": "pronoun_inherits_previous_clause_subject"})
            and _source_linked(a_snapshot, "Tessa",
                               "hold off until Hugo gets a chance", a_ids))
        acorr = a_snapshot["corrections"][0] if len(a_snapshot["corrections"]) == 1 else None
        retrieval_checks["a_correction"] = bool(
            acorr and acorr.get("correction_alignment")
            == "unique_same_speaker_quoted_antecedent"
            and "hold off until Hugo" in str(acorr.get("superseded_proposition"))
            and "Maren should check it" in str(acorr.get("corrected_proposition")))
        for spec, result in a_queries:
            retrieval_checks[f"a_query_{spec['id']}"] = bool(
                result["contains_expected"]
                and result["route"] == "persistent_conversation_graph"
                and result["evidence_source_message_ids"]
                and set(result["evidence_source_message_ids"]).issubset(a_ids))
        transfer_checks["b_nadia_belief"] = (
            _has_attitude(b_snapshot, {"holder": "Nadia",
                                       "commitment": "belief",
                                       "content_contains": "library roof is sound"})
            and _source_linked(b_snapshot, "Nadia", "library roof is sound", b_ids))
        transfer_checks["b_nadia_report"] = (
            _has_report(b_snapshot, {
                "holder": "Nadia",
                "content_contains": "close the skylights before the storm",
                "source_binding": "pronoun_inherits_previous_clause_subject"})
            and _source_linked(b_snapshot, "Nadia",
                               "close the skylights before the storm", b_ids))
        bcorr = b_snapshot["corrections"][0] if len(b_snapshot["corrections"]) == 1 else None
        transfer_checks["b_correction"] = bool(
            bcorr and bcorr.get("correction_alignment")
            == "unique_same_speaker_quoted_antecedent"
            and "close the skylights before the storm" in str(bcorr.get("superseded_proposition"))
            and "ask Owen to inspect" in str(bcorr.get("corrected_proposition")))
        for spec, result in b_queries:
            transfer_checks[f"b_query_{spec['id']}"] = bool(
                result["contains_expected"]
                and result["route"] == "persistent_conversation_graph"
                and result["evidence_source_message_ids"]
                and set(result["evidence_source_message_ids"]).issubset(b_ids))
    else:
        retrieval_checks["withdrawn_no_acquired_attitudes"] = len(
            a_snapshot["attitudes"]) == 0
        retrieval_checks["withdrawn_no_corrections"] = len(
            a_snapshot["corrections"]) == 0
        transfer_checks["withdrawn_no_acquired_transfer_attitudes"] = len(
            b_snapshot["attitudes"]) == 0
        transfer_checks["withdrawn_no_transfer_corrections"] = len(
            b_snapshot["corrections"]) == 0
        for spec, result in a_queries:
            retrieval_checks[f"a_query_{spec['id']}_withheld"] = not (
                result["contains_expected"]
                and result["route"] == "persistent_conversation_graph")
        for spec, result in b_queries:
            transfer_checks[f"b_query_{spec['id']}_withheld"] = not (
                result["contains_expected"]
                and result["route"] == "persistent_conversation_graph")
    checks.update({f"retrieval:{k}": v for k, v in retrieval_checks.items()})
    checks.update({f"transfer:{k}": v for k, v in transfer_checks.items()})
    return {
        "arm": arm,
        "session_a": {"id": a_begin_session, "turns": a_turns,
                      "snapshot": a_snapshot,
                      "queries": [r for _s, r in a_queries]},
        "session_b": {"id": b_begin_session, "turns": b_turns,
                      "snapshot": b_snapshot,
                      "queries": [r for _s, r in b_queries]},
        "retrieval_score": {"passed": sum(retrieval_checks.values()),
                            "total": len(retrieval_checks)},
        "transfer_score": {"passed": sum(transfer_checks.values()),
                           "total": len(transfer_checks)},
        "checks": checks, "passed": all(checks.values()),
        "rules_before_save": rules_before, "rules_after_reload": rules_after,
        "transcript": transcript,
    }


def run(checkpoint: Path, output: Path, manifest_path: Path = MANIFEST) -> dict:
    if output.exists():
        raise FileExistsError(output)
    manifest = json.loads(manifest_path.read_text())
    started = time.monotonic()
    arms = {}
    with tempfile.TemporaryDirectory(prefix="qwen-live-cycle-") as tmp:
        scratch = Path(tmp)
        for arm in ("trained", "withdrawn"):
            arms[arm] = _run_arm(checkpoint, arm, manifest, scratch)
    report = {
        "schema": "qwen_persistent_live_dialogue_cycle.v1",
        "status": "completed",
        "qwen_connected": False,
        "qwen_calls": 0,
        "checkpoint": str(checkpoint),
        "checkpoint_sha256": sha(checkpoint),
        "manifest": str(manifest_path.relative_to(ROOT)),
        "manifest_sha256": sha(manifest_path),
        "arms": arms,
        "retained_fact_retrieval": arms["trained"]["retrieval_score"],
        "learned_operation_transfer": arms["trained"]["transfer_score"],
        "withdrawn_control": {
            "retrieval": arms["withdrawn"]["retrieval_score"],
            "transfer": arms["withdrawn"]["transfer_score"],
            "passed": arms["withdrawn"]["passed"],
        },
        "passed": arms["trained"]["passed"] and arms["withdrawn"]["passed"],
        "wall_seconds": round(time.monotonic() - started, 3),
        "interpretation_limit": (
            "Original-session fact retrieval and fresh-session operation "
            "transfer are scored separately. This is one bounded dialogue "
            "cycle on isolated copies, not a broad open-domain conversation "
            "benchmark."),
    }
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n")
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--checkpoint", type=Path, default=DEFAULT_CHECKPOINT)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--manifest", type=Path, default=MANIFEST)
    args = parser.parse_args()
    print(json.dumps(run(args.checkpoint, args.output, args.manifest),
                     ensure_ascii=False))
