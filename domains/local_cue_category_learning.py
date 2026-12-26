"""Mechanical projection, replay and evaluation for local cue-category lessons.

The host layer only projects parsed attribution sources with their cue surfaces,
claim content and structural qualifiers (negation/modality/uncertainty), and
independently observed outcome events.  Native seed rules in
``seeds/local_cue_category_learning.json`` mint graph-owned gaps, match an
observable outcome to the source occurrence it observes, propose a reusable
cue->category binding via AntiUnify/AntiUnifyWitness from two independent
outcome episodes, independently replay and adopt it, derive contextual
category links for unseen cues from observed relational structure, materialize
existing-schema Proposition evidence preserving qualifiers, and answer
session-scoped queries or release qualified/ambiguous clarifications.

No lesson, role, lexical mapping or expected answer is selected here.  The
independent replay helper executes a frozen candidate in disposable
file-isolated copies; expected labels stay in the host-side frozen manifest.
"""
from __future__ import annotations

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
    _text,
    _token_surfaces,
)
from domains.local_role_scope_learning import _scope_sources


EVALUATOR_ID = "local_cue_category_binding_replay.v1"
OPERATION = "bind_attribution_cue_category"
ROLE_OPERATION = "bind_attribution_source_role_by_cue_scope_shape"
POLICY_TYPE = "LocalCueCategoryPolicy"
STATEMENT_TYPE = "LocalCueStatement"
SOURCE_TYPE = "LocalCueSource"
CUE_TYPE = "LocalCueCue"
TOKEN_TYPE = "LocalCueToken"
QUERY_TYPE = "LocalCueQuery"
OUTCOME_TYPE = "LocalCueOutcome"
OBSERVED_TYPE = "LocalCueObservedRole"
PROPOSAL_TYPE = "LocalCueCategoryProposal"
LINK_TYPE = "LocalCueAttributionLink"
GAP_TYPE = "LocalCueGap"
ROLE_TYPE = "CueRoleCategory"

_EXCLUDED_CLAIM_POS = {
    "determiner", "preposition", "conjunction", "copula", "auxiliary",
    "negation", "particle", "complementizer", "pronoun",
}
_ALLOWED_EPISTEMICS = {"attributed_not_verified",
                       "attributed_qualified_unverified"}
_COMMITMENT_BY_ROLE = {
    "reporter": "public_report",
    "belief_holder": "private_belief",
}


def _mid(node: Any) -> int:
    return int(getattr(node, "value", node))


def _norm_claim(value: Any) -> str:
    tokens = []
    for piece in str(value or "").split():
        cleaned = piece.strip(" \t\r\n.,;:?!\"'“”‘’")
        if cleaned:
            tokens.append(cleaned.casefold())
    return " ".join(tokens)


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


def _surface_tokens(elements: list[dict], start: int) -> list[str]:
    out: list[str] = []
    for element in elements[start:]:
        role = str(element.get("role") or "").lower()
        pos = str(element.get("pos") or "").lower()
        if role not in {"content", "gap"} or pos in _EXCLUDED_CLAIM_POS:
            continue
        surface = _clean_surface(element.get("surface"))
        if surface:
            out.append(surface)
    return out


def _pre_markers(elements: list[dict], noun_index: int,
                 cue_index: int) -> dict:
    pre = elements[noun_index + 1:cue_index] if noun_index >= 0 else []
    negations = [e for e in pre
                 if str(e.get("pos") or "").lower() == "negation"]
    negation_surface = " ".join(
        cleaned for cleaned in (
            _clean_surface(e.get("surface")) for e in negations) if cleaned)
    auxiliaries = [e for e in pre
                   if str(e.get("pos") or "").lower() in {
                       "auxiliary", "modal"}]
    if negation_surface:
        auxiliaries = [
            e for e in auxiliaries
            if _clean_surface(e.get("surface")) not in {"do", "does", "did"}]
    modality_surface = " ".join(
        cleaned for cleaned in (
            _clean_surface(e.get("surface")) for e in auxiliaries) if cleaned)
    qualifiers = [e for e in pre
                  if str(e.get("pos") or "").lower() == "adv"]
    qualifier_surface = " ".join(
        cleaned for cleaned in (
            _clean_surface(e.get("surface")) for e in qualifiers) if cleaned)
    return {
        "polarity": "negative" if negation_surface else "positive",
        "negation_surface": negation_surface,
        "modality_surface": modality_surface,
        "qualifier_surface": qualifier_surface,
    }


def _claim_markers(elements: list[dict], cue_index: int) -> dict:
    post = elements[cue_index + 1:]
    negations = [e for e in post
                 if str(e.get("pos") or "").lower() == "negation"]
    negation_surface = " ".join(
        cleaned for cleaned in (
            _clean_surface(e.get("surface")) for e in negations) if cleaned)
    claim = " ".join(_surface_tokens(elements, cue_index + 1))
    return {
        "claim_content_lower": claim,
        "claim_content_surface": claim,
        "claim_polarity": "negative" if negation_surface else "positive",
        "claim_negation_surface": negation_surface,
    }


