"""Mechanical observation and replay support for local (teacher-free) lessons.

The host adapter only records what it parsed and observed: the preserved
semantic alternatives, the structurally selected target, and any subsequent
local dialogue correction. Native seed rules in ``seeds/local_lesson_learning.json``
decide whether evidence is discrepant, derive the reusable selector through
held shape terms (AntiUnify / AntiUnifyWitness), stage a LessonCandidate, and
adopt or reject the learned binding after independent replay.

Nothing here chooses a lesson, selects a target, or writes expected answers
into the agent graph. Independent replay runs a frozen candidate in disposable
file-isolated copies; only pass/fail facts and actual observed outputs are
recorded on the graph. Expected labels stay in the host-side frozen manifest.
"""
from __future__ import annotations

import hashlib
import json
import os
import tempfile
from pathlib import Path
from typing import Any


EVALUATOR_ID = "local_target_binding_replay.v1"
EVALUATOR_ID_V2 = "local_target_binding_replay.v2"
OPERATION = "select_target_candidate_by_learned_shape"
OBSERVATION_TYPE = "LocalLearningObservation"
CANDIDATE_TYPE = "LocalTargetCandidate"
CORRECTION_TYPE = "LocalTargetCorrection"
ORIGIN_TYPE = "LocalLessonOrigin"
PROPOSAL_TYPE = "LocalBindingProposal"


def _message_id(mid: Any) -> int:
    return int(getattr(mid, "value", mid))


def _text(value: Any) -> str:
    if isinstance(value, str):
        return value
    if isinstance(value, bytes):
        return value.decode("utf-8", "replace")
    if isinstance(value, dict):
        payload = value.get("payload")
        if isinstance(payload, str):
            try:
                return bytes.fromhex(payload).decode("utf-8", "replace")
            except ValueError:
                return str(payload)
    return "" if value is None else str(value)


def _policy(adapter: Any):
    try:
        policies = list(adapter.s.nodes("LessonOriginationPolicy"))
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


def _materialize_target_candidates(adapter: Any, mid: Any, candidates: list,
                                   observation: Any | None = None) -> None:
    """Write preserved candidates onto the message for native binding rules."""
    try:
        if list(adapter.inner.neighbours(mid, "has_action_target_candidate")):
            return
    except Exception:
        return
    for item in candidates:
        if not isinstance(item, dict):
            continue
        surface = str(item.get("surface") or "")
        surface_lower = str(item.get("surface_lower") or surface.casefold())
        if not surface:
            continue
        nominal_rank = int(item.get("nominal_rank") or 0)
        candidate = adapter.s.add_node(CANDIDATE_TYPE, {
            "surface": surface,
            "surface_lower": surface_lower,
            "role": str(item.get("role") or "").lower(),
            "pos": str(item.get("pos") or "").lower(),
            "order": int(item.get("order") or 0),
            "nominal_rank": nominal_rank,
            "nominal": 1 if nominal_rank else 0,
            "structural_role": str(item.get("structural_role") or ""),
            "selected": int(item.get("selected") or 0),
        })
        if observation is not None:
            adapter.inner.add_edge_unchecked(
                observation, "has_target_candidate", candidate)
        adapter.inner.add_edge_unchecked(
            mid, "has_action_target_candidate", candidate)


