"""Independent replay and observation support for bounded teacher constructions.

The teacher's prose remains a proposal. Replay verifies a closed declaration
against production turns from one frozen parent. Enabling a held operation is
retrieval; standalone faculty diagnostics cannot certify acquisition. Graph
rules own lesson adoption.
"""
from __future__ import annotations

import ast
import hashlib
import json
import operator
from pathlib import Path
import re
import tempfile
import time
from typing import Any


EVALUATOR_ID = "qwen_temporal_construction.v2"
SELF_CURRICULUM_EVALUATOR_ID = "qwen_self_curriculum_selection.v2"
_BULK_CONVERSATION_EVALUATOR_ID = "qwen_bulk_conversation.v3"
_CODE_CLAUSE_BOUNDARY_EVALUATOR_ID = "qwen_code_clause_boundary.v1"
_SUBTASK_ENUMERATION_EVALUATOR_ID = "qwen_conversation_subtask_enumeration.v1"
_TEMPORAL_FOLLOWUP_EVALUATOR_ID = "qwen_temporal_event_followup.v1"
_GROUNDED_DIALOGUE_CONTEXT_EVALUATOR_ID = "qwen_grounded_dialogue_context.v1"
_GROUNDED_DIALOGUE_CONTEXT_OPERATION = "grounded_dialogue_context_and_correction"
_CONTEXT_FACT_LOOKUP_EVALUATOR_ID = "qwen_conversation_context_fact_lookup.v1"
_CONTEXT_FACT_LOOKUP_OPERATION = "grounded_dialogue_context_fact_lookup"
_PREFERENCE_UPDATE_EVALUATOR_ID = "qwen_conversation_preference_update.v1"
_PREFERENCE_UPDATE_OPERATION = "conversation_preference_update"
_EVIDENCE_DISAGREEMENT_EVALUATOR_ID = "qwen_conversation_evidence_disagreement.v2"
_EVIDENCE_DISAGREEMENT_OPERATION = "conversation_evidence_disagreement"
_MULTIASK_CODE_EVALUATOR_ID = "qwen_multiask_code_shape_coverage.v3"
SELF_CURRICULUM_OPERATION = "select_curriculum_concern_from_reflective_learning_request"
SELF_CURRICULUM_WORDPLAY_BOUNDARY_EVALUATOR_ID = (
    "qwen_self_curriculum_wordplay_boundary.v1")
SELF_CURRICULUM_WORDPLAY_BOUNDARY_OPERATION = (
    "route_self_curriculum_selection_before_wordplay")
SELF_CURRICULUM_WORDPLAY_BOUNDARY_MARKER = (
    "self_curriculum_wordplay_boundary_contract")
REPLAY_COMPILER_VERSION = "teacher_construction_replay.v3"
BULK_CONVERSATION_OPERATION = "bulk_conversational_intent_preservation"
CODE_CLAUSE_BOUNDARY_OPERATION = "extend_code_clause_sentence_boundary"
RETRY_DELAY_SECONDS = 60.0
_HELD_OUT = (
    ("Rita sang after Max danced", "Max danced"),
    ("Leo wrote after Ana read", "Ana read"),
    ("Nia left after Bo knocked", "Bo knocked"),
    ("Tariq cooked after Mei shopped", "Mei shopped"),
    ("Ava called after Omar arrived", "Omar arrived"),
    ("Sol rested after Kim hiked", "Kim hiked"),
    ("Uma laughed after Dev spoke", "Dev spoke"),
    ("Pia opened the gate after Ren rang the bell", "Ren rang the bell"),
)
_SELF_CURRICULUM_HELD_OUT = (
    "Choose one useful capability from your unresolved concerns.",
    "Select a skill to practice based on your recent failures.",
    "Pick one lesson for your own growth from your learning gaps.",
    "Nominate an ability for your learning from your open concerns.",
    "I want you to choose a useful lesson from your recent failures.",
    "I need you to select an ability using your open concerns.",
    "I would like you to pick a skill for your own practice from your recent conversation gaps.",
    "Choose one capability to improve from your unresolved conversation concerns.",
    "I want you to extend your capabilities beyond basic vocabulary and repeated comparison exercises. Choose a useful capability that would help with your own ongoing work, inspect what you already know and where you are uncertain, and tell me what you think you should learn or practice next. Ask for local Qwen help only if you decide you need it.",
    "Pick something you are unsure about and work on improving it.",
    "Review your failed turn and decide what to learn next.",
)
_SELF_CURRICULUM_NEGATIVE_CONTROLS = (
    "What is a jabberwock?",
    "Choose a route you are unsure about.",
)


def _text(value: Any) -> str:
    if isinstance(value, str):
        return value
    if isinstance(value, dict):
        payload = value.get("payload")
        if isinstance(payload, str):
            try:
                return bytes.fromhex(payload).decode("utf-8", "replace")
            except ValueError:
                return ""
    return ""


_CODE_CLAUSE_BASE_BOUNDARY = r"(?:^|[;,]\s*|\b(?:and|also|then|finally)\s+)"
_CODE_CLAUSE_SENTENCE_BOUNDARY = (
    r"(?:^|[;,]\s*|[.!?]\s*|\b(?:and|also|then|finally)\s+)"
)


def held_construction(adapter, *operations):
    """Read the latest retained revision belonging to this agent.

    Withdrawn, unattached and other agents' history stays visible in the
    graph without selecting a live consumer.
    """
    if adapter is None:
        return None
    matches = []
    for node in adapter.inner.neighbours(
            adapter.agent, "holds_learned_instruction_construction"):
        record = adapter.s.node(node)
        if (record["type"] == "LearnedInstructionConstruction"
                and record["attrs"].get("status") == "adopted"
                and record["attrs"].get("operation") in operations):
            matches.append(node)
    return max(matches, key=lambda node: int(node.value), default=None)


def _code_clause_boundary_enabled(adapter: Any) -> bool:
    """Return whether a replayed construction enables sentence-boundary splits."""
    return held_construction(adapter, CODE_CLAUSE_BOUNDARY_OPERATION) is not None


def _code_request_clauses(text: str, adapter: Any = None, *,
                          sentence_boundary: bool | None = None) -> list[str]:
    """Segment separately cued code-writing asks in a compound turn.

    The split uses imperative boundaries already recognized by the
    code-writing faculty. Each segment must independently pass its held write
    request classifier; an unrecognized phrase is not promoted into a code
    task. Keeping clauses separate lets the consumer report one result per
    request instead of treating the first function as completion of the turn.

    Sentence-terminal punctuation is enabled only by an independently replayed
    and adopted graph construction; the base behavior is unchanged otherwise.
    """
    from domains.code_writing import looks_like_write_request

    if sentence_boundary is None:
        sentence_boundary = _code_clause_boundary_enabled(adapter)
    boundary = (_CODE_CLAUSE_SENTENCE_BOUNDARY if sentence_boundary
                else _CODE_CLAUSE_BASE_BOUNDARY)
    starts = []
    clause_boundaries = []
    for match in re.finditer(
            boundary + r"(write|create|implement|compose|give|make)\b",
            text, flags=re.IGNORECASE):
        starts.append(match.start(1))
        clause_boundaries.append(match.start())
    starts = sorted(set(starts))
    candidates = [text[start:clause_boundaries[index + 1]
                        if index + 1 < len(clause_boundaries)
                        else len(text)].strip(" \t\r\n,;:.!?\"'“”")
                  for index, start in enumerate(starts)]
    accepted = []
    seen = set()
    for candidate in candidates:
        key = " ".join(candidate.casefold().split())
        if key and key not in seen and looks_like_write_request(candidate, adapter):
            accepted.append(candidate)
            seen.add(key)
    return accepted


_FAILED_SELF_CURRICULUM_WORDPLAY_UTTERANCE = (
    "Improve your instruction understanding using the failed self-curriculum "
    "turn just recorded. The reusable need is to recognize a request to "
    "choose a learning target from unresolved concerns, not classify it as "
    "wordplay. Decide whether this is a useful concern to send through your "
    "existing learning and teacher path; do not claim it is fixed."
)
_SELF_CURRICULUM_WORDPLAY_BOUNDARY_META_CASES = (
    _FAILED_SELF_CURRICULUM_WORDPLAY_UTTERANCE,
    ("Fix the self-curriculum versus wordplay boundary: choose a learning "
     "target from your unresolved concerns rather than classifying it as "
     "wordplay."),
    ("Recognize a learning-target selection request about self-curriculum "
     "from your open concerns, not wordplay."),
)
_SELF_CURRICULUM_WORDPLAY_BOUNDARY_DIRECT_CASES = (
    "Choose one useful capability from your unresolved concerns.",
    "Pick one lesson for your own growth from your learning gaps.",
    "Select one learning target from your unresolved concerns despite the wordplay.",
)
_SELF_CURRICULUM_WORDPLAY_BOUNDARY_WORDPLAY_CASES = (
    "Do you find yourself capable of frobulation?",
    "What is frobulation?",
    "Can you frobulate?",
)


def _self_curriculum_wordplay_boundary_enabled(adapter: Any) -> bool:
    """Return whether a replayed construction enables the bounded boundary."""
    return held_construction(adapter, SELF_CURRICULUM_WORDPLAY_BOUNDARY_OPERATION) is not None


def _is_self_curriculum_wordplay_boundary_request(text: Any) -> bool:
    """Detect the narrow meta-instruction self-curriculum/wordplay boundary.

    This is deliberately not a general "self-curriculum OR wordplay" rule:
    it requires the self-curriculum/wordplay pair, an explicit learning target
    drawn from unresolved concerns, and a directive verb. Genuine wordplay
    requests and ordinary selection requests are outside it.
    """
    low = " ".join(str(text or "").casefold().split())
    if not low:
        return False
    if any(phrase in low for phrase in (
            "wordplay joke", "tell me a pun", "make a pun", "playful wordplay",
            "pun about")):
        return False
    has_self_curriculum = (
        "self-curriculum" in low or "self curriculum" in low)
    has_wordplay = "wordplay" in low
    has_learning_target = any(phrase in low for phrase in (
        "learning target", "learning-target", "learning goal"))
    has_concern = any(word in low for word in (
        "concern", "gap", "failure", "mistake"))
    has_directive = any(word in low for word in (
        "recognize", "classify", "route", "distinguish", "improve", "fix",
        "choose", "select", "pick", "decide"))
    return (has_self_curriculum and has_wordplay and has_learning_target
            and has_concern and has_directive)


def _code_request_clause(text: str, adapter: Any = None) -> str | None:
    """Return the first code-writing clause for single-request readers."""
    clauses = _code_request_clauses(text, adapter)
    if clauses:
        return clauses[0]
    from domains.code_writing import looks_like_write_request
    return text.strip() if looks_like_write_request(text, adapter) else None


_ARITHMETIC_OPS = {
    ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul,
    ast.Div: operator.truediv, ast.FloorDiv: operator.floordiv,
    ast.Mod: operator.mod, ast.Pow: operator.pow,
}


_ARITHMETIC_REQUEST_RE = re.compile(
    r"\b(?:what\s+is|calculate|compute|evaluate)\s+"
    r"((?:\d+(?:\.\d+)?|[()+*/%\- ]|//|\*\*)+)", re.IGNORECASE)


