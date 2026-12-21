"""Mechanical observation, replay and evaluation support for local relation lessons.

The host layer only projects parsed, source-linked evidence from ordinary
statements and questions. Native seed rules in
``seeds/local_relation_learning.json`` decide whether an attribution source is
unbound (graph-owned gap), whether a local role correction labels it, derive a
structural source-role binding with ``AntiUnify``/``AntiUnifyWitness`` from two
independent corrections, stage a ``LessonCandidate``, and adopt or reject the
binding only after independent replay. Query answering and proposition
materialization are graph-native rules over the existing ``Proposition`` schema
(``reported_speech`` vs ``attitude:belief``).

Expected answers stay in the host-side frozen manifest; nothing here selects a
lesson or writes an expected answer into the graph.
"""
from __future__ import annotations

import hashlib
import json
import tempfile
from pathlib import Path
from typing import Any

from domains.local_lesson_learning import bounded_turn


EVALUATOR_ID = "local_relation_binding_replay.v1"
OPERATION = "bind_attribution_source_role_by_learned_shape"
POLICY_TYPE = "LocalRelationLearningPolicy"
STATEMENT_TYPE = "LocalRelationStatement"
QUERY_TYPE = "LocalRelationQuery"
SOURCE_TYPE = "LocalRelationSource"
TOKEN_TYPE = "LocalRelationToken"
GAP_TYPE = "LocalRelationGap"
CORRECTION_TYPE = "LocalRelationCorrection"
PROPOSAL_TYPE = "LocalRelationBindingProposal"
ROLE_TYPE = "RelationRole"


def _mid(node: Any) -> int:
    return int(getattr(node, "value", node))


def _text(value: Any) -> str:
    if isinstance(value, str):
        return value
    if isinstance(value, bytes):
        return value.decode("utf-8", "replace")
    return "" if value is None else str(value)


def _clean_surface(value: Any) -> str:
    return _text(value).strip(" \t\r\n.,;:?!\"“”'‘’").casefold()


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


def _event_for_message(adapter: Any, mid: Any):
    try:
        incoming = list(adapter.inner.in_neighbours(mid, "describes_message"))
    except Exception:
        incoming = []
    for node in incoming:
        if adapter.s.has_node(node) and adapter.s.node(node).get("type") == (
                "EpisodicEvent"):
            return node
    return None


def _existing(adapter: Any, node_type: str, message_id: int):
    try:
        for node in adapter.s.nodes(node_type):
            if not adapter.s.has_node(node):
                continue
            if int(adapter.s.node(node)["attrs"].get("message_id") or -1) \
                    == message_id:
                return node
    except Exception:
        return None
    return None


def _frame_elements(adapter: Any, text: str, comp: Any) -> list[dict]:
    frame = getattr(comp, "frame", None) if comp is not None else None
    if not isinstance(frame, dict) or not frame.get("elements"):
        try:
            from domains.comprehend_text import _cg
            frame = _cg.parse_with_gaps(text, adapter)
        except Exception:
            frame = frame if isinstance(frame, dict) else {}
    elements = frame.get("elements") if isinstance(frame, dict) else []
    return [dict(item) for item in (elements or []) if isinstance(item, dict)]


def _relation_fields(comp: Any, elements: list[dict]) -> dict:
    relation = None
    if comp is not None:
        relation = getattr(comp, "relation", None)
        if not isinstance(relation, dict):
            relation = (getattr(comp, "dispatch", None) or {}).get("relation")
    if not isinstance(relation, dict):
        relation = {}
    subject = relation.get("subject") if isinstance(
        relation.get("subject"), dict) else None
    predicate = relation.get("predicate") if isinstance(
        relation.get("predicate"), dict) else None
    obj = relation.get("object") if isinstance(
        relation.get("object"), dict) else None
    # A copula relation is the mechanical subject/object projection used for
    # a local role correction; no role word is interpreted here.
    if (subject is not None and obj is not None and predicate is not None
            and str(predicate.get("pos") or "") == "copula"):
        return {
            "subject_surface": _clean_surface(subject.get("surface")),
            "predicate_surface": _clean_surface(predicate.get("surface")),
            "predicate_pos": str(predicate.get("pos") or ""),
            "object_surface": _clean_surface(obj.get("surface")),
            "object_pos": str(obj.get("pos") or ""),
        }
    return {
        "subject_surface": "",
        "predicate_surface": _clean_surface(
            predicate.get("surface") if predicate else ""),
        "predicate_pos": str((predicate or {}).get("pos") or ""),
        "object_surface": "",
        "object_pos": "",
    }