def observe_turn(adapter: Any, mid: Any, text: str, comp: Any) -> Any | None:
    """Project one parsed inbound turn as neutral, source-linked graph data.

    Runs only when a ``LessonOriginationPolicy`` node is present in the graph.
    This is mechanical evidence capture: candidates are copied verbatim from
    the language adapter's selected evidence, and no classification or target
    commitment happens here.
    """
    policy, policy_attrs = _policy(adapter)
    if policy is None:
        return None
    if mid is None or not adapter.s.has_node(mid):
        return None
    message = adapter.s.node(mid)
    message_id = _message_id(mid)
    if message.get("type") != "Message":
        return None
    ma = message.get("attrs") or {}
    if ma.get("from") != "interlocutor":
        return None
    observe_enabled = (
        float(policy_attrs.get("observe", 1.0) or 0.0) >= 1.0)
    if not observe_enabled:
        adopted_binding = any(
            adapter.s.has_node(node)
            and adapter.s.node(node)["attrs"].get("status") == "adopted"
            and adapter.s.node(node)["attrs"].get("operation")
            == "select_target_candidate_by_learned_shape"
            for node in adapter.s.nodes("LearnedInstructionConstruction"))
        if not adopted_binding:
            return None
        dispatch = ((getattr(comp, "dispatch", None) or {})
                    if comp is not None else {})
        candidates = (dispatch.get("language_evidence") or {}).get(
            "action_target_candidates") or []
        _materialize_target_candidates(adapter, mid, candidates)
        return None
    for existing in adapter.s.nodes(OBSERVATION_TYPE):
        if (adapter.s.has_node(existing)
                and int(adapter.s.node(existing)["attrs"].get(
                    "message_id") or -1) == message_id):
            return existing
    dispatch = (getattr(comp, "dispatch", None) or {}) if comp is not None else {}
    language = dispatch.get("language_evidence") or {}
    candidates = language.get("action_target_candidates") or []
    selected_surface = str(language.get("action_target") or "")
    observation = adapter.s.add_node(OBSERVATION_TYPE, {
        "schema": "local_learning_observation.v1",
        "message_id": message_id,
        "utterance": _text(text),
        "utterance_lower": " ".join(_text(text).casefold().split()),
        "has_candidates": 1 if candidates else 0,
        "candidate_count": len(candidates),
        "nominal_candidate_count": sum(
            1 for item in candidates
            if isinstance(item, dict) and int(item.get("nominal_rank") or 0)),
        "selected_surface": selected_surface,
        "selected_surface_lower": selected_surface.casefold(),
        "selected_role": str(language.get("action_target_role") or "").lower(),
        "selected_pos": str(language.get("action_target_pos") or "").lower(),
        "selected_order": language.get("action_target_order"),
        "selected_nominal_rank": language.get("action_target_nominal_rank"),
        "referent_status": language.get("referent_status"),
        "repair_evidence": language.get("repair_evidence"),
        "repair_focus": language.get("repair_focus"),
        "status": "observed",
        "classification": "unclassified",
        "provenance": "local_turn_observation",
        "source_message_id": message_id,
        "has_local_correction": 0,
    })
    adapter.inner.add_edge_unchecked(
        adapter.agent, "has_local_learning_observation", observation)
    adapter.inner.add_edge_unchecked(observation, "from_message", mid)
    event = _event_for_message(adapter, mid)
    if event is not None:
        adapter.inner.add_edge_unchecked(observation, "from_event", event)
    _materialize_target_candidates(adapter, mid, candidates, observation)
    return observation


def bounded_turn(adapter: Any, text: str, *, speaker: str = "FrozenEvaluator",
                 max_rounds: int = 20) -> tuple[Any, str | None]:
    """Run the actual ingest -> native settle -> release path for one turn.

    Matches the bounded release protocol used by the checkpoint trace and live
    transfer harnesses. No teacher service is invoked; transport is denied by
    the caller's audit hook and the teacher flag is forced off.
    """
    try:
        adapter.inner.set_attr(adapter.agent, "local_qwen_teacher_enabled", 0)
    except Exception:
        pass
    mid = adapter.ingest_turn(text, speaker=speaker)
    reply = None
    for _ in range(max_rounds):
        adapter.tick(max_steps=200)
        adapter.comprehend()
        try:
            adapter.settle_post_comprehension_authority([mid.value])
        except Exception:
            pass
        try:
            reply = adapter.release_graph_selected_response(mid)
        except Exception:
            reply = None
        if reply:
            break
    return mid, reply