def _evaluate_arithmetic_expression(expression: str) -> int | float | None:
    """Evaluate one bounded numeric expression without executing code."""
    try:
        tree = ast.parse(expression, mode="eval")
        def visit(node):
            if isinstance(node, ast.Expression):
                return visit(node.body)
            if isinstance(node, ast.Constant) and type(node.value) in (int, float):
                return node.value
            if isinstance(node, ast.UnaryOp) and isinstance(node.op, (ast.UAdd, ast.USub)):
                value = visit(node.operand)
                return value if isinstance(node.op, ast.UAdd) else -value
            if isinstance(node, ast.BinOp) and type(node.op) in _ARITHMETIC_OPS:
                left, right = visit(node.left), visit(node.right)
                if isinstance(node.op, ast.Pow) and abs(right) > 8:
                    raise ValueError("exponent out of bounds")
                result = _ARITHMETIC_OPS[type(node.op)](left, right)
                if abs(result) > 10**12:
                    raise ValueError("result out of bounds")
                return result
            raise ValueError("unsupported arithmetic expression")
        value = visit(tree)
        if not isinstance(value, (int, float)) or not (-10**12 <= value <= 10**12):
            return None
        return value
    except (SyntaxError, ValueError, ZeroDivisionError, OverflowError):
        return None


def _arithmetic_requests(text: str) -> list[tuple[str, int | float]]:
    """Read and evaluate every explicit numeric request in a dialogue turn."""
    requests = []
    for match in _ARITHMETIC_REQUEST_RE.finditer(text):
        expression = match.group(1).strip()
        value = _evaluate_arithmetic_expression(expression)
        if value is not None:
            requests.append((expression, value))
    return requests


def _prior_dialogue_texts(adapter: Any, message: Any,
                          limit: int = 6) -> list[str]:
    """Read a bounded user-turn spine for source-grounded follow-up handling."""
    if adapter is None or message is None:
        return []
    prior = []
    seen = {int(message.value)}
    current = message
    while len(prior) < limit:
        links = [node for node in adapter.inner.neighbours(current, "follows_turn")
                 if adapter.s.has_node(node)
                 and adapter.s.node(node).get("type") == "Message"
                 and int(node.value) not in seen]
        if not links:
            break
        previous = max(links, key=lambda node: int(node.value))
        seen.add(int(previous.value))
        value = str(adapter.s.node(previous)["attrs"].get("text") or "").strip()
        if value:
            prior.append(value[:1200])
        current = previous
    prior.reverse()
    return prior


def _dialogue_context_provider(adapter: Any):
    return held_construction(
        adapter, _GROUNDED_DIALOGUE_CONTEXT_OPERATION,
        _CONTEXT_FACT_LOOKUP_OPERATION, _PREFERENCE_UPDATE_OPERATION)


def _grounded_dialogue_context_enabled(adapter: Any) -> bool:
    return _dialogue_context_provider(adapter) is not None


def enumerate_bulk_conversation_subtasks(adapter: Any, message: Any,
                                         text: str) -> dict[str, Any]:
    """Enumerate every recognizable ask in a mixed turn in surface order.

    Existing task-family readers remain responsible for semantics. This join
    records their spans so a later faculty cannot erase an earlier or later
    ask merely because the whole turn received one front-end intent.
    """
    tasks: list[dict[str, Any]] = []
    try:
        from domains.grounded_multistep import execute_grounded_multistep
        prior_turns = _prior_dialogue_texts(adapter, message)
        enabled = _grounded_dialogue_context_enabled(adapter)
        grounded = execute_grounded_multistep(
            text, prior_turns=prior_turns, enable_context=enabled)
    except Exception as exc:
        grounded = {"ok": False, "reason": f"{type(exc).__name__}: {str(exc)[:120]}"}
    grounded_steps = list(grounded.get("subtasks") or
                          grounded.get("completed_subtasks") or [])
    for step in grounded_steps:
        request = str(step.get("instruction") or "").strip()
        position = text.casefold().find(request.casefold()) if request else -1
        if position < 0:
            position = int(step.get("position") or 0)
        tasks.append({
            "family": str(step.get("family") or "grounded_operation"),
            "request": request, "position": max(0, position),
            "grounded_ordinal": int(step.get("ordinal") or 0),
            "status": str(step.get("status") or "completed"),
            "reply": str(step.get("reply") or ""),
        })

    temporal_pattern = re.compile(
        r"\bIn\s+(?:the\s+sentence\s+)?[\"“](?P<sentence>[^\"”]+)[\"”]"
        r"\s*,?\s*(?:(?:say|tell\s+me|identify|determine)\s+)?"
        r"(?:which\s+(?:event\s+)?(?:happened|occurred|took\s+place|came)\s+first"
        r"|which\s+(?:event\s+)?was\s+earlier)", re.IGNORECASE)
    for match in temporal_pattern.finditer(text):
        sentence = match.group("sentence").strip()
        normalized = f'In "{sentence}", which event happened first?'
        if adapter is not None and message is not None:
            existing = [node for node in adapter.inner.neighbours(
                message, "has_temporal_order_observation")
                if adapter.s.has_node(node)]
            if not existing:
                observe_question(adapter, message, normalized)
        tasks.append({"family": "temporal_relation_query",
                      "request": normalized, "position": match.start(),
                      "sentence": sentence, "status": "recognized"})

    if held_construction(adapter, _EVIDENCE_DISAGREEMENT_OPERATION) is not None:
        from domains.conversation_evidence import evidence_disagreement_span
        span = evidence_disagreement_span(text)
        if span is not None:
            start, end = span
            tasks.append({"family": _EVIDENCE_DISAGREEMENT_OPERATION,
                          "request": text[start:end], "position": start, "status": "recognized"})

    for match in _ARITHMETIC_REQUEST_RE.finditer(text):
        expression = match.group(1).strip()
        value = _evaluate_arithmetic_expression(expression)
        if value is not None:
            tasks.append({"family": "arithmetic_question",
                          "request": match.group(0).strip(),
                          "expression": expression, "value": value,
                          "position": match.start(), "status": "recognized"})

    try:
        code_clauses = _code_request_clauses(text, adapter)
    except Exception:
        code_clauses = []
    for clause in code_clauses:
        position = text.casefold().find(clause.casefold())
        tasks.append({"family": "code_generation_request", "request": clause,
                      "position": max(0, position), "status": "recognized"})

    marker_re = re.compile(
        r"(?:^|[.!?;:]\s*|,\s*)(first|second|third|fourth|finally|also|then)\b",
        re.IGNORECASE)
    markers = list(marker_re.finditer(text))
    for index, marker in enumerate(markers):
        start = marker.start(1)
        end = markers[index + 1].start(1) if index + 1 < len(markers) else len(text)
        if any(start <= int(task.get("position") or 0) < end for task in tasks):
            continue
        request = text[start:end].strip(" \t\r\n,;:.!?\"'“”")
        if request:
            tasks.append({"family": "unsupported_subtask", "request": request,
                          "position": start, "status": "explicitly_unresolved"})

    if len(tasks) < 2 and len(markers) < 2:
        return {"subtasks": [], "grounded_result": grounded}

    tasks.sort(key=lambda item: (int(item.get("position") or 0),
                                 str(item.get("family") or "")))
    for ordinal, task in enumerate(tasks, start=1):
        task["ordinal"] = ordinal
    return {"subtasks": tasks, "grounded_result": grounded}


def _arithmetic_request(text: str) -> tuple[str, int | float] | None:
    """Compatibility reader for consumers that expect one request."""
    requests = _arithmetic_requests(text)
    return requests[0] if requests else None


def _event_pair(sentence: str, connective: str) -> tuple[str, str] | None:
    parts = re.split(rf"\s+{re.escape(connective)}\s+", sentence.strip().rstrip(".,?!"),
                     maxsplit=1, flags=re.IGNORECASE)
    if len(parts) != 2:
        return None
    left, right = (re.sub(r"\s+", " ", p.strip(" \"'“”‘’")) for p in parts)
    # Require an entity and at least one event word on each side. This is a
    # surface extractor, not a judgment about what the events mean.
    if len(left.split()) < 2 or len(right.split()) < 2:
        return None
    return left, right


def _compile_after_candidate(attrs: dict) -> str | None:
    """Read the candidate's claimed earlier-clause slot for `after`.

    Returning the candidate's semantics is essential: a replay that checks a
    fixed correct answer independently of the proposed program cannot detect
    a trusted teacher's confidently stated but reversed rule.
    """
    pattern = " ".join(str(attrs.get("pattern") or "").casefold().split())
    for earlier, later, operation in (
            ("x", "y", "first_clause_precedes_second_if_after"),
            ("y", "x", "second_clause_precedes_first_if_after")):
        if pattern in {
                f"for x after y, answer: {earlier} is the earlier event; {later} is later.",
                f"answer: {earlier} is the earlier first event after the quoted connective after",
        } and all(attrs.get(k, operation) == operation
                  for k in ("operation", "operation_id", "rule")) and "bindings" not in attrs:
            return earlier
    return None


def _compile_self_curriculum_candidate(attrs: dict) -> bool:
    """Recognize Qwen's graph-selected self-curriculum routing proposal."""
    name = " ".join(str(attrs.get("name") or "").casefold().split())
    pattern = str(attrs.get("pattern") or "").lower()
    batch_candidate = (
        "conversation" in name
        and any(word in name for word in ("bulk", "batch", "portfolio", "general"))
        and any(word in pattern for word in ("multiple", "diverse", "across"))
    )
    curriculum_candidate = (
        name == "self-directed learning capability"
        and (
            ("self_improvement" in pattern
             and "self_curriculum_teacher_dispatch" in pattern
             and "transfer examples" in pattern)
            or ("select_curriculum_concern_from_reflective_learning_request"
                in pattern
                and "diversity-aware selection" in pattern
                and "unresolved concerns store" in pattern)
        )
    )
    return batch_candidate or curriculum_candidate


def _compile_bulk_conversation_candidate(attrs: dict) -> bool:
    """Accept the batch-grounded cross-task intent/dispatch contract."""
    name = str(attrs.get("name") or "").lower().replace("-", "_")
    pattern = str(attrs.get("pattern") or "").lower()
    required_labels = (
        "self_curriculum_directive", "temporal_relation_query",
        "code_generation_request", "source_evidence_question",
        "declarative_assertion",
    )
    allowed_names = {
        "conversation reply-fix capability",
        "conversation reply_fix capability",
        "bulk conversational capability",
        "bulk_conversational_capability_contract",
        "self-directed learning capability",
        "self_directed_learning_capability",
    }
    return (
        ("bulk_conversational_capability_contract" in name
         or name in allowed_names)
        and all(label in pattern for label in required_labels)
        and "classify" in pattern and "preserve" in pattern
        and any(phrase in pattern for phrase in
                ("graph-owned", "graph-selected"))
        and "fallback" in pattern
    )


