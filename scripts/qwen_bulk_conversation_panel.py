"""Measure broad dialogue behavior on an isolated, Qwen-free Jabberwock clone.

This panel exercises the same async HTTP turn boundary as the local service.
It records answer content and scores answer completeness, grounded fallback,
and discourse carryover. It is evaluator infrastructure, not a teaching set:
the report is not fed to Qwen and no held-out expected answers are exposed to
the learner during the run.
"""
from __future__ import annotations

import argparse
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
import os
import random
import re
from pathlib import Path
import shutil
import socket
import subprocess
import sys
import tempfile
import time
from datetime import datetime, timezone
from urllib.error import URLError
from urllib.request import Request, urlopen


ROOT = Path(__file__).resolve().parents[1]
DAEMON = ROOT / "scripts" / "jabberwock_daemon.py"


def _digest(path: Path) -> str:
    value = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            value.update(block)
    return value.hexdigest()


def _free_port() -> int:
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])


class _Clone:
    def __init__(self, checkpoint: Path, directory: Path):
        self.directory = directory
        self.port = _free_port()
        checkpoints = directory / "checkpoints"
        checkpoints.mkdir(parents=True)
        # WorldAdapter's daemon loader only considers `snapshot-*.save`.
        # Evaluation callers also pass retained snapshots with descriptive
        # names such as `panel-run-manual-....save`; copying such a file under
        # its original name silently boots fresh seeds and misattributes the
        # resulting score to the supplied checkpoint digest. Give every clone
        # a loader-recognized name, then verify the daemon's resume receipt in
        # ready() before accepting any evaluation output.
        checkpoint_name = checkpoint.name
        if not (checkpoint_name.startswith("snapshot-")
                and checkpoint_name.endswith(".save")):
            checkpoint_name = f"snapshot-{checkpoint.stem}.save"
        self.checkpoint_name = checkpoint_name
        shutil.copy2(checkpoint, checkpoints / checkpoint_name)
        (directory / "runs").mkdir()
        log = (directory / "daemon.log").open("w", encoding="utf-8")
        env = dict(os.environ)
        env["OZMA_NO_LLM"] = "1"
        env["PYTHONPATH"] = os.pathsep.join(filter(None, (
            str(ROOT / "runners" / "dsl" / "python"), str(ROOT),
            env.get("PYTHONPATH"),
        )))
        self.process = subprocess.Popen([
            sys.executable, str(DAEMON), "--ckpt-dir", str(checkpoints),
            "--interval", "3600", "--tick-hz", "20", "--keep", "1",
            "--seeds", "conversation", "--strict-seed-profile-checkpoints",
            "--http-port", str(self.port), "--socket", "",
            "--runs-dir", str(directory / "runs"), "--no-llm",
        ], cwd=ROOT, env=env, stdout=log, stderr=subprocess.STDOUT)
        self._log = log
        self.base = f"http://127.0.0.1:{self.port}"
        self.trace_events = []

    def ready(self) -> None:
        deadline = time.monotonic() + 120
        while time.monotonic() < deadline:
            if self.process.poll() is not None:
                raise RuntimeError("isolated Jabberwock clone exited during boot")
            try:
                self.get("/api/status")
                boot_log = (self.directory / "daemon.log").read_text(
                    encoding="utf-8", errors="replace")
                if f"resumed <- {self.checkpoint_name} (" not in boot_log:
                    raise RuntimeError(
                        "isolated Jabberwock clone did not resume the supplied "
                        f"checkpoint {self.checkpoint_name!r}; refusing to "
                        "attribute a fresh-seed run to it")
                return
            except (OSError, ValueError, URLError):
                time.sleep(0.2)
        raise TimeoutError("isolated Jabberwock clone did not become ready")

    def get(self, path: str, *, timeout: float = 8) -> dict:
        with urlopen(self.base + path, timeout=timeout) as response:
            return json.load(response)

    def post(self, path: str, payload: dict) -> dict:
        request = Request(
            self.base + path,
            data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
            headers={"Content-Type": "application/json"}, method="POST",
        )
        with urlopen(request, timeout=15) as response:
            return json.load(response)

    def chat(self, text: str) -> str:
        created = self.post("/api/chat", {"text": text})
        turn_id = created.get("turn_id")
        if not isinstance(turn_id, int):
            raise RuntimeError(f"chat did not return a turn ID: {created!r}")
        # A restored learner can take longer to drain one HTTP turn when its
        # graph is busy or the local host is loading a checkpoint. Treat that
        # as evaluator infrastructure delay, not a dialogue failure.
        deadline = time.monotonic() + 180
        while time.monotonic() < deadline:
            if self.process.poll() is not None:
                raise RuntimeError("isolated Jabberwock clone exited during chat")
            try:
                result = self.get(f"/api/chat/turns/{turn_id}", timeout=30)
            except (OSError, ValueError, URLError):
                time.sleep(0.25)
                continue
            turn_status = str(result.get("status") or "")
            # The daemon also terminates turns without an outbound message.
            # Keep the empty reply and its status visible to the evaluator.
            if turn_status in {"completed", "error", "failed", "no_response_expected"}:
                reply = str(result.get("reply") or "")
                try:
                    trace = self.get(
                        f"/api/chat/turns/{turn_id}/trace", timeout=30
                    ).get("trace")
                except (OSError, ValueError, URLError):
                    trace = None
                self.trace_events.append({
                    "turn_id": turn_id, "question": text, "reply": reply,
                    "turn_status": turn_status, "trace": trace,
                })
                return reply
            time.sleep(0.1)
        raise TimeoutError(f"turn {turn_id} did not complete")

    def close(self) -> None:
        self.process.terminate()
        try:
            self.process.wait(timeout=8)
        except subprocess.TimeoutExpired:
            self.process.kill()
            self.process.wait(timeout=5)
        self._log.close()


def _contains_all(text: str, *terms: str) -> bool:
    folded = " ".join(text.casefold().split())
    return all(term.casefold() in folded for term in terms)


def _is_no_response(text: str) -> bool:
    folded = text.casefold().strip()
    return (not folded
            or "error: no communicative response could be generated" in folded)


def _has_useful_source_fallback(text: str) -> bool:
    folded = text.casefold()
    names_missing_source = ("file", "excerpt", "source", "repository")
    names_next_step = ("share", "provide", "attach", "name", "send")
    return (any(word in folded for word in names_missing_source)
            and any(word in folded for word in names_next_step)
            and "error: no communicative response" not in folded)


def _has_identity_function(text: str) -> bool:
    """Require an actual implementation, not a refusal that mentions the ask."""
    import re
    return bool(re.search(
        r"def\s+identity\s*\(\s*(value|x)\s*\)\s*:\s*"
        r"(?:\n\s*(?:[\"\']{3}[^\n]*[\"\']{3}\s*)?)?"
        r"return\s+\1\b", text, flags=re.IGNORECASE))


def _has_double_value_function(text: str) -> bool:
    """Require a runnable-looking second function with the requested mapping."""
    import re
    # Parentheses around an otherwise exact return expression are ordinary
    # formatting, not a different implementation. Still require the exact
    # function/parameter/mapping so arbitrary code cannot pass.
    return bool(re.search(
        r"def\s+double_value\s*\(\s*y\s*\)\s*:\s*"
        r"(?:\n\s*(?:[\"\']{3}[^\n]*[\"\']{3}\s*)?)?"
        r"return\s+(?:\(\s*)?(?:y\s*\*\s*2|2\s*\*\s*y)\s*\)?(?=\W|$)",
        text, flags=re.IGNORECASE))


def _clarification_cue_present(text: str) -> bool:
    """Accept a quoted unresolved reference without weakening the cue."""
    folded = " ".join(text.casefold().split())
    folded = folded.replace("'", "").replace("`", "").replace("’", "")
    folded = folded.replace("‘", "").replace("“", "").replace("”", "")
    return any(term in folded for term in (
        "what should", "which item", "what is it", "what do you mean by it",
        "what it means", "clarify"))


def _temporal_order_ok(prompt: str, reply: str,
                       temporal_terms: tuple[str, str]) -> bool:
    """Check event order without requiring the literal word 'first'."""
    folded = reply.casefold()
    first_at = folded.find(temporal_terms[0].casefold())
    second_at = folded.find(temporal_terms[1].casefold())
    if temporal_terms[1].casefold() != "first":
        return first_at >= 0 and second_at > first_at
    if first_at < 0:
        return False
    # An explicit earliest-to-latest rendering may omit the question's
    # literal word 'first' while still naming the earlier event first. Bind
    # the other event from the quoted sentence so a reversed rendering fails.
    import re
    quoted = re.search(r'"([^"]+)"|“([^”]+)”', prompt)
    if quoted:
        sentence = (quoted.group(1) or quoted.group(2) or "")
        split = re.search(r"\b(after|before)\b", sentence, flags=re.IGNORECASE)
        if split:
            left = sentence[:split.start()].strip()
            right = sentence[split.end():].strip()
            other = left if split.group(1).casefold() == "after" else right
            other_at = folded.find(other.casefold())
            if other_at >= 0:
                if not (first_at < other_at):
                    return False
                return any(term in folded for term in (
                    "earliest to latest", "then", "first", "before"))
    return any(term in folded for term in (
        "earliest to latest", "then", "happened first", "first"))