def _candidate_count(adapter: Any) -> tuple[int, int]:
    try:
        lessons = len([node for node in adapter.s.nodes("LessonCandidate")
                       if adapter.s.has_node(node)])
    except Exception:
        lessons = 0
    try:
        teacher = len([node for node in adapter.s.nodes("TeacherRequest")
                       if adapter.s.has_node(node)])
    except Exception:
        teacher = 0
    return lessons, teacher


def _message_facts(adapter: Any, mid: Any,
                   released_reply: str | None = None) -> dict:
    message_attrs = adapter.s.node(mid)["attrs"]
    concerns = []
    for node in adapter.inner.in_neighbours(mid, "about_message"):
        if not adapter.s.has_node(node):
            continue
        if adapter.s.node(node).get("type") != "SelfConcern":
            continue
        concerns.append({
            "node_id": _message_id(node),
            "content": _text(adapter.s.node(node)["attrs"].get("content")),
            "status": adapter.s.node(node)["attrs"].get("status"),
        })
    replies = []
    for node in adapter.inner.in_neighbours(mid, "responds_to"):
        if not adapter.s.has_node(node):
            continue
        if adapter.s.node(node).get("type") != "Message":
            continue
        reply_attrs = adapter.s.node(node)["attrs"]
        reply_text = _text(reply_attrs.get("text"))
        if reply_attrs.get("from") == "agent" and reply_text.strip():
            replies.append({
                "node_id": _message_id(node),
                "text": reply_text,
                "kind": reply_attrs.get("kind"),
            })
    comp_content = _text(message_attrs.get("comp_content"))
    alternatives = []
    try:
        raw_alternatives = message_attrs.get(
            "comp_action_target_alternatives_json")
        if raw_alternatives:
            loaded = json.loads(raw_alternatives)
            if isinstance(loaded, list):
                alternatives = [str(item) for item in loaded]
    except (TypeError, ValueError):
        alternatives = []
    candidates = []
    try:
        raw_candidates = message_attrs.get(
            "comp_action_target_candidates_json")
        if raw_candidates:
            loaded = json.loads(raw_candidates)
            if isinstance(loaded, list):
                candidates = [dict(item) for item in loaded
                              if isinstance(item, dict)]
    except (TypeError, ValueError):
        candidates = []
    released = (released_reply
                if released_reply is not None
                else message_attrs.get("comp_reply_text")
                or message_attrs.get("turn_reply_surface"))
    released_text = _text(released).strip()
    matching_released_messages = sum(
        1 for item in replies
        if released_text and item.get("text") == released_text)
    return {
        "target": comp_content,
        "referent_status": message_attrs.get("comp_referent_status"),
        "repair_evidence": message_attrs.get("comp_repair_evidence"),
        "repair_focus": message_attrs.get("comp_repair_focus"),
        "alternatives": alternatives,
        "candidates": candidates,
        "learned_binding_applied": message_attrs.get(
            "comp_learned_binding_applied"),
        "dispatch_path": message_attrs.get("comp_dispatch_path"),
        "intent": message_attrs.get("comp_intent"),
        "comp_kind": message_attrs.get("comp_kind"),
        "released_reply": released_text,
        "released_reply_nonempty": bool(released_text),
        "released_reply_agent_message_count": matching_released_messages,
        "self_concerns": concerns,
        "agent_replies": replies,
        "teacher_requests": [
            _message_id(node) for node in adapter.s.nodes("TeacherRequest")
            if adapter.s.has_node(node)
        ],
        "host_actions": [
            _message_id(node) for node in adapter.s.nodes("HostAction")
            if adapter.s.has_node(node)
        ],
    }


