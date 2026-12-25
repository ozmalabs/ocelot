#!/usr/bin/env python3
"""Role/scope independence rung: cue learning vs position memorization.

Freezes a cue/scope learner and manifest, trains on reversed-position contrast
pairs with delayed local copula role labels, independently replays cue/scope
and position hypotheses with negative controls, adopts only all-case cue
witnesses, and evaluates sealed transfer + controls across isolated arms.
No Qwen teacher is imported or called; every arm is an isolated copy.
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
    OPERATION as RELATION_OPERATION,
    POLICY_TYPE as RELATION_POLICY_TYPE,
    bind_adapter_class as bind_relation_adapter_class,
    evaluate_relation_cases,
    relation_summary,
    replay_relation_lessons,
)
from domains.local_role_scope_learning import (  # noqa: E402
    OPERATION as ROLE_OPERATION,
    POLICY_TYPE as ROLE_POLICY_TYPE,
    _query_for_message,
    _proposition_rows as role_proposition_rows,
    _reply_proposition_ids as role_reply_proposition_ids,
    bind_adapter_class as bind_role_adapter_class,
    evaluate_role_cases,
    replay_role_lessons,
    role_summary,
)
from substrate.boot_core import CORE_SEEDS  # noqa: E402
from substrate.boot_profiles import CONVERSATION_SEED_ANCHORS  # noqa: E402
from substrate.world_adapter import WorldAdapter  # noqa: E402

CASES = ROOT / "evaluation/reports/ocelot_independent_learning_role_cases_v2_20261218.json"
PHASE4_CASES = ROOT / "evaluation/reports/ocelot_independent_learning_phase4_cases_20261218.json"
V2_CASES = ROOT / "evaluation/reports/ocelot_independent_learning_cases_v2_20261218.json"
DIAGNOSTIC_MANIFEST = (ROOT / "evaluation/reports/"
                       "ocelot_independent_learning_phase4_role_diagnostic_cases_20261218.json")
DIAGNOSTIC_REPORT = (ROOT / "evaluation/reports/"
                     "ocelot_independent_learning_phase4_role_diagnostic_20261218.json")
SEEDS = tuple(CORE_SEEDS) + tuple(CONVERSATION_SEED_ANCHORS) + (
    "consolidation_scheduler",
    "local_lesson_learning",
    "local_role_learning",
)
PHASE4_SEEDS = tuple(CORE_SEEDS) + tuple(CONVERSATION_SEED_ANCHORS) + (
    "consolidation_scheduler",
    "local_lesson_learning",
    "local_relation_learning",
)
HASH_FILES = (
    "domains/comprehend_text.py",
    "domains/local_lesson_learning.py",
    "domains/local_relation_learning.py",
    "domains/local_role_scope_learning.py",
    "domains/conversation_action.py",
    "substrate/world_adapter.py",
    "seeds/local_lesson_learning.json",
    "seeds/local_relation_learning.json",
    "seeds/local_role_learning.json",
    "tools/build_local_role_learning_seed.py",
    "evaluation/reports/ocelot_independent_learning_role_cases_v2_20261218.json",
    "evaluation/reports/ocelot_independent_learning_role_cases_20261218.json",
    "evaluation/reports/ocelot_independent_learning_cases_v2_20261218.json",
    "evaluation/reports/ocelot_independent_learning_phase4_cases_20261218.json",
    "evaluation/reports/ocelot_independent_learning_phase4_role_diagnostic_cases_20261218.json",
    "evaluation/reports/ocelot_independent_learning_phase4_role_diagnostic_20261218.json",
    "runners/dsl/python/substrate_rs/_native.abi3.so",
    "scripts/ocelot_independent_learning_role_experiment.py",
)


def _sha(path: Path) -> str:
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def _set_role_policies(agent: Any, *, observe: float, enabled: float,
                       local_observe: float = 0.0,
                       local_enabled: float = 0.0,
                       scheduler: float = 0.0) -> None:
    agent.inner.set_attr(agent.agent, "local_qwen_teacher_enabled", 0)
    for node in list(agent.s.nodes(ROLE_POLICY_TYPE)):
        if agent.s.has_node(node):
            agent.inner.set_attr(node, "observe", float(observe))
            agent.inner.set_attr(node, "enabled", float(enabled))
    for node in list(agent.s.nodes("LessonOriginationPolicy")):
        if agent.s.has_node(node):
            agent.inner.set_attr(node, "observe", float(local_observe))
            agent.inner.set_attr(node, "enabled", float(local_enabled))
    for node in list(agent.s.nodes("ConsolidationSchedulerPolicy")):
        if agent.s.has_node(node):
            agent.inner.set_attr(node, "enabled", float(scheduler))


def _set_phase4_policies(agent: Any, *, relation_observe: float,
                         relation_enabled: float, scheduler: float) -> None:
    agent.inner.set_attr(agent.agent, "local_qwen_teacher_enabled", 0)
    for node in list(agent.s.nodes(RELATION_POLICY_TYPE)):
        if agent.s.has_node(node):
            agent.inner.set_attr(node, "observe", float(relation_observe))
            agent.inner.set_attr(node, "enabled", float(relation_enabled))
    for node in list(agent.s.nodes("LessonOriginationPolicy")):
        if agent.s.has_node(node):
            agent.inner.set_attr(node, "observe", 0.0)
            agent.inner.set_attr(node, "enabled", 0.0)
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
    role = role_summary(agent)
    local = local_lesson_summary(agent)
    return {
        "role": role["counts"],
        "role_gaps": len(role["gaps"]),
        "role_corrections": len(role["corrections"]),
        "role_proposals": len(role["proposals"]),
        "role_lessons": len(role["lessons"]),
        "role_bindings": len(role["bindings"]),
        "local_origins": len(local.get("origins") or []),
        "local_lessons": len(local.get("lessons") or []),
        "local_bindings": len(local.get("bindings") or []),
        "teacher_requests": role["counts"]["teacher_requests"],
        "teacher_evidence": role["counts"]["teacher_evidence"],
        "host_actions": role["counts"]["host_actions"],
    }


def _summary(agent: Any) -> dict:
    return {
        "role": role_summary(agent),
        "local_lesson": local_lesson_summary(agent),
        "counts": _counts(agent),
    }


def _save_arm(agent: Any, path: Path) -> dict:
    agent.save(str(path))
    return {"path_name": path.name, "sha256": _sha(path),
            "bytes": path.stat().st_size}


def _run_turns(agent: Any, turns: list[dict], *,
               speaker_default: str) -> list[dict]:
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
            "session_id": attrs.get("active_persistent_conversation_id"),
            "comprehension_kind": attrs.get("comp_kind"),
            "intent": attrs.get("comp_intent"),
            "released_reply": reply,
        })
    return rows


def _train_role_arm(agent: Any, turns: list[dict], *,
                    first_family_turns: list[dict],
                    consolidate: bool) -> dict:
    role_rows = _run_turns(agent, turns, speaker_default="RoleTrainer")
    local_rows = _run_turns(
        agent, first_family_turns, speaker_default="LocalTrainer")
    _settle(agent)
    if consolidate:
        _idle(agent)
    else:
        _settle(agent)
    return {"role_turns": role_rows, "local_turns": local_rows}


def _evaluate_first_family(save_path: Path, cases: list[dict]) -> list[dict]:
    rows = []
    for case in cases:
        agent = None
        try:
            agent = WorldAdapter.load(str(save_path))
            _set_role_policies(
                agent, observe=0.0, enabled=0.0,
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
                "learned_binding_applied": facts.get(
                    "learned_binding_applied"),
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
            expected_outcome: str | None = None,
            family: str | None = None) -> list[dict]:
    out = rows
    if role is not None:
        out = [row for row in out if str(row.get("role")) == role]
    if expected_outcome is not None:
        out = [row for row in out
               if str(row.get("expected_outcome", "answer"))
               == expected_outcome]
    if family is not None:
        out = [row for row in out if str(row.get("family")) == family]
    return out


def _answered_count(rows: list[dict]) -> int:
    return sum(1 for row in rows
               if float((row.get("query") or {}).get("answered") or 0.0)
               >= 1.0)


def _delayed_original_attributions(save_path: Path) -> dict:
    """Query the originally mistaken statements' corrected claims after reload."""
    agent = None
    try:
        agent = WorldAdapter.load(str(save_path))
        _set_role_policies(
            agent, observe=1.0, enabled=0.0,
            local_observe=0.0, local_enabled=0.0, scheduler=0.0)
        agent.inner.set_attr(
            agent.agent, "active_persistent_conversation_id", "default")
        queries = [
            ("vault_reporter", "Who is the reporter for the vault claim?",
             "reporter", "guard"),
            ("vault_holder", "Who is the holder for the vault claim?",
             "belief_holder", "chef"),
            ("statue_reporter", "Who is the reporter for the statue claim?",
             "reporter", "driver"),
            ("statue_holder", "Who is the holder for the statue claim?",
             "belief_holder", "nurse"),
        ]
        rows = {}
        for key, text, role, expected in queries:
            q_mid, reply = bounded_turn(
                agent, text, speaker="DelayedEvaluator")
            query = _query_for_message(agent, q_mid)
            props = role_proposition_rows(agent)
            matching = [
                row for row in props
                if row.get("relation_role") == role
                and str(row.get("holder") or "").casefold()
                == expected.casefold()
                and row.get("linked_provenance")]
            reply_links = set(role_reply_proposition_ids(agent, q_mid))
            rows[key] = {
                "query": query,
                "released_reply": reply,
                "expected_surface": expected,
                "matching_proposition_ids": [
                    row["id"] for row in matching],
                "reply_proposition_ids": sorted(reply_links),
                "passed": bool(
                    float(query.get("answered") or 0.0) >= 1.0
                    and str(query.get("answer_surface") or "").casefold()
                    == expected.casefold()
                    and expected.casefold() in str(reply or "").casefold()
                    and matching
                    and any(row["id"] in reply_links for row in matching)),
            }
        return {
            "queries": rows,
            "all_passed": all(row["passed"] for row in rows.values()),
        }
    finally:
        if agent is not None:
            try:
                agent.close()
            except Exception:
                pass