def _project_sources(elements: list[dict]) -> list[dict]:
    rows: list[dict] = []
    for source in _scope_sources(elements):
        noun_index = int(source.get("order") if source.get("order")
                         is not None else -1)
        cue_index = int(source.get("cue_order")
                        if source.get("cue_order") is not None else -1)
        pre = _pre_markers(elements, noun_index, cue_index)
        claim = _claim_markers(elements, cue_index)
        cue_surface = _clean_surface(source.get("cue_surface"))
        rows.append({
            "surface": _clean_surface(source.get("surface")),
            "surface_lower": _clean_surface(source.get("surface")),
            "role": str(source.get("role") or ""),
            "pos": str(source.get("pos") or ""),
            "order": int(source.get("order") or 0),
            "source_rank": int(source.get("source_rank") or 0),
            "scope_depth": int(source.get("scope_depth") or 0),
            "scope_parent_rank": int(source.get("scope_parent_rank") or 0),
            "cue_surface": cue_surface,
            "cue_surface_lower": cue_surface,
            "cue_role": str(source.get("cue_role") or ""),
            "cue_pos": str(source.get("cue_pos") or ""),
            "cue_order": int(source.get("cue_order") or 0),
            "cue_polarity": pre["polarity"],
            "cue_negation_surface": pre["negation_surface"],
            "cue_modality_surface": pre["modality_surface"],
            "cue_qualifier_surface": pre["qualifier_surface"],
            "claim_content_lower": claim["claim_content_lower"],
            "claim_content_surface": claim["claim_content_surface"],
            "claim_polarity": claim["claim_polarity"],
            "claim_negation_surface": claim["claim_negation_surface"],
        })
    return rows


def observe_turn(adapter: Any, mid: Any, text: str, comp: Any) -> Any | None:
    """Project one inbound statement/question as neutral cue/category evidence."""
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
    message_text = _text(text)
    elements = _frame_elements(adapter, message_text, comp)
    tokens = _token_surfaces(elements)
    session_id = str(
        adapter.s.node(adapter.agent)["attrs"].get(
            "active_persistent_conversation_id") or "default")
    event = _event_for_message(adapter, mid)
    if kind == "question":
        if _existing(adapter, QUERY_TYPE, message_id) is not None:
            return None
        query = adapter.s.add_node(QUERY_TYPE, {
            "message_id": message_id,
            "utterance": message_text,
            "session_id": session_id,
            "provenance": "local_cue_parse_projection",
            "status": "observed",
        })
        adapter.inner.add_edge_unchecked(
            adapter.agent, "has_local_cue_query", query)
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
    if _existing(adapter, STATEMENT_TYPE, message_id) is not None:
        return None
    sources = _project_sources(elements)
    claim = None
    if sources:
        claim = sources[0]
    statement = adapter.s.add_node(STATEMENT_TYPE, {
        "message_id": message_id,
        "utterance": message_text,
        "utterance_lower": " ".join(message_text.casefold().split()),
        "session_id": session_id,
        "claim_content_lower": (
            str(claim.get("claim_content_lower") or "") if claim else ""),
        "claim_content_surface": (
            str(claim.get("claim_content_surface") or "") if claim else ""),
        "claim_polarity": (
            str(claim.get("claim_polarity") or "positive")
            if claim else "positive"),
        "source_count": len(sources),
        "provenance": "local_cue_parse_projection",
        "status": "observed",
    })
    adapter.inner.add_edge_unchecked(
        adapter.agent, "has_local_cue_statement", statement)
    adapter.inner.add_edge_unchecked(statement, "from_message", mid)
    if event is not None:
        adapter.inner.add_edge_unchecked(statement, "from_event", event)
    previous = None
    for source in sources:
        node = adapter.s.add_node(SOURCE_TYPE, {
            **source,
            "message_id": message_id,
            "session_id": session_id,
            "provenance": "local_cue_parse_projection",
        })
        adapter.inner.add_edge_unchecked(
            statement, "has_local_cue_source", node)
        cue = adapter.s.add_node(CUE_TYPE, {
            "surface": source["cue_surface"],
            "surface_lower": source["cue_surface_lower"],
            "cue_pos": source["cue_pos"],
            "cue_role": source["cue_role"],
            "source_rank": source["source_rank"],
            "scope_depth": source["scope_depth"],
            "cue_order": source["cue_order"],
            "message_id": message_id,
            "provenance": "local_cue_parse_projection",
        })
        adapter.inner.add_edge_unchecked(
            node, "has_attribution_cue", cue)
        if previous is not None:
            adapter.inner.add_edge_unchecked(
                previous, "scopes_over", node)
        previous = node
    for surface in tokens:
        token = adapter.s.add_node(TOKEN_TYPE, {
            "surface_lower": surface,
            "message_id": message_id,
            "source": "statement_token",
        })
        adapter.inner.add_edge_unchecked(
            statement, "has_relation_token", token)
    return statement


