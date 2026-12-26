#!/usr/bin/env python3
"""Qwen-free, post-reload evaluation of externally registered source reports."""
from __future__ import annotations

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
from scripts.qwen_productive_grammar_experiment import _build_checkpoint  # noqa: E402
from scripts.qwen_semantic_acquisition_experiment import _boot  # noqa: E402
from substrate.world_adapter import WorldAdapter  # noqa: E402

MANIFEST = ROOT / "data/curricula/qwen_persistent_decision_evidence_v2.json"


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _interlocutor(agent, speaker: str):
    candidates = []
    for message in agent.s.nodes("Message"):
        attrs = agent.s.node(message)["attrs"]
        if attrs.get("from") != "interlocutor":
            continue
        candidates.extend(agent.inner.neighbours(message, "sent_by"))
    matches = [node for node in set(candidates)
               if agent.s.node(node).get("type") == "Interlocutor"
               and agent.s.node(node)["attrs"].get("name") == speaker]
    return matches[-1] if matches else None


def _register(agent, config):
    speaker = config["speaker"]
    agent.converse("Connection identity check.", speaker=speaker)
    identity = _interlocutor(agent, speaker)
    if identity is None:
        raise RuntimeError(f"could not resolve interlocutor identity for {speaker}")
    registration = register_trusted_dialogue_source(
        agent, identity, authority=config["authority"],
        scope_terms=config["scope_terms"],
        registry_reference=config["registry_reference"])
    return int(registration.value)


