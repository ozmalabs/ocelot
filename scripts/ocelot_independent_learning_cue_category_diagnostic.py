#!/usr/bin/env python3
"""Frozen contrastive diagnostic of the unchanged prior role/scope learner.

Runs the prior role learner (role v2 seed/module, unchanged) on a frozen
manifest of unseen-cue, paired-reversal and observable-outcome cases.  Records
its actual behavior and first missing joins before the new rung is evaluated.
Host-side only; disposable copies; teacher transport denied.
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

from domains.local_role_scope_learning import (  # noqa: E402
    POLICY_TYPE as ROLE_POLICY_TYPE,
    bind_adapter_class,
    evaluate_role_cases,
    replay_role_lessons,
    role_summary,
)
from substrate.boot_core import CORE_SEEDS  # noqa: E402
from substrate.boot_profiles import CONVERSATION_SEED_ANCHORS  # noqa: E402
from substrate.world_adapter import WorldAdapter  # noqa: E402

CASES = ROOT / "evaluation/reports/ocelot_independent_learning_cue_category_diagnostic_cases_v1_20261219.json"
ROLE_MANIFEST = ROOT / "evaluation/reports/ocelot_independent_learning_role_cases_v2_20261218.json"
SEEDS = tuple(CORE_SEEDS) + tuple(CONVERSATION_SEED_ANCHORS) + (
    "consolidation_scheduler",
    "local_lesson_learning",
    "local_role_learning",
)
HASH_FILES = (
    "domains/local_role_scope_learning.py",
    "domains/local_lesson_learning.py",
    "domains/local_relation_learning.py",
    "domains/comprehend_text.py",
    "domains/construction_grammar.py",
    "substrate/world_adapter.py",
    "seeds/local_role_learning.json",
    "tools/build_local_role_learning_seed.py",
    "evaluation/reports/ocelot_independent_learning_role_cases_v2_20261218.json",
    "evaluation/reports/ocelot_independent_learning_cue_category_diagnostic_cases_v1_20261219.json",
    "scripts/ocelot_independent_learning_cue_category_diagnostic.py",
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


def _run_turns(agent: Any, turns: list[dict], *,
               speaker_default: str) -> list[dict]:
    from domains.local_lesson_learning import bounded_turn
    rows = []
    for turn in turns:
        mid, reply = bounded_turn(
            agent, str(turn["text"]),
            speaker=str(turn.get("speaker") or speaker_default))
        rows.append({
            "role": turn.get("role"), "text": turn.get("text"),
            "message_id": int(mid.value), "released_reply": reply,
        })
    return rows


def run(output: Path, *, blocked_io: list[str] | None = None) -> dict:
    started = time.monotonic()
    manifest = json.loads(CASES.read_text(encoding="utf-8"))
    role_manifest = json.loads(ROLE_MANIFEST.read_text(encoding="utf-8"))
    cases = list(manifest["cases"])
    result: dict[str, Any] = {
        "schema": "ocelot_independent_learning_cue_category_diagnostic.v1",
        "teacher_disconnected": True,
        "qwen_teacher_calls": 0,
        "model_calls": 0,
        "blocked_python_io": list(blocked_io or []),
        "sources": {name: _sha(ROOT / name) for name in HASH_FILES},
        "manifest": {
            "path": str(CASES.relative_to(ROOT)),
            "sha256": _sha(CASES),
            "frozen_before_diagnostic_run": bool(
                manifest.get("frozen_before_diagnostic_run")),
            "role_manifest_sha256": _sha(ROLE_MANIFEST),
        },
        "prior_learner": {},
        "cases": [],
        "diagnostic": {},
        "cost": {},
    }
    loads = 0
    with tempfile.TemporaryDirectory(prefix="ocelot-cue-diag-") as tmp:
        temp = Path(tmp)
        base = WorldAdapter(seeds=SEEDS)
        bind_adapter_class(base)
        loads += 1
        try:
            _set_role_policies(base, observe=0.0, enabled=0.0)
            base_save = temp / "base.save"
            base.save(str(base_save))
        finally:
            base.close()

        agent = WorldAdapter.load(str(base_save))
        loads += 1
        try:
            _set_role_policies(agent, observe=1.0, enabled=1.0,
                               scheduler=1.0)
            training_rows = _run_turns(
                agent, list(role_manifest["main_training_turns"]),
                speaker_default="RoleTrainer")
            _settle(agent)
            _idle(agent)
            pre_replay = role_summary(agent)
            replay = replay_role_lessons(
                agent, list(role_manifest["validation_cases"]))
            loads += sum(item["total_cases"] for item in replay)
            _settle(agent)
            post_replay = role_summary(agent)
            learned_save = temp / "role-learned.save"
            agent.save(str(learned_save))
        finally:
            agent.close()
        result["prior_learner"] = {
            "training_turns": training_rows,
            "pre_replay_counts": pre_replay["counts"],
            "replay": [
                {"relation_role": item["relation_role"],
                 "hypothesis_kind": item.get("hypothesis_kind"),
                 "binding_cue_surface": item["binding_cue_surface"],
                 "outcome": item["outcome"],
                 "passed_cases": item["passed_cases"],
                 "total_cases": item["total_cases"]}
                for item in replay
            ],
            "post_replay_counts": post_replay["counts"],
            "bindings": post_replay["bindings"],
            "has_outcome_projection": hasattr(
                __import__("domains.local_role_scope_learning",
                           fromlist=["observe_outcome"]),
                "observe_outcome"),
            "has_contextual_induction_rule": any(
                "cue_category" in str(rule.get("name") or "")
                for rule in json.loads((ROOT / "seeds/local_role_learning.json")
                                       .read_text(encoding="utf-8"))["rules"]),
        }
        # Evaluate prior learner on frozen diagnostic cases.
        rows = evaluate_role_cases(learned_save, cases)
        loads += 2 * len(cases)
        case_by_id = {case["case_id"]: case for case in cases}
        for row in rows:
            case = case_by_id[row["case_id"]]
            query = row.get("query") or {}
            answered = float(query.get("answered") or 0.0) >= 1.0
            stmt_ids = [int(v) for v in (row.get("statement_message_ids")
                                         or [])]
            target_stmt_id = stmt_ids[-1] if stmt_ids else None
            reply_prop_ids = {int(v) for v in (
                row.get("reply_proposition_ids") or [])}
            target_props = [
                prop for prop in (row.get("propositions") or [])
                if target_stmt_id is not None
                and int(prop.get("source_message_id") or -1)
                == target_stmt_id]
            answer_used_target_statement = any(
                int(prop.get("id") or -1) in reply_prop_ids
                for prop in target_props)
            in_cache = {
                "case_id": row["case_id"],
                "family": case.get("family"),
                "statement": case.get("statement"),
                "additional_statements": case.get("additional_statements") or [],
                "query": case.get("query"),
                "prior_expected": "answer" if case.get("prior_expected") == "answer" else "absent",
                "target_semantics_surface": case.get(
                    "target_semantics_surface"),
                "answered": bool(answered),
                "answer_surface": query.get("answer_surface"),
                "released_reply": row.get("released_reply"),
                "statement_message_ids": stmt_ids,
                "reply_proposition_ids": sorted(reply_prop_ids),
                "answer_used_target_statement": bool(
                    answered and answer_used_target_statement),
                "target_statement_proposition_count": len(target_props),
                "propositions": row.get("propositions") or [],
                "failure_reasons": row.get("failure_reasons") or [],
                "matches_prior_expected": bool(
                    (case.get("prior_expected") == "answer") == answered
                    and (not answered or str(
                        query.get("answer_surface") or "").casefold()
                    == str(case.get("expected_surface") or "").casefold())),
                "matches_target_semantics": bool(
                    (case.get("target_semantics_surface") is None
                     and not answered)
                    or (case.get("target_semantics_surface") is not None
                        and answered
                        and str(query.get("answer_surface") or "").casefold()
                        == str(case.get("target_semantics_surface")
                               ).casefold())),
            }
            result["cases"].append(in_cache)
        outcome_case = next(
            case for case in cases
            if case["case_id"] == "diag_outcome_evidence_statement")
        cue_replay = [item for item in replay
                      if item.get("hypothesis_kind") == "cue_scope_shape"]
        position_replay = [item for item in replay
                           if item.get("hypothesis_kind")
                           == "position_scope_hypothesis"]
        result["diagnostic"] = {
            "prior_replay_cue_passed": all(
                item["outcome"] == "passed" for item in cue_replay),
            "prior_replay_position_rejected": all(
                item["outcome"] == "failed" for item in position_replay),
            "prior_replay_passed": bool(
                cue_replay
                and all(item["outcome"] == "passed" for item in cue_replay)
                and all(item["outcome"] == "failed"
                        for item in position_replay)),
            "prior_binding_count": len(post_replay["bindings"]),
            "known_cue_controls_answered": sum(
                1 for row in result["cases"]
                if row["family"] == "prior_known_control"
                and row["answered"]),
            "unseen_cue_context_answered": sum(
                1 for row in result["cases"]
                 if row["family"] == "unseen_cue_identifying_context"
                 and row["answered"]),
            "unseen_cue_context_answered_via_target_statement": sum(
                1 for row in result["cases"]
                 if row["family"] == "unseen_cue_identifying_context"
                 and row["answered"]
                 and row["answer_used_target_statement"]),
            "unseen_cue_context_answered_via_known_context_only": sum(
                1 for row in result["cases"]
                 if row["family"] == "unseen_cue_identifying_context"
                 and row["answered"]
                 and not row["answer_used_target_statement"]),
            "paired_reversal_answered": sum(
                1 for row in result["cases"]
                 if row["family"] == "paired_role_reversal"
                 and row["answered"]),
            "outcome_statement_answered": sum(
                1 for row in result["cases"]
                if row["family"] == "outcome_grounded_acquisition"
                and row["answered"]),
            "outcome_projection_available": result["prior_learner"][
                "has_outcome_projection"],
            "first_missing_join": (
                "seeds/local_role_learning.json has no observed-outcome "
                "projection (no observe_outcome) and no rule deriving a "
                "cue/category binding from independent outcomes or from an "
                "unseen cue's observed relational context; "
                "lr_role_propose_cue_scope_binding requires two explicit "
                "copula-like local corrections sharing cue_surface and role."
            ),
            "prior_learner_unchanged_by_rung": True,
        }
        result["cost"] = {
            "wall_seconds": round(time.monotonic() - started, 3),
            "qwen_tokens": 0,
            "qwen_teacher_calls": 0,
            "model_calls": 0,
            "blocked_python_io_attempts": len(blocked_io or []),
            "isolated_agents_loaded": loads,
            "human_interventions": 0,
        }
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
    print(json.dumps({
        "output": str(args.output),
        "diagnostic": result["diagnostic"],
        "cases": [
            {"case_id": row["case_id"], "answered": row["answered"],
             "answer_surface": row["answer_surface"],
             "matches_prior_expected": row["matches_prior_expected"],
             "matches_target_semantics": row["matches_target_semantics"]}
            for row in result["cases"]],
        "cost": result["cost"],
        "blocked_python_io": result["blocked_python_io"],
    }, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
