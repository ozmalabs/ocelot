#!/usr/bin/env python3
"""Frozen diagnostic of the unchanged phase4 relation learner.

Runs the reconstructed phase4 learner (same-order training -> rank-1 reporter,
rank-2 belief-holder bindings) and evaluates a preregistered manifest of
cross-role/position statements and controls on disposable copies.  This file is
host-side evaluation only; it does not edit the runtime.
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

from domains.comprehend_text import comprehend_text  # noqa: E402
from domains.local_lesson_learning import bounded_turn  # noqa: E402
from domains.local_relation_learning import (  # noqa: E402
    EVALUATOR_ID as RELATION_EVALUATOR_ID,
    OPERATION as RELATION_OPERATION,
    POLICY_TYPE as RELATION_POLICY_TYPE,
    _clean_surface,
    _frame_elements,
    _query_for_message,
    _source_candidates,
    _token_surfaces,
    bind_adapter_class,
    relation_summary,
    replay_relation_lessons,
)
from substrate.boot_core import CORE_SEEDS  # noqa: E402
from substrate.boot_profiles import CONVERSATION_SEED_ANCHORS  # noqa: E402
from substrate.world_adapter import WorldAdapter  # noqa: E402

ROOT = ROOT
CASES = ROOT / "evaluation/reports/ocelot_independent_learning_phase4_role_diagnostic_cases_20261218.json"
PHASE4_CASES = ROOT / "evaluation/reports/ocelot_independent_learning_phase4_cases_20261218.json"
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
    "evaluation/reports/ocelot_independent_learning_phase4_role_diagnostic_cases_20261218.json",
    "scripts/ocelot_independent_learning_role_diagnostic.py",
)


def _sha(path: Path) -> str:
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def _set_policies(agent: Any, *, relation_observe: float,
                  relation_enabled: float, local_observe: float = 0.0,
                  local_enabled: float = 0.0,
                  scheduler: float = 0.0) -> None:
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


def _relation_counts(agent: Any) -> dict:
    return relation_summary(agent)["counts"]


def _set_session(agent: Any, session: str) -> None:
    agent.inner.set_attr(
        agent.agent, "active_persistent_conversation_id", str(session))


def _parse_sources(agent: Any, text: str) -> dict:
    comp = comprehend_text(agent, text, kind="statement")
    elements = _frame_elements(agent, text, comp)
    sources = _source_candidates(elements)
    return {
        "sources": sources,
        "tokens": _token_surfaces(elements),
        "elements": [
            {"surface": e.get("surface"), "role": e.get("role"),
             "pos": e.get("pos")} for e in elements
        ],
    }


def _proposition_facts(agent: Any) -> list[dict]:
    rows = []
    for node in agent.s.nodes("Proposition"):
        if not agent.s.has_node(node):
            continue
        attrs = agent.s.node(node)["attrs"]
        if attrs.get("provenance") != "local_relation_binding":
            continue
        from_statements = list(agent.inner.neighbours(node, "from_statement"))
        source_messages = list(
            agent.inner.neighbours(node, "supported_by_source_message"))
        rows.append({
            "id": int(getattr(node, "value", node)),
            "predicate": attrs.get("predicate"),
            "relation_role": attrs.get("relation_role"),
            "holder": attrs.get("holder"),
            "content_surface": attrs.get("content_surface"),
            "source_message_id": attrs.get("source_message_id"),
            "session_id": attrs.get("session_id"),
            "epistemic_status": attrs.get("epistemic_status"),
            "source_surface": attrs.get("source_surface"),
            "source_rank": attrs.get("source_rank"),
            "linked_from_statement": bool(from_statements),
            "linked_source_message": bool(source_messages),
            "linked_provenance": bool(
                from_statements and source_messages),
        })
    return rows


def _query_attrs(agent: Any, mid: Any) -> dict:
    row = _query_for_message(agent, mid)
    if not row:
        return {}
    return {
        "answered": row.get("answered"),
        "answer_role": row.get("answer_role"),
        "answer_surface": row.get("answer_surface"),
        "ambiguous": row.get("ambiguous"),
    }


def _classify_case(case: dict, facts: dict) -> dict:
    expected = str(case.get("expected_outcome") or "answer")
    role = str(case.get("role") or "")
    label = str(case.get("role_label") or role.replace("_", " "))
    surface = str(case.get("expected_surface") or "")
    reply = str(facts.get("released_reply") or "").strip()
    reply_lower = reply.casefold()
    query = facts.get("query") or {}
    answered = float(query.get("answered") or 0.0) >= 1.0
    ambiguous_flag = float(query.get("ambiguous") or 0.0) >= 1.0
    clarification = (
        not answered and ("?" in reply or "which" in reply_lower)
        and any(cue in reply_lower for cue in (
            "multiple", "which", "clarify", "ambiguous")))
    statement_ids = {int(v) for v in facts.get("statement_message_ids") or []}
    props = facts.get("propositions") or []
    stmt_props = [p for p in props
                  if int(p.get("source_message_id") or -1) in statement_ids]
    role_props = [p for p in stmt_props
                  if str(p.get("relation_role") or "") == role]
    matching = [p for p in role_props
                if str(p.get("holder") or "").casefold() == surface.casefold()
                and str(p.get("epistemic_status") or "")
                == "attributed_not_verified"]
    matching_linked = [p for p in matching if p.get("linked_provenance")]
    factual_promotion = any(
        str(p.get("epistemic_status") or "") != "attributed_not_verified"
        for p in stmt_props)
    answer_role = str(query.get("answer_role") or "")
    answer_surface = str(query.get("answer_surface") or "")
    correct_answer = (
        answered and answer_role == role
        and answer_surface.casefold() == surface.casefold()
        and surface.casefold() in reply_lower
        and label.casefold() in reply_lower
        and "error:" not in reply_lower)
    reasons: list[str] = []
    if not facts.get("effects_ok", False):
        reasons.append("unexpected_lesson_teacher_or_host_delta")
    if not facts.get("rules_preserved", False):
        reasons.append("rules_not_preserved_after_reload")
    if factual_promotion:
        reasons.append("proposition_promoted_from_attributed_not_verified")
        category = "unsupported_factual_promotion"
    elif expected == "answer":
        if correct_answer and matching_linked:
            category = "correct"
        elif not answered and clarification:
            category = "ambiguous"
            reasons.append("clarification_instead_of_unique_answer")
        elif not answered:
            category = "missing"
            if not matching:
                reasons.append("no_matching_graph_proposition")
            if not role_props:
                reasons.append("no_role_proposition")
            reasons.append("graph_query_not_answered")
        elif answered and not correct_answer:
            category = "wrong"
            if answer_surface.casefold() != surface.casefold():
                reasons.append("wrong_surface")
            if answer_role != role:
                reasons.append("wrong_role")
            if not matching_linked:
                reasons.append("missing_linked_proposition_provenance")
        else:
            # Correct answer surface/role but a linked proposition is missing.
            category = "unsupported_factual_promotion"
            reasons.append("answer_without_linked_proposition_provenance")
        if answered and matching and not matching_linked:
            reasons.append("missing_linked_proposition_provenance")
    elif expected in {"absent", "absent_role"}:
        if answered:
            category = "wrong"
            reasons.append("absent_case_answered")
            if ambiguous_flag:
                reasons.append("ambiguous_flag_on_answered_case")
        elif ambiguous_flag or clarification:
            category = "ambiguous"
            reasons.append("clarification_for_absent_expected")
        elif expected == "absent_role" and role_props:
            category = "wrong"
            reasons.append("role_proposition_without_role_cue")
        else:
            category = "correct"
        if expected == "absent_role" and role_props:
            reasons.append("unsupported_role_attribution")
    elif expected == "ambiguous":
        distinct = {str(p.get("holder") or "").casefold()
                    for p in role_props if p.get("holder")}
        if answered:
            category = "wrong"
            reasons.append("ambiguous_query_silently_answered")
        elif (clarification or ambiguous_flag) and len(distinct) >= 2:
            category = "correct"
        elif len(distinct) < 2:
            category = "missing"
            reasons.append("competing_propositions_not_retained")
        else:
            category = "ambiguous"
            reasons.append("ambiguous_case_not_clarified")
    else:
        category = "wrong"
        reasons.append(f"unknown_expected_outcome:{expected}")
    if facts.get("effects_ok", False) is False:
        reasons.append("effects_not_ok")
    return {
        "category": category,
        "passed": category == "correct" and not reasons,
        "reason": sorted(dict.fromkeys(reasons)),
        "answered": answered,
        "ambiguous_flag": ambiguous_flag,
        "clarification": clarification,
        "answer_role": answer_role,
        "answer_surface": answer_surface,
        "correct_answer": correct_answer,
        "matching_proposition_count": len(matching),
        "matching_linked_proposition_count": len(matching_linked),
        "role_proposition_count": len(role_props),
        "factual_promotion": factual_promotion,
        "linked_provenance": bool(matching_linked),
    }


def _baseline_prediction(case: dict, rank_by_role: dict[str, int],
                         parse_by_statement: dict[str, dict],
                         parse_by_query: dict[str, dict]) -> dict:
    role = str(case.get("role") or "")
    rank = rank_by_role.get(role)
    if rank is None:
        return {"outcome": "absent", "surface": None,
                "basis": "no_learned_rank_for_role"}
    statements = [case.get("statement")] + list(
        case.get("additional_statements") or [])
    query_tokens = set(
        (parse_by_query.get(str(case.get("query") or "")) or {}).get(
            "tokens") or [])
    matches = []
    for stmt in statements:
        parsed = parse_by_statement.get(str(stmt)) or {}
        stmt_tokens = set(parsed.get("tokens") or [])
        if not (query_tokens & stmt_tokens):
            continue
        for src in parsed.get("sources") or []:
            if int(src.get("source_rank") or 0) == int(rank):
                matches.append({
                    "surface": src.get("surface"),
                    "source_rank": src.get("source_rank"),
                    "cue_surface": src.get("cue_surface"),
                })
    if len(matches) == 1:
        return {"outcome": "answer", "surface": matches[0]["surface"],
                "source_rank": rank, "matches": matches,
                "basis": "learned_rank_only"}
    if len(matches) > 1:
        return {"outcome": "ambiguous", "surface": None,
                "source_rank": rank, "matches": matches,
                "basis": "learned_rank_only"}
    return {"outcome": "absent", "surface": None, "source_rank": rank,
            "matches": matches, "basis": "learned_rank_only"}


def _evaluate_case(save_path: Path, case: dict) -> dict:
    agent = None
    try:
        agent = WorldAdapter.load(str(save_path))
        _set_policies(agent, relation_observe=1.0, relation_enabled=0.0)
        before = _relation_counts(agent)
        stmt_session = str(
            case.get("statement_session_id") or case.get("session_id")
            or "diag_default")
        query_session = str(
            case.get("query_session_id") or stmt_session)
        _set_session(agent, stmt_session)
        st_mid, st_reply = bounded_turn(
            agent, str(case.get("statement") or ""), speaker="DiagTrainer")
        statement_ids = [int(st_mid.value)]
        for extra in case.get("additional_statements") or []:
            _set_session(agent, stmt_session)
            emid, _ = bounded_turn(
                agent, str(extra), speaker="DiagTrainer")
            statement_ids.append(int(emid.value))
        topic = str(case.get("topic_switch") or "").strip()
        topic_reply = None
        if topic:
            _set_session(agent, stmt_session)
            _, topic_reply = bounded_turn(
                agent, topic, speaker="Neighbor")
        rules_before = len(agent.inner.export_rules())
        with tempfile.TemporaryDirectory(
                prefix="ocelot-role-diag-") as tmp:
            mid_path = Path(tmp) / "mid.save"
            agent.save(str(mid_path))
            agent.close()
            agent = WorldAdapter.load(str(mid_path))
        _set_policies(agent, relation_observe=1.0, relation_enabled=0.0)
        _set_session(agent, query_session)
        rules_after = len(agent.inner.export_rules())
        q_mid, reply = bounded_turn(
            agent, str(case.get("query") or ""), speaker="DiagEvaluator")
        after = _relation_counts(agent)
        effects_ok = (
            after.get("lessons", 0) - before.get("lessons", 0) == 0
            and after.get("proposals", 0) - before.get("proposals", 0) == 0
            and after.get("teacher_requests", 0)
            - before.get("teacher_requests", 0) == 0
            and after.get("host_actions", 0)
            - before.get("host_actions", 0) == 0)
        facts = {
            "statement_message_ids": statement_ids,
            "statement_message_id": statement_ids[0],
            "statement_reply": st_reply,
            "topic_reply": topic_reply,
            "released_reply": reply,
            "query": _query_attrs(agent, q_mid),
            "propositions": _proposition_facts(agent),
            "rules_preserved": rules_before == rules_after,
            "effects_ok": effects_ok,
            "statement_session_id": stmt_session,
            "query_session_id": query_session,
            "rules_before_reload": rules_before,
            "rules_after_reload": rules_after,
        }
        classification = _classify_case(case, facts)
        return {
            "case_id": case.get("case_id"),
            "family": case.get("family"),
            "role": case.get("role"),
            "role_label": case.get("role_label"),
            "statement": case.get("statement"),
            "additional_statements": case.get("additional_statements") or [],
            "topic_switch": topic,
            "query": case.get("query"),
            "expected_outcome": case.get("expected_outcome", "answer"),
            "expected_surface": case.get("expected_surface"),
            "statement_message_id": statement_ids[0],
            "statement_message_ids": statement_ids,
            "statement_reply": st_reply,
            "topic_reply": topic_reply,
            "released_reply": reply,
            "query_state": facts["query"],
            "propositions": facts["propositions"],
            "statement_session_id": stmt_session,
            "query_session_id": query_session,
            "rules_before_reload": rules_before,
            "rules_after_reload": rules_after,
            "effects_ok": effects_ok,
            "classification": classification,
            "outcome_category": classification["category"],
            "passed": classification["passed"],
            "failure_reasons": classification["reason"],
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
    phase4 = json.loads(PHASE4_CASES.read_text(encoding="utf-8"))
    cases = list(manifest["cases"])
    result: dict[str, Any] = {
        "schema": "ocelot_independent_learning_phase4_role_diagnostic.v1",
        "teacher_disconnected": True,
        "qwen_teacher_calls": 0,
        "model_calls": 0,
        "blocked_python_io": list(blocked_io or []),
        "sources": {name: _sha(ROOT / name) for name in HASH_FILES},
        "manifest": {
            "path": str(CASES.relative_to(ROOT)),
            "sha256": _sha(CASES),
            "frozen_before_trial": True,
            "frozen_before_runtime_edit": bool(
                manifest.get("frozen_before_runtime_edit")),
            "semantics": manifest.get("semantics"),
            "phase4_training_manifest": str(PHASE4_CASES.relative_to(ROOT)),
        },
        "cost": {},
        "arms": {},
        "diagnostic": {},
    }
    loads = 0
    parse_by_statement: dict[str, dict] = {}
    parse_by_query: dict[str, dict] = {}
    with tempfile.TemporaryDirectory(prefix="ocelot-role-diag-") as tmp:
        temp = Path(tmp)
        base_agent = WorldAdapter(seeds=SEEDS)
        bind_adapter_class(base_agent)
        loads += 1
        try:
            _set_policies(base_agent, relation_observe=0.0,
                          relation_enabled=0.0)
            # Host-side parse projection snapshot for baseline comparison.
            for case in cases:
                statements = [case.get("statement")] + list(
                    case.get("additional_statements") or [])
                for text in statements:
                    if text not in parse_by_statement:
                        parse_by_statement[str(text)] = _parse_sources(
                            base_agent, str(text))
                query = str(case.get("query") or "")
                if query not in parse_by_query:
                    comp = comprehend_text(base_agent, query, kind="question")
                    els = _frame_elements(base_agent, query, comp)
                    parse_by_query[query] = {
                        "tokens": _token_surfaces(els),
                        "elements": [
                            {"surface": e.get("surface"),
                             "role": e.get("role"), "pos": e.get("pos")}
                            for e in els
                        ],
                    }
            base_save = temp / "base.save"
            base_agent.save(str(base_save))
        finally:
            base_agent.close()

        # Reconstruct the unchanged phase4 learner exactly: same-order training,
        # consolidation replay, validation witnesses, adoption.
        learned = WorldAdapter.load(str(base_save))
        loads += 1
        try:
            _set_policies(learned, relation_observe=1.0,
                          relation_enabled=1.0, scheduler=1.0)
            training_rows = []
            for turn in phase4["training_turns"]:
                mid, reply = bounded_turn(
                    learned, str(turn["text"]),
                    speaker=str(turn.get("speaker") or "RelationTrainer"))
                training_rows.append({
                    "role": turn.get("role"),
                    "text": turn.get("text"),
                    "message_id": int(mid.value),
                    "released_reply": reply,
                })
            _settle(learned)
            _idle(learned)
            pre_replay = relation_summary(learned)
            validation = list(phase4["validation_cases"])
            replay = replay_relation_lessons(learned, validation)
            loads += len(validation)
            _settle(learned)
            post_replay = relation_summary(learned)
            learned_save = temp / "phase4-learned.save"
            learned.save(str(learned_save))
            learned_sha = _sha(learned_save)
            learned_bytes = learned_save.stat().st_size
        finally:
            learned.close()

        # Evaluate every frozen diagnostic case with interruption + reload.
        rows = []
        for case in cases:
            row = _evaluate_case(learned_save, case)
            loads += 2
            rows.append(row)

        rank_by_role = {
            str(b.get("relation_role")): int(b.get("binding_source_rank"))
            for b in post_replay.get("bindings") or []
            if b.get("status") == "adopted"
            and b.get("binding_source_rank") is not None
        }
        for row in rows:
            case = next(c for c in cases
                        if c.get("case_id") == row["case_id"])
            baseline = _baseline_prediction(
                case, rank_by_role, parse_by_statement, parse_by_query)
            row["position_only_baseline"] = baseline
            row["baseline_agrees_with_observed"] = (
                self_consistent := (
                    (baseline.get("outcome") == "answer"
                     and row["query_state"].get("answered")
                     and str(baseline.get("surface") or "").casefold()
                     == str(row["query_state"].get("answer_surface")
                            or "").casefold())
                    or (baseline.get("outcome") != "answer"
                        and not row["query_state"].get("answered"))))
            row["baseline_matches_expected"] = (
                (case.get("expected_outcome") == "answer"
                 and baseline.get("outcome") == "answer"
                 and str(baseline.get("surface") or "").casefold()
                 == str(case.get("expected_surface") or "").casefold())
                or (case.get("expected_outcome") in {"absent", "absent_role"}
                    and baseline.get("outcome") == "absent")
                or (case.get("expected_outcome") == "ambiguous"
                    and baseline.get("outcome") == "ambiguous"))

        by_family: dict[str, dict] = {}
        by_statement_role: list[dict] = []
        for row in rows:
            fam = str(row.get("family") or "")
            bucket = by_family.setdefault(fam, {
                "total": 0, "correct": 0, "wrong": 0, "missing": 0,
                "ambiguous": 0, "unsupported_factual_promotion": 0,
                "case_ids": [],
            })
            bucket["total"] += 1
            cat = row["outcome_category"]
            bucket[cat] = bucket.get(cat, 0) + 1
            bucket["case_ids"].append(row["case_id"])
            by_statement_role.append({
                "case_id": row["case_id"],
                "statement": row["statement"],
                "role": row["role"],
                "expected_outcome": row["expected_outcome"],
                "expected_surface": row["expected_surface"],
                "observed_category": cat,
                "observed_answer_surface": row["query_state"].get(
                    "answer_surface"),
                "observed_answer_role": row["query_state"].get("answer_role"),
                "baseline_outcome": row["position_only_baseline"].get(
                    "outcome"),
                "baseline_surface": row["position_only_baseline"].get(
                    "surface"),
                "baseline_agrees_with_observed": row[
                    "baseline_agrees_with_observed"],
                "baseline_matches_expected": row["baseline_matches_expected"],
            })

        bindings = post_replay.get("bindings") or []
        template_by_role = {}
        for b in bindings:
            role = b.get("relation_role")
            if role and b.get("status") == "adopted":
                template_by_role[role] = {
                    "binding_source_rank": b.get("binding_source_rank"),
                    "template_json": b.get("template_json"),
                    "witness_json": b.get("witness_json"),
                }
        cross_statements = [
            "The pilot says the ranger believes the gate is open.",
            "The pilot believes the ranger says the gate is open.",
        ]
        projection_trace = {
            text: {
                "sources": parse_by_statement[text]["sources"],
                "tokens": parse_by_statement[text]["tokens"],
            }
            for text in cross_statements
        }
        first_loss = {
            "stage": "binding_induction",
            "rule": "lr_propose_source_role_binding_from_two_corrections",
            "operator": "AntiUnify over correction source shapes",
            "finding": (
                "Parse projection preserves each source's cue_surface ('says'/"
                "'believes'). The phase4 induction AntiUnifies same-order "
                "corrections whose source_rank agrees and whose cue_surface "
                "differs, so the derived template fixes source_rank (1 for "
                "reporter, 2 for belief_holder) and abstracts cue_surface to "
                "WILD. On the cross-role statement 'The pilot believes the "
                "ranger says...' materialization/query therefore selects the "
                "rank-1 pilot as reporter and rank-2 ranger as holder."),
            "source_projection": projection_trace,
            "learned_templates": template_by_role,
        }

        result["arms"]["phase4_unchanged"] = {
            "save": {
                "path_name": "phase4-learned.save",
                "sha256": learned_sha,
                "bytes": learned_bytes,
            },
            "training_turns": training_rows,
            "pre_replay": pre_replay,
            "relation_replay": [
                {
                    "relation_role": item["relation_role"],
                    "outcome": item["outcome"],
                    "passed_cases": item["passed_cases"],
                    "total_cases": item["total_cases"],
                    "witness_id": item["witness_id"],
                } for item in replay
            ],
            "learned_bindings": bindings,
            "rank_by_role": rank_by_role,
        }
        result["diagnostic"] = {
            "cases": rows,
            "by_family": by_family,
            "per_statement_role": by_statement_role,
            "outcome_counts": {
                cat: sum(1 for r in rows if r["outcome_category"] == cat)
                for cat in ("correct", "wrong", "missing", "ambiguous",
                            "unsupported_factual_promotion")
            },
            "baseline_agreement_count": sum(
                1 for r in rows if r["baseline_agrees_with_observed"]),
            "baseline_agreement_total": len(rows),
            "baseline_matches_expected_count": sum(
                1 for r in rows if r["baseline_matches_expected"]),
            "cross_role_per_statement_role": [
                {
                    "case_id": row["case_id"],
                    "statement": row["statement"],
                    "role": row["role"],
                    "expected_surface": row["expected_surface"],
                    "observed_category": row["outcome_category"],
                    "observed_answer_surface": row["query_state"].get(
                        "answer_surface"),
                    "baseline_surface": row["position_only_baseline"].get(
                        "surface"),
                }
                for row in rows
                if str(row["statement"]) in cross_statements
            ],
            "first_information_loss": first_loss,
            "session_isolation": [
                {
                    "case_id": row["case_id"],
                    "statement_session_id": row["statement_session_id"],
                    "query_session_id": row["query_session_id"],
                    "answered": row["query_state"].get("answered"),
                    "answer_surface": row["query_state"].get(
                        "answer_surface"),
                    "outcome_category": row["outcome_category"],
                } for row in rows
                if row["family"] == "session_isolation"
            ],
            "no_report_controls": [
                {
                    "case_id": row["case_id"],
                    "role": row["role"],
                    "expected_outcome": row["expected_outcome"],
                    "outcome_category": row["outcome_category"],
                    "answer_surface": row["query_state"].get(
                        "answer_surface"),
                } for row in rows
                if row["family"] == "no_report_control"
            ],
            "unsupported_factual_promotion_cases": [
                row["case_id"] for row in rows
                if row["outcome_category"] == "unsupported_factual_promotion"
                or row["classification"].get("factual_promotion")
            ],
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
    diag = result["diagnostic"]
    print(json.dumps({
        "output": str(args.output),
        "outcome_counts": diag["outcome_counts"],
        "baseline_agreement": [
            diag["baseline_agreement_count"],
            diag["baseline_agreement_total"],
        ],
        "first_information_loss": diag["first_information_loss"]["stage"],
        "session_isolation": diag["session_isolation"],
        "cost": result["cost"],
        "blocked_python_io": result["blocked_python_io"],
    }, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
