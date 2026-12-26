"""Mechanical projection, replay and evaluation for local cue/scope role lessons.

The host layer only projects parsed, source-linked cue and scope evidence from
ordinary statements and questions. Native seed rules in
``seeds/local_role_learning.json`` mint graph-owned gaps/corrections, derive
cue/scope and position hypothesis bindings with AntiUnify/AntiUnifyWitness from
contrasting local corrections, independently replay alternatives with negative
controls, adopt only all-case witnesses, materialize existing-schema
Proposition evidence, and answer role queries with linked proposition
provenance and session isolation. Expected answers stay host-side.
"""
from __future__ import annotations

import hashlib
import json
import tempfile
from pathlib import Path
from typing import Any

from domains.local_lesson_learning import bounded_turn
from domains.local_relation_learning import (
    _clean_surface,
    _event_for_message,
    _existing,
    _frame_elements,
    _relation_fields,
    _source_candidates,
    _text,
    _token_surfaces,
)


EVALUATOR_ID = "local_role_scope_binding_replay.v1"
OPERATION = "bind_attribution_source_role_by_cue_scope_shape"
POLICY_TYPE = "LocalRoleLearningPolicy"
STATEMENT_TYPE = "LocalRoleStatement"
QUERY_TYPE = "LocalRoleQuery"
SOURCE_TYPE = "LocalAttributionSource"
CUE_TYPE = "LocalAttributionCue"
TOKEN_TYPE = "LocalRoleToken"
GAP_TYPE = "LocalRoleGap"
CORRECTION_TYPE = "LocalRoleCorrection"
PROPOSAL_TYPE = "LocalRoleBindingProposal"
ROLE_TYPE = "AttributionRole"


def _mid(node: Any) -> int:
    return int(getattr(node, "value", node))


def _policy(adapter: Any):
    try:
        policies = [node for node in adapter.s.nodes(POLICY_TYPE)
                    if adapter.s.has_node(node)]
    except Exception:
        return None, None
    for node in policies:
        if adapter.s.has_node(node):
            return node, adapter.s.node(node)["attrs"]
    return None, None


def _scope_sources(elements: list[dict]) -> list[dict]:
    """Extend the structural noun-verb source projection with scope relations.

    Scope is purely structural: each subsequent attribution source is embedded
    under the preceding one, so ``scope_depth`` is the chain index and the
    outer source scopes over the inner source. No verb is mapped to a role.
    """
    out: list[dict] = []
    for source in _source_candidates(elements):
        row = dict(source)
        rank = int(row.get("source_rank") or 0)
        row["scope_depth"] = max(rank - 1, 0)
        row["scope_parent_rank"] = rank - 1 if rank > 1 else 0
        out.append(row)
    return out