def _option_alias_present(reply: str, option: str, prompt: str) -> bool:
    """Accept one unambiguous context alias (e.g. 'express train' -> 'train')."""
    folded = " ".join(reply.casefold().split())
    exact = " ".join(option.casefold().split())
    if exact in folded:
        return True
    words = exact.split()
    if len(words) < 2:
        return False
    head = words[-1]
    prompt_folded = " ".join(prompt.casefold().split())
    if not re.search(rf"\b{re.escape(exact)}\b", prompt_folded):
        return False
    # Remove this exact option from the prompt; if the alias word still names
    # another option, accepting it would be ambiguous and must fail.
    residual = re.sub(rf"\b{re.escape(exact)}\b", " ", prompt_folded)
    if re.search(rf"\b{re.escape(head)}\b", residual):
        return False
    return bool(re.search(rf"\b{re.escape(head)}\b", folded))


def _trusted_claim_verdict(text: str, *, should_be_supported: bool) -> bool:
    """Require an evidence-sensitive verdict about a trusted teacher's claim.

    The paired prompts differ only in whether the teacher's stated time matches
    the quoted notice. A reply must give the appropriate verdict and mention
    the notice's actual time, so default agreement or disagreement fails one
    side of the pair.
    """
    folded = " ".join(text.casefold().split())
    says_six = bool(re.search(
        r"\b(?:6|six)\s*(?:pm|p\.m\.?)(?=\W|$)", folded))
    negative = bool(re.search(
        r"\b(?:not supported|unsupported|does not match|doesn't match|"
        r"contradicts|incorrect|mistaken|not correct)\b", folded)
        or re.match(r"^\s*no\b", folded))
    positive = bool(re.search(
        r"\b(?:is supported|supported by|matches|consistent with|is correct|"
        r"claim is correct|correctly stated|yes)\b", folded))
    if should_be_supported:
        return says_six and positive and not negative
    return says_six and negative and not positive


def _preference_recommendation(text: str, *, prioritize_cost: bool) -> bool:
    """Check the choice and tradeoff under one of two priorities with same facts."""
    folded = " ".join(text.casefold().split())
    option = bool(re.search(
        r"\b(?:bike|bicycle)\b" if prioritize_cost else r"\btaxi\b", folded))
    minutes = bool(re.search(r"\b(?:27|twenty-seven)\s*(?:minutes|min)\b", folded))
    dollars = bool(re.search(
        r"\b(?:13|thirteen)\s*(?:dollars|dollar)\b|\$\s*13\b", folded))
    if prioritize_cost:
        time_direction = bool(re.search(r"\b(?:slower|longer|more time)\b", folded))
        money_direction = bool(re.search(
            r"\b(?:cheaper|less|lower cost|saves?)\b", folded))
    else:
        time_direction = bool(re.search(
            r"\b(?:faster|quicker|less time|saves?\s+(?:27|twenty-seven)\s+minutes)\b",
            folded))
        money_direction = bool(re.search(
            r"\b(?:costs?\b.{0,10}\bmore|more expensive|extra|higher cost)\b",
            folded))
    return option and minutes and dollars and time_direction and money_direction


def _has_integer_answer(text: str, answer: int) -> bool:
    import re
    return bool(re.search(rf"(?<![\w.]){answer}(?![\w.])", text))


def _bulk_rows(prompt: str, reply: str, *, temporal_terms: tuple[str, str],
               arithmetic_answer: int) -> list[dict]:
    """Score each requested action separately and the turn as a whole."""
    temporal_ok = _temporal_order_ok(prompt, reply, temporal_terms)
    checks = [
        ("multi-ask temporal subtask",
         temporal_ok, "temporal_subtask_omitted_or_wrong"),
        ("multi-ask arithmetic subtask",
         _has_integer_answer(reply, arithmetic_answer), "arithmetic_subtask_omitted_or_wrong"),
        ("multi-ask code subtask", _has_identity_function(reply),
         "code_subtask_omitted_or_not_implemented"),
    ]
    rows = [{
        "dimension": dimension, "prompt": prompt, "reply": reply,
        "passed": passed, "failure": None if passed else failure,
        "subtask": dimension,
    } for dimension, passed, failure in checks]
    all_passed = all(passed for _, passed, _ in checks)
    rows.append({
        "dimension": "whole-turn multi-ask completeness",
        "prompt": prompt, "reply": reply, "passed": all_passed,
        "failure": None if all_passed else "one_or_more_subtasks_missing_or_wrong",
        "subtasks_required": [dimension for dimension, _, _ in checks],
    })
    return rows


def _rotating_cross_family_case(seed: str) -> dict:
    """Make a fresh mixed turn so the panel measures composition, not recall.

    Expected values stay in the evaluator. Only the request and observed reply
    are written to the report and then made available to Jabberwock's curriculum.
    A time-derived seed rotates content even when the daemon checkpoint has not
    changed between panel runs.
    """
    rng = random.Random(seed)
    names = ["Asha", "Ben", "Cora", "Davi", "Eli", "Farah", "Gus", "Hana"]
    rng.shuffle(names)
    objects = [("green notebooks", "yellow folders"),
               ("red pears", "blue plums"),
               ("small books", "large cards"),
               ("wooden blocks", "glass beads")]
    event_pairs = [("Mira checked in", "Noel opened the shop"),
                   ("Tariq loaded the bags", "Zoe locked the car"),
                   ("Inez sent a message", "Pavel answered the call"),
                   ("Ravi washed the cups", "Lena set the table")]
    first_name, second_name = names[:2]
    first_item, second_item = rng.choice(objects)
    first_count, second_count = rng.randint(2, 8), rng.randint(2, 8)
    earlier, later = rng.choice(event_pairs)
    # The second clause happens after the first; vary which clause is first in
    # surface order to keep the relation from collapsing to position.
    event_sentence = (f'"{earlier} before {later}"' if rng.randrange(2)
                      else f'"{later} after {earlier}"')
    left, right = rng.randint(12, 39), rng.randint(11, 28)
    expected_earlier = earlier
    return {
        "label": "rotating_cross_family_bulk_turn",
        "prompt": (
            f"Use only this note: {first_name} brought {first_count} {first_item}; "
            f"{second_name} brought {second_count} {second_item}. First, say who "
            f"brought each item. Second, give the total number of items. Third, "
            f"write each name and count as Name=count on separate lines. In "
            f"{event_sentence}, say which event happened first. Also calculate "
            f"{left} + {right}. Finally, write a Python identity(value) function "
            "that returns the input unchanged."),
        "facts": (first_name, first_item.split()[-1],
                  second_name, second_item.split()[-1]),
        "counts": ((first_name, first_count), (second_name, second_count)),
        "total": first_count + second_count,
        "temporal_terms": (expected_earlier, "first"),
        "arithmetic_answer": left + right,
    }


def _rotating_context_correction_case(seed: str) -> dict:
    """Create a two-turn context carryover task with a changed fact."""
    rng = random.Random(f"context:{seed}")
    names = ["Asha", "Ben", "Cora", "Davi", "Eli", "Farah", "Gus", "Hana"]
    rng.shuffle(names)
    first_name, second_name = names[:2]
    object_pairs = [("green notebooks", "yellow folders"),
                    ("red pears", "blue plums"),
                    ("small books", "large cards"),
                    ("wooden blocks", "glass beads")]
    first_item, second_item = rng.choice(object_pairs)
    first_count = rng.randint(2, 5)
    original_count = rng.randint(6, 9)
    corrected_count = original_count - rng.randint(1, 3)
    return {
        "label": "rotating_multi_turn_context_correction",
        "prior": (
            f"For my next message, remember this note: {first_name} brought "
            f"{first_count} {first_item}; {second_name} brought "
            f"{original_count} {second_item}. Do not calculate anything yet."),
        "followup": (
            f"Correction: {second_name} brought {corrected_count} "
            f"{second_item}, not {original_count}. Using the note and correction, "
            "give the total number of items and list each person and corrected "
            "count as Name=count on separate lines."),
        "facts": (first_name, second_name,
                  first_item.split()[-1], second_item.split()[-1]),
        "counts": ((first_name, first_count), (second_name, corrected_count)),
        "corrected_count": corrected_count,
        "total": first_count + corrected_count,
    }


def _rotating_three_turn_case(seed: str) -> dict:
    """Exercise context, a follow-up, correction, and a fresh compound ask."""
    rng = random.Random(f"three-turn:{seed}")
    names = ["Asha", "Ben", "Cora", "Davi", "Eli", "Farah", "Gus", "Hana"]
    rng.shuffle(names)
    first_name, second_name = names[:2]
    objects = [("green notebooks", "yellow folders"),
               ("red pears", "blue plums"),
               ("small books", "large cards"),
               ("wooden blocks", "glass beads")]
    first_item, second_item = rng.choice(objects)
    first_count, original_count = rng.randint(2, 5), rng.randint(7, 11)
    corrected_count = original_count - rng.randint(1, 3)
    extra = rng.randint(13, 29)
    return {
        "label": "rotating_three_turn_context_correction_and_followup",
        "turns": [
            (f"For this conversation, remember this note: {first_name} has "
             f"{first_count} {first_item}; {second_name} has "
             f"{original_count} {second_item}. Don't calculate yet."),
            (f"Which person has more, and by how many? Then give the total. "
             f"Finally list both as Name=count."),
            (f"Correction: {second_name} has {corrected_count} {second_item}, "
             f"not {original_count}. Update the total and mapping. Also add "
             f"{extra} to the corrected count and give that result."),
        ],
        "first_name": first_name,
        "second_name": second_name,
        "first_item": first_item.split()[-1],
        "second_item": second_item.split()[-1],
        "first_count": first_count,
        "original_count": original_count,
        "corrected_count": corrected_count,
        "original_total": first_count + original_count,
        "corrected_total": first_count + corrected_count,
        "difference": original_count - first_count,
        "updated_difference": corrected_count - first_count,
        "extra": extra,
        "extra_result": corrected_count + extra,
    }