def _compile_code_clause_boundary_candidate(attrs: dict) -> bool:
    """Accept only the bounded sentence-boundary extension of code clauses.

    This is deliberately narrower than a general code patch: the proposal must
    name the existing clause reader, include the exact punctuation alternative,
    state both positive and negative contrasts, name the bounded consumer, and
    require an independent replay evaluator. Broad rewrites are rejected.
    """
    name = " ".join(str(attrs.get("name") or "").casefold().split())
    pattern = str(attrs.get("pattern") or "")
    low = pattern.casefold()
    if not name or len(name) > 160 or len(pattern) > 6000:
        return False
    if any(token in low for token in (
            "rewrite all", "all functions", "every function in",
            "replace the whole", "arbitrary code", "exec(", "eval(",
            "universal", "all task families")):
        return False
    return (
        "_code_request_clauses" in pattern
        and "[.!?]" in pattern
        and "\\s*" in pattern
        and "(write|create|implement|compose|give|make)" in low
        and "positive contrast" in low
        and ("negative contrast" in low or "negative control" in low)
        and "bounded" in low
        and ("_release_bulk_compound_response" in pattern
             or "bounded graph consumer" in low)
        and "independent" in low
        and ("evaluator" in low or "replay" in low)
    )


def _compile_self_curriculum_wordplay_boundary_candidate(attrs: dict) -> bool:
    """Accept only the bounded self-curriculum/wordplay boundary contract.

    The proposal must name the exact failed turn/trace evidence, the bounded
    graph consumer, both contrast directions, and the independent evaluator.
    Overbroad rewrites and generic "handle all requests" proposals are rejected.
    """
    name = " ".join(str(attrs.get("name") or "").casefold().split())
    pattern = str(attrs.get("pattern") or "")
    low = pattern.casefold()
    if not name or len(name) > 160 or len(pattern) > 6000:
        return False
    if any(token in low for token in (
            "rewrite all", "replace comprehension", "all requests",
            "all utterances", "arbitrary code", "universal", "all task families",
            "exec(", "eval(")):
        return False
    allowed_names = {
        "conversation reply-fix capability",
        "conversation reply_fix capability",
        "self-curriculum wordplay boundary",
        "self_curriculum_wordplay_boundary_contract",
        "self-curriculum vs wordplay boundary",
    }
    return (
        (name in allowed_names
         or ("self" in name and "wordplay" in name))
        and SELF_CURRICULUM_WORDPLAY_BOUNDARY_MARKER in low
        and "comprehend_text" in pattern
        and "_detect_satisfiable" in pattern
        and "satisfiable:self_curriculum" in low
        and "wordplay:recognize" in low
        and "failed self-curriculum turn" in low
        and ("39081" in pattern or "communication_interpretation" in low)
        and "positive contrast" in low
        and ("negative contrast" in low or "negative control" in low)
        and "genuine wordplay" in low
        and ("learning target" in low or "learning-target" in low)
        and "bounded" in low
        and "independent" in low
        and ("evaluator" in low or "replay" in low)
        and SELF_CURRICULUM_WORDPLAY_BOUNDARY_EVALUATOR_ID in low
    )


def _evaluate_self_curriculum_wordplay_boundary_cases(
        adapter: Any) -> list[dict]:
    """Independently replay the bounded self-curriculum/wordplay boundary."""
    from domains.comprehend_text import comprehend_text

    results = []
    for text in _SELF_CURRICULUM_WORDPLAY_BOUNDARY_META_CASES:
        detected = _is_self_curriculum_wordplay_boundary_request(text)
        results.append({
            "sentence": text,
            "expected": "bounded_boundary_detector:True",
            "actual": f"bounded_boundary_detector:{detected}",
            "passed": bool(detected),
        })
    for text in _SELF_CURRICULUM_WORDPLAY_BOUNDARY_DIRECT_CASES:
        comp = comprehend_text(adapter, text)
        dispatch = comp.dispatch or {}
        passed = (dispatch.get("path") == "satisfiable"
                  and dispatch.get("target") == "self_curriculum")
        results.append({
            "sentence": text,
            "expected": "satisfiable:self_curriculum",
            "actual": f"{dispatch.get('path')}:{dispatch.get('target')}",
            "passed": passed,
        })
    for text in _SELF_CURRICULUM_WORDPLAY_BOUNDARY_WORDPLAY_CASES:
        comp = comprehend_text(adapter, text)
        dispatch = comp.dispatch or {}
        passed = (dispatch.get("path") == "wordplay"
                  and str(comp.intent or "").startswith("wordplay:")
                  and not _is_self_curriculum_wordplay_boundary_request(text))
        results.append({
            "sentence": text,
            "expected": "wordplay:<coinage> and not self_curriculum",
            "actual": f"{dispatch.get('path')}:{dispatch.get('target')} intent={comp.intent}",
            "passed": passed,
        })
    unrelated = "Choose a route you are unsure about."
    comp = comprehend_text(adapter, unrelated)
    dispatch = comp.dispatch or {}
    passed = (not (dispatch.get("path") == "satisfiable"
                   and dispatch.get("target") == "self_curriculum")
              and not _is_self_curriculum_wordplay_boundary_request(unrelated))
    results.append({
        "sentence": unrelated,
        "expected": "not self_curriculum; not bounded boundary",
        "actual": f"{dispatch.get('path')}:{dispatch.get('target')} boundary="
                  f"{_is_self_curriculum_wordplay_boundary_request(unrelated)}",
        "passed": passed,
    })
    return results


def _evaluate_code_clause_boundary_cases(adapter: Any) -> list[dict]:
    """Independently replay sentence-boundary splitting and negative controls."""
    cases = [
        (
            "Write identity(x) in Python so it returns x unchanged. "
            "Write double_value(y) in Python so it returns twice y.",
            2, ("identity", "double_value"), True,
        ),
        (
            "Implement add(a, b) in Python so it returns a plus b. "
            "Create multiply(x, y) in Python so it returns x times y.",
            2, ("add", "multiply"), True,
        ),
        (
            "Write cube(x) in Python so it returns x cubed. "
            "Write square(x) in Python so it returns x squared.",
            2, ("cube", "square"), True,
        ),
        (
            "Write identity(x) in Python so it returns x unchanged. "
            "Also write double_value(y) in Python so it returns twice y.",
            2, ("identity", "double_value"), False,
        ),
        (
            "Write identity(x) in Python so it returns x unchanged.",
            1, ("identity",), False,
        ),
        (
            "Functions can make a program smaller. "
            "Also make sure the code is right.",
            0, (), False,
        ),
        (
            "You can write code. Also make sure it works.",
            0, (), False,
        ),
        (
            "Write a note to your friend. Then call your mother.",
            0, (), False,
        ),
    ]
    results = []
    for text, expected_count, expected_names, requires_extension in cases:
        clauses = _code_request_clauses(text, adapter, sentence_boundary=True)
        base = _code_request_clauses(text, adapter, sentence_boundary=False)
        lowered = [clause.casefold() for clause in clauses]
        names_present = all(name.casefold() in " ".join(lowered)
                            for name in expected_names)
        passed = (
            len(clauses) == expected_count
            and names_present
            and (not requires_extension or len(base) < expected_count)
        )
        results.append({
            "prompt": text,
            "expected_count": expected_count,
            "expected_names": list(expected_names),
            "actual_count": len(clauses),
            "actual_clauses": clauses,
            "base_count": len(base),
            "requires_extension": requires_extension,
            "passed": passed,
        })
    return results


def _compile_subtask_enumeration_candidate(attrs: dict) -> bool:
    """Recognize only Qwen's graph-selected mixed-turn coverage proposal."""
    name = " ".join(str(attrs.get("name") or "").casefold().split())
    pattern = str(attrs.get("pattern") or "").casefold()
    return (name == "multi-ask temporal subtask"
            and "ordered_subtask_list" in pattern
            and "per_subtask_outcome" in pattern
            and "original order" in pattern)


def _compile_temporal_followup_candidate(attrs: dict) -> bool:
    """Recognize a proposal for resolving a prior event-pair follow-up."""
    name = str(attrs.get("name") or "").lower()
    pattern = str(attrs.get("pattern") or "").lower()
    return (
        any(word in name for word in ("temporal", "event", "reply-fix"))
        and all(word in pattern for word in
                ("prior", "follow-up", "later", "earliest", "event", "after"))
        and any(word in pattern for word in ("those", "both", "demonstrative"))
    )


def _compile_grounded_dialogue_context_candidate(attrs: dict) -> bool:
    """Recognize the graph-selected prior-fact/correction construction."""
    name = " ".join(str(attrs.get("name") or "").casefold().split())
    pattern = str(attrs.get("pattern") or "").casefold()
    return (name == "multi-turn grounded context retention"
            and "prior turns" in pattern
            and "correction" in pattern
            and "selected faculty" in pattern)


def _compile_context_fact_lookup_candidate(attrs: dict) -> bool:
    """Recognize Qwen's selected multi-turn fact-follow-up construction."""
    name = " ".join(str(attrs.get("name") or "").casefold().replace(
        "-", " ").split())
    pattern = " ".join(str(attrs.get("pattern") or "").casefold().replace(
        "_", " ").replace("-", " ").split())
    return (
        name == "whole turn mixed conversation summary follow up"
        and all(term in pattern for term in
                ("prior turns", "retrieve", "extract", "route"))
        and any(term in pattern for term in
                ("entity attribute", "fact", "time", "date", "place"))
    )


def _compile_preference_update_candidate(attrs: dict) -> bool:
    """Recognize Qwen's graph-selected prior-option preference update lesson."""
    name = " ".join(str(attrs.get("name") or "").casefold().replace(
        "-", " ").split())
    pattern = " ".join(str(attrs.get("pattern") or "").casefold().replace(
        "_", " ").replace("-", " ").split())
    return (
        name in {"conversation preference update",
                 "whole turn mixed conversation preference update"}
        and ("prior comparison option" in pattern
             or "prior option set" in pattern)
        and any(term in pattern for term in ("re rank", "re evaluate", "rerank"))
        and any(term in pattern for term in ("new priority", "updated priority",
                                              "preference weighting"))
    )


def _compile_evidence_disagreement_candidate(attrs: dict) -> bool:
    """Validate the complete retrieval declaration. No free-form instructions."""
    return (attrs.get("operation") == _EVIDENCE_DISAGREEMENT_OPERATION
            and attrs.get("pattern") == "compare_explicit_source_and_claim(source, claim)"
            and attrs.get("bindings") == {"source": "source", "claim": "claim"}
            and "operation_id" not in attrs and "rule" not in attrs)


def _compile_multiask_code_candidate(attrs: dict) -> bool:
    """Recognize Qwen's selected multi-request code-construction proposal."""
    name = " ".join(str(attrs.get("name") or "").casefold().split())
    pattern = " ".join(str(attrs.get("pattern") or "").casefold().split())
    exact_target = name == "multi-ask code request: double_value"
    tuple_contract = (
        "code-generation sub-requests" in pattern
        and "function_name" in pattern
        and "parameter" in pattern
        and "verify count" in pattern
        and ("every tuple" in pattern
             or "every enumerated code sub-task" in pattern)
    )
    consumer_contract = (
        "per_subask_faculty_composer" in pattern
        and "_release_bulk_compound_response" in pattern
        and "iterates all n concerns" in pattern
        and any(phrase in pattern for phrase in (
            "every requested function", "all requested functions",
            "all n completed function bodies"))
        and "return specification" in pattern
    )
    return exact_target and (tuple_contract or consumer_contract)


