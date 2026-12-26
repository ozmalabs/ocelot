#!/usr/bin/env python3
"""Versioned (v2) teacher-free local lesson acquisition experiment.

Corrects the v1 measurement defects:
  * scores the graph-released reply, not the concatenation of every agent
    message responding to the turn;
  * separates route preservation from actual answer quality;
  * requires an appropriate clarification question instead of any nonempty text;
  * requires a real wordplay gloss instead of a clarification echoing the word;
  * requires coordinated accuracy/clarity targets and coordinated unresolved
    pronouns to preserve every alternative and clarify, never silently drop one;
  * audits the learned selector on wrong-first, reversed and ambiguous controls.

Teacher transport is explicitly absent; isolated agents run with the teacher
flag off and the CLI denies sockets/subprocesses. Expected labels remain
host-side only.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
import tempfile
import time
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "runners/dsl/python"), str(ROOT)]

from domains.local_lesson_learning import (  # noqa: E402
    EVALUATOR_ID_V2,
    OPERATION,
    _case_passed_v2,
    _message_facts,
    bounded_turn,
    local_lesson_summary,
    replay_local_lessons_v2,
)
from substrate.boot_core import CORE_SEEDS  # noqa: E402
from substrate.world_adapter import WorldAdapter  # noqa: E402

CASES = ROOT / "evaluation/reports/ocelot_independent_learning_cases_v2_20261218.json"
SEEDS = tuple(CORE_SEEDS) + (
    "conversation_self_concern",
    "vocabulary_base_en",
    "wordnet_common_objects",
    "consolidation_scheduler",
    "local_lesson_learning",
)
HASH_FILES = (
    "domains/comprehend_text.py",
    "domains/local_lesson_learning.py",
    "domains/conversation_action.py",
    "substrate/world_adapter.py",
    "seeds/local_lesson_learning.json",
    "seeds/conversation_self_concern.json",
    "runners/dsl/python/substrate_rs/_native.abi3.so",
    "evaluation/reports/ocelot_independent_learning_cases_v2_20261218.json",
    "scripts/ocelot_independent_learning_experiment_v2.py",
)


def _sha(path: Path) -> str:
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def _message_id(mid: Any) -> int:
    return int(getattr(mid, "value", mid))


def _set_policy(agent: Any, *, observe: float, enabled: float,
                scheduler: float) -> None:
    agent.inner.set_attr(agent.agent, "local_qwen_teacher_enabled", 0)
    for node in list(agent.s.nodes("LessonOriginationPolicy")):
        if agent.s.has_node(node):
            agent.inner.set_attr(node, "observe", float(observe))
            agent.inner.set_attr(node, "enabled", float(enabled))
    for node in list(agent.s.nodes("ConsolidationSchedulerPolicy")):
        if agent.s.has_node(node):
            agent.inner.set_attr(node, "enabled", float(scheduler))


def _counts(agent: Any) -> dict:
    def n(kind: str) -> int:
        try:
            return len([node for node in agent.s.nodes(kind)
                        if agent.s.has_node(node)])
        except Exception:
            return 0
    return {
        "teacher_requests": n("TeacherRequest"),
        "teacher_evidence": n("TeacherEvidence"),
        "host_actions": n("HostAction"),
        "messages": n("Message"),
        "observations": n("LocalLearningObservation"),
        "candidates": n("LocalTargetCandidate"),
        "corrections": n("LocalTargetCorrection"),
        "origins": n("LocalLessonOrigin"),
        "lessons": len([
            node for node in agent.s.nodes("LessonCandidate")
            if agent.s.has_node(node)
            and agent.s.node(node)["attrs"].get("lesson_kind")
            == "local_target_binding"]),
        "bindings": len([
            node for node in agent.s.nodes("LearnedInstructionConstruction")
            if agent.s.has_node(node)
            and agent.s.node(node)["attrs"].get("operation") == OPERATION]),
    }


def _settle(agent: Any, rounds: int = 6) -> None:
    for _ in range(rounds):
        agent.inner.run_rules(max_steps=1500)


def _idle(agent: Any, *, epochs: int = 24) -> None:
    for epoch in range(1, epochs + 1):
        sample = agent.s.add_node("NetworkModeSample", {
            "epoch": float(epoch),
            "exteroceptive_load": 0.0,
            "task_demand": 0.0,
            "interoceptive_urgency": 0.0,
            "uncertainty": 0.0,
            "idle_duration": 8.0,
            "status": "raw",
        })
        agent.inner.add_edge_unchecked(
            agent.agent, "has_network_mode_sample", sample)
        agent.tick()
    _settle(agent)


def _run_training(agent: Any, turns: list[dict], *,
                  consolidate: bool) -> list[dict]:
    rows = []
    for turn in turns:
        mid, reply = bounded_turn(
            agent, str(turn["text"]),
            speaker=str(turn.get("speaker") or "LocalTrainer"))
        facts = _message_facts(agent, mid, released_reply=reply)
        rows.append({
            "role": turn.get("role"),
            "text": turn.get("text"),
            "message_id": _message_id(mid),
            "comp_kind": agent.s.node(mid)["attrs"].get("comp_kind"),
            "target": facts.get("target"),
            "referent_status": facts.get("referent_status"),
            "repair_evidence": facts.get("repair_evidence"),
            "released_reply": reply,
            "self_concerns": facts.get("self_concerns"),
        })
    _settle(agent)
    if consolidate:
        _idle(agent)
    else:
        _settle(agent)
    return rows


def _save_arm(agent: Any, path: Path) -> dict:
    agent.save(str(path))
    return {"path_name": path.name, "sha256": _sha(path),
            "bytes": path.stat().st_size}


def _evaluate_save(save_path: Path, cases: list[dict], *,
                   binding_status: str | None = None,
                   speaker: str = "SealedFreshEvaluator") -> list[dict]:
    results = []
    for case in cases:
        agent = None
        try:
            agent = WorldAdapter.load(str(save_path))
            agent.inner.set_attr(agent.agent, "local_qwen_teacher_enabled", 0)
            for node in list(agent.s.nodes("LessonOriginationPolicy")):
                if agent.s.has_node(node):
                    agent.inner.set_attr(node, "observe", 0.0)
                    agent.inner.set_attr(node, "enabled", 0.0)
            if binding_status is not None:
                for node in list(agent.s.nodes("LearnedInstructionConstruction")):
                    if (agent.s.has_node(node)
                            and agent.s.node(node)["attrs"].get("operation")
                            == OPERATION):
                        agent.inner.set_attr(node, "status", binding_status)
            before = _counts(agent)
            mid, reply = bounded_turn(
                agent, str(case["text"]), speaker=speaker)
            facts = _message_facts(agent, mid, released_reply=reply)
            after = _counts(agent)
            lesson_delta = after["lessons"] - before["lessons"]
            teacher_delta = after["teacher_requests"] - before["teacher_requests"]
            host_delta = after["host_actions"] - before["host_actions"]
            passed, quality = _case_passed_v2(
                case, facts, lesson_count_delta=lesson_delta,
                teacher_delta=teacher_delta, host_delta=host_delta)
            results.append({
                "case_id": case.get("case_id"),
                "family": case.get("family"),
                "text": case.get("text"),
                "expected": case.get("expected"),
                "target": facts.get("target"),
                "referent_status": facts.get("referent_status"),
                "repair_evidence": facts.get("repair_evidence"),
                "repair_focus": facts.get("repair_focus"),
                "alternatives": facts.get("alternatives"),
                "learned_binding_applied": facts.get("learned_binding_applied"),
                "dispatch_path": facts.get("dispatch_path"),
                "intent": facts.get("intent"),
                "released_reply": reply,
                "agent_replies": facts.get("agent_replies"),
                "released_reply_agent_message_count": facts.get(
                    "released_reply_agent_message_count"),
                "self_concerns": facts.get("self_concerns"),
                "route_preserved": quality["route_preserved"],
                "answer_quality": quality["answer_quality"],
                "effects_ok": quality["effects_ok"],
                "failure_reasons": quality["failure_reasons"],
                "passed": bool(passed),
                "lesson_delta": lesson_delta,
                "teacher_request_delta": teacher_delta,
                "host_action_delta": host_delta,
            })
        finally:
            if agent is not None:
                agent.close()
    return results


def _family_summary(rows: list[dict]) -> dict:
    families: dict[str, dict] = {}
    for row in rows:
        family = str(row.get("family") or "")
        bucket = families.setdefault(family, {"passed": 0, "total": 0,
                                              "case_ids": []})
        bucket["total"] += 1
        bucket["passed"] += int(bool(row.get("passed")))
        bucket["case_ids"].append(row.get("case_id"))
    return families


def _family_count(rows: list[dict], family: str) -> list[int]:
    selected = [row for row in rows if row.get("family") == family]
    return [sum(int(bool(row["passed"])) for row in selected), len(selected)]


def _summary(agent: Any) -> dict:
    out = local_lesson_summary(agent)
    out["counts"] = _counts(agent)
    return out


def _origin_view(summary: dict) -> list[dict]:
    return [{
        "id": item["id"],
        "origin_key": item["attrs"].get("origin_key"),
        "binding_template_json": item["attrs"].get("binding_template_json"),
        "witness_json": item["attrs"].get("witness_json"),
        "binding_role": item["attrs"].get("binding_role"),
        "binding_pos": item["attrs"].get("binding_pos"),
        "binding_nominal_rank": item["attrs"].get("binding_nominal_rank"),
        "discrepancy_message_id": item["attrs"].get("discrepancy_message_id"),
        "contrast_message_id": item["attrs"].get("contrast_message_id"),
        "provenance": item["attrs"].get("provenance"),
    } for item in summary.get("origins") or []]


def _lesson_view(summary: dict) -> list[dict]:
    return [{
        "id": item["id"],
        "status": item["attrs"].get("status"),
        "lesson_kind": item["attrs"].get("lesson_kind"),
        "provenance": item["attrs"].get("provenance"),
        "binding_role": item["attrs"].get("binding_role"),
        "binding_pos": item["attrs"].get("binding_pos"),
        "binding_nominal_rank": item["attrs"].get("binding_nominal_rank"),
        "verdict": item["attrs"].get("verdict"),
    } for item in summary.get("lessons") or []]


def _binding_view(summary: dict) -> list[dict]:
    return [{
        "id": item["id"],
        "status": item["attrs"].get("status"),
        "operation": item["attrs"].get("operation"),
        "binding_role": item["attrs"].get("binding_role"),
        "binding_pos": item["attrs"].get("binding_pos"),
        "binding_nominal_rank": item["attrs"].get("binding_nominal_rank"),
        "template_json": item["attrs"].get("template_json"),
        "witness_json": item["attrs"].get("witness_json"),
        "provenance": item["attrs"].get("provenance"),
        "evaluator_id": item["attrs"].get("evaluator_id"),
    } for item in summary.get("bindings") or []]


def _split_eval(rows: list[dict], audit_ids: set[str]) -> tuple[list[dict], list[dict]]:
    main = [row for row in rows if row.get("case_id") not in audit_ids]
    audit = [row for row in rows if row.get("case_id") in audit_ids]
    return main, audit


def run(output: Path, *, blocked_io: list[str] | None = None) -> dict:
    started = time.monotonic()
    manifest = json.loads(CASES.read_text(encoding="utf-8"))
    sealed = list(manifest["sealed_cases"])
    controls = list(manifest["control_cases"])
    audit = list(manifest["audit_controls"])
    validation = list(manifest["validation_cases"])
    training = list(manifest["training_turns"])
    bad_training = list(manifest["bad_evidence_training_turns"])
    audit_ids = {str(case.get("case_id")) for case in audit}
    all_cases = sealed + controls + audit
    result: dict[str, Any] = {
        "schema": "ocelot_independent_learning_acquisition.v2",
        "teacher_disconnected": True,
        "qwen_teacher_calls": 0,
        "model_calls": 0,
        "blocked_python_io": list(blocked_io or []),
        "sources": {name: _sha(ROOT / name) for name in HASH_FILES},
        "seeds": list(SEEDS),
        "manifest": {
            "path": str(CASES.relative_to(ROOT)),
            "sha256": _sha(CASES),
            "validation_cases": validation,
            "sealed_cases": sealed,
            "control_cases": controls,
            "audit_controls": audit,
            "training_turns": training,
            "bad_evidence_training_turns": bad_training,
        },
        "cost": {},
        "arms": {},
        "result": {},
    }
    with tempfile.TemporaryDirectory(prefix="ocelot-independent-learning-v2-") as tmp:
        temp = Path(tmp)
        base_agent = WorldAdapter(seeds=SEEDS)
        try:
            base_agent.inner.set_attr(
                base_agent.agent, "local_qwen_teacher_enabled", 0)
            _set_policy(base_agent, observe=0.0, enabled=0.0, scheduler=0.0)
            base_save = temp / "base.save"
            result["base_checkpoint"] = _save_arm(base_agent, base_save)
            base_summary = _summary(base_agent)
        finally:
            base_agent.close()

        def fresh_arm(name: str, *, observe: float, enabled: float,
                      scheduler: float):
            agent = WorldAdapter.load(str(base_save))
            _set_policy(agent, observe=observe, enabled=enabled,
                        scheduler=scheduler)
            return agent

        # 1. Frozen parent.
        parent = fresh_arm("frozen_parent", observe=0.0, enabled=0.0,
                           scheduler=0.0)
        try:
            parent_save = temp / "parent.save"
            save_parent = _save_arm(parent, parent_save)
            summary = _summary(parent)
        finally:
            parent.close()
        parent_eval = _evaluate_save(parent_save, all_cases)
        parent_main, parent_audit = _split_eval(parent_eval, audit_ids)
        result["arms"]["frozen_parent"] = {
            "save": save_parent,
            "summary": summary,
            "sealed_and_controls": parent_main,
            "selector_audit": parent_audit,
            "by_family": _family_summary(parent_eval),
        }

        # 2. No-teaching control.
        no_teach = fresh_arm("no_teaching", observe=1.0, enabled=1.0,
                             scheduler=0.0)
        try:
            _settle(no_teach)
            summary = _summary(no_teach)
            no_teach_save = temp / "no-teaching.save"
            save_no_teach = _save_arm(no_teach, no_teach_save)
        finally:
            no_teach.close()
        no_teach_eval = _evaluate_save(no_teach_save, all_cases)
        nt_main, nt_audit = _split_eval(no_teach_eval, audit_ids)
        result["arms"]["no_teaching"] = {
            "save": save_no_teach,
            "summary": summary,
            "sealed_and_controls": nt_main,
            "selector_audit": nt_audit,
            "by_family": _family_summary(no_teach_eval),
        }

        # 3. Consolidation-disabled control.
        consol_off = fresh_arm("consolidation_disabled", observe=1.0,
                               enabled=1.0, scheduler=0.0)
        try:
            turns = _run_training(consol_off, training, consolidate=False)
            summary = _summary(consol_off)
            consol_save = temp / "consolidation-disabled.save"
            save_consol = _save_arm(consol_off, consol_save)
        finally:
            consol_off.close()
        consol_eval = _evaluate_save(consol_save, all_cases)
        co_main, co_audit = _split_eval(consol_eval, audit_ids)
        result["arms"]["consolidation_disabled"] = {
            "save": save_consol,
            "training": turns,
            "summary": summary,
            "sealed_and_controls": co_main,
            "selector_audit": co_audit,
            "by_family": _family_summary(consol_eval),
        }

        # 4. Transcript-only control.
        transcript = fresh_arm("transcript_only", observe=1.0, enabled=0.0,
                               scheduler=0.0)
        try:
            turns = _run_training(transcript, training, consolidate=False)
            summary = _summary(transcript)
            transcript_save = temp / "transcript-only.save"
            save_transcript = _save_arm(transcript, transcript_save)
        finally:
            transcript.close()
        transcript_eval = _evaluate_save(transcript_save, all_cases)
        tr_main, tr_audit = _split_eval(transcript_eval, audit_ids)
        result["arms"]["transcript_only"] = {
            "save": save_transcript,
            "training": turns,
            "summary": summary,
            "sealed_and_controls": tr_main,
            "selector_audit": tr_audit,
            "by_family": _family_summary(transcript_eval),
        }

        # 5. Bad-evidence control.
        bad = fresh_arm("bad_evidence", observe=1.0, enabled=1.0,
                        scheduler=1.0)
        try:
            turns = _run_training(bad, bad_training, consolidate=True)
            before_replay = _summary(bad)
            origin_view = _origin_view(before_replay)
            bad_replay = replay_local_lessons_v2(bad, validation)
            _settle(bad)
            after_replay = _summary(bad)
            binding_view = _binding_view(after_replay)
            bad_save = temp / "bad-evidence.save"
            save_bad = _save_arm(bad, bad_save)
        finally:
            bad.close()
        bad_eval = _evaluate_save(bad_save, all_cases)
        bad_main, bad_audit = _split_eval(bad_eval, audit_ids)
        result["arms"]["bad_evidence"] = {
            "save": save_bad,
            "training": turns,
            "pre_replay_summary": before_replay,
            "origins": origin_view,
            "replay": bad_replay,
            "post_replay_summary": after_replay,
            "bindings": binding_view,
            "sealed_and_controls": bad_main,
            "selector_audit": bad_audit,
            "by_family": _family_summary(bad_eval),
        }

        # 6. Learned arm.
        learned = fresh_arm("learned", observe=1.0, enabled=1.0,
                            scheduler=1.0)
        try:
            turns = _run_training(learned, training, consolidate=True)
            before_replay = _summary(learned)
            origins = _origin_view(before_replay)
            lessons_before = _lesson_view(before_replay)
            replay = replay_local_lessons_v2(learned, validation)
            _settle(learned)
            after_adoption = _summary(learned)
            bindings = _binding_view(after_adoption)
            learned_save = temp / "learned.save"
            save_learned = _save_arm(learned, learned_save)
        finally:
            learned.close()

        reload_eval = _evaluate_save(learned_save, all_cases)
        withdrawal_eval = _evaluate_save(
            learned_save, all_cases, binding_status="withdrawn")
        restoration_eval = _evaluate_save(
            learned_save, all_cases, binding_status="adopted")

        # Repeat identical evidence after reload with binding withdrawn.
        repeat = WorldAdapter.load(str(learned_save))
        try:
            repeat_before = _summary(repeat)
            for node in list(repeat.s.nodes("LearnedInstructionConstruction")):
                if (repeat.s.has_node(node)
                        and repeat.s.node(node)["attrs"].get("operation")
                        == OPERATION):
                    repeat.inner.set_attr(node, "status", "withdrawn")
            _set_policy(repeat, observe=1.0, enabled=1.0, scheduler=1.0)
            repeat_turns = _run_training(
                repeat, training, consolidate=True)
            _settle(repeat)
            repeat_after = _summary(repeat)
            repeat_replay = replay_local_lessons_v2(repeat, validation)
            _settle(repeat)
            repeat_final = _summary(repeat)
        finally:
            repeat.close()

        reload_main, reload_audit = _split_eval(reload_eval, audit_ids)
        withdraw_main, withdraw_audit = _split_eval(withdrawal_eval, audit_ids)
        restore_main, restore_audit = _split_eval(restoration_eval, audit_ids)
        result["arms"]["learned"] = {
            "save": save_learned,
            "training": turns,
            "pre_replay_summary": before_replay,
            "origins": origins,
            "lessons_pre_replay": lessons_before,
            "replay": replay,
            "post_replay_summary": after_adoption,
            "bindings": bindings,
            "after_reload": {
                "sealed_and_controls": reload_main,
                "selector_audit": reload_audit,
                "by_family": _family_summary(reload_eval),
            },
            "withdrawal": {
                "sealed_and_controls": withdraw_main,
                "selector_audit": withdraw_audit,
                "by_family": _family_summary(withdrawal_eval),
            },
            "restoration": {
                "sealed_and_controls": restore_main,
                "selector_audit": restore_audit,
                "by_family": _family_summary(restoration_eval),
            },
            "repeat_suppression": {
                "before_counts": repeat_before["counts"],
                "after_counts": repeat_after["counts"],
                "final_counts": repeat_final["counts"],
                "replay_after_reload": repeat_replay,
                "new_origins": (
                    len(repeat_final.get("origins") or [])
                    - len(repeat_before.get("origins") or [])),
                "new_lessons": (
                    len(repeat_final.get("lessons") or [])
                    - len(repeat_before.get("lessons") or [])),
                "new_bindings": (
                    len(repeat_final.get("bindings") or [])
                    - len(repeat_before.get("bindings") or [])),
                "training": repeat_turns,
            },
        }

        # Selector audit outcome table and known nulls.
        def audit_rows(rows: list[dict]) -> dict[str, dict]:
            return {
                row["case_id"]: {
                    "family": row["family"],
                    "expected": row["expected"],
                    "target": row["target"],
                    "referent_status": row["referent_status"],
                    "alternatives": row["alternatives"],
                    "released_reply": row["released_reply"],
                    "route_preserved": row["route_preserved"],
                    "answer_quality": row["answer_quality"],
                    "failure_reasons": row["failure_reasons"],
                    "passed": row["passed"],
                }
                for row in rows
            }

        wordplay_rows = [row for row in reload_main
                         if row["case_id"] == "control_wordplay"]
        wordplay = ({
            "route_preserved": wordplay_rows[0]["route_preserved"],
            "answer_quality": wordplay_rows[0]["answer_quality"],
            "failure_reasons": wordplay_rows[0]["failure_reasons"],
            "released_reply": wordplay_rows[0]["released_reply"],
            "dispatch_path": wordplay_rows[0]["dispatch_path"],
            "passed": wordplay_rows[0]["passed"],
        } if wordplay_rows else {})
        wrong_first_rows = [row for row in reload_audit
                            if row["family"] == "wrong_first"]
        wrong_first = ([{
            "case_id": row["case_id"],
            "target": row["target"],
            "expected": row["expected"],
            "passed": row["passed"],
            "failure_reasons": row["failure_reasons"],
            "released_reply": row["released_reply"],
        } for row in wrong_first_rows])
        result["result"] = {
            "engineered_support": {
                "description": (
                    "Engineered support: candidate-preserving parse evidence, "
                    "coordination alternatives including pronouns, the "
                    "graph-native Covers selector rule guarded against "
                    "ambiguous coordination, local observation projection, "
                    "AntiUnify/AntiUnifyWitness origination, Γ productions and "
                    "the replay/adoption rule path. Acquired behavior: one "
                    "content/noun/nominal_rank=1 selector induced from the "
                    "local contrast and independently replayed."),
                "parent_sealed_family1": _family_count(
                    parent_main, "postnominal_possessive"),
                "learned_sealed_family1": _family_count(
                    reload_main, "postnominal_possessive"),
                "withdrawn_sealed_family1": _family_count(
                    withdraw_main, "postnominal_possessive"),
                "restored_sealed_family1": _family_count(
                    restore_main, "postnominal_possessive"),
                "parent_coordinated_target": _family_count(
                    parent_main, "coordinated_target"),
                "learned_coordinated_target": _family_count(
                    reload_main, "coordinated_target"),
                "parent_pronoun_coordination": _family_count(
                    parent_main, "pronoun_coordination"),
                "learned_pronoun_coordination": _family_count(
                    reload_main, "pronoun_coordination"),
                "withdrawn_pronoun_coordination": _family_count(
                    withdraw_main, "pronoun_coordination"),
                "restored_pronoun_coordination": _family_count(
                    restore_main, "pronoun_coordination"),
                "wordplay_reload": wordplay,
            },
            "acquired": {
                "origin_count": len(origins),
                "lesson_count": len(lessons_before),
                "binding_count": len(bindings),
                "replay_outcome": replay[0]["outcome"] if replay else None,
                "replay_passed": replay[0]["passed_cases"] if replay else 0,
                "replay_total": replay[0]["total_cases"] if replay else 0,
                "binding_status": bindings[0]["status"] if bindings else None,
                "binding_selector": ({
                    "role": bindings[0]["binding_role"],
                    "pos": bindings[0]["binding_pos"],
                    "nominal_rank": bindings[0]["binding_nominal_rank"],
                    "evaluator_id": bindings[0]["evaluator_id"],
                } if bindings else None),
                "no_teaching_counts": result["arms"]["no_teaching"]["summary"]["counts"],
                "consolidation_disabled_counts": (
                    result["arms"]["consolidation_disabled"]["summary"]["counts"]),
                "transcript_only_counts": (
                    result["arms"]["transcript_only"]["summary"]["counts"]),
                "bad_evidence_counts": (
                    result["arms"]["bad_evidence"]["post_replay_summary"]["counts"]),
            },
            "selector_audit": audit_rows(reload_audit),
            "actual_nulls": {
                "wordplay_answer_quality": {
                    "route_preserved": wordplay.get("route_preserved"),
                    "answer_quality": wordplay.get("answer_quality"),
                    "released_reply": wordplay.get("released_reply"),
                    "failure_reasons": wordplay.get("failure_reasons"),
                },
                "wrong_first_selector": wrong_first,
                "coordinated_family_gain": {
                    "parent": _family_count(parent_main, "coordinated_target"),
                    "learned": _family_count(reload_main, "coordinated_target"),
                    "interpretation": (
                        "Coordinated accuracy/clarity and coordinated pronouns "
                        "require explicit clarification in both parent and "
                        "learned states; the prior v1 learned 3/3 claim was "
                        "silent target dropping and is retracted. The actual "
                        "learned gain on these controls is null."),
                },
            },
            "corrected_prior_claims": {
                "prior_schema": "ocelot_independent_learning_acquisition.v1",
                "prior_family2_claim": "3/3 learned transfer on coordinated_target",
                "corrected_family2_outcome": _family_count(
                    reload_main, "coordinated_target"),
                "prior_wordplay_claim": "1/1 wordplay control passed",
                "corrected_wordplay_outcome": wordplay,
                "prior_clarification_measure": (
                    "any nonempty reply counted as clarification; all replies "
                    "responding to the turn were concatenated instead of the "
                    "released reply"),
                "corrected_clarification_measure": (
                    "only the graph-released reply is scored; a question that "
                    "names the unresolved/ambiguous target is required and "
                    "effects are checked"),
            },
            "failures_and_limits": [],
        }
        if not replay or replay[0]["outcome"] != "passed":
            result["result"]["failures_and_limits"].append(
                "learned lesson did not pass v2 independent validation replay")
        if len(bindings) != 1:
            result["result"]["failures_and_limits"].append(
                f"expected one adopted binding, found {len(bindings)}")
        if result["arms"]["learned"]["repeat_suppression"]["new_lessons"] != 0:
            result["result"]["failures_and_limits"].append(
                "repeat evidence minted another lesson")
        if _family_count(withdraw_main, "postnominal_possessive")[0] != 0:
            result["result"]["failures_and_limits"].append(
                "withdrawal did not remove family-1 gain")
        if _family_count(reload_main, "postnominal_possessive")[0] != \
                _family_count(reload_main, "postnominal_possessive")[1]:
            result["result"]["failures_and_limits"].append(
                "family-1 sealed cases did not fully pass after reload")
        for arm_name in ("frozen_parent", "no_teaching",
                         "consolidation_disabled", "transcript_only"):
            arm_rows = result["arms"][arm_name]["sealed_and_controls"]
            if any(row["passed"] for row in arm_rows
                   if row["family"] == "postnominal_possessive"):
                result["result"]["failures_and_limits"].append(
                    f"{arm_name} passed a target discriminating case unexpectedly")
        # Coordinated and unresolved-pronoun cases must never pass by silently
        # binding a single candidate in the v2 evaluator.
        for arm_name, rows in (
                ("parent", parent_main),
                ("learned", reload_main),
                ("withdrawn", withdraw_main),
                ("restored", restore_main)):
            for row in rows:
                if (row["family"] in {"coordinated_target",
                                      "pronoun_coordination"}
                        and row["passed"]
                        and (row["learned_binding_applied"] or 0) == 1.0):
                    result["result"]["failures_and_limits"].append(
                        f"{arm_name} credited silent coordination drop: "
                        f"{row['case_id']}")
        result["cost"] = {
            "wall_seconds": round(time.monotonic() - started, 3),
            "qwen_tokens": 0,
            "qwen_teacher_calls": 0,
            "model_calls": 0,
            "blocked_python_io_attempts": len(blocked_io or []),
            "isolated_agents_loaded": (
                1 + 6 + len(all_cases) * 8 + len(validation) * 2 + 1),
        }
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(
        json.dumps(result, indent=2, ensure_ascii=False, sort_keys=True) + "\n",
        encoding="utf-8")
    return result


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    attempts: list[str] = []

    def deny(event: str, _args: Any) -> None:
        if event in {"socket.connect", "socket.sendto", "subprocess.Popen",
                     "os.system"}:
            attempts.append(event)
            raise PermissionError(event)

    sys.addaudithook(deny)
    result = run(args.output, blocked_io=attempts)
    print(json.dumps({
        "output": str(args.output),
        "result": result["result"],
        "cost": result["cost"],
        "blocked_python_io": result["blocked_python_io"],
    }, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