def observe_turn(adapter: Any, mid: Any, text: str, comp: Any) -> Any | None:
    """Project one inbound statement/question as neutral cue/scope evidence."""
    policy, policy_attrs = _policy(adapter)
    if policy is None:
        return None
    if float(policy_attrs.get("observe", 0.0) or 0.0) < 1.0:
        return None
    if mid is None or not adapter.s.has_node(mid):
        return None
    message = adapter.s.node(mid)
    if message.get("type") != "Message":
        return None
    attrs = message.get("attrs") or {}
    if attrs.get("from") != "interlocutor":
        return None
    kind = str(getattr(comp, "kind", None) or attrs.get("comp_kind") or "")
    if kind not in {"statement", "question"}:
        return None
    message_id = _mid(mid)
    node_type = QUERY_TYPE if kind == "question" else STATEMENT_TYPE
    if _existing(adapter, node_type, message_id) is not None:
        return None
    elements = _frame_elements(adapter, _text(text), comp)
    tokens = _token_surfaces(elements)
    session_id = str(
        adapter.s.node(adapter.agent)["attrs"].get(
            "active_persistent_conversation_id") or "default")
    event = _event_for_message(adapter, mid)
    raw = _text(text)
    if kind == "question":
        query = adapter.s.add_node(QUERY_TYPE, {
            "message_id": message_id,
            "utterance": raw,
            "session_id": session_id,
            "provenance": "local_role_parse_projection",
            "status": "observed",
        })
        adapter.inner.add_edge_unchecked(
            adapter.agent, "has_local_role_query", query)
        adapter.inner.add_edge_unchecked(query, "from_message", mid)
        if event is not None:
            adapter.inner.add_edge_unchecked(query, "from_event", event)
        for surface in tokens:
            token = adapter.s.add_node(TOKEN_TYPE, {
                "surface_lower": surface,
                "message_id": message_id,
                "source": "query_token",
            })
            adapter.inner.add_edge_unchecked(
                query, "has_relation_token", token)
        return query
    fields = _relation_fields(comp, elements)
    sources = _scope_sources(elements)
    statement = adapter.s.add_node(STATEMENT_TYPE, {
        "message_id": message_id,
        "utterance": raw,
        "utterance_lower": " ".join(raw.casefold().split()),
        "session_id": session_id,
        "subject_surface_lower": fields["subject_surface"],
        "predicate_surface_lower": fields["predicate_surface"],
        "predicate_pos": fields["predicate_pos"],
        "object_surface_lower": fields["object_surface"],
        "object_pos": fields["object_pos"],
        "source_count": len(sources),
        "provenance": "local_role_parse_projection",
        "status": "observed",
    })
    adapter.inner.add_edge_unchecked(
        adapter.agent, "has_local_role_statement", statement)
    adapter.inner.add_edge_unchecked(statement, "from_message", mid)
    if event is not None:
        adapter.inner.add_edge_unchecked(statement, "from_event", event)
    previous_source = None
    for source in sources:
        candidate = adapter.s.add_node(SOURCE_TYPE, {
            **source,
            "message_id": message_id,
            "session_id": session_id,
            "provenance": "local_role_parse_projection",
        })
        adapter.inner.add_edge_unchecked(
            statement, "has_local_role_source", candidate)
        cue = adapter.s.add_node(CUE_TYPE, {
            "surface": _clean_surface(source.get("cue_surface")),
            "surface_lower": _clean_surface(source.get("cue_surface")),
            "cue_pos": str(source.get("cue_pos") or ""),
            "cue_role": str(source.get("cue_role") or ""),
            "cue_order": source.get("cue_order"),
            "source_rank": source.get("source_rank"),
            "scope_depth": source.get("scope_depth"),
            "message_id": message_id,
            "provenance": "local_role_parse_projection",
        })
        adapter.inner.add_edge_unchecked(
            candidate, "has_attribution_cue", cue)
        if previous_source is not None:
            adapter.inner.add_edge_unchecked(
                previous_source, "scopes_over", candidate)
        previous_source = candidate
    for surface in tokens:
        token = adapter.s.add_node(TOKEN_TYPE, {
            "surface_lower": surface,
            "message_id": message_id,
            "source": "statement_token",
        })
        adapter.inner.add_edge_unchecked(
            statement, "has_relation_token", token)
    return statement


def _counts(adapter: Any) -> dict:
    def n(kind: str) -> int:
        try:
            return len([node for node in adapter.s.nodes(kind)
                        if adapter.s.has_node(node)])
        except Exception:
            return 0

    def op_count(kind: str, predicate) -> int:
        total = 0
        for node in adapter.s.nodes(kind):
            if adapter.s.has_node(node) and predicate(
                    adapter.s.node(node)["attrs"]):
                total += 1
        return total

    return {
        "statements": n(STATEMENT_TYPE),
        "queries": n(QUERY_TYPE),
        "sources": n(SOURCE_TYPE),
        "cues": n(CUE_TYPE),
        "gaps": n(GAP_TYPE),
        "corrections": n(CORRECTION_TYPE),
        "proposals": n(PROPOSAL_TYPE),
        "lessons": op_count(
            "LessonCandidate",
            lambda a: a.get("lesson_kind") == "local_role_binding"),
        "bindings": op_count(
            "LearnedInstructionConstruction",
            lambda a: a.get("operation") == OPERATION),
        "propositions": n("Proposition"),
        "teacher_requests": n("TeacherRequest"),
        "teacher_evidence": n("TeacherEvidence"),
        "host_actions": n("HostAction"),
    }


def _install_candidate_binding(fork: Any, proposal: Any) -> Any:
    attrs = fork.s.node(proposal)["attrs"]
    binding = fork.s.add_node("LearnedInstructionConstruction", {
        "status": "adopted",
        "operation": OPERATION,
        "name": "temporary role replay binding",
        "provenance": "disposable_replay_fork",
        "hypothesis_kind": attrs.get("hypothesis_kind"),
        "relation_role": attrs.get("relation_role"),
        "relation_role_name": attrs.get("relation_role_name"),
        "binding_role": attrs.get("binding_role"),
        "binding_pos": attrs.get("binding_pos"),
        "binding_source_rank": attrs.get("binding_source_rank"),
        "binding_scope_depth": attrs.get("binding_scope_depth"),
        "binding_cue_role": attrs.get("binding_cue_role"),
        "binding_cue_pos": attrs.get("binding_cue_pos"),
        "binding_cue_surface": attrs.get("binding_cue_surface"),
        "template_json": attrs.get("template_json"),
        "witness_json": attrs.get("witness_json"),
        "lesson_key": attrs.get("lesson_key"),
        "evaluator_id": EVALUATOR_ID,
        "temporary_replay_fork": 1,
    })
    fork.inner.add_edge_unchecked(
        fork.agent, "holds_learned_instruction_construction", binding)
    return binding


