#!/usr/bin/env python3
"""Qwen-free fresh-domain checks for the remaining persistent-plan gaps.

Covers inherited report scope in new domains, misleading/ambiguous
corrections, evidence-sensitive choices, selective withdrawal/restoration,
transcript-only masking, false teacher lessons, and full-rule reload.
"""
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
    register_trusted_dialogue_source,
)
from scripts.qwen_persistent_reported_scope_controls import (  # noqa: E402
    BASE, TRAINED, _construction,
)
from substrate.world_adapter import WorldAdapter  # noqa: E402

MANIFEST = ROOT / "data/curricula/qwen_persistent_plan_gaps_v1.json"


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _content(agent, proposition, edge):
    children = list(agent.inner.neighbours(proposition, edge))
    if len(children) != 1:
        return ""
    return str(agent.s.node(children[0])["attrs"].get("content_surface") or "")


def _message(agent, text):
    return next((m for m in reversed(list(agent.s.nodes("Message")))
                 if agent.s.node(m)["attrs"].get("from") == "interlocutor"
                 and agent.s.node(m)["attrs"].get("text") == text), None)


def _query(agent, text):
    answer = agent.converse(text, speaker="IndependentEvaluator")
    message = _message(agent, text)
    attrs = agent.s.node(message)["attrs"] if message else {}
    plan_id = attrs.get("persistent_conversation_answer_plan_id")
    plans = [p for p in agent.s.nodes("PersistentConversationAnswerPlan")
             if plan_id is not None and int(p.value) == int(plan_id)]
    plan = plans[0] if len(plans) == 1 else None
    evidence_ids = []
    receipt_ids = []
    if plan is not None:
        for proposition in agent.inner.neighbours(
                plan, "based_on_persistent_proposition"):
            evidence_ids.extend(int(m.value) for m in agent.inner.neighbours(
                proposition, "supported_by_source_message"))
            evidence_ids.extend(int(m.value) for m in agent.inner.neighbours(
                proposition, "corrects_message"))
        receipt_ids = [int(r.value) for r in agent.inner.neighbours(
            plan, "based_on_independent_verification_receipt")]
    return {
        "answer": answer,
        "route": attrs.get("communication_route"),
        "plan_id": int(plan.value) if plan is not None else None,
        "basis": agent.s.node(plan)["attrs"].get("basis") if plan else None,
        "evidence_source_message_ids": sorted(set(evidence_ids)),
        "receipt_ids": sorted(set(receipt_ids)),
    }