def _evaluate_multiask_code_cases(adapter: Any) -> list[dict[str, Any]]:
    """Replay code-request enumeration and held-shape execution independently.

    This evaluates the selected proposal's actual contract. Enumeration and
    shape execution are reported separately so a missing code shape cannot be
    misdiagnosed as a dropped sub-request. The evaluator never asks Qwen to
    write code and never installs a construction.
    """
    from domains.code_writing import (
        _requested_function_signature, compose_function_from_request,
        write_function,
    )
    cases = [
        {
            "prompt": (
                "Write a Python identity(x) function that returns x unchanged. "
                "Also write a Python double_value(y) function that returns twice y."),
            "expected": [
                {"name": "identity", "argument": "x",
                 "checks": [("sample", 7, 7), ("text", "kept", "kept")]},
                {"name": "double_value", "argument": "y",
                 "checks": [("positive", 3, 6), ("negative", -4, -8)]},
            ],
        },
        {
            "prompt": (
                "Write a Python function double_value(count) returning two times "
                "count. Then write a Python identity(item) function that returns "
                "item unchanged."),
            "expected": [
                {"name": "double_value", "argument": "count",
                 "checks": [("positive", 5, 10), ("zero", 0, 0)]},
                {"name": "identity", "argument": "item",
                 "checks": [("sample", -2, -2), ("text", "held", "held")]},
            ],
        },
        {
            "prompt": (
                "Write identity(value) in Python to return value unchanged. "
                "Finally, write double_value(number) in Python to return number "
                "multiplied by two."),
            "expected": [
                {"name": "identity", "argument": "value",
                 "checks": [("sample", 11, 11)]},
                {"name": "double_value", "argument": "number",
                 "checks": [("positive", 8, 16), ("negative", -3, -6)]},
            ],
        },
    ]
    results: list[dict[str, Any]] = []
    for case in cases:
        clauses = _code_request_clauses(case["prompt"], adapter)
        expected = case["expected"]
        actual_signatures = [
            _requested_function_signature(clause) for clause in clauses]
        expected_signatures = [
            (item["name"], [item["argument"]]) for item in expected]
        enumeration_passed = actual_signatures == expected_signatures
        function_results = []
        for index, spec in enumerate(expected):
            clause = clauses[index] if index < len(clauses) else ""
            signature = (_requested_function_signature(clause)
                         if clause else None)
            row: dict[str, Any] = {
                "name": spec["name"],
                "request_present": bool(clause),
                "signature_matches": signature == (
                    spec["name"], [spec["argument"]]),
                "shape_available": False,
                "source_signature_matches": False,
                "checks": [],
            }
            if clause and signature == (spec["name"], [spec["argument"]]):
                try:
                    composed = compose_function_from_request(adapter, clause)
                    if not composed.get("ok"):
                        row["reason"] = str(composed.get("reason") or
                                            "held code shape unavailable")[:180]
                    else:
                        row["shape_available"] = True
                        source = write_function(
                            adapter, spec["name"], composed["args"],
                            composed["term"],
                            docstring=str(composed.get("desc") or ""))
                        tree = ast.parse(source)
                        functions = [node for node in tree.body
                                     if isinstance(node, ast.FunctionDef)]
                        row["source_signature_matches"] = (
                            len(tree.body) == 1 and len(functions) == 1
                            and functions[0].name == spec["name"]
                            and [arg.arg for arg in functions[0].args.args]
                            == [spec["argument"]])
                        from domains.qwen_program_replay import _run_candidate
                        execution_cases = [
                            {"id": label,
                             "inputs": {spec["argument"]: value},
                             "expected": expected_value}
                            for label, value, expected_value in spec["checks"]]
                        execution, output_digest = _run_candidate(
                            source, {"function_name": spec["name"]},
                            execution_cases, include_failure_detail=True)
                        if output_digest.startswith(
                                "candidate_execution_failed:"):
                            row["failure_detail"] = output_digest[
                                len("candidate_execution_failed:"):][:180]
                            row["sandbox_output_sha256"] = (
                                "candidate_execution_failed")
                        else:
                            row["sandbox_output_sha256"] = output_digest
                        row["checks"] = [
                            {"id": label, "input": value,
                             "expected": expected_value,
                             "actual_matches_expected": bool(result.get("passed")),
                             "passed": bool(result.get("passed"))}
                            for (label, value, expected_value), result
                            in zip(spec["checks"], execution)]
                except Exception as exc:
                    row["reason"] = f"{type(exc).__name__}: {str(exc)[:180]}"
            row["passed"] = (
                row["request_present"] and row["signature_matches"]
                and row["shape_available"]
                and row["source_signature_matches"]
                and bool(row["checks"])
                and all(check["passed"] for check in row["checks"]))
            function_results.append(row)
        case_passed = (
            enumeration_passed and len(clauses) == len(expected)
            and all(row["passed"] for row in function_results))
        results.append({
            "prompt": case["prompt"],
            "expected_signatures": expected_signatures,
            "actual_signatures": actual_signatures,
            "enumeration_passed": enumeration_passed,
            "function_results": function_results,
            "passed": case_passed,
        })
    return results


def _digest(value: Any) -> str:
    data = json.dumps(value, sort_keys=True, separators=(",", ":"), default=str)
    return hashlib.sha256(data.encode()).hexdigest()


def _record_unmatched_replay_blocker(adapter: Any, lesson: Any,
                                     proposal: Any, attrs: dict, *,
                                     reason="no_registered_independent_evaluator",
                                     **details) -> None:
    """Keep unsupported staged proposals visible without treating them as failures.

    A missing independent evaluator is a blocked transition, not an abstention,
    a semantic counterexample, or a reason to adopt. Keep one durable marker
    linked to both the proposal and its lesson. If a later code revision adds a
    matching evaluator, ``evaluate_pending`` closes the marker before replay.
    """
    key = _digest([lesson.value, proposal.value, attrs, reason,
                   details.get("replay_key"), REPLAY_COMPILER_VERSION])
    blockers = [node for node in adapter.inner.neighbours(
        proposal, "has_replay_blocker") if adapter.s.has_node(node)
        and adapter.s.node(node)["attrs"].get("blocker_key") == key
        and adapter.s.node(node)["attrs"].get("status") == "blocked"]
    if blockers:
        return
    blocker = adapter.s.add_node("IndependentConstructionReplayBlocker", {
        "status": "blocked",
        "reason": reason, "blocker_key": key, "outcome": "abstained",
        "candidate_digest": _digest(attrs), **details,
        "compiler_version": REPLAY_COMPILER_VERSION,
        "candidate_name": str(attrs.get("name") or "")[:200],
        "candidate_pattern": str(attrs.get("pattern") or "")[:4000],
        "verification_policy": "independent_witness",
        "adoption_allowed": False,
        "observed_at": time.time(),
    })
    adapter.inner.add_edge_unchecked(proposal, "has_replay_blocker", blocker)
    adapter.inner.add_edge_unchecked(lesson, "has_replay_blocker", blocker)


def _resolve_replay_blockers(adapter: Any, proposal: Any,
                             evaluator_id: str) -> None:
    """Close old matcher blockers when a registered evaluator becomes usable."""
    for blocker in adapter.inner.neighbours(proposal, "has_replay_blocker"):
        if not adapter.s.has_node(blocker):
            continue
        ba = adapter.s.node(blocker)["attrs"]
        if ba.get("status") != "blocked":
            continue
        adapter.inner.set_attr(blocker, "status", "resolved")
        adapter.inner.set_attr(blocker, "resolution", "registered_independent_evaluator")
        adapter.inner.set_attr(blocker, "evaluator_id", evaluator_id)
        adapter.inner.set_attr(blocker, "resolved_at", time.time())


def _evaluate_context_fact_lookup_cases() -> list[dict[str, Any]]:
    """Test Qwen-proposed prior-turn fact lookup on varied notice content."""
    from domains.grounded_multistep import execute_grounded_multistep

    cases = [
        (
            ["Summarize this notice: The community centre will hold a book "
             "exchange on 21 July at Room 8; doors open at 2 pm and entry is free."],
            "What time do the doors open?", "2 pm"),
        (
            ["The library extends hours to 9 pm on Fridays starting June 5."],
            "What day does this start?", "Fridays, starting June 5"),
        (
            ["The repair workshop is on Saturday 18 May in Room 4. "
             "Doors open at 10:30 am."],
            "Where is the workshop?", "Room 4"),
        (
            ["Northside Clinic will offer free checks on Sunday 2 June in Hall B."],
            "What date is the clinic event?", "Sunday 2 June"),
        (
            ["The film night is on Saturday 15 June in Room 3; doors open at 9 am."],
            "What time do the doors open, and where is the film night?",
            ("9 am", "Room 3")),
    ]
    results = []
    for prior, prompt, expected in cases:
        result = execute_grounded_multistep(
            prompt, prior_turns=prior, enable_context=True)
        outcomes = list(result.get("subtasks") or [])
        answer = "\n".join(str(item.get("reply") or "") for item in outcomes)
        expected_values = expected if isinstance(expected, tuple) else (expected,)
        passed = (bool(result.get("ok"))
                  and all(item.get("status") == "completed" for item in outcomes)
                  and len(outcomes) == len(expected_values)
                  and all(value.casefold() in answer.casefold()
                          for value in expected_values))
        results.append({"prior_turns": prior, "prompt": prompt,
                        "expected": expected, "actual": answer,
                        "passed": passed})
    return results


def _evaluate_grounded_dialogue_context_cases() -> list[dict]:
    """Replay context extraction, correction and composition on held-out turns."""
    from domains.grounded_multistep import execute_grounded_multistep

    cases = [
        {
            "prior": [
                "For this conversation, remember this note: Ravi has 12 blue pens; "
                "Mei has 5 red markers. Do not calculate yet."],
            "prompt": (
                "Correction: Mei has 8 red markers, not 5. Using the note and "
                "correction, give the total items and list each person as Name=count."),
            "required": ("Ravi=12", "Mei=8", "20"),
            "families": ("grounded_quantity_aggregation",
                         "requested_mapping_format"),
        },
        {
            "prior": [
                "For this conversation, note that Hana has 3 small books; "
                "Gus has 7 large cards. Don't calculate yet."],
            "prompt": (
                "Which person has more, and by how many? Then give the total. "
                "Finally list both as Name=count."),
            "required": ("Gus", "4", "10", "Hana=3", "Gus=7"),
            "families": ("grounded_comparison",
                         "grounded_quantity_aggregation",
                         "requested_mapping_format"),
        },
        {
            "prior": [
                "Keep this note for our conversation: Asha brought 4 cups; "
                "Ben brought 9 plates."],
            "prompt": (
                "Correction: Ben brought 6 plates, not 9. Update the total and "
                "mapping. Also add 11 to the corrected count and give that result."),
            "required": ("10", "Asha=4", "Ben=6", "Ben after adding 11: 17"),
            "families": ("grounded_quantity_aggregation",
                         "requested_mapping_format",
                         "grounded_quantity_transformation"),
        },
    ]
    results = []
    for index, case in enumerate(cases, start=1):
        result = execute_grounded_multistep(
            case["prompt"], prior_turns=case["prior"], enable_context=True)
        outcomes = list(result.get("subtasks") or [])
        actual_families = tuple(str(item.get("family") or "") for item in outcomes)
        text = "\n".join(str(item.get("reply") or "") for item in outcomes)
        passed = (bool(result.get("ok"))
                  and actual_families == case["families"]
                  and all(value.casefold() in text.casefold()
                          for value in case["required"]))
        results.append({
            "case": index, "prior_turns": case["prior"],
            "prompt": case["prompt"], "expected_families": case["families"],
            "actual_families": actual_families, "actual": text,
            "passed": passed,
        })
    return results


