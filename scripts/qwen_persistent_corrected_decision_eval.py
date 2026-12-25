#!/usr/bin/env python3
"""Qwen-free decisions from corrected reports after interruption/reload."""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "runners/dsl/python"), str(ROOT)]
from domains.persistent_conversation import (  # noqa: E402
    begin_session, record_independent_dialogue_verification,
)
from scripts.qwen_persistent_reported_scope_controls import TRAINED  # noqa: E402
from substrate.world_adapter import WorldAdapter  # noqa: E402

QUERY = "Should we schedule around a six o'clock ferry departure?"
INTERRUPTION = "The paintbrushes are stored in the shed."
CASES = (
    {"id": "corrected_six_verified", "old": "five", "new": "six",
     "verification": "The ferry leaves at six.",
     "expected_basis": "persistent_decision_from_independent_verification",
     "expected": ("independent verification", "six", "supported")},
    {"id": "corrected_seven_verified", "old": "six", "new": "seven",
     "verification": "The ferry leaves at seven.",
     "expected_basis": "persistent_decision_rejects_independently_verified_mismatch",
     "expected": ("seven", "not six", "not supported")},
    {"id": "corrected_seven_unverified", "old": "six", "new": "seven",
     "verification": None,
     "expected_basis": "persistent_decision_withheld_unverified_evidence",
     "expected": ("not established", "seven")},
)


def _one(case: dict, scratch: Path) -> dict:
    agent = WorldAdapter.load(TRAINED)
    agent.s.set_attr(agent.agent, "local_qwen_teacher_enabled", 0)
    session_id = "corrected-decision:" + case["id"]
    begin_session(agent, session_id)
    first = ("Nora thinks the ferry is running, but says the ferry leaves at "
             f"{case['old']}.")
    correction = (f'Actually, when I said "the ferry leaves at {case["old"]}", '
                  f'I meant "the ferry leaves at {case["new"]}".')
    turns = [(first, "ScenarioSource"), (INTERRUPTION, "Neighbor"),
             (correction, "ScenarioSource")]
    transcript = []
    for text, speaker in turns:
        transcript.append({"speaker": speaker, "text": text,
                           "reply": agent.converse(text, speaker=speaker)})

    reports = [p for p in agent.s.nodes("Proposition")
               if agent.s.node(p)["attrs"].get("session_id") == session_id
               and agent.s.node(p)["attrs"].get("predicate") == "reported_speech"]
    current = [p for p in reports
               if agent.s.node(p)["attrs"].get("revision_status") == "current"]
    historical = [p for p in reports
                  if agent.s.node(p)["attrs"].get("revision_status")
                  == "superseded_but_retained"]
    if len(current) != 1 or len(historical) != 1:
        raise AssertionError(
            f"expected one current and one historical report; got {len(current)}/{len(historical)}")
    receipt_id = None
    if case["verification"]:
        receipt = record_independent_dialogue_verification(
            agent, current[0], verifier="Harbor Board live departure sensor",
            verified_content=case["verification"],
            evidence_reference="fixture:" + case["id"],
            observed_at="2026-12-17T05:00:00+11:00")
        receipt_id = int(receipt.value)

    rules_before = len(agent.inner.export_rules())
    save_path = scratch / f"{case['id']}.save"
    agent.save(save_path)
    agent = WorldAdapter.load(save_path)
    agent.s.set_attr(agent.agent, "local_qwen_teacher_enabled", 0)
    begin_session(agent, session_id)
    answer = agent.converse(QUERY, speaker="IndependentEvaluator")
    query_message = next(m for m in reversed(list(agent.s.nodes("Message")))
                         if agent.s.node(m)["attrs"].get("from") == "interlocutor"
                         and agent.s.node(m)["attrs"].get("text") == QUERY)
    attrs = agent.s.node(query_message)["attrs"]
    plan_id = attrs.get("persistent_conversation_answer_plan_id")
    plans = [p for p in agent.s.nodes("PersistentConversationAnswerPlan")
             if plan_id is not None and int(p.value) == int(plan_id)]
    plan = plans[0] if len(plans) == 1 else None
    evidence = list(agent.inner.neighbours(plan, "based_on_persistent_proposition")) if plan else []
    evidence_rows = [{
        "id": int(p.value),
        "content": agent.s.node(p)["attrs"].get("content_surface"),
        "revision_status": agent.s.node(p)["attrs"].get("revision_status"),
        "source_message_ids": [int(m.value) for m in agent.inner.neighbours(
            p, "supported_by_source_message")],
        "receipt_ids": [int(r.value) for r in agent.inner.neighbours(
            p, "has_independent_verification_receipt")],
    } for p in evidence]
    rules_after = len(agent.inner.export_rules())
    basis = agent.s.node(plan)["attrs"].get("basis") if plan else None
    answer_ok = all(term.casefold() in answer.casefold()
                    for term in case["expected"])
    current_id = int(current[0].value)
    pass_result = (
        answer_ok and basis == case["expected_basis"]
        and attrs.get("communication_route") == "persistent_conversation_graph"
        and current_id in {row["id"] for row in evidence_rows}
        and all(row["revision_status"] != "superseded_but_retained"
                for row in evidence_rows)
        and (receipt_id is None or any(
            receipt_id in row["receipt_ids"] for row in evidence_rows))
        and rules_before == rules_after)
    return {
        "case_id": case["id"], "turns": transcript,
        "query": QUERY, "answer": answer,
        "expected_basis": case["expected_basis"], "basis": basis,
        "expected_answer_terms": list(case["expected"]),
        "answer_content_pass": answer_ok,
        "route": attrs.get("communication_route"),
        "current_report_id": current_id,
        "historical_report_id": int(historical[0].value),
        "evidence": evidence_rows, "verification_receipt_id": receipt_id,
        "post_reload": True, "qwen_disconnected": True,
        "rule_count_before_reload": rules_before,
        "rule_count_after_reload": rules_after,
        "passed": bool(pass_result),
    }