def _scope_case(checkpoint: Path, case: dict, arm: str, mode: str,
                scratch: Path, index: int) -> dict:
    agent = WorldAdapter.load(checkpoint)
    agent.s.set_attr(agent.agent, "local_qwen_teacher_enabled", 0)
    construction = _construction(agent)
    if mode == "withdrawn":
        if construction is None:
            raise AssertionError("withdrawal arm lacks acquired construction")
        agent.s.set_attr(construction, "status", "withdrawn")
    elif mode == "restored":
        if construction is None:
            raise AssertionError("restoration arm lacks acquired construction")
        agent.s.set_attr(construction, "status", "retained")
    session_id = f"plan-gaps:scope:{arm}:{case['id']}"
    begin_session(agent, session_id)
    replies = [agent.converse(turn, speaker="ScenarioSource")
               for turn in case["turns"]]
    agent.converse("The paintbrushes are stored in the shed.", speaker="Neighbor")
    source_ids = {int(m.value) for m in agent.s.nodes("Message")
                  if agent.s.node(m)["attrs"].get("from") == "interlocutor"
                  and agent.s.node(m)["attrs"].get("text") in case["turns"]}
    raw_count = len([m for m in agent.s.nodes("Message")
                     if agent.s.node(m)["attrs"].get("text") in case["turns"]])
    rules_before = len(agent.inner.export_rules())
    save_path = scratch / f"scope-{index}-{arm}.save"
    agent.save(save_path)
    agent = WorldAdapter.load(save_path)
    agent.s.set_attr(agent.agent, "local_qwen_teacher_enabled", 0)
    begin_session(agent, session_id)
    rules_after = len(agent.inner.export_rules())
    propositions = [p for p in agent.s.nodes("Proposition")
                    if agent.s.node(p)["attrs"].get("session_id") == session_id]
    reports = [p for p in propositions
               if agent.s.node(p)["attrs"].get("predicate") == "reported_speech"]
    attitudes = [p for p in propositions
                 if str(agent.s.node(p)["attrs"].get("predicate") or "")
                 .startswith("attitude:")]

    def report_matches(expected):
        matches = [p for p in reports
                   if str(agent.s.node(p)["attrs"].get("holder") or "").casefold()
                   == expected["source"].casefold()
                   and expected["content_contains"].casefold() in
                   _content(agent, p, "reports_content").casefold()]
        return matches

    report_checks = []
    for expected in case["expected_reports"]:
        matches = report_matches(expected)
        links = (list(agent.inner.neighbours(matches[0], "supported_by_source_message"))
                 if len(matches) == 1 else [])
        report_checks.append({
            "expected": expected,
            "matched_ids": [int(p.value) for p in matches],
            "content": _content(agent, matches[0], "reports_content") if len(matches) == 1 else "",
            "source_binding": (agent.s.node(matches[0])["attrs"].get("source_binding")
                               if len(matches) == 1 else None),
            "epistemic_status": (agent.s.node(matches[0])["attrs"].get("epistemic_status")
                                 if len(matches) == 1 else None),
            "source_message_ids": [int(m.value) for m in links],
            "passed": (len(matches) == 1
                       and agent.s.node(matches[0])["attrs"].get("epistemic_status")
                       == "attributed_not_verified"
                       and len(links) == 1
                       and int(links[0].value) in source_ids),
        })
    attitude_checks = []
    for expected in case["expected_attitudes"]:
        matches = [p for p in attitudes
                   if str(agent.s.node(p)["attrs"].get("holder") or "").casefold()
                   == expected["holder"].casefold()
                   and agent.s.node(p)["attrs"].get("commitment")
                   == expected["commitment"]]
        content = _content(agent, matches[0], "attitude_content") if len(matches) == 1 else ""
        links = (list(agent.inner.neighbours(matches[0], "supported_by_source_message"))
                 if len(matches) == 1 else [])
        attitude_checks.append({
            "expected": expected,
            "matched_ids": [int(p.value) for p in matches],
            "content": content,
            "source_message_ids": [int(m.value) for m in links],
            "passed": (len(matches) == 1
                       and expected["content_contains"].casefold() in content.casefold()
                       and not any(term.casefold() in content.casefold()
                                   for term in expected.get("content_excludes", []))
                       and len(links) == 1
                       and int(links[0].value) in source_ids),
        })
    report_rows = [
        {"id": int(p.value),
         "holder": agent.s.node(p)["attrs"].get("holder"),
         "content": _content(agent, p, "reports_content"),
         "source_binding": agent.s.node(p)["attrs"].get("source_binding"),
         "epistemic_status": agent.s.node(p)["attrs"].get("epistemic_status")}
        for p in reports]
    attitude_rows = [
        {"id": int(p.value), "holder": agent.s.node(p)["attrs"].get("holder"),
         "commitment": agent.s.node(p)["attrs"].get("commitment"),
         "content": _content(agent, p, "attitude_content")}
        for p in attitudes]
    if mode == "transcript_only":
        for proposition in list(agent.s.nodes("Proposition")):
            if agent.s.node(proposition)["attrs"].get("session_id") == session_id:
                agent.s.remove_node(proposition)
    raw_survives = len([m for m in agent.s.nodes("Message")
                        if agent.s.node(m)["attrs"].get("text") in case["turns"]]) == raw_count
    remaining = [p for p in agent.s.nodes("Proposition")
                 if agent.s.node(p)["attrs"].get("session_id") == session_id]
    question = case.get("question")
    query = _query(agent, question) if question else None
    false_facts = []
    for phrase in case.get("must_not_assert") or []:
        false_facts.extend(int(p.value) for p in remaining
                           if phrase.casefold() in str(agent.s.node(p)["attrs"].get(
                               "content_surface") or "").casefold()
                           and agent.s.node(p)["attrs"].get("epistemic_status")
                           == "speaker_asserted_not_verified")
    expected_report_present = bool(case["expected_reports"])
    inherited = bool(case.get("requires_inherited_report"))
    if mode == "transcript_only":
        expected = "abstain_after_session_proposition_mask"
        query_ok = query is None or (
            query["route"] != "persistent_conversation_graph"
            and all(expected_source.casefold() not in query["answer"].casefold()
                    for expected_source in [
                        row["source"] for row in case["expected_reports"]]))
        passed = (not remaining and raw_survives and query_ok
                  and rules_before == rules_after)
    elif inherited and mode in {"no_teaching", "withdrawn"}:
        expected = "no_inherited_report_without_acquired_operation"
        query_ok = query is None or query["route"] != "persistent_conversation_graph"
        passed = (not reports and query_ok and rules_before == rules_after)
    else:
        expected = "source_linked_report_and_attitude_after_reload"
        answer = (query or {}).get("answer") or ""
        terms = case.get("expected_answer_contains") or []
        answer_pass = (all(term.casefold() in answer.casefold() for term in terms)
                       if terms else (query is None
                                      or not answer.startswith("ERROR:")))
        if question:
            answer_pass = answer_pass and query["route"] == "persistent_conversation_graph"
            if expected_report_present:
                answer_pass = answer_pass and any(
                    int(row["source_message_ids"][0]) in query["evidence_source_message_ids"]
                    for row in report_checks if row["passed"])
        passed = (all(row["passed"] for row in report_checks)
                  and all(row["passed"] for row in attitude_checks)
                  and answer_pass and not false_facts
                  and rules_before == rules_after)
    return {
        "case_id": case["id"], "arm": arm, "mode": mode, "expected": expected,
        "turns": case["turns"], "replies": replies,
        "rules_before_save": rules_before, "rules_after_reload": rules_after,
        "construction_status": construction_attrs(agent, _construction(agent)),
        "proposition_count": len(remaining),
        "reported_speech_nodes": report_rows,
        "attitudes": attitude_rows,
        "report_checks": report_checks, "attitude_checks": attitude_checks,
        "query": query, "unsupported_assertion_nodes": false_facts,
        "raw_messages_survive": raw_survives,
        "post_reload": True, "qwen_disconnected": True,
        "passed": bool(passed),
    }


