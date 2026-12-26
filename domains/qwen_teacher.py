"""Arcangel transport for graph-selected evidence requests."""
from dataclasses import asdict, is_dataclass
import fcntl
import hashlib
import json
import os
from pathlib import Path
from time import monotonic
from typing import Any, Mapping

import requests

from domains.no_llm import assert_llm_allowed
from domains.openai_teacher import (
    SHADOW_INTERPRETATION_SCHEMA,
    TEACHER_EVIDENCE_SCHEMA,
    ShadowInterpretationEvidence,
    ShadowInterpretationQuestion,
    TeacherEvidence,
    TeacherSchemaError,
    TeacherQuestion,
    TeacherTransportError,
)

BASE_URL = "http://127.0.0.1:8082/v1"
MODEL = "qwen4-35b-a3b"
MAX_BYTES = 64 * 1024


def _auth_headers() -> dict[str, str]:
    """Bearer key for the local/forwarded OpenAI-compatible teacher gateway.

    The local ArcAngel server needs no auth, but the SSH-forwarded Qwen4
    gateway on queen requires its key. Prefer an explicit environment override,
    then the standard local key file; omit the header when none is configured.
    """
    key = (os.environ.get("OCELOT_QWEN_API_KEY")
           or os.environ.get("VLLM_API_KEY") or "").strip()
    if not key:
        key_path = Path.home() / ".config" / "opencode" / "hyperqwen-api-key"
        try:
            key = key_path.read_text(encoding="utf-8").strip()
        except OSError:
            key = ""
    return {"Authorization": f"Bearer {key}"} if key else {}


CALL_JOURNAL_ENV = "OCELOT_QWEN_CALL_JOURNAL"
TEACHER_CONTRAST_CONTRACT = (
    " Contrast contract (required): for every candidate construction, state "
    "at least one positive contrast and one negative contrast with expected "
    "outcomes, identify the bounded graph consumer and its independent "
    "evaluator/verifier, and keep candidate_constructions empty when the "
    "question is ambiguous, unknown, or lacks a verifiable contrast.")
# Each tool-enabled attempt allows at most three bounded tool-planning rounds,
# one tool-free summary, and one structured evidence completion.
MAX_CALLS_PER_ATTEMPT = 5
# A graph request has two bounded attempts; journals enforce their combined cap.
MAX_CALLS_PER_SLOT = 2 * MAX_CALLS_PER_ATTEMPT


def _code_write_instruction(candidate_interpretation: Mapping[str, Any]) -> str:
    """Bind Qwen's code-writing advice to the request's registered evaluator."""
    evaluator_id = str(candidate_interpretation.get("evaluator_id") or "")
    if evaluator_id == "top_names_ties.v1":
        return (
            "This programming request is bound to evaluator top_names_ties.v1. "
            "First confirm question_content asks for a one-argument list of "
            "(name, score) pairs and return names tied at the maximum. If it does "
            "not, return no construction and identify the evaluator/task mismatch. "
            "If it does, provide exactly one complete runnable function only in "
            "candidate_constructions[0].pattern, preserving the requested names, "
            "using only an optional docstring, empty-input guard, max-score assignment, "
            "and tie-preserving list comprehension. Put reusable argument roles in "
            "evidence. Include boundary cases. Treat it as a proposal only.")
    if evaluator_id == "identity_passthrough.v1":
        return (
            "This programming request is bound to evaluator identity_passthrough.v1. "
            "First confirm question_content asks for a one-argument function that "
            "returns that exact argument unchanged. If so, provide exactly one "
            "complete runnable Python function only in candidate_constructions[0].pattern, "
            "preserving the requested function and parameter names, with a single "
            "return of that parameter. If the request differs, return no construction "
            "and identify the mismatch. The evaluator checks integers, floats, strings, "
            "None, lists, and dictionaries. Treat the function as a proposal only; "
            "Jabberwock runs the independent evaluator and decides whether it can "
            "retain the construction.")
    if evaluator_id == "scalar_multiplication.v1":
        program_task = str(
            candidate_interpretation.get("program_task_content") or "").strip()
        return (
            "This programming request is bound to evaluator "
            "scalar_multiplication.v1, whose independent cases check a "
            "one-argument double_value function returning exactly two times "
            "its input. Use program_task_content as the exact task and confirm "
            "it matches that contract; question_content supplies the original "
            "multi-ask context. The task is: " + program_task + ". If the task "
            "does not match, return no construction. If it matches, put exactly "
            "one complete runnable Python function in "
            "candidate_constructions[0].pattern, with the exact requested "
            "function and parameter names and one return expression multiplying "
            "the parameter by the literal factor 2. Name the candidate exactly "
            "'code-write construction'. Do not return best-effort code for a "
            "different behavior. Include varied boundary examples in evidence; "
            "the registered evaluator cases are hidden from Qwen. This is a "
            "proposal only: Jabberwock's isolated execution, code reader/writer "
            "round-trip, and graph decision determine whether it is retained.")
    return (
        "This programming request has no recognized registered evaluator. Do not "
        "propose executable code or claim it is verifiable. Return no construction; "
        "identify the missing evaluator and the exact behavior that needs one.")