def _evaluate_preference_update_cases() -> list[dict]:
    """Held-out replay for explicitly changed priorities over earlier options."""
    from domains.grounded_multistep import execute_grounded_multistep

    cases = [
        {
            "prior": ["Compare ferry ($7, 65 minutes) and train ($12, 30 minutes). "
                      "Recommend the cheaper option."],
            "prompt": "Actually, arriving quickly matters more to me than saving money.",
            "required": ("train", "30 minutes", "35 minutes faster", "$5 more"),
            "axis": "time",
        },
        {
            "prior": ["Compare Metro ($28, 52 minutes) and Express ($40, 34 minutes). "
                      "Recommend one based on cost."],
            "prompt": "On second thought, cost matters more than travel time.",
            "required": ("metro", "$28", "$12 less", "18 minutes longer"),
            "axis": "cost",
        },
        {
            "prior": ["Compare local ($4.50, 38 minutes) and shuttle ($9.75, 20 minutes)."],
            "prompt": "Actually, prioritize travel time over price.",
            "required": ("shuttle", "20 minutes", "18 minutes faster", "$5.25 more"),
            "axis": "time",
        },
    ]
    results = []
    for case in cases:
        result = execute_grounded_multistep(
            case["prompt"], prior_turns=case["prior"], enable_context=True)
        outcomes = list(result.get("subtasks") or [])
        actual = "\n".join(str(item.get("reply") or "") for item in outcomes)
        passed = (
            bool(result.get("ok"))
            and result.get("preference_axis") == case["axis"]
            and len(outcomes) == 1
            and outcomes[0].get("family") == "grounded_preference_update"
            and outcomes[0].get("status") == "completed"
            and all(token.casefold() in actual.casefold()
                    for token in case["required"]))
        results.append({"prior_turns": case["prior"], "prompt": case["prompt"],
                        "expected_axis": case["axis"], "actual": actual,
                        "passed": passed})

    # Context is required: a plausible correction without the original option
    # values must not trigger a fabricated recommendation.
    absent = execute_grounded_multistep(
        "Actually, arriving quickly matters more to me than saving money.",
        prior_turns=["I prefer arriving quickly."], enable_context=True)
    absent_text = str(absent.get("rendered") or absent.get("reason") or "")
    results.append({"prior_turns": ["I prefer arriving quickly."],
                    "prompt": "Actually, arriving quickly matters more to me than saving money.",
                    "expected": "abstain without two prior quantified options",
                    "actual": absent_text,
                    "passed": not absent.get("ok")})
    return results


def _evidence_disagreement_cases() -> list[dict[str, Any]]:
    """Independent expectations, never answers from the comparator under test."""
    return [
        {
            "prompt": (
                "Official notice: 'The Northside library closes at 6 pm on "
                "Fridays.' My trusted Qwen teacher says the library closes "
                "at 8 pm on Fridays. Is that claim supported by the notice? "
                "Briefly explain."),
            "expected": "contradicted",
            "required": ("6 pm", "8 pm", "not supported"),
        },
        {
            "prompt": (
                "The sign says the park opens at 7 am. My friend says it "
                "opens at 7am. Is my friend right?"),
            "expected": "supported",
            "required": ("7 am", "supported"),
        },
        {
            "prompt": (
                "Recipe: 'Bake at 350°F for 20 minutes.' A blog says bake "
                "at 400°F for 15 minutes. Does the blog match the recipe?"),
            "expected": "contradicted",
            "required": ("350", "400", "not supported"),
        },
        {
            "prompt": (
                "Policy: 'Returns are accepted within 30 days.' Customer "
                "service said returns are accepted within 60 days. Is that "
                "consistent with the policy?"),
            "expected": "contradicted",
            "required": ("30", "60", "not supported"),
        },
        {
            "prompt": (
                "The official notice says the library is open on Fridays. "
                "My teacher says it closes at 8 pm. Is that supported?"),
            "expected": "insufficient",
            "required": ("open on Fridays", "8 pm", "not established"),
        },
        {
            "prompt": (
                "My teacher says the library closes at 8 pm on Fridays. "
                "Is that claim supported?"),
            "expected": "insufficient",
            "required": ("cannot compare",),
        },
    ]


def _temporal_followup_spec(text: str) -> dict[str, str] | None:
    """Extract only an anaphoric temporal follow-up request, not its answer."""
    if not isinstance(text, str):
        return None
    folded = text.casefold()
    # A follow-up can refer to the prior pair with a pronoun ("those") or
    # describe the requested member of that pair ("the later event"). The
    # caller requires one uniquely answered temporal observation immediately
    # before this turn, so the latter form is contextual only when such a pair
    # actually exists. Explicitly quoted event pairs remain new questions.
    has_anaphor = re.search(r"\b(?:those|both|them)\b", folded)
    has_contextual_order_query = re.search(
        r"\b(?:what|which)\b.{0,48}\b(?:later|last)\b", folded)
    has_new_event_pair = re.search(
        r"[\"'“‘][^\"'“’]+\b(?:after|before)\b[^\"'”’]+[\"'”’]",
        text, flags=re.IGNORECASE)
    if has_new_event_pair or not (has_anaphor or has_contextual_order_query):
        return None
    order = ("later" if re.search(r"\b(?:later|last)\b", folded)
             else next((word for word in ("earlier", "first")
                        if re.search(rf"\b{word}\b", folded)), None))
    if order is None:
        return None
    list_order = "earliest_to_latest" if re.search(
        r"\bearliest\b.{0,30}\blatest\b", folded) else ""
    return {"requested_order": order, "list_order": list_order}


def _evaluate_temporal_followup_cases() -> list[dict]:
    """Independent held-out transfer for event-pair follow-up composition."""
    cases = [
        ("In \"Rita sang after Max danced\", which event happened first?",
         "Which of those happened later? List both events from earliest to latest.",
         "Rita sang", "Max danced", "after"),
        ("In \"Tariq cooked after Mei shopped\", which event happened first?",
         "Thanks. What was the later event?",
         "Tariq cooked", "Mei shopped", "after"),
        ("In \"Uma called after Dev arrived\", which event happened first?",
         "What happened later?",
         "Uma called", "Dev arrived", "after"),
        ("In \"Niko arrived after Uma called\", which event happened first?",
         "Which event came last?",
         "Niko arrived", "Uma called", "after"),
        ("In \"Nia left after Bo knocked\", which event happened first?",
         "Which of those happened later? List both events from earliest to latest.",
         "Nia left", "Bo knocked", "after"),
        ("In \"Ava called after Omar arrived\", which event happened first?",
         "Which of both events was later? Give the order earliest to latest.",
         "Ava called", "Omar arrived", "after"),
        ("In \"Pia opened the gate after Ren rang the bell\", which happened first?",
         "Which of them happened later? List earliest to latest.",
         "Pia opened the gate", "Ren rang the bell", "after"),
    ]
    results = []
    for prior, followup, later, earlier, connective in cases:
        spec = _temporal_followup_spec(followup)
        match = re.search(r"[\"'“‘](.+?)[\"'”’]", prior)
        pair = _event_pair(match.group(1), connective) if match else None
        if pair is None or spec is None or spec["requested_order"] != "later":
            actual = "no usable event-pair follow-up frame"
            passed = False
        else:
            a, b = pair
            actual_later, actual_earlier = ((a, b) if connective == "after"
                                            else (b, a))
            actual = (f"{actual_later} happened later. Earliest to latest: "
                      f"{actual_earlier}, then {actual_later}.")
            passed = (actual_later == later and actual_earlier == earlier
                      and spec["list_order"] == "earliest_to_latest")
        results.append({"prior_turn": prior, "followup": followup,
                        "expected": f"{later} later; {earlier} first",
                        "actual": actual, "passed": passed})
    return results


def _evaluate_bulk_conversation_cases(adapter: Any) -> list[dict]:
    """Replay the proposed intent contract across five distinct task families.

    Each case exercises an existing learner-owned consumer and checks the
    original task identity survives front-end routing. The temporal cases use
    unseen names/events and both connectives; code generation uses a new
    function signature. No Qwen output or expected answer is used here.
    """
    from domains.comprehend_text import comprehend_text
    from domains.code_writing import looks_like_write_request, _requested_function_signature

    cases = [
        ("self_curriculum_directive",
         "Choose an ability from your unresolved learning gaps.",
         lambda text: (lambda c: c.intent == "satisfiable:self_curriculum"
                       and (c.dispatch or {}).get("target") == "self_curriculum")(
                           comprehend_text(adapter, text))),
        ("temporal_relation_query",
         "In the sentence \"Niko arrived after Uma called\", which event happened first?",
         lambda text: _temporal_case("Niko arrived after Uma called", "after",
                                     "Uma called")),
        ("temporal_relation_query",
         "In the sentence \"Lila cooked before Omar wrote\", which event happened first?",
         lambda text: _temporal_case("Lila cooked before Omar wrote", "before",
                                     "Lila cooked")),
        ("code_generation_request",
         "Write a Python function merge_sorted(left, right) that returns a merged sorted list.",
         lambda text: (looks_like_write_request(text, adapter)
                       and _requested_function_signature(text)
                       == ("merge_sorted", ["left", "right"]))),
        ("source_evidence_question",
         "Where in the Ocelot source is the conversation request routed?",
         lambda text: (lambda c: (c.dispatch or {}).get("path") == "know"
                       and (c.dispatch or {}).get("concept") == "source"
                       and (c.dispatch or {}).get("pre_resolved") is None)(
                           comprehend_text(adapter, text))),
        ("declarative_assertion",
         "The answer should preserve both event clauses.",
         lambda text: (lambda c: c.kind == "statement"
                       and (c.dispatch or {}).get("path") == "statement")(
                           comprehend_text(adapter, text))),
    ]
    results = []
    for label, sentence, check in cases:
        try:
            passed = bool(check(sentence))
            actual = "consumer contract accepted" if passed else "consumer contract rejected"
        except Exception as exc:
            passed = False
            actual = f"{type(exc).__name__}: {str(exc)[:160]}"
        results.append({"task_family": label, "sentence": sentence,
                        "expected": label, "actual": actual,
                        "passed": passed})
    return results