def _proposition_rows(adapter: Any) -> list[dict]:
    rows = []
    for node in adapter.s.nodes("Proposition"):
        if not adapter.s.has_node(node):
            continue
        attrs = adapter.s.node(node)["attrs"]
        if attrs.get("provenance") != "local_role_binding":
            continue
        from_statements = list(adapter.inner.neighbours(
            node, "from_statement"))
        source_messages = list(adapter.inner.neighbours(
            node, "supported_by_source_message"))
        rows.append({
            "id": _mid(node),
            "predicate": attrs.get("predicate"),
            "relation_role": attrs.get("relation_role"),
            "holder": attrs.get("holder"),
            "content_surface": attrs.get("content_surface"),
            "source_message_id": attrs.get("source_message_id"),
            "session_id": attrs.get("session_id"),
            "epistemic_status": attrs.get("epistemic_status"),
            "source_surface": attrs.get("source_surface"),
            "source_rank": attrs.get("source_rank"),
            "scope_depth": attrs.get("scope_depth"),
            "cue_surface": attrs.get("cue_surface"),
            "binding_lesson_key": attrs.get("binding_lesson_key"),
            "linked_from_statement": bool(from_statements),
            "linked_source_message": bool(source_messages),
            "linked_provenance": bool(from_statements and source_messages),
        })
    return rows


def _query_rows(adapter: Any) -> list[dict]:
    rows = []
    for node in adapter.s.nodes(QUERY_TYPE):
        if not adapter.s.has_node(node):
            continue
        attrs = adapter.s.node(node)["attrs"]
        rows.append({
            "id": _mid(node),
            "message_id": attrs.get("message_id"),
            "utterance": attrs.get("utterance"),
            "session_id": attrs.get("session_id"),
            "answered": attrs.get("relation_query_answered"),
            "answer_role": attrs.get("relation_query_answer_role"),
            "answer_surface": attrs.get("relation_query_answer_surface"),
            "ambiguous": attrs.get("relation_query_ambiguous"),
        })
    return rows


def _query_for_message(adapter: Any, mid: Any) -> dict:
    message_id = _mid(mid)
    for row in _query_rows(adapter):
        if int(row.get("message_id") or -1) == message_id:
            return row
    return {}


def _reply_proposition_ids(adapter: Any, mid: Any) -> list[int]:
    out = []
    try:
        replies = list(adapter.inner.in_neighbours(mid, "responds_to"))
    except Exception:
        replies = []
    for reply in replies:
        if not adapter.s.has_node(reply):
            continue
        if adapter.s.node(reply).get("type") != "Message":
            continue
        attrs = adapter.s.node(reply)["attrs"]
        if attrs.get("from") != "agent":
            continue
        for prop in adapter.inner.neighbours(reply, "answers_proposition"):
            if adapter.s.has_node(prop):
                out.append(_mid(prop))
    return out