def append_call_event(path, event):
    path = Path(path)
    with path.open("a+", encoding="utf-8") as journal:
        fcntl.flock(journal, fcntl.LOCK_EX)
        if event["status"] == "dispatched":
            journal.seek(0)
            used = sum(json.loads(line)["status"] == "dispatched" for line in journal)
            if used >= MAX_CALLS_PER_SLOT:
                journal.write(json.dumps({
                    "status": "budget_exhausted", "used": used,
                    "limit": MAX_CALLS_PER_SLOT,
                }, separators=(",", ":")) + "\n")
                journal.flush()
                os.fsync(journal.fileno())
                raise TeacherTransportError("Arcangel slot call budget exhausted")
            event["call"] = used + 1
        journal.write(json.dumps(event, separators=(",", ":")) + "\n")
        journal.flush()
        os.fsync(journal.fileno())
        directory = os.open(path.parent, os.O_DIRECTORY)
        try:
            os.fsync(directory)
        finally:
            os.close(directory)
        return event.get("call")


def call_usage(response):
    usage = response.get("usage") if isinstance(response, dict) else None
    return {
        field: usage[field] for field in ("prompt_tokens", "completion_tokens")
        if isinstance(usage, dict) and type(usage.get(field)) is int and usage[field] >= 0
    }


def call_diagnostics(response):
    """Return bounded response-shape metadata without journaling model text."""
    try:
        choice = response["choices"][0]
        message = choice["message"]
        return {
            "finish_reason": str(choice.get("finish_reason") or "")[:32],
            "tool_call_count": min(len(message.get("tool_calls") or []), 16),
            "content_chars": min(len(str(message.get("content") or "")), 20_000),
        }
    except (KeyError, IndexError, TypeError, AttributeError):
        return {"response_shape": "invalid"}