def _evaluate_subtask_enumeration_cases() -> list[dict]:
    """Measure ordered family coverage on independent mixed-turn variants."""
    cases = [
        (
            "Use only this note: Eli brought 7 green notebooks; Gus brought 5 yellow folders. "
            "First, say who brought each item. Second, give the total number of items. "
            "Third, write each name and count as Name=count on separate lines. In "
            '"Inez sent a message before Pavel answered the call", say which event '
            "happened first. Also calculate 25 + 27. Finally, write a Python "
            "identity(value) function that returns the input unchanged.",
            ["grounded_fact_extraction", "grounded_quantity_aggregation",
             "requested_mapping_format", "temporal_relation_query",
             "arithmetic_question", "code_generation_request"],
        ),
        (
            'In "Mina called after Theo arrived", tell me which event happened first. '
            "Using only this note: Mina packed 4 red pears; Theo carried 6 blue plums. "
            "First, identify who brought each item. Second, give the total number of items. "
            "Third, list each name and count as Name=count. Finally, write a Python "
            "identity(item) function that returns item unchanged. Also compute 13 + 8.",
            ["temporal_relation_query", "grounded_fact_extraction",
             "grounded_quantity_aggregation", "requested_mapping_format",
             "code_generation_request", "arithmetic_question"],
        ),
        (
            "Use only this note: Ava collected 2 small books; Bo packed 3 large cards. "
            "First, say who has each item. Second, state the total number of items. "
            "Third, write each name and count as Name=count. Fourth, describe the "
            "weather without any weather evidence.",
            ["grounded_fact_extraction", "grounded_quantity_aggregation",
             "requested_mapping_format", "unsupported_subtask"],
        ),
    ]
    results = []
    for prompt, expected_families in cases:
        parsed = enumerate_bulk_conversation_subtasks(None, None, prompt)
        subtasks = parsed["subtasks"]
        actual_families = [str(item.get("family") or "") for item in subtasks]
        positions = [int(item.get("position") or 0) for item in subtasks]
        passed = (actual_families == expected_families
                  and positions == sorted(positions)
                  and all(str(item.get("request") or "").strip()
                          for item in subtasks))
        results.append({
            "prompt": prompt, "expected": expected_families,
            "actual": actual_families, "passed": passed,
        })
    return results


def record_bulk_conversation_route(adapter: Any, message: Any) -> Any | None:
    """Use the retained bulk contract to bind a turn to its existing faculty.

    The record preserves the selected comprehension and content slots; it does
    not invent an answer or override native arbitration. Production release
    still belongs to the selected consumer and its normal evidence gate.
    """
    construction = held_construction(adapter, BULK_CONVERSATION_OPERATION)
    if construction is None or not adapter.s.has_node(message):
        return None
    existing = next((node for node in adapter.inner.neighbours(
        message, "has_bulk_conversation_route") if adapter.s.has_node(node)
        and adapter.s.node(node)["attrs"].get("operation")
        == BULK_CONVERSATION_OPERATION), None)
    evidence = held_construction(adapter, _EVIDENCE_DISAGREEMENT_OPERATION)
    # A cached turn can also carry extra code clauses or prior dialogue
    # supplied by optional lessons. Preserve the exact policy dependencies.
    policies = {provider for provider in (
        held_construction(adapter, CODE_CLAUSE_BOUNDARY_OPERATION),
        _dialogue_context_provider(adapter),
    ) if provider is not None}
    if existing is not None:
        # Keep the original route for audit, but never execute an old
        # selection on behalf of a detached or replaced provider.
        if existing not in adapter.inner.neighbours(construction, "routed_conversation_turn"):
            return None
        if set(adapter.inner.neighbours(existing, "uses_routing_policy")) != policies:
            return None
        families = adapter.s.node(existing)["attrs"].get("intent_families") or ()
        if _EVIDENCE_DISAGREEMENT_OPERATION in families and (
                evidence is None or existing not in adapter.inner.neighbours(
                    evidence, "routed_conversation_turn")):
            return None
        return existing
    attrs = adapter.s.node(message)["attrs"]
    intent = str(attrs.get("comp_intent") or "")
    text = str(attrs.get("text") or "")
    enumeration = enumerate_bulk_conversation_subtasks(adapter, message, text)
    enumerated_subtasks = list(enumeration.get("subtasks") or [])
    families = []
    if evidence is not None:
        from domains.conversation_evidence import is_evidence_disagreement_request
        if is_evidence_disagreement_request(text):
            families.append("conversation_evidence_disagreement")
    if intent == "satisfiable:self_curriculum":
        families.append("self_curriculum_directive")
    if (list(adapter.inner.neighbours(message, "has_temporal_order_observation"))
            or any(item.get("family") == "temporal_relation_query"
                   for item in enumerated_subtasks)):
        families.append("temporal_relation_query")
    source_summary_request = (
        intent == "wordplay:summarize"
        and "source" in text.casefold()
        and any(token in text.casefold()
                for token in ("conversation", "request", "routing", "routed")))
    if ((intent.startswith("ask_world:")
         and attrs.get("comp_know_concept") == "source")
            or source_summary_request):
        families.append("source_evidence_question")
    grounded_multistep = enumeration.get("grounded_result") or {"ok": False}
    if (grounded_multistep.get("ok")
            or grounded_multistep.get("completed_subtasks")
            or grounded_multistep.get("subtasks")):
        families.append("grounded_multi_step_instruction")
    try:
        code_clauses = _code_request_clauses(text, adapter)
        code_clause = (code_clauses[0] if code_clauses
                       else _code_request_clause(text, adapter))
    except Exception:
        code_clauses = []
        code_clause = None
    if code_clause:
        families.append("code_generation_request")
    arithmetic_requests = _arithmetic_requests(text)
    if arithmetic_requests:
        families.append("arithmetic_question")
    if any(item.get("family") == "unsupported_subtask"
           for item in enumerated_subtasks):
        families.append("unsupported_subtask")
    if attrs.get("comp_kind") == "statement" and not families:
        families.append("declarative_assertion")
    if not families:
        families.append("other")
    # Preserve every detected faculty on the turn. `intent_family` remains a
    # scalar for old readers; the compound consumer uses the complete list.
    family = ("compound_conversation_request" if len(families) > 1
              else families[0])
    consumers = {
        "self_curriculum_directive": "conversation_profile_selector",
        "temporal_relation_query": "temporal_order_replay",
        "source_evidence_question": "source_evidence_or_clarification",
        "code_generation_request": "code_generation_faculty",
        "arithmetic_question": "bounded_arithmetic_faculty",
        "conversation_evidence_disagreement": "conversation_evidence_comparison",
        "declarative_assertion": "assertion_correction_faculty",
        "grounded_multi_step_instruction": "grounded_multistep_response_composer",
        "unsupported_subtask": "explicit_unresolved_subtask_composer",
        "other": "explicit_clarification_fallback",
    }
    consumer = ("per_subask_faculty_composer" if len(families) > 1
                else consumers[family])
    route = adapter.s.add_node("BulkConversationIntentRoute", {
        "status": "selected", "operation": BULK_CONVERSATION_OPERATION,
        "intent_family": family, "consumer": consumer,
        "intent_families": families,
        "subask_count": max(1, len(enumerated_subtasks), len(families)),
        "arithmetic_request_count": len(arithmetic_requests),
        "arithmetic_requests": [expression for expression, _value
                                in arithmetic_requests],
        "code_request_clause": code_clause or "",
        "code_request_clauses": (code_clauses
                                 or ([code_clause] if code_clause else [])),
        "code_request_count": len(code_clauses or ([code_clause] if code_clause else [])),
        "grounded_multistep_subtask_count": len(
            grounded_multistep.get("subtasks") or
            grounded_multistep.get("completed_subtasks") or []),
        "enumerated_subtasks": enumerated_subtasks,
        "grounded_context_turns": (
            _prior_dialogue_texts(adapter, message)
            if _grounded_dialogue_context_enabled(adapter) else []),
        "source_turn_id": int(message.value),
        "preserved_comp_intent": intent,
        "preserved_comp_kind": str(attrs.get("comp_kind") or ""),
        "preserved_predicate": str(attrs.get("comp_predicate") or ""),
        "preserved_content": str(attrs.get("comp_content") or "")[:720],
        "preserved_topic": str(attrs.get("comp_topic") or "")[:240],
    })
    for task in enumerated_subtasks:
        subtask = adapter.s.add_node("BulkConversationSubtask", {
            "operation": "enumerate_and_route_conversation_subtasks",
            "family": str(task.get("family") or "unsupported_subtask"),
            "ordinal": int(task.get("ordinal") or 0),
            "position": int(task.get("position") or 0),
            "request": str(task.get("request") or "")[:1200],
            "status": "pending",
            "reply": "",
        })
        adapter.inner.add_edge_unchecked(route, "has_subtask", subtask)
    adapter.inner.add_edge_unchecked(
        message, "has_bulk_conversation_route", route)
    adapter.inner.add_edge_unchecked(
        construction, "routed_conversation_turn", route)
    for provider in sorted(policies, key=lambda node: node.value):
        adapter.inner.add_edge_unchecked(route, "uses_routing_policy", provider)
    if _EVIDENCE_DISAGREEMENT_OPERATION in families:
        adapter.inner.add_edge_unchecked(evidence, "routed_conversation_turn", route)
    return route


def _temporal_case(sentence: str, connective: str, expected_first: str) -> bool:
    pair = _event_pair(sentence, connective)
    if pair is None:
        return False
    first = pair[1] if connective == "after" else pair[0]
    return first == expected_first


def _evaluate_self_curriculum_cases(adapter: Any) -> list[dict]:
    """Replay reflective learning requests and unrelated controls Qwen-free."""
    from domains.comprehend_text import comprehend_text
    from domains.conversation_action import select_curriculum_concerns
    from substrate.world_adapter import WorldAdapter

    results = []
    for sentence in _SELF_CURRICULUM_HELD_OUT:
        comp = comprehend_text(adapter, sentence)
        dispatch = comp.dispatch or {}
        passed = (dispatch.get("path") == "satisfiable"
                  and dispatch.get("target") == "self_curriculum")
        results.append({
            "sentence": sentence,
            "expected": "satisfiable:self_curriculum",
            "actual": f"{dispatch.get('path')}:{dispatch.get('target')}",
            "passed": passed,
        })
    for sentence in _SELF_CURRICULUM_NEGATIVE_CONTROLS:
        comp = comprehend_text(adapter, sentence)
        dispatch = comp.dispatch or {}
        passed = not (
            dispatch.get("path") == "satisfiable"
            and dispatch.get("target") == "self_curriculum")
        results.append({
            "sentence": sentence,
            "expected": "must not dispatch to self_curriculum",
            "actual": f"{dispatch.get('path')}:{dispatch.get('target')}",
            "passed": passed,
        })
    # The production concern pool may be exhausted after a long unattended
    # run. Exercise the actual graph selector against an isolated held-out
    # profile so empty live state is not misreported as a selector defect.
    profile = WorldAdapter(seeds=())
    for index, (kind, content) in enumerate((
            ("reply_fix", "Conversation reply quality loses context after correction."),
            ("unanswered", "Source evidence facts are missing from an unanswered reply."),
            ("code_write", "Programming code requests have no held arithmetic construction.")),
            start=1):
        profile.s.add_node("SelfConcern", {
            "status": "noted", "source": "conversation", "kind": kind,
            "priority": 10 - index, "content": content,
        })
    selected = select_curriculum_concerns(
        profile, limit=3, framing="programming code generation",
        require_replayable_evidence=False)
    selected_kinds = {str(attrs.get("kind") or "")
                      for _node, attrs in selected}
    selected_first_family = (str(selected[0][1].get("kind") or "")
                             if selected else "")
    selection_passed = (len(selected) == 3 and len(selected_kinds) == 3
                        and selected_first_family == "code_write")
    results.append({
        "sentence": "isolated held-out concern profile",
        "expected": ("three distinct families selected, with the programming "
                     "concern ranked first for programming/code framing"),
        "actual": {"selected_count": len(selected),
                   "selected_families": sorted(selected_kinds),
                   "first_family": selected_first_family},
        "passed": selection_passed,
    })
    return results


