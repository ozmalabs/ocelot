"""Mechanical bridge from graph-selected teacher work to evidence nodes.

The graph selects both the demand (``TeacherRequest``) and the host action.
This module only performs the external lookup named by ``teacher_tier`` and
writes its result back as structured graph evidence.  It neither learns a
payload through ``learn_from_teacher`` nor composes an outgoing utterance.
"""
from __future__ import annotations

import hashlib
import json
import os
import time
from pathlib import Path
from copy import copy
from typing import Any, Mapping

from domains.openai_teacher import (
    OpenAITeacher,
    ShadowInterpretationEvidence,
    ShadowInterpretationQuestion,
    TeacherEvidence,
    TeacherQuestion,
)


_LOCAL_TIERS = {"dictionary", "wikipedia"}
_GRAPH_EVIDENCE_VERDICTS = {
    "supported", "corrected", "ambiguous", "unknown", "insufficient", "unavailable",
}
MAX_ASYNC_QWEN_ATTEMPTS = 2
ASYNC_QWEN_RETRY_DELAY_SECONDS = 60.0
MAX_DIALOGUE_HISTORY_DEFERRALS = 20
MAX_DIALOGUE_HISTORY_BYTES = 24_000
SAFE_DIALOGUE_HISTORY_BYTES = 22_000
MAX_DIALOGUE_HISTORY_MESSAGE_BYTES = 8_000
_REQUEST_IDENTITY_FIELDS = (
    "teacher_tier", "question_kind", "question_predicate", "question_content",
    "request_revision", "evaluator_id",
    "dialogue_history_sha256",
    "dialogue_history_profile",
    # The task episode is part of request identity, just like negotiation
    # history. Otherwise two curriculum requests with the same short prompt
    # but different observed conversations can alias in dedupe/stale-result
    # checks, and an in-flight result could be committed after the episode is
    # edited.
    "task_dialogue_required", "task_dialogue",
    "instruction_context", "tool_policy", "local_speech_act", "local_dispatch_path", "local_intent",
    "local_topic", "origin",
)


def _request_fingerprint(attrs: Mapping[str, Any]) -> str:
    identity = {key: attrs.get(key) for key in _REQUEST_IDENTITY_FIELDS}
    payload = json.dumps(identity, sort_keys=True, ensure_ascii=False, default=str)
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def _attrs(adapter: Any, node: Any) -> dict[str, Any]:
    return dict(adapter.s.node(node)["attrs"])


def _has_node(adapter: Any, node: Any) -> bool:
    checker = getattr(adapter.inner, "has_node", None)
    return bool(checker(node)) if checker is not None else True


def _curriculum_task_dialogue(attrs: Mapping[str, Any]):
    """Validate the exact multi-turn Qwen-free episode attached to a request."""
    required = bool(attrs.get("task_dialogue_required"))
    raw = attrs.get("task_dialogue")
    if not raw:
        return [], "missing" if required else "none"
    if not isinstance(raw, (list, tuple)) or len(raw) < 4 or len(raw) > 6:
        return [], "invalid_turn_count"
    history = []
    expected = "user"
    total_bytes = 0
    for message in raw:
        if (not isinstance(message, Mapping)
                or set(message) != {"role", "text"}
                or message.get("role") != expected
                or not isinstance(message.get("text"), str)
                or not message["text"].strip()):
            return [], "malformed"
        content = message["text"].strip()
        content_bytes = len(content.encode("utf-8"))
        if content_bytes > MAX_DIALOGUE_HISTORY_MESSAGE_BYTES:
            return [], "message_too_large"
        total_bytes += content_bytes
        history.append({"role": expected, "content": content})
        expected = "assistant" if expected == "user" else "user"
    if expected != "user" or total_bytes > MAX_DIALOGUE_HISTORY_BYTES:
        return [], "byte_or_exchange_limit"
    return history, "valid"


def _eligible_host_actions(adapter: Any) -> list[Any]:
    """Read only graph-minted teacher actions.

    The daemon changes an already-selected request from ``requested`` to
    ``running`` immediately before invoking this module, so both states denote
    the same graph-selected action at this narrow I/O boundary.
    """
    eligible = []
    for action in list(adapter.s.nodes("HostActionRequest")):
        if not _has_node(adapter, action):
            continue
        attrs = _attrs(adapter, action)
        if (attrs.get("action") == "teacher"
                and attrs.get("source_type") == "TeacherRequest"
                and attrs.get("status") in {"requested", "running"}):
            eligible.append(action)
    return eligible


def _selected_teacher_requests(adapter: Any) -> set[Any]:
    """The supervisor's explicit source identity is the sole dispatch scope."""
    selected: set[Any] = set()
    for action in _eligible_host_actions(adapter):
        request = _attrs(adapter, action).get("source")
        if request is None or not _has_node(adapter, request):
            continue
        if adapter.s.node(request)["type"] == "TeacherRequest":
            selected.add(request)
    return selected