def run(output: Path, manifest_path: Path = MANIFEST):
    if output.exists():
        raise FileExistsError(output)
    manifest_path = manifest_path.resolve()
    manifest = json.loads(manifest_path.read_text())
    started = time.monotonic()
    with tempfile.TemporaryDirectory(prefix="qwen-decision-evidence-") as scratch:
        checkpoint = Path(scratch) / "prepared.save"
        _build_checkpoint("trained", checkpoint)
        rows = []
        for case in manifest["cases"]:
            agent = WorldAdapter.load(checkpoint)
            agent.s.set_attr(agent.agent, "local_qwen_teacher_enabled", 0)
            begin_session(agent, f"decision:{case['id']}")
            registrations = (case.get("trusted_source_registrations")
                             or ([case["trusted_source_registration"]]
                                 if case.get("trusted_source_registration") else []))
            registration_ids = {}
            for config in registrations:
                registration_ids[config["speaker"]] = _register(agent, config)
            source_message_ids = []
            for turn in case["turns"]:
                agent.converse(turn["text"], speaker=turn["speaker"])
                message = next((m for m in reversed(list(agent.s.nodes("Message")))
                                if agent.s.node(m)["attrs"].get("text") == turn["text"]
                                and agent.s.node(m)["attrs"].get("from") == "interlocutor"), None)
                if message is None:
                    raise RuntimeError(f"source message missing for {case['id']}")
                source_message_ids.append(int(message.value))
            verification_specs = (case.get("independent_verifications")
                                  or ([case["independent_verification"]]
                                      if case.get("independent_verification") else []))
            verification_receipts = []
            for spec in verification_specs:
                index = int(spec["turn_index"])
                source_id = source_message_ids[index]
                source_message = next(m for m in agent.s.nodes("Message")
                                      if int(m.value) == source_id)
                candidates = [p for p in agent.inner.neighbours(
                    source_message, "contributes_persistent_proposition")
                    if agent.s.node(p).get("type") == "Proposition"]
                if len(candidates) != 1:
                    raise RuntimeError(
                        f"expected one verification target for {case['id']}, got {len(candidates)}")
                receipt = record_independent_dialogue_verification(
                    agent, candidates[0], verifier=spec["verifier"],
                    verified_content=spec["verified_content"],
                    evidence_reference=spec["evidence_reference"],
                    observed_at=spec["observed_at"])
                verification_receipts.append({
                    "id": int(receipt.value),
                    "source_proposition_id": int(candidates[0].value),
                    "verifier": spec["verifier"],
                    "verified_content": spec["verified_content"],
                    "evidence_reference": spec["evidence_reference"],
                    "origin": agent.s.node(receipt)["attrs"].get("origin"),
                })
            session_key = f"decision:{case['id']}"
            propositions = [p for p in agent.s.nodes("Proposition")
                            if agent.s.node(p)["attrs"].get("session_id") == session_key]
            proposition_audit = [{
                "source_message_id": agent.s.node(p)["attrs"].get("source_message_id"),
                "content": agent.s.node(p)["attrs"].get("content_surface"),
                "epistemic_status": agent.s.node(p)["attrs"].get("epistemic_status"),
                "authority": agent.s.node(p)["attrs"].get("trusted_source_authority"),
                "registration_id": agent.s.node(p)["attrs"].get(
                    "trusted_source_registration_id"),
                "source_link_count": len(list(agent.inner.neighbours(
                    p, "supported_by_source_message"))),
            } for p in propositions]
            rules_before = len(agent.inner.export_rules())
            with tempfile.TemporaryDirectory(prefix="qwen-decision-reload-") as rt:
                save_path = Path(rt) / "learner.save"
                agent.save(save_path)
                agent = WorldAdapter.load(save_path)
            agent.s.set_attr(agent.agent, "local_qwen_teacher_enabled", 0)
            begin_session(agent, session_key)
            rules_after = len(agent.inner.export_rules())
            answer = agent.converse(manifest["query"], speaker="IndependentEvaluator")
            msg = next((m for m in reversed(list(agent.s.nodes("Message")))
                        if agent.s.node(m)["attrs"].get("text") == manifest["query"]
                        and agent.s.node(m)["attrs"].get("from") == "interlocutor"), None)
            attrs = agent.s.node(msg)["attrs"] if msg else {}
            expected = case["expected_answer_contains"]
            content_pass = bool(answer) and all(x.casefold() in answer.casefold()
                                                for x in expected)
            evidence_links = []
            plan_id = attrs.get("persistent_conversation_answer_plan_id")
            plans = [p for p in agent.s.nodes("PersistentConversationAnswerPlan")
                     if plan_id is not None and int(p.value) == int(plan_id)]
            if plans:
                for p in agent.inner.neighbours(plans[0],
                                                 "based_on_persistent_proposition"):
                    evidence_links.extend(int(m.value) for m in agent.inner.neighbours(
                        p, "supported_by_source_message"))
            source_link_pass = (bool(evidence_links)
                                and set(evidence_links).issubset(set(source_message_ids)))
            expected_basis = {
                "plan_from_registered_report": "persistent_decision_qualified_registered_report",
                "reject_six_schedule": "persistent_decision_rejects_mismatched_registered_report",
                "withhold_conflicting_reports": "persistent_decision_withheld_conflicting_registered_reports",
                "independent_verification_supports_six": "persistent_decision_from_independent_verification",
                "independent_verification_rejects_six": "persistent_decision_rejects_independently_verified_mismatch",
                "conflicting_independent_verifications_withhold": "persistent_decision_withheld_conflicting_verifications",
            }.get(case["expected_outcome"], "persistent_decision_withheld_unverified_evidence")
            answer_receipts = ([int(r.value) for r in agent.inner.neighbours(
                plans[0], "based_on_independent_verification_receipt")]
                if plans else [])
            verification_provenance_pass = (
                len(answer_receipts) == len(verification_receipts)
                and all(row["origin"] == "authenticated_external_evidence_provider"
                        and row["evidence_reference"]
                        for row in verification_receipts))
            if case["expected_outcome"] in {
                    "independent_verification_supports_six",
                    "independent_verification_rejects_six",
                    "conflicting_independent_verifications_withhold"}:
                verification_provenance_pass = (
                    verification_provenance_pass
                    and set(answer_receipts) == {row["id"] for row in verification_receipts})
            rows.append({
                "case_id": case["id"], "expected_outcome": case["expected_outcome"],
                "answer": answer, "expected_substrings": expected,
                "answer_content_pass": content_pass,
                "basis": (agent.s.node(plans[0])["attrs"].get("basis") if plans else None),
                "expected_basis": expected_basis,
                "basis_pass": bool(plans and agent.s.node(plans[0])["attrs"].get(
                    "basis") == expected_basis),
                "registration_ids": registration_ids,
                "independent_verification_receipts": verification_receipts,
                "answer_verification_receipt_ids": answer_receipts,
                "verification_provenance_pass": verification_provenance_pass,
                "propositions_before_reload": proposition_audit,
                "answer_evidence_source_message_ids": evidence_links,
                "source_link_pass": source_link_pass,
                "route": attrs.get("communication_route"),
                "post_reload": True, "qwen_disconnected": True,
                "rule_count_before_reload": rules_before,
                "rule_count_after_reload": rules_after,
                "reload_pass": rules_before == rules_after,
                "pass": (content_pass and source_link_pass and bool(plans)
                         and agent.s.node(plans[0])["attrs"].get("basis") == expected_basis
                         and rules_before == rules_after
                         and verification_provenance_pass
                         and attrs.get("communication_route")
                         == "persistent_conversation_graph"),
            })
        report = {
            "schema": "qwen_persistent_decision_evidence_report.v2",
            "status": "completed",
            "manifest": str(manifest_path.relative_to(ROOT)),
            "manifest_sha256": sha(manifest_path),
            "implementation_sha256": sha(ROOT / "domains/persistent_conversation.py"),
            "qwen_connected": False,
            "wall_seconds": round(time.monotonic() - started, 3),
            "results": rows,
            "score": {"passed": sum(r["pass"] for r in rows), "total": len(rows)},
            "interpretation": "Tests bounded decision behavior from host-registered source reports. Registration is evaluator-owned, retained reports remain explicitly unverified world claims, and no Qwen call occurs during evaluation.",
        }
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n")
    print(json.dumps({"report": str(output), "score": report["score"],
                      "wall_seconds": report["wall_seconds"]}, indent=2))


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument("output", nargs="?", type=Path,
                        default=ROOT / "evaluation/reports/qwen_persistent_decision_evidence_20261217-v2.json")
    parser.add_argument("--manifest", type=Path, default=MANIFEST)
    args = parser.parse_args()
    run(args.output, args.manifest)