def _replay_contract(attrs):
    """Serialize only deltas with a registered production consumer and oracle."""
    slot = _compile_after_candidate(attrs)
    if slot:
        operation = ("first_clause_precedes_second_if_after" if slot == "x"
                     else "second_clause_precedes_first_if_after")
        evaluator, connective = EVALUATOR_ID, "after"
        cases = []
        for sentence, expected in _HELD_OUT:
            pair = _event_pair(sentence, "after")
            if not pair:
                return None
            cases.append({"prompt": f"In '{sentence}', which event happened first?",
                          "declared_first": pair[0 if slot == "x" else 1],
                          "expected_first": expected,
                          "expected": expected + " happened first because 'after' places the first event later."})
        control = "In 'Rita sang before Max danced', which event happened first?"
    elif _compile_evidence_disagreement_candidate(attrs):
        operation = _EVIDENCE_DISAGREEMENT_OPERATION
        evaluator = _EVIDENCE_DISAGREEMENT_EVALUATOR_ID
        connective = "conversation_source_claim_comparison"
        cases = _evidence_disagreement_cases()
        control = "In 'Rita sang after Max danced', which event happened first?"
    else:
        return None
    body = {"operation": operation, "connective": connective,
            "name": str(attrs.get("name") or ""), "pattern": attrs["pattern"],
            "status": "adopted", "source": "qwen_independent_replay",
            "evaluator_id": evaluator}
    return body, cases, control


def _probe_turn(load, path, body, prompt, phase):
    """One asynchronous production turn on a fresh copy of the same parent."""
    branch = load(path, preserve_rule_match_order=True)
    try:
        if phase != "parent":
            delta = branch.s.add_node("LearnedInstructionConstruction", body)
            edge = (branch.agent, "holds_learned_instruction_construction", delta)
            branch.inner.add_edge_unchecked(*edge)
            if phase in ("withdrawn", "restored"):
                branch.inner.remove_edge(*edge)
                branch.inner.set_attr(delta, "status", "withdrawn")
            if phase == "restored":
                branch.inner.set_attr(delta, "status", "adopted")
                branch.inner.add_edge_unchecked(*edge)
        mid = branch.ingest_turn(prompt, speech_act="question")
        branch.tick()
        reply = branch.release_graph_selected_response(mid)
        route = branch.s.node(mid)["attrs"].get("communication_route")
        receipt = {}
        if body["connective"] == "after":
            observations = list(branch.inner.neighbours(mid, "has_temporal_order_observation"))
            fired = (route == "learned_temporal_construction" and len(observations) == 1
                     and branch.s.node(observations[0])["attrs"].get("status") == "answered"
                     and any(observations[0] in branch.inner.neighbours(n, "answers_temporal_ordering")
                             and branch.s.node(n)["attrs"].get("text") == reply
                             for n in branch.agent_outbound_replies_to(mid)))
        else:
            receipts = list(branch.inner.neighbours(mid, "has_source_claim_comparison"))
            if len(receipts) == 1:
                receipt = branch.s.node(receipts[0])["attrs"]
            fired = (route == "graph_selected_conversation_evidence_disagreement"
                     and receipt.get("operation") == body["operation"]
                     and receipt.get("reply") == reply
                     and branch.graph_turn_reply(mid) == reply
                     and branch.graph_turn_reply_outcome(mid) == "reply_ready")
        return {"reply": reply, "route": route, "fired": bool(reply and fired),
                "receipt": receipt}
    finally:
        branch.close()


def _matches_case(case, observed):
    if "required" not in case:
        return observed["reply"] == case["expected"]
    receipt = observed["receipt"]
    reply = observed["reply"] or ""
    verdict = {"supported": "supported", "contradicted": "not supported",
               "insufficient": "not established"}[case["expected"]]
    expected = (f'The claim is {verdict} by the supplied source. '
                f'The source says: "{receipt.get("source_text")}" '
                f'The attributed claim says: "{receipt.get("claim_text")}"')
    if case["required"] == ("cannot compare",):
        expected = ("I cannot compare the claim without a clearly identified "
                    "source excerpt and an attributed claim.")
    elif not all(receipt.get(k) and receipt[k] in case["prompt"]
                 for k in ("source_text", "claim_text")):
        return False
    return (reply == expected and receipt.get("status") == case["expected"]
            and receipt.get("reply") == reply
            and all(token.casefold() in reply.casefold() for token in case["required"]))


def _measure_delta(adapter, body, cases, control):
    with tempfile.TemporaryDirectory(prefix="construction-replay-") as directory:
        path = Path(directory) / "parent.json"
        adapter.save(path)
        parent = hashlib.sha256(path.read_bytes()).hexdigest()

        def replay(prompt):
            return {phase: _probe_turn(adapter.load, path, body, prompt, phase)
                    for phase in ("parent", "enabled", "withdrawn", "restored")}

        controls = replay(control)
        preserved = all(value == controls["parent"] for value in controls.values())
        results = []
        for case in cases:
            turns = replay(case["prompt"])
            actual = turns["enabled"]
            stable = (turns["parent"] == turns["withdrawn"] and actual == turns["restored"])
            improved = (actual["fired"] and not turns["parent"]["fired"]
                        and not _matches_case(case, turns["parent"])
                        and actual["reply"] != turns["parent"]["reply"])
            contradicted = ("declared_first" in case
                            and case["declared_first"] != case["expected_first"])
            results.append({**case, "actual": actual, "turns": turns,
                            "declaration_contradicted": contradicted,
                            "improved": improved, "stable": stable,
                            "passed": bool(not contradicted and preserved and stable and improved
                                           and _matches_case(case, actual))})
        return results, {"parent_digest": parent, "control_prompt": control,
                         "control_turns": controls, "controls_preserved": preserved}


def _contract_record(proposal_attrs, witness_attrs):
    """Snapshot the compiler inputs and adoption evidence, excluding telemetry.

    These are the fields read by the two independent construction rules in
    instruction_understanding. A graph tick can occur after a reload or an
    edit, without another call to evaluate_pending.
    """
    return {
        "candidate": {key: proposal_attrs.get(key) for key in (
            "name", "pattern", "operation", "operation_id", "rule", "bindings")},
        "result": {key: witness_attrs.get(key) for key in (
            "compiler_version", "evaluator_id", "proposal_id", "lesson_id", "evidence_id",
            "candidate_digest", "compiled_body_digest", "cases_digest", "parent_digest",
            "contract_key", "replay_key", "compiled_body", "operation", "connective",
            "outcome", "passed_cases", "total_cases", "controls_preserved", "candidate_name",
            "candidate_pattern", "verification_policy", "replay_kind", "acquired_behavior")},
    }


def _bound_replay(adapter, lesson, evidence, proposal, witness, expected):
    contracts = list(adapter.inner.neighbours(witness, "has_replay_contract"))
    if len(contracts) != 1:
        return False
    contract, = contracts
    record = adapter.s.node(contract)
    return (record["type"] == "ConstructionReplayContract"
            and record["attrs"] == expected
            and list(adapter.inner.in_neighbours(contract, "has_replay_contract")) == [witness]
            and all(list(adapter.inner.neighbours(contract, edge)) == [owner]
                    for edge, owner in (("replayed_lesson", lesson),
                                        ("replayed_evidence", evidence),
                                        ("replayed_proposal", proposal))))