def _bounded_tool_findings(findings, byte_limit):
    """Keep a useful, explicitly compacted tool transcript within a byte budget.

    Tool outputs are individually bounded, but several repository reads can
    still overflow the final structured-evidence request when earlier dialogue
    is also included. Preserve each tool name and a beginning/end excerpt, then
    shrink evenly until the serialized transcript fits exactly.
    """
    rows = []
    for finding in findings:
        if not isinstance(finding, Mapping):
            continue
        rows.append({
            "tool": str(finding.get("tool") or "unknown")[:80],
            "output": str(finding.get("output") or ""),
        })
    if not rows or byte_limit <= 0:
        return []

    def clip(value, limit):
        raw = value.encode("utf-8")
        if len(raw) <= limit:
            return value
        marker = "\n[…tool output compacted…]\n"
        marker_bytes = marker.encode("utf-8")
        available = max(0, limit - len(marker_bytes))
        head_bytes = available * 2 // 3
        tail_bytes = available - head_bytes
        head = raw[:head_bytes].decode("utf-8", errors="ignore")
        tail = raw[-tail_bytes:].decode("utf-8", errors="ignore") if tail_bytes else ""
        return head + marker + tail

    output_limit = max(0, byte_limit // len(rows) - 128)
    for row in rows:
        row["output"] = clip(row["output"], output_limit)
    encoded_size = lambda: len(json.dumps(
        rows, ensure_ascii=False, separators=(",", ":")).encode("utf-8"))
    while encoded_size() > byte_limit and output_limit > 0:
        output_limit = max(0, output_limit - 128)
        for finding in rows:
            finding["output"] = clip(finding["output"], output_limit)
    if encoded_size() > byte_limit:
        # Names and JSON framing alone can exceed a tiny remaining budget.
        return []
    return rows


class QwenTeacher:
    def __init__(self):
        assert_llm_allowed("QwenTeacher construction")
        # Callers serving individual graph requests may pin a dedicated
        # journal path. Environment-wide journals remain available to the
        # bounded pilot runner.
        self.call_journal_path = None
        self.last_tool_receipts = []

    def _request(self, path, payload=None):
        assert_llm_allowed("Arcangel request")
        try:
            read_timeout = min(300.0, max(
                60.0, float(os.environ.get("OCELOT_QWEN_READ_TIMEOUT", "60"))))
        except ValueError:
            read_timeout = 60.0
        try:
            with requests.Session() as session:
                session.trust_env = False
                with session.request(
                    "GET" if payload is None else "POST", BASE_URL + path,
                    json=payload, headers=_auth_headers(), stream=True,
                    allow_redirects=False, timeout=(3, read_timeout),
                ) as response:
                    if response.status_code != 200:
                        raise TeacherTransportError(f"Arcangel HTTP {response.status_code}")
                    body = bytearray()
                    for chunk in response.iter_content(4096):
                        body.extend(chunk)
                        if len(body) > MAX_BYTES:
                            raise TeacherTransportError("Arcangel response exceeded byte limit")
                    return json.loads(body)
        except (requests.RequestException, ValueError) as exc:
            raise TeacherTransportError("Arcangel request failed") from exc

    def verify_model(self):
        inventory = self._request("/models")
        if not any(entry.get("id") == MODEL for entry in inventory["data"]):
            raise TeacherTransportError(f"Arcangel did not advertise {MODEL}")

    def _complete(self, payload):
        assert_llm_allowed("Arcangel completion")
        journal_path = (self.call_journal_path
                        or os.environ.get(CALL_JOURNAL_ENV))
        if not journal_path:
            return self._request("/chat/completions", payload)
        path = Path(journal_path)
        request = json.dumps(payload, sort_keys=True, separators=(",", ":")).encode()
        call = append_call_event(path, {
            "status": "dispatched", "request_sha256": hashlib.sha256(request).hexdigest(),
            "model": MODEL, "completion_token_limit": payload["max_tokens"],
        })
        start = monotonic()
        try:
            response = self._request("/chat/completions", payload)
        except TeacherTransportError:
            append_call_event(path, {"status": "transport_error", "call": call})
            raise
        append_call_event(path, {
            "status": "received", "call": call, "elapsed_seconds": round(monotonic() - start, 4),
            **call_usage(response), **call_diagnostics(response),
        })
        return response

    @staticmethod
    def _bounded_dialogue_history(history):
        if history is None:
            return []
        # A selected multi-turn practice episode may contain up to three
        # user/Jabberwock exchanges. Add up to three graph-linked
        # Jabberwock/Qwen negotiation exchanges without flattening either
        # sequence into one synthetic message.
        if not isinstance(history, (list, tuple)) or len(history) > 12:
            raise TeacherTransportError("Teacher dialogue history exceeded turn limit")
        bounded = []
        expected_role = "user"
        for item in history:
            if (not isinstance(item, Mapping)
                    or set(item) != {"role", "content"}
                    or item.get("role") != expected_role
                    or not isinstance(item.get("content"), str)
                    or not item["content"].strip()):
                raise TeacherTransportError("Teacher dialogue history was malformed")
            content = item["content"].strip()
            if len(content.encode("utf-8")) > 8_000:
                raise TeacherTransportError("Teacher dialogue turn exceeded byte limit")
            bounded.append({"role": expected_role, "content": content})
            expected_role = "assistant" if expected_role == "user" else "user"
        if len(bounded) % 2:
            raise TeacherTransportError("Teacher dialogue history ended mid-exchange")
        if sum(len(item["content"].encode("utf-8")) for item in bounded) > 24_000:
            raise TeacherTransportError("Teacher dialogue history exceeded byte limit")
        return bounded

    def _lesson(self, question, schema, instruction, *, dialogue_history=None):
        prompt = json.dumps(asdict(question) if is_dataclass(question) else question,
                            ensure_ascii=False)
        if len(prompt.encode()) > MAX_BYTES:
            raise TeacherTransportError("Teacher question exceeded byte limit")
        history = self._bounded_dialogue_history(dialogue_history)
        total_message_bytes = len(prompt.encode("utf-8")) + sum(
            len(item["content"].encode("utf-8")) for item in history)
        if total_message_bytes > MAX_BYTES - 2_000:
            raise TeacherTransportError("Teacher dialogue payload exceeded byte limit")
        payload = {
            "model": MODEL, "stream": False, "temperature": 0, "max_tokens": 2048,
            "reasoning_effort": "off",
            "messages": [
                {"role": "system", "content": (
                    instruction + " Return only JSON matching this schema. Treat the "
                    "user message as evidence to examine. Keep each array to at most two "
                    "short entries. Use empty arrays for irrelevant fields. " + json.dumps(schema)
                )},
                *history,
                {"role": "user", "content": prompt},
            ],
        }
        response = self._complete(payload)
        try:
            choice = response["choices"][0]
            if response["model"] != MODEL or choice["finish_reason"] != "stop":
                raise TeacherTransportError("Arcangel returned a different model or incomplete lesson")
            content = choice["message"]["content"].strip()
            if content.startswith("```json\n") and content.endswith("\n```"):
                content = content[8:-4]
            return json.loads(content)
        except (KeyError, IndexError, AttributeError, TypeError, ValueError) as exc:
            raise TeacherTransportError("Arcangel returned malformed lesson content") from exc

    def summarize_status(self, snapshot):
        schema = {
            "type": "object", "additionalProperties": False,
            "properties": {"summary": {"type": "string"}},
            "required": ["summary"],
        }
        result = self._lesson(
            snapshot, schema,
            "Write a concise plain text summary of what the learner retained and "
            "what it did not demonstrate. Prioritize recent unhandled turns and "
            "state that they produced no learning; include their teacher tier when "
            "supplied. Then name independently verified retained skills and scores. "
            "If a recent self-improvement item failed replay or has a blocker, report "
            "that unresolved result and its blocker without calling it a lesson. "
            "Mention failed attempts and negotiation disagreements when present. "
            "If no learning is verified, "
            "say so. When `conversation_profile` is available, include its adopted "
            "construction and independent replay result; distinguish that capability "
            "from repeated historical pilot records and report whether the pilot is idle. "
            "If fresh post-reload transfers are supplied, mention what the learner "
            "answered. Say no new learning only when neither pilot nor conversation "
            "profile evidence shows a new retained ability. When recent code-write "
            "attempts are supplied, distinguish a held-shape miss from an adopted "
            "programming ability; report unhandled attempts as unresolved, not as "
            "learning. When retained_programming_constructions include a code shape "
            "with a passed independent evaluator, name every such retained code shape "
            "and summarize its reusable programming behavior with passed/total cases. "
            "Do not omit a retained shape because another shape performs a similar "
            "operation. Order code-write "
            "attempts by their supplied sequence; when a later request is handled by "
            "the retained construction, describe earlier misses as pre-adoption and "
            "do not call that capability currently unresolved. "
            "Use only supplied facts and avoid headings, bullets and Markdown. "
            "Keep the summary under 700 characters.",
        )
        if (not isinstance(result, dict) or result.keys() != {"summary"}
                or not isinstance(result["summary"], str)
                or not 1 <= len(result["summary"].strip()) <= 8192):
            raise TeacherSchemaError("Invalid Arcangel status summary")
        summary = result["summary"].strip()
        if len(summary) > 700:
            sentence_end = summary.rfind(".", 0, 700)
            if sentence_end > 0:
                summary = summary[:sentence_end + 1]
            else:
                summary = summary[:700].rsplit(" ", 1)[0].rstrip(" ,;:") + "."
        return summary

    def propose_quantity(self, token, exercise):
        schema = {
            "type": "object", "additionalProperties": False,
            "properties": {"value": {"type": "integer", "minimum": 1, "maximum": 100}},
            "required": ["value"],
        }
        lesson = self._lesson(
            {"token": token, "exercise": exercise}, schema,
            "Propose the integer quantity denoted by this unit in the exercise.",
        )
        if (not isinstance(lesson, dict) or lesson.keys() != {"value"}
                or type(lesson["value"]) is not int or not 1 <= lesson["value"] <= 100):
            raise TeacherSchemaError("Arcangel returned an invalid quantity")
        return lesson["value"]

    def choose_exercise(self, summary, exercises):
        """Select one registered exercise from aggregate training outcomes."""
        schema = {
            "type": "object", "additionalProperties": False,
            "properties": {"exercise": {"type": "string", "enum": list(exercises)}},
            "required": ["exercise"],
        }
        lesson = self._lesson(
            {"training": summary, "exercises": exercises}, schema,
            "Choose an exercise to revisit a training weakness or extend practice.",
        )
        if (not isinstance(lesson, dict) or lesson.keys() != {"exercise"}
                or not isinstance(lesson["exercise"], str)
                or lesson["exercise"] not in exercises):
            raise TeacherSchemaError("Arcangel selected an unknown exercise")
        return lesson["exercise"]

    def propose_curriculum(self, learner_offer, *, counteroffer=None):
        """Ask Qwen for a lesson proposal within Ocelot's declared needs."""
        task = learner_offer.get("task", {}) if isinstance(learner_offer, dict) else {}
        input_names = task.get("input_names", [])
        inputs_schema = {
            "type": "object", "additionalProperties": False,
            "properties": {name: {"type": "integer", "minimum": -1000000,
                                  "maximum": 1000000} for name in input_names},
            "required": input_names,
        }
        schema = {
            "type": "object", "additionalProperties": False,
            "properties": {
                "skill": {"type": "string", "minLength": 1, "maxLength": 80},
                "objective": {"type": "string", "minLength": 1, "maxLength": 300},
                "approach": {"type": "string", "minLength": 1, "maxLength": 1200},
                "training_rows": {"type": "array", "minItems": 3, "maxItems": 6,
                                  "items": {"type": "object", "additionalProperties": False,
                                            "properties": {"inputs": inputs_schema,
                                                           "expected": {"type": "boolean"}},
                                            "required": ["inputs", "expected"]}},
                "predicted_misconception": {"type": "string", "maxLength": 300},
                "evaluator": {"type": "string", "minLength": 1, "maxLength": 100},
            },
            "required": ["skill", "objective", "approach", "training_rows",
                         "predicted_misconception", "evaluator"],
        }
        context = {"learner_offer": learner_offer, "counteroffer": counteroffer}
        lesson = self._lesson(
            context, schema,
            "Negotiate a useful lesson with Ocelot. The learner offer states Ocelot's "
            "own needs, constraints, supported skills and independent evaluators. "
            "Propose a concrete objective and teaching approach, ordinary practice "
            "examples with expected answers, "
            "and one likely misconception. You may suggest a different topic only "
            "when it fits an offered need and a supported evaluator. If Ocelot "
            "identifies incorrect rows in a counteroffer, repair those exact labels "
            "instead of repeating them. Examples are training material, "
            "never held-out tests. Do not claim that learning has already occurred.",
        )
        required = {
            "skill", "objective", "approach", "training_rows",
            "predicted_misconception", "evaluator",
        }
        if not isinstance(lesson, dict) or lesson.keys() != required:
            raise TeacherSchemaError("Arcangel returned an invalid curriculum proposal")
        for key in required - {"training_rows"}:
            if not isinstance(lesson[key], str):
                raise TeacherSchemaError(f"Curriculum proposal {key} must be text")
        rows = lesson["training_rows"]
        if (not isinstance(rows, list) or not 3 <= len(rows) <= 6
                or any(not isinstance(row, dict) for row in rows)):
            raise TeacherSchemaError("Curriculum proposal must contain three to six training rows")
        return lesson

    def ask(self, question, *, dialogue_history=None):
        if not isinstance(question, TeacherQuestion):
            question = TeacherQuestion.from_mapping(question)
        kind = str((question.candidate_interpretation or {}).get("question_kind") or "")
        instruction = (
            _code_write_instruction(question.candidate_interpretation or {})
            if kind == "generalize_code_write_capability" else
            "Evaluate the learner's interpretation. Supply provisional evidence, "
            "contrasts and candidate constructions for independent verification. For a "
            "resolve_instruction_gap relation, use the candidate interpretation predicate "
            "as subject and content as object. Use a short lowercase verb for the action's effect on the object. "
            "Use supported if the supplied verb and object form a clear interpretation. "
            "Missing execution details alone do not make that interpretation ambiguous."
            + TEACHER_CONTRAST_CONTRACT
        )
        lesson = self._lesson(
            question, TEACHER_EVIDENCE_SCHEMA,
            instruction,
            dialogue_history=dialogue_history,
        )
        return TeacherEvidence.from_mapping(lesson)

    def ask_with_tools(self, question, execute_tool, *, dialogue_history=None):
        """Use bounded, iterative read-only tools, then return normal evidence."""
        if not isinstance(question, TeacherQuestion):
            question = TeacherQuestion.from_mapping(question)
        self.last_tool_receipts = []
        from domains.qwen_toolkit import (
            TOOL_DEFINITIONS, MAX_TOOL_CALLS_PER_LESSON,
            MAX_TOOL_ROUNDS_PER_LESSON,
        )

        prompt = json.dumps(asdict(question), ensure_ascii=False)
        if len(prompt.encode("utf-8")) > MAX_BYTES:
            raise TeacherTransportError("Teacher question exceeded byte limit")
        history = self._bounded_dialogue_history(dialogue_history)
        if (len(prompt.encode("utf-8")) + sum(
                len(item["content"].encode("utf-8")) for item in history)
                > MAX_BYTES - 2_000):
            raise TeacherTransportError("Teacher dialogue payload exceeded byte limit")
        # Qwen sometimes answered source-grounded clarification questions from
        # search snippets even when the graph explicitly asked for bounded
        # line reads. Search output can locate a consumer, but it cannot show
        # enough surrounding control flow to resolve those assumptions. When
        # the graph names that missing evidence, steer the tool budget toward
        # the registered range reader before Qwen spends calls on more search.
        evidence_context = "\n".join(
            [prompt, *(item["content"] for item in history)]).casefold()
        range_evidence_required = any(
            marker in evidence_context for marker in (
                "line-range read", "line-range reads", "read_repo_file",
                "bounded line range", "bounded line-range",
                "exact matching code path")) or (
                    "record_bulk_conversation_route" in evidence_context
                    and "_release_bulk_compound_response" in evidence_context) or (
                        "current production consumer boundary:" in evidence_context
                        and ".py:" in evidence_context)
        tool_guidance = (
            "You are Qwen, helping Jabberwock with one graph-selected local "
            "learning request. You may inspect the Ocelot project with the "
            "registered read/search tools and run short Python in an isolated "
            "read-only sandbox. Use tools only when they help this request. "
            "Do not claim that Jabberwock has learned or adopted anything. "
            "You may use up to six tool calls across three bounded planning "
            "rounds. After each result, decide whether the key uncertainty is "
            "resolved; if not, make a focused follow-up call, such as reading "
            "the exact consumer after a search locates it. Do not repeat a "
            "search when a bounded symbol or line-range read can establish the "
            "control flow. Stop when evidence is sufficient or the explicit "
            "budget is exhausted, then summarize findings and remaining gaps."
        )
        if range_evidence_required:
            tool_guidance += (
                " The request explicitly identifies bounded source reads as "
                "missing evidence. For each named function/class, use the "
                "registered read_repo_symbol tool with separate required "
                "arguments path and symbol, for example "
                "read_repo_symbol({path: 'substrate/world_adapter.py', "
                "symbol: '_release_bulk_compound_response'}). Do not call "
                "read_repo_file with only a large-file path; that predictably "
                "fails its whole-file size limit. Use search_repo only to find "
                "an exact symbol name if the request does not provide one. "
                "If a symbol read fails, report that result and keep the "
                "corresponding conclusion uncertain."
            )
        messages = [
            {"role": "system", "content": tool_guidance},
            *history,
            {"role": "user", "content": prompt},
        ]
        findings = []
        receipts = []
        analysis = ""
        tool_calls_executed = 0
        tool_rounds = 0
        got_final_analysis = False
        for _round in range(MAX_TOOL_ROUNDS_PER_LESSON):
            response = self._complete({
                "model": MODEL, "stream": False, "temperature": 0,
                # Preserve enough output for Qwen to plan focused tool calls
                # from a full promoted concern and prior dialogue.
                "max_tokens": 1536, "reasoning_effort": "off",
                "messages": messages, "tools": TOOL_DEFINITIONS,
                "tool_choice": "auto",
            })
            try:
                if response.get("model") != MODEL:
                    raise TeacherTransportError("Arcangel returned a different model")
                choice = response["choices"][0]
                assistant = choice["message"]
                if not isinstance(assistant, Mapping):
                    raise TypeError("assistant message must be an object")
                tool_calls = assistant.get("tool_calls") or []
                finish_reason = choice.get("finish_reason")
                if finish_reason not in {"stop", "tool_calls"}:
                    raise TeacherTransportError(
                        "Arcangel returned an incomplete tool-planning response")
                if not isinstance(tool_calls, list) or len(tool_calls) > 16:
                    raise TeacherTransportError(
                        "Arcangel exceeded the tool-call response limit")
            except (KeyError, IndexError, TypeError, AttributeError) as exc:
                raise TeacherTransportError("Arcangel returned an invalid tool response") from exc

            if not tool_calls:
                analysis = str(assistant.get("content") or "")[:2_000]
                got_final_analysis = True
                break

            tool_rounds += 1
            messages.append({
                "role": "assistant", "content": assistant.get("content") or "",
                "tool_calls": tool_calls,
            })
            for index, call in enumerate(tool_calls):
                function = call.get("function") if isinstance(call, dict) else None
                name = function.get("name") if isinstance(function, dict) else ""
                call_id = str(call.get("id") or "")[:120] if isinstance(call, dict) else ""
                if tool_calls_executed >= MAX_TOOL_CALLS_PER_LESSON:
                    bounded_output = "Tool call skipped: per-lesson tool budget exhausted."
                    findings.append({"tool": str(name)[:80], "output": bounded_output})
                    messages.append({
                        "role": "tool", "tool_call_id": call_id,
                        "name": str(name)[:80], "content": bounded_output,
                    })
                    continue
                tool_calls_executed += 1
                raw_args = function.get("arguments", "{}") if isinstance(function, dict) else "{}"
                try:
                    arguments = (json.loads(raw_args) if isinstance(raw_args, str)
                                 else raw_args)
                    if not isinstance(arguments, dict):
                        raise ValueError("arguments must be an object")
                    output, receipt = execute_tool(str(name), arguments)
                except Exception as exc:  # noqa: BLE001 -- tools fail as observations
                    output = f"Tool call rejected: {type(exc).__name__}: {exc}"[:1_000]
                    receipt = None
                if receipt:
                    receipts.append(receipt)
                    if self.call_journal_path:
                        append_call_event(self.call_journal_path, {
                            "status": "tool_receipt", **receipt,
                        })
                bounded_output = str(output)[:6_000]
                findings.append({"tool": str(name)[:80], "output": bounded_output})
                messages.append({
                    "role": "tool", "tool_call_id": call_id,
                    "name": str(name)[:80], "content": bounded_output,
                })

            if (tool_calls_executed >= MAX_TOOL_CALLS_PER_LESSON
                    or tool_rounds >= MAX_TOOL_ROUNDS_PER_LESSON):
                break

        if not got_final_analysis and tool_rounds:
            # A final tool-free pass summarizes the bounded tool transcript,
            # whether Qwen used all calls or reached the round limit.
            follow = self._complete({
                "model": MODEL, "stream": False, "temperature": 0,
                "max_tokens": 1024, "reasoning_effort": "off",
                "messages": messages, "tool_choice": "none",
            })
            try:
                if follow.get("model") != MODEL:
                    raise TeacherTransportError("Arcangel returned a different model")
                analysis = str(follow["choices"][0]["message"].get("content") or "")[:2_000]
            except (KeyError, IndexError, TypeError, AttributeError) as exc:
                raise TeacherTransportError("Arcangel returned an invalid tool summary") from exc

        question_payload = asdict(question)
        base_context = {
            "teacher_question": question_payload,
            "qwen_tool_summary": analysis[:2_000],
        }
        history_bytes = sum(
            len(item["content"].encode("utf-8")) for item in history)
        max_prompt_bytes = MAX_BYTES - 2_000 - history_bytes
        base_bytes = len(json.dumps(
            base_context, ensure_ascii=False, separators=(",", ":")).encode("utf-8"))
        if base_bytes > max_prompt_bytes:
            # The question itself was already checked against this same bound;
            # when wrapping it with the tool summary leaves too little room,
            # shorten the summary first and preserve the graph-selected request.
            question_bytes = len(json.dumps(
                question_payload, ensure_ascii=False,
                separators=(",", ":")).encode("utf-8"))
            summary_budget = max(0, max_prompt_bytes - question_bytes - 128)
            summary_raw = str(analysis or "").encode("utf-8")[:summary_budget]
            base_context["qwen_tool_summary"] = summary_raw.decode(
                "utf-8", errors="ignore")
            base_bytes = len(json.dumps(
                base_context, ensure_ascii=False,
                separators=(",", ":")).encode("utf-8"))
        # Leave room for the JSON field framing and compact the tool transcript
        # against the *remaining* request/history budget. This prevents a
        # valid multi-turn clarification from exhausting its retry allowance
        # after several individually bounded repository reads.
        if base_bytes + 256 > max_prompt_bytes:
            # Near the hard ceiling, the original graph request and dialogue
            # history take priority over a tool transcript wrapper.
            context = question
        else:
            findings_budget = max(0, max_prompt_bytes - base_bytes - 256)
            context = {
                **base_context,
                "tool_findings": _bounded_tool_findings(findings, findings_budget),
            }
        kind = str((question.candidate_interpretation or {}).get("question_kind") or "")
        instruction = (
            _code_write_instruction(question.candidate_interpretation or {})
            if kind == "generalize_code_write_capability" else
            "Evaluate the graph-selected learning request using the supplied question and any "
            "Qwen tool findings. Supply provisional evidence, contrasts and candidate "
            "constructions for independent verification. Do not claim that Jabberwock has "
            "learned or adopted the proposal." + TEACHER_CONTRAST_CONTRACT
        )
        lesson = self._lesson(
            context, TEACHER_EVIDENCE_SCHEMA, instruction,
            dialogue_history=history,
        )
        self.last_tool_receipts = receipts
        return TeacherEvidence.from_mapping(lesson)

    def interpret(self, question):
        if not isinstance(question, ShadowInterpretationQuestion):
            question = ShadowInterpretationQuestion.from_mapping(question)
        lesson = self._lesson(
            question, SHADOW_INTERPRETATION_SCHEMA,
            "Compare your interpretation with the graph interpretation. "
            "Copy short evidence spans from the utterance. Do not answer the utterance.",
        )
        return ShadowInterpretationEvidence.from_mapping(lesson)