def _claim_revision_control(save_path: Path, turn_text: str) -> dict:
    agent = None
    try:
        agent = WorldAdapter.load(str(save_path))
        _set_role_policies(
            agent, observe=1.0, enabled=0.0,
            local_observe=0.0, local_enabled=0.0, scheduler=0.0)
        agent.inner.set_attr(
            agent.agent, "active_persistent_conversation_id", "default")
        before = _summary(agent)
        before_bindings = [
            (b["relation_role"], b["binding_cue_surface"], b["status"])
            for b in before["role"]["bindings"]]
        mid, reply = bounded_turn(
            agent, turn_text, speaker="DelayedTrainer")
        _settle(agent)
        after = _summary(agent)
        after_bindings = [
            (b["relation_role"], b["binding_cue_surface"], b["status"])
            for b in after["role"]["bindings"]]
        q1_mid, q1_reply = bounded_turn(
            agent, "Who is the reporter for the vault claim?",
            speaker="DelayedEvaluator")
        q1 = _query_for_message(agent, q1_mid)
        q2_mid, q2_reply = bounded_turn(
            agent, "Who is the holder for the vault claim?",
            speaker="DelayedEvaluator")
        q2 = _query_for_message(agent, q2_mid)
        props = role_proposition_rows(agent)
        revisions = [
            node for node in agent.s.nodes("LocalRoleCorrection")
            if agent.s.has_node(node)
            and agent.s.node(node)["attrs"].get("correction_message_id")
            == int(mid.value)]
        epistemics_ok = all(
            str(row.get("epistemic_status") or "")
            == "attributed_not_verified" for row in props)
        role_stable = before_bindings == after_bindings
        no_new_learning = (
            after["counts"]["role_gaps"] - before["counts"]["role_gaps"] == 0
            and after["counts"]["role_corrections"]
            - before["counts"]["role_corrections"] == 0
            and after["counts"]["role_proposals"]
            - before["counts"]["role_proposals"] == 0
            and after["counts"]["role_lessons"]
            - before["counts"]["role_lessons"] == 0
            and after["counts"]["role_bindings"]
            - before["counts"]["role_bindings"] == 0)
        answered_correct = (
            float(q1.get("answered") or 0.0) >= 1.0
            and str(q1.get("answer_surface") or "").casefold() == "guard"
            and "guard" in str(q1_reply or "").casefold()
            and float(q2.get("answered") or 0.0) >= 1.0
            and str(q2.get("answer_surface") or "").casefold() == "chef"
            and "chef" in str(q2_reply or "").casefold())
        return {
            "claim_revision_turn": turn_text,
            "claim_revision_reply": reply,
            "role_corrections_from_claim_turn": len(revisions),
            "bindings_before": before_bindings,
            "bindings_after": after_bindings,
            "role_stable": bool(role_stable),
            "no_new_role_learning": bool(no_new_learning),
            "proposition_epistemics_all_attributed_not_verified": bool(
                epistemics_ok),
            "reporter_query": q1,
            "reporter_reply": q1_reply,
            "holder_query": q2,
            "holder_reply": q2_reply,
            "role_answers_preserved": bool(answered_correct),
            "propositions": props,
            "passed": bool(
                role_stable and no_new_learning and epistemics_ok
                and answered_correct and len(revisions) == 0),
        }
    finally:
        if agent is not None:
            try:
                agent.close()
            except Exception:
                pass