def observe_outcome(adapter: Any, *, event_id: Any, outcome_kind: str,
                    actor_surface: str, claim_content: str,
                    session_id: str,
                    source_message_id: Any | None = None) -> Any | None:
    """Mechanically record one independent observable outcome event.

    The event carries the observable action kind, actor and claim content; it
    never carries a role name or expected answer.  The seed's CueRoleCategory
    node joins observed outcome_kind -> attribution role in native rules.
    """
    policy, policy_attrs = _policy(adapter)
    if policy is None:
        return None
    if float(policy_attrs.get("observe", 0.0) or 0.0) < 1.0:
        return None
    event_key = str(event_id)
    try:
        for node in adapter.s.nodes(OUTCOME_TYPE):
            if not adapter.s.has_node(node):
                continue
            if str(adapter.s.node(node)["attrs"].get("event_id")) == event_key:
                return node
    except Exception:
        pass
    outcome = adapter.s.add_node(OUTCOME_TYPE, {
        "event_id": event_key,
        "outcome_kind": str(outcome_kind),
        "actor_surface": str(actor_surface),
        "actor_surface_lower": _clean_surface(actor_surface),
        "claim_content_lower": _norm_claim(claim_content),
        "session_id": str(session_id),
        "observed_basis": "independent_event",
        "status": "observed",
        "provenance": "observable_outcome_event",
    })
    adapter.inner.add_edge_unchecked(
        adapter.agent, "has_local_cue_outcome", outcome)
    if source_message_id is not None:
        try:
            if adapter.s.has_node(source_message_id):
                adapter.inner.add_edge_unchecked(
                    outcome, "from_message", source_message_id)
        except Exception:
            pass
    return outcome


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
        "outcomes": n(OUTCOME_TYPE),
        "observed_roles": n(OBSERVED_TYPE),
        "proposals": n(PROPOSAL_TYPE),
        "lessons": op_count(
            "LessonCandidate",
            lambda a: a.get("lesson_kind") == "local_cue_category_binding"),
        "bindings": op_count(
            "LearnedInstructionConstruction",
            lambda a: a.get("operation") == OPERATION),
        "role_bindings": op_count(
            "LearnedInstructionConstruction",
            lambda a: a.get("operation") == ROLE_OPERATION),
        "links": n(LINK_TYPE),
        "propositions": op_count(
            "Proposition",
            lambda a: a.get("provenance") == "local_cue_category_binding"),
        "teacher_requests": n("TeacherRequest"),
        "teacher_evidence": n("TeacherEvidence"),
        "host_actions": n("HostAction"),
    }


def _proposition_rows(adapter: Any) -> list[dict]:
    rows = []
    for node in adapter.s.nodes("Proposition"):
        if not adapter.s.has_node(node):
            continue
        attrs = adapter.s.node(node)["attrs"]
        if attrs.get("provenance") != "local_cue_category_binding":
            continue
        from_statements = list(adapter.inner.neighbours(
            node, "from_statement"))
        source_messages = list(adapter.inner.neighbours(
            node, "supported_by_source_message"))
        binding_edges = list(adapter.inner.neighbours(
            node, "produced_by_binding")) + list(
            adapter.inner.neighbours(node, "produced_by_structure_link"))
        category_edges = list(adapter.inner.neighbours(
            node, "materialized_as_category"))
        rows.append({
            "id": _mid(node),
            "predicate": attrs.get("predicate"),
            "relation_role": attrs.get("relation_role"),
            "holder": attrs.get("holder"),
            "content_surface": attrs.get("content_surface"),
            "claim_content_lower": attrs.get("claim_content_lower"),
            "source_message_id": attrs.get("source_message_id"),
            "session_id": attrs.get("session_id"),
            "epistemic_status": attrs.get("epistemic_status"),
            "frame_kind": attrs.get("frame_kind"),
            "binding_basis": attrs.get("binding_basis"),
            "source_surface": attrs.get("source_surface"),
            "source_rank": attrs.get("source_rank"),
            "scope_depth": attrs.get("scope_depth"),
            "cue_surface": attrs.get("cue_surface"),
            "cue_polarity": attrs.get("cue_polarity"),
            "cue_negation_surface": attrs.get("cue_negation_surface"),
            "cue_modality_surface": attrs.get("cue_modality_surface"),
            "cue_qualifier_surface": attrs.get("cue_qualifier_surface"),
            "claim_polarity": attrs.get("claim_polarity"),
            "claim_negation_surface": attrs.get("claim_negation_surface"),
            "commitment": attrs.get("commitment"),
            "binding_lesson_key": attrs.get("binding_lesson_key"),
            "linked_from_statement": bool(from_statements),
            "linked_source_message": bool(source_messages),
            "linked_binding": bool(binding_edges),
            "linked_category": bool(category_edges),
            "linked_provenance": bool(
                from_statements and source_messages and category_edges),
        })
    return rows


def _source_rows(adapter: Any) -> list[dict]:
    rows = []
    for node in adapter.s.nodes(SOURCE_TYPE):
        if not adapter.s.has_node(node):
            continue
        attrs = adapter.s.node(node)["attrs"]
        rows.append({
            "id": _mid(node),
            "message_id": attrs.get("message_id"),
            "session_id": attrs.get("session_id"),
            "surface_lower": attrs.get("surface_lower"),
            "source_rank": attrs.get("source_rank"),
            "scope_depth": attrs.get("scope_depth"),
            "cue_surface_lower": attrs.get("cue_surface_lower"),
            "cue_polarity": attrs.get("cue_polarity"),
            "cue_negation_surface": attrs.get("cue_negation_surface"),
            "cue_modality_surface": attrs.get("cue_modality_surface"),
            "cue_qualifier_surface": attrs.get("cue_qualifier_surface"),
            "claim_content_lower": attrs.get("claim_content_lower"),
            "claim_polarity": attrs.get("claim_polarity"),
            "claim_negation_surface": attrs.get("claim_negation_surface"),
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
            "qualified": attrs.get("cue_query_qualified"),
        })
    return rows