def _install_candidate_binding(fork: Any, lesson: Any, proposal: Any) -> Any:
    pa = fork.s.node(proposal)["attrs"]
    la = fork.s.node(lesson)["attrs"]
    binding = fork.s.add_node("LearnedInstructionConstruction", {
        "status": "adopted",
        "operation": OPERATION,
        "name": "temporary replay selector",
        "provenance": "local_observation_replay_fork",
        "binding_role": pa.get("binding_role"),
        "binding_pos": pa.get("binding_pos"),
        "binding_nominal_rank": pa.get("binding_nominal_rank"),
        "template_json": pa.get("template_json"),
        "witness_json": pa.get("witness_json"),
        "lesson_key": la.get("lesson_key"),
        "evaluator_id": EVALUATOR_ID,
        "source": "disposable_replay_fork",
        "temporary_replay_fork": 1,
    })
    fork.inner.add_edge_unchecked(
        fork.agent, "holds_learned_instruction_construction", binding)
    return binding


def _case_passed(case: dict, facts: dict, *, lesson_count_delta: int,
                 teacher_delta: int, host_delta: int) -> bool:
    expected = str(case.get("expected") or "")
    target = str(facts.get("target") or "")
    concerns = [str(item.get("content") or "")
                for item in facts.get("self_concerns") or []]
    replies = [str(item.get("text") or "")
               for item in facts.get("agent_replies") or []]
    reply_text = " ".join(replies)
    if lesson_count_delta or teacher_delta or host_delta:
        return False
    if expected.startswith("bind:"):
        wanted = expected.split(":", 1)[1].casefold()
        return (target.casefold() == wanted
                and any(content.casefold() == wanted for content in concerns)
                and wanted in reply_text.casefold()
                and str(facts.get("referent_status") or "") not in {
                    "ambiguous", "unresolved"})
    if expected == "clarify":
        return not concerns and bool(reply_text.strip())
    if expected == "wordplay":
        return not concerns and "frobulation" in reply_text.lower()
    return False