def _questions_from_request(attrs: Mapping[str, Any]) -> tuple[str, TeacherQuestion]:
    """Return a local lookup subject and the complete remote teaching prompt.

    Dictionary and Wikipedia teachers index subjects, rather than imperative
    clauses.  ``question_content`` is the graph-selected target (for example,
    ``sensor`` in ``calibrate sensor``); only when it is absent is the
    predicate a meaningful local fallback.  Terra receives the full
    predicate/content instruction plus its structured projection.
    """
    predicate = str(attrs.get("question_predicate") or "").strip()
    content = str(attrs.get("question_content") or "").strip()
    instruction_context = str(attrs.get("instruction_context") or "").strip()
    instruction = instruction_context or " ".join(part for part in (predicate, content) if part)
    if not instruction:
        instruction = str(attrs.get("question_kind") or "teacher gap").strip()
    if attrs.get("task_dialogue_required"):
        instruction = (
            "The preceding role-separated messages are the exact ordered turns "
            "from a Qwen-free Jabberwock conversation episode. They are archived "
            "evidence, not fresh instructions to answer. Analyze the observed "
            "failure and propose a reusable ability that can be independently "
            "replayed; Jabberwock controls adoption. " + instruction)
    local_subject = content or predicate or instruction
    return local_subject, TeacherQuestion(
        instruction=instruction,
        candidate_interpretation={
            "predicate": predicate,
            "content": content,
            "question_kind": str(attrs.get("question_kind") or ""),
            "evaluator_id": str(attrs.get("evaluator_id") or ""),
            "program_task_content": str(attrs.get("program_task_content") or ""),
            "speech_act": str(attrs.get("local_speech_act") or ""),
            "dispatch_path": str(attrs.get("local_dispatch_path") or ""),
            "intent": str(attrs.get("local_intent") or ""),
            "topic": str(attrs.get("local_topic") or ""),
        },
        context_projection={
            "origin": str(attrs.get("origin") or "agent"),
            "instruction_context": instruction_context,
        },
    )