def _query_for_message(adapter: Any, mid: Any) -> dict:
    message_id = _mid(mid)
    for row in _query_rows(adapter):
        try:
            if int(row.get("message_id") or -1) == message_id:
                return row
        except (TypeError, ValueError):
            continue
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
    expected = str(case.get("expected_outcome") or "answer")
    role = str(case.get("role") or "")
    label = str(case.get("role_label")
                 or role.replace("belief_", "").replace("_", " "))
    surface = str(case.get("expected_surface") or "")
    reply = str(facts.get("released_reply") or "").strip()
    reply_lower = reply.casefold()
    query = facts.get("query") or {}
    propositions = facts.get("propositions") or []
    sources = facts.get("sources") or []
    answered = float(query.get("answered") or 0.0) >= 1.0
    route_preserved = bool(facts.get("rules_preserved"))
    reply_prop_ids = {int(v) for v in (facts.get("reply_proposition_ids")
                                       or [])}
    stmt_ids = {int(v) for v in (facts.get("statement_message_ids") or [])}
    stmt_props = [row for row in propositions
                  if int(row.get("source_message_id") or -1) in stmt_ids]
    role_props = [row for row in stmt_props
                  if str(row.get("relation_role") or "") == role]
    positive_props = [row for row in role_props
                      if str(row.get("epistemic_status") or "")
                      == "attributed_not_verified"]
    qualified_props = [row for row in role_props
                       if str(row.get("epistemic_status") or "")
                       == "attributed_qualified_unverified"]
    factual_promotion = any(
        str(row.get("epistemic_status") or "") not in _ALLOWED_EPISTEMICS
        for row in propositions)
    reasons: list[str] = []
    answer_quality = False
    evidence_ok = True
    source_flags_preserved = True
    if not effects_ok:
        reasons.append("unexpected_lesson_teacher_or_host_delta")
    if not route_preserved:
        reasons.append("rules_not_preserved_after_reload")
    if factual_promotion:
        reasons.append("unsupported_factual_promotion")

    def _flag_ok(row: dict, *, cue: bool = True) -> bool:
        ok = True
        if cue:
            if "expected_polarity" in case and \
                    str(row.get("cue_polarity") or "") != str(
                        case.get("expected_polarity")):
                ok = False
            if "expected_modality" in case and \
                    str(row.get("cue_modality_surface") or "") != str(
                        case.get("expected_modality")):
                ok = False
            if "expected_qualifier" in case and \
                    str(row.get("cue_qualifier_surface") or "") != str(
                        case.get("expected_qualifier")):
                ok = False
        if "expected_claim_polarity" in case and \
                str(row.get("claim_polarity") or "") != str(
                    case.get("expected_claim_polarity")):
            ok = False
        if "expected_scope_depth" in case and \
                row.get("scope_depth") is not None and \
                int(row.get("scope_depth")) != int(
                    case.get("expected_scope_depth")):
            ok = False
        return ok

    if expected == "answer":
        matching = [row for row in positive_props
                    if str(row.get("holder") or "").casefold()
                    == surface.casefold()
                    and row.get("linked_provenance")]
        linked_reply = [row for row in matching
                        if int(row.get("id") or -1) in reply_prop_ids]
        expected_commitment = _COMMITMENT_BY_ROLE.get(role)
        flags_ok = all(_flag_ok(row) for row in matching) if matching else True
        commitment_ok = all(
            str(row.get("commitment") or "") == expected_commitment
            for row in matching) if matching else True
        answer_quality = bool(
            reply and surface.casefold() in reply_lower
            and label.casefold() in reply_lower
            and "error:" not in reply_lower
            and answered
            and str(query.get("answer_role") or "") == role
            and str(query.get("answer_surface") or "").casefold()
            == surface.casefold()
            and bool(matching) and bool(linked_reply)
            and flags_ok and commitment_ok)
        if not matching:
            reasons.append("no_matching_plain_proposition")
        if matching and not linked_reply:
            reasons.append("released_reply_not_linked_to_proposition")
        if not answered:
            reasons.append("query_not_answered")
        if surface.casefold() not in reply_lower:
            reasons.append("released_reply_misses_expected_surface")
        if label.casefold() not in reply_lower:
            reasons.append("released_reply_misses_role_label")
        if matching and not flags_ok:
            reasons.append("proposition_qualifiers_not_preserved")
        if matching and not commitment_ok:
            reasons.append("proposition_commitment_not_preserved")
        if "expected_scope_depth" in case and matching and not any(
                row.get("scope_depth") is not None
                and int(row.get("scope_depth"))
                == int(case.get("expected_scope_depth"))
                for row in matching):
            reasons.append("proposition_scope_depth_mismatch")
    elif expected == "absent_role":
        answer_quality = (not answered and not positive_props
                          and "error:" not in reply_lower)
        if answered:
            reasons.append("absent_role_query_answered")
        if positive_props:
            reasons.append("role_proposition_without_attribution")
    elif expected == "absent":
        # Query-level abstention: a proposition for the statement may exist
        # (e.g. unmatched topic or cross-session query); only the release of
        # an answer for this query is forbidden.
        answer_quality = not answered and "error:" not in reply_lower
        if answered:
            reasons.append("absent_query_answered")
    elif expected == "ambiguous":
        distinct = {str(row.get("holder") or "").casefold()
                    for row in positive_props if row.get("holder")}
        clarification = (
            not answered
            and ("?" in reply or "which" in reply_lower)
            and any(word in reply_lower for word in (
                "multiple", "which", "clarify", "ambiguous"))
            and len(distinct) >= 2)
        answer_quality = clarification
        if len(distinct) < 2:
            reasons.append("ambiguous_propositions_not_retained")
        if answered:
            reasons.append("ambiguous_query_silently_answered")
        if not clarification:
            reasons.append("ambiguous_query_not_clarified")
    elif expected == "qualified":
        answer_quality = (not answered and not positive_props
                          and "error:" not in reply_lower)
        if qualified_props and reply and "qualified" not in reply_lower \
                and "cannot confirm" not in reply_lower:
            reasons.append("qualified_reply_missing_qualification")
        if case.get("require_qualified_reply") and not qualified_props:
            reasons.append("qualified_proposition_evidence_missing")
        if answered:
            reasons.append("qualified_query_answered_categorically")
        if positive_props:
            reasons.append("qualified_attribution_promoted_to_plain")
        for row in qualified_props:
            if not _flag_ok(row):
                evidence_ok = False
                reasons.append("qualified_proposition_flags_not_preserved")
        if case.get("require_source_flags"):
            wanted = {
                "cue_polarity": str(case.get("expected_polarity", "positive")),
                "cue_modality_surface": str(case.get("expected_modality", "")),
                "cue_qualifier_surface": str(
                    case.get("expected_qualifier", "")),
            }
            matching_sources = [
                row for row in sources
                if int(row.get("message_id") or -1) in stmt_ids
                and str(row.get("cue_polarity") or "")
                == wanted["cue_polarity"]
                and str(row.get("cue_modality_surface") or "")
                == wanted["cue_modality_surface"]
                and str(row.get("cue_qualifier_surface") or "")
                == wanted["cue_qualifier_surface"]]
            source_flags_preserved = bool(matching_sources)
            if not matching_sources:
                reasons.append("source_qualifier_flags_not_preserved")
    else:
        reasons.append(f"unknown_expected_outcome:{expected}")
    passed = bool(
        effects_ok and route_preserved and answer_quality and evidence_ok
        and source_flags_preserved and not factual_promotion and not reasons)
    return passed, {
        "route_preserved": bool(route_preserved),
        "answer_quality": bool(answer_quality),
        "effects_ok": bool(effects_ok),
        "evidence_ok": bool(evidence_ok),
        "source_flags_preserved": bool(source_flags_preserved),
        "factual_promotion": bool(factual_promotion),
        "answered": bool(answered),
        "plain_proposition_count": len(positive_props),
        "qualified_proposition_count": len(qualified_props),
        "failure_reasons": sorted(dict.fromkeys(reasons)),
    }


