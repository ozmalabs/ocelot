#!/usr/bin/env python3
"""Cue-category acquisition rung: zero-shot structure transfer vs outcomes.

Freezes a cue-category learner and manifest, trains the prior role/scope
learner (unchanged), evaluates genuine zero-shot unseen-cue transfer from
observed relational structure, then evaluates outcome-grounded acquisition
from independent observable events with no corrective labels across isolated
arms, selective withdrawals, restoration, full reloads, session isolation and
prior-binding regression.  No Qwen teacher/service is imported or called; every
arm runs on disposable copies with teacher transport denied.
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

from domains.local_lesson_learning import bounded_turn  # noqa: E402
from domains.local_role_scope_learning import (  # noqa: E402
    POLICY_TYPE as ROLE_POLICY_TYPE,
    bind_adapter_class as bind_role_adapter_class,
    evaluate_role_cases,
    replay_role_lessons,
    role_summary,
)
from domains.local_cue_category_learning import (  # noqa: E402
    OPERATION as CUE_OPERATION,
    POLICY_TYPE as CUE_POLICY_TYPE,
    bind_adapter_class as bind_cue_adapter_class,
    cue_category_summary,
    evaluate_cue_cases,
    observe_outcome,
    replay_cue_category_lessons,
)
from substrate.boot_core import CORE_SEEDS  # noqa: E402
from substrate.boot_profiles import CONVERSATION_SEED_ANCHORS  # noqa: E402
from substrate.world_adapter import WorldAdapter  # noqa: E402

MANIFEST = ROOT / "evaluation/reports/ocelot_independent_learning_cue_category_cases_v1_20261219.json"
DIAG_MANIFEST = ROOT / "evaluation/reports/ocelot_independent_learning_cue_category_diagnostic_cases_v1_20261219.json"
DIAG_REPORT = ROOT / "evaluation/reports/ocelot_independent_learning_cue_category_diagnostic_v1_20261219.json"
ROLE_MANIFEST = ROOT / "evaluation/reports/ocelot_independent_learning_role_cases_v2_20261218.json"
ROLE_SEEDS = tuple(CORE_SEEDS) + tuple(CONVERSATION_SEED_ANCHORS) + (
    "consolidation_scheduler",
    "local_lesson_learning",
    "local_role_learning",
)
SEEDS = ROLE_SEEDS + ("local_cue_category_learning",)
HASH_FILES = (
    "domains/comprehend_text.py",
    "domains/construction_grammar.py",
    "domains/local_lesson_learning.py",
    "domains/local_relation_learning.py",
    "domains/local_role_scope_learning.py",
    "domains/local_cue_category_learning.py",
    "domains/conversation_action.py",
    "substrate/world_adapter.py",
    "seeds/local_lesson_learning.json",
    "seeds/local_relation_learning.json",
    "seeds/local_role_learning.json",
    "seeds/local_cue_category_learning.json",
    "tools/build_local_role_learning_seed.py",
    "tools/build_local_cue_category_seed.py",
    "evaluation/reports/ocelot_independent_learning_role_cases_v2_20261218.json",
    "evaluation/reports/ocelot_independent_learning_cue_category_cases_v1_20261219.json",
    "evaluation/reports/ocelot_independent_learning_cue_category_diagnostic_cases_v1_20261219.json",
    "runners/dsl/python/substrate_rs/_native.abi3.so",
    "scripts/ocelot_independent_learning_cue_category_experiment.py",
)


def _sha(path: Path) -> str:
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def _set_policies(agent: Any, *, role_observe: float = 0.0,
                  role_enabled: float = 0.0,
                  cue_observe: float = 0.0,
                  cue_enabled: float = 0.0,
                  local_observe: float = 0.0,
                  local_enabled: float = 0.0,
                  scheduler: float = 0.0) -> None:
    agent.inner.set_attr(agent.agent, "local_qwen_teacher_enabled", 0)
    for node in list(agent.s.nodes(ROLE_POLICY_TYPE)):
        if agent.s.has_node(node):
            agent.inner.set_attr(node, "observe", float(role_observe))
            agent.inner.set_attr(node, "enabled", float(role_enabled))
    for node in list(agent.s.nodes(CUE_POLICY_TYPE)):
        if agent.s.has_node(node):
            agent.inner.set_attr(node, "observe", float(cue_observe))
            agent.inner.set_attr(node, "enabled", float(cue_enabled))
    for node in list(agent.s.nodes("LessonOriginationPolicy")):
        if agent.s.has_node(node):
            agent.inner.set_attr(node, "observe", float(local_observe))
            agent.inner.set_attr(node, "enabled", float(local_enabled))
    for node in list(agent.s.nodes("ConsolidationSchedulerPolicy")):
        if agent.s.has_node(node):
            agent.inner.set_attr(node, "enabled", float(scheduler))


def _quiesce(agent: Any) -> None:
    _set_policies(agent, role_observe=0.0, role_enabled=0.0,
                  cue_observe=0.0, cue_enabled=0.0,
                  local_observe=0.0, local_enabled=0.0, scheduler=0.0)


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


def _summary(agent: Any) -> dict:
    return {
        "role": role_summary(agent),
        "cue_category": cue_category_summary(agent),
        "counts": {
            "cue_statements": cue_category_summary(agent)["counts"][
                "statements"],
            "cue_sources": cue_category_summary(agent)["counts"]["sources"],
            "cue_gaps": cue_category_summary(agent)["counts"]["gaps"],
            "cue_outcomes": cue_category_summary(agent)["counts"][
                "outcomes"],
            "cue_observed_roles": cue_category_summary(agent)["counts"][
                "observed_roles"],
            "cue_proposals": cue_category_summary(agent)["counts"][
                "proposals"],
            "cue_lessons": cue_category_summary(agent)["counts"]["lessons"],
            "cue_bindings": cue_category_summary(agent)["counts"][
                "bindings"],
            "cue_links": cue_category_summary(agent)["counts"]["links"],
            "cue_propositions": cue_category_summary(agent)["counts"][
                "propositions"],
            "role_bindings": role_summary(agent)["counts"]["bindings"],
            "teacher_requests": cue_category_summary(agent)["counts"][
                "teacher_requests"],
            "teacher_evidence": cue_category_summary(agent)["counts"][
                "teacher_evidence"],
            "host_actions": cue_category_summary(agent)["counts"][
                "host_actions"],
        },
    }


def _save_arm(agent: Any, path: Path) -> dict:
    agent.save(str(path))
    return {"path_name": path.name, "sha256": _sha(path),
            "bytes": path.stat().st_size}


def _run_turn(agent: Any, text: str, *, speaker: str,
              session: str) -> tuple[int, str | None]:
    agent.inner.set_attr(
        agent.agent, "active_persistent_conversation_id", str(session))
    mid, reply = bounded_turn(agent, text, speaker=speaker)
    return int(mid.value), reply


def _run_turns(agent: Any, turns: list[dict], *,
               speaker_default: str) -> list[dict]:
    rows = []
    for turn in turns:
        session = str(turn.get("session_id") or "default")
        mid, reply = _run_turn(
            agent, str(turn.get("text") or ""),
            speaker=str(turn.get("speaker") or speaker_default),
            session=session)
        rows.append({
            "role": turn.get("role"), "text": turn.get("text"),
            "speaker": turn.get("speaker"), "message_id": mid,
            "session_id": session, "released_reply": reply,
        })
    return rows


def _by_set(rows: list[dict]) -> dict:
    out: dict[str, dict] = {}
    for row in rows:
        bucket = out.setdefault(str(row.get("set") or "validation"), {
            "passed": 0, "total": 0, "answered": 0,
            "failed_case_ids": [], "failure_reasons": [],
        })
        bucket["total"] += 1
        bucket["passed"] += int(bool(row.get("passed")))
        bucket["answered"] += int(bool(row.get("answered")))
        if not row.get("passed"):
            bucket["failed_case_ids"].append(row.get("case_id"))
            bucket["failure_reasons"].append({
                "case_id": row.get("case_id"),
                "reasons": row.get("failure_reasons"),
            })
    return out


def _rows_compact(rows: list[dict]) -> list[dict]:
    return [{
        "case_id": row.get("case_id"),
        "set": row.get("set"),
        "family": row.get("family"),
        "expected_outcome": row.get("expected_outcome"),
        "expected_surface": row.get("expected_surface"),
        "answered": row.get("answered"),
        "answer_role": (row.get("query_row") or {}).get("answer_role"),
        "answer_surface": (row.get("query_row") or {}).get("answer_surface"),
        "released_reply": row.get("released_reply"),
        "plain_proposition_count": row.get("plain_proposition_count"),
        "qualified_proposition_count": row.get(
            "qualified_proposition_count"),
        "source_flags_preserved": row.get("source_flags_preserved"),
        "factual_promotion": row.get("factual_promotion"),
        "rules_before_reload": row.get("rules_before_reload"),
        "rules_after_reload": row.get("rules_after_reload"),
        "lesson_delta": row.get("lesson_delta"),
        "proposal_delta": row.get("proposal_delta"),
        "outcome_delta": row.get("outcome_delta"),
        "teacher_request_delta": row.get("teacher_request_delta"),
        "host_action_delta": row.get("host_action_delta"),
        "passed": row.get("passed"),
        "failure_reasons": row.get("failure_reasons"),
        "propositions": row.get("propositions"),
    } for row in rows]


def _run_outcome_episodes(agent: Any, episodes: list[dict], *,
                          include_outcomes: bool = True,
                          outcome_kind_override: str | None = None,
                          actor_override: str | None = None) -> list[dict]:
    rows = []
    for episode in episodes:
        session = str(episode.get("session_id") or "default")
        speaker = str(episode.get("speaker") or "OutcomeObserver")
        texts = list(episode.get("statements") or [])
        if episode.get("statement"):
            texts.insert(0, str(episode["statement"]))
        turn_rows = []
        for text in texts:
            mid, reply = _run_turn(agent, str(text), speaker=speaker,
                                   session=session)
            turn_rows.append({
                "text": text, "message_id": mid, "session_id": session,
                "released_reply": reply,
            })
        _settle(agent)
        outcome = episode.get("outcome")
        outcome_node_id = None
        if include_outcomes and outcome:
            kind = str(outcome_kind_override or outcome.get("outcome_kind"))
            actor = str(actor_override or outcome.get("actor_surface"))
            node = observe_outcome(
                agent,
                event_id=outcome.get("event_id"),
                outcome_kind=kind,
                actor_surface=actor,
                claim_content=str(outcome.get("claim_content") or ""),
                session_id=str(outcome.get("session_id") or session),
            )
            outcome_node_id = None if node is None else int(node.value)
            _settle(agent)
        rows.append({
            "episode_id": episode.get("episode_id"),
            "session_id": session,
            "turns": turn_rows,
            "outcome_node_id": outcome_node_id,
        })
    return rows


def _mutate_bindings_save(source: Path, target: Path, *,
                          withdraw_cue_cues: set[str] | None = None,
                          withdraw_role_cues: set[str] | None = None,
                          restore: bool = False) -> dict:
    agent = WorldAdapter.load(str(source))
    changed = 0
    try:
        for node in list(agent.s.nodes("LearnedInstructionConstruction")):
            if not agent.s.has_node(node):
                continue
            attrs = agent.s.node(node)["attrs"]
            op = str(attrs.get("operation") or "")
            cue = str(attrs.get("binding_cue_surface") or "").casefold()
            if restore:
                if op in {CUE_OPERATION, "bind_attribution_source_role_by_cue_scope_shape"} \
                        and attrs.get("status") == "withdrawn":
                    agent.inner.set_attr(node, "status", "adopted")
                    changed += 1
                continue
            if attrs.get("status") != "adopted":
                continue
            if op == CUE_OPERATION and withdraw_cue_cues and \
                    cue in {c.casefold() for c in withdraw_cue_cues}:
                agent.inner.set_attr(node, "status", "withdrawn")
                changed += 1
            elif op == "bind_attribution_source_role_by_cue_scope_shape" and \
                    withdraw_role_cues and \
                    cue in {c.casefold() for c in withdraw_role_cues}:
                agent.inner.set_attr(node, "status", "withdrawn")
                changed += 1
        agent.save(str(target))
    finally:
        agent.close()
    return {"path_name": target.name, "sha256": _sha(target),
            "changed": changed}


def run(output: Path, *, blocked_io: list[str] | None = None) -> dict:
    started = time.monotonic()
    manifest = json.loads(MANIFEST.read_text(encoding="utf-8"))
    diagnostic_manifest = json.loads(
        DIAG_MANIFEST.read_text(encoding="utf-8"))
    if DIAG_REPORT.exists():
        diagnostic_report = json.loads(DIAG_REPORT.read_text(encoding="utf-8"))
    else:
        diagnostic_report = {}
    role_manifest = json.loads(ROLE_MANIFEST.read_text(encoding="utf-8"))
    sealed_cases = list(manifest["sealed_cases"])
    zero_shot_sealed = [
        case for case in sealed_cases
        if str(case.get("set") or "").startswith("zero_shot")]
    outcome_sealed = [
        case for case in sealed_cases
        if str(case.get("set") or "").startswith("outcome_")]
    positive_sealed = [
        case for case in sealed_cases
        if str(case.get("expected_outcome") or "") == "answer"]
    zero_positives = [
        case for case in zero_shot_sealed
        if str(case.get("expected_outcome") or "") == "answer"]
    outcome_positives = [
        case for case in outcome_sealed
        if str(case.get("expected_outcome") or "") == "answer"]
    zero_validation = list(manifest["zero_shot_validation_cases"])
    _case_by_id = {case["case_id"]: case for case in sealed_cases}

    def _pick(ids: list[str]) -> list[dict]:
        return [_case_by_id[case_id] for case_id in ids]

    compact_controls = _pick([
        "zs_no_context_absent", "zs_conflicting_context",
        "oc_assert_absent_role", "oc_ambiguous",
    ])
    compact_positive_ids = [
        "zs_indicates_reporter", "zs_reveals_holder",
        "os_assert_reporter", "os_suspect_holder", "os_nested_holder",
    ]
    control_slice = _pick(compact_positive_ids) + compact_controls
    parent_slice = positive_sealed + compact_controls
    zero_shot_only_slice = (
        zero_shot_sealed + zero_validation
        + _pick(["os_assert_reporter", "os_suspect_holder",
                 "os_nested_holder"]))
    withdrawal_outcome_slice = outcome_positives + _pick([
        "oc_assert_absent_role", "oc_qualified_negative",
    ])
    role_withdrawal_slice = (
        zero_positives + compact_controls
        + _pick(["os_assert_reporter", "os_suspect_holder"]))
    withdraw_restore_slice = positive_sealed + compact_controls
    full_eval_slice = sealed_cases + zero_validation
    cue_validation = list(manifest["validation_cases"])
    role_regression_cases = (
        list(role_manifest["sealed_cases"])
        + list(role_manifest["control_cases"]))
    result: dict[str, Any] = {
        "schema": "ocelot_independent_learning_cue_category_acquisition.v1",
        "teacher_disconnected": True,
        "qwen_teacher_calls": 0,
        "model_calls": 0,
        "blocked_python_io": list(blocked_io or []),
        "sources": {name: _sha(ROOT / name) for name in HASH_FILES},
        "seeds": list(SEEDS),
        "manifest": {
            "path": str(MANIFEST.relative_to(ROOT)),
            "sha256": _sha(MANIFEST),
            "frozen_before_acquisition": bool(
                manifest.get("frozen_before_acquisition")),
            "frozen_before_runtime_edit": bool(
                manifest.get("frozen_before_runtime_edit")),
            "diagnostic_manifest": str(DIAG_MANIFEST.relative_to(ROOT)),
            "diagnostic_manifest_sha256": _sha(DIAG_MANIFEST),
            "diagnostic_report": str(DIAG_REPORT.relative_to(ROOT)),
            "diagnostic_report_sha256": (
                _sha(DIAG_REPORT) if DIAG_REPORT.exists() else None),
            "base_role_manifest": str(ROLE_MANIFEST.relative_to(ROOT)),
            "base_role_manifest_sha256": _sha(ROLE_MANIFEST),
            "lexical_families": manifest.get("lexical_families"),
            "outcome_episodes": manifest["outcome_episodes"],
            "shuffled_outcome_episodes": manifest[
                "shuffled_outcome_episodes"],
            "conflicting_outcome_episodes": manifest[
                "conflicting_outcome_episodes"],
            "validation_cases": cue_validation,
            "zero_shot_validation_cases": zero_validation,
            "sealed_cases": sealed_cases,
        },
        "diagnostic_reference": {
            "schema": diagnostic_report.get("schema"),
            "manifest_sha256": diagnostic_report.get("manifest", {}).get(
                "sha256"),
            "prior_learner_unchanged_by_rung": diagnostic_report.get(
                "diagnostic", {}).get("prior_learner_unchanged_by_rung"),
            "diagnostic": diagnostic_report.get("diagnostic"),
            "cases": [
                {"case_id": row.get("case_id"),
                 "answered": row.get("answered"),
                 "answer_surface": row.get("answer_surface"),
                 "matches_target_semantics": row.get(
                     "matches_target_semantics")}
                for row in diagnostic_report.get("cases", [])
            ],
        },
        "cost": {},
        "arms": {},
        "result": {},
    }
    state = {"loads": 0}

    def fresh(seeds: tuple[str, ...]) -> Any:
        state["loads"] += 1
        agent = WorldAdapter(seeds=seeds)
        bind_role_adapter_class(agent)
        bind_cue_adapter_class(agent)
        return agent

    def load(path: Path) -> Any:
        state["loads"] += 1
        agent = WorldAdapter.load(str(path))
        bind_role_adapter_class(agent)
        bind_cue_adapter_class(agent)
        return agent

    with tempfile.TemporaryDirectory(
            prefix="ocelot-cue-category-exp-") as tmp:
        temp = Path(tmp)
        # Base checkpoint (new rung loaded, all policies disabled).
        base_agent = fresh(SEEDS)
        try:
            _quiesce(base_agent)
            base_save = temp / "base.save"
            base_save_ref = _save_arm(base_agent, base_save)
            base_summary = _summary(base_agent)
        finally:
            base_agent.close()

        # Prior role training (unchanged role v2 learner) to establish the
        # known role-family cue bindings used by zero-shot relational context.
        role_agent = load(base_save)
        role_save = temp / "prepared_base.save"
        try:
            _set_policies(
                role_agent, role_observe=1.0, role_enabled=1.0,
                cue_observe=0.0, cue_enabled=0.0,
                local_observe=0.0, local_enabled=0.0, scheduler=1.0)
            role_training_rows = _run_turns(
                role_agent, list(role_manifest["main_training_turns"]),
                speaker_default="RoleTrainer")
            _settle(role_agent)
            _idle(role_agent)
            role_pre_replay = role_summary(role_agent)
            role_replay = replay_role_lessons(
                role_agent, list(role_manifest["validation_cases"]))
            state["loads"] += sum(
                item["total_cases"] for item in role_replay)
            _settle(role_agent)
            role_post_replay = role_summary(role_agent)
            _quiesce(role_agent)
            prepared_save_ref = _save_arm(role_agent, role_save)
            prepared_summary = _summary(role_agent)
        finally:
            role_agent.close()

        # Frozen parent: no role bindings, no outcome acquisition.
        rows = evaluate_cue_cases(base_save, parent_slice)
        state["loads"] += 2 * len(parent_slice)
        result["arms"]["frozen_parent"] = {
            "evaluated_case_ids": [case["case_id"] for case in parent_slice],
            "save": base_save_ref,
            "summary": base_summary,
            "by_set": _by_set(rows),
            "rows": _rows_compact(rows),
        }

        # Zero-shot only (no outcome evidence): prior role bindings exist,
        # novel cues are never taught labels or outcomes.
        rows = evaluate_cue_cases(role_save, zero_shot_only_slice)
        state["loads"] += 2 * len(zero_shot_only_slice)
        result["arms"]["zero_shot_only_no_outcome"] = {
            "evaluated_case_ids": [
                case["case_id"] for case in zero_shot_only_slice],
            "save": prepared_save_ref,
            "summary": prepared_summary,
            "role_training": role_training_rows,
            "role_replay": [
                {"relation_role": item["relation_role"],
                 "binding_cue_surface": item["binding_cue_surface"],
                 "outcome": item["outcome"],
                 "passed_cases": item["passed_cases"],
                 "total_cases": item["total_cases"]}
                for item in role_replay
            ],
            "role_counts_pre_replay": role_pre_replay["counts"],
            "role_counts_post_replay": role_post_replay["counts"],
            "role_bindings": [
                {"relation_role": row.get("relation_role"),
                 "binding_cue_surface": row.get("binding_cue_surface"),
                 "status": row.get("status")}
                for row in role_post_replay["bindings"]
            ],
            "by_set": _by_set(rows),
            "rows": _rows_compact(rows),
        }

        # Outcome-grounded acquisition arms.
        def outcome_arm(name: str, *, episodes_key: str,
                        include_outcomes: bool = True,
                        replay: bool = True,
                        cue_observe: float = 1.0,
                        evaluate: bool = True,
                        eval_cases: list[dict] | None = None,
                        override_kind: str | None = None,
                        override_actor: str | None = None) -> dict:
            agent = load(role_save)
            save_path = temp / f"{name}.save"
            try:
                _set_policies(
                    agent, role_observe=0.0, role_enabled=0.0,
                    cue_observe=cue_observe, cue_enabled=1.0,
                    local_observe=0.0, local_enabled=0.0, scheduler=0.0)
                episode_rows = _run_outcome_episodes(
                    agent, list(manifest[episodes_key]),
                    include_outcomes=include_outcomes,
                    outcome_kind_override=override_kind,
                    actor_override=override_actor)
                _settle(agent)
                pre = _summary(agent)
                cue_replay = []
                if replay:
                    cue_replay = replay_cue_category_lessons(
                        agent, cue_validation)
                    state["loads"] += sum(
                        item["total_cases"] for item in cue_replay)
                    _settle(agent)
                post = _summary(agent)
                _quiesce(agent)
                save_ref = _save_arm(agent, save_path)
            finally:
                agent.close()
            payload = {
                "save": save_ref,
                "episode_rows": episode_rows,
                "pre_replay_summary": pre,
                "cue_replay": [
                    {"relation_role": item["relation_role"],
                     "binding_cue_surface": item["binding_cue_surface"],
                     "outcome": item["outcome"],
                     "passed_cases": item["passed_cases"],
                     "total_cases": item["total_cases"],
                     "failure_reason": item.get("failure_reason"),
                     "cases": [{
                         "case_id": case.get("case_id"),
                         "passed": case.get("passed"),
                         "failure_reasons": case.get("failure_reasons"),
                     } for case in item.get("cases", [])]}
                    for item in cue_replay],
                "post_replay_summary": post,
                "binding_rows": post["cue_category"]["bindings"],
                "proposal_rows": post["cue_category"]["proposals"],
                "lesson_rows": post["cue_category"]["lessons"],
                "observed_role_rows": post["cue_category"]["observed_roles"],
            }
            if evaluate:
                selected_cases = (
                    eval_cases if eval_cases is not None
                    else full_eval_slice)
                arm_rows = evaluate_cue_cases(
                    save_path, selected_cases)
                state["loads"] += 2 * len(selected_cases)
                payload["evaluated_case_ids"] = [
                    case["case_id"] for case in selected_cases]
                payload["by_set"] = _by_set(arm_rows)
                payload["rows"] = _rows_compact(arm_rows)
            return payload, save_path

        observations_no_replay, _ = outcome_arm(
            "observations_without_replay", episodes_key="outcome_episodes",
            replay=False, eval_cases=control_slice)
        result["arms"]["observations_without_replay"] = observations_no_replay

        transcript_arm, _ = outcome_arm(
            "outcome_transcript_only", episodes_key="outcome_episodes",
            cue_observe=0.0, replay=False, eval_cases=control_slice)
        result["arms"]["outcome_transcript_only"] = transcript_arm

        missing_arm, _ = outcome_arm(
            "outcome_missing_evidence", episodes_key="outcome_episodes",
            include_outcomes=False, replay=False,
            eval_cases=control_slice)
        result["arms"]["outcome_missing_evidence"] = missing_arm

        shuffled_arm, shuffled_save = outcome_arm(
            "outcome_shuffled", episodes_key="shuffled_outcome_episodes",
            replay=True, eval_cases=control_slice)
        result["arms"]["outcome_shuffled"] = shuffled_arm

        conflicting_arm, _ = outcome_arm(
            "outcome_conflicting", episodes_key="conflicting_outcome_episodes",
            replay=False, eval_cases=control_slice)
        result["arms"]["outcome_conflicting"] = conflicting_arm

        # Learned combined arm (role bindings + independently adopted outcome
        # cue-category bindings).
        learned_arm, learned_save = outcome_arm(
            "learned", episodes_key="outcome_episodes", replay=True,
            eval_cases=full_eval_slice)
        result["arms"]["learned"] = learned_arm

        # Learned arm additional evaluations: withdrawal/restoration, repeat
        # suppression, prior role regression.
        # Selective withdrawal of outcome-acquired cue bindings.
        wd_assert = evaluate_cue_cases(
            learned_save, withdrawal_outcome_slice,
            withdraw_cue_bindings={"assert"})
        state["loads"] += 2 * len(withdrawal_outcome_slice)
        wd_suspect = evaluate_cue_cases(
            learned_save, withdrawal_outcome_slice,
            withdraw_cue_bindings={"suspect"})
        state["loads"] += 2 * len(withdrawal_outcome_slice)
        wd_both = evaluate_cue_cases(
            learned_save, withdrawal_outcome_slice,
            withdraw_cue_bindings={"assert", "suspect"})
        state["loads"] += 2 * len(withdrawal_outcome_slice)
        learned_arm["withdrawal_outcome_bindings"] = {
            "assert_withdrawn": {
                "by_set": _by_set(wd_assert),
                "passed_case_ids": [
                    row["case_id"] for row in wd_assert if row["passed"]],
                "failed_case_ids": [
                    row["case_id"] for row in wd_assert
                    if not row["passed"]],
                "answered_count": sum(
                    1 for row in wd_assert if row["answered"]),
            },
            "suspect_withdrawn": {
                "by_set": _by_set(wd_suspect),
                "passed_case_ids": [
                    row["case_id"] for row in wd_suspect if row["passed"]],
                "failed_case_ids": [
                    row["case_id"] for row in wd_suspect
                    if not row["passed"]],
                "answered_count": sum(
                    1 for row in wd_suspect if row["answered"]),
            },
            "both_withdrawn": {
                "by_set": _by_set(wd_both),
                "answered_positive_count": sum(
                    1 for row in wd_both
                    if row.get("expected_outcome") == "answer"
                    and row["answered"]),
            },
        }

        # Selective causal withdrawal of prior role bindings for zero-shot.
        zero_controls = [
            case for case in zero_shot_sealed
            if str(case.get("expected_outcome")) != "answer"]
        role_withdrawals = {}
        for label, cues in (
                ("says_withdrawn", {"says"}),
                ("believes_withdrawn", {"believes"}),
                ("all_role_cues_withdrawn",
                 {"says", "writes", "believes", "thinks"})):
            rows_w = evaluate_cue_cases(
                learned_save, role_withdrawal_slice,
                withdraw_role_cues=cues)
            state["loads"] += 2 * len(role_withdrawal_slice)
            role_withdrawals[label] = {
                "zero_shot_positive_passed": {
                    "passed": sum(1 for row in rows_w
                                  if row["set"].startswith("zero_shot")
                                  and row["expected_outcome"] == "answer"
                                  and row["passed"]),
                    "total": len(zero_positives),
                    "passed_case_ids": [
                        row["case_id"] for row in rows_w
                        if row["set"].startswith("zero_shot")
                        and row["expected_outcome"] == "answer"
                        and row["passed"]],
                },
                "zero_shot_control_subset_passed": {
                    "passed": sum(1 for row in rows_w
                                  if row["set"] == "zero_shot_control"
                                  and row["passed"]),
                    "total": sum(1 for row in rows_w
                                 if row["set"] == "zero_shot_control"),
                },
                "outcome_control_subset_passed": {
                    "passed": sum(1 for row in rows_w
                                  if row["set"] == "outcome_control"
                                  and row["passed"]),
                    "total": sum(1 for row in rows_w
                                 if row["set"] == "outcome_control"),
                },
                "outcome_positive_passed": {
                    "passed": sum(1 for row in rows_w
                                  if row["set"] == "outcome_grounded"
                                  and row["expected_outcome"] == "answer"
                                  and row["passed"]),
                    "total": sum(
                        1 for row in rows_w
                        if row["set"] == "outcome_grounded"
                        and row["expected_outcome"] == "answer"),
                },
            }
        learned_arm["causal_withdrawal_zero_shot"] = role_withdrawals

        # Explicit withdrawal checkpoint then restoration checkpoint.
        withdrawn_save = temp / "withdrawn.save"
        restored_save = temp / "restored.save"
        wd_ref = _mutate_bindings_save(
            learned_save, withdrawn_save,
            withdraw_cue_cues={"assert", "suspect"},
            withdraw_role_cues={"says", "writes", "believes", "thinks"})
        withdrawn_rows = evaluate_cue_cases(
            withdrawn_save, withdraw_restore_slice)
        state["loads"] += 2 * len(withdraw_restore_slice)
        rest_ref = _mutate_bindings_save(
            withdrawn_save, restored_save, restore=True)
        restored_rows = evaluate_cue_cases(
            restored_save, withdraw_restore_slice)
        state["loads"] += 2 * len(withdraw_restore_slice)
        learned_arm["withdrawal_and_restoration_checkpoints"] = {
            "withdrawn_save": wd_ref,
            "withdrawn_by_set": _by_set(withdrawn_rows),
            "restored_save": rest_ref,
            "restored_by_set": _by_set(restored_rows),
            "restored_passed": sum(
                1 for row in restored_rows if row["passed"]),
            "restored_total": len(restored_rows),
            "restored_failed_case_ids": [
                row["case_id"] for row in restored_rows
                if not row["passed"]],
        }

        # Repeat identical outcome evidence after full reload.
        repeat = load(learned_save)
        try:
            _set_policies(
                repeat, role_observe=0.0, role_enabled=0.0,
                cue_observe=1.0, cue_enabled=1.0)
            repeat_before = _summary(repeat)
            repeat_turns = _run_outcome_episodes(
                repeat, list(manifest["outcome_episodes"]))
            _settle(repeat)
            repeat_after = _summary(repeat)
        finally:
            repeat.close()
        learned_arm["repeat_suppression"] = {
            "before_counts": repeat_before["counts"],
            "after_counts": repeat_after["counts"],
            "new_counts": {
                key: repeat_after["counts"][key]
                - repeat_before["counts"][key]
                for key in repeat_before["counts"]},
            "turns": repeat_turns,
        }

        # Prior role-binding regression on the learned checkpoint.
        role_reg_rows = evaluate_role_cases(
            learned_save, role_regression_cases)
        state["loads"] += 2 * len(role_regression_cases)
        learned_arm["prior_role_regression"] = {
            "passed": sum(1 for row in role_reg_rows if row["passed"]),
            "total": len(role_reg_rows),
            "failed_case_ids": [
                row["case_id"] for row in role_reg_rows
                if not row["passed"]],
            "by_case": [{
                "case_id": row["case_id"],
                "passed": row["passed"],
                "failure_reasons": row.get("failure_reasons"),
                "released_reply": row.get("released_reply"),
            } for row in role_reg_rows],
        }

        # Synthesis and honest invariant checks.
        def _passed(rows: list[dict], *, pred=None) -> tuple[int, int]:
            selected = [row for row in rows if pred is None or pred(row)]
            return (sum(1 for row in selected if row["passed"]),
                    len(selected))

        learned_rows = learned_arm.get("rows", [])
        learned_zero_pos = _passed(
            learned_rows, pred=lambda r: r.get("set") == "zero_shot"
            and r.get("expected_outcome") == "answer")
        learned_zero_ctl = _passed(
            learned_rows, pred=lambda r: r.get("set") == "zero_shot_control")
        learned_out_pos = _passed(
            learned_rows, pred=lambda r: r.get("set") == "outcome_grounded"
            and r.get("expected_outcome") == "answer")
        learned_out_ctl = _passed(
            learned_rows, pred=lambda r: r.get("set") == "outcome_control")
        learned_sealed_rows = [
            row for row in learned_rows if row.get("set")]
        learned_validation_rows = [
            row for row in learned_rows if not row.get("set")]
        learned_all = _passed(learned_sealed_rows)
        learned_validation = _passed(learned_validation_rows)
        zero_arm_rows = result["arms"]["zero_shot_only_no_outcome"]["rows"]
        zero_arm_zero_pos = _passed(
            zero_arm_rows, pred=lambda r: r.get("set") == "zero_shot"
            and r.get("expected_outcome") == "answer")
        zero_arm_out_pos = _passed(
            zero_arm_rows, pred=lambda r: r.get("set") == "outcome_grounded"
            and r.get("expected_outcome") == "answer")
        parent_rows = result["arms"]["frozen_parent"]["rows"]
        parent_all_pos = _passed(
            parent_rows, pred=lambda r: r.get("expected_outcome") == "answer")
        parent_zero_pos = _passed(
            parent_rows, pred=lambda r: r.get("set") == "zero_shot"
            and r.get("expected_outcome") == "answer")
        parent_out_pos = _passed(
            parent_rows, pred=lambda r: r.get("set") == "outcome_grounded"
            and r.get("expected_outcome") == "answer")
        reapply = learned_arm["repeat_suppression"]["new_counts"]
        synth: dict[str, Any] = {
            "failed_cases": [
                {"case_id": row.get("case_id"),
                 "set": row.get("set"),
                 "reasons": row.get("failure_reasons"),
                 "reply": row.get("released_reply")}
                for row in learned_rows if not row.get("passed")],
            "zero_shot_sealed_positive": list(learned_zero_pos),
            "zero_shot_sealed_controls": list(learned_zero_ctl),
            "outcome_grounded_sealed_positive": list(learned_out_pos),
            "outcome_grounded_sealed_controls": list(learned_out_ctl),
            "learned_all_sealed": list(learned_all),
            "learned_zero_validation": list(learned_validation),
            "zero_shot_only_zero_shot_positive": list(zero_arm_zero_pos),
            "zero_shot_only_outcome_positive": list(zero_arm_out_pos),
            "frozen_parent_all_positive": list(parent_all_pos),
            "frozen_parent_zero_shot_positive": list(parent_zero_pos),
            "frozen_parent_outcome_positive": list(parent_out_pos),
            "zero_shot_only_validation": list(_passed(
                zero_arm_rows, pred=lambda r: not r.get("set"))),
            "zero_shot_gain_over_parent": (
                list(learned_zero_pos), list(parent_zero_pos)),
            "outcome_gain_over_zero_shot_only": (
                list(learned_out_pos), list(zero_arm_out_pos)),
            "outcome_bindings": [
                {"binding_cue_surface": row.get("binding_cue_surface"),
                 "relation_role": row.get("relation_role"),
                 "status": row.get("status"),
                 "lesson_key": row.get("lesson_key")}
                for row in learned_arm.get("binding_rows", [])],
            "observed_roles": [
                {"cue_surface_lower": row.get("cue_surface_lower"),
                 "relation_role": row.get("relation_role"),
                 "source_surface_lower": row.get("source_surface_lower"),
                 "claim_content_lower": row.get("claim_content_lower"),
                 "outcome_kind": row.get("outcome_kind")}
                for row in learned_arm.get("observed_role_rows", [])],
            "proposals": [
                {"binding_cue_surface": row.get("binding_cue_surface"),
                 "relation_role": row.get("relation_role"),
                 "status": row.get("status"),
                 "lesson_key": row.get("lesson_key")}
                for row in learned_arm.get("proposal_rows", [])],
            "lessons": [
                {"binding_cue_surface": row.get("binding_cue_surface"),
                 "relation_role": row.get("relation_role"),
                 "status": row.get("status"),
                 "verdict": row.get("verdict")}
                for row in learned_arm.get("lesson_rows", [])],
            "role_regression": {
                "passed": learned_arm["prior_role_regression"]["passed"],
                "total": learned_arm["prior_role_regression"]["total"],
                "failed_case_ids": learned_arm[
                    "prior_role_regression"]["failed_case_ids"],
            },
            "repeat_new_counts": {
                key: reapply.get(key) for key in (
                    "cue_outcomes", "cue_observed_roles", "cue_proposals",
                    "cue_lessons", "cue_bindings", "cue_gaps",
                    "cue_statements", "cue_sources", "role_bindings",
                    "teacher_requests", "host_actions")},
            "control_arms_summary": {
                name: {
                    "counts": result["arms"][name].get(
                        "post_replay_summary", result["arms"][name].get(
                            "summary", {})).get("counts"),
                    "by_set": result["arms"][name].get("by_set"),
                }
                for name in (
                    "frozen_parent", "zero_shot_only_no_outcome",
                    "observations_without_replay",
                    "outcome_transcript_only", "outcome_missing_evidence",
                    "outcome_shuffled", "outcome_conflicting")
            },
        }
        failures: list[str] = []
        if learned_all[0] != learned_all[1]:
            failures.append(
                f"learned sealed cases failed: "
                f"{[row['case_id'] for row in learned_sealed_rows if not row['passed']]}")
        if learned_validation[0] != learned_validation[1]:
            failures.append(
                f"zero-shot validation cases failed: "
                f"{[row['case_id'] for row in learned_validation_rows if not row['passed']]}")
        if learned_zero_pos[0] != learned_zero_pos[1] or \
                learned_zero_pos[1] == 0:
            failures.append("zero-shot sealed positives did not all pass")
        if learned_out_pos[0] != learned_out_pos[1] or \
                learned_out_pos[1] == 0:
            failures.append("outcome sealed positives did not all pass")
        if learned_zero_ctl[0] != learned_zero_ctl[1]:
            failures.append("zero-shot controls did not all pass")
        if learned_out_ctl[0] != learned_out_ctl[1]:
            failures.append("outcome controls did not all pass")
        if parent_all_pos[0] != 0:
            failures.append(
                f"frozen parent answered {parent_all_pos[0]} positive cases")
        if zero_arm_zero_pos[0] != zero_arm_zero_pos[1]:
            failures.append("zero-shot-only arm failed sealed zero-shot")
        if zero_arm_out_pos[0] != 0:
            failures.append(
                "no-outcome arm answered outcome-grounded cases")
        if learned_arm["cue_replay"] and any(
                item["outcome"] != "passed"
                for item in learned_arm["cue_replay"]):
            failures.append("learned outcome replay witness did not pass")
        if len(learned_arm.get("binding_rows", [])) != 2:
            failures.append("expected 2 adopted outcome cue bindings")
        binding_pairs = {
            (row.get("binding_cue_surface"), row.get("relation_role"))
            for row in learned_arm.get("binding_rows", [])
            if row.get("status") == "adopted"}
        if binding_pairs != {("assert", "reporter"),
                             ("suspect", "belief_holder")}:
            failures.append(f"unexpected adopted cue bindings: {binding_pairs}")
        if result["arms"]["observations_without_replay"]["post_replay_summary"][
                "counts"]["cue_bindings"] != 0:
            failures.append("observations without replay adopted a binding")
        if result["arms"]["outcome_transcript_only"][
                "post_replay_summary"]["counts"]["cue_outcomes"] != 0:
            failures.append("transcript-only arm projected outcomes")
        if result["arms"]["outcome_missing_evidence"][
                "post_replay_summary"]["counts"]["cue_proposals"] != 0:
            failures.append("missing-outcome arm minted a proposal")
        if result["arms"]["outcome_shuffled"]["post_replay_summary"][
                "counts"]["cue_bindings"] != 0:
            failures.append("shuffled outcome arm adopted a binding")
        if not all(item["outcome"] == "failed"
                   for item in result["arms"]["outcome_shuffled"][
                       "cue_replay"]):
            failures.append("shuffled outcome replay did not reject")
        if result["arms"]["outcome_conflicting"][
                "post_replay_summary"]["counts"]["cue_proposals"] != 0:
            failures.append("conflicting-outcome arm minted a proposal")
        if any(reapply.get(key) != 0 for key in (
                "cue_outcomes", "cue_observed_roles", "cue_proposals",
                "cue_lessons", "cue_bindings", "cue_gaps")):
            failures.append("repeat identical outcome evidence minted records")
        wd = learned_arm["withdrawal_outcome_bindings"]
        if wd["both_withdrawn"]["answered_positive_count"] != 0:
            failures.append("both cue bindings withdrawn still answered")
        if wd["assert_withdrawn"]["answered_count"] == 0:
            failures.append("withdrawing assert removed all outcome answers")
        if wd["suspect_withdrawn"]["answered_count"] == 0:
            failures.append("withdrawing suspect removed all outcome answers")
        cw = learned_arm["causal_withdrawal_zero_shot"]
        if cw["says_withdrawn"]["zero_shot_positive_passed"]["passed"] >= \
                learned_zero_pos[1]:
            failures.append(
                "withdrawing says did not reduce zero-shot reporter answers")
        if cw["believes_withdrawn"]["zero_shot_positive_passed"]["passed"] >= \
                learned_zero_pos[1]:
            failures.append(
                "withdrawing believes did not reduce zero-shot holder answers")
        if cw["all_role_cues_withdrawn"]["zero_shot_positive_passed"][
                "passed"] != 0:
            failures.append(
                "all role cue bindings withdrawn still answered zero-shot")
        if cw["all_role_cues_withdrawn"]["outcome_positive_passed"][
                "passed"] != cw["all_role_cues_withdrawn"][
                    "outcome_positive_passed"]["total"]:
            failures.append(
                "role-search withdrawal disturbed outcome-grounded answers")
        wr = learned_arm["withdrawal_and_restoration_checkpoints"]
        if wr["withdrawn_by_set"].get("zero_shot", {}).get("answered", 0) or \
                wr["withdrawn_by_set"].get("outcome_grounded", {}).get(
                    "answered", 0):
            failures.append("withdrawn checkpoint still answered positives")
        if wr["restored_passed"] != wr["restored_total"]:
            failures.append(
                f"restoration did not recover all sealed cases: "
                f"{wr['restored_failed_case_ids']}")
        if learned_arm["prior_role_regression"]["passed"] != \
                learned_arm["prior_role_regression"]["total"]:
            failures.append("prior role bindings regressed after acquisition")
        if any(row.get("rules_before_reload") != row.get(
                "rules_after_reload") for row in learned_rows):
            failures.append("rule program changed across full reload")
        if any(row.get("factual_promotion") for row in learned_rows):
            failures.append("a learned case promoted attributed evidence")
        if any((row.get("teacher_request_delta") or 0) != 0
               or (row.get("host_action_delta") or 0) != 0
               for row in learned_rows):
            failures.append("learned cases produced teacher/host effects")
        synth["failures_and_limits"] = failures
        synth["engineered_support"] = {
            "description": (
                "Engineered before the frozen trial: mechanical projection of "
                "parsed attribution sources with cue surface, claim content, "
                "structural polarity/modality/qualifier and scope_depth; "
                "mechanical projection of independent observable outcome "
                "events (public_delivery / belief_probe_reply actor+claim); "
                "native seed rules for gaps, outcome-to-source matching, "
                "AntiUnify/AntiUnifyWitness proposals from two independent "
                "outcomes, independent replay witnesses and adoption, "
                "structural-context cue-category links, materialization of "
                "attributed_not_verified / attributed_qualified_unverified "
                "Proposition evidence, session-scoped answers and qualified/"
                "ambiguous clarifications; Gamma productions for every edge; "
                "mechanical release bridge and replay/evaluation runner. "
                "Acquired in the trial: two outcome-grounded cue-category "
                "bindings (assert -> reporter, suspect -> belief_holder) "
                "derived only from independent observable outcomes via the "
                "shape ladder, independently replayed and adopted; and "
                "zero-shot contextual attribution of unseen cues from known "
                "role bindings without labels or outcomes."),
            "external_label_or_teacher_usage": (
                "No corrective labels, TeacherRequest or TeacherEvidence are "
                "used for the outcome cue bindings. Known role-family cues "
                "come from the prior frozen role training (explicit copula "
                "corrections says/writes/believes/thinks), unchanged. Outcome "
                "events are independent observable acts (public delivery "
                "receipt and belief-probe reply) carrying actor+claim only; "
                "the seed's CueRoleCategory defines which observable act "
                "constitutes each role. No hand-coded lexical role list is "
                "present in the new seed or projection."),
            "zero_shot_vs_outcome_grounded": (
                "Zero-shot transfer needs an identifying relational context "
                "(same session/source/claim/qualifiers) containing a known "
                "role cue; it acquires no stored cue binding and abstains "
                "without context or with conflicting context. Outcome-grounded "
                "acquisition stores a cue-category binding only from two "
                "independent observable outcome episodes, subject to "
                "independent replay; it is not needed for zero-shot and does "
                "not fire for the sealed zero-shot lexical family."),
        }
        synth["missing_pieces_for_unattended_worker"] = [
            {
                "piece": "durable evidence intake",
                "detail": (
                    "Outcome events and parsed turns are projected in-process "
                    "into graph nodes; there is no durable append-only intake "
                    "log with idempotent event cursors, crash-safe fsync, or "
                    "evidence source hashes/signatures. Dedup currently relies "
                    "on event_id and semantic keys held in the graph; a crash "
                    "between external observation and graph save can lose or "
                    "duplicate evidence."),
            },
            {
                "piece": "graph-owned replay",
                "detail": (
                    "Independent replay/mid-case reload/evidence collection "
                    "are orchestrated by the host-side evaluation/replay "
                    "helper in Python spawning disposable loads. The native "
                    "substrate has no self-invoked replay term/scheduler that "
                    "forks a checkpoint, runs frozen validation cases and "
                    "writes witnesses without a host harness."),
            },
            {
                "piece": "restart safety",
                "detail": (
                    "Full save/reload preserves adopted bindings and rule "
                    "programs, but there is no transactional wait-ahead/"
                    "checkpoint protocol, worker lease/lock, or bounded "
                    "growth/compaction policy for an unattended daemon; a "
                    "restart mid-episode can re-observe the outcome or leave "
                    "an un-replayed staged lesson pending."),
            },
            {
                "piece": "rollback",
                "detail": (
                    "Withdrawal/restoration is exercised on fresh reloads where "
                    "materialized Propositions/answers are derived after the "
                    "binding is present. In a live worker, existing derived "
                    "Propositions, contextual links and released replies are "
                    "not transitively retracted when a binding is withdrawn; "
                    "there is no dependency-tracked inverse delta or snapshot "
                    "rollback verified against prior answers."),
            },
            {
                "piece": "autonomous gap pursuit",
                "detail": (
                    "The graph mints LocalCueGap nodes for unbound cue "
                    "sources, but no unattended policy selects a gap, asks for "
                    "the smallest discriminating observation, or schedules "
                    "outcome probing; a developer/test harness still supplies "
                    "the observation episodes and validation manifests."),
            },
        ]
        result["result"] = synth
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
        + "\n", encoding="utf-8")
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
    synth = result["result"]
    print(json.dumps({
        "output": str(args.output),
        "zero_shot_positive": synth["zero_shot_sealed_positive"],
        "zero_shot_controls": synth["zero_shot_sealed_controls"],
        "outcome_positive": synth["outcome_grounded_sealed_positive"],
        "outcome_controls": synth["outcome_grounded_sealed_controls"],
        "learned_all_sealed": synth["learned_all_sealed"],
        "zero_shot_only_zero_shot_positive": synth[
            "zero_shot_only_zero_shot_positive"],
        "zero_shot_only_outcome_positive": synth[
            "zero_shot_only_outcome_positive"],
        "frozen_parent_positive": synth["frozen_parent_all_positive"],
        "outcome_bindings": synth["outcome_bindings"],
        "role_regression": synth["role_regression"],
        "repeat_new_counts": synth["repeat_new_counts"],
        "failures_and_limits": synth["failures_and_limits"],
        "cost": result["cost"],
        "blocked_python_io": result["blocked_python_io"],
    }, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