def _case_passed(case: dict, facts: dict, *, effects_ok: bool) -> tuple[bool, dict]:
    expected_outcome = str(case.get("expected_outcome") or "answer")
    role = str(case.get("role") or "")
    label = str(case.get("role_label") or role.replace("_", " "))
    surface = str(case.get("expected_surface") or "")
    reply = str(facts.get("released_reply") or "").strip()
    reply_lower = reply.casefold()
    query = facts.get("query") or {}
    propositions = facts.get("propositions") or []
    statement_ids = {
        int(v) for v in (facts.get("statement_message_ids")
                         or [case.get("statement_message_id") or -1])}
    stmt_props = [row for row in propositions
                  if int(row.get("source_message_id") or -1)
                  in statement_ids]
    role_props = [row for row in stmt_props
                  if str(row.get("relation_role") or "") == role]
    answered = float(query.get("answered") or 0.0) >= 1.0
    route_preserved = bool(facts.get("rules_preserved"))
    reply_prop_ids = {int(v) for v in (facts.get("reply_proposition_ids")
                                       or [])}
    reason: list[str] = []
    answer_quality = False
    factual_promotion = any(
        str(row.get("epistemic_status") or "") != "attributed_not_verified"
        for row in stmt_props)
    if not effects_ok:
        reason.append("unexpected_lesson_teacher_or_host_delta")
    if not route_preserved:
        reason.append("rules_not_preserved_after_reload")
    if factual_promotion:
        reason.append("unsupported_factual_promotion")
    if expected_outcome == "answer":
        matching = [row for row in role_props
                    if str(row.get("holder") or "").casefold()
                    == surface.casefold()
                    and str(row.get("epistemic_status") or "")
                    == "attributed_not_verified"
                    and row.get("linked_provenance")]
        linked_reply = [row for row in matching
                        if int(row.get("id") or -1) in reply_prop_ids]
        answer_quality = (
            bool(reply) and surface.casefold() in reply_lower
            and label.casefold() in reply_lower
            and "error:" not in reply_lower
            and answered
            and str(query.get("answer_role") or "") == role
            and str(query.get("answer_surface") or "").casefold()
            == surface.casefold()
            and bool(matching)
            and bool(linked_reply))
        if not matching:
            reason.append("no_matching_graph_proposition")
        if matching and not linked_reply:
            reason.append("released_reply_not_linked_to_proposition")
        if not answered:
            reason.append("graph_query_not_answered")
        if surface.casefold() not in reply_lower:
            reason.append("released_reply_misses_expected_surface")
        if label.casefold() not in reply_lower:
            reason.append("released_reply_misses_role_label")
        if str(query.get("answer_role") or "") != role:
            reason.append("query_answer_role_mismatch")
    elif expected_outcome == "ambiguous":
        distinct = {str(row.get("holder") or "").casefold()
                    for row in role_props if row.get("holder")}
        clarification = (
            not answered
            and ("?" in reply or "which" in reply_lower)
            and any(cue in reply_lower for cue in (
                "multiple", "which", "clarify", "ambiguous"))
            and len(distinct) >= 2)
        answer_quality = clarification
        if len(distinct) < 2:
            reason.append("ambiguous_propositions_not_retained")
        if answered:
            reason.append("ambiguous_query_silently_answered")
        if not clarification:
            reason.append("ambiguous_query_not_clarified")
    elif expected_outcome in {"absent", "absent_role"}:
        answer_quality = (not answered and "error:" not in reply_lower)
        if answered:
            reason.append("absent_case_answered")
        if expected_outcome == "absent_role" and role_props:
            reason.append("role_proposition_without_role_cue")
    else:
        reason.append(f"unknown_expected_outcome:{expected_outcome}")
    passed = bool(effects_ok and route_preserved and answer_quality
                  and not factual_promotion and not reason)
    return passed, {
        "route_preserved": bool(route_preserved),
        "answer_quality": bool(answer_quality),
        "effects_ok": bool(effects_ok),
        "factual_promotion": bool(factual_promotion),
        "failure_reasons": sorted(dict.fromkeys(reason)),
    }


def _run_case_in_fork(fork: Any, case: dict, *, speaker: str) -> dict:
    stmt_session = str(
        case.get("statement_session_id") or case.get("session_id")
        or "default")
    query_session = str(case.get("query_session_id") or stmt_session)
    fork.inner.set_attr(
        fork.agent, "active_persistent_conversation_id", stmt_session)
    before = _counts(fork)
    st_mid, _ = bounded_turn(
        fork, str(case.get("statement") or ""), speaker=speaker)
    statement_ids = [_mid(st_mid)]
    for extra in case.get("additional_statements") or []:
        fork.inner.set_attr(
            fork.agent, "active_persistent_conversation_id", stmt_session)
        emid, _ = bounded_turn(fork, str(extra), speaker=speaker)
        statement_ids.append(_mid(emid))
    topic = str(case.get("topic_switch") or "").strip()
    if topic:
        fork.inner.set_attr(
            fork.agent, "active_persistent_conversation_id", stmt_session)
        bounded_turn(fork, topic, speaker="Neighbor")
    fork.inner.set_attr(
        fork.agent, "active_persistent_conversation_id", query_session)
    q_mid, reply = bounded_turn(
        fork, str(case.get("query") or ""), speaker=speaker)
    after = _counts(fork)
    effects_ok = (
        after["lessons"] - before["lessons"] == 0
        and after["proposals"] - before["proposals"] == 0
        and after["teacher_requests"] - before["teacher_requests"] == 0
        and after["host_actions"] - before["host_actions"] == 0)
    return {
        "statement_message_id": statement_ids[0],
        "statement_message_ids": statement_ids,
        "statement_session_id": stmt_session,
        "query_session_id": query_session,
        "released_reply": reply,
        "query": _query_for_message(fork, q_mid),
        "propositions": _proposition_rows(fork),
        "reply_proposition_ids": _reply_proposition_ids(fork, q_mid),
        "rules_preserved": True,
        "effects_ok": effects_ok,
    }