def _statement_items(case: dict) -> list[dict]:
    items: list[dict] = []
    default_session = str(
        case.get("statement_session_id") or case.get("session_id")
        or "default")
    if isinstance(case.get("statements"), list) and case.get("statements"):
        for entry in case.get("statements") or []:
            if isinstance(entry, dict):
                items.append({
                    "text": str(entry.get("text") or ""),
                    "session_id": str(
                        entry.get("session_id") or default_session),
                    "speaker": str(entry.get("speaker") or ""),
                })
            else:
                items.append({"text": str(entry), "session_id":
                              default_session, "speaker": ""})
        return items
    first = str(case.get("statement") or "")
    if first:
        items.append({"text": first, "session_id": default_session,
                      "speaker": ""})
    for extra in case.get("additional_statements") or []:
        if isinstance(extra, dict):
            items.append({
                "text": str(extra.get("text") or ""),
                "session_id": str(
                    extra.get("session_id") or default_session),
                "speaker": str(extra.get("speaker") or ""),
            })
        else:
            items.append({"text": str(extra), "session_id": default_session,
                          "speaker": ""})
    return items


def _run_case_turns(agent: Any, case: dict, *,
                    speaker: str) -> dict:
    """Drive the real turn path for a case (statements, topic, query)."""
    before = _counts(agent)
    statement_mids: list[int] = []
    statement_sessions: list[str] = []
    statement_texts: list[str] = []
    for item in _statement_items(case):
        text = item["text"]
        if not text:
            continue
        session = item["session_id"]
        agent.inner.set_attr(
            agent.agent, "active_persistent_conversation_id", session)
        turn_speaker = item.get("speaker") or case.get("speaker") or speaker
        mid, _ = bounded_turn(agent, text, speaker=str(turn_speaker))
        statement_mids.append(_mid(mid))
        statement_sessions.append(session)
        statement_texts.append(text)
    topic = str(case.get("topic_switch") or "")
    if topic:
        topic_session = str(
            case.get("topic_session_id") or (statement_sessions[0]
                                             if statement_sessions else
                                             "default"))
        agent.inner.set_attr(
            agent.agent, "active_persistent_conversation_id", topic_session)
        bounded_turn(agent, topic, speaker="Neighbor")
    query_session = str(
        case.get("query_session_id") or (statement_sessions[-1]
                                         if statement_sessions else "default"))
    agent.inner.set_attr(
        agent.agent, "active_persistent_conversation_id", query_session)
    query_mid, reply = bounded_turn(
        agent, str(case.get("query") or ""), speaker=speaker)
    after = _counts(agent)
    effects_ok = (
        after["lessons"] - before["lessons"] == 0
        and after["proposals"] - before["proposals"] == 0
        and after["teacher_requests"] - before["teacher_requests"] == 0
        and after["teacher_evidence"] - before["teacher_evidence"] == 0
        and after["host_actions"] - before["host_actions"] == 0)
    return {
        "statement_message_ids": statement_mids,
        "statement_sessions": statement_sessions,
        "released_reply": reply,
        "query_message_id": _mid(query_mid),
        "query": _query_for_message(agent, query_mid),
        "propositions": _proposition_rows(agent),
        "sources": _source_rows(agent),
        "reply_proposition_ids": _reply_proposition_ids(agent, query_mid),
        "counts_before": before,
        "counts_after": after,
        "effects_ok": effects_ok,
        "rules_preserved": True,
    }