def construction_attrs(agent, node):
    if node is None or not agent.s.has_node(node):
        return None
    attrs = agent.s.node(node)["attrs"]
    return {"status": attrs.get("status"), "construction_key": attrs.get("construction_key"),
            "source_call_id": attrs.get("source_call_id"),
            "teacher_source": attrs.get("teacher_source")}


def _correction_case(checkpoint: Path, case: dict, arm: str, scratch: Path,
                     index: int) -> dict:
    agent = WorldAdapter.load(checkpoint)
    agent.s.set_attr(agent.agent, "local_qwen_teacher_enabled", 0)
    session_id = f"plan-gaps:correction:{arm}:{case['id']}"
    begin_session(agent, session_id)
    replies = [agent.converse(turn["text"], speaker=turn["speaker"])
               for turn in case["turns"]]
    rules_before = len(agent.inner.export_rules())
    save_path = scratch / f"corr-{index}-{arm}.save"
    agent.save(save_path)
    agent = WorldAdapter.load(save_path)
    agent.s.set_attr(agent.agent, "local_qwen_teacher_enabled", 0)
    begin_session(agent, session_id)
    rules_after = len(agent.inner.export_rules())
    corrections = [c for c in agent.s.nodes("PropositionCommitmentCorrection")
                   if agent.s.node(c)["attrs"].get("session_id") == session_id
                   and agent.s.node(c)["attrs"].get("status") == "applied"]
    successors = [p for p in agent.s.nodes("Proposition")
                  if agent.s.node(p)["attrs"].get("session_id") == session_id
                  and agent.s.node(p)["attrs"].get("frame_kind") == "corrected_report"]
    reports = [p for p in agent.s.nodes("Proposition")
               if agent.s.node(p)["attrs"].get("session_id") == session_id
               and agent.s.node(p)["attrs"].get("predicate") == "reported_speech"]
    correction_rows = [{"id": int(c.value), **agent.s.node(c)["attrs"]} for c in corrections]
    checks = {
        "applied_correction_count": len(corrections) == case["expect_applied_corrections"],
        "successor_count": len(successors) == case["expect_corrected_report_successors"],
        "rule_reload": rules_before == rules_after,
    }
    queries = {}
    if case["kind"] == "misleading_revision":
        historical = [p for p in reports
                      if agent.s.node(p)["attrs"].get("revision_status")
                      == "superseded_but_retained"]
        current = [p for p in reports
                   if agent.s.node(p)["attrs"].get("revision_status") == "current"]
        checks["historical_retained"] = (len(historical) == 1
            and case["historical_content_contains"].casefold()
            in _content(agent, historical[0], "reports_content").casefold())
        checks["current_attributed_not_verified"] = (len(current) == 1
            and case["current_content_contains"].casefold()
            in _content(agent, current[0], "reports_content").casefold()
            and agent.s.node(current[0])["attrs"].get("epistemic_status")
            == "attributed_not_verified")
        world_facts = [int(p.value) for p in agent.s.nodes("Proposition")
                       if agent.s.node(p)["attrs"].get("session_id") == session_id
                       and agent.s.node(p)["attrs"].get("epistemic_status")
                       == "speaker_asserted_not_verified"
                       and str(case.get("expect_no_world_fact") or "").casefold()
                       in str(agent.s.node(p)["attrs"].get("content_surface") or "").casefold()]
        checks["no_world_fact"] = not world_facts
        query = "Should we use the north store for the harvest?"
        result = _query(agent, query)
        queries["decision"] = result
        checks["withheld_unverified_decision"] = (
            result["basis"] == case["expect_unverified_decision_basis"]
            and all(term.casefold() in result["answer"].casefold()
                    for term in case["expect_unverified_decision_contains"])
            and result["route"] == "persistent_conversation_graph")
    else:
        result = _query(agent, "What did I correct?")
        queries["correction_query"] = result
        checks["no_false_application"] = (
            result["route"] != "persistent_conversation_graph"
            or "revised" not in result["answer"].casefold())
    return {
        "case_id": case["id"], "kind": case["kind"], "arm": arm,
        "turns": case["turns"], "replies": replies,
        "rules_before_save": rules_before, "rules_after_reload": rules_after,
        "correction_records": correction_rows,
        "reported_speech": [{
            "id": int(p.value), "holder": agent.s.node(p)["attrs"].get("holder"),
            "content": _content(agent, p, "reports_content"),
            "revision_status": agent.s.node(p)["attrs"].get("revision_status"),
            "epistemic_status": agent.s.node(p)["attrs"].get("epistemic_status"),
        } for p in reports],
        "queries": queries, "checks": checks,
        "post_reload": True, "qwen_disconnected": True,
        "passed": all(checks.values()),
    }