def run(output: Path, *, blocked_io: list[str] | None = None) -> dict:
    started = time.monotonic()
    manifest = json.loads(CASES.read_text(encoding="utf-8"))
    phase4_manifest = json.loads(PHASE4_CASES.read_text(encoding="utf-8"))
    v2_manifest = json.loads(V2_CASES.read_text(encoding="utf-8"))
    main_turns = list(manifest["main_training_turns"])
    first_training = list(manifest["first_family_training_turns"])
    bad_turns = list(manifest["bad_evidence_training_turns"])
    validation = list(manifest["validation_cases"])
    sealed = list(manifest["sealed_cases"])
    controls = list(manifest["control_cases"])
    first_cases = list(manifest["first_family_cases"])
    eval_cases = sealed + controls
    delayed = manifest["delayed_correction"]
    delayed_cases = list(delayed["cases"])

    result: dict[str, Any] = {
        "schema": "ocelot_independent_learning_role_scope.v2",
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
            "frozen_before_acquisition": bool(
                manifest.get("frozen_before_acquisition")),
            "diagnostic_manifest": str(DIAGNOSTIC_MANIFEST.relative_to(ROOT)),
            "diagnostic_manifest_sha256": _sha(DIAGNOSTIC_MANIFEST),
            "diagnostic_report": str(DIAGNOSTIC_REPORT.relative_to(ROOT)),
            "diagnostic_report_sha256": _sha(DIAGNOSTIC_REPORT),
            "main_training_turns": main_turns,
            "bad_evidence_training_turns": bad_turns,
            "validation_cases": validation,
            "sealed_cases": sealed,
            "control_cases": controls,
            "first_family_training_turns": first_training,
            "first_family_cases": first_cases,
            "delayed_correction": delayed,
        },
        "cost": {},
        "arms": {},
        "result": {},
    }
    state = {"loads": 0}
    with tempfile.TemporaryDirectory(prefix="ocelot-role-scope-") as tmp:
        temp = Path(tmp)
        base_agent = WorldAdapter(seeds=SEEDS)
        bind_role_adapter_class(base_agent)
        state["loads"] += 1
        try:
            _set_role_policies(
                base_agent, observe=0.0, enabled=0.0)
            base_save = temp / "base.save"
            result["base_checkpoint"] = _save_arm(base_agent, base_save)
            base_summary = _summary(base_agent)
        finally:
            base_agent.close()

        def fresh_arm(*, observe: float, enabled: float,
                      local_observe: float = 0.0,
                      local_enabled: float = 0.0,
                      scheduler: float = 0.0):
            state["loads"] += 1
            agent = WorldAdapter.load(str(base_save))
            _set_role_policies(
                agent, observe=observe, enabled=enabled,
                local_observe=local_observe, local_enabled=local_enabled,
                scheduler=scheduler)
            return agent

        # 1. Frozen parent (same runtime, no experience, learner disabled).
        parent = fresh_arm(observe=1.0, enabled=0.0)
        try:
            summary = _summary(parent)
            parent_save = temp / "frozen-parent.save"
            save_parent = _save_arm(parent, parent_save)
        finally:
            parent.close()
        parent_rows = evaluate_role_cases(parent_save, eval_cases)
        state["loads"] += 2 * len(eval_cases)
        result["arms"]["frozen_parent"] = {
            "save": save_parent,
            "summary": summary,
            "sealed_and_controls": parent_rows,
            "by_family": _family_summary(parent_rows),
            "answered_count": _answered_count(parent_rows),
        }

        # 2. No-teaching control.
        no_teach = fresh_arm(observe=1.0, enabled=1.0, scheduler=1.0)
        try:
            _settle(no_teach)
            summary = _summary(no_teach)
            no_teach_save = temp / "no-teaching.save"
            save_no_teach = _save_arm(no_teach, no_teach_save)
        finally:
            no_teach.close()
        no_teach_rows = evaluate_role_cases(no_teach_save, eval_cases)
        state["loads"] += 2 * len(eval_cases)
        result["arms"]["no_teaching"] = {
            "save": save_no_teach,
            "summary": summary,
            "sealed_and_controls": no_teach_rows,
            "by_family": _family_summary(no_teach_rows),
            "answered_count": _answered_count(no_teach_rows),
        }

        # 3. Consolidation-disabled control: experience retained, no replay.
        consol = fresh_arm(observe=1.0, enabled=1.0, scheduler=0.0)
        try:
            training_rows = _train_role_arm(
                consol, main_turns, first_family_turns=[],
                consolidate=False)
            summary = _summary(consol)
            consol_save = temp / "consolidation-disabled.save"
            save_consol = _save_arm(consol, consol_save)
        finally:
            consol.close()
        consol_rows = evaluate_role_cases(consol_save, eval_cases)
        state["loads"] += 2 * len(eval_cases)
        result["arms"]["consolidation_disabled"] = {
            "save": save_consol,
            "training": training_rows,
            "summary": summary,
            "sealed_and_controls": consol_rows,
            "by_family": _family_summary(consol_rows),
            "answered_count": _answered_count(consol_rows),
        }

        # 4. Transcript-only control: exposure visible, learner disabled.
        transcript = fresh_arm(observe=1.0, enabled=0.0, scheduler=0.0)
        try:
            training_rows = _train_role_arm(
                transcript, main_turns, first_family_turns=[],
                consolidate=False)
            summary = _summary(transcript)
            transcript_save = temp / "transcript-only.save"
            save_transcript = _save_arm(transcript, transcript_save)
        finally:
            transcript.close()
        transcript_rows = evaluate_role_cases(transcript_save, eval_cases)
        state["loads"] += 2 * len(eval_cases)
        result["arms"]["transcript_only"] = {
            "save": save_transcript,
            "training": training_rows,
            "summary": summary,
            "sealed_and_controls": transcript_rows,
            "by_family": _family_summary(transcript_rows),
            "answered_count": _answered_count(transcript_rows),
        }

        # 5. False-evidence control: swapped role corrections.
        bad = fresh_arm(observe=1.0, enabled=1.0, scheduler=1.0)
        try:
            training_rows = _train_role_arm(
                bad, bad_turns, first_family_turns=[], consolidate=True)
            pre_replay = _summary(bad)
            bad_replay = replay_role_lessons(bad, validation)
            state["loads"] += sum(
                item["total_cases"] for item in bad_replay)
            _settle(bad)
            post_replay = _summary(bad)
            bad_save = temp / "bad-evidence.save"
            save_bad = _save_arm(bad, bad_save)
        finally:
            bad.close()
        bad_rows = evaluate_role_cases(bad_save, eval_cases)
        state["loads"] += 2 * len(eval_cases)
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

        # 6. Learned arm: role learning + first-family acquisition.
        learned = fresh_arm(
            observe=1.0, enabled=1.0,
            local_observe=1.0, local_enabled=1.0, scheduler=1.0)
        try:
            training_rows = _train_role_arm(
                learned, main_turns, first_family_turns=first_training,
                consolidate=True)
            pre_replay = _summary(learned)
            local_replay = replay_local_lessons_v2(
                learned, list(v2_manifest["validation_cases"]))
            state["loads"] += len(v2_manifest["validation_cases"])
            role_replay = replay_role_lessons(learned, validation)
            state["loads"] += sum(
                item["total_cases"] for item in role_replay)
            _settle(learned)
            post_replay = _summary(learned)
            learned_save = temp / "learned.save"
            save_learned = _save_arm(learned, learned_save)
        finally:
            learned.close()

        reload_rows = evaluate_role_cases(learned_save, eval_cases)
        state["loads"] += 2 * len(eval_cases)
        first_family_rows = _evaluate_first_family(
            learned_save, first_cases)
        state["loads"] += len(first_cases)

        reporter_withdrawn = evaluate_role_cases(
            learned_save, eval_cases, withdraw_roles={"reporter"})
        state["loads"] += 2 * len(eval_cases)
        holder_withdrawn = evaluate_role_cases(
            learned_save, eval_cases, withdraw_roles={"belief_holder"})
        state["loads"] += 2 * len(eval_cases)
        both_withdrawn = evaluate_role_cases(
            learned_save, eval_cases,
            withdraw_roles={"reporter", "belief_holder"})
        state["loads"] += 2 * len(eval_cases)
        says_withdrawn = evaluate_role_cases(
            learned_save, eval_cases, withdraw_cues={"says"})
        state["loads"] += 2 * len(eval_cases)
        restored_rows = evaluate_role_cases(learned_save, eval_cases)
        state["loads"] += 2 * len(eval_cases)
        restored_first = _evaluate_first_family(learned_save, first_cases)
        state["loads"] += len(first_cases)

        # Repeat identical evidence after reload with learned bindings
        # withdrawn; semantic guards should suppress new origins/lessons.
        repeat = WorldAdapter.load(str(learned_save))
        state["loads"] += 1
        try:
            repeat_before = _summary(repeat)
            for node in list(repeat.s.nodes(
                    "LearnedInstructionConstruction")):
                if not repeat.s.has_node(node):
                    continue
                attrs = repeat.s.node(node)["attrs"]
                if attrs.get("operation") in {
                        ROLE_OPERATION, TARGET_OPERATION}:
                    repeat.inner.set_attr(node, "status", "withdrawn")
            _set_role_policies(
                repeat, observe=1.0, enabled=1.0,
                local_observe=1.0, local_enabled=1.0, scheduler=1.0)
            repeat_turns = _train_role_arm(
                repeat, main_turns, first_family_turns=first_training,
                consolidate=True)
            repeat_after = _summary(repeat)
        finally:
            repeat.close()

        result["arms"]["learned"] = {
            "save": save_learned,
            "training": training_rows,
            "pre_replay_summary": pre_replay,
            "local_replay": local_replay,
            "role_replay": role_replay,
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
                "says_withdrawn": {
                    "rows": says_withdrawn,
                    "vault_reporter_passed": _count_passed(_select(
                        says_withdrawn, role="reporter",
                        expected_outcome="answer",
                        family="sealed_vault_says")),
                    "vault_reversed_reporter_passed": _count_passed(_select(
                        says_withdrawn, role="reporter",
                        expected_outcome="answer",
                        family="sealed_vault_reversed")),
                    "statue_reporter_passed": _count_passed(_select(
                        says_withdrawn, role="reporter",
                        expected_outcome="answer",
                        family="sealed_statue_writes")),
                    "holder_answer_passed": _count_passed(_select(
                        says_withdrawn, role="belief_holder",
                        expected_outcome="answer")),
                    "answered_count": _answered_count(says_withdrawn),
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
                "new_role_gaps": (
                    repeat_after["counts"]["role_gaps"]
                    - repeat_before["counts"]["role_gaps"]),
                "new_role_corrections": (
                    repeat_after["counts"]["role_corrections"]
                    - repeat_before["counts"]["role_corrections"]),
                "new_role_proposals": (
                    repeat_after["counts"]["role_proposals"]
                    - repeat_before["counts"]["role_proposals"]),
                "new_role_lessons": (
                    repeat_after["counts"]["role_lessons"]
                    - repeat_before["counts"]["role_lessons"]),
                "new_role_bindings": (
                    repeat_after["counts"]["role_bindings"]
                    - repeat_before["counts"]["role_bindings"]),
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

        # 7. Delayed correction arm: early mistaken attribution labels,
        # topic switch, full reload, later corrected labels, replay, reload.
        delayed_agent = fresh_arm(
            observe=1.0, enabled=1.0, scheduler=1.0)
        state["loads"] += 1
        try:
            statements_rows = _run_turns(
                delayed_agent, delayed["statements"],
                speaker_default="DelayedTrainer")
            topic_rows = _run_turns(
                delayed_agent, [delayed["topic_switch"]],
                speaker_default="Neighbor")
            _settle(delayed_agent)
            early_rows = _run_turns(
                delayed_agent, delayed["early_mistaken_corrections"],
                speaker_default="DelayedTrainer")
            _settle(delayed_agent)
            early_summary = _summary(delayed_agent)
            early_save = temp / "delayed-early.save"
            save_delayed_early = _save_arm(delayed_agent, early_save)
        finally:
            delayed_agent.close()
        # Full reload after early mistaken labels and interruption.
        delayed_after_reload = WorldAdapter.load(str(early_save))
        state["loads"] += 1
        try:
            _set_role_policies(
                delayed_after_reload, observe=1.0, enabled=1.0,
                scheduler=1.0)
            late_rows = _run_turns(
                delayed_after_reload,
                delayed["delayed_correct_corrections"],
                speaker_default="DelayedTrainer")
            _settle(delayed_after_reload)
            after_late_before_idle = _summary(delayed_after_reload)
            _idle(delayed_after_reload)
            pre_replay_delayed = _summary(delayed_after_reload)
            delayed_replay = replay_role_lessons(
                delayed_after_reload, validation)
            state["loads"] += sum(
                item["total_cases"] for item in delayed_replay)
            _settle(delayed_after_reload)
            post_replay_delayed = _summary(delayed_after_reload)
            delayed_save = temp / "delayed-learned.save"
            save_delayed = _save_arm(
                delayed_after_reload, delayed_save)
        finally:
            delayed_after_reload.close()
        delayed_rows = evaluate_role_cases(delayed_save, delayed_cases)
        state["loads"] += 2 * len(delayed_cases)
        delayed_original = _delayed_original_attributions(delayed_save)
        state["loads"] += 1
        claim_control = _claim_revision_control(
            delayed_save,
            str(delayed["claim_revision_turn"]["text"]))
        state["loads"] += 1

        early_corrections = early_summary["role"]["corrections"]
        late_corrections = post_replay_delayed["role"]["corrections"]
        result["arms"]["delayed_correction"] = {
            "save": save_delayed,
            "early_save": save_delayed_early,
            "statement_turns": statements_rows,
            "topic_switch": topic_rows,
            "early_mistaken_correction_turns": early_rows,
            "early_summary": early_summary,
            "reloaded_before_delayed_corrections": True,
            "delayed_correct_correction_turns": late_rows,
            "after_delayed_corrections_before_idle": (
                after_late_before_idle),
            "pre_replay_summary": pre_replay_delayed,
            "replay": delayed_replay,
            "post_replay_summary": post_replay_delayed,
            "correction_status_transition": {
                "early_statuses": sorted(
                    str(row.get("status")) for row in early_corrections),
                "late_statuses": sorted(
                    str(row.get("status")) for row in late_corrections),
                "early_total": len(early_corrections),
                "late_total": len(late_corrections),
                "late_observed": sum(
                    1 for row in late_corrections
                    if row.get("status") == "observed"),
                "late_superseded": sum(
                    1 for row in late_corrections
                    if row.get("status") == "superseded"),
            },
            "after_reload": {
                "cases": delayed_rows,
                "by_family": _family_summary(delayed_rows),
                "answered_count": _answered_count(delayed_rows),
                "passed": _count_passed(delayed_rows),
                "original_corrected_attributions": delayed_original,
            },
            "claim_revision_control": claim_control,
        }

        # 8. Original phase4 regression on the preserved old seed.
        state["loads"] += 1
        phase4_agent = WorldAdapter(seeds=PHASE4_SEEDS)
        bind_relation_adapter_class(phase4_agent)
        try:
            _set_phase4_policies(
                phase4_agent, relation_observe=1.0,
                relation_enabled=1.0, scheduler=1.0)
            p4_training_rows = _run_turns(
                phase4_agent, list(phase4_manifest["training_turns"]),
                speaker_default="RelationTrainer")
            _settle(phase4_agent)
            _idle(phase4_agent)
            p4_pre = relation_summary(phase4_agent)
            p4_replay = replay_relation_lessons(
                phase4_agent, list(phase4_manifest["validation_cases"]))
            state["loads"] += len(phase4_manifest["validation_cases"])
            _settle(phase4_agent)
            p4_post = relation_summary(phase4_agent)
            p4_save = temp / "phase4-regression.save"
            save_p4 = _save_arm(phase4_agent, p4_save)
        finally:
            phase4_agent.close()
        p4_eval_cases = (list(phase4_manifest["sealed_cases"])
                         + list(phase4_manifest["control_cases"]))
        p4_rows = evaluate_relation_cases(p4_save, p4_eval_cases)
        state["loads"] += 2 * len(p4_eval_cases)
        result["arms"]["phase4_regression"] = {
            "save": save_p4,
            "training": p4_training_rows,
            "pre_replay_summary": p4_pre,
            "replay": p4_replay,
            "post_replay_summary": p4_post,
            "sealed_and_controls": p4_rows,
            "by_family": _family_summary(p4_rows),
            "passed": _count_passed(p4_rows),
        }

        # Result synthesis.
        pre_counts = pre_replay["counts"]
        post_counts = post_replay["counts"]
        positive_sealed = [
            row for row in reload_rows
            if str(row.get("family") or "").startswith("sealed_")
            and str(row.get("expected_outcome") or "answer") == "answer"]
        sealed_controls = [
            row for row in reload_rows
            if not str(row.get("family") or "").startswith("sealed_")]
        ambiguous_rows = _select(reload_rows, expected_outcome="ambiguous")
        absent_rows = _select(
            reload_rows, expected_outcome="absent")
        absent_role_rows = _select(
            reload_rows, expected_outcome="absent_role")
        cue_proposals = [
            row for row in pre_replay["role"]["proposals"]
            if row.get("hypothesis_kind") == "cue_scope_shape"]
        position_proposals = [
            row for row in pre_replay["role"]["proposals"]
            if row.get("hypothesis_kind") == "position_scope_hypothesis"]
        adopted_bindings = post_replay["role"]["bindings"]
        adopted_cue_bindings = [
            row for row in adopted_bindings
            if row.get("hypothesis_kind") == "cue_scope_shape"]
        adopted_position_bindings = [
            row for row in adopted_bindings
            if row.get("hypothesis_kind") == "position_scope_hypothesis"]
        acquired = {
            "role_gap_count": pre_counts["role_gaps"],
            "role_correction_count": pre_counts["role_corrections"],
            "role_proposal_count": pre_counts["role_proposals"],
            "role_lesson_count": pre_counts["role_lessons"],
            "role_binding_count": post_counts["role_bindings"],
            "cue_proposal_count": len(cue_proposals),
            "position_proposal_count": len(position_proposals),
            "adopted_cue_binding_count": len(adopted_cue_bindings),
            "adopted_position_binding_count": len(
                adopted_position_bindings),
            "local_origin_count": pre_counts["local_origins"],
            "local_lesson_count": pre_counts["local_lessons"],
            "local_binding_count": post_counts["local_bindings"],
            "role_replay_outcomes": [
                {
                    "relation_role": item["relation_role"],
                    "hypothesis_kind": item["hypothesis_kind"],
                    "binding_cue_surface": item["binding_cue_surface"],
                    "outcome": item["outcome"],
                    "passed_cases": item["passed_cases"],
                    "total_cases": item["total_cases"],
                    "witness_id": item["witness_id"],
                } for item in role_replay
            ],
            "local_replay_outcome": (
                local_replay[0]["outcome"] if local_replay else None),
            "role_bindings": adopted_bindings,
            "local_bindings": post_replay["local_lesson"]["bindings"],
            "sealed_positive_passed": _count_passed(positive_sealed),
            "sealed_controls_passed": _count_passed(sealed_controls),
            "ambiguity_controls_passed": _count_passed(ambiguous_rows),
            "absent_controls_passed": _count_passed(absent_rows),
            "absent_role_controls_passed": _count_passed(absent_role_rows),
            "first_family_retained_after_reload": _count_passed(
                first_family_rows),
            "restored_passed": _count_passed(restored_rows),
            "delayed_correction_cases_passed": _count_passed(delayed_rows),
            "delayed_original_corrected_attributions_passed": bool(
                delayed_original["all_passed"]),
            "delayed_claim_revision_passed": bool(
                claim_control["passed"]),
            "phase4_regression_passed": _count_passed(p4_rows),
        }
        result["result"] = {
            "engineered_support": {
                "description": (
                    "Engineered before the frozen trial: mechanical parse "
                    "projection of attribution sources with cue_surface, "
                    "cue node edges and structural scope_depth/scopes_over "
                    "relations; graph rules for gaps, copula role-label "
                    "corrections, later-label supersession, AntiUnify/"
                    "AntiUnifyWitness cue/scope and position hypothesis "
                    "proposals, independent replay verdict witnesses with "
                    "negative controls, adoption, Proposition "
                    "materialization and session-scoped role answers with "
                    "linked proposition provenance; mechanical release "
                    "bridge and replay/evaluation runner. Acquired in the "
                    "trial: four cue/scope bindings (says/writes -> reporter, "
                    "believes/thinks -> belief_holder, with source_rank and "
                    "scope_depth wildcarded by contrast) induced from "
                    "delayed local corrections and independently replayed."),
                "external_correction_labels_and_scaffolding": (
                    "The copula statements ('X is the reporter/holder') are "
                    "external correction labels supplied by the trainer; "
                    "role words are not mapped to verb cues or positions in "
                    "Python. The graph derives the cue/scope distinction from "
                    "contrasting correction shapes. All parsing, projection, "
                    "rules, witnesses, materialization and answers are "
                    "engineered scaffolding; the learned generalization is "
                    "the withheld cue-surface binding and its rank/scope "
                    "wildcarding, tested on fresh sealed wording/participants/"
                    "topics."),
                "reused_existing_relation_machinery": (
                    "Proposition schema fields predicate=reported_speech / "
                    "attitude:belief, holder, content_surface, "
                    "supported_by_source_message; existing LessonCandidate -> "
                    "LessonReplay -> LearnedInstructionConstruction adoption "
                    "and AntiUnify/AntiUnifyWitness; existing consolidation "
                    "replay gating and local target lesson retention."),
            },
            "acquired": acquired,
            "graph_owned_gap_and_proposal": {
                "gaps": pre_replay["role"]["gaps"],
                "proposals": pre_replay["role"]["proposals"],
                "lessons": pre_replay["role"]["lessons"],
                "gaps_before_replay": pre_counts["role_gaps"],
                "proposals_before_replay": pre_counts["role_proposals"],
                "bindings_before_replay": pre_counts["role_bindings"],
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
                     "hypothesis_kind": item["hypothesis_kind"],
                     "binding_cue_surface": item["binding_cue_surface"],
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
                "says_withdrawn": result["arms"]["learned"][
                    "selective_withdrawal"]["says_withdrawn"],
                "restored": result["arms"]["learned"][
                    "selective_withdrawal"]["restoration"],
            },
            "delayed_correction": result["arms"]["delayed_correction"][
                "correction_status_transition"],
            "validation_correction": (
                "v1 bad-evidence control exposed a missing symmetric reporter "
                "negative control for the holder cue 'thinks'; v2 adds "
                "role_val_neg_rep_thinks_only before rerunning acquisition. "
                "Sealed cases, training, learner and runtime are unchanged; "
                "v1 manifest/report are preserved as historical evidence."),
            "failures_and_limits": [],
        }
        # Honest invariants / failure accounting.
        failures = result["result"]["failures_and_limits"]
        if (pre_counts["role_gaps"] != 8
                or pre_counts["role_corrections"] != 8):
            failures.append(
                f"expected 8 graph-owned gaps/corrections, found "
                f"{pre_counts['role_gaps']}/{pre_counts['role_corrections']}")
        if len(cue_proposals) != 4 or len(position_proposals) < 2:
            failures.append(
                f"expected 4 cue proposals and >=2 position alternatives, "
                f"found {len(cue_proposals)}/{len(position_proposals)}")
        if len(adopted_cue_bindings) != 4 or adopted_position_bindings:
            failures.append(
                f"expected 4 adopted cue bindings and 0 position bindings, "
                f"found {len(adopted_cue_bindings)}/"
                f"{len(adopted_position_bindings)}")
        cue_mapping = {
            (row.get("relation_role"), row.get("binding_cue_surface"))
            for row in adopted_cue_bindings}
        if cue_mapping != {
                ("reporter", "says"), ("reporter", "writes"),
                ("belief_holder", "believes"),
                ("belief_holder", "thinks")}:
            failures.append(f"unexpected learned cue bindings: {cue_mapping}")
        for row in adopted_cue_bindings:
            template = json.loads(str(row.get("template_json") or "{}"))
            if not isinstance(template.get("source_rank"), list) or \
                    template.get("source_rank") != ["·?·"]:
                failures.append(
                    f"cue binding {row.get('binding_cue_surface')} did not "
                    f"wildcard source_rank: {template.get('source_rank')}")
            if not isinstance(template.get("scope_depth"), list) or \
                    template.get("scope_depth") != ["·?·"]:
                failures.append(
                    f"cue binding {row.get('binding_cue_surface')} did not "
                    f"wildcard scope_depth: {template.get('scope_depth')}")
        if any(item["outcome"] != "passed"
               for item in role_replay
               if item["hypothesis_kind"] == "cue_scope_shape"):
            failures.append("a cue/scope replay witness did not pass")
        if any(item["outcome"] != "failed"
               for item in role_replay
               if item["hypothesis_kind"] == "position_scope_hypothesis"):
            failures.append("a position hypothesis was not rejected by replay")
        if _count_passed(positive_sealed)[0] != _count_passed(
                positive_sealed)[1] or len(positive_sealed) != 8:
            failures.append("sealed positive role cases did not all pass")
        if result["arms"]["bad_evidence"]["post_replay_summary"][
                "counts"]["role_bindings"] != 0:
            failures.append("bad evidence adopted a role binding")
        if _count_passed(ambiguous_rows)[0] != _count_passed(
                ambiguous_rows)[1]:
            failures.append("ambiguity control did not clarify")
        if _count_passed(absent_rows)[0] != _count_passed(absent_rows)[1]:
            failures.append("absent control did not abstain")
        if _count_passed(absent_role_rows)[0] != _count_passed(
                absent_role_rows)[1]:
            failures.append("absent-role control produced a role attribution")
        if _count_passed(first_family_rows)[0] != _count_passed(
                first_family_rows)[1]:
            failures.append("first family was not retained after role reload")
        if _count_passed(restored_rows)[0] != _count_passed(
                restored_rows)[1]:
            failures.append("restoration did not recover all role cases")
        if _count_passed(delayed_rows)[0] != _count_passed(
                delayed_rows)[1]:
            failures.append("delayed correction cases did not all pass")
        if not delayed_original["all_passed"]:
            failures.append(
                "delayed corrected original attributions did not all pass")
        if not claim_control["passed"]:
            failures.append("claim revision control failed")
        if _count_passed(p4_rows)[0] != _count_passed(p4_rows)[1]:
            failures.append("phase4 regression did not pass")
        for arm_name in ("frozen_parent", "no_teaching",
                         "consolidation_disabled", "transcript_only",
                         "bad_evidence"):
            arm_rows = result["arms"][arm_name]["sealed_and_controls"]
            if any(row.get("query", {}).get("answered")
                   for row in arm_rows):
                failures.append(
                    f"{arm_name} unexpectedly answered a role query")
        sw = result["arms"]["learned"]["selective_withdrawal"]
        if sw["reporter_withdrawn"]["reporter_answer_passed"][0] != 0:
            failures.append(
                "withdrawing reporter bindings did not remove reporter answers")
        if sw["reporter_withdrawn"]["holder_answer_passed"][0] != \
                sw["reporter_withdrawn"]["holder_answer_passed"][1]:
            failures.append(
                "withdrawing reporter bindings disturbed holder answers")
        if sw["holder_withdrawn"]["holder_answer_passed"][0] != 0:
            failures.append(
                "withdrawing holder bindings did not remove holder answers")
        if sw["holder_withdrawn"]["reporter_answer_passed"][0] != \
                sw["holder_withdrawn"]["reporter_answer_passed"][1]:
            failures.append(
                "withdrawing holder bindings disturbed reporter answers")
        if sw["both_withdrawn"]["answered_count"] != 0:
            failures.append("full withdrawal still answered a role query")
        if sw["says_withdrawn"]["vault_reporter_passed"][0] != 0:
            failures.append(
                "withdrawing says cue did not remove says-based reporter answers")
        if sw["says_withdrawn"]["statue_reporter_passed"][0] != \
                sw["says_withdrawn"]["statue_reporter_passed"][1]:
            failures.append(
                "withdrawing says cue disturbed writes-based reporter answers")
        if sw["restoration"]["first_family_passed"][0] != \
                sw["restoration"]["first_family_passed"][1]:
            failures.append("restoration did not preserve first family")
        repeat = result["arms"]["learned"]["repeat_suppression"]
        if any(repeat[key] != 0 for key in (
                "new_role_gaps", "new_role_corrections",
                "new_role_proposals", "new_role_lessons",
                "new_role_bindings", "new_local_origins",
                "new_local_lessons", "new_local_bindings")):
            failures.append("repeat identical evidence minted a new record")
        transition = result["arms"]["delayed_correction"][
            "correction_status_transition"]
        if transition["late_observed"] != 4 or \
                transition["late_superseded"] != 4:
            failures.append(
                f"delayed correction did not supersede early labels: "
                f"{transition}")
        if any(item["outcome"] != "passed"
               for item in delayed_replay):
            failures.append("delayed correction replay did not pass")

        result["result"]["nulls_and_limits"] = [
            "This is a bounded two-source attribution-chain mechanism on a "
            "frozen grammar/wording family; it does not claim open-domain "
            "attribution or lexical synonym generalization beyond the cues "
            "present in local corrections.",
            "Unseen cue control ('suggests') abstains rather than "
            "generalizing by lexical class; this is a reported null for "
            "unseen-cue generalization, not a hidden pass.",
            "External copula role labels ('X is the reporter/holder') and "
            "the cue/scope scaffold are engineered; only the contrastively "
            "derived cue binding with wildcarded rank/scope is acquired.",
            "Position/scope hypotheses were retained and independently "
            "replayed with negative controls; they failed replay and were "
            "not adopted, so rank remained a rejected hypothesis here.",
            "Parse projection is host-side mechanical scaffolding; no live "
            "production checkpoint, service, Qwen call or host mutation was "
            "used.",
        ]
        result["cost"] = {
            "wall_seconds": round(time.monotonic() - started, 3),
            "qwen_tokens": 0,
            "qwen_teacher_calls": 0,
            "model_calls": 0,
            "blocked_python_io_attempts": len(blocked_io or []),
            "isolated_agents_loaded": state["loads"],
            "human_interventions": 0,
        }
        result["base_summary_counts"] = base_summary["counts"]
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(
        json.dumps(result, indent=2, ensure_ascii=False, sort_keys=True)
        + "\n",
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
        "acquired": result["result"]["acquired"],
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