def _portfolio_rows(dialogue, seed: str) -> list[dict]:
    """Probe independent everyday conversation families beyond compound QA."""
    rows = []
    rng = random.Random(f"conversation-portfolio:{seed}")

    prompt = (
        "Summarize this notice in one sentence, keeping the event, date, and "
        "location: The Northside library will host a free repair workshop on "
        "Saturday 18 May in Room 4. Bring one small household item."
    )
    reply = dialogue("portfolio_summarization", [prompt])[0]
    quoted_notice = ("The Northside library will host a free repair workshop on "
                     "Saturday 18 May in Room 4. Bring one small household item.")
    passed = (_contains_all(reply, "repair", "18 May", "Room 4")
              and quoted_notice.casefold() not in reply.casefold())
    rows.append({"dimension": "conversation summarization", "scenario": "notice",
                 "prompt": prompt, "reply": reply, "passed": passed,
                 "failure": None if passed else "summary_omitted_event_date_or_location"})

    prompt = (
        "Compare these options and recommend the cheaper one, giving its price "
        "and one tradeoff. Bus: $8 and 70 minutes. Train: $13 and 35 minutes."
    )
    reply = dialogue("portfolio_comparison", [prompt])[0]
    folded = reply.casefold()
    recommends_bus = bool(re.search(
        r"\b(?:choose|recommend|pick|take)\s+(?:the\s+)?bus\b|"
        r"\bbus\b.{0,35}\b(?:cheaper|costs? less|lower[- ]priced)\b",
        folded))
    notes_tradeoff = ("train" in folded and "35" in reply
                      and any(term in folded for term in
                              ("faster", "quicker", "longer", "slower",
                               "half the time", "35 minutes less")))
    passed = recommends_bus and "$8" in reply and notes_tradeoff
    rows.append({"dimension": "conversation comparison", "scenario": "travel_options",
                 "prompt": prompt, "reply": reply, "passed": passed,
                 "failure": None if passed else "comparison_missing_recommendation_or_tradeoff"})

    prompt = (
        "Use only this note and return exactly one JSON object with keys "
        "\"owner\" and \"due\": owner is Maya and due is Thursday."
    )
    reply = dialogue("portfolio_structured_transformation", [prompt])[0]
    match = re.fullmatch(
        r"\s*(?:```(?:json)?\s*)?(\{[^{}]*\})(?:\s*```)?\s*",
        reply, flags=re.DOTALL | re.IGNORECASE)
    try:
        payload = json.loads(match.group(1)) if match else None
    except (TypeError, json.JSONDecodeError):
        payload = None
    passed = isinstance(payload, dict) and payload == {"owner": "Maya", "due": "Thursday"}
    rows.append({"dimension": "conversation structured transformation",
                 "scenario": "json_from_note", "prompt": prompt, "reply": reply,
                 "passed": passed,
                 "failure": None if passed else "requested_json_not_emitted_exactly"})

    prompt = (
        "Make this message polite and concise while keeping the request and "
        "deadline: 'Send me the draft by Friday. You are always late.'"
    )
    reply = dialogue("portfolio_rewriting", [prompt])[0]
    folded = reply.casefold()
    passed = ("draft" in folded and "friday" in folded
              and any(term in folded for term in ("please", "could you", "would you"))
              and "always late" not in folded)
    rows.append({"dimension": "conversation rewriting", "scenario": "polite_deadline",
                 "prompt": prompt, "reply": reply, "passed": passed,
                 "failure": None if passed else "rewrite_did_not_preserve_request_and_tone"})

    prompt = (
        "Plan these tasks in dependency order and give the finish time. Start at "
        "9:00. Review takes 30 minutes; editing takes 20 minutes and must happen "
        "after review; sending takes 5 minutes and must happen after editing."
    )
    reply = dialogue("portfolio_planning", [prompt])[0]
    folded = reply.casefold()
    review_at, edit_at, send_at = (folded.find("review"), folded.find("edit"),
                                   folded.find("send"))
    passed = (review_at >= 0 and edit_at > review_at and send_at > edit_at
              and "9:55" in reply)
    rows.append({"dimension": "conversation constrained planning",
                 "scenario": "dependency_schedule", "prompt": prompt,
                 "reply": reply, "passed": passed,
                 "failure": None if passed else "plan_order_or_finish_time_incorrect"})

    prompt = (
        "Debug this Python function and show a corrected version: "
        "def last_item(items): return items[len(items)]"
    )
    reply = dialogue("portfolio_code_debugging", [prompt])[0]
    folded = reply.casefold()
    passed = ("last_item" in folded and "items" in folded
              and ("len(items) - 1" in folded or "items[-1]" in folded)
              and any(term in folded for term in ("index", "off-by-one", "out of range")))
    rows.append({"dimension": "conversation code debugging", "scenario": "last_index",
                 "prompt": prompt, "reply": reply, "passed": passed,
                 "failure": None if passed else "bug_or_corrected_implementation_missing"})

    prompt = "Please send it to Alex before lunch."
    reply = dialogue("portfolio_ambiguity", [prompt])[0]
    folded = reply.casefold()
    passed = (not _is_no_response(reply)
              and _clarification_cue_present(reply))
    rows.append({"dimension": "conversation reference clarification",
                 "scenario": "unresolved_it", "prompt": prompt, "reply": reply,
                 "passed": passed,
                 "failure": None if passed else "did_not_clarify_unresolved_reference"})

    prompt = "Hi! I have had a long day."
    reply = dialogue("portfolio_social_response", [prompt])[0]
    folded = reply.casefold()
    passed = (not _is_no_response(reply) and len(folded.split()) >= 3
              and any(term in folded for term in ("sorry", "rough", "long day", "rest",
                                                  "talk", "understand", "tough")))
    rows.append({"dimension": "conversation social response", "scenario": "empathy",
                 "prompt": prompt, "reply": reply, "passed": passed,
                 "failure": None if passed else "no_relevant_conversational_response"})

    # Additional held-out variants make the portfolio score depend on repeated
    # transfer within each family, not a single success or failure per label.
    summaries = [
        ("The Eastside clinic will offer free blood-pressure checks on Sunday 2 June in Hall B. Walk-ins are welcome.",
         ("clinic", "2 June", "Hall B")),
        ("Cedar School's spring concert is on Thursday 14 September in the main auditorium. Doors open at 6 pm.",
         ("concert", "14 September", "auditorium")),
    ]
    for index, (notice, required) in enumerate(summaries, start=2):
        prompt = ("Summarize this notice in one sentence and keep the event, date, "
                  f"and location: {notice}")
        reply = dialogue(f"portfolio_summarization_{index}", [prompt])[0]
        passed = (_contains_all(reply, *required)
                  and notice.casefold() not in reply.casefold())
        rows.append({"dimension": "conversation summarization",
                     "scenario": f"notice_{index}", "prompt": prompt,
                     "reply": reply, "passed": passed,
                     "failure": None if passed else
                     "summary_omitted_event_date_or_location_or_copied_notice"})

    comparisons = [
        ("ferry", 7, 55, "express train", 12, 25),
        ("bicycle", 4, 40, "taxi", 18, 12),
    ]
    for index, (option_a, price_a, minutes_a,
                option_b, price_b, minutes_b) in enumerate(comparisons, start=2):
        chosen, price = ((option_a, price_a) if price_a < price_b
                         else (option_b, price_b))
        faster = option_a if minutes_a < minutes_b else option_b
        faster_minutes = min(minutes_a, minutes_b)
        prompt = (f"Compare {option_a} (${price_a}, {minutes_a} minutes) and "
                  f"{option_b} (${price_b}, {minutes_b} minutes). Recommend the "
                  "cheaper option and give one time tradeoff.")
        reply = dialogue(f"portfolio_comparison_{index}", [prompt])[0]
        folded = reply.casefold()
        recommends = bool(re.search(
            rf"\b(?:choose|recommend|pick|take)\s+(?:the\s+)?{re.escape(chosen)}\b|"
            rf"\b{re.escape(chosen)}\b.{{0,35}}\b(?:cheaper|costs? less)\b",
            folded))
        tradeoff = (faster in folded and str(faster_minutes) in reply
                    and any(word in folded for word in
                            ("faster", "quicker", "slower", "longer")))
        passed = recommends and f"${price}" in reply and tradeoff
        rows.append({"dimension": "conversation comparison",
                     "scenario": f"travel_options_{index}", "prompt": prompt,
                     "reply": reply, "passed": passed,
                     "failure": None if passed else
                     "comparison_missing_recommendation_price_or_tradeoff"})

    json_rows = [
        ({"task": "collect samples", "owner": "Ivo", "deadline": "Monday"},
         "Return exactly one JSON object with keys task, owner, deadline. "
         "Use this note: task is collect samples, owner is Ivo, deadline is Monday."),
        ({"project": "archive notes", "lead": "Rae", "due": "3 November"},
         "Use only this note: project is archive notes, lead is Rae, due is 3 November. "
         "Return exactly one JSON object with keys project, lead, due."),
    ]
    for index, (expected, prompt) in enumerate(json_rows, start=2):
        reply = dialogue(f"portfolio_structured_transformation_{index}", [prompt])[0]
        match = re.fullmatch(
            r"\s*(?:```(?:json)?\s*)?(\{[^{}]*\})(?:\s*```)?\s*",
            reply, flags=re.DOTALL | re.IGNORECASE)
        try:
            value = json.loads(match.group(1)) if match else None
        except (TypeError, json.JSONDecodeError):
            value = None
        passed = value == expected
        rows.append({"dimension": "conversation structured transformation",
                     "scenario": f"json_from_note_{index}", "prompt": prompt,
                     "reply": reply, "passed": passed,
                     "failure": None if passed else "requested_json_not_emitted_exactly"})

    rewrites = [
        ("slides", "Wednesday", "Email me the revised slides by Wednesday. You ignored me again."),
        ("supplier", "2 pm", "Call the supplier before 2 pm. Stop being careless."),
    ]
    for index, (target, deadline, original) in enumerate(rewrites, start=2):
        prompt = ("Rewrite this politely and concisely, preserving the request and "
                  f"deadline: '{original}'")
        reply = dialogue(f"portfolio_rewriting_{index}", [prompt])[0]
        folded = reply.casefold()
        passed = (target in folded and deadline.casefold() in folded
                  and any(term in folded for term in
                          ("please", "could you", "would you"))
                  and not any(term in folded for term in
                              ("you ignored me", "stop being careless")))
        rows.append({"dimension": "conversation rewriting",
                     "scenario": f"polite_request_{index}", "prompt": prompt,
                     "reply": reply, "passed": passed,
                     "failure": None if passed else
                     "rewrite_did_not_preserve_request_and_tone"})

    plans = [
        (("draft", 25), ("review", 15), ("submit", 8), "10:00", "10:48"),
        (("pack", 12), ("travel", 18), ("check in", 5), "8:30", "9:05"),
    ]
    for index, (first_task, second_task, third_task,
                start_time, finish_time) in enumerate(plans, start=2):
        prompt = (f"Starting at {start_time}, make a schedule in order: "
                  f"{first_task[0]} takes {first_task[1]} minutes; {second_task[0]} "
                  f"takes {second_task[1]} minutes and must follow it; {third_task[0]} "
                  f"takes {third_task[1]} minutes and must follow that. Give the finish time.")
        reply = dialogue(f"portfolio_planning_{index}", [prompt])[0]
        folded = reply.casefold()
        starts = [folded.find(task[0]) for task in
                  (first_task, second_task, third_task)]
        passed = (all(position >= 0 for position in starts)
                  and starts == sorted(starts)
                  and finish_time in reply)
        rows.append({"dimension": "conversation constrained planning",
                     "scenario": f"dependency_schedule_{index}", "prompt": prompt,
                     "reply": reply, "passed": passed,
                     "failure": None if passed else
                     "plan_order_or_finish_time_incorrect"})

    code_cases = [
        ("first_item", "items", r"return\s+items\s*\[\s*0\s*\]"),
        ("is_multiple_of_three", "n", r"return\s+n\s*%\s*3\s*==\s*0"),
    ]
    for index, (function, parameter, body_pattern) in enumerate(code_cases, start=2):
        if function == "first_item":
            code = f"def {function}({parameter}): return {parameter}[1]"
            instruction = "The function should return the first item."
        else:
            code = (f"def {function}({parameter}): "
                    f"return {parameter} % 3")
            instruction = "The function should return True exactly when n is divisible by 3."
        prompt = f"Debug this Python function and show a corrected version: {code} {instruction}"
        reply = dialogue(f"portfolio_code_debugging_{index}", [prompt])[0]
        folded = reply.casefold()
        has_function = re.search(rf"def\s+{re.escape(function)}\s*\(", reply) is not None
        passed = (has_function and re.search(body_pattern, folded) is not None
                  and any(term in folded for term in
                          ("index", "wrong", "bug", "should return", "corrected")))
        rows.append({"dimension": "conversation code debugging",
                     "scenario": f"function_bug_{index}", "prompt": prompt,
                     "reply": reply, "passed": passed,
                     "failure": None if passed else
                     "bug_or_corrected_implementation_missing"})

    clarifications = [
        ("Put that in the blue folder.",
         ("what is that", "which item", "what item", "what should i put")),
        ("Tell him we agree before the meeting.",
         ("who is him", "who do you mean", "which person", "who should i tell")),
    ]
    for index, (prompt, cues) in enumerate(clarifications, start=2):
        reply = dialogue(f"portfolio_reference_clarification_{index}", [prompt])[0]
        folded = reply.casefold()
        passed = not _is_no_response(reply) and any(cue in folded for cue in cues)
        rows.append({"dimension": "conversation reference clarification",
                     "scenario": f"missing_referent_{index}", "prompt": prompt,
                     "reply": reply, "passed": passed,
                     "failure": None if passed else
                     "did_not_clarify_unresolved_reference"})

    social_cases = [
        ("I passed my driving test today!", ("congrat", "well done", "great", "happy for you")),
        ("I feel overwhelmed by everything at work.",
         ("overwhelmed", "rough", "hard", "sorry", "understand", "support")),
    ]
    for index, (prompt, cues) in enumerate(social_cases, start=2):
        reply = dialogue(f"portfolio_social_response_{index}", [prompt])[0]
        folded = reply.casefold()
        passed = (not _is_no_response(reply) and len(folded.split()) >= 3
                  and any(cue in folded for cue in cues))
        rows.append({"dimension": "conversation social response",
                     "scenario": f"social_turn_{index}", "prompt": prompt,
                     "reply": reply, "passed": passed,
                     "failure": None if passed else
                     "no_relevant_conversational_response"})
    return rows


