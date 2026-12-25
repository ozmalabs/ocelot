"""Ingest independent dialogue evaluations into Jabberwock's profile graph.

The evaluator supplies observed outcomes only. Jabberwock's graph retains the
batch, derives open reply-quality concerns from failures, and its existing
self-promotion/TeacherRequest path chooses what to work on next.
"""
from __future__ import annotations

import datetime
import hashlib
import json
import re
from typing import Any


_SCHEMAS = {
    "jabberwock_bulk_conversation_panel.v1",
    "jabberwock_bulk_conversation_panel.v2",
    "jabberwock_bulk_conversation_panel.v3",
    "jabberwock_bulk_conversation_panel.v4",
    "jabberwock_bulk_conversation_panel.v5",
}
# The broad panel currently emits 53 component and whole-turn rows. Leave room
# for additional held-out planning, writing, topic-shift, and code follow-up
# trajectories while keeping each graph ingestion bounded.
_MAX_CASES = 128
_MAX_TEXT = 2400


def _digest(value: Any) -> str:
    payload = json.dumps(value, sort_keys=True, ensure_ascii=False,
                         separators=(",", ":"), default=str)
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


_STABLE_DIMENSIONS = {
    "grounded fact extraction": "multi-ask grounded fact extraction",
    "grounded quantity aggregation": "multi-ask grounded quantity aggregation",
    "requested name-count formatting": "multi-ask grounded mapping format",
}
_SHARED_ACTIONABLE_ROUTE_DIMENSION = "cross-family actionable request routing"
_SHARED_ACK_ROUTE = "bulk_conversation_intent_preservation"


def _canonical_dimension(value: Any) -> str:
    """Keep evaluator dimensions stable across held-out scenario wording."""
    dimension = " ".join(str(value or "").split())
    if dimension in _STABLE_DIMENSIONS.values():
        return dimension
    for old_suffix, stable in _STABLE_DIMENSIONS.items():
        if re.fullmatch(r"multi-ask grounded_note_[a-z0-9_]+: "
                        + re.escape(old_suffix), dimension):
            return stable
    aliases = {
        "multi-ask arithmetic from supplied context":
            "multi-ask grounded quantity aggregation",
        "multi-ask requested name-count format":
            "multi-ask grounded mapping format",
        "whole-turn same-family code completeness":
            "whole-turn same-family code solution completeness",
        "whole-turn grounded extraction, arithmetic, and format":
            "whole-turn grounded multi-step completion",
    }
    if dimension in aliases:
        return aliases[dimension]
    if re.fullmatch(r"whole-turn grounded_note_[a-z0-9_]+ completion", dimension):
        return "whole-turn grounded multi-step completion"
    return dimension


def _dispatch_trace(value: Any) -> dict | None:
    """Accept only compact, typed route evidence from the isolated evaluator."""
    if not isinstance(value, dict):
        return None
    result = {"reply_from": str(value.get("reply_from") or "")[:80]}
    for field in ("intent", "parse"):
        item = value.get(field)
        if isinstance(item, dict):
            result[field] = {str(key)[:40]: str(entry)[:120]
                             for key, entry in list(item.items())[:8]
                             if entry is not None}
    goal_kinds = value.get("goal_kinds")
    if isinstance(goal_kinds, list):
        result["goal_kinds"] = [str(item)[:80] for item in goal_kinds[:8]]
    concerns = value.get("concerns")
    if isinstance(concerns, list):
        result["concerns"] = [{
            "kind": str(item.get("kind") or "")[:80],
            "source": str(item.get("source") or "")[:80],
            "content": str(item.get("content") or "")[:360],
        } for item in concerns[:4] if isinstance(item, dict)]
    for field in ("reply_commitment", "answer_commitment"):
        item = value.get(field)
        if isinstance(item, dict):
            result[field] = {str(key)[:40]: str(entry)[:120]
                             for key, entry in list(item.items())[:8]
                             if entry is not None and isinstance(
                                 entry, (str, int, float, bool))}
    return result


def _dispatch_line(trace: dict | None) -> str:
    if not trace:
        return ""
    intent = trace.get("intent") or {}
    parse = trace.get("parse") or {}
    parse_path = (parse.get("comp_dispatch_path") or parse.get("kind")
                  or "unknown")
    parse_intent = parse.get("comp_intent") or intent.get("kind") or "unknown"
    return ("dispatch evidence: "
            f"reply_from={trace.get('reply_from') or 'unknown'}, "
            f"path={parse_path}, intent={parse_intent}, "
            f"route={parse.get('communication_route') or 'unknown'}, "
            f"goals={','.join(trace.get('goal_kinds') or []) or 'none'}")