def _set_eval_policies(agent: Any, *, observe_new: float = 1.0) -> None:
    agent.inner.set_attr(agent.agent, "local_qwen_teacher_enabled", 0)
    for node in list(agent.s.nodes(POLICY_TYPE)):
        if agent.s.has_node(node):
            agent.inner.set_attr(node, "observe", float(observe_new))
            agent.inner.set_attr(node, "enabled", 0.0)
    for node in list(agent.s.nodes("LocalRoleLearningPolicy")):
        if agent.s.has_node(node):
            agent.inner.set_attr(node, "observe", 0.0)
            agent.inner.set_attr(node, "enabled", 0.0)
    for node in list(agent.s.nodes("LessonOriginationPolicy")):
        if agent.s.has_node(node):
            agent.inner.set_attr(node, "observe", 0.0)
            agent.inner.set_attr(node, "enabled", 0.0)
    for node in list(agent.s.nodes("ConsolidationSchedulerPolicy")):
        if agent.s.has_node(node):
            agent.inner.set_attr(node, "enabled", 0.0)


def _apply_withdrawals(agent: Any, *, withdraw_cue_bindings: set[str] | None,
                       withdraw_role_cues: set[str] | None,
                       withdraw_role_roles: set[str] | None) -> dict:
    withdrawn = {"cue": 0, "role": 0}
    for node in list(agent.s.nodes("LearnedInstructionConstruction")):
        if not agent.s.has_node(node):
            continue
        attrs = agent.s.node(node)["attrs"]
        if attrs.get("status") != "adopted":
            continue
        op = str(attrs.get("operation") or "")
        cue = str(attrs.get("binding_cue_surface") or "")
        role = str(attrs.get("relation_role") or "")
        if op == OPERATION and withdraw_cue_bindings and \
                cue.casefold() in {c.casefold()
                                   for c in withdraw_cue_bindings}:
            agent.inner.set_attr(node, "status", "withdrawn")
            withdrawn["cue"] += 1
        elif op == ROLE_OPERATION and (
                (withdraw_role_cues and cue.casefold() in
                 {c.casefold() for c in withdraw_role_cues})
                or (withdraw_role_roles and role in withdraw_role_roles)):
            agent.inner.set_attr(node, "status", "withdrawn")
            withdrawn["role"] += 1
    return withdrawn


def _install_candidate_binding(fork: Any, proposal: Any) -> Any:
    attrs = fork.s.node(proposal)["attrs"]
    binding = fork.s.add_node("LearnedInstructionConstruction", {
        "status": "adopted",
        "operation": OPERATION,
        "name": "temporary cue category replay binding",
        "relation_role": attrs.get("relation_role"),
        "relation_role_name": attrs.get("relation_role_name"),
        "proposition_predicate": attrs.get("proposition_predicate"),
        "commitment": attrs.get("commitment"),
        "outcome_kind": attrs.get("outcome_kind"),
        "binding_cue_surface": attrs.get("binding_cue_surface"),
        "template_json": attrs.get("template_json"),
        "witness_json": attrs.get("witness_json"),
        "lesson_key": attrs.get("lesson_key"),
        "evaluator_id": EVALUATOR_ID,
        "provenance": "disposable_replay_fork",
        "temporary_replay_fork": 1,
    })
    fork.inner.add_edge_unchecked(
        fork.agent, "holds_learned_instruction_construction", binding)
    return binding