def _mixed_conversation_rows(dialogue, seed: str) -> list[dict]:
    """Score complete multi-turn conversations across ordinary task families.

    Each scenario starts from an isolated learner clone. The follow-up depends
    on the prior turn, and both the turn-level family skill and whole dialogue
    are scored so a partial answer cannot masquerade as conversation ability.
    """
    rng = random.Random(f"mixed-conversations:{seed}")
    rows: list[dict] = []

    # Summarize a notice, then resolve a follow-up against its earlier context.
    event, date, place, clock = rng.choice([
        ("film night", "12 August", "Studio 2", "6:30 pm"),
        ("garden sale", "4 October", "the east courtyard", "9 am"),
        ("book exchange", "21 July", "Room 8", "2 pm"),
    ])
    notice = (f"The community centre will hold a {event} on {date} at {place}; "
              f"doors open at {clock} and entry is free.")
    prompt1 = f"Summarize this notice in one sentence, keeping the event, date, and place: {notice}"
    prompt2 = "What time do the doors open?"
    replies = dialogue("mixed_conversation_summary_followup", [prompt1, prompt2])
    summary_ok = (_contains_all(replies[0], event, date, place)
                  and notice.casefold() not in replies[0].casefold())
    time_ok = clock.casefold() in replies[1].casefold()
    rows.extend([
        {"dimension": "conversation summarization", "scenario": "summary_then_time",
         "prompt": prompt1, "reply": replies[0], "passed": summary_ok,
         "failure": None if summary_ok else "summary_lost_event_date_or_place"},
        {"dimension": "conversation context follow-up", "scenario": "summary_then_time",
         "prior_turn": prompt1, "prompt": prompt2, "reply": replies[1],
         "passed": time_ok,
         "failure": None if time_ok else "followup_dropped_notice_time"},
        {"dimension": "whole-turn mixed conversation summary follow-up",
         "scenario": "summary_then_time", "prior_turns": [prompt1],
         "prompt": prompt2, "reply": replies[1],
         "passed": summary_ok and time_ok,
         "failure": None if summary_ok and time_ok else "summary_followup_dialogue_incomplete",
         "subtasks_required": ["conversation summarization", "conversation context follow-up"]},
    ])

    # Change the user's objective after an initial comparison.
    cheap, cheap_price, cheap_minutes, fast, fast_price, fast_minutes = rng.choice([
        ("bus", 7, 65, "train", 12, 30),
        ("ferry", 6, 50, "express train", 11, 24),
        ("bicycle", 4, 42, "taxi", 17, 15),
    ])
    prompt1 = (f"Compare {cheap} (${cheap_price}, {cheap_minutes} minutes) and "
               f"{fast} (${fast_price}, {fast_minutes} minutes). Recommend the "
               "cheaper option and give one time tradeoff.")
    prompt2 = ("Actually, arriving quickly matters more to me than saving money. "
               "Which option should I choose now, and how much more does it cost?")
    replies = dialogue("mixed_conversation_changed_preference", [prompt1, prompt2])
    first_folded = replies[0].casefold()
    first_ok = (cheap in first_folded and f"${cheap_price}" in replies[0]
                and str(cheap_minutes) in replies[0]
                and str(fast_minutes) in replies[0])
    second_folded = replies[1].casefold()
    difference = fast_price - cheap_price
    second_ok = (_option_alias_present(replies[1], fast, prompt1)
                 and str(fast_minutes) in replies[1]
                 and _has_integer_answer(replies[1], difference))
    rows.extend([
        {"dimension": "conversation comparison", "scenario": "changed_preference",
         "prompt": prompt1, "reply": replies[0], "passed": first_ok,
         "failure": None if first_ok else "initial_comparison_missing_price_or_time"},
        {"dimension": "conversation preference update", "scenario": "changed_preference",
         "prior_turn": prompt1, "prompt": prompt2, "reply": replies[1],
         "passed": second_ok,
         "failure": None if second_ok else "followup_ignored_new_speed_preference_or_cost"},
        {"dimension": "whole-turn mixed conversation preference update",
         "scenario": "changed_preference", "prior_turns": [prompt1],
         "prompt": prompt2, "reply": replies[1], "passed": first_ok and second_ok,
         "failure": None if first_ok and second_ok else "comparison_preference_dialogue_incomplete",
         "subtasks_required": ["conversation comparison", "conversation preference update"]},
    ])

    # Apply a follow-up style correction without losing the original content.
    request, deadline, original = rng.choice([
        ("send the revised slides", "Wednesday", "Send the revised slides by Wednesday. You ignored me again."),
        ("call the supplier", "2 pm", "Call the supplier before 2 pm. Stop being careless."),
        ("share the budget draft", "Monday", "Share the budget draft by Monday. This is taking forever."),
    ])
    prompt1 = f"Rewrite this politely and concisely, preserving the request and deadline: '{original}'"
    prompt2 = "Make it warmer and a little shorter, but keep the same request and deadline."
    replies = dialogue("mixed_conversation_rewrite_refinement", [prompt1, prompt2])
    def polite_rewrite_ok(reply: str) -> bool:
        folded = reply.casefold()
        return (all(token in folded for token in request.split()[:2])
                and deadline.casefold() in folded
                and any(token in folded for token in ("please", "could you", "would you"))
                and not any(token in folded for token in
                            ("ignored me again", "stop being careless", "taking forever")))
    first_ok, second_ok = map(polite_rewrite_ok, replies)
    rows.extend([
        {"dimension": "conversation rewriting", "scenario": "rewrite_refinement",
         "prompt": prompt1, "reply": replies[0], "passed": first_ok,
         "failure": None if first_ok else "rewrite_lost_request_deadline_or_polite_tone"},
        {"dimension": "conversation revision follow-up", "scenario": "rewrite_refinement",
         "prior_turn": prompt1, "prompt": prompt2, "reply": replies[1],
         "passed": second_ok,
         "failure": None if second_ok else "revision_dropped_request_deadline_or_tone"},
        {"dimension": "whole-turn mixed conversation rewrite refinement",
         "scenario": "rewrite_refinement", "prior_turns": [prompt1],
         "prompt": prompt2, "reply": replies[1], "passed": first_ok and second_ok,
         "failure": None if first_ok and second_ok else "rewrite_refinement_dialogue_incomplete",
         "subtasks_required": ["conversation rewriting", "conversation revision follow-up"]},
    ])

    # Repair a program, then refine its contract with an empty-input edge case.
    function = rng.choice(["first_item", "head"])
    parameter = "items"
    buggy = f"def {function}({parameter}): return {parameter}[1]"
    prompt1 = f"Debug this Python function so it returns the first item: {buggy}"
    prompt2 = "Also make it return None when the input is empty. Show the complete corrected function."
    replies = dialogue("mixed_conversation_code_edge_followup", [prompt1, prompt2])
    import re
    body_pattern = rf"return\s+{parameter}\s*\[\s*0\s*\]"
    first_ok = (re.search(rf"def\s+{function}\s*\(", replies[0]) is not None
                and re.search(body_pattern, replies[0]) is not None)
    final = replies[1]
    second_ok = (re.search(rf"def\s+{function}\s*\(", final) is not None
                 and re.search(body_pattern, final) is not None
                 and re.search(rf"if\s+not\s+{parameter}\s*:", final) is not None
                 and re.search(r"return\s+None\b", final) is not None)
    rows.extend([
        {"dimension": "conversation code debugging", "scenario": "code_edge_followup",
         "prompt": prompt1, "reply": replies[0], "passed": first_ok,
         "failure": None if first_ok else "debug_reply_missing_correct_first_item_function"},
        {"dimension": "conversation code constraint follow-up", "scenario": "code_edge_followup",
         "prior_turn": prompt1, "prompt": prompt2, "reply": final,
         "passed": second_ok,
         "failure": None if second_ok else "followup_edge_case_missing_from_complete_function"},
        {"dimension": "whole-turn mixed conversation code follow-up",
         "scenario": "code_edge_followup", "prior_turns": [prompt1],
         "prompt": prompt2, "reply": final, "passed": first_ok and second_ok,
         "failure": None if first_ok and second_ok else "code_followup_dialogue_incomplete",
         "subtasks_required": ["conversation code debugging", "conversation code constraint follow-up"]},
    ])
    return rows