def _observed_dialogue(value: Any) -> list[dict[str, str]]:
    """Validate an ordered user/Jabberwock transcript from an isolated panel."""
    if not isinstance(value, list):
        return []
    result = []
    for message in value[:12]:
        if not isinstance(message, dict):
            continue
        role = message.get("role")
        text = message.get("text")
        if role not in {"user", "assistant"} or not isinstance(text, str):
            continue
        text = " ".join(text.split())
        if text:
            result.append({"role": role, "text": text[:_MAX_TEXT]})
    return result


def _clip_dialogue_message(text: str, limit: int) -> str:
    if len(text) <= limit:
        return text
    if limit <= 8:
        return text[:limit]
    head = (limit - 5) // 2
    return text[:head] + " [...] " + text[-(limit - head - 7):]


def _concern_content(row: dict) -> str:
    """Put bounded observed dialogue in the teacher-facing concern text.

    The full validated transcript is also stored on its graph case. This
    compact rendering fits the existing bounded concern-to-teacher envelope.
    It contains observed replies, never evaluator expectations.
    """
    dialogue = row.get("observed_dialogue") or []
    if dialogue:
        labels = {"user": "U", "assistant": "J"}
        # Keep the selected concern within the existing 800-character
        # selection envelope. Reserve more of the compact transcript for the
        # failed turn and its observed reply; retain earlier turns as context.
        transcript_budget = 380
        tail_count = min(2, len(dialogue))
        prior_count = len(dialogue) - tail_count
        tail_budget = (int(transcript_budget * 0.58)
                       if prior_count else transcript_budget)
        tail_cap = tail_budget // tail_count
        prior_cap = ((transcript_budget - tail_budget) // prior_count
                     if prior_count else tail_cap)
        transcript = " | ".join(
            f"{labels[message['role']]}: "
            f"{_clip_dialogue_message(message['text'], tail_cap if index >= prior_count else prior_cap)}"
            for index, message in enumerate(dialogue))
        return (
            f"Independent Qwen-free trajectory gap: {row['dimension'][:80]}; "
            f"failure={row['failure'][:80] or 'required behavior missing'}. "
            "Observed turns through the failed turn (U=user, J=Jabberwock; "
            f"not evaluator answers): {transcript}"
        )[:760]
    prior_turns = row.get("prior_turns") or (
        [row["prior_turn"]] if row.get("prior_turn") else [])
    return (
        f"Independent Qwen-free dialogue replay found a {row['dimension']} gap. "
        f"Earlier turns: {json.dumps(prior_turns, ensure_ascii=False)} "
        f"Current prompt: {row['prompt']} Actual reply: {row['reply']} "
        f"Failure: {row['failure'] or 'the expected behavior was not present'}. "
        "Choose a reusable conversation ability and test it on different "
        "wording and content; this one example is not a lesson."
    )[:_MAX_TEXT]