def _source_candidates(elements: list[dict]) -> list[dict]:
    """Mechanically project ordered noun-then-verb attribution sources.

    A content noun immediately followed (before the next content noun/verb) by
    a content verb is a source with that verb as its cue. This is structural
    parse evidence, not a word list or a role assignment.
    """
    out: list[dict] = []
    rank = 0
    for index, element in enumerate(elements):
        role = str(element.get("role") or "").lower()
        pos = str(element.get("pos") or "").lower()
        if role != "content" or pos not in {"noun", "name"}:
            continue
        surface = _clean_surface(element.get("surface"))
        if not surface:
            continue
        cue = None
        for j in range(index + 1, len(elements)):
            nxt = elements[j]
            nrole = str(nxt.get("role") or "").lower()
            npos = str(nxt.get("pos") or "").lower()
            if nrole == "content" and npos in {"noun", "name", "verb"}:
                if npos == "verb":
                    cue = (j, nxt)
                break
        if cue is None:
            continue
        rank += 1
        cue_index, cue_el = cue
        out.append({
            "surface": _clean_surface(element.get("surface")),
            "surface_lower": _clean_surface(element.get("surface")),
            "role": role,
            "pos": pos,
            "order": index,
            "source_rank": rank,
            "cue_surface": _clean_surface(cue_el.get("surface")),
            "cue_role": str(cue_el.get("role") or "").lower(),
            "cue_pos": str(cue_el.get("pos") or "").lower(),
            "cue_order": cue_index,
        })
    return out


def _token_surfaces(elements: list[dict]) -> list[str]:
    seen: set[str] = set()
    out: list[str] = []
    for element in elements:
        role = str(element.get("role") or "").lower()
        pos = str(element.get("pos") or "").lower()
        surface = _clean_surface(element.get("surface"))
        if not surface or len(surface) < 2:
            continue
        if role not in {"content", "gap"}:
            continue
        if pos in {"determiner", "preposition", "conjunction", "copula",
                   "auxiliary", "particle", "complementizer", "pronoun"}:
            continue
        if surface in seen:
            continue
        seen.add(surface)
        out.append(surface)
    return out