def _case_passed_v2(case: dict, facts: dict, *, lesson_count_delta: int,
                    teacher_delta: int, host_delta: int) -> tuple[bool, dict]:
    """Corrected external evaluator: released reply and answer quality.

    Route preservation is reported separately from actual answer quality. A
    nonempty generic message never counts as clarification, and a clarification
    that merely echoes a coinage never counts as wordplay. Coordinated targets
    must retain every competing alternative and explicitly ask which one is
    meant; no side effect may vary between the compared arms.
    """
    expected = str(case.get("expected") or "")
    target = str(facts.get("target") or "").strip()
    concerns = [str(item.get("content") or "")
                for item in facts.get("self_concerns") or []]
    reply = str(facts.get("released_reply") or "").strip()
    reply_lower = reply.casefold()
    alternatives = [str(item) for item in facts.get("alternatives") or []]
    alternatives_lower = {item.casefold() for item in alternatives}
    reason: list[str] = []
    route_preserved = False
    answer_quality = False
    effects_ok = (lesson_count_delta == 0 and teacher_delta == 0
                  and host_delta == 0)
    if not reply:
        reason.append("no_released_reply")
    if not effects_ok:
        reason.append("unexpected_lesson_teacher_or_host_delta")
    required_tokens = [str(token).casefold()
                       for token in (case.get("required_tokens") or [])
                       if str(token).strip()]
    if not required_tokens and expected.startswith("bind:"):
        required_tokens = [expected.split(":", 1)[1].casefold()]

    def has_token(text_values, token: str) -> bool:
        folded = token.casefold()
        return any(folded in str(value).casefold()
                   for value in text_values)

    if expected.startswith("bind:"):
        wanted = expected.split(":", 1)[1].casefold()
        route_preserved = (
            str(facts.get("comp_kind") or "") == "instruction"
            and str(facts.get("dispatch_path") or "") in {"instruction", ""})
        quality = (
            target.casefold() == wanted
            and len(concerns) == 1
            and concerns[0].casefold() == wanted
            and str(facts.get("referent_status") or "") == "supported"
            and str(facts.get("repair_evidence") or "")
            == "resolved_by_learned_binding"
            and float(facts.get("learned_binding_applied") or 0.0) == 1.0
            and str(facts.get("repair_evidence") or "")
            != "ambiguous_action_target"
            and bool(reply)
            and wanted in reply_lower
            and "error:" not in reply_lower
            and not any(
                str(concern).casefold() != wanted for concern in concerns)
        )
        answer_quality = quality
        if not route_preserved:
            reason.append("route_not_preserved")
        if not quality:
            reason.append("bound_answer_or_effect_mismatch")
        if case.get("must_preserve"):
            for token in case["must_preserve"]:
                if not has_token(alternatives, str(token)):
                    reason.append(f"dropped_alternative:{token}")
                if str(token).casefold() not in reply_lower:
                    reason.append(f"reply_dropped:{token}")
    elif expected == "clarify":
        kind = str(case.get("clarification_kind") or "unresolved")
        route_preserved = (
            str(facts.get("comp_kind") or "") == "instruction"
            and str(facts.get("comp_learned_binding_applied") or "") != "1.0")
        ask_cue = any(cue in reply_lower for cue in (
            "?", "which", "what", "mean", "clarify", "specify", "part"))
        if kind == "coordinated":
            required_alternatives = [str(token)
                                     for token in (case.get("required_tokens")
                                                   or [])]
            all_preserved = all(
                has_token(alternatives, token)
                for token in required_alternatives)
            all_named = all(
                token.casefold() in reply_lower
                for token in required_alternatives)
            asks_choice = (
                "?" in reply
                and ("which" in reply_lower or " or " in reply_lower))
            quality = (
                str(facts.get("repair_evidence") or "")
                == "ambiguous_action_target"
                and all_preserved and all_named and asks_choice
                and not concerns)
            if not all_preserved:
                reason.append("alternatives_not_preserved")
            if not all_named:
                reason.append("clarification_omits_target")
            if not asks_choice:
                reason.append("not_an_appropriate_choice_question")
        else:
            tokens = [str(token) for token in (
                case.get("required_tokens") or [])] or (
                    [target] if target else [])
            named = bool(tokens) and all(
                token.casefold() in reply_lower for token in tokens)
            quality = (
                str(facts.get("referent_status") or "") == "unresolved"
                and bool(reply) and "?" in reply and ask_cue and named
                and not concerns)
            if not named:
                reason.append("clarification_omits_target")
            if not (bool(reply) and "?" in reply and ask_cue):
                reason.append("not_an_appropriate_clarification_question")
        if concerns:
            reason.append("clarification_minted_a_concern")
        if str(facts.get("comp_learned_binding_applied") or "") == "1.0":
            reason.append("clarification_silently_applied_binding")
        if not route_preserved:
            reason.append("route_not_preserved")
        answer_quality = quality
    elif expected == "wordplay":
        route_preserved = (
            str(facts.get("dispatch_path") or "") == "wordplay"
            or str(facts.get("intent") or "").startswith("wordplay:"))
        root = str(case.get("wordplay_root") or "").casefold()
        gloss_tokens = [str(token).casefold() for token in (
            case.get("wordplay_gloss_tokens") or ["act", "process"])]
        clarification_echo = any(phrase in reply_lower for phrase in (
            "don't know", "do not know", "what does it mean",
            "what do you mean", "which target", "clarify", "not sure"))
        quality = (
            bool(reply) and "error:" not in reply_lower
            and bool(root) and root in reply_lower
            and any(token in reply_lower for token in gloss_tokens)
            and not clarification_echo
            and any(marker in reply_lower for marker in (
                "shape", "inference", "inferred", "sounds", "playful",
                "i'd read", "i'd take")))
        answer_quality = quality
        if not route_preserved:
            reason.append("wordplay_route_not_preserved")
        if clarification_echo:
            reason.append("clarification_counted_as_wordplay")
        if not quality:
            reason.append("wordplay_answer_quality_failed")
        if concerns:
            reason.append("wordplay_minted_a_concern")
    else:
        reason.append(f"unknown_expectation:{expected}")
    passed = bool(effects_ok and route_preserved and answer_quality
                  and not reason)
    return passed, {
        "route_preserved": bool(route_preserved),
        "answer_quality": bool(answer_quality),
        "effects_ok": bool(effects_ok),
        "failure_reasons": sorted(dict.fromkeys(reason)),
    }