def _record_shared_actionable_route_concern(adapter: Any, batch: Any,
                                           rows: list[dict], *,
                                           batch_id: int,
                                           checkpoint_hash: str,
                                           report: dict | None = None) -> int | None:
    """Promote repeated cross-family assertion echoes as one observed gap.

    This does not choose a lesson or claim the downstream faculties exist. It
    records a common route signature from independent failures so Jabberwock's
    own curriculum selector can compare an upstream dispatch improvement with
    the separately filed task-family concerns.
    """
    matches = []
    for row in rows:
        trace = row.get("dispatch_trace") or {}
        parse = trace.get("parse") or {}
        dimension = str(row.get("dimension") or "")
        reply = " ".join(str(row.get("reply") or "").split())
        if (row.get("passed") or not dimension.startswith("conversation ")
                or parse.get("communication_route") != _SHARED_ACK_ROUTE
                or not reply.casefold().startswith("i hear that request:")):
            continue
        matches.append(row)
    dimensions = list(dict.fromkeys(str(row["dimension"]) for row in matches))
    qualifying = len(dimensions) >= 4

    existing = next((node for node in adapter.s.nodes("SelfConcern")
                     if adapter.s.has_node(node)
                     and adapter.s.node(node)["attrs"].get("source")
                     == "independent_evaluation"
                     and adapter.s.node(node)["attrs"].get(
                         "evaluation_dimension")
                     == _SHARED_ACTIONABLE_ROUTE_DIMENSION), None)
    old = adapter.s.node(existing)["attrs"] if existing is not None else {}
    # A delayed duplicate of an older panel must not reopen or resolve a
    # concern that already reflects a newer independent batch.
    if int(old.get("latest_evaluation_batch_id") or 0) > batch_id:
        return None

    def add_edge_once(source: Any, relation: str, target: Any) -> None:
        if any(int(node.value) == int(target.value)
               for node in adapter.inner.neighbours(source, relation)):
            return
        adapter.inner.add_edge_unchecked(source, relation, target)

    if not qualifying:
        if existing is not None:
            attrs = old
            if (attrs.get("status") in {"noted", "promoted"}
                    and int(attrs.get("latest_evaluation_batch_id") or 0)
                    < batch_id):
                adapter.inner.set_attr(existing, "status", "resolved")
                adapter.inner.set_attr(existing, "evaluation_passed", True)
                adapter.inner.set_attr(
                    existing, "evaluation_checkpoint_sha256", checkpoint_hash)
                adapter.inner.set_attr(
                    existing, "latest_evaluation_batch_id", batch_id)
                _record_resolution_evidence(
                    adapter, existing, _SHARED_ACTIONABLE_ROUTE_DIMENSION,
                    batch_id, report or {"checkpoint_sha256": checkpoint_hash},
                    reason="shared_actionable_route_no_longer_recurring",
                    passed=len(rows), total=len(rows))
        return None

    representative = matches[0]
    route_counts: dict[str, int] = {}
    for row in matches:
        parse = (row.get("dispatch_trace") or {}).get("parse") or {}
        route = str(parse.get("communication_route") or "unknown")
        route_counts[route] = route_counts.get(route, 0) + 1
    examples = [
        {"dimension": row["dimension"],
         "scenario": row.get("scenario", ""),
         "prompt": str(row.get("prompt") or "")[:360],
         "reply": str(row.get("reply") or "")[:240],
         "failure": str(row.get("failure") or "")[:160],
         "dispatch_trace": row.get("dispatch_trace") or {}}
        for row in matches[:6]
    ]
    content = (
        f"Independent Qwen-free dialogue replay found a shared cross-family "
        f"actionable-request routing gap: {len(dimensions)} distinct everyday "
        f"conversation dimensions returned a generic acknowledgement through "
        f"the same route signature {route_counts}. Diagnose whether one "
        "graph-selected dispatch capability can prevent action requests from "
        "falling through to declarative assertion. Treat downstream task "
        "faculties as separate unless evidence shows they already exist. "
        f"Observed failures: {json.dumps(examples, ensure_ascii=False)}"
    )[:2400]
    case_key = _digest({
        "batch_id": batch_id,
        "dimension": _SHARED_ACTIONABLE_ROUTE_DIMENSION,
        "case_keys": [_digest({"dimension": row["dimension"],
                               "prompt": row["prompt"]}) for row in matches],
    })
    recurrence = 1
    status = "noted"
    if existing is not None:
        recurrence = int(old.get("evaluation_recurrence_count") or 1)
        if int(old.get("latest_evaluation_batch_id") or 0) != batch_id:
            recurrence += 1
        status = ("noted" if old.get("status") == "resolved"
                  else old.get("status") or "noted")
        concern = existing
        for key, value in {
            "status": status,
            "priority": 4,
            "predicate": _SHARED_ACTIONABLE_ROUTE_DIMENSION,
            "evaluation_dimension": _SHARED_ACTIONABLE_ROUTE_DIMENSION,
            "evaluation_case_key": case_key,
            "evaluation_checkpoint_sha256": checkpoint_hash,
            "latest_evaluation_batch_id": batch_id,
            "evaluation_recurrence_count": recurrence,
            "evaluation_failure": "shared_cross_family_assertion_fallback",
            "evaluation_dispatch_trace": (
                representative.get("dispatch_trace") or {}),
            "evaluation_shared_failure_dimensions": dimensions,
            "evaluation_route_signature": _SHARED_ACK_ROUTE,
            "content": content,
        }.items():
            adapter.inner.set_attr(concern, key, value)
    else:
        concern = adapter.s.add_node("SelfConcern", {
            "kind": "reply_quality", "source": "independent_evaluation",
            "status": status, "priority": 4,
            "predicate": _SHARED_ACTIONABLE_ROUTE_DIMENSION,
            "evaluation_dimension": _SHARED_ACTIONABLE_ROUTE_DIMENSION,
            "evaluation_case_key": case_key,
            "evaluation_checkpoint_sha256": checkpoint_hash,
            "latest_evaluation_batch_id": batch_id,
            "evaluation_recurrence_count": recurrence,
            "evaluation_failure": "shared_cross_family_assertion_fallback",
            "evaluation_dispatch_trace": (
                representative.get("dispatch_trace") or {}),
            "evaluation_shared_failure_dimensions": dimensions,
            "evaluation_route_signature": _SHARED_ACK_ROUTE,
            "content": content,
        })
        adapter.inner.add_edge_unchecked(adapter.agent, "has_self_concern", concern)
    add_edge_once(batch, "produced_concern", concern)
    case_by_key = {
        adapter.s.node(node)["attrs"].get("case_key"): node
        for node in adapter.inner.neighbours(batch, "contains_case")
        if adapter.s.has_node(node)
    }
    for row in matches:
        row_key = _digest({"evaluation_key": adapter.s.node(batch)["attrs"].get(
            "evaluation_key"), "dimension": row["dimension"],
            "prompt": row["prompt"]})
        case = case_by_key.get(row_key)
        if case is not None:
            add_edge_once(case, "grounds_self_concern", concern)
    return int(concern.value)