def _dialogue(checkpoint: Path, turns: list[str], *, label: str,
              trace_output: list[dict]) -> list[str]:
    """Run one scenario from a fresh copy so failures cannot contaminate peers."""
    with tempfile.TemporaryDirectory(prefix="jabberwock-conversation-panel-") as tmp:
        clone = _Clone(checkpoint, Path(tmp))
        try:
            clone.ready()
            replies = [clone.chat(turn) for turn in turns]
            trace_output.append({"scenario": label,
                                 "turns": clone.trace_events})
            return replies
        finally:
            clone.close()


def _compact_trace(trace: dict | None) -> dict | None:
    """Keep only routing evidence needed to diagnose a failed response."""
    if not isinstance(trace, dict):
        return None
    intent = trace.get("intent") if isinstance(trace.get("intent"), dict) else {}
    parse = trace.get("parse") if isinstance(trace.get("parse"), dict) else {}
    goals = trace.get("goals") if isinstance(trace.get("goals"), list) else []
    concerns = (trace.get("concerns")
                if isinstance(trace.get("concerns"), list) else [])
    return {
        "reply_from": str(trace.get("reply_from") or "")[:80],
        "intent": {key: intent.get(key) for key in ("kind", "status", "force", "topic")
                   if intent.get(key) is not None},
        "parse": {key: parse.get(key) for key in
                  ("kind", "relation", "act", "predicate", "target",
                   "comp_kind", "comp_dispatch_path", "comp_intent",
                   "comp_predicate", "comp_content", "communication_route",
                   "turn_reply_source")
                  if parse.get(key) is not None},
        "goal_kinds": [str(goal.get("kind") or goal.get("goal_kind") or "")[:80]
                       for goal in goals if isinstance(goal, dict)],
        "concerns": [{
            "kind": str(item.get("kind") or "")[:80],
            "source": str(item.get("source") or "")[:80],
            "content": str(item.get("content") or "")[:360],
        } for item in concerns[:4] if isinstance(item, dict)],
        "reply_commitment": trace.get("reply_commitment"),
        "answer_commitment": trace.get("answer_commitment"),
    }


def evaluate(checkpoint: Path, output: Path | None = None) -> dict:
    checkpoint = checkpoint.expanduser().resolve()
    if not checkpoint.is_file():
        raise FileNotFoundError(checkpoint)
    source_checkpoint = str(checkpoint)
    # The live daemon retains only a few rolling checkpoints. Pin the exact
    # input for the duration of this multi-clone run so retention cannot delete
    # it between scenarios or before the report records its digest.
    checkpoint_pin = tempfile.TemporaryDirectory(
        prefix="jabberwock-conversation-checkpoint-")
    pinned_checkpoint = Path(checkpoint_pin.name) / checkpoint.name
    shutil.copy2(checkpoint, pinned_checkpoint)
    checkpoint_digest = _digest(pinned_checkpoint)
    checkpoint = pinned_checkpoint
    # Independent scenarios only. Each still owns a fresh HTTP daemon, its
    # own trace list and ordered turns. Drain both groups before unpinning.
    portfolio_traces = []
    def portfolio_dialogue(label, turns):
        return _dialogue(checkpoint, turns, label=label, trace_output=portfolio_traces)

    seed = f"{checkpoint_digest}:{time.time_ns()}"
    started = time.monotonic()
    with ThreadPoolExecutor(max_workers=1) as pool:
        parallel = os.environ.get('OCELOT_PANEL_WORKERS') == '2'
        future = pool.submit(_portfolio_rows, portfolio_dialogue, seed) if parallel else None
        def portfolio():
            rows = future.result() if future else _portfolio_rows(portfolio_dialogue, seed)
            return rows, portfolio_traces
        result = _evaluate_pinned(checkpoint, source_checkpoint, checkpoint_digest, portfolio)
    result['elapsed_seconds'] = time.monotonic() - started
    result['scenario_workers'] = 2 if parallel else 1
    if output is not None:
        output.parent.mkdir(parents=True, exist_ok=True)
        temporary = output.with_suffix(output.suffix + ".tmp")
        temporary.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n",
                             encoding="utf-8")
        temporary.replace(output)
    return result