def replay_cue_category_lessons(adapter: Any, cases: list[dict], *,
                                max_lessons: int = 16) -> list[dict]:
    """Independently replay each staged cue-category binding on forks."""
    results = []
    try:
        lessons = sorted(
            [node for node in adapter.s.nodes("LessonCandidate")
             if adapter.s.has_node(node)
             and adapter.s.node(node)["attrs"].get("lesson_kind")
             == "local_cue_category_binding"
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
        existing = [node for node in adapter.inner.neighbours(
            lesson, "has_construction_witness")
            if adapter.s.has_node(node)
            and adapter.s.node(node)["attrs"].get("outcome") in {
                "passed", "failed"}]
        if existing:
            continue
        pattrs = adapter.s.node(proposal)["attrs"]
        relation_role = str(pattrs.get("relation_role") or "")
        fixed_cue = str(pattrs.get("binding_cue_surface") or "")
        selected = [
            case for case in cases
            if str(case.get("target_cue") or "").casefold()
            == fixed_cue.casefold()]
        rows: list[dict] = []
        with tempfile.TemporaryDirectory(
                prefix="ocelot-cue-category-replay-") as temp:
            base_path = Path(temp) / "parent.save"
            adapter.save(str(base_path))
            for case in selected:
                fork = None
                try:
                    fork = type(adapter).load(str(base_path))
                    _set_eval_policies(fork, observe_new=1.0)
                    _install_candidate_binding(fork, proposal)
                    facts = _run_case_turns(
                        fork, case, speaker="FrozenReplayEvaluator")
                    facts["rules_preserved"] = True
                    passed, quality = _case_passed(
                        case, facts, effects_ok=facts["effects_ok"])
                    rows.append({
                        "case_id": case.get("case_id"),
                        "role": relation_role,
                        "target_cue": fixed_cue,
                        "statement": case.get("statement"),
                        "statements": case.get("statements"),
                        "query": case.get("query"),
                        "expected_outcome": case.get(
                            "expected_outcome", "answer"),
                        "expected_surface": case.get("expected_surface"),
                        "released_reply": facts["released_reply"],
                        "query_answered": facts["query"].get("answered"),
                        "query_answer_role": facts["query"].get(
                            "answer_role"),
                        "query_answer_surface": facts["query"].get(
                            "answer_surface"),
                        "propositions": facts["propositions"],
                        "sources": facts["sources"],
                        "reply_proposition_ids": facts[
                            "reply_proposition_ids"],
                        "route_preserved": quality["route_preserved"],
                        "answer_quality": quality["answer_quality"],
                        "effects_ok": quality["effects_ok"],
                        "source_flags_preserved": quality[
                            "source_flags_preserved"],
                        "factual_promotion": quality["factual_promotion"],
                        "answered": quality["answered"],
                        "plain_proposition_count": quality[
                            "plain_proposition_count"],
                        "qualified_proposition_count": quality[
                            "qualified_proposition_count"],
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
        failure_reason = None
        if outcome != "passed":
            failure_reason = (
                "no_matching_validation_cases" if not rows
                else "local_cue_category_candidate_failed_fresh_replay")
        witness = adapter.s.add_node(
            "IndependentConstructionReplayWitness", {
                "evaluator_id": EVALUATOR_ID,
                "verification_policy": "independent_witness",
                "connective": "local_cue_category_binding",
                "operation": OPERATION,
                "relation_role": relation_role,
                "binding_cue_surface": fixed_cue,
                "candidate_name": "local cue category binding",
                "candidate_pattern": str(
                    pattrs.get("template_json") or ""),
                "outcome": outcome,
                "passed_cases": passed_cases,
                "total_cases": len(rows),
                "counterexample_count": len(rows) - passed_cases,
                "failure_reason": failure_reason,
                "provenance": "local_cue_category_replay",
                "cases": rows,
            })
        adapter.inner.add_edge_unchecked(
            proposal, "has_independent_witness", witness)
        adapter.inner.add_edge_unchecked(
            lesson, "has_construction_witness", witness)
        adapter.inner.add_edge_unchecked(
            lesson, "tests_construction_proposal", proposal)
        results.append({
            "lesson_id": _mid(lesson),
            "proposal_id": _mid(proposal),
            "relation_role": relation_role,
            "binding_cue_surface": fixed_cue,
            "witness_id": _mid(witness),
            "outcome": outcome,
            "passed_cases": passed_cases,
            "total_cases": len(rows),
            "failure_reason": failure_reason,
            "cases": rows,
        })
    return results


def evaluate_cue_cases(save_path: Path, cases: list[dict], *,
                       withdraw_cue_bindings: set[str] | None = None,
                       withdraw_role_cues: set[str] | None = None,
                       withdraw_role_roles: set[str] | None = None,
                       speaker: str = "FrozenFreshEvaluator") -> list[dict]:
    """Run frozen cue cases with interruption, mid-case reload and sessions."""
    rows = []
    for case in cases:
        agent = None
        try:
            agent = WorldAdapterProxy.load(str(save_path))
            _set_eval_policies(agent, observe_new=1.0)
            withdrawn = _apply_withdrawals(
                agent,
                withdraw_cue_bindings=withdraw_cue_bindings,
                withdraw_role_cues=withdraw_role_cues,
                withdraw_role_roles=withdraw_role_roles)
            before = _counts(agent)
            # Statements + topic switch in the turn path.
            statement_mids: list[int] = []
            statement_sessions: list[str] = []
            for item in _statement_items(case):
                if not item["text"]:
                    continue
                agent.inner.set_attr(
                    agent.agent, "active_persistent_conversation_id",
                    item["session_id"])
                mid, _ = bounded_turn(
                    agent, item["text"],
                    speaker=str(item.get("speaker")
                                or case.get("speaker") or speaker))
                statement_mids.append(_mid(mid))
                statement_sessions.append(item["session_id"])
            topic = str(case.get("topic_switch") or "")
            if topic:
                topic_session = str(
                    case.get("topic_session_id")
                    or (statement_sessions[0] if statement_sessions
                        else "default"))
                agent.inner.set_attr(
                    agent.agent, "active_persistent_conversation_id",
                    topic_session)
                bounded_turn(agent, topic, speaker="Neighbor")
            rules_before = len(agent.inner.export_rules())
            # Mid-case full save/reload (durable-state check).
            with tempfile.TemporaryDirectory(
                    prefix="ocelot-cue-category-eval-") as tmp:
                mid_path = Path(tmp) / "mid.save"
                agent.save(str(mid_path))
                agent.close()
                agent = WorldAdapterProxy.load(str(mid_path))
            _set_eval_policies(agent, observe_new=1.0)
            _apply_withdrawals(
                agent,
                withdraw_cue_bindings=withdraw_cue_bindings,
                withdraw_role_cues=withdraw_role_cues,
                withdraw_role_roles=withdraw_role_roles)
            rules_after = len(agent.inner.export_rules())
            query_session = str(
                case.get("query_session_id")
                or (statement_sessions[-1] if statement_sessions
                    else "default"))
            agent.inner.set_attr(
                agent.agent, "active_persistent_conversation_id",
                query_session)
            query_mid, reply = bounded_turn(
                agent, str(case.get("query") or ""), speaker=speaker)
            after = _counts(agent)
            effects_ok = (
                after["lessons"] - before["lessons"] == 0
                and after["proposals"] - before["proposals"] == 0
                and after["teacher_requests"] - before["teacher_requests"] == 0
                and after["teacher_evidence"] - before["teacher_evidence"]
                == 0
                and after["host_actions"] - before["host_actions"] == 0)
            facts = {
                "statement_message_ids": statement_mids,
                "statement_sessions": statement_sessions,
                "released_reply": reply,
                "query_message_id": _mid(query_mid),
                "query": _query_for_message(agent, query_mid),
                "propositions": _proposition_rows(agent),
                "sources": _source_rows(agent),
                "reply_proposition_ids": _reply_proposition_ids(
                    agent, query_mid),
                "effects_ok": effects_ok,
                "rules_preserved": rules_before == rules_after,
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
                    "binding_cue_surface": attrs.get("binding_cue_surface"),
                    "evaluator_id": attrs.get("evaluator_id"),
                    "lesson_key": attrs.get("lesson_key"),
                })
            rows.append({
                "case_id": case.get("case_id"),
                "family": case.get("family"),
                "set": case.get("set"),
                "statement": case.get("statement"),
                "statements": case.get("statements"),
                "additional_statements": case.get(
                    "additional_statements") or [],
                "topic_switch": topic,
                "query": case.get("query"),
                "role": case.get("role"),
                "role_label": case.get("role_label"),
                "target_cue": case.get("target_cue"),
                "expected_outcome": case.get(
                    "expected_outcome", "answer"),
                "expected_surface": case.get("expected_surface"),
                "statement_message_ids": statement_mids,
                "statement_sessions": statement_sessions,
                "query_message_id": _mid(query_mid),
                "query_row": facts["query"],
                "released_reply": reply,
                "propositions": facts["propositions"],
                "sources": facts["sources"],
                "reply_proposition_ids": facts["reply_proposition_ids"],
                "bindings": bindings,
                "withdrawn": withdrawn,
                "rules_before_reload": rules_before,
                "rules_after_reload": rules_after,
                "lesson_delta": after["lessons"] - before["lessons"],
                "proposal_delta": after["proposals"] - before["proposals"],
                "outcome_delta": after["outcomes"] - before["outcomes"],
                "teacher_request_delta": (
                    after["teacher_requests"] - before["teacher_requests"]),
                "host_action_delta": (
                    after["host_actions"] - before["host_actions"]),
                "route_preserved": quality["route_preserved"],
                "answer_quality": quality["answer_quality"],
                "effects_ok": quality["effects_ok"],
                "evidence_ok": quality["evidence_ok"],
                "source_flags_preserved": quality["source_flags_preserved"],
                "factual_promotion": quality["factual_promotion"],
                "answered": quality["answered"],
                "plain_proposition_count": quality[
                    "plain_proposition_count"],
                "qualified_proposition_count": quality[
                    "qualified_proposition_count"],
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


def cue_category_summary(adapter: Any) -> dict:
    counts = _counts(adapter)
    def nodes(kind: str, predicate) -> list[dict]:
        out = []
        try:
            for node in adapter.s.nodes(kind):
                if not adapter.s.has_node(node):
                    continue
                attrs = adapter.s.node(node)["attrs"]
                if predicate(attrs):
                    row = {"id": _mid(node)}
                    row.update(attrs)
                    out.append(row)
        except Exception:
            return out
        return out
    bindings = nodes(
        "LearnedInstructionConstruction",
        lambda a: a.get("operation") == OPERATION)
    proposals = nodes(PROPOSAL_TYPE, lambda a: True)
    lessons = nodes(
        "LessonCandidate",
        lambda a: a.get("lesson_kind") == "local_cue_category_binding")
    observed = nodes(OBSERVED_TYPE, lambda a: True)
    outcomes = nodes(OUTCOME_TYPE, lambda a: True)
    links = nodes(LINK_TYPE, lambda a: True)
    gaps = nodes(GAP_TYPE, lambda a: True)
    return {
        "counts": counts,
        "bindings": bindings,
        "proposals": proposals,
        "lessons": lessons,
        "observed_roles": observed,
        "outcomes": outcomes,
        "links": links,
        "gaps": gaps,
        "propositions": _proposition_rows(adapter),
    }


__all__ = [
    "EVALUATOR_ID", "OPERATION", "ROLE_OPERATION", "POLICY_TYPE",
    "STATEMENT_TYPE", "SOURCE_TYPE", "CUE_TYPE", "TOKEN_TYPE", "QUERY_TYPE",
    "OUTCOME_TYPE", "OBSERVED_TYPE", "PROPOSAL_TYPE", "LINK_TYPE",
    "GAP_TYPE", "ROLE_TYPE", "observe_turn", "observe_outcome",
    "bounded_turn", "replay_cue_category_lessons", "evaluate_cue_cases",
    "cue_category_summary", "bind_adapter_class", "_run_case_turns",
    "_set_eval_policies", "_counts", "_query_for_message",
    "_proposition_rows", "_source_rows",
]