def _record_resolution_evidence(adapter: Any, concern: Any, dimension: str,
                                batch_id: int, report: dict, *,
                                reason: str, passed: int, total: int) -> int:
    """Record bounded graph provenance for a mechanically resolved concern."""
    evidence_key = (
        f"ConcernResolutionEvidence:{int(concern.value)}:"
        f"{str(report.get('checkpoint_sha256') or '')[:16]}:"
        f"{str(dimension)[:120]}:{batch_id}")
    existing = next((node for node in adapter.s.nodes("ConcernResolutionEvidence")
                     if adapter.s.has_node(node)
                     and adapter.s.node(node)["attrs"].get("evidence_key")
                     == evidence_key), None)
    if existing is None:
        existing = adapter.s.add_node("ConcernResolutionEvidence", {
            "schema": "concern_resolution_evidence.v1",
            "evidence_key": evidence_key,
            "concern_id": int(concern.value),
            "dimension": dimension,
            "classification_reason": reason,
            "evaluator_id": "qwen_bulk_conversation_panel",
            "evaluator_revision": str(report.get("evaluator_revision") or ""),
            "evaluation_checkpoint_sha256": str(
                report.get("checkpoint_sha256") or "").lower(),
            "evaluation_batch_id": int(batch_id),
            "dimension_cases_passed": int(passed),
            "dimension_cases_total": int(total),
            "resolution": "demonstrated_resolved_by_current_evaluation",
            "created_at": datetime.datetime.now(
                datetime.timezone.utc).isoformat(),
        })
        adapter.inner.add_edge_unchecked(
            adapter.agent, "has_concern_resolution_evidence", existing)
    if not any(int(node.value) == int(concern.value)
               for node in adapter.inner.neighbours(
                   existing, "resolves_self_concern")):
        adapter.inner.add_edge_unchecked(
            existing, "resolves_self_concern", concern)
    for key, value in {
        "resolution": "demonstrated_resolved_by_current_evaluation",
        "resolution_evidence_id": int(existing.value),
        "resolution_dimension": dimension,
        "resolution_evaluator_revision": str(
            report.get("evaluator_revision") or ""),
        "resolution_checkpoint_sha256": str(
            report.get("checkpoint_sha256") or "").lower(),
        "resolved_at": datetime.datetime.now(
            datetime.timezone.utc).isoformat(),
    }.items():
        adapter.inner.set_attr(concern, key, value)
    return int(existing.value)