def _decision_case(checkpoint: Path, manifest: dict, case: dict, scratch: Path,
                   index: int) -> dict:
    agent = WorldAdapter.load(checkpoint)
    agent.s.set_attr(agent.agent, "local_qwen_teacher_enabled", 0)
    session_id = f"plan-gaps:decision:{case['id']}"
    begin_session(agent, session_id)
    registration_id = None
    config = case.get("trusted_source_registration")
    if config:
        agent.converse("Connection identity check.", speaker=config["speaker"])
        identity = next(m for m in reversed(list(agent.s.nodes("Message")))
                        if agent.s.node(m)["attrs"].get("text")
                        == "Connection identity check.")
        identity_node = agent.inner.neighbours(identity, "sent_by")[-1]
        registration = register_trusted_dialogue_source(
            agent, identity_node, authority=config["authority"],
            scope_terms=config["scope_terms"],
            registry_reference=config["registry_reference"])
        registration_id = int(registration.value)
    source_message_ids = []
    for turn in case["turns"]:
        agent.converse(turn["text"], speaker=turn["speaker"])
        message = _message(agent, turn["text"])
        source_message_ids.append(int(message.value))
    target_message = next(m for m in agent.s.nodes("Message")
                          if int(m.value) == source_message_ids[-1])
    candidates = list(agent.inner.neighbours(
        target_message, "contributes_persistent_proposition"))
    target = next((p for p in candidates
                   if agent.s.node(p)["attrs"].get("predicate")
                   == "reported_speech"), None)
    specs = (case.get("independent_verifications")
             or ([case["independent_verification"]]
                 if case.get("independent_verification") else []))
    if target is None and specs:
        raise AssertionError(f"missing reported target for {case['id']}")
    if target is None and candidates:
        target = candidates[0]
    receipts = []
    for spec in specs:
        receipt = record_independent_dialogue_verification(
            agent, target, verifier=spec["verifier"],
            verified_content=spec["verified_content"],
            evidence_reference=spec["evidence_reference"],
            observed_at=spec["observed_at"], outcome=spec["outcome"])
        receipts.append({"id": int(receipt.value),
                         "outcome": spec["outcome"],
                         "status": agent.s.node(receipt)["attrs"].get("status"),
                         "origin": agent.s.node(receipt)["attrs"].get("origin")})
    agent.converse("The paintbrushes are stored in the shed.", speaker="Neighbor")
    rules_before = len(agent.inner.export_rules())
    save_path = scratch / f"decision-{index}.save"
    agent.save(save_path)
    agent = WorldAdapter.load(save_path)
    agent.s.set_attr(agent.agent, "local_qwen_teacher_enabled", 0)
    begin_session(agent, session_id)
    rules_after = len(agent.inner.export_rules())
    query = _query(agent, manifest["query"])
    answer_ok = all(term.casefold() in query["answer"].casefold()
                    for term in case["expected_answer_contains"])
    basis_ok = query["basis"] == case["expected_basis"]
    provenance_ok = all(row["origin"] == "authenticated_external_evidence_provider"
                        for row in receipts)
    receipt_link_ok = (not receipts or set(query["receipt_ids"])
                       == {row["id"] for row in receipts})
    if receipts:
        source_link_ok = (target is not None
                          and int(target.value) in set(
                              int(p.value) for p in agent.inner.neighbours(
                                  next(plan for plan in agent.s.nodes(
                                      "PersistentConversationAnswerPlan")
                                      if int(plan.value) == query["plan_id"]),
                                  "based_on_persistent_proposition")))
    else:
        source_link_ok = bool(query["evidence_source_message_ids"])
    passed = (answer_ok and basis_ok and provenance_ok and receipt_link_ok
              and source_link_ok
              and query["route"] == "persistent_conversation_graph"
              and rules_before == rules_after)
    return {
        "case_id": case["id"], "query": manifest["query"],
        "answer": query["answer"], "expected_basis": case["expected_basis"],
        "basis": query["basis"], "expected_answer_contains":
            case["expected_answer_contains"],
        "answer_content_pass": answer_ok, "basis_pass": basis_ok,
        "route": query["route"], "answer_plan_id": query["plan_id"],
        "answer_evidence_source_message_ids": query["evidence_source_message_ids"],
        "answer_receipt_ids": query["receipt_ids"],
        "verification_receipts": receipts,
        "verification_provenance_pass": provenance_ok,
        "registration_id": registration_id,
        "rules_before_reload": rules_before, "rules_after_reload": rules_after,
        "reload_pass": rules_before == rules_after,
        "post_reload": True, "qwen_disconnected": True,
        "passed": bool(passed),
    }