def replay_local_lessons(adapter: Any, cases: list[dict],
                         *, max_lessons: int = 4) -> list[dict]:
    """Independently replay each frozen local lesson on disposable copies.

    The proposal is already frozen by the origination rules. Each fresh case
    runs in its own file-isolated copy of the pre-adoption graph with a
    temporary selector version of the candidate binding; the parent remains
    unchanged until the native adoption rules consume the recorded witness.
    Expected targets stay host-side and are never written into the agent graph.
    """
    results = []
    try:
        lessons = sorted(
            (node for node in adapter.s.nodes("LessonCandidate")
             if adapter.s.has_node(node)
             and adapter.s.node(node)["attrs"].get("lesson_kind")
             == "local_target_binding"
             and adapter.s.node(node)["attrs"].get("status") == "staged"),
            key=lambda node: _message_id(node))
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
        witnesses = [node for node in adapter.inner.neighbours(
            lesson, "has_construction_witness")
            if adapter.s.has_node(node)
            and adapter.s.node(node)["attrs"].get("outcome") in {
                "passed", "failed"}]
        if witnesses:
            continue
        with tempfile.TemporaryDirectory(prefix="ocelot-local-lesson-") as temp:
            base_path = Path(temp) / "parent.save"
            adapter.save(str(base_path))
            rows = []
            for case in cases:
                fork = None
                try:
                    fork = type(adapter).load(str(base_path))
                    # Replay must not train another lesson or call a teacher.
                    fork.inner.set_attr(fork.agent,
                                        "local_qwen_teacher_enabled", 0)
                    for policy in list(fork.s.nodes("LessonOriginationPolicy")):
                        fork.inner.set_attr(policy, "observe", 0.0)
                        fork.inner.set_attr(policy, "enabled", 0.0)
                    _install_candidate_binding(fork, lesson, proposal)
                    before_lessons, before_teacher = _candidate_count(fork)
                    before_host = len([n for n in fork.s.nodes("HostAction")
                                       if fork.s.has_node(n)])
                    text = str(case.get("text") or "")
                    mid, reply = bounded_turn(
                        fork, text, speaker="FrozenFreshEvaluator")
                    facts = _message_facts(fork, mid)
                    after_lessons, after_teacher = _candidate_count(fork)
                    after_host = len([n for n in fork.s.nodes("HostAction")
                                      if fork.s.has_node(n)])
                    lesson_delta = after_lessons - before_lessons
                    teacher_delta = after_teacher - before_teacher
                    host_delta = after_host - before_host
                    row = {
                        "case_id": str(case.get("case_id") or ""),
                        "family": str(case.get("family") or ""),
                        "text_sha256": hashlib.sha256(
                            text.encode("utf-8")).hexdigest(),
                        "target": facts.get("target"),
                        "reply": reply,
                        "referent_status": facts.get("referent_status"),
                        "repair_evidence": facts.get("repair_evidence"),
                        "self_concerns": facts.get("self_concerns"),
                        "agent_replies": facts.get("agent_replies"),
                        "lesson_delta": lesson_delta,
                        "teacher_request_delta": teacher_delta,
                        "host_action_delta": host_delta,
                    }
                    passed = _case_passed(
                        case, facts, lesson_count_delta=lesson_delta,
                        teacher_delta=teacher_delta, host_delta=host_delta)
                    row["passed"] = bool(passed)
                    rows.append(row)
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
                    "connective": "local_target_binding",
                    "operation": OPERATION,
                    "candidate_name": str(
                        adapter.s.node(proposal)["attrs"].get("name") or ""),
                    "candidate_pattern": str(
                        adapter.s.node(proposal)["attrs"].get(
                            "template_json") or ""),
                    "outcome": outcome,
                    "passed_cases": passed_cases,
                    "total_cases": len(rows),
                    "counterexample_count": len(rows) - passed_cases,
                    "failure_reason": (
                        None if outcome == "passed"
                        else "local_candidate_failed_frozen_fresh_replay"),
                    "provenance": "local_observation_replay",
                    "cases": rows,
                })
            adapter.inner.add_edge_unchecked(
                proposal, "has_independent_witness", witness)
            adapter.inner.add_edge_unchecked(
                lesson, "tests_construction_proposal", proposal)
            adapter.inner.add_edge_unchecked(
                lesson, "has_construction_witness", witness)
            results.append({
                "lesson_id": _message_id(lesson),
                "proposal_id": _message_id(proposal),
                "witness_id": _message_id(witness),
                "outcome": outcome,
                "passed_cases": passed_cases,
                "total_cases": len(rows),
                "cases": rows,
            })
    return results