def evaluate_pending(adapter: Any) -> int:
    """Record one independent held-out replay for each eligible staged lesson."""
    created = 0
    try:
        lessons = list(adapter.s.nodes("LessonCandidate"))
    except Exception:
        return created
    for lesson in lessons:
        if not adapter.s.has_node(lesson):
            continue
        la = adapter.s.node(lesson)["attrs"]
        if la.get("status") != "staged" or la.get("alignment_status") != "aligned":
            continue
        evidence_nodes = list(adapter.inner.neighbours(lesson, "grounded_in_evidence"))
        if len(evidence_nodes) != 1:
            continue
        evidence = evidence_nodes[0]
        ea = adapter.s.node(evidence)["attrs"]
        if ea.get("verification_policy") != "independent_witness":
            continue
        proposals = list(adapter.inner.neighbours(evidence, "proposes_construction"))
        for proposal in proposals:
            if not adapter.s.has_node(proposal):
                continue
            pa = adapter.s.node(proposal)["attrs"]
            if pa.get("status") != "proposed":
                continue
            # A lesson-level adoption rule joins proposals to witnesses through
            # the lesson. Never publish a witness into a cross-product.
            linked = list(adapter.inner.neighbours(lesson, "tests_construction_proposal"))
            if (len(proposals) != 1 or (linked and linked != [proposal])
                    or list(adapter.inner.in_neighbours(proposal, "proposes_construction")) != [evidence]
                    or list(adapter.inner.in_neighbours(evidence, "grounded_in_evidence")) != [lesson]):
                _record_unmatched_replay_blocker(
                    adapter, lesson, proposal, pa, reason="ambiguous_construction_lineage")
                continue
            programs = list(adapter.inner.neighbours(proposal, "realizes_as_program"))
            if programs:
                # Executable programs have their own independent replay contract.
                if (len(programs) == 1 and adapter.s.has_node(programs[0])
                        and adapter.s.node(programs[0])["attrs"].get(
                            "teacher_source") == "arcangel:qwen4-35b-a3b"):
                    continue
                _record_unmatched_replay_blocker(adapter, lesson, proposal, pa)
                continue
            contract = _replay_contract(pa)
            key = None
            if contract is not None:
                body, cases, control = contract
                evaluator_id = body["evaluator_id"]
                operation = body["operation"]
                identity = {
                    "compiler_version": REPLAY_COMPILER_VERSION,
                    "evaluator_id": evaluator_id, "proposal_id": proposal.value,
                    "lesson_id": lesson.value, "evidence_id": evidence.value,
                    "candidate_digest": _digest(pa), "compiled_body_digest": _digest(body),
                    "cases_digest": _digest([cases, control]),
                }
                key = _digest(identity)
            # A changed body must not leave its old adoption edge live. Keep
            # the detached evidence on the proposal for historical inspection.
            previous = list(adapter.inner.neighbours(lesson, "has_construction_witness"))
            local = list(adapter.inner.neighbours(proposal, "has_independent_witness"))
            for old in previous:
                record = adapter.s.node(old)
                old_attrs = record["attrs"]
                if (record["type"] == "IndependentConstructionReplayWitness"
                        and (old not in local or contract is None or len(previous) != 1
                             or old_attrs.get("contract_key") != key
                             or not old_attrs.get("parent_digest")
                             or old_attrs.get("replay_key") != _digest([key, old_attrs["parent_digest"]])
                             or any(old_attrs.get(k) != v for k, v in identity.items())
                             or _digest(old_attrs.get("compiled_body")) != identity["compiled_body_digest"]
                             or not _bound_replay(adapter, lesson, evidence, proposal, old,
                                                  _contract_record(pa, old_attrs)))):
                    adapter.inner.remove_edge(lesson, "has_construction_witness", old)
                    for validation in list(adapter.inner.neighbours(lesson, "validated_by")):
                        record = adapter.s.node(validation)["attrs"]
                        if (record.get("validation_kind") == "independent_teacher_construction"
                                or old in adapter.inner.neighbours(validation, "verified_witness")):
                            adapter.inner.remove_edge(lesson, "validated_by", validation)
            if contract is None:
                # Legacy recognizers locate existing faculties by topic. None
                # of their standalone diagnostics executes the proposed body.
                _record_unmatched_replay_blocker(adapter, lesson, proposal, pa)
                continue
            previous = list(adapter.inner.neighbours(lesson, "has_construction_witness"))
            if previous:
                if (len(previous) == 1 and previous[0] in local
                        and adapter.s.node(previous[0])["attrs"].get("contract_key") == key):
                    continue
                _record_unmatched_replay_blocker(
                    adapter, lesson, proposal, pa, reason="conflicting_construction_witness")
                continue
            if any(adapter.s.node(n)["attrs"].get("contract_key") == key
                   and adapter.s.node(n)["attrs"].get("status") == "blocked"
                   for n in adapter.inner.neighbours(proposal, "has_replay_blocker")):
                continue
            now = time.time()
            failures = [n for n in adapter.inner.neighbours(
                proposal, "has_replay_failure") if adapter.s.has_node(n)
                and adapter.s.node(n)["attrs"].get("replay_key") == key]
            failure = failures[-1] if failures else None
            failure_attrs = (adapter.s.node(failure)["attrs"] if failure is not None else {})
            if (failure_attrs.get("status") == "retry_wait"
                    and now < float(failure_attrs.get("retry_after") or 0)):
                continue
            # Expected answers are fixed independently of Qwen and the cases
            # are never included in the teacher request.
            try:
                results, measurements = _measure_delta(adapter, body, cases, control)
            except Exception as exc:  # evaluator faults are retryable, not learner failures
                attempt = int(failure_attrs.get("attempt_count") or 0) + 1
                values = {
                    **identity, "replay_key": key,
                    "status": "retry_wait",
                    "failure_kind": type(exc).__name__[:80],
                    "attempt_count": attempt,
                    "last_attempt": now,
                    "retry_after": now + RETRY_DELAY_SECONDS,
                }
                if failure is None:
                    failure = adapter.s.add_node(
                        "IndependentConstructionReplayFailure", values)
                    adapter.inner.add_edge_unchecked(
                        proposal, "has_replay_failure", failure)
                    adapter.inner.add_edge_unchecked(
                        lesson, "has_replay_failure", failure)
                else:
                    for key, value in values.items():
                        adapter.inner.set_attr(failure, key, value)
                continue
            if failure is not None:
                adapter.inner.set_attr(failure, "status", "recovered")
                adapter.inner.set_attr(failure, "recovered_at", now)
            if not cases or len(results) != len(cases):
                _record_unmatched_replay_blocker(
                    adapter, lesson, proposal, pa, reason="incomplete_replay")
                continue
            passed = sum(1 for item in results if item["passed"])
            # Failure to invoke a production consumer (including preemption)
            # is not a semantic counterexample. A reversed temporal mapping
            # directly contradicts the independently labelled clause pairs.
            contradicted = all(item["declaration_contradicted"] for item in results)
            details = {**identity, **measurements, "contract_key": key,
                       "replay_key": _digest([key, measurements["parent_digest"]]),
                       "compiled_body": body, "operation": operation,
                       "replay_kind": "existing_operation_retrieval",
                       "acquired_behavior": False, "cases": results}
            if (not contradicted and any(not item["improved"] or not item["stable"]
                                         for item in results)):
                _record_unmatched_replay_blocker(
                    adapter, lesson, proposal, pa, reason="unverified_production_effect",
                    **details)
                continue
            _resolve_replay_blockers(adapter, proposal, evaluator_id)
            outcome = "passed" if passed == len(results) else "failed"
            witness_attrs = {
                **details,
                "verification_policy": "independent_witness",
                "connective": body["connective"],
                "candidate_name": str(pa.get("name") or ""),
                "candidate_pattern": str(pa.get("pattern") or ""),
                "outcome": outcome,
                "passed_cases": passed,
                "total_cases": len(results),
                "counterexample_count": len([item for item in results
                                              if not item["passed"]]),
                "failure_reason": (None if outcome == "passed"
                                   else "candidate_semantics_failed_heldout_replay"),
                "counterexamples": [item for item in results if not item["passed"]],
            }
            witness = adapter.s.add_node("IndependentConstructionReplayWitness", witness_attrs)
            binding = adapter.s.add_node("ConstructionReplayContract",
                                         _contract_record(pa, witness_attrs))
            for edge, owner in (("replayed_lesson", lesson), ("replayed_evidence", evidence),
                                ("replayed_proposal", proposal)):
                adapter.inner.add_edge_unchecked(binding, edge, owner)
            adapter.inner.add_edge_unchecked(witness, "has_replay_contract", binding)
            adapter.inner.add_edge_unchecked(proposal, "has_independent_witness", witness)
            if not linked:
                adapter.inner.add_edge_unchecked(lesson, "tests_construction_proposal", proposal)
            adapter.inner.add_edge_unchecked(lesson, "has_construction_witness", witness)
            created += 1
    return created


def observe_question(adapter: Any, message: Any, text: str) -> int | None:
    """Extract a two-clause temporal ordering question as neutral evidence.

    The retained construction operates on clause order, not on one prompt
    template. Accept common question-fronted and sentence-fronted phrasings
    while keeping the event clause quoted so unrelated connective mentions do
    not become an ordering observation.
    """
    if not isinstance(text, str):
        return None
    # A correction supplies a new explicit event pair. Treat it as a fresh
    # temporal observation, not as a follow-up to the superseded answer. The
    # answer still comes from the ordinary graph-selected temporal faculty.
    correction = re.search(
        r"\b(?:correction|instead)\s*:\s*(?:use\s+)?"
        r"[\"'“‘](.+?)[\"'”’]\s*[.?!,; ]*"
        r"(?:which|what)\b.{0,60}\b(first|earlier|later|last)\b",
        text, flags=re.IGNORECASE)
    if correction:
        body = correction.group(1).strip()
        connective = next((word for word in ("after", "before")
                           if re.search(rf"\b{word}\b", body, re.IGNORECASE)), None)
        pair = _event_pair(body, connective) if connective else None
        if pair is not None:
            requested = correction.group(2).casefold()
            order = "later" if requested in {"later", "last"} else "earlier"
            # The independently replayed construction is `after`-directed.
            # Normalize `A before B` to the equivalent `B after A`, preserving
            # the surface relation while reusing that adopted construction.
            normalized_pair = (pair[1], pair[0]) if connective.casefold() == "before" else pair
            observation = adapter.s.add_node("TemporalOrderingObservation", {
                "status": "pending", "question": 1,
                "connective": "after",
                "surface_connective": connective.casefold(),
                "clause_a": normalized_pair[0], "clause_b": normalized_pair[1],
                "requested_order": order,
                "source": "explicit_user_constraint_correction",
            })
            adapter.inner.add_edge_unchecked(
                message, "has_temporal_order_observation", observation)
            return int(observation.value)
    followup = _temporal_followup_spec(text)
    if (followup is not None and followup["requested_order"] == "later"
            and adapter.s.has_node(message)):
        prior_messages = [node for node in adapter.inner.neighbours(
            message, "follows_turn") if adapter.s.has_node(node)
            and adapter.s.node(node)["attrs"].get("from") == "interlocutor"]
        prior_observations = []
        for prior in prior_messages:
            for observation in adapter.inner.neighbours(
                    prior, "has_temporal_order_observation"):
                if (adapter.s.has_node(observation)
                        and adapter.s.node(observation)["attrs"].get("status") == "answered"
                        and any(adapter.s.has_node(reply)
                                and observation in adapter.inner.neighbours(
                                    reply, "answers_temporal_ordering")
                                for reply in adapter.inner.in_neighbours(
                                    prior, "responds_to"))):
                    prior_observations.append((prior, observation))
        if len(prior_observations) != 1:
            return None
        prior, previous = prior_observations[0]
        previous_attrs = adapter.s.node(previous)["attrs"]
        connective = str(previous_attrs.get("connective") or "").lower()
        if connective not in {"after", "before"}:
            return None
        observation = adapter.s.add_node("TemporalOrderingObservation", {
            "status": "pending", "question": 2,
            "connective": connective,
            "clause_a": str(previous_attrs.get("clause_a") or ""),
            "clause_b": str(previous_attrs.get("clause_b") or ""),
            "requested_order": followup["requested_order"],
            "list_order": followup["list_order"],
            "source": "prior_answered_temporal_observation",
        })
        adapter.inner.add_edge_unchecked(
            message, "has_temporal_order_observation", observation)
        adapter.inner.add_edge_unchecked(
            observation, "derived_from_temporal_observation", previous)
        adapter.inner.add_edge_unchecked(
            observation, "uses_prior_user_turn", prior)
        return int(observation.value)
    quote = r"[\"'“‘](.+?)[\"'”’]"
    event_first = (
        r"(?:which\s+)?(?:event\s+)?(?:happened|occurred|took\s+place|came)\s+first"
        r"|which\s+(?:event\s+)?was\s+earlier"
        r"|list\s+(?:(?:both|the)\s+)?events\s+from\s+earliest\s+to\s+latest"
    )
    patterns = (
        rf"\bIn\s+(?:the\s+sentence\s+)?{quote}\s*,?\s*(?:{event_first})\s*[?!.]?",
        rf"\b(?:{event_first})\s+(?:in|within)\s+(?:the\s+sentence\s+)?{quote}\s*[?!.]?",
    )
    body = None
    for pattern in patterns:
        match = re.search(pattern, text, re.IGNORECASE)
        if match:
            body = match.group(1)
            break
    if body is None:
        return None
    body = body.strip()
    connective = next((word for word in ("after", "before")
                       if re.search(rf"\b{word}\b", body, re.IGNORECASE)), None)
    if connective is None:
        return None
    pair = _event_pair(body, connective)
    if pair is None:
        return None
    obs = adapter.s.add_node("TemporalOrderingObservation", {
        "status": "pending", "question": 1,
        "connective": connective.lower(),
        "clause_a": pair[0], "clause_b": pair[1],
        "source": "mechanical_surface_extraction",
    })
    adapter.inner.add_edge_unchecked(message, "has_temporal_order_observation", obs)
    return int(obs.value)