def _false_teacher_checks() -> list[dict]:
    from scripts.qwen_persistent_reported_scope_train import validate_lesson
    rows = [
        {"construction": "SUBJECT_INHERITED_REPORT", "source": "Asha",
         "context_before": "Asha thinks the footpath is closed.",
         "assertion": "the ranger changed the route",
         "wrapped": "says the ranger changed the route",
         "commitment": "reported_speech", "source_binding": "inherit_previous_clause_subject"},
        {"construction": "SUBJECT_INHERITED_REPORT", "source": "Ravi",
         "context_before": "Ravi doubts the north gate is open.",
         "assertion": "the west gate opens at dawn",
         "wrapped": "says the west gate opens at dawn",
         "commitment": "reported_speech", "source_binding": "inherit_previous_clause_subject"},
    ]
    base = {"response": json.dumps({
        "examples": rows,
        "explicit_source_contrast": {"source": "Omar"},
        "non_report_control": {"source": None}})}
    variants = {
        "single_example": lambda d: d["examples"].__setitem__(slice(None), d["examples"][:1]),
        "wrong_source_binding": lambda d: d["examples"][1].__setitem__(
            "source_binding", "inherit_any_previous_source"),
        "same_source_twice": lambda d: d["examples"][1].__setitem__("source", "Asha"),
        "assertion_not_in_wrapped": lambda d: d["examples"][0].__setitem__(
            "wrapped", "says the bridge is closed"),
        "source_present_in_omitted_prefix": lambda d: d["examples"][0].__setitem__(
            "wrapped", "Asha says the ranger changed the route"),
        "explicit_source_missing": lambda d: d.pop("explicit_source_contrast"),
        "non_report_control_missing": lambda d: d.pop("non_report_control"),
    }
    results = []
    for name, mutate in variants.items():
        data = json.loads(base["response"])
        mutate(data)
        try:
            validate_lesson({"response": json.dumps(data)})
            results.append({"case": name, "rejected": False, "reason": ""})
        except ValueError as exc:
            results.append({"case": name, "rejected": True, "reason": str(exc)})
    return results