def ingest(adapter: Any, report: Any) -> dict:
    """Store a validated panel and open one graph concern per unresolved gap."""
    if not isinstance(report, dict) or report.get("schema") not in _SCHEMAS:
        return {"ok": False, "error": "unsupported conversation panel schema"}
    checkpoint_hash = report.get("checkpoint_sha256")
    if (not isinstance(checkpoint_hash, str) or len(checkpoint_hash) != 64
            or any(char not in "0123456789abcdef" for char in checkpoint_hash.lower())):
        return {"ok": False, "error": "invalid checkpoint_sha256"}
    cases = report.get("cases")
    if not isinstance(cases, list) or not cases or len(cases) > _MAX_CASES:
        return {"ok": False, "error": f"cases must contain 1 to {_MAX_CASES} panel rows"}
    normalized = []
    for row in cases:
        if (not isinstance(row, dict) or not isinstance(row.get("dimension"), str)
                or not isinstance(row.get("prompt"), str)
                or not isinstance(row.get("reply"), str)
                or not isinstance(row.get("passed"), bool)):
            return {"ok": False, "error": "malformed conversation panel case"}
        normalized.append({
            "dimension": _canonical_dimension(row["dimension"])[:160],
            "scenario": str(row.get("scenario") or "")[:100],
            "prior_turn": str(row.get("prior_turn") or "").strip()[:_MAX_TEXT],
            "prior_turns": [str(value).strip()[:_MAX_TEXT]
                            for value in (row.get("prior_turns") or [])[:6]
                            if isinstance(value, str)],
            "observed_dialogue": _observed_dialogue(
                row.get("observed_dialogue")),
            "prompt": row["prompt"].strip()[:_MAX_TEXT],
            "reply": row["reply"].strip()[:_MAX_TEXT],
            "passed": row["passed"],
            "failure": str(row.get("failure") or "")[:240],
            "dispatch_trace": _dispatch_trace(row.get("dispatch_trace")),
        })
    evaluation_key = _digest({"checkpoint_sha256": checkpoint_hash,
                              "evaluator_revision": str(
                                  report.get("evaluator_revision") or "v1")[:120],
                              "cases": normalized})
    existing = next((node for node in adapter.s.nodes("ConversationEvaluationBatch")
                     if adapter.s.has_node(node)
                     and adapter.s.node(node)["attrs"].get("evaluation_key")
                     == evaluation_key), None)
    if existing is not None:
        shared_concern_id = _record_shared_actionable_route_concern(
            adapter, existing, normalized, batch_id=int(existing.value),
            checkpoint_hash=checkpoint_hash.lower(), report=report)
        concern_ids = [int(node.value) for node in
                       adapter.inner.neighbours(existing, "produced_concern")
                       if adapter.s.has_node(node)]
        if (shared_concern_id is not None
                and shared_concern_id not in concern_ids):
            concern_ids.append(shared_concern_id)
        return {"ok": True, "duplicate": True,
                "batch_id": int(existing.value),
                "concern_ids": concern_ids}

    passed = sum(row["passed"] for row in normalized)
    no_response_rows = [row for row in normalized
                        if "error: no communicative response could be generated"
                        in row["reply"].casefold()]
    batch = adapter.s.add_node("ConversationEvaluationBatch", {
        "schema": "conversation_evaluation_batch.v1",
        "source_schema": report["schema"],
        "evaluation_key": evaluation_key,
        "evaluator_revision": str(report.get("evaluator_revision") or "")[:120],
        "checkpoint_sha256": checkpoint_hash.lower(),
        "evaluated_at": str(report.get("evaluated_at") or "")[:80],
        "transport": str(report.get("transport") or "")[:100],
        "teacher_available": bool(report.get("teacher_available")),
        "passed_cases": passed,
        "total_cases": len(normalized),
        "no_response_cases": len(no_response_rows),
        "response_available_cases": len(normalized) - len(no_response_rows),
        "status": "recorded",
    })
    adapter.inner.add_edge_unchecked(
        adapter.agent, "observed_conversation_evaluation", batch)

    concern_ids = []
    failed_dimensions = {row["dimension"] for row in normalized if not row["passed"]}
    passed_dimensions = {row["dimension"] for row in normalized if row["passed"]}
    for row in normalized:
        case_key = _digest({"evaluation_key": evaluation_key,
                            "dimension": row["dimension"],
                            "prompt": row["prompt"]})
        case = adapter.s.add_node("ConversationEvaluationCase", {
            "schema": "conversation_evaluation_case.v1",
            "case_key": case_key,
            "dimension": row["dimension"],
            "scenario": row["scenario"],
            "prior_turn": row["prior_turn"],
            "prior_turns": row["prior_turns"],
            "observed_dialogue": row["observed_dialogue"],
            "prompt": row["prompt"],
            "reply": row["reply"],
            "passed": row["passed"],
            "failure": row["failure"],
            "dispatch_trace": row["dispatch_trace"] or {},
        })
        adapter.inner.add_edge_unchecked(batch, "contains_case", case)
        if row["passed"]:
            continue

        concern = next((node for node in adapter.s.nodes("SelfConcern")
                        if adapter.s.has_node(node)
                        and adapter.s.node(node)["attrs"].get("source")
                        == "independent_evaluation"
                        and _canonical_dimension(adapter.s.node(node)["attrs"].get(
                            "evaluation_dimension")) == row["dimension"]
                        and adapter.s.node(node)["attrs"].get("status")
                        in {"noted", "promoted"}), None)
        if concern is None:
            content = _concern_content(row)
            trace_line = _dispatch_line(row["dispatch_trace"])
            if trace_line:
                content = (content[:-1] + " " + trace_line + ".")[:_MAX_TEXT]
            concern = adapter.s.add_node("SelfConcern", {
                "kind": "reply_quality",
                "source": "independent_evaluation",
                "status": "noted",
                "priority": 1,
                "predicate": row["dimension"],
                "evaluation_dimension": row["dimension"],
                "evaluation_case_key": case_key,
                "evaluation_checkpoint_sha256": checkpoint_hash.lower(),
                "evaluation_failure": row["failure"],
                "evaluation_dispatch_trace": row["dispatch_trace"] or {},
                "latest_evaluation_batch_id": int(batch.value),
                "evaluation_recurrence_count": 1,
                "observed_dialogue": row["observed_dialogue"],
                "content": content,
            })
            adapter.inner.add_edge_unchecked(
                adapter.agent, "has_self_concern", concern)
        else:
            # Keep the concern live with the newest independent checkpoint.
            # The selector uses this digest to allow a new curriculum attempt
            # only after fresh evaluation evidence exists.
            attrs = adapter.s.node(concern)["attrs"]
            for key, value in {
                "evaluation_dimension": row["dimension"],
                "evaluation_case_key": case_key,
                "evaluation_checkpoint_sha256": checkpoint_hash.lower(),
                "evaluation_failure": row["failure"],
                "observed_dialogue": row["observed_dialogue"],
                "content": _concern_content(row),
                "latest_evaluation_batch_id": int(batch.value),
                "evaluation_recurrence_count": int(
                    attrs.get("evaluation_recurrence_count") or 1) + 1,
            }.items():
                adapter.inner.set_attr(concern, key, value)
            if row["dispatch_trace"]:
                adapter.inner.set_attr(
                    concern, "evaluation_dispatch_trace", row["dispatch_trace"])
        concern_ids.append(int(concern.value))
        adapter.inner.add_edge_unchecked(case, "grounds_self_concern", concern)
        adapter.inner.add_edge_unchecked(batch, "produced_concern", concern)

    # A dimension is resolved only when every fresh held-out case in that
    # dimension passes. This records post-reload transfer in the profile and
    # keeps an isolated pass from hiding another failed wording variant.
    for dimension in passed_dimensions - failed_dimensions:
        for concern in adapter.s.nodes("SelfConcern"):
            if (not adapter.s.has_node(concern)
                    or adapter.s.node(concern)["attrs"].get("source")
                    != "independent_evaluation"
                    or adapter.s.node(concern)["attrs"].get(
                        "evaluation_dimension") is None
                    or _canonical_dimension(adapter.s.node(concern)["attrs"].get(
                        "evaluation_dimension")) != dimension
                    or adapter.s.node(concern)["attrs"].get("status")
                    not in {"noted", "promoted"}):
                continue
            adapter.inner.set_attr(concern, "status", "resolved")
            adapter.inner.set_attr(
                concern, "evaluation_checkpoint_sha256", checkpoint_hash.lower())
            adapter.inner.set_attr(
                concern, "latest_evaluation_batch_id", int(batch.value))
            adapter.inner.set_attr(concern, "evaluation_passed", True)
            adapter.inner.set_attr(concern, "evaluation_failure", "")
            dim_total = sum(1 for row in normalized
                            if row["dimension"] == dimension)
            _record_resolution_evidence(
                adapter, concern, dimension, int(batch.value), report,
                reason="passed_evaluator_dimension",
                passed=dim_total, total=dim_total)

    if not no_response_rows:
        for concern in adapter.s.nodes("SelfConcern"):
            if (not adapter.s.has_node(concern)
                    or adapter.s.node(concern)["attrs"].get("source")
                    != "independent_evaluation"
                    or adapter.s.node(concern)["attrs"].get(
                        "evaluation_dimension")
                    != "response generation availability"
                    or adapter.s.node(concern)["attrs"].get("status")
                    not in {"noted", "promoted"}):
                continue
            adapter.inner.set_attr(concern, "status", "resolved")
            adapter.inner.set_attr(
                concern, "evaluation_checkpoint_sha256", checkpoint_hash.lower())
            adapter.inner.set_attr(
                concern, "latest_evaluation_batch_id", int(batch.value))
            adapter.inner.set_attr(concern, "evaluation_passed", True)
            adapter.inner.set_attr(concern, "evaluation_failure", "")
            _record_resolution_evidence(
                adapter, concern, "response generation availability",
                int(batch.value), report,
                reason="zero_no_response_cases",
                passed=len(normalized), total=len(normalized))

    # A repeated terminal no-response surface across unrelated dimensions is a
    # shared availability failure. Preserve it as a curriculum target so
    # Jabberwock can address the common turn boundary before teaching each
    # downstream skill separately.
    if len(no_response_rows) >= 2:
        dimension = "response generation availability"
        case_key = _digest({
            "evaluation_key": evaluation_key,
            "dimension": dimension,
            "case_count": len(no_response_rows),
        })
        examples = " | ".join(
            f"{row['dimension']}: {row['prompt'][:180]}"
            for row in no_response_rows[:4])
        dispatch_examples = " | ".join(dict.fromkeys(
            _dispatch_line(row["dispatch_trace"])
            for row in no_response_rows if row["dispatch_trace"]))
        content = (
            f"Independent Qwen-free evaluation found the same terminal response "
            f"failure in {len(no_response_rows)}/{len(normalized)} unrelated "
            f"dialogue cases: 'ERROR: no communicative response could be generated'. "
            f"Examples: {examples}. Diagnose the shared response-generation or "
            "dispatch boundary before proposing downstream conversation skills; "
            "verify on different prompts after checkpoint reload. "
            + dispatch_examples
        )[:_MAX_TEXT]
        concern = next((node for node in adapter.s.nodes("SelfConcern")
                        if adapter.s.has_node(node)
                        and adapter.s.node(node)["attrs"].get("source")
                        == "independent_evaluation"
                        and adapter.s.node(node)["attrs"].get("evaluation_dimension")
                        == dimension
                        and adapter.s.node(node)["attrs"].get("status")
                        in {"noted", "promoted"}), None)
        values = {
            "kind": "reply_quality", "source": "independent_evaluation",
            "status": "noted", "priority": 4, "predicate": dimension,
            "evaluation_dimension": dimension,
            "evaluation_case_key": case_key,
            "evaluation_checkpoint_sha256": checkpoint_hash.lower(),
            "evaluation_failure": "no_communicative_response",
            "evaluation_no_response_count": len(no_response_rows),
            "evaluation_dispatch_trace": next((
                row["dispatch_trace"] for row in no_response_rows
                if row["dispatch_trace"]), {}),
            "evaluation_total_cases": len(normalized),
            "evaluation_recurrence_count": 1,
            "latest_evaluation_batch_id": int(batch.value),
            "content": content,
        }
        if concern is None:
            concern = adapter.s.add_node("SelfConcern", values)
            adapter.inner.add_edge_unchecked(
                adapter.agent, "has_self_concern", concern)
        else:
            attrs = adapter.s.node(concern)["attrs"]
            values["evaluation_recurrence_count"] = int(
                attrs.get("evaluation_recurrence_count") or 0) + 1
            for key, value in values.items():
                adapter.inner.set_attr(concern, key, value)
        if int(concern.value) not in concern_ids:
            concern_ids.append(int(concern.value))
        adapter.inner.add_edge_unchecked(batch, "produced_concern", concern)

    shared_concern_id = _record_shared_actionable_route_concern(
        adapter, batch, normalized, batch_id=int(batch.value),
        checkpoint_hash=checkpoint_hash.lower(), report=report)
    if (shared_concern_id is not None
            and shared_concern_id not in concern_ids):
        concern_ids.append(shared_concern_id)

    return {"ok": True, "duplicate": False,
            "batch_id": int(batch.value), "evaluation_key": evaluation_key,
            "passed_cases": passed, "total_cases": len(normalized),
            "concern_ids": concern_ids}
