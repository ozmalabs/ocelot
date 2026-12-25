#!/usr/bin/env python3
"""Phase 4 independently acquired reporter/belief-holder relation experiment.

Freezes the relation learner/grammar/validation/sealed cases before the trial:
the adapter only projects parsed attribution evidence; native seed rules mint
graph-owned gaps/corrections, derive reporter (outer/rank-1) and belief-holder
(inner/rank-2) bindings with AntiUnify/AntiUnifyWitness, independently replay
each binding, adopt only all-cases witnesses, materialize existing-schema
Proposition evidence and answer role queries from the graph.

No Qwen teacher is imported or called. Every arm runs on isolated copies; the
CLI audit hook denies sockets/subprocesses. Expected labels stay host-side.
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
    OPERATION as TARGET_OPERATION,
    _case_passed_v2,
    _message_facts,
    bounded_turn,
    local_lesson_summary,
    replay_local_lessons_v2,
)
from domains.local_relation_learning import (  # noqa: E402
    EVALUATOR_ID as RELATION_EVALUATOR_ID,
    OPERATION as RELATION_OPERATION,
    POLICY_TYPE as RELATION_POLICY_TYPE,
    bind_adapter_class,
    evaluate_relation_cases,
    relation_summary,
    replay_relation_lessons,
)
from substrate.boot_core import CORE_SEEDS  # noqa: E402
from substrate.boot_profiles import CONVERSATION_SEED_ANCHORS  # noqa: E402
from substrate.world_adapter import WorldAdapter  # noqa: E402

CASES = ROOT / "evaluation/reports/ocelot_independent_learning_phase4_cases_20261218.json"
V2_CASES = ROOT / "evaluation/reports/ocelot_independent_learning_cases_v2_20261218.json"
SEEDS = tuple(CORE_SEEDS) + tuple(CONVERSATION_SEED_ANCHORS) + (
    "consolidation_scheduler",
    "local_lesson_learning",
    "local_relation_learning",
)
HASH_FILES = (
    "domains/comprehend_text.py",
    "domains/local_lesson_learning.py",
    "domains/local_relation_learning.py",
    "domains/conversation_action.py",
    "substrate/world_adapter.py",
    "seeds/local_lesson_learning.json",
    "seeds/local_relation_learning.json",
    "seeds/conversation_self_concern.json",
    "runners/dsl/python/substrate_rs/_native.abi3.so",
    "evaluation/reports/ocelot_independent_learning_phase4_cases_20261218.json",
    "evaluation/reports/ocelot_independent_learning_cases_v2_20261218.json",
    "scripts/ocelot_independent_learning_phase4_experiment.py",
)


def _sha(path: Path) -> str:
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def _set_policies(agent: Any, *, relation_observe: float,
                  relation_enabled: float, local_observe: float,
                  local_enabled: float, scheduler: float) -> None:
    agent.inner.set_attr(agent.agent, "local_qwen_teacher_enabled", 0)
    for node in list(agent.s.nodes(RELATION_POLICY_TYPE)):
        if agent.s.has_node(node):
            agent.inner.set_attr(node, "observe", float(relation_observe))
            agent.inner.set_attr(node, "enabled", float(relation_enabled))
    for node in list(agent.s.nodes("LessonOriginationPolicy")):
        if agent.s.has_node(node):
            agent.inner.set_attr(node, "observe", float(local_observe))
            agent.inner.set_attr(node, "enabled", float(local_enabled))
    for node in list(agent.s.nodes("ConsolidationSchedulerPolicy")):
        if agent.s.has_node(node):
            agent.inner.set_attr(node, "enabled", float(scheduler))


def _settle(agent: Any, rounds: int = 6) -> None:
    for _ in range(rounds):
        agent.inner.run_rules(max_steps=2000)


def _idle(agent: Any, *, epochs: int = 120) -> None:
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


def _counts(agent: Any) -> dict:
    rel = relation_summary(agent)
    local = local_lesson_summary(agent)
    return {
        "relation": rel["counts"],
        "relation_gaps": len(rel["gaps"]),
        "relation_corrections": len(rel["corrections"]),
        "relation_proposals": len(rel["proposals"]),
        "relation_lessons": len(rel["lessons"]),
        "relation_bindings": len(rel["bindings"]),
        "local_origins": len(local.get("origins") or []),
        "local_lessons": len(local.get("lessons") or []),
        "local_bindings": len(local.get("bindings") or []),
        "teacher_requests": rel["counts"]["teacher_requests"],
        "teacher_evidence": rel["counts"]["teacher_evidence"],
        "host_actions": rel["counts"]["host_actions"],
    }


def _summary(agent: Any) -> dict:
    return {
        "relation": relation_summary(agent),
        "local_lesson": local_lesson_summary(agent),
        "counts": _counts(agent),
    }


def _save_arm(agent: Any, path: Path) -> dict:
    agent.save(str(path))
    return {"path_name": path.name, "sha256": _sha(path),
            "bytes": path.stat().st_size}


def _run_turns(agent: Any, turns: list[dict], *, speaker_default: str) -> list[dict]:
    rows = []
    for turn in turns:
        mid, reply = bounded_turn(
            agent, str(turn["text"]),
            speaker=str(turn.get("speaker") or speaker_default))
        attrs = agent.s.node(mid)["attrs"]
        rows.append({
            "role": turn.get("role"),
            "text": turn.get("text"),
            "speaker": turn.get("speaker"),
            "message_id": int(mid.value),
            "comprehension_kind": attrs.get("comp_kind"),
            "intent": attrs.get("comp_intent"),
            "released_reply": reply,
        })
    return rows


def _train_arm(agent: Any, turns: list[dict], *, first_family_turns: list[dict],
               consolidate: bool) -> dict:
    relation_rows = _run_turns(
        agent, turns, speaker_default="RelationTrainer")
    local_rows = _run_turns(
        agent, first_family_turns, speaker_default="LocalTrainer")
    _settle(agent)
    if consolidate:
        _idle(agent)
    else:
        _settle(agent)
    return {"relation_turns": relation_rows, "local_turns": local_rows}


def _evaluate_first_family(save_path: Path, cases: list[dict]) -> list[dict]:
    rows = []
    for case in cases:
        agent = None
        try:
            agent = WorldAdapter.load(str(save_path))
            _set_policies(
                agent, relation_observe=0.0, relation_enabled=0.0,
                local_observe=0.0, local_enabled=0.0, scheduler=0.0)
            before = _counts(agent)
            mid, reply = bounded_turn(
                agent, str(case.get("text") or ""),
                speaker="FrozenFirstFamilyEvaluator")
            facts = _message_facts(agent, mid, released_reply=reply)
            after = _counts(agent)
            passed, quality = _case_passed_v2(
                case, facts,
                lesson_count_delta=(
                    after["local_lessons"] - before["local_lessons"]),
                teacher_delta=(
                    after["teacher_requests"] - before["teacher_requests"]),
                host_delta=after["host_actions"] - before["host_actions"])
            rows.append({
                "case_id": case.get("case_id"),
                "family": case.get("family"),
                "text": case.get("text"),
                "expected": case.get("expected"),
                "target": facts.get("target"),
                "released_reply": reply,
                "self_concerns": facts.get("self_concerns"),
                "learned_binding_applied": facts.get("learned_binding_applied"),
                "route_preserved": quality["route_preserved"],
                "answer_quality": quality["answer_quality"],
                "effects_ok": quality["effects_ok"],
                "failure_reasons": quality["failure_reasons"],
                "passed": bool(passed),
                "teacher_request_delta": (
                    after["teacher_requests"] - before["teacher_requests"]),
                "host_action_delta": (
                    after["host_actions"] - before["host_actions"]),
            })
        finally:
            if agent is not None:
                agent.close()
    return rows


def _family_summary(rows: list[dict]) -> dict:
    out: dict[str, dict] = {}
    for row in rows:
        family = str(row.get("family") or "")
        bucket = out.setdefault(family, {"passed": 0, "total": 0,
                                         "case_ids": []})
        bucket["total"] += 1
        bucket["passed"] += int(bool(row.get("passed")))
        bucket["case_ids"].append(row.get("case_id"))
    return out


def _count_passed(rows: list[dict]) -> list[int]:
    return [sum(int(bool(row.get("passed"))) for row in rows), len(rows)]


def _select(rows: list[dict], *, role: str | None = None,
            expected_outcome: str | None = None) -> list[dict]:
    out = rows
    if role is not None:
        out = [row for row in out if str(row.get("role")) == role]
    if expected_outcome is not None:
        out = [row for row in out
               if str(row.get("expected_outcome", "answer")) == expected_outcome]
    return out


def _answered_count(rows: list[dict]) -> int:
    return sum(1 for row in rows
               if float((row.get("query") or {}).get("answered") or 0.0) >= 1.0)


def run(output: Path, *, blocked_io: list[str] | None = None) -> dict:
    started = time.monotonic()
    manifest = json.loads(CASES.read_text(encoding="utf-8"))
    training = list(manifest["training_turns"])
    first_training = list(manifest["first_family_training_turns"])
    bad_training = list(manifest["bad_evidence_training_turns"])
    validation = list(manifest["validation_cases"])
    sealed = list(manifest["sealed_cases"])
    controls = list(manifest["control_cases"])
    first_cases = list(manifest["first_family_cases"])
    relation_eval_cases = sealed + controls
    result: dict[str, Any] = {
        "schema": "ocelot_independent_learning_phase4.v1",
        "teacher_disconnected": True,
        "qwen_teacher_calls": 0,
        "model_calls": 0,
        "blocked_python_io": list(blocked_io or []),
        "sources": {name: _sha(ROOT / name) for name in HASH_FILES},
        "seeds": list(SEEDS),
        "manifest": {
            "path": str(CASES.relative_to(ROOT)),
            "sha256": _sha(CASES),
            "frozen_before_trial": True,
            "training_turns": training,
            "first_family_training_turns": first_training,
            "bad_evidence_training_turns": bad_training,
            "validation_cases": validation,
            "sealed_cases": sealed,
            "control_cases": controls,
            "first_family_cases": first_cases,
        },
        "cost": {},
        "arms": {},
        "result": {},
    }
    loads = 0
    with tempfile.TemporaryDirectory(prefix="ocelot-phase4-") as tmp:
        temp = Path(tmp)
        base_agent = WorldAdapter(seeds=SEEDS)
        bind_adapter_class(base_agent)
        loads += 1
        try:
            _set_policies(
                base_agent, relation_observe=0.0, relation_enabled=0.0,
                local_observe=0.0, local_enabled=0.0, scheduler=0.0)
            base_save = temp / "base.save"
            result["base_checkpoint"] = _save_arm(base_agent, base_save)
            base_summary = _summary(base_agent)
        finally:
            base_agent.close()

        def fresh_arm(*, relation_observe: float, relation_enabled: float,
                      local_observe: float = 0.0,
                      local_enabled: float = 0.0,
                      scheduler: float = 0.0):
            nonlocal loads
            loads += 1
            agent = WorldAdapter.load(str(base_save))
            _set_policies(
                agent, relation_observe=relation_observe,
                relation_enabled=relation_enabled,
                local_observe=local_observe, local_enabled=local_enabled,
                scheduler=scheduler)
            return agent

        # 1. Frozen parent: same runtime, no experience, learner disabled.
        parent = fresh_arm(relation_observe=1.0, relation_enabled=0.0)
        try:
            summary = _summary(parent)
            parent_save = temp / "frozen-parent.save"
            save_parent = _save_arm(parent, parent_save)
        finally:
            parent.close()
        parent_rows = evaluate_relation_cases(parent_save, relation_eval_cases)
        loads += 2 * len(relation_eval_cases)
        result["arms"]["frozen_parent"] = {
            "save": save_parent,
            "summary": summary,
            "sealed_and_controls": parent_rows,
            "by_family": _family_summary(parent_rows),
            "answered_count": _answered_count(parent_rows),
        }

        # 2. No-teaching control: learner enabled, zero experiences.
        no_teach = fresh_arm(
            relation_observe=1.0, relation_enabled=1.0, scheduler=1.0)
        try:
            _settle(no_teach)
            summary = _summary(no_teach)
            no_teach_save = temp / "no-teaching.save"
            save_no_teach = _save_arm(no_teach, no_teach_save)
        finally:
            no_teach.close()
        no_teach_rows = evaluate_relation_cases(
            no_teach_save, relation_eval_cases)
        loads += 2 * len(relation_eval_cases)
        result["arms"]["no_teaching"] = {
            "save": save_no_teach,
            "summary": summary,
            "sealed_and_controls": no_teach_rows,
            "by_family": _family_summary(no_teach_rows),
            "answered_count": _answered_count(no_teach_rows),
        }

        # 3. Consolidation-disabled control: experiences, no scheduler replay.
        consol = fresh_arm(
            relation_observe=1.0, relation_enabled=1.0, scheduler=0.0)
        try:
            training_rows = _train_arm(
                consol, training, first_family_turns=[],
                consolidate=False)
            summary = _summary(consol)
            consol_save = temp / "consolidation-disabled.save"
            save_consol = _save_arm(consol, consol_save)
        finally:
            consol.close()
        consol_rows = evaluate_relation_cases(
            consol_save, relation_eval_cases)
        loads += 2 * len(relation_eval_cases)
        result["arms"]["consolidation_disabled"] = {
            "save": save_consol,
            "training": training_rows,
            "summary": summary,
            "sealed_and_controls": consol_rows,
            "by_family": _family_summary(consol_rows),
            "answered_count": _answered_count(consol_rows),
        }

        # 4. Transcript-only control: experiences retained, learner disabled.
        transcript = fresh_arm(
            relation_observe=1.0, relation_enabled=0.0, scheduler=0.0)
        try:
            training_rows = _train_arm(
                transcript, training, first_family_turns=[],
                consolidate=False)
            summary = _summary(transcript)
            transcript_save = temp / "transcript-only.save"
            save_transcript = _save_arm(transcript, transcript_save)
        finally:
            transcript.close()
        transcript_rows = evaluate_relation_cases(
            transcript_save, relation_eval_cases)
        loads += 2 * len(relation_eval_cases)
        result["arms"]["transcript_only"] = {
            "save": save_transcript,
            "training": training_rows,
            "summary": summary,
            "sealed_and_controls": transcript_rows,
            "by_family": _family_summary(transcript_rows),
            "answered_count": _answered_count(transcript_rows),
        }

        # 5. False-evidence control: swapped role corrections.
        bad = fresh_arm(
            relation_observe=1.0, relation_enabled=1.0, scheduler=1.0)
        try:
            training_rows = _train_arm(
                bad, bad_training, first_family_turns=[], consolidate=True)
            pre_replay = _summary(bad)
            bad_replay = replay_relation_lessons(bad, validation)
            loads += len(validation)
            _settle(bad)
            post_replay = _summary(bad)
            bad_save = temp / "bad-evidence.save"
            save_bad = _save_arm(bad, bad_save)
        finally:
            bad.close()
        bad_rows = evaluate_relation_cases(bad_save, relation_eval_cases)
        loads += 2 * len(relation_eval_cases)
        result["arms"]["bad_evidence"] = {
            "save": save_bad,
            "training": training_rows,
            "pre_replay_summary": pre_replay,
            "replay": bad_replay,
            "post_replay_summary": post_replay,
            "sealed_and_controls": bad_rows,
            "by_family": _family_summary(bad_rows),
            "answered_count": _answered_count(bad_rows),
        }

        # 6. Learned arm: relation + first-family local lessons in one profile.
        learned = fresh_arm(
            relation_observe=1.0, relation_enabled=1.0,
            local_observe=1.0, local_enabled=1.0, scheduler=1.0)
        try:
            training_rows = _train_arm(
                learned, training, first_family_turns=first_training,
                consolidate=True)
            pre_replay = _summary(learned)
            v2_validation = list(json.loads(
                V2_CASES.read_text(encoding="utf-8"))["validation_cases"])
            local_replay = replay_local_lessons_v2(learned, v2_validation)
            loads += len(v2_validation)
            relation_replay = replay_relation_lessons(learned, validation)
            loads += len(validation)
            _settle(learned)
            post_replay = _summary(learned)
            learned_save = temp / "learned.save"
            save_learned = _save_arm(learned, learned_save)
        finally:
            learned.close()

        reload_rows = evaluate_relation_cases(learned_save, relation_eval_cases)
        loads += 2 * len(relation_eval_cases)
        first_family_rows = _evaluate_first_family(learned_save, first_cases)
        loads += len(first_cases)

        reporter_withdrawn = evaluate_relation_cases(
            learned_save, relation_eval_cases,
            withdraw_roles={"reporter"})
        loads += 2 * len(relation_eval_cases)
        holder_withdrawn = evaluate_relation_cases(
            learned_save, relation_eval_cases,
            withdraw_roles={"belief_holder"})
        loads += 2 * len(relation_eval_cases)
        both_withdrawn = evaluate_relation_cases(
            learned_save, relation_eval_cases,
            withdraw_roles={"reporter", "belief_holder"})
        loads += 2 * len(relation_eval_cases)
        restored_rows = evaluate_relation_cases(
            learned_save, relation_eval_cases)
        loads += 2 * len(relation_eval_cases)
        restored_first = _evaluate_first_family(learned_save, first_cases)
        loads += len(first_cases)

        # Repeat identical evidence after reload with all learned bindings
        # withdrawn; semantic guards should prevent new origins/proposals/
        # lessons/bindings.
        repeat = WorldAdapter.load(str(learned_save))
        loads += 1
        try:
            repeat_before = _summary(repeat)
            for node in list(repeat.s.nodes("LearnedInstructionConstruction")):
                if not repeat.s.has_node(node):
                    continue
                attrs = repeat.s.node(node)["attrs"]
                if attrs.get("operation") in {
                        RELATION_OPERATION, TARGET_OPERATION}:
                    repeat.inner.set_attr(node, "status", "withdrawn")
            _set_policies(
                repeat, relation_observe=1.0, relation_enabled=1.0,
                local_observe=1.0, local_enabled=1.0, scheduler=1.0)
            repeat_turns = _train_arm(
                repeat, training, first_family_turns=first_training,
                consolidate=True)
            repeat_after = _summary(repeat)
        finally:
            repeat.close()

        result["arms"]["learned"] = {
            "save": save_learned,
            "training": training_rows,
            "pre_replay_summary": pre_replay,
            "local_replay": local_replay,
            "relation_replay": relation_replay,
            "post_replay_summary": post_replay,
            "after_reload": {
                "sealed_and_controls": reload_rows,
                "by_family": _family_summary(reload_rows),
                "answered_count": _answered_count(reload_rows),
                "first_family": first_family_rows,
                "first_family_passed": _count_passed(first_family_rows),
            },
            "selective_withdrawal": {
                "reporter_withdrawn": {
                    "rows": reporter_withdrawn,
                    "reporter_answer_passed": _count_passed(_select(
                        reporter_withdrawn, role="reporter",
                        expected_outcome="answer")),
                    "holder_answer_passed": _count_passed(_select(
                        reporter_withdrawn, role="belief_holder",
                        expected_outcome="answer")),
                    "answered_count": _answered_count(reporter_withdrawn),
                },
                "holder_withdrawn": {
                    "rows": holder_withdrawn,
                    "reporter_answer_passed": _count_passed(_select(
                        holder_withdrawn, role="reporter",
                        expected_outcome="answer")),
                    "holder_answer_passed": _count_passed(_select(
                        holder_withdrawn, role="belief_holder",
                        expected_outcome="answer")),
                    "answered_count": _answered_count(holder_withdrawn),
                },
                "both_withdrawn": {
                    "rows": both_withdrawn,
                    "answered_count": _answered_count(both_withdrawn),
                },
                "restoration": {
                    "rows": restored_rows,
                    "answer_passed": _count_passed(_select(
                        restored_rows, expected_outcome="answer")),
                    "passed": _count_passed(restored_rows),
                    "first_family_passed": _count_passed(restored_first),
                },
            },
            "repeat_suppression": {
                "before_counts": repeat_before["counts"],
                "after_counts": repeat_after["counts"],
                "new_relation_gaps": (
                    repeat_after["counts"]["relation_gaps"]
                    - repeat_before["counts"]["relation_gaps"]),
                "new_relation_corrections": (
                    repeat_after["counts"]["relation_corrections"]
                    - repeat_before["counts"]["relation_corrections"]),
                "new_relation_proposals": (
                    repeat_after["counts"]["relation_proposals"]
                    - repeat_before["counts"]["relation_proposals"]),
                "new_relation_lessons": (
                    repeat_after["counts"]["relation_lessons"]
                    - repeat_before["counts"]["relation_lessons"]),
                "new_relation_bindings": (
                    repeat_after["counts"]["relation_bindings"]
                    - repeat_before["counts"]["relation_bindings"]),
                "new_local_origins": (
                    repeat_after["counts"]["local_origins"]
                    - repeat_before["counts"]["local_origins"]),
                "new_local_lessons": (
                    repeat_after["counts"]["local_lessons"]
                    - repeat_before["counts"]["local_lessons"]),
                "new_local_bindings": (
                    repeat_after["counts"]["local_bindings"]
                    - repeat_before["counts"]["local_bindings"]),
                "training": repeat_turns,
            },
        }

        # Result synthesis.
        positive_sealed = _select(
            reload_rows, expected_outcome="answer")
        ambiguity_rows = _select(
            reload_rows, expected_outcome="ambiguous")
        absent_rows = _select(
            reload_rows, expected_outcome="absent")
        pre_counts = pre_replay["counts"]
        post_counts = post_replay["counts"]
        acquired = {
            "relation_gap_count": pre_counts["relation_gaps"],
            "relation_correction_count": pre_counts["relation_corrections"],
            "relation_proposal_count": pre_counts["relation_proposals"],
            "relation_lesson_count": pre_counts["relation_lessons"],
            "relation_binding_count": post_counts["relation_bindings"],
            "local_origin_count": pre_counts["local_origins"],
            "local_lesson_count": pre_counts["local_lessons"],
            "local_binding_count": post_counts["local_bindings"],
            "relation_replay_outcomes": [
                {
                    "relation_role": item["relation_role"],
                    "outcome": item["outcome"],
                    "passed_cases": item["passed_cases"],
                    "total_cases": item["total_cases"],
                    "witness_id": item["witness_id"],
                } for item in relation_replay
            ],
            "local_replay_outcome": (
                local_replay[0]["outcome"] if local_replay else None),
            "relation_bindings": post_replay["relation"]["bindings"],
            "local_bindings": post_replay["local_lesson"]["bindings"],
            "sealed_positive_passed": _count_passed(positive_sealed),
            "ambiguity_control_passed": _count_passed(ambiguity_rows),
            "absent_control_passed": _count_passed(absent_rows),
            "first_family_retained_after_reload": _count_passed(
                first_family_rows),
            "restored_relation_passed": _count_passed(restored_rows),
        }
        result["result"] = {
            "engineered_support": {
                "description": (
                    "Engineered before the frozen trial: mechanical parse "
                    "projection of attribution sources (noun-verb chains), "
                    "questions and copula role-label statements; graph rules "
                    "for gaps, corrections, AntiUnify/AntiUnifyWitness binding "
                    "derivation, replay witness adoption, Proposition "
                    "materialization and role-query answers; a mechanical "
                    "readback bridge for the graph-authored relation Message. "
                    "Acquired in the trial: two structural source-role "
                    "bindings (rank-1 reporter, rank-2 belief holder) induced "
                    "from local corrections and independently replayed."),
                "reused_existing_relation_machinery": (
                    "Proposition schema fields predicate=reported_speech / "
                    "attitude:belief, holder, content_surface, "
                    "supported_by_source_message; existing LessonCandidate -> "
                    "LessonReplay -> LearnedInstructionConstruction adoption "
                    "and AntiUnify/AntiUnifyWitness induction; existing "
                    "consolidation replay gating."),
            },
            "acquired": acquired,
            "graph_owned_gap_and_proposal": {
                "gaps": pre_replay["relation"]["gaps"],
                "proposals": pre_replay["relation"]["proposals"],
                "lessons": pre_replay["relation"]["lessons"],
                "gaps_before_replay": pre_counts["relation_gaps"],
                "proposals_before_replay": pre_counts["relation_proposals"],
                "bindings_before_replay": pre_counts["relation_bindings"],
            },
            "controls": {
                "frozen_parent_counts": result["arms"]["frozen_parent"]["summary"]["counts"],
                "frozen_parent_answered": result["arms"]["frozen_parent"]["answered_count"],
                "no_teaching_counts": result["arms"]["no_teaching"]["summary"]["counts"],
                "no_teaching_answered": result["arms"]["no_teaching"]["answered_count"],
                "consolidation_disabled_counts": result["arms"]["consolidation_disabled"]["summary"]["counts"],
                "consolidation_disabled_answered": result["arms"]["consolidation_disabled"]["answered_count"],
                "transcript_only_counts": result["arms"]["transcript_only"]["summary"]["counts"],
                "transcript_only_answered": result["arms"]["transcript_only"]["answered_count"],
                "bad_evidence_counts": result["arms"]["bad_evidence"]["post_replay_summary"]["counts"],
                "bad_evidence_replay": [
                    {"relation_role": item["relation_role"],
                     "outcome": item["outcome"],
                     "passed_cases": item["passed_cases"],
                     "total_cases": item["total_cases"]}
                    for item in bad_replay],
                "bad_evidence_answered": result["arms"]["bad_evidence"]["answered_count"],
                "reporter_withdrawn": result["arms"]["learned"][
                    "selective_withdrawal"]["reporter_withdrawn"],
                "holder_withdrawn": result["arms"]["learned"][
                    "selective_withdrawal"]["holder_withdrawn"],
                "both_withdrawn": result["arms"]["learned"][
                    "selective_withdrawal"]["both_withdrawn"],
                "restored": result["arms"]["learned"][
                    "selective_withdrawal"]["restoration"],
            },
            "failures_and_limits": [],
        }
        # Invariants / honest failure accounting.
        failures = result["result"]["failures_and_limits"]
        if pre_counts["relation_gaps"] < 1 or pre_counts["relation_proposals"] != 2:
            failures.append(
                f"expected graph-owned gaps>0 and 2 proposals, found "
                f"{pre_counts['relation_gaps']}/{pre_counts['relation_proposals']}")
        if len(relation_replay) != 2 or any(
                item["outcome"] != "passed" for item in relation_replay):
            failures.append("relation validation replay did not pass both roles")
        if post_counts["relation_bindings"] != 2:
            failures.append(
                f"expected 2 adopted relation bindings, found "
                f"{post_counts['relation_bindings']}")
        if _count_passed(positive_sealed)[0] != _count_passed(positive_sealed)[1]:
            failures.append("sealed positive relation cases did not all pass")
        if _count_passed(ambiguity_rows)[0] != _count_passed(ambiguity_rows)[1]:
            failures.append("ambiguity control did not clarify")
        if _count_passed(absent_rows)[0] != _count_passed(absent_rows)[1]:
            failures.append("unmatched-topic control was answered")
        if _count_passed(first_family_rows)[0] != _count_passed(first_family_rows)[1]:
            failures.append("first family was not retained after phase 4 reload")
        if result["arms"]["learned"]["repeat_suppression"]["new_relation_proposals"] != 0 \
                or result["arms"]["learned"]["repeat_suppression"]["new_relation_lessons"] != 0 \
                or result["arms"]["learned"]["repeat_suppression"]["new_relation_bindings"] != 0 \
                or result["arms"]["learned"]["repeat_suppression"]["new_local_origins"] != 0:
            failures.append("repeat identical evidence minted another lesson/origin")
        for arm_name in ("frozen_parent", "no_teaching",
                         "consolidation_disabled", "transcript_only",
                         "bad_evidence"):
            arm_rows = result["arms"][arm_name]["sealed_and_controls"]
            if any(row.get("query", {}).get("answered")
                   for row in arm_rows):
                failures.append(f"{arm_name} unexpectedly answered a relation query")
        sw = result["arms"]["learned"]["selective_withdrawal"]
        if sw["reporter_withdrawn"]["reporter_answer_passed"][0] != 0:
            failures.append("withdrawing reporter binding did not remove reporter answers")
        if sw["reporter_withdrawn"]["holder_answer_passed"][0] != \
                sw["reporter_withdrawn"]["holder_answer_passed"][1]:
            failures.append("withdrawing reporter binding disturbed holder answers")
        if sw["holder_withdrawn"]["holder_answer_passed"][0] != 0:
            failures.append("withdrawing holder binding did not remove holder answers")
        if sw["holder_withdrawn"]["reporter_answer_passed"][0] != \
                sw["holder_withdrawn"]["reporter_answer_passed"][1]:
            failures.append("withdrawing holder binding disturbed reporter answers")
        if sw["both_withdrawn"]["answered_count"] != 0:
            failures.append("full withdrawal still answered a relation query")
        if sw["restoration"]["passed"][0] != sw["restoration"]["passed"][1]:
            failures.append("restoration did not recover all relation cases")
        if sw["restoration"]["first_family_passed"][0] != \
                sw["restoration"]["first_family_passed"][1]:
            failures.append("restoration did not preserve first family")

        result["cost"] = {
            "wall_seconds": round(time.monotonic() - started, 3),
            "qwen_tokens": 0,
            "qwen_teacher_calls": 0,
            "model_calls": 0,
            "blocked_python_io_attempts": len(blocked_io or []),
            "isolated_agents_loaded": loads,
            "human_interventions": 0,
        }
        result["repeat_training_turns"] = repeat_turns
        result["base_summary_counts"] = base_summary["counts"]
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
        "result": result["result"]["acquired"],
        "controls": {
            "parent_answered": result["result"]["controls"]["frozen_parent_answered"],
            "no_teaching_answered": result["result"]["controls"]["no_teaching_answered"],
            "consolidation_disabled_answered": result["result"]["controls"]["consolidation_disabled_answered"],
            "transcript_only_answered": result["result"]["controls"]["transcript_only_answered"],
            "bad_evidence_answered": result["result"]["controls"]["bad_evidence_answered"],
        },
        "failures_and_limits": result["result"]["failures_and_limits"],
        "cost": result["cost"],
        "blocked_python_io": result["blocked_python_io"],
    }, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