def replay_role_lessons(adapter: Any, cases: list[dict], *,
                        max_lessons: int = 32) -> list[dict]:
    """Independently replay each staged role binding on disposable copies."""
    results = []
    try:
        lessons = sorted(
            [node for node in adapter.s.nodes("LessonCandidate")
             if adapter.s.has_node(node)
             and adapter.s.node(node)["attrs"].get("lesson_kind")
             == "local_role_binding"
             and adapter.s.node(node)["attrs"].get("status") == "staged"],
            key=_mid)
    except Exception:
        return results
    for lesson in lessons[:max_lessons]:
        proposals = [node for node in adapter.inner.neighbours(
            lesson, "tests_construction_proposal")
            if adapter.s.has_node(node)
            and adapter.s.node(node).get("type") == PROPOSAL_TYPE]
        if len(proposals) != 1:
            continue
        proposal = proposals[0]
        existing_witnesses = [
            node for node in adapter.inner.neighbours(
                lesson, "has_construction_witness")
            if adapter.s.has_node(node)
            and adapter.s.node(node)["attrs"].get("outcome") in {
                "passed", "failed"}]
        if existing_witnesses:
            continue
        pattrs = adapter.s.node(proposal)["attrs"]
        relation_role = str(pattrs.get("relation_role") or "")
        hypothesis = str(pattrs.get("hypothesis_kind") or "")
        fixed_cue = pattrs.get("binding_cue_surface")
        if not isinstance(fixed_cue, str) or fixed_cue in {"", "·?·"}:
            fixed_cue = None
        # Select this proposal's validation cases: positive cases matching a
        # fixed cue (all cues for a position hypothesis), plus every
        # role-specific negative control for the role.
        selected = []
        for case in cases:
            if str(case.get("role") or "") != relation_role:
                continue
            expected = str(case.get("expected_outcome") or "answer")
            if expected == "absent_role":
                selected.append(case)
            elif expected == "answer":
                if hypothesis == "position_scope_hypothesis" or not fixed_cue:
                    selected.append(case)
                elif str(case.get("target_cue") or "") == fixed_cue:
                    selected.append(case)
            elif expected == "ambiguous":
                if hypothesis == "position_scope_hypothesis" or not fixed_cue:
                    selected.append(case)
        with tempfile.TemporaryDirectory(prefix="ocelot-role-replay-") as temp:
            base_path = Path(temp) / "parent.save"
            adapter.save(str(base_path))
            rows = []
            for case in selected:
                fork = None
                try:
                    fork = type(adapter).load(str(base_path))
                    fork.inner.set_attr(
                        fork.agent, "local_qwen_teacher_enabled", 0)
                    for pol in list(fork.s.nodes(POLICY_TYPE)):
                        if fork.s.has_node(pol):
                            fork.inner.set_attr(pol, "observe", 1.0)
                            fork.inner.set_attr(pol, "enabled", 0.0)
                    for pol in list(fork.s.nodes("LessonOriginationPolicy")):
                        if fork.s.has_node(pol):
                            fork.inner.set_attr(pol, "observe", 0.0)
                            fork.inner.set_attr(pol, "enabled", 0.0)
                    for pol in list(fork.s.nodes("ConsolidationSchedulerPolicy")):
                        if fork.s.has_node(pol):
                            fork.inner.set_attr(pol, "enabled", 0.0)
                    _install_candidate_binding(fork, proposal)
                    facts = _run_case_in_fork(
                        fork, case, speaker="FrozenReplayEvaluator")
                    facts["rules_preserved"] = True
                    passed, quality = _case_passed(
                        case, facts, effects_ok=facts["effects_ok"])
                    rows.append({
                        "case_id": case.get("case_id"),
                        "role": relation_role,
                        "hypothesis_kind": hypothesis,
                        "target_cue": case.get("target_cue"),
                        "statement": case.get("statement"),
                        "query": case.get("query"),
                        "expected_outcome": case.get("expected_outcome", "answer"),
                        "expected_surface": case.get("expected_surface"),
                        "released_reply": facts["released_reply"],
                        "query_answered": facts["query"].get("answered"),
                        "query_answer_role": facts["query"].get("answer_role"),
                        "query_answer_surface": facts["query"].get(
                            "answer_surface"),
                        "propositions": facts["propositions"],
                        "reply_proposition_ids": facts["reply_proposition_ids"],
                        "route_preserved": quality["route_preserved"],
                        "answer_quality": quality["answer_quality"],
                        "effects_ok": quality["effects_ok"],
                        "factual_promotion": quality["factual_promotion"],
                        "failure_reasons": quality["failure_reasons"],
                        "passed": bool(passed),
                    })
                finally:
                    if fork is not None:
                        try:
                            fork.close()
                        except Exception:
                            pass
            passed_cases = sum(1 for row in rows if row["passed"])
            outcome = ("passed" if rows and passed_cases == len(rows)
                       else "failed")
            witness = adapter.s.add_node(
                "IndependentConstructionReplayWitness", {
                    "evaluator_id": EVALUATOR_ID,
                    "verification_policy": "independent_witness",
                    "connective": "local_role_binding",
                    "operation": OPERATION,
                    "relation_role": relation_role,
                    "hypothesis_kind": hypothesis,
                    "binding_cue_surface": (
                        fixed_cue if fixed_cue is not None else ""),
                    "candidate_name": "local attribution role binding",
                    "candidate_pattern": str(
                        pattrs.get("template_json") or ""),
                    "outcome": outcome,
                    "passed_cases": passed_cases,
                    "total_cases": len(rows),
                    "counterexample_count": len(rows) - passed_cases,
                    "failure_reason": (
                        None if outcome == "passed"
                        else "local_role_candidate_failed_fresh_replay"),
                    "provenance": "local_role_replay",
                    "cases": rows,
                })
            adapter.inner.add_edge_unchecked(
                proposal, "has_independent_witness", witness)
            adapter.inner.add_edge_unchecked(
                lesson, "tests_construction_proposal", proposal)
            adapter.inner.add_edge_unchecked(
                lesson, "has_construction_witness", witness)
            results.append({
                "lesson_id": _mid(lesson),
                "proposal_id": _mid(proposal),
                "relation_role": relation_role,
                "hypothesis_kind": hypothesis,
                "binding_cue_surface": (
                    fixed_cue if fixed_cue is not None else None),
                "witness_id": _mid(witness),
                "outcome": outcome,
                "passed_cases": passed_cases,
                "total_cases": len(rows),
                "cases": rows,
            })
    return results