def run(output: Path) -> dict:
    if output.exists():
        raise FileExistsError(output)
    started = time.monotonic()
    with tempfile.TemporaryDirectory(prefix="qwen-corrected-decision-") as tmp:
        results = [_one(case, Path(tmp)) for case in CASES]
    report = {
        "schema": "qwen_persistent_corrected_decision.v1",
        "status": "completed", "qwen_connected": False,
        "checkpoint": str(TRAINED.relative_to(ROOT)),
        "checkpoint_sha256": hashlib.sha256(TRAINED.read_bytes()).hexdigest(),
        "implementation_sha256": hashlib.sha256(
            (ROOT / "domains/persistent_conversation.py").read_bytes()).hexdigest(),
        "adapter_sha256": hashlib.sha256(
            (ROOT / "substrate/world_adapter.py").read_bytes()).hexdigest(),
        "wall_seconds": round(time.monotonic() - started, 3),
        "results": results,
        "score": {"passed": sum(row["passed"] for row in results),
                  "total": len(results)},
        "interpretation": (
            "The same corrected report construction is used in all cases. The independent "
            "evidence supports six in one case, rejects six when the current correction is "
            "seven in another, and the unverified current report is withheld in the third. "
            "The selected answer uses the current report and excludes its superseded history. "
            "This is a bounded decision-transfer test, not a broad reasoning benchmark."),
        "rerun": "PYTHONPATH=./runners/dsl/python:. python scripts/qwen_persistent_corrected_decision_eval.py --output /tmp/qwen-corrected-decision.json",
    }
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n")
    print(json.dumps({"report": str(output), "score": report["score"],
                      "wall_seconds": report["wall_seconds"]}, indent=2))
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, required=True)
    run(parser.parse_args().output)