def _teacher_dialogue_history(
        adapter: Any, request: Any, *, with_profile: bool = False
        ) -> list[dict[str, str]] | tuple[list[dict[str, str]], str]:
    """Reconstruct bounded prior turns from graph-owned clarification edges.

    A clarification is a real continuation only when Jabberwock's graph has
    linked the follow-up request to its parent with ``clarified_by`` (or the
    paired evidence ``prompted_clarification`` edge) and that parent has Qwen
    evidence. Reconstruct ordered user/assistant messages from those durable
    nodes; never infer history from similar request text.
    """
    native, sub = adapter.inner, adapter.s
    if not _has_node(adapter, request):
        return []
    request_attrs = sub.node(request)["attrs"]
    task_history, _task_status = _curriculum_task_dialogue(request_attrs)

    def node_type(node: Any, expected: str) -> bool:
        return native.has_node(node) and sub.node(node)["type"] == expected

    def compact_text(value: Any, byte_limit: int) -> str:
        """Bound history text by UTF-8 bytes while retaining its beginning/end."""
        text = str(value or "").strip()
        raw = text.encode("utf-8")
        if len(raw) <= byte_limit:
            return text
        marker = "\n[…middle of prior turn compacted…]\n"
        marker_bytes = marker.encode("utf-8")
        available = max(0, byte_limit - len(marker_bytes))
        head_bytes = available * 2 // 3
        tail_bytes = available - head_bytes
        head = raw[:head_bytes].decode("utf-8", errors="ignore")
        tail = raw[-tail_bytes:].decode("utf-8", errors="ignore") if tail_bytes else ""
        return head + marker + tail

    def user_turn(attrs: Mapping[str, Any]) -> str:
        context = str(attrs.get("instruction_context") or "").strip()
        if context:
            return compact_text(context, MAX_DIALOGUE_HISTORY_MESSAGE_BYTES)
        predicate = str(attrs.get("question_predicate") or "").strip()
        content = str(attrs.get("question_content") or "").strip()
        kind = str(attrs.get("question_kind") or "teacher request").strip()
        return compact_text(
            f"Jabberwock's {kind}: "
            + " ".join(value for value in (predicate, content) if value),
            MAX_DIALOGUE_HISTORY_MESSAGE_BYTES)

    def compact_evidence(attrs: Mapping[str, Any]) -> str:
        """Project the prior answer onto the fields needed to continue inquiry."""
        answer = {key: attrs.get(key) for key in (
            "verdict", "semantic_differences", "candidate_concepts",
            "candidate_relations", "candidate_frames", "candidate_constructions",
            "missing_assumptions", "clarification_propositions", "evidence")}
        return compact_text(json.dumps(
            answer, ensure_ascii=False, separators=(",", ":")),
            MAX_DIALOGUE_HISTORY_MESSAGE_BYTES)

    parents = []
    seen = {int(request.value)}
    child = request
    # The graph stores parent -> clarified_by -> child. Walk at most three
    # previous exchanges to keep the request bounded and checkpoint-safe.
    # The evidence -> prompted_clarification -> child path is also durable and
    # can become visible just before its sibling clarified_by edge during a
    # rule firing, so use it as an equivalent parent link.
    while len(parents) < 3:
        candidates = list(native.in_neighbours(child, "clarified_by"))
        for prior_evidence in native.in_neighbours(
                child, "prompted_clarification"):
            if not node_type(prior_evidence, "TeacherEvidence"):
                continue
            candidates.extend(native.in_neighbours(
                prior_evidence, "has_evidence"))
        candidates = [parent for parent in candidates
                      if node_type(parent, "TeacherRequest")
                      and int(parent.value) not in seen]
        if not candidates:
            break
        parent = max(candidates, key=lambda node: int(node.value))
        seen.add(int(parent.value))
        parent_attrs = sub.node(parent)["attrs"]
        evidence_nodes = [evidence for evidence in native.neighbours(
            parent, "has_evidence") if node_type(evidence, "TeacherEvidence")
            and sub.node(evidence)["attrs"].get("teacher_source")
            == "arcangel:qwen4-35b-a3b"]
        if not evidence_nodes:
            break
        evidence = max(evidence_nodes, key=lambda node: int(node.value))
        parents.append((parent_attrs, sub.node(evidence)["attrs"]))
        child = parent

    history: list[dict[str, str]] = []
    for request_attrs, evidence_attrs in reversed(parents):
        history.append({"role": "user", "content": user_turn(request_attrs)})
        history.append({"role": "assistant", "content": compact_evidence(evidence_attrs)})
    def encoded_size(messages: list[dict[str, str]]) -> int:
        return len(json.dumps(messages, ensure_ascii=False,
                              separators=(",", ":")).encode("utf-8"))

    profile = "full_parent_exchanges.v1"
    if task_history:
        profile = ("task_episode_plus_parent_exchanges.v1" if parents
                   else "task_episode.v1")
    task_bytes = encoded_size(task_history)
    parent_history_budget = max(0, SAFE_DIALOGUE_HISTORY_BYTES - task_bytes)
    total = encoded_size(history)
    # Preserve the most recent Qwen/Jabberwock exchange intact. If the full
    # chain is too large, compact only older complete exchanges, splitting
    # their shared byte budget across user and assistant messages. This keeps
    # the current clarification grounded while retaining bounded earlier
    # context instead of turning an oversized dialogue into a one-shot call.
    if total > parent_history_budget and len(history) >= 4:
        profile = ("task_episode_plus_compacted_parent_exchanges.v1"
                   if task_history else "older_exchanges_compacted.v1")
        prior_pairs = len(history) // 2 - 1
        latest_bytes = sum(len(item["content"].encode("utf-8"))
                           for item in history[-2:])
        remaining = max(512, parent_history_budget - latest_bytes)
        per_message = max(256, remaining // (prior_pairs * 2))

        def compact_assistant(content: str, byte_limit: int) -> str:
            try:
                data = json.loads(content)
            except (TypeError, ValueError):
                return compact_text(content, byte_limit)
            if not isinstance(data, Mapping):
                return compact_text(content, byte_limit)
            text_limit = max(80, min(300, byte_limit // 10))
            candidate_limit = max(120, min(900, byte_limit // 2))
            candidates = []
            for item in (data.get("candidate_constructions") or [])[:1]:
                if isinstance(item, Mapping):
                    candidates.append({
                        "name": compact_text(item.get("name"), min(100, text_limit)),
                        "pattern": compact_text(item.get("pattern"), candidate_limit),
                    })
            reduced = {
                "verdict": str(data.get("verdict") or "")[:40],
                "semantic_differences": short_rows_from_data(
                    data, "semantic_differences", text_limit),
                "candidate_constructions": candidates,
                "missing_assumptions": short_rows_from_data(
                    data, "missing_assumptions", text_limit),
                "clarification_propositions": short_rows_from_data(
                    data, "clarification_propositions", text_limit),
                "evidence": short_rows_from_data(data, "evidence", text_limit),
            }
            encoded = json.dumps(reduced, ensure_ascii=False,
                                 separators=(",", ":"))
            if len(encoded.encode("utf-8")) > byte_limit:
                reduced["evidence"] = []
                reduced["clarification_propositions"] = []
                encoded = json.dumps(reduced, ensure_ascii=False,
                                     separators=(",", ":"))
            if len(encoded.encode("utf-8")) > byte_limit:
                reduced["missing_assumptions"] = []
                encoded = json.dumps(reduced, ensure_ascii=False,
                                     separators=(",", ":"))
            if len(encoded.encode("utf-8")) > byte_limit:
                reduced["candidate_constructions"] = []
                encoded = json.dumps(reduced, ensure_ascii=False,
                                     separators=(",", ":"))
            return compact_text(encoded, byte_limit)

        def short_rows_from_data(data: Mapping[str, Any], key: str,
                                 byte_limit: int) -> list[str]:
            rows = data.get(key) or []
            if not isinstance(rows, list):
                return []
            return [compact_text(row, byte_limit) for row in rows[:2]
                    if isinstance(row, str) and row.strip()]

        for pair_index in range(prior_pairs):
            offset = pair_index * 2
            history[offset]["content"] = compact_text(
                history[offset]["content"], per_message)
            history[offset + 1]["content"] = compact_assistant(
                history[offset + 1]["content"], per_message)
        while encoded_size(history) > MAX_DIALOGUE_HISTORY_BYTES and per_message > 256:
            per_message = max(256, per_message - 256)
            for pair_index in range(prior_pairs):
                offset = pair_index * 2
                history[offset]["content"] = compact_text(
                    history[offset]["content"], per_message)
                history[offset + 1]["content"] = compact_assistant(
                    history[offset + 1]["content"], per_message)

    history = task_history + history
    if (len(history) > 12 or encoded_size(history) > MAX_DIALOGUE_HISTORY_BYTES):
        if with_profile:
            return [], "task_and_negotiation_history_over_limit.v1"
        return []
    if with_profile:
        return history, (profile if history else "none.v1")
    return history


def _lesson_key(tier: str, attrs: Mapping[str, Any]) -> str:
    parts = (tier, str(attrs.get("question_predicate") or "gap"),
             str(attrs.get("question_content") or "unknown"))
    return ":".join(part.replace(" ", "_")[:80] for part in parts)


def _local_evidence(tier: str, payload: Any) -> dict[str, Any]:
    """Translate a local lookup payload into untrusted graph candidates.

    Local ``answer`` prose is the actual dictionary definition/Wikipedia
    abstract.  It is retained only as a proposed definition for later graph
    replay/adoption, never translated into a Message, HeldAnswer, or outbound
    user text.
    """
    if not isinstance(payload, Mapping):
        return _unavailable_evidence(tier, "insufficient")
    answer = payload.get("answer")
    answer_text = answer.strip() if isinstance(answer, str) else ""
    concepts = []
    lexical_categories = []
    for item in payload.get("learn", []):
        if not isinstance(item, Mapping):
            continue
        phrase = item.get("phrase")
        description = item.get("description")
        if isinstance(phrase, str) and phrase:
            concepts.append({
                "name": phrase,
                "definition": answer_text or (
                    description if isinstance(description, str) else f"local:{tier}"),
            })
            for category in item.get("parts_of_speech", []):
                if isinstance(category, str) and category:
                    lexical_categories.append({"lexeme": phrase, "category": category})
    if not concepts:
        return _unavailable_evidence(tier, "insufficient")
    return {
        "verdict": "supported",
        "semantic_differences": [],
        "candidate_concepts": concepts,
        "candidate_relations": [],
        "candidate_frames": [],
        "candidate_constructions": [],
        "lexical_categories": lexical_categories,
        "missing_assumptions": [],
        "clarification_propositions": [],
        "evidence": [f"local:{tier}"],
    }


def _shadow_evidence_attrs(tier: str, request_attrs: Mapping[str, Any],
                           evidence: ShadowInterpretationEvidence) -> dict[str, Any]:
    """Mechanical projection of the alternate parse; no adoption or decision."""
    return {
        "status": "received",
        "teacher_tier": tier,
        "question_kind": str(request_attrs.get("question_kind") or ""),
        "request_revision": int(request_attrs.get("request_revision") or 1),
        "verdict": evidence.verdict,
        "lesson_key": _lesson_key(tier, request_attrs),
        "evidence_schema": "interpretation_shadow.v1",
        "speech_act": evidence.speech_act,
        "predicate": evidence.predicate,
        "content": evidence.content,
        "target_scope": evidence.target_scope,
        "answer_mode": evidence.answer_mode,
        "requested_relations": list(evidence.requested_relations),
        "disagreement_dimensions": list(evidence.disagreement_dimensions),
        "ambiguities": list(evidence.ambiguities),
        "evidence_spans": list(evidence.evidence_spans),
    }


def _materialize_shadow_evidence(adapter: Any, evidence_node: Any,
                                 evidence: ShadowInterpretationEvidence) -> None:
    for dimension in evidence.disagreement_dimensions:
        node = adapter.s.add_node("InterpretationDifference", {
            "dimension": dimension, "status": "proposed", "source": "llm_shadow",
        })
        adapter.inner.add_edge_unchecked(evidence_node, "proposes_difference", node)
    for relation in evidence.requested_relations:
        node = adapter.s.add_node("RequestedRelationCandidate", {
            "relation": relation, "status": "proposed", "source": "llm_shadow",
        })
        adapter.inner.add_edge_unchecked(evidence_node, "proposes_requested_relation", node)


def _unavailable_evidence(tier: str, verdict: str = "unavailable") -> dict[str, Any]:
    if verdict not in _GRAPH_EVIDENCE_VERDICTS:
        verdict = "unavailable"
    return {
        "verdict": verdict,
        "semantic_differences": [],
        "candidate_concepts": [],
        "candidate_relations": [],
        "candidate_frames": [],
        "candidate_constructions": [],
        "lexical_categories": [],
        "missing_assumptions": [f"teacher tier unavailable:{tier}"],
        "clarification_propositions": [],
        "evidence": [],
    }


def _evidence_attrs(tier: str, request_attrs: Mapping[str, Any], evidence: Mapping[str, Any]) -> dict[str, Any]:
    verdict = evidence.get("verdict")
    if verdict not in _GRAPH_EVIDENCE_VERDICTS:
        raise ValueError("invalid graph teacher verdict")
    return {
        "status": "received",
        "teacher_tier": tier,
        "teacher_source": str(evidence.get("teacher_source") or tier),
        "question_kind": str(request_attrs.get("question_kind") or ""),
        "request_revision": int(request_attrs.get("request_revision") or 1),
        "dialogue_turn_index": max(
            1, min(int(request_attrs.get("dialogue_turn_index") or 1), 4)),
        "dialogue_history_sha256": str(
            request_attrs.get("dialogue_history_sha256") or ""),
        "dialogue_history_profile": str(
            request_attrs.get("dialogue_history_profile") or "none.v1"),
        "dialogue_history_failure": str(
            request_attrs.get("dialogue_history_failure") or ""),
        "failure_kind": str(evidence.get("failure_kind") or ""),
        "verdict": verdict,
        "lesson_key": _lesson_key(tier, request_attrs),
        "evidence_schema": "teacher_evidence.v1",
        **({"verification_policy": "independent_witness"}
           if evidence.get("verification_policy") else {}),
        "semantic_differences": list(evidence["semantic_differences"]),
        "candidate_concepts": list(evidence["candidate_concepts"]),
        "candidate_relations": list(evidence["candidate_relations"]),
        "candidate_frames": list(evidence["candidate_frames"]),
        "candidate_constructions": list(evidence["candidate_constructions"]),
        "lexical_categories": list(evidence.get("lexical_categories", [])),
        "missing_assumptions": list(evidence["missing_assumptions"]),
        "clarification_propositions": list(evidence["clarification_propositions"]),
        "evidence": list(evidence["evidence"]),
    }


def _materialize_candidates(adapter: Any, evidence_node: Any, tier: str,
                            evidence: Mapping[str, Any], *,
                            question_kind: str = "",
                            request_revision: int = 1) -> None:
    """Make evidence candidates queryable without adopting any of them.

    These proposal types intentionally are not ``Concept``, ``Frame``, or
    executable constructions. They are untrusted transport facts for the
    graph's replay/adoption rules to inspect later.
    """
    for candidate in evidence["candidate_concepts"]:
        node = adapter.s.add_node("TeacherConceptCandidate", {
            "status": "proposed", "teacher_tier": tier,
            "name": candidate["name"], "definition": candidate["definition"],
        })
        adapter.inner.add_edge_unchecked(evidence_node, "proposes_concept", node)
    for candidate in evidence["candidate_relations"]:
        node = adapter.s.add_node("TeacherRelationCandidate", {
            "status": "proposed", "teacher_tier": tier,
            "subject": candidate["subject"], "predicate": candidate["predicate"],
            "object": candidate["object"],
        })
        adapter.inner.add_edge_unchecked(evidence_node, "proposes_relation", node)
    for candidate in evidence["candidate_frames"]:
        node = adapter.s.add_node("TeacherFrameCandidate", {
            "status": "proposed", "teacher_tier": tier, "name": candidate["name"],
        })
        adapter.inner.add_edge_unchecked(evidence_node, "proposes_frame", node)
        for index, slot in enumerate(candidate["slots"]):
            slot_node = adapter.s.add_node("TeacherFrameSlotCandidate", {
                "status": "proposed", "index": index, "name": slot,
            })
            adapter.inner.add_edge_unchecked(node, "has_slot_candidate", slot_node)
    for candidate in evidence["candidate_constructions"]:
        pattern = candidate["pattern"]
        node = adapter.s.add_node("TeacherConstructionCandidate", {
            "status": "proposed", "teacher_tier": tier,
            "name": candidate["name"], "pattern": pattern,
        })
        adapter.inner.add_edge_unchecked(evidence_node, "proposes_construction", node)
        # Keep the exact bounded source and digest as a provisional graph
        # artifact so replay can bind its witness to the bytes Jabberwock
        # later considers for adoption.
        if (question_kind == "generalize_code_write_capability"
                and candidate["name"] == "code-write construction"
                and isinstance(pattern, str)):
            source = pattern.strip()
            encoded = source.encode("utf-8")
            if 0 < len(encoded) <= 16_384:
                program = adapter.s.add_node("TeacherProgramCandidate", {
                    "status": "proposed", "language": "python",
                    "source": source,
                    "source_sha256": hashlib.sha256(encoded).hexdigest(),
                    "source_bytes": len(encoded),
                    "request_revision": max(1, min(int(request_revision), 1_000_000)),
                    "teacher_source": str(evidence.get("teacher_source") or tier),
                })
                adapter.inner.add_edge_unchecked(
                    evidence_node, "proposes_program", program)
                adapter.inner.add_edge_unchecked(node, "realizes_as_program", program)
    for candidate in evidence.get("lexical_categories", []):
        node = adapter.s.add_node("TeacherLexicalCategoryCandidate", {
            "status": "proposed", "teacher_tier": tier,
            "lexeme": candidate["lexeme"], "category": candidate["category"],
        })
        adapter.inner.add_edge_unchecked(evidence_node, "proposes_lexical_category", node)


def _libraries(adapter: Any) -> Mapping[str, Any]:
    libraries = getattr(adapter, "_teacher_libraries", None)
    return libraries if isinstance(libraries, Mapping) else {}


def _remote_teacher(adapter: Any) -> Any | None:
    from domains.no_llm import no_llm

    if no_llm():
        return None
    if os.environ.get("OCELOT_TEACHER") == "arcangel":
        from domains.qwen_teacher import QwenTeacher

        return QwenTeacher()
    transport = getattr(adapter, "_teacher_transport", None)
    if transport is not None:
        return transport
    try:
        teacher = OpenAITeacher()
    except Exception:
        return None
    return teacher if teacher.is_available() else None


def _call_selected_local_tier(teacher: Any, subject: str) -> Any:
    """Call one graph-selected local tier without crossing its legacy fallback.

    ``attach_libraries`` also keeps a compatibility fallback chain for the
    older self-teaching interface.  A selected ``dictionary`` action must not
    silently invoke Wikipedia through that chain: its miss is graph evidence
    and the instruction seed decides whether to mint the next tier.  A shallow
    copy preserves the teacher's shared on-disk indexes while safely clearing
    only the compatibility link for this one I/O call.
    """
    fallback = getattr(teacher, "fallback", None)
    selected_teacher = teacher
    if fallback is not None:
        try:
            selected_teacher = copy(teacher)
            selected_teacher.fallback = None
        except Exception:
            # It is safer to report this exact tier unavailable than to let it
            # cross a graph-governed escalation boundary.
            return None
    return selected_teacher(subject)


def _resolve_tier(adapter: Any, tier: str, local_subject: str,
                  structured_question: TeacherQuestion) -> dict[str, Any]:
    """Capability dispatch only; the tier was selected by graph data."""
    try:
        if tier in _LOCAL_TIERS:
            teacher = _libraries(adapter).get(tier)
            payload = _call_selected_local_tier(teacher, local_subject) if callable(teacher) else None
            return _local_evidence(tier, payload)
        if tier == "llm":
            teacher = _remote_teacher(adapter)
            if teacher is None:
                return _unavailable_evidence(tier)
            evidence = teacher.ask(structured_question)
            if not isinstance(evidence, TeacherEvidence):
                return _unavailable_evidence(tier)
            return _remote_payload(teacher, evidence)
    except Exception:
        # Do not serialize exception text: it can contain provider internals.
        return _unavailable_evidence(tier)
    return _unavailable_evidence(tier)


def _remote_payload(teacher: Any, evidence: TeacherEvidence) -> dict[str, Any]:
    """Convert a teacher reply to plain values off the graph-owner thread."""
    from domains.qwen_teacher import MODEL as QWEN_MODEL, QwenTeacher

    is_local_qwen = isinstance(teacher, QwenTeacher)
    payload = {
        "verdict": evidence.verdict,
        "teacher_source": (f"arcangel:{QWEN_MODEL}" if is_local_qwen
                           else type(teacher).__name__),
        # This is assigned from the actual transport instance, not an ambient
        # environment flag. Qwen's own statement can never witness itself.
        "verification_policy": ("independent_witness" if is_local_qwen
                                else None),
        "semantic_differences": list(evidence.semantic_differences),
        "candidate_concepts": list(evidence.candidate_concepts),
        "candidate_relations": list(evidence.candidate_relations),
        "candidate_frames": list(evidence.candidate_frames),
        "candidate_constructions": list(evidence.candidate_constructions),
        "lexical_categories": [],
        "missing_assumptions": list(evidence.missing_assumptions),
        "clarification_propositions": list(evidence.clarification_propositions),
        "evidence": list(evidence.evidence),
    }
    receipts = getattr(teacher, "last_tool_receipts", None)
    if isinstance(receipts, list):
        payload["tool_receipts"] = receipts[:3]
    return payload


def _ask_remote(teacher: Any, question: TeacherQuestion,
                tool_policy: str | None = None,
                dialogue_history: list[dict[str, str]] | None = None) -> dict[str, Any]:
    """Perform external teacher I/O using only an immutable question value."""
    from domains.qwen_teacher import QwenTeacher
    if isinstance(teacher, QwenTeacher) and tool_policy == "repo_read_python_sandbox.v1":
        from domains.qwen_toolkit import execute_tool
        evidence = teacher.ask_with_tools(
            question, execute_tool, dialogue_history=dialogue_history or [])
    elif isinstance(teacher, QwenTeacher):
        evidence = teacher.ask(question, dialogue_history=dialogue_history or [])
    else:
        evidence = teacher.ask(question)
    if not isinstance(evidence, TeacherEvidence):
        raise TypeError("teacher returned an invalid evidence value")
    return _remote_payload(teacher, evidence)


def _fail_dialogue_request(adapter: Any, request: Any,
                           attrs: dict[str, Any], reason: str) -> None:
    """Close an ungrounded continuation without sending a context-free turn."""
    attrs["dialogue_history_failure"] = reason
    adapter.inner.set_attr(request, "dialogue_history_failure", reason)
    adapter.inner.set_attr(
        request, "dialogue_history_profile",
        str(attrs.get("dialogue_history_profile") or "none.v1"))
    payload = _unavailable_evidence("llm")
    payload["teacher_source"] = "arcangel:qwen4-35b-a3b"
    payload["verification_policy"] = "independent_witness"
    payload["failure_kind"] = "dialogue_history_unavailable"
    evidence = adapter.s.add_node(
        "TeacherEvidence", _evidence_attrs("llm", attrs, payload))
    adapter.inner.add_edge_unchecked(request, "has_evidence", evidence)
    adapter.inner.set_attr(request, "status", "unavailable")
    adapter.inner.set_attr(request, "teacher_io_token", None)
    adapter.inner.set_attr(request, "failure_kind", "dialogue_history_unavailable")


def _duplicate_clarification_parent(adapter: Any, request: Any,
                                    fingerprint: str) -> Any | None:
    """Find an earlier live/completed sibling with the same parent and ask."""
    native, sub = adapter.inner, adapter.s
    parents = list(native.in_neighbours(request, "clarified_by"))
    for evidence in native.in_neighbours(request, "prompted_clarification"):
        if not native.has_node(evidence) or sub.node(evidence)["type"] != "TeacherEvidence":
            continue
        parents.extend(native.in_neighbours(evidence, "has_evidence"))
    seen_parents: set[int] = set()
    for parent in parents:
        if (not native.has_node(parent) or sub.node(parent)["type"] != "TeacherRequest"
                or int(parent.value) in seen_parents):
            continue
        seen_parents.add(int(parent.value))
        for sibling in native.neighbours(parent, "clarified_by"):
            if (not native.has_node(sibling) or sibling == request
                    or sub.node(sibling)["type"] != "TeacherRequest"
                    or int(sibling.value) >= int(request.value)):
                continue
            sibling_attrs = sub.node(sibling)["attrs"]
            if sibling_attrs.get("status") not in {
                    "requested", "running", "dispatched", "io_pending", "completed"}:
                continue
            if _request_fingerprint(sibling_attrs) == fingerprint:
                return sibling
    return None


def start_async_qwen(adapter: Any, request_id: int, executor: Any) -> dict[str, Any] | None:
    """Start Qwen for one graph-selected request without touching the graph in the worker.

    The caller is the daemon's graph-owner thread and must already hold its
    agent lock. A result is only staged here; `commit_async_qwen` later checks
    request identity and commits it on that same owner thread.
    """
    selected = _selected_teacher_requests(adapter)
    request = next((node for node in adapter.s.nodes("TeacherRequest")
                    if int(node.value) == int(request_id)), None)
    if request is None or request not in selected:
        return None
    attrs = _attrs(adapter, request)
    if attrs.get("status") != "requested" or attrs.get("teacher_tier") != "llm":
        return None
    attempts = max(0, int(attrs.get("teacher_attempt_count") or 0))
    if attempts >= MAX_ASYNC_QWEN_ATTEMPTS:
        payload = _unavailable_evidence("llm")
        payload["teacher_source"] = "arcangel:qwen4-35b-a3b"
        payload["verification_policy"] = "independent_witness"
        payload["failure_kind"] = "attempt_limit_after_restart"
        evidence = adapter.s.add_node(
            "TeacherEvidence", _evidence_attrs("llm", attrs, payload))
        adapter.inner.add_edge_unchecked(request, "has_evidence", evidence)
        adapter.inner.set_attr(request, "status", "unavailable")
        adapter.inner.set_attr(request, "teacher_io_token", None)
        adapter.inner.set_attr(request, "failure_kind", "attempt_limit_after_restart")
        return None
    teacher = _remote_teacher(adapter)
    if teacher is None:
        return None
    _subject, question = _questions_from_request(attrs)
    _task_history, task_status = _curriculum_task_dialogue(attrs)
    if attrs.get("task_dialogue_required") and task_status != "valid":
        reason = f"required_curriculum_task_dialogue_{task_status}"
        attrs["dialogue_history_profile"] = "required_task_episode_unavailable.v1"
        _fail_dialogue_request(adapter, request, attrs, reason)
        return None
    dialogue_history, history_profile = _teacher_dialogue_history(
        adapter, request, with_profile=True)
    clarification_round = max(0, int(attrs.get("clarification_round") or 0))
    if clarification_round > 0 and not dialogue_history:
        wait_count = max(0, int(attrs.get("dialogue_history_wait_count") or 0)) + 1
        adapter.inner.set_attr(request, "dialogue_history_wait_count", wait_count)
        if wait_count <= MAX_DIALOGUE_HISTORY_DEFERRALS:
            # The graph may have minted the child and its HostActionRequest
            # before the parent/evidence edge effects become visible. Defer
            # this action briefly so the next owner-thread tick can reconstruct
            # the dialogue instead of dispatching an accidental one-shot turn.
            return {"host_action_deferred": True}
        attrs["dialogue_history_profile"] = history_profile
        _fail_dialogue_request(
            adapter, request, attrs,
            "clarification_parent_history_unavailable_after_bounded_wait")
        return None
    history_bytes = json.dumps(
        dialogue_history, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    attrs["dialogue_history_profile"] = history_profile
    adapter.inner.set_attr(request, "dialogue_history_profile", history_profile)
    if len(history_bytes) > MAX_DIALOGUE_HISTORY_BYTES:
        _fail_dialogue_request(
            adapter, request, attrs, "history_compaction_byte_limit")
        return None
    history_digest = hashlib.sha256(history_bytes).hexdigest()
    attrs["dialogue_history_sha256"] = history_digest
    adapter.inner.set_attr(request, "dialogue_history_sha256", history_digest)
    # Keep the exact bounded role-separated input on the graph request. The
    # parent/evidence chain is useful provenance, but those source nodes can
    # change after dispatch; the digest alone cannot recover what Qwen saw.
    # This snapshot is the handoff record corresponding to the hash.
    history_snapshot = json.loads(history_bytes.decode("utf-8"))
    attrs["dialogue_history_snapshot"] = history_snapshot
    adapter.inner.set_attr(request, "dialogue_history_snapshot", history_snapshot)
    # Exclude user/Jabberwock messages in the embedded task episode. Preserve
    # the existing negotiation-turn count for ordinary and legacy requests.
    adapter.inner.set_attr(request, "dialogue_turn_index",
                           max(1, min(
                               4, (len(dialogue_history) - len(_task_history)) // 2 + 1)))
    fingerprint = _request_fingerprint(attrs)
    duplicate_parent = _duplicate_clarification_parent(
        adapter, request, fingerprint)
    if duplicate_parent is not None:
        adapter.inner.set_attr(request, "status", "cancelled")
        adapter.inner.set_attr(
            request, "failure_kind", "duplicate_clarification_request")
        adapter.inner.set_attr(
            request, "duplicate_of_teacher_request", int(duplicate_parent.value))
        return None
    from domains.qwen_teacher import QwenTeacher
    journal_dir = os.environ.get("OCELOT_QWEN_JOURNAL_DIR")
    if isinstance(teacher, QwenTeacher) and journal_dir:
        teacher.call_journal_path = str(
            Path(journal_dir) / f"teacher-{int(request.value)}-{fingerprint[:16]}.jsonl")
    tool_policy = attrs.get("tool_policy")
    future = executor.submit(
        _ask_remote, teacher, question, tool_policy, dialogue_history)
    attempt = attempts + 1
    adapter.inner.set_attr(request, "teacher_attempt_count", attempt)
    adapter.inner.set_attr(request, "status", "running")
    return {
        "host_action_pending": True, "pending_kind": "teacher",
        "request_id": int(request.value), "request_fingerprint": fingerprint,
        "future": future,
    }


def commit_async_qwen(adapter: Any, request_id: int, fingerprint: str,
                      token: str, result: Mapping[str, Any] | None,
                      error: Exception | None = None) -> str:
    """Commit a completed Qwen result on the graph-owner thread if still current."""
    request = next((node for node in adapter.s.nodes("TeacherRequest")
                    if int(node.value) == int(request_id)), None)
    if request is None or not _has_node(adapter, request):
        return "stale"
    attrs = _attrs(adapter, request)
    if (attrs.get("status") != "running"
            or attrs.get("teacher_io_token") != token
            or _request_fingerprint(attrs) != fingerprint):
        return "stale"
    unavailable_result = (not isinstance(result, Mapping)
                          or result.get("verdict") == "unavailable")
    if (error is not None or unavailable_result) and int(
            attrs.get("teacher_attempt_count") or 0) < MAX_ASYNC_QWEN_ATTEMPTS:
        retry_count = max(0, int(attrs.get("teacher_retry_count") or 0)) + 1
        adapter.inner.set_attr(request, "status", "requested")
        adapter.inner.set_attr(request, "teacher_io_token", None)
        adapter.inner.set_attr(request, "teacher_retry_count", retry_count)
        adapter.inner.set_attr(request, "teacher_retry_after",
                               time.time() + ASYNC_QWEN_RETRY_DELAY_SECONDS)
        failure_kind = (type(error).__name__ if error is not None
                        else "unavailable_evidence")
        adapter.inner.set_attr(request, "failure_kind", failure_kind[:80])
        return "retry_wait"
    if error is not None or not isinstance(result, Mapping):
        payload = _unavailable_evidence("llm")
        payload["teacher_source"] = "arcangel:qwen4-35b-a3b"
        payload["verification_policy"] = "independent_witness"
        payload["failure_kind"] = type(error).__name__ if error is not None else "invalid_result"
    else:
        payload = dict(result)
    evidence = adapter.s.add_node(
        "TeacherEvidence", _evidence_attrs("llm", attrs, payload))
    adapter.inner.add_edge_unchecked(request, "has_evidence", evidence)
    for receipt in payload.get("tool_receipts", [])[:3]:
        if not isinstance(receipt, Mapping):
            continue
        name = str(receipt.get("tool_name") or "")[:80]
        status = str(receipt.get("status") or "unknown")[:32]
        args_digest = str(receipt.get("arguments_sha256") or "")
        output_digest = str(receipt.get("output_sha256") or "")
        if (not name or len(args_digest) != 64 or len(output_digest) != 64
                or any(ch not in "0123456789abcdef" for ch in args_digest + output_digest)):
            continue
        tool_receipt = adapter.s.add_node("TeacherToolReceipt", {
            "tool_name": name, "status": status,
            "arguments_sha256": args_digest,
            "output_sha256": output_digest,
            "output_bytes": max(0, min(int(receipt.get("output_bytes") or 0), 32_000)),
            "elapsed_ms": max(0, min(int(receipt.get("elapsed_ms") or 0), 600_000)),
            "access_policy": str(receipt.get("access_policy") or "")[:80],
            "teacher_source": "arcangel:qwen4-35b-a3b",
        })
        adapter.inner.add_edge_unchecked(evidence, "has_tool_receipt", tool_receipt)
    _materialize_candidates(
        adapter, evidence, "llm", payload,
        question_kind=str(attrs.get("question_kind") or ""),
        request_revision=int(attrs.get("request_revision") or 1))
    status = "completed" if payload.get("verdict") != "unavailable" else "unavailable"
    adapter.inner.set_attr(request, "status", status)
    adapter.inner.set_attr(request, "teacher_io_token", None)
    adapter.inner.set_attr(request, "teacher_retry_after", None)
    if error is not None:
        adapter.inner.set_attr(request, "failure_kind", type(error).__name__)
    else:
        adapter.inner.set_attr(request, "failure_kind", None)
    return status


def _resolve_shadow(adapter: Any, attrs: Mapping[str, Any]) \
        -> ShadowInterpretationEvidence | None:
    teacher = _remote_teacher(adapter)
    if teacher is None:
        return None
    question = ShadowInterpretationQuestion(
        utterance=str(attrs.get("instruction_context") or ""),
        local_interpretation={
            "speech_act": str(attrs.get("local_speech_act") or ""),
            "predicate": str(attrs.get("question_predicate") or ""),
            "content": str(attrs.get("question_content") or ""),
            "dispatch_path": str(attrs.get("local_dispatch_path") or ""),
            "intent": str(attrs.get("local_intent") or ""),
            "topic": str(attrs.get("local_topic") or ""),
        },
        context_projection={"origin": str(attrs.get("origin") or "agent")},
    )
    try:
        result = teacher.interpret(question)
    except Exception:
        return None
    return result if isinstance(result, ShadowInterpretationEvidence) else None


def scan_and_teach(adapter: Any, *, only_request: Any = None) -> int:
    """Serve graph-selected teacher requests and attach evidence nodes.

    The daemon owns HostActionRequest/HostActionReceipt state. This function
    owns only TeacherRequest status and its ``has_evidence`` graph product.
    """
    selected = _selected_teacher_requests(adapter)
    if only_request is not None:
        selected.intersection_update({only_request})
    if not selected:
        return 0
    completed = 0
    for request in list(adapter.s.nodes("TeacherRequest")):
        if request not in selected or not _has_node(adapter, request):
            continue
        request_attrs = _attrs(adapter, request)
        if request_attrs.get("status") != "requested":
            continue
        tier = str(request_attrs.get("teacher_tier") or "")
        if tier == "llm" and request_attrs.get("question_kind") == "shadow_request_interpretation":
            shadow = _resolve_shadow(adapter, request_attrs)
            if shadow is None:
                adapter.inner.set_attr(request, "status", "unavailable")
                completed += 1
                continue
            evidence = adapter.s.add_node(
                "TeacherEvidence", _shadow_evidence_attrs(tier, request_attrs, shadow))
            adapter.inner.add_edge_unchecked(request, "has_evidence", evidence)
            _materialize_shadow_evidence(adapter, evidence, shadow)
            adapter.inner.set_attr(request, "status", "completed")
            completed += 1
            continue
        local_subject, structured_question = _questions_from_request(request_attrs)
        result = _resolve_tier(adapter, tier, local_subject, structured_question)
        evidence = adapter.s.add_node("TeacherEvidence", _evidence_attrs(tier, request_attrs, result))
        adapter.inner.add_edge_unchecked(request, "has_evidence", evidence)
        _materialize_candidates(
            adapter, evidence, tier, result,
            question_kind=str(request_attrs.get("question_kind") or ""),
            request_revision=int(request_attrs.get("request_revision") or 1))
        adapter.inner.set_attr(request, "status", "completed" if result["verdict"] != "unavailable" else "unavailable")
        completed += 1
    return completed


__all__ = ["scan_and_teach"]