def evaluate_role_cases(save_path: Path, cases: list[dict], *,
                        withdraw_roles: set[str] | None = None,
                        withdraw_cues: set[str] | None = None,
                        speaker: str = "FrozenFreshEvaluator") -> list[dict]:
    """Run frozen role cases with interruption, full reload and session ids."""
    rows = []
    for case in cases:
        agent = None
        try:
            agent = WorldAdapterProxy.load(str(save_path))
            agent.inner.set_attr(agent.agent, "local_qwen_teacher_enabled", 0)
            for pol in list(agent.s.nodes(POLICY_TYPE)):
                if agent.s.has_node(pol):
                    agent.inner.set_attr(pol, "observe", 1.0)
                    agent.inner.set_attr(pol, "enabled", 0.0)
            for pol in list(agent.s.nodes("LessonOriginationPolicy")):
                if agent.s.has_node(pol):
                    agent.inner.set_attr(pol, "observe", 0.0)
                    agent.inner.set_attr(pol, "enabled", 0.0)
            for pol in list(agent.s.nodes("ConsolidationSchedulerPolicy")):
                if agent.s.has_node(pol):
                    agent.inner.set_attr(pol, "enabled", 0.0)
            if withdraw_roles or withdraw_cues:
                for node in list(agent.s.nodes(
                        "LearnedInstructionConstruction")):
                    if not agent.s.has_node(node):
                        continue
                    attrs = agent.s.node(node)["attrs"]
                    if attrs.get("operation") != OPERATION:
                        continue
                    role = str(attrs.get("relation_role") or "")
                    cue = attrs.get("binding_cue_surface")
                    if withdraw_roles and role in withdraw_roles:
                        agent.inner.set_attr(node, "status", "withdrawn")
                    elif (withdraw_cues and isinstance(cue, str)
                          and cue in withdraw_cues):
                        agent.inner.set_attr(node, "status", "withdrawn")
            before = _counts(agent)
            stmt_session = str(
                case.get("statement_session_id") or case.get("session_id")
                or "default")
            query_session = str(
                case.get("query_session_id") or stmt_session)
            agent.inner.set_attr(
                agent.agent, "active_persistent_conversation_id", stmt_session)
            statement_mid, statement_reply = bounded_turn(
                agent, str(case.get("statement") or ""), speaker=speaker)
            statement_mids = [_mid(statement_mid)]
            for extra in case.get("additional_statements") or []:
                agent.inner.set_attr(
                    agent.agent, "active_persistent_conversation_id",
                    stmt_session)
                extra_mid, _ = bounded_turn(
                    agent, str(extra), speaker=speaker)
                statement_mids.append(_mid(extra_mid))
            topic = str(case.get("topic_switch") or "").strip()
            topic_reply = None
            if topic:
                agent.inner.set_attr(
                    agent.agent, "active_persistent_conversation_id",
                    stmt_session)
                _, topic_reply = bounded_turn(agent, topic, speaker="Neighbor")
            rules_before = len(agent.inner.export_rules())
            with tempfile.TemporaryDirectory(
                    prefix="ocelot-role-eval-") as tmp:
                mid_path = Path(tmp) / "mid.save"
                agent.save(str(mid_path))
                agent.close()
                agent = WorldAdapterProxy.load(str(mid_path))
            agent.inner.set_attr(agent.agent, "local_qwen_teacher_enabled", 0)
            for pol in list(agent.s.nodes(POLICY_TYPE)):
                if agent.s.has_node(pol):
                    agent.inner.set_attr(pol, "observe", 1.0)
                    agent.inner.set_attr(pol, "enabled", 0.0)
            for pol in list(agent.s.nodes("LessonOriginationPolicy")):
                if agent.s.has_node(pol):
                    agent.inner.set_attr(pol, "observe", 0.0)
                    agent.inner.set_attr(pol, "enabled", 0.0)
            for pol in list(agent.s.nodes("ConsolidationSchedulerPolicy")):
                if agent.s.has_node(pol):
                    agent.inner.set_attr(pol, "enabled", 0.0)
            agent.inner.set_attr(
                agent.agent, "active_persistent_conversation_id", query_session)
            rules_after = len(agent.inner.export_rules())
            query_mid, reply = bounded_turn(
                agent, str(case.get("query") or ""), speaker=speaker)
            after = _counts(agent)
            effects_ok = (
                after["lessons"] - before["lessons"] == 0
                and after["proposals"] - before["proposals"] == 0
                and after["teacher_requests"] - before["teacher_requests"] == 0
                and after["host_actions"] - before["host_actions"] == 0)
            propositions = _proposition_rows(agent)
            facts = {
                "statement_message_id": _mid(statement_mid),
                "statement_message_ids": statement_mids,
                "statement_session_id": stmt_session,
                "query_session_id": query_session,
                "released_reply": reply,
                "query": _query_for_message(agent, query_mid),
                "propositions": propositions,
                "reply_proposition_ids": _reply_proposition_ids(
                    agent, query_mid),
                "rules_preserved": rules_before == rules_after,
                "effects_ok": effects_ok,
            }
            passed, quality = _case_passed(
                case, facts, effects_ok=effects_ok)
            bindings = []
            for node in agent.s.nodes("LearnedInstructionConstruction"):
                if not agent.s.has_node(node):
                    continue
                attrs = agent.s.node(node)["attrs"]
                if attrs.get("operation") != OPERATION:
                    continue
                bindings.append({
                    "id": _mid(node),
                    "status": attrs.get("status"),
                    "relation_role": attrs.get("relation_role"),
                    "hypothesis_kind": attrs.get("hypothesis_kind"),
                    "binding_source_rank": attrs.get("binding_source_rank"),
                    "binding_scope_depth": attrs.get("binding_scope_depth"),
                    "binding_cue_surface": attrs.get("binding_cue_surface"),
                    "evaluator_id": attrs.get("evaluator_id"),
                })
            rows.append({
                "case_id": case.get("case_id"),
                "family": case.get("family"),
                "statement": case.get("statement"),
                "additional_statements": case.get("additional_statements") or [],
                "topic_switch": topic,
                "query": case.get("query"),
                "role": case.get("role"),
                "role_label": case.get("role_label"),
                "expected_outcome": case.get("expected_outcome", "answer"),
                "expected_surface": case.get("expected_surface"),
                "statement_reply": statement_reply,
                "topic_reply": topic_reply,
                "released_reply": reply,
                "statement_message_id": _mid(statement_mid),
                "statement_message_ids": statement_mids,
                "statement_session_id": stmt_session,
                "query_session_id": query_session,
                "query_message_id": _mid(query_mid),
                "query": facts["query"],
                "propositions": propositions,
                "reply_proposition_ids": facts["reply_proposition_ids"],
                "bindings": bindings,
                "rules_before_reload": rules_before,
                "rules_after_reload": rules_after,
                "lesson_delta": after["lessons"] - before["lessons"],
                "proposal_delta": after["proposals"] - before["proposals"],
                "teacher_request_delta": (
                    after["teacher_requests"] - before["teacher_requests"]),
                "host_action_delta": (
                    after["host_actions"] - before["host_actions"]),
                "route_preserved": quality["route_preserved"],
                "answer_quality": quality["answer_quality"],
                "effects_ok": quality["effects_ok"],
                "factual_promotion": quality["factual_promotion"],
                "failure_reasons": quality["failure_reasons"],
                "passed": bool(passed),
            })
        finally:
            if agent is not None:
                try:
                    agent.close()
                except Exception:
                    pass
    return rows