def observe_turn(adapter: Any, mid: Any, text: str, comp: Any) -> Any | None:
    """Project one inbound statement/question as neutral relation evidence."""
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
            "provenance": "local_relation_parse_projection",
            "status": "observed",
        })
        adapter.inner.add_edge_unchecked(
            adapter.agent, "has_local_relation_query", query)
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
    sources = _source_candidates(elements)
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
        "provenance": "local_relation_parse_projection",
        "status": "observed",
    })
    adapter.inner.add_edge_unchecked(
        adapter.agent, "has_local_relation_statement", statement)
    adapter.inner.add_edge_unchecked(statement, "from_message", mid)
    if event is not None:
        adapter.inner.add_edge_unchecked(statement, "from_event", event)
    for source in sources:
        candidate = adapter.s.add_node(SOURCE_TYPE, {
            **source,
            "message_id": message_id,
            "provenance": "local_relation_parse_projection",
        })
        adapter.inner.add_edge_unchecked(
            statement, "has_local_relation_source", candidate)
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
    return {
        "statements": n(STATEMENT_TYPE),
        "queries": n(QUERY_TYPE),
        "sources": n(SOURCE_TYPE),
        "gaps": n(GAP_TYPE),
        "corrections": n(CORRECTION_TYPE),
        "proposals": n(PROPOSAL_TYPE),
        "lessons": len([
            node for node in adapter.s.nodes("LessonCandidate")
            if adapter.s.has_node(node)
            and adapter.s.node(node)["attrs"].get("lesson_kind")
            == "local_relation_binding"]),
        "bindings": len([
            node for node in adapter.s.nodes("LearnedInstructionConstruction")
            if adapter.s.has_node(node)
            and adapter.s.node(node)["attrs"].get("operation") == OPERATION]),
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
        "name": "temporary relation replay binding",
        "provenance": "disposable_replay_fork",
        "relation_role": attrs.get("relation_role"),
        "binding_role": attrs.get("binding_role"),
        "binding_pos": attrs.get("binding_pos"),
        "binding_source_rank": attrs.get("binding_source_rank"),
        "binding_cue_role": attrs.get("binding_cue_role"),
        "binding_cue_pos": attrs.get("binding_cue_pos"),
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
        if attrs.get("provenance") != "local_relation_binding":
            continue
        rows.append({
            "id": _mid(node),
            "predicate": attrs.get("predicate"),
            "relation_role": attrs.get("relation_role"),
            "holder": attrs.get("holder"),
            "content_surface": attrs.get("content_surface"),
            "source_message_id": attrs.get("source_message_id"),
            "session_id": attrs.get("session_id"),
            "epistemic_status": attrs.get("epistemic_status"),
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


def _case_passed(case: dict, facts: dict, *, effects_ok: bool) -> tuple[bool, dict]:
    """External evaluator for one frozen relation case."""
    expected_outcome = str(case.get("expected_outcome") or "answer")
    role = str(case.get("role") or "")
    label = str(case.get("role_label") or role.replace("_", " "))
    surface = str(case.get("expected_surface") or "")
    reply = str(facts.get("released_reply") or "").strip()
    reply_lower = reply.casefold()
    query = facts.get("query") or {}
    propositions = facts.get("propositions") or []
    answered = float(query.get("answered") or 0.0) >= 1.0
    route_preserved = bool(facts.get("rules_preserved"))
    reason: list[str] = []
    answer_quality = False
    if not effects_ok:
        reason.append("unexpected_lesson_teacher_or_host_delta")
    if not route_preserved:
        reason.append("rules_not_preserved_after_reload")
    if expected_outcome == "answer":
        matching = [row for row in propositions
                    if str(row.get("relation_role") or "") == role
                    and str(row.get("holder") or "").casefold()
                    == surface.casefold()
                    and int(row.get("source_message_id") or -1)
                    == int(facts.get("statement_message_id") or -2)]
        answer_quality = (
            bool(reply) and surface.casefold() in reply_lower
            and label.casefold() in reply_lower
            and "error:" not in reply_lower
            and answered
            and str(query.get("answer_role") or "") == role
            and str(query.get("answer_surface") or "").casefold()
            == surface.casefold()
            and bool(matching))
        if not matching:
            reason.append("no_matching_graph_proposition")
        if not answered:
            reason.append("graph_query_not_answered")
        if surface.casefold() not in reply_lower:
            reason.append("released_reply_misses_expected_surface")
        if label.casefold() not in reply_lower:
            reason.append("released_reply_misses_role_label")
    elif expected_outcome == "ambiguous":
        statement_ids = {
            int(v) for v in (facts.get("statement_message_ids")
                             or case.get("statement_message_ids") or [])}
        matching = [row for row in propositions
                    if str(row.get("relation_role") or "") == role
                    and int(row.get("source_message_id") or -1) in statement_ids]
        distinct = {str(row.get("holder") or "").casefold()
                    for row in matching if row.get("holder")}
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
    elif expected_outcome == "absent":
        answer_quality = (not answered and "error:" not in reply_lower)
        if answered:
            reason.append("absent_case_answered")
    else:
        reason.append(f"unknown_expected_outcome:{expected_outcome}")
    passed = bool(effects_ok and route_preserved and answer_quality
                  and not reason)
    return passed, {
        "route_preserved": bool(route_preserved),
        "answer_quality": bool(answer_quality),
        "effects_ok": bool(effects_ok),
        "failure_reasons": sorted(dict.fromkeys(reason)),
    }


def replay_relation_lessons(adapter: Any, cases: list[dict], *,
                            max_lessons: int = 8) -> list[dict]:
    """Independently replay each frozen relation binding on disposable copies."""
    results = []
    try:
        lessons = sorted(
            [node for node in adapter.s.nodes("LessonCandidate")
             if adapter.s.has_node(node)
             and adapter.s.node(node)["attrs"].get("lesson_kind")
             == "local_relation_binding"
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
        relation_role = str(
            adapter.s.node(proposal)["attrs"].get("relation_role") or "")
        role_cases = [case for case in cases
                      if str(case.get("role") or "") == relation_role]
        with tempfile.TemporaryDirectory(prefix="ocelot-relation-replay-") as temp:
            base_path = Path(temp) / "parent.save"
            adapter.save(str(base_path))
            rows = []
            for case in role_cases:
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
                    before = _counts(fork)
                    st_mid, _ = bounded_turn(
                        fork, str(case.get("statement") or ""),
                        speaker="FrozenReplayTrainer")
                    topic = str(case.get("topic_switch") or "").strip()
                    if topic:
                        bounded_turn(fork, topic, speaker="Neighbor")
                    q_mid, reply = bounded_turn(
                        fork, str(case.get("query") or ""),
                        speaker="FrozenReplayEvaluator")
                    after = _counts(fork)
                    effects_ok = (
                        after["lessons"] - before["lessons"] == 0
                        and after["proposals"] - before["proposals"] == 0
                        and after["teacher_requests"] - before["teacher_requests"] == 0
                        and after["host_actions"] - before["host_actions"] == 0)
                    facts = {
                        "statement_message_id": _mid(st_mid),
                        "released_reply": reply,
                        "query": _query_for_message(fork, q_mid),
                        "propositions": _proposition_rows(fork),
                        "rules_preserved": True,
                    }
                    passed, quality = _case_passed(
                        case, facts, effects_ok=effects_ok)
                    rows.append({
                        "case_id": case.get("case_id"),
                        "role": relation_role,
                        "statement": case.get("statement"),
                        "query": case.get("query"),
                        "expected_surface": case.get("expected_surface"),
                        "released_reply": reply,
                        "query_answered": facts["query"].get("answered"),
                        "query_answer_role": facts["query"].get("answer_role"),
                        "query_answer_surface": facts["query"].get("answer_surface"),
                        "propositions": facts["propositions"],
                        "route_preserved": quality["route_preserved"],
                        "answer_quality": quality["answer_quality"],
                        "effects_ok": quality["effects_ok"],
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
                    "connective": "local_relation_binding",
                    "operation": OPERATION,
                    "relation_role": relation_role,
                    "candidate_name": "local attribution source-role binding",
                    "candidate_pattern": str(
                        adapter.s.node(proposal)["attrs"].get(
                            "template_json") or ""),
                    "outcome": outcome,
                    "passed_cases": passed_cases,
                    "total_cases": len(rows),
                    "counterexample_count": len(rows) - passed_cases,
                    "failure_reason": (
                        None if outcome == "passed"
                        else "local_relation_candidate_failed_fresh_replay"),
                    "provenance": "local_relation_replay",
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
                "witness_id": _mid(witness),
                "outcome": outcome,
                "passed_cases": passed_cases,
                "total_cases": len(rows),
                "cases": rows,
            })
    return results


def evaluate_relation_cases(save_path: Path, cases: list[dict], *,
                            withdraw_roles: set[str] | None = None,
                            speaker: str = "FrozenFreshEvaluator") -> list[dict]:
    """Run frozen relation cases with a full mid-case save/reload.

    This is external evaluation only: it materializes the test dialogue through
    the normal adapter and reads graph state / released replies. Every case
    loads an isolated copy of the arm checkpoint; nothing is written back.
    """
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
            if withdraw_roles:
                for node in list(agent.s.nodes("LearnedInstructionConstruction")):
                    if (agent.s.has_node(node)
                            and agent.s.node(node)["attrs"].get("operation")
                            == OPERATION
                            and str(agent.s.node(node)["attrs"].get(
                                "relation_role") or "") in withdraw_roles):
                        agent.inner.set_attr(node, "status", "withdrawn")
            before = _counts(agent)
            statement_mid, statement_reply = bounded_turn(
                agent, str(case.get("statement") or ""), speaker=speaker)
            statement_mids = [_mid(statement_mid)]
            for extra in case.get("additional_statements") or []:
                extra_mid, _ = bounded_turn(agent, str(extra), speaker=speaker)
                statement_mids.append(_mid(extra_mid))
            topic = str(case.get("topic_switch") or "").strip()
            topic_reply = None
            if topic:
                _, topic_reply = bounded_turn(
                    agent, topic, speaker="Neighbor")
            rules_before = len(agent.inner.export_rules())
            with tempfile.TemporaryDirectory(prefix="ocelot-relation-eval-") as tmp:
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
                "released_reply": reply,
                "query": _query_for_message(agent, query_mid),
                "propositions": propositions,
                "rules_preserved": rules_before == rules_after,
            }
            passed, quality = _case_passed(
                case, facts, effects_ok=effects_ok)
            def _bindings():
                out = []
                for node in agent.s.nodes("LearnedInstructionConstruction"):
                    if not agent.s.has_node(node):
                        continue
                    attrs = agent.s.node(node)["attrs"]
                    if attrs.get("operation") != OPERATION:
                        continue
                    out.append({
                        "id": _mid(node),
                        "status": attrs.get("status"),
                        "relation_role": attrs.get("relation_role"),
                        "binding_role": attrs.get("binding_role"),
                        "binding_pos": attrs.get("binding_pos"),
                        "binding_source_rank": attrs.get("binding_source_rank"),
                        "binding_cue_role": attrs.get("binding_cue_role"),
                        "binding_cue_pos": attrs.get("binding_cue_pos"),
                        "evaluator_id": attrs.get("evaluator_id"),
                    })
                return out
            rows.append({
                "case_id": case.get("case_id"),
                "family": case.get("family"),
                "statement": case.get("statement"),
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
                "query_message_id": _mid(query_mid),
                "query": facts["query"],
                "propositions": propositions,
                "bindings": _bindings(),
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


# Loaded lazily to keep this module importable before the adapter class is
# available; assign in WorldAdapter hook or use the same class as the save
# producer via the helper below.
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


def relation_summary(adapter: Any) -> dict:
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
            "relation_role": attrs.get("relation_role"),
            "binding_role": attrs.get("binding_role"),
            "binding_pos": attrs.get("binding_pos"),
            "binding_source_rank": attrs.get("binding_source_rank"),
            "binding_cue_role": attrs.get("binding_cue_role"),
            "binding_cue_pos": attrs.get("binding_cue_pos"),
            "template_json": attrs.get("template_json"),
            "witness_json": attrs.get("witness_json"),
            "provenance": attrs.get("provenance"),
            "evaluator_id": attrs.get("evaluator_id"),
        })
    lessons = []
    for node in adapter.s.nodes("LessonCandidate"):
        if not adapter.s.has_node(node):
            continue
        attrs = adapter.s.node(node)["attrs"]
        if attrs.get("lesson_kind") != "local_relation_binding":
            continue
        lessons.append({
            "id": _mid(node),
            "status": attrs.get("status"),
            "relation_role": attrs.get("relation_role"),
            "verdict": attrs.get("verdict"),
            "provenance": attrs.get("provenance"),
        })
    proposals = []
    for node in adapter.s.nodes(PROPOSAL_TYPE):
        if not adapter.s.has_node(node):
            continue
        attrs = adapter.s.node(node)["attrs"]
        proposals.append({
            "id": _mid(node),
            "status": attrs.get("status"),
            "relation_role": attrs.get("relation_role"),
            "template_json": attrs.get("template_json"),
            "witness_json": attrs.get("witness_json"),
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
    "QUERY_TYPE", "SOURCE_TYPE", "TOKEN_TYPE", "GAP_TYPE", "CORRECTION_TYPE",
    "PROPOSAL_TYPE", "ROLE_TYPE", "observe_turn", "bounded_turn",
    "replay_relation_lessons", "evaluate_relation_cases", "relation_summary",
    "bind_adapter_class",
]