def replay_local_lessons_v2(adapter: Any, cases: list[dict],
                            *, max_lessons: int = 4) -> list[dict]:
    """Independent replay with the v2 released-reply/answer-quality evaluator."""
    results = []
    try:
        lessons = sorted(
            (node for node in adapter.s.nodes("LessonCandidate")
             if adapter.s.has_node(node)
             and adapter.s.node(node)["attrs"].get("lesson_kind")
             == "local_target_binding"
             and adapter.s.node(node)["attrs"].get("status") == "staged"),
            key=lambda node: _message_id(node))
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
        witnesses = [node for node in adapter.inner.neighbours(
            lesson, "has_construction_witness")
            if adapter.s.has_node(node)
            and adapter.s.node(node)["attrs"].get("outcome") in {
                "passed", "failed"}]
        if witnesses:
            continue
        with tempfile.TemporaryDirectory(prefix="ocelot-local-lesson-v2-") as temp:
            base_path = Path(temp) / "parent.save"
            adapter.save(str(base_path))
            rows = []
            for case in cases:
                fork = None
                try:
                    fork = type(adapter).load(str(base_path))
                    fork.inner.set_attr(fork.agent,
                                        "local_qwen_teacher_enabled", 0)
                    for policy in list(fork.s.nodes("LessonOriginationPolicy")):
                        fork.inner.set_attr(policy, "observe", 0.0)
                        fork.inner.set_attr(policy, "enabled", 0.0)
                    _install_candidate_binding(fork, lesson, proposal)
                    before_lessons, before_teacher = _candidate_count(fork)
                    before_host = len([n for n in fork.s.nodes("HostAction")
                                       if fork.s.has_node(n)])
                    text = str(case.get("text") or "")
                    mid, reply = bounded_turn(
                        fork, text, speaker="FrozenFreshEvaluator")
                    facts = _message_facts(fork, mid, released_reply=reply)
                    after_lessons, after_teacher = _candidate_count(fork)
                    after_host = len([n for n in fork.s.nodes("HostAction")
                                      if fork.s.has_node(n)])
                    lesson_delta = after_lessons - before_lessons
                    teacher_delta = after_teacher - before_teacher
                    host_delta = after_host - before_host
                    passed, quality = _case_passed_v2(
                        case, facts, lesson_count_delta=lesson_delta,
                        teacher_delta=teacher_delta, host_delta=host_delta)
                    row = {
                        "case_id": str(case.get("case_id") or ""),
                        "family": str(case.get("family") or ""),
                        "text_sha256": hashlib.sha256(
                            text.encode("utf-8")).hexdigest(),
                        "target": facts.get("target"),
                        "referent_status": facts.get("referent_status"),
                        "repair_evidence": facts.get("repair_evidence"),
                        "repair_focus": facts.get("repair_focus"),
                        "alternatives": facts.get("alternatives"),
                        "learned_binding_applied": facts.get(
                            "learned_binding_applied"),
                        "dispatch_path": facts.get("dispatch_path"),
                        "intent": facts.get("intent"),
                        "released_reply": reply,
                        "agent_replies": facts.get("agent_replies"),
                        "self_concerns": facts.get("self_concerns"),
                        "lesson_delta": lesson_delta,
                        "teacher_request_delta": teacher_delta,
                        "host_action_delta": host_delta,
                        "route_preserved": quality["route_preserved"],
                        "answer_quality": quality["answer_quality"],
                        "effects_ok": quality["effects_ok"],
                        "failure_reasons": quality["failure_reasons"],
                        "passed": bool(passed),
                    }
                    rows.append(row)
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
                    "evaluator_id": EVALUATOR_ID_V2,
                    "verification_policy": "independent_witness",
                    "connective": "local_target_binding",
                    "operation": OPERATION,
                    "candidate_name": str(
                        adapter.s.node(proposal)["attrs"].get("name") or ""),
                    "candidate_pattern": str(
                        adapter.s.node(proposal)["attrs"].get(
                            "template_json") or ""),
                    "outcome": outcome,
                    "passed_cases": passed_cases,
                    "total_cases": len(rows),
                    "counterexample_count": len(rows) - passed_cases,
                    "failure_reason": (
                        None if outcome == "passed"
                        else "local_candidate_failed_v2_fresh_replay"),
                    "provenance": "local_observation_replay_v2",
                    "cases": rows,
                })
            adapter.inner.add_edge_unchecked(
                proposal, "has_independent_witness", witness)
            adapter.inner.add_edge_unchecked(
                lesson, "tests_construction_proposal", proposal)
            adapter.inner.add_edge_unchecked(
                lesson, "has_construction_witness", witness)
            results.append({
                "lesson_id": _message_id(lesson),
                "proposal_id": _message_id(proposal),
                "witness_id": _message_id(witness),
                "outcome": outcome,
                "passed_cases": passed_cases,
                "total_cases": len(rows),
                "cases": rows,
            })
    return results