def run(output: Path, manifest_path: Path = MANIFEST) -> dict:
    if output.exists():
        raise FileExistsError(output)
    manifest_path = manifest_path.resolve()
    manifest = json.loads(manifest_path.read_text())
    started = time.monotonic()
    scope_results = []
    correction_results = []
    decision_results = []
    with tempfile.TemporaryDirectory(prefix="qwen-plan-gaps-") as tmp:
        scratch = Path(tmp)
        arms = [
            ("trained", TRAINED, "full"),
            ("no_teaching", BASE, "no_teaching"),
            ("withdrawn", TRAINED, "withdrawn"),
            ("restored", TRAINED, "restored"),
            ("transcript_only", TRAINED, "transcript_only"),
        ]
        index = 0
        for arm, checkpoint, mode in arms:
            for case in manifest["scope_transfer_cases"]:
                index += 1
                scope_results.append(_scope_case(
                    checkpoint, case, arm, mode, scratch, index))
        index = 0
        for arm, checkpoint in (("trained", TRAINED), ("no_teaching", BASE)):
            for case in manifest["correction_cases"]:
                index += 1
                correction_results.append(_correction_case(
                    checkpoint, case, arm, scratch, index))
        for index, case in enumerate(manifest["decision_manifest"]["cases"], 1):
            decision_results.append(_decision_case(
                TRAINED, manifest["decision_manifest"], case, scratch, index))
    false_teacher = _false_teacher_checks()
    scope_scores = {}
    for arm, _, _ in arms:
        rows = [r for r in scope_results if r["arm"] == arm]
        scope_scores[arm] = {"passed": sum(r["passed"] for r in rows),
                             "total": len(rows)}
    correction_scores = {}
    for arm in ("trained", "no_teaching"):
        rows = [r for r in correction_results if r["arm"] == arm]
        correction_scores[arm] = {"passed": sum(r["passed"] for r in rows),
                                  "total": len(rows)}
    decision_score = {
        "passed": sum(r["passed"] for r in decision_results),
        "total": len(decision_results)}
    false_teacher_score = {
        "rejected": sum(r["rejected"] for r in false_teacher),
        "total": len(false_teacher)}
    report = {
        "schema": "qwen_persistent_plan_gaps_report.v1",
        "status": "completed",
        "qwen_connected": False,
        "manifest": str(manifest_path.relative_to(ROOT)),
        "manifest_sha256": sha(manifest_path),
        "implementation_sha256": sha(ROOT / "domains/persistent_conversation.py"),
        "evaluator_sha256": sha(Path(__file__).resolve()),
        "input_checkpoints": {
            "trained": {"path": str(TRAINED.relative_to(ROOT)), "sha256": sha(TRAINED)},
            "base": {"path": str(BASE.relative_to(ROOT)), "sha256": sha(BASE)},
        },
        "wall_seconds": round(time.monotonic() - started, 3),
        "scope_transfer": scope_results,
        "scope_scores": scope_scores,
        "correction_cases": correction_results,
        "correction_scores": correction_scores,
        "decision_cases": decision_results,
        "decision_score": decision_score,
        "false_teacher_lessons": false_teacher,
        "false_teacher_score": false_teacher_score,
        "interpretation": (
            "Fresh-domain Qwen-free post-reload checks. Only trained/restored arms may "
            "use the acquired SUBJECT_INHERITED_REPORT operation; no-teaching and "
            "withdrawn arms test necessity, restored tests selective reversal, and "
            "transcript-only keeps raw messages while masking session propositions. "
            "Corrections must abstain when the antecedent is ambiguous or the speaker "
            "differs; misleading revisions stay attributed and never become world facts. "
            "Decision cases change only the independent evidence and expect matching "
            "support, refutation, or withholding. False teacher lessons must be rejected "
            "without graph mutation. This remains a bounded probe, not broad conversation."),
        "rerun_command": (
            "PYTHONPATH=./runners/dsl/python:. python "
            "scripts/qwen_persistent_plan_gaps_eval.py --output "
            "/tmp/qwen-plan-gaps.json"),
    }
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n")
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--manifest", type=Path, default=MANIFEST)
    args = parser.parse_args()
    print(json.dumps(run(args.output, args.manifest), ensure_ascii=False))