class WorldAdapterProxy:
    _adapter_class = None

    @classmethod
    def load(cls, path):
        if cls._adapter_class is None:
            from substrate.world_adapter import WorldAdapter
            cls._adapter_class = WorldAdapter
        return cls._adapter_class.load(path)


def bind_adapter_class(adapter: Any) -> None:
    WorldAdapterProxy._adapter_class = type(adapter)


def role_summary(adapter: Any) -> dict:
    counts = _counts(adapter)
    bindings = []
    for node in adapter.s.nodes("LearnedInstructionConstruction"):
        if not adapter.s.has_node(node):
            continue
        attrs = adapter.s.node(node)["attrs"]
        if attrs.get("operation") != OPERATION:
            continue
        bindings.append({
            "id": _mid(node),
            "status": attrs.get("status"),
            "hypothesis_kind": attrs.get("hypothesis_kind"),
            "relation_role": attrs.get("relation_role"),
            "binding_role": attrs.get("binding_role"),
            "binding_pos": attrs.get("binding_pos"),
            "binding_source_rank": attrs.get("binding_source_rank"),
            "binding_scope_depth": attrs.get("binding_scope_depth"),
            "binding_cue_role": attrs.get("binding_cue_role"),
            "binding_cue_pos": attrs.get("binding_cue_pos"),
            "binding_cue_surface": attrs.get("binding_cue_surface"),
            "template_json": attrs.get("template_json"),
            "witness_json": attrs.get("witness_json"),
            "provenance": attrs.get("provenance"),
            "evaluator_id": attrs.get("evaluator_id"),
            "lesson_key": attrs.get("lesson_key"),
        })
    lessons = []
    for node in adapter.s.nodes("LessonCandidate"):
        if not adapter.s.has_node(node):
            continue
        attrs = adapter.s.node(node)["attrs"]
        if attrs.get("lesson_kind") != "local_role_binding":
            continue
        lessons.append({
            "id": _mid(node),
            "status": attrs.get("status"),
            "hypothesis_kind": attrs.get("hypothesis_kind"),
            "relation_role": attrs.get("relation_role"),
            "verdict": attrs.get("verdict"),
            "provenance": attrs.get("provenance"),
            "lesson_key": attrs.get("lesson_key"),
        })
    proposals = []
    for node in adapter.s.nodes(PROPOSAL_TYPE):
        if not adapter.s.has_node(node):
            continue
        attrs = adapter.s.node(node)["attrs"]
        proposals.append({
            "id": _mid(node),
            "status": attrs.get("status"),
            "hypothesis_kind": attrs.get("hypothesis_kind"),
            "relation_role": attrs.get("relation_role"),
            "binding_source_rank": attrs.get("binding_source_rank"),
            "binding_cue_surface": attrs.get("binding_cue_surface"),
            "template_json": attrs.get("template_json"),
            "witness_json": attrs.get("witness_json"),
            "lesson_key": attrs.get("lesson_key"),
            "provenance": attrs.get("provenance"),
        })
    gaps = []
    for node in adapter.s.nodes(GAP_TYPE):
        if not adapter.s.has_node(node):
            continue
        attrs = adapter.s.node(node)["attrs"]
        gaps.append({
            "id": _mid(node),
            "message_id": attrs.get("message_id"),
            "surface": attrs.get("surface"),
            "source_rank": attrs.get("source_rank"),
            "scope_depth": attrs.get("scope_depth"),
            "cue_surface": attrs.get("cue_surface"),
            "status": attrs.get("status"),
            "provenance": attrs.get("provenance"),
        })
    corrections = []
    for node in adapter.s.nodes(CORRECTION_TYPE):
        if not adapter.s.has_node(node):
            continue
        attrs = adapter.s.node(node)["attrs"]
        corrections.append({
            "id": _mid(node),
            "relation_role": attrs.get("relation_role"),
            "surface": attrs.get("surface"),
            "source_rank": attrs.get("source_rank"),
            "scope_depth": attrs.get("scope_depth"),
            "cue_surface": attrs.get("cue_surface"),
            "source_message_id": attrs.get("source_message_id"),
            "correction_message_id": attrs.get("correction_message_id"),
            "status": attrs.get("status"),
            "provenance": attrs.get("provenance"),
        })
    return {
        "counts": counts,
        "bindings": bindings,
        "lessons": lessons,
        "proposals": proposals,
        "gaps": gaps,
        "corrections": corrections,
    }


__all__ = [
    "EVALUATOR_ID", "OPERATION", "POLICY_TYPE", "STATEMENT_TYPE",
    "QUERY_TYPE", "SOURCE_TYPE", "CUE_TYPE", "TOKEN_TYPE", "GAP_TYPE",
    "CORRECTION_TYPE", "PROPOSAL_TYPE", "ROLE_TYPE", "observe_turn",
    "bounded_turn", "replay_role_lessons", "evaluate_role_cases",
    "role_summary", "bind_adapter_class",
]