def local_lesson_summary(adapter: Any) -> dict:
    def rows(kind: str) -> list[dict]:
        out = []
        for node in adapter.s.nodes(kind):
            if not adapter.s.has_node(node):
                continue
            out.append({
                "id": _message_id(node),
                "type": adapter.s.node(node).get("type"),
                "attrs": dict(adapter.s.node(node)["attrs"]),
            })
        return out
    return {
        "observations": len(rows(OBSERVATION_TYPE)),
        "candidates": len(rows(CANDIDATE_TYPE)),
        "corrections": len(rows(CORRECTION_TYPE)),
        "origins": rows(ORIGIN_TYPE),
        "lessons": [
            row for row in rows("LessonCandidate")
            if row["attrs"].get("lesson_kind") == "local_target_binding"
        ],
        "proposals": rows(PROPOSAL_TYPE),
        "replays": [
            row for row in rows("LessonReplay")
            if row["attrs"].get("validation_kind")
            == "independent_local_target_binding"
        ],
        "witnesses": [
            row for row in rows("IndependentConstructionReplayWitness")
            if row["attrs"].get("evaluator_id") in {
                EVALUATOR_ID, EVALUATOR_ID_V2}
        ],
        "bindings": [
            row for row in rows("LearnedInstructionConstruction")
            if row["attrs"].get("operation") == OPERATION
        ],
    }


__all__ = [
    "EVALUATOR_ID", "EVALUATOR_ID_V2", "OPERATION", "observe_turn",
    "bounded_turn", "replay_local_lessons", "replay_local_lessons_v2",
    "local_lesson_summary",
]