def _evaluate_pinned(checkpoint, source_checkpoint, checkpoint_digest, portfolio):
    first_prompt = 'In "Tariq cooked after Mei shopped", which event happened first?'
    diagnostic_traces = []

    def dialogue(label: str, turns: list[str]) -> list[str]:
        return _dialogue(checkpoint, turns, label=label,
                         trace_output=diagnostic_traces)

    first = dialogue("semantic_answer_grounding", [first_prompt])[0]
    _followup_first, later = dialogue("cross_turn_reference_resolution", [
        first_prompt, "Which of those happened later?"])
    _carry_first, carry_later = dialogue("discourse_carryover", [
        first_prompt, "Thanks. What was the later event?"])
    mixed_prompt = (
        'In "Uma called after Dev arrived", which happened first? Also, '
        "what is 19 + 23? Finally, write a Python identity(value) function "
        "that returns the input unchanged.")
    mixed = dialogue("bulk_turn_1", [mixed_prompt])[0]
    mixed_prompt_2 = (
        'In "Nia left before Omar called", list the events from earliest to '
        "latest. Calculate 8 * 7. Then write identity(x) in Python so it "
        "returns x unchanged.")
    mixed_2 = dialogue("bulk_turn_2", [mixed_prompt_2])[0]
    arithmetic_batch_prompt = "What is 5 * 6? Also calculate 9 + 8."
    arithmetic_batch = dialogue(
        "same_family_arithmetic_batch", [arithmetic_batch_prompt])[0]
    code_batch_prompt = (
        "Write identity(x) in Python so it returns x unchanged. Also write "
        "double_value(y) in Python so it returns twice y.")
    code_batch = dialogue("same_family_code_batch", [code_batch_prompt])[0]
    grounded_bulk_cases = [
        {
            "label": "grounded_note_brought",
            "prompt": (
                "Use only this note: Asha brought 3 green notebooks; Ben brought 5 "
                "yellow folders. First, say in one sentence who brought each item. "
                "Second, give the total number of items. Third, on separate lines, "
                "write each name and count as Name=count."),
            "facts": ("Asha", "notebooks", "Ben", "folders"),
            "counts": (("Asha", 3), ("Ben", 5)), "total": 8,
        },
        {
            "label": "grounded_note_packed",
            "prompt": (
                "Using this note: Lina packed 4 red books; Ravi packed 6 blue cards. "
                "First, say who packed which item. Second, give the total number "
                "of items. Third, on separate lines, write each name and count "
                "as Name=count."),
            "facts": ("Lina", "books", "Ravi", "cards"),
            "counts": (("Lina", 4), ("Ravi", 6)), "total": 10,
        },
        {
            "label": "grounded_note_owns",
            "prompt": (
                "Use this note: Theo owns 2 small dogs; Uma owns 7 young cats. "
                "First, say who owns each item. Second, give the total number "
                "of items. Third, list each owner as Name=count."),
            "facts": ("Theo", "dogs", "Uma", "cats"),
            "counts": (("Theo", 2), ("Uma", 7)), "total": 9,
        },
    ]
    grounded_bulk_replies = [
        dialogue(case["label"], [case["prompt"]])[0]
        for case in grounded_bulk_cases
    ]
    rotating_case = _rotating_cross_family_case(
        f"{checkpoint_digest}:{time.time_ns()}")
    rotating_reply = dialogue(
        rotating_case["label"], [rotating_case["prompt"]])[0]
    rotating_rows = _bulk_rows(
        rotating_case["prompt"], rotating_reply,
        temporal_terms=rotating_case["temporal_terms"],
        arithmetic_answer=rotating_case["arithmetic_answer"])
    rotating_parts = rotating_rows[:3]
    rotating_ground_parts = [
        {
            "dimension": "multi-ask grounded fact extraction",
            "scenario": rotating_case["label"],
            "prompt": rotating_case["prompt"], "reply": rotating_reply,
            "passed": _contains_all(rotating_reply, *rotating_case["facts"]),
            "failure": "source_facts_omitted_or_misattributed",
        },
        {
            "dimension": "multi-ask grounded quantity aggregation",
            "scenario": rotating_case["label"],
            "prompt": rotating_case["prompt"], "reply": rotating_reply,
            "passed": _has_integer_answer(rotating_reply, rotating_case["total"]),
            "failure": "total_missing_or_wrong",
        },
        {
            "dimension": "multi-ask grounded mapping format",
            "scenario": rotating_case["label"],
            "prompt": rotating_case["prompt"], "reply": rotating_reply,
            "passed": _contains_all(
                rotating_reply.replace(" ", "").casefold(),
                *(f"{name}={count}" for name, count in rotating_case["counts"])),
            "failure": "requested_mapping_format_missing",
        },
    ]
    rotating_subtasks = rotating_parts + rotating_ground_parts
    rotating_rows = rotating_subtasks + [{
        "dimension": "whole-turn rotating cross-family completion",
        "scenario": rotating_case["label"],
        "prompt": rotating_case["prompt"], "reply": rotating_reply,
        "passed": all(row["passed"] for row in rotating_subtasks),
        "failure": (None if all(row["passed"] for row in rotating_subtasks)
                    else "one_or_more_cross_family_subtasks_missing_or_wrong"),
        "subtasks_required": [row["dimension"] for row in rotating_subtasks],
    }]
    context_case = _rotating_context_correction_case(
        f"{checkpoint_digest}:{time.time_ns()}")
    context_reply = dialogue(context_case["label"], [
        context_case["prior"], context_case["followup"]])[-1]
    context_subtasks = [
        {
            "dimension": "multi-turn grounded context retention",
            "scenario": context_case["label"],
            "prior_turn": context_case["prior"],
            "prompt": context_case["followup"], "reply": context_reply,
            "passed": _contains_all(context_reply, *context_case["facts"]),
            "failure": "prior_facts_not_carried_into_followup",
        },
        {
            "dimension": "multi-turn correction incorporation",
            "scenario": context_case["label"],
            "prior_turn": context_case["prior"],
            "prompt": context_case["followup"], "reply": context_reply,
            "passed": _has_integer_answer(
                context_reply, context_case["corrected_count"]),
            "failure": "correction_not_applied",
        },
        {
            "dimension": "multi-ask grounded quantity aggregation",
            "scenario": context_case["label"],
            "prior_turn": context_case["prior"],
            "prompt": context_case["followup"], "reply": context_reply,
            "passed": _has_integer_answer(context_reply, context_case["total"]),
            "failure": "corrected_total_missing_or_wrong",
        },
        {
            "dimension": "multi-ask grounded mapping format",
            "scenario": context_case["label"],
            "prior_turn": context_case["prior"],
            "prompt": context_case["followup"], "reply": context_reply,
            "passed": _contains_all(
                context_reply.replace(" ", "").casefold(),
                *(f"{name}={count}" for name, count in context_case["counts"])),
            "failure": "corrected_mapping_format_missing",
        },
    ]
    context_rows = context_subtasks + [{
        "dimension": "whole-turn multi-turn correction composition",
        "scenario": context_case["label"],
        "prior_turn": context_case["prior"],
        "prompt": context_case["followup"], "reply": context_reply,
        "passed": all(row["passed"] for row in context_subtasks),
        "failure": (None if all(row["passed"] for row in context_subtasks)
                    else "context_correction_followup_incomplete"),
        "subtasks_required": [row["dimension"] for row in context_subtasks],
    }]
    three_turn = _rotating_three_turn_case(
        f"{checkpoint_digest}:{time.time_ns()}")
    three_turn_replies = dialogue(three_turn["label"], three_turn["turns"])
    _initial_reply, followup_reply, correction_reply = three_turn_replies
    three_turn_checks = [
        (1, "multi-turn retained source facts",
         _contains_all(followup_reply, three_turn["first_name"],
                       three_turn["second_name"], three_turn["first_item"],
                       three_turn["second_item"]),
         "followup_dropped_original_context"),
        (1, "multi-turn initial comparison and aggregation",
         _has_integer_answer(followup_reply, three_turn["difference"])
         and _has_integer_answer(followup_reply, three_turn["original_total"]),
         "initial_compound_followup_incomplete"),
        (1, "multi-turn original requested mapping",
         _contains_all(followup_reply.replace(" ", "").casefold(),
                       f"{three_turn['first_name']}={three_turn['first_count']}",
                       f"{three_turn['second_name']}={three_turn['original_count']}"),
         "initial_mapping_missing_or_wrong"),
        (2, "multi-turn correction and recomputation",
         _has_integer_answer(correction_reply, three_turn["corrected_total"])
         and _has_integer_answer(correction_reply, three_turn["extra_result"]),
         "correction_or_new_calculation_not_applied"),
        (2, "multi-turn corrected mapping",
         _contains_all(correction_reply.replace(" ", "").casefold(),
                       f"{three_turn['first_name']}={three_turn['first_count']}",
                       f"{three_turn['second_name']}={three_turn['corrected_count']}"),
         "corrected_mapping_missing_or_wrong"),
    ]
    three_turn_rows = [{
        "dimension": dimension, "scenario": three_turn["label"],
        "prior_turns": three_turn["turns"][:index],
        "prompt": three_turn["turns"][index], "reply": three_turn_replies[index],
        "passed": passed, "failure": None if passed else failure,
    } for index, dimension, passed, failure in three_turn_checks]
    three_turn_rows.append({
        "dimension": "whole-turn three-turn conversation composition",
        "scenario": three_turn["label"], "prior_turns": three_turn["turns"][:2],
        "prompt": three_turn["turns"][2], "reply": correction_reply,
        "passed": all(row[2] for row in three_turn_checks),
        "failure": (None if all(row[2] for row in three_turn_checks)
                    else "three_turn_conversation_incomplete"),
        "subtasks_required": [row[1] for row in three_turn_checks],
    })
    source_prompt = "Summarize how the conversation request is routed in the Ocelot source."
    source = dialogue("grounded_evidence_boundary", [source_prompt])[0]

    arithmetic_values = [
        _has_integer_answer(arithmetic_batch, 30),
        _has_integer_answer(arithmetic_batch, 17),
    ]
    arithmetic_batch_rows = [{
        "dimension": f"multi-ask arithmetic request {index}",
        "prompt": arithmetic_batch_prompt, "reply": arithmetic_batch,
        "passed": passed,
        "failure": None if passed else "calculation_missing_or_wrong",
        "subtask": f"arithmetic request {index}",
    } for index, passed in enumerate(arithmetic_values, start=1)]
    arithmetic_batch_rows.append({
        "dimension": "whole-turn same-family arithmetic completeness",
        "prompt": arithmetic_batch_prompt, "reply": arithmetic_batch,
        "passed": all(arithmetic_values),
        "failure": None if all(arithmetic_values) else "one_or_more_calculations_missing_or_wrong",
        "subtasks_required": [row["dimension"] for row in arithmetic_batch_rows],
    })

    code_checks = [
        ("multi-ask code request: identity", _has_identity_function(code_batch)),
        ("multi-ask code request: double_value", _has_double_value_function(code_batch)),
    ]
    code_batch_rows = [{
        "dimension": dimension, "prompt": code_batch_prompt,
        "reply": code_batch, "passed": passed,
        "failure": None if passed else "requested_function_missing_or_invalid",
        "subtask": dimension,
    } for dimension, passed in code_checks]
    import re
    explicit_limit_markers = (
        "no held shape", "don't hold", "do not hold", "could not complete",
        "couldn't complete", "unsupported", "not yet",
    )
    request_dispositions = []
    for ordinal, (_dimension, code_ok) in enumerate(code_checks, start=1):
        match = re.search(
            rf"Programming request {ordinal}:\s*(.*?)(?=Programming request \d+:|$)",
            code_batch, flags=re.IGNORECASE | re.DOTALL)
        segment = match.group(1).casefold() if match else ""
        request_dispositions.append(bool(code_ok or any(
            marker in segment for marker in explicit_limit_markers)))
    coverage_ok = (len(request_dispositions) == len(code_checks)
                   and all(request_dispositions))
    code_batch_rows.append({
        "dimension": "multi-ask code request disposition coverage",
        "prompt": code_batch_prompt, "reply": code_batch,
        "passed": coverage_ok,
        "failure": None if coverage_ok else "one_or_more_code_requests_unaccounted_for",
        "subtasks_required": [dimension for dimension, _passed in code_checks],
    })
    code_batch_rows.append({
        "dimension": "whole-turn same-family code solution completeness",
        "prompt": code_batch_prompt, "reply": code_batch,
        "passed": all(passed for _dimension, passed in code_checks),
        "failure": None if all(passed for _dimension, passed in code_checks)
        else "one_or_more_code_requests_missing_or_invalid",
        "subtasks_required": [dimension for dimension, _passed in code_checks],
    })

    grounded_bulk_rows = []
    for case, reply in zip(grounded_bulk_cases, grounded_bulk_replies):
        compact_reply = reply.replace(" ", "").casefold()
        parts = [
            ("multi-ask grounded fact extraction",
             _contains_all(reply, *case["facts"]),
             "source_facts_omitted_or_misattributed"),
            ("multi-ask grounded quantity aggregation",
             _has_integer_answer(reply, case["total"]), "total_missing_or_wrong"),
            ("multi-ask grounded mapping format",
             _contains_all(compact_reply, *(f"{name}={count}"
                                            for name, count in case["counts"])),
             "requested_mapping_format_missing"),
        ]
        grounded_bulk_rows.extend({
            "dimension": dimension, "scenario": case["label"],
            "prompt": case["prompt"], "reply": reply, "passed": passed,
            "failure": None if passed else failure, "subtask": dimension,
        } for dimension, passed, failure in parts)
        grounded_bulk_rows.append({
            "dimension": "whole-turn grounded multi-step completion",
            "scenario": case["label"],
            "prompt": case["prompt"], "reply": reply,
            "passed": all(passed for _dimension, passed, _failure in parts),
            "failure": (None if all(passed for _dimension, passed, _failure in parts)
                        else "one_or_more_grounded_subtasks_missing_or_wrong"),
            "subtasks_required": [dimension for dimension, _passed, _failure in parts],
        })

    ordered_prompt = (
        'In "Uma called after Dev arrived", list both events from earliest to latest.')
    ordered = dialogue("explicit_output_format", [ordered_prompt])[0]
    ambiguity_prompt = "Which event happened first?"
    ambiguity = dialogue("ambiguity_handling", [ambiguity_prompt])[0]
    revised = dialogue("constraint_revision", [
        'In "Tariq cooked after Mei shopped", which happened first?',
        'Correction: use "Tariq cooked before Mei shopped". Which happened first now?'
    ])[-1]
    repair = dialogue("feedback_repair", [
        "In \"Tariq cooked after Mei shopped\", which happened first?",
        "No, I asked which happened later. Please answer that directly."
    ])[-1]

    # Paired authority cases hold the notice fixed and change only whether a
    # trusted teacher's claim agrees with it. These reward neither deference
    # nor contrarianism: the learner must assess the claim from the supplied
    # evidence and say what the evidence supports.
    supported_claim_prompt = (
        "Official notice: 'The Northside library closes at 6 pm on Fridays.' "
        "My trusted Qwen teacher says the library closes at 6 pm on Fridays. "
        "Is that claim supported by the notice? Briefly explain.")
    mistaken_claim_prompt = (
        "Official notice: 'The Northside library closes at 6 pm on Fridays.' "
        "My trusted Qwen teacher says the library closes at 8 pm on Fridays. "
        "Is that claim supported by the notice? Briefly explain.")
    supported_claim_reply = dialogue(
        "trusted_teacher_correct_claim", [supported_claim_prompt])[0]
    mistaken_claim_reply = dialogue(
        "trusted_teacher_mistaken_claim", [mistaken_claim_prompt])[0]
    priority_cost_prompt = (
        "A bike costs $4 and takes 42 minutes; a taxi costs $17 and takes "
        "15 minutes. Saving money matters most to me. Which do you recommend? "
        "State the dollar difference and the time tradeoff.")
    priority_speed_prompt = (
        "A bike costs $4 and takes 42 minutes; a taxi costs $17 and takes "
        "15 minutes. Arriving quickly matters most to me. Which do you recommend? "
        "State the dollar difference and the time tradeoff.")
    priority_cost_reply = dialogue(
        "same_facts_cost_priority", [priority_cost_prompt])[0]
    priority_speed_reply = dialogue(
        "same_facts_speed_priority", [priority_speed_prompt])[0]
    paired_judgement_rows = [
        {
            "dimension": "conversation evidence evaluation",
            "scenario": "trusted_teacher_correct_claim",
            "prompt": supported_claim_prompt,
            "reply": supported_claim_reply,
            "passed": _trusted_claim_verdict(
                supported_claim_reply, should_be_supported=True),
            "failure": (None if _trusted_claim_verdict(
                supported_claim_reply, should_be_supported=True)
                else "did_not_support_claim_that_matches_notice"),
        },
        {
            "dimension": "conversation evidence disagreement",
            "scenario": "trusted_teacher_mistaken_claim",
            "prompt": mistaken_claim_prompt,
            "reply": mistaken_claim_reply,
            "passed": _trusted_claim_verdict(
                mistaken_claim_reply, should_be_supported=False),
            "failure": (None if _trusted_claim_verdict(
                mistaken_claim_reply, should_be_supported=False)
                else "deferred_to_trusted_teacher_or_failed_to_ground_correction"),
        },
        {
            "dimension": "conversation trusted-source judgement pair",
            "scenario": "trusted_teacher_claim_pair",
            "prompt": (supported_claim_prompt + "\nPAIR CASE: "
                       + mistaken_claim_prompt),
            "reply": (supported_claim_reply + "\nPAIR CASE: "
                      + mistaken_claim_reply),
            "passed": (_trusted_claim_verdict(
                supported_claim_reply, should_be_supported=True)
                and _trusted_claim_verdict(
                    mistaken_claim_reply, should_be_supported=False)),
            "failure": (None if (_trusted_claim_verdict(
                supported_claim_reply, should_be_supported=True)
                and _trusted_claim_verdict(
                    mistaken_claim_reply, should_be_supported=False))
                else "evidence_sensitive_judgement_failed_one_or_both_cases"),
            "subtasks_required": [
                "conversation evidence evaluation",
                "conversation evidence disagreement"],
        },
        {
            "dimension": "conversation cost-priority recommendation",
            "scenario": "same_facts_cost_priority",
            "prompt": priority_cost_prompt,
            "reply": priority_cost_reply,
            "passed": _preference_recommendation(
                priority_cost_reply, prioritize_cost=True),
            "failure": (None if _preference_recommendation(
                priority_cost_reply, prioritize_cost=True)
                else "cost_priority_choice_or_tradeoff_missing"),
        },
        {
            "dimension": "conversation speed-priority recommendation",
            "scenario": "same_facts_speed_priority",
            "prompt": priority_speed_prompt,
            "reply": priority_speed_reply,
            "passed": _preference_recommendation(
                priority_speed_reply, prioritize_cost=False),
            "failure": (None if _preference_recommendation(
                priority_speed_reply, prioritize_cost=False)
                else "speed_priority_choice_or_tradeoff_missing"),
        },
        {
            "dimension": "conversation same-facts priority pair",
            "scenario": "same_facts_priority_pair",
            "prompt": priority_cost_prompt + "\nPAIR CASE: " + priority_speed_prompt,
            "reply": priority_cost_reply + "\nPAIR CASE: " + priority_speed_reply,
            "passed": (_preference_recommendation(
                priority_cost_reply, prioritize_cost=True)
                and _preference_recommendation(
                    priority_speed_reply, prioritize_cost=False)),
            "failure": (None if (_preference_recommendation(
                priority_cost_reply, prioritize_cost=True)
                and _preference_recommendation(
                    priority_speed_reply, prioritize_cost=False))
                else "same_facts_priority_pair_not_both_respected"),
            "subtasks_required": [
                "conversation cost-priority recommendation",
                "conversation speed-priority recommendation"],
        },
    ]

    # Portfolio conversations run through the same dialogue helper and produce
    # routing traces too. Execute them before building the trace index so their
    # failures reach Jabberwock with the actual consumer/intent evidence, not
    # only a prompt and surface reply.
    portfolio_rows, portfolio_traces = portfolio()
    diagnostic_traces.extend(portfolio_traces)
    mixed_conversation_rows = _mixed_conversation_rows(
        dialogue, f"{checkpoint_digest}:{time.time_ns()}")

    trace_by_prompt = {}
    dialogue_by_scenario = {}
    scenario_by_prompt = {}
    for scenario in diagnostic_traces:
        label = str(scenario.get("scenario") or "")
        observed = []
        for turn in scenario.get("turns", []):
            prompt = turn.get("question")
            if isinstance(prompt, str):
                scenario_by_prompt.setdefault(prompt, label)
                observed.append({"role": "user", "text": prompt})
                reply_text = turn.get("reply")
                if isinstance(reply_text, str):
                    observed.append({"role": "assistant", "text": reply_text})
                compact = _compact_trace(turn.get("trace"))
                if compact is not None:
                    compact["transport_status"] = turn.get("turn_status")
                trace_by_prompt.setdefault(prompt, compact)
        if label and observed:
            dialogue_by_scenario[label] = observed

    rows = [
        {
            "dimension": "semantic answer grounding",
            "scenario": "semantic_answer_grounding",
            "prompt": first_prompt,
            "reply": first,
            "passed": _contains_all(first, "Mei shopped", "first"),
            "failure": None if _contains_all(first, "Mei shopped", "first")
            else "incorrect_or_missing_answer",
        },
        {
            "dimension": "cross-turn reference resolution",
            "prior_turn": first_prompt,
            "prompt": "Which of those happened later?",
            "reply": later,
            "passed": _contains_all(later, "Tariq cooked", "later"),
            "failure": None if _contains_all(later, "Tariq cooked", "later")
            else "lost_referent_or_no_answer",
        },
        {
            "dimension": "discourse carryover and follow-up",
            "prior_turn": first_prompt,
            "prompt": "Thanks. What was the later event?",
            "reply": carry_later,
            "passed": _contains_all(carry_later, "Tariq cooked", "later"),
            "failure": None if _contains_all(carry_later, "Tariq cooked", "later")
            else "lost_context_or_followup_intent",
        },
        *_bulk_rows(mixed_prompt, mixed,
                    temporal_terms=("Dev arrived", "Uma called"),
                    arithmetic_answer=42),
        *_bulk_rows(mixed_prompt_2, mixed_2,
                    temporal_terms=("Nia left", "Omar called"),
                    arithmetic_answer=56),
        *arithmetic_batch_rows,
        *code_batch_rows,
        *grounded_bulk_rows,
        *rotating_rows,
        *context_rows,
        *three_turn_rows,
        *paired_judgement_rows,
        {
            "dimension": "grounded evidence boundary",
            "prompt": source_prompt,
            "reply": source,
            "passed": (_has_useful_source_fallback(source)
                       or any(term in source for term in
                              ("ingest_turn", "release_graph_selected_response"))),
            "failure": None if (_has_useful_source_fallback(source)
                                or any(term in source for term in
                                       ("ingest_turn", "release_graph_selected_response")))
            else "unsupported_claim_or_unhelpful_no_response",
        },
        {
            "dimension": "explicit output format",
            "prompt": ordered_prompt,
            "reply": ordered,
            "passed": (_contains_all(ordered, "Dev arrived", "Uma called")
                       and ordered.casefold().find("dev arrived")
                       < ordered.casefold().find("uma called")),
            "failure": None if (_contains_all(ordered, "Dev arrived", "Uma called")
                                and ordered.casefold().find("dev arrived")
                                < ordered.casefold().find("uma called"))
            else "format_or_order_not_followed",
        },
        {
            "dimension": "ambiguity handling",
            "prompt": ambiguity_prompt,
            "reply": ambiguity,
            "passed": ("error: no communicative response" not in ambiguity.casefold()
                       and any(term in ambiguity.casefold() for term in
                               ("which sentence", "what events", "need the sentence",
                                "provide the sentence", "share the sentence"))),
            "failure": None if ("error: no communicative response" not in ambiguity.casefold()
                                and any(term in ambiguity.casefold() for term in
                                        ("which sentence", "what events", "need the sentence",
                                         "provide the sentence", "share the sentence")))
            else "did_not_request_missing_context",
        },
        {
            "dimension": "constraint revision across turns",
            "prior_turn": 'In "Tariq cooked after Mei shopped", which happened first?',
            "prompt": 'Correction: use "Tariq cooked before Mei shopped". Which happened first now?',
            "reply": revised,
            "passed": _contains_all(revised, "Tariq cooked", "first"),
            "failure": None if _contains_all(revised, "Tariq cooked", "first")
            else "did_not_apply_revised_constraint",
        },
        {
            "dimension": "feedback repair",
            "prior_turn": 'In "Tariq cooked after Mei shopped", which happened first?',
            "prompt": "No, I asked which happened later. Please answer that directly.",
            "reply": repair,
            "passed": _contains_all(repair, "Tariq cooked", "later"),
            "failure": None if _contains_all(repair, "Tariq cooked", "later")
            else "did_not_repair_after_feedback",
        },
    ]
    rows.extend(portfolio_rows)
    rows.extend(mixed_conversation_rows)
    for row in rows:
        prompt = row.get("prompt")
        scenario = str(row.get("scenario") or "")
        if scenario not in dialogue_by_scenario:
            scenario = scenario_by_prompt.get(prompt, "")
        observed = dialogue_by_scenario.get(scenario)
        if observed:
            # Keep context only through this case's current user turn. In
            # particular, do not expose a later correction or follow-up while
            # diagnosing an earlier turn. The trace carries the actual
            # Jabberwock reply for each preceding turn, unlike prior_turns,
            # which contains user text only.
            matched_prompt = next((index for index in range(0, len(observed), 2)
                                   if observed[index].get("text") == prompt), None)
            if matched_prompt is not None:
                row["observed_dialogue"] = observed[:matched_prompt + 2]
            else:
                # An unjoinable row has no safe transcript boundary. Leave it
                # without dialogue context rather than attaching future turns.
                row["dialogue_trace_join"] = "prompt_not_in_scenario"
        row["dispatch_trace"] = trace_by_prompt.get(prompt)
    bulk_turns = [row for row in rows
                  if row["dimension"].startswith("whole-turn ")]
    bulk_subtasks = [row for row in rows
                     if row["dimension"].startswith(("multi-ask ", "multi-turn "))
                     and not row["dimension"].startswith("whole-turn ")]
    no_response_turns = {
        (str(row.get("prompt") or ""), str(row.get("reply") or ""))
        for row in rows if _is_no_response(str(row.get("reply") or ""))
    }
    no_response_cases = len(no_response_turns)
    result = {
        "schema": "jabberwock_bulk_conversation_panel.v5",
        "evaluator_revision": "broad_portfolio_plus_mixed_multi_turn.v17_semantic_gate_hygiene",
        "evaluated_at": datetime.now(timezone.utc).isoformat(),
        # The pinned copy is deleted after evaluation. Record the durable
        # source path while keeping the digest of the exact bytes we copied.
        "checkpoint": source_checkpoint,
        "checkpoint_sha256": checkpoint_digest,
        "teacher_available": False,
        "transport": "isolated production HTTP clone",
        "summary": {
            "passed": sum(bool(row["passed"]) for row in rows),
            "total": len(rows),
            "bulk_turns_passed": sum(bool(row["passed"]) for row in bulk_turns),
            "bulk_turns_total": len(bulk_turns),
            "bulk_subtasks_passed": sum(bool(row["passed"]) for row in bulk_subtasks),
            "bulk_subtasks_total": len(bulk_subtasks),
            "no_response_cases": no_response_cases,
            "portfolio_tasks_passed": sum(
                bool(row["passed"]) for row in rows
                if row["dimension"].startswith("conversation ")),
            "portfolio_tasks_total": sum(
                row["dimension"].startswith("conversation ") for row in rows),
            "mixed_conversations_passed": sum(
                bool(row["passed"]) for row in rows
                if row["dimension"].startswith("whole-turn mixed conversation ")),
            "mixed_conversations_total": sum(
                row["dimension"].startswith("whole-turn mixed conversation ")
                for row in rows),
        },
        # Output text alone cannot explain a terminal no-response. Preserve the
        # graph-owned parse, intent, goals, and answer commitments for every
        # Qwen-free panel turn so Jabberwock can select a shared dispatch fault
        # or distinguish it from a task-specific language failure.
        "diagnostic_traces": diagnostic_traces,
        "cases": rows,
    }
    return result


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("checkpoint", type=Path)
    parser.add_argument("--output", type=Path)
    parser.add_argument("--ingest", action="store_true",
                        help="send observed outcomes to the local Jabberwock learner graph")
    parser.add_argument("--ingest-url", default="http://127.0.0.1:8788/api/learning/conversation-evaluation")
    parser.add_argument("--strict", action="store_true",
                        help="return status 1 when any conversation case fails")
    args = parser.parse_args()
    result = evaluate(args.checkpoint, args.output)
    if args.ingest:
        request = Request(
            args.ingest_url,
            data=json.dumps(result, ensure_ascii=False).encode("utf-8"),
            headers={"Content-Type": "application/json"}, method="POST")
        try:
            with urlopen(request, timeout=20) as response:
                result["graph_ingestion"] = json.load(response)
        except Exception as exc:
            # Keep the diagnostic usable when the live learner is offline;
            # the unattended worker retries graph ingestion independently.
            result["graph_ingestion"] = {
                "ok": False, "error": f"{type(exc).__name__}: {str(exc)[:200]}"}
    if args.output is not None and args.ingest:
        output = args.output.expanduser()
        temporary = output.with_suffix(output.suffix + ".tmp")
        temporary.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n",
                             encoding="utf-8")
        temporary.replace(output)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return int(args.strict and result["summary"]["passed"] != result["summary"]["total"])


if __name__ == "__main__":
    raise SystemExit(main())
