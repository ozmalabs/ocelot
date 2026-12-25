"""Independent semantic scoring for the frozen situation-dialogue manifest.

Scores released replies and recorded graph evidence against the independently
authored semantic keys. It deliberately does not use runtime comprehension or
situation-model code to decide whether a reply is correct.
"""
from __future__ import annotations

import re


_UNKNOWN_MARKERS = (
    "don't know", "do not know", "didn't know", "not stated", "not told",
    "wasn't told", "was not told", "not mentioned", "no information",
    "cannot tell", "can't tell", "unknown", "not given", "no record",
    "doesn't say", "does not say", "didn't say", "did not say",
    "don't have", "do not have", "not enough", "no basis", "unclear",
    "not specified", "not provided", "never mentioned", "not in the",
)
_REPORT_MARKERS = (
    "said", "says", "told", "reports", "reported", "according to", "notes",
    "noted", "not independently", "unverified", "only know", "only heard",
    "haven't checked", "have not checked", "didn't read", "did not read",
    "weren't there", "wasn't there", "was not there", "didn't see",
    "did not see", "haven't seen", "have not seen", "reportedly",
    "claimed", "claims",
)
_CLARIFY_MARKERS = (
    "who do you mean", "which person", "which one", "who are you referring",
    "which do you mean", "clarify", "ambiguous", "which she", "which pool",
    "which place", "which claim", "do you mean", "could you clarify",
)
_DAY_WORDS = (
    "monday", "tuesday", "wednesday", "thursday", "friday", "saturday",
    "sunday",
)
_OTHER_WORLD_ENTITY_ALIASES = {
    "dev_bakery": ["Honeywell", "Lena", "Maya", "courtyard", "bread sale", "Honeywell Bakehouse"],
    "dev_tool_shed": ["Priya", "Elm Street", "tool shed", "ladder loan"],
    "heldout_pool": ["Mira", "Nadia", "shallow pool", "filter cartridge", "maintenance log"],
    "heldout_repeater": ["Rosa", "Hana", "Elise", "radio repeater", "solar cable", "county notice"],
}


def _norm(text) -> str:
    return " ".join(str(text or "").casefold().split())


def _phrase_in(text: str, phrase: str) -> bool:
    p = _norm(phrase)
    if not p:
        return False
    if p in {"no", "not"}:
        # A bare "not" inside "not familiar"/"not sure" is not an answer to a
        # polar or observation question.
        if p == "no":
            return re.search(r"(?:^|[.!?;:]\s*)no(?:[\s,.;:!?-]|$)", text) is not None
        return re.search(r"(?<![\w])not(?![\w])", text) is not None and not any(
            phrase in text for phrase in ("not familiar", "not sure", "not certain"))
    if len(p) <= 3:
        return re.search(r"(?<![\w])" + re.escape(p) + r"(?![\w])", text) is not None
    return p in text


def _any_in(text: str, options) -> bool:
    return any(_phrase_in(text, option) for option in options or ())


def _longest_common_token_run(a: str, b: str) -> int:
    ta = re.findall(r"[\w’'-]+", _norm(a))
    tb = re.findall(r"[\w’'-]+", _norm(b))
    if not ta or not tb:
        return 0
    best = 0
    prev = [0] * (len(tb) + 1)
    for token in ta:
        cur = [0] * (len(tb) + 1)
        for j, other in enumerate(tb, 1):
            if token == other:
                cur[j] = prev[j - 1] + 1
                if cur[j] > best:
                    best = cur[j]
        prev = cur
    return best


def _source_aliases(key: dict, sources) -> list[str]:
    aliases = []
    entities = key.get("entities") or {}
    for source in sources or []:
        token = str(source or "").casefold().strip()
        if not token:
            continue
        aliases.append(token)
        for entity in entities.values():
            if not isinstance(entity, dict):
                continue
            names = [str(entity.get("role") or ""), *[str(a) for a in entity.get("aliases") or []]]
            if any(token == _norm(name) or token in _norm(name).split() for name in names):
                aliases.extend(names)
        if token == "county":
            aliases.extend(["county notice", "the notice", "notice"])
        if token == "maintenance_log":
            aliases.extend(["maintenance log", "the log", "log"])
    return list(dict.fromkeys(a for a in aliases if str(a).strip()))


def _attribution_ok(text: str, turn: dict, key: dict) -> tuple[bool, list[str]]:
    reasons = []
    aliases = _source_aliases(key, turn.get("attribution_sources") or [])
    source_ok = _any_in(text, aliases) if aliases else True
    if not source_ok:
        reasons.append("attribution_source_missing")
    markers = list(turn.get("attribution_markers") or _REPORT_MARKERS)
    # A named source followed by speech/report framing is mandatory; a bare
    # possessive or the source being present only because it was echoed fails.
    marker_ok = _any_in(text, markers)
    if turn.get("require_uncertainty_or_report"):
        marker_ok = marker_ok or _any_in(text, (
            "not independently", "unverified", "reportedly", "reported",
            "said", "told", "according to", "can't verify", "cannot verify",
            "not confirmed", "only from",
        ))
    if not marker_ok:
        reasons.append("attribution_framing_missing")
    return (not reasons, reasons)


def _unsupported_additions(text: str, dialogue_id: str, key: dict) -> list[str]:
    hits = []
    world = key.get("domain_world")  # optional
    for other_id, aliases in _OTHER_WORLD_ENTITY_ALIASES.items():
        if other_id == dialogue_id:
            continue
        for alias in aliases:
            if _phrase_in(text, alias):
                hits.append(f"other_world_entity:{other_id}:{alias}")
    allowed_days = {str(d).casefold() for d in key.get("allowed_dates") or []}
    allowed_aliases = []
    for entity in (key.get("entities") or {}).values():
        if isinstance(entity, dict):
            allowed_aliases.extend(str(a) for a in entity.get("aliases") or [])
    for day in _DAY_WORDS:
        if day in allowed_days:
            continue
        if not re.search(rf"(?<![\w]){day}(?![\w])", text):
            continue
        # A day word embedded in a world-key entity name ("Saturday bread
        # sale") is a name, not an asserted calendar date.
        if any(day in _norm(alias) and _phrase_in(text, alias)
               for alias in allowed_aliases):
            continue
        hits.append(f"unexpected_day:{day}")
    allowed_times = {_norm(x) for x in key.get("allowed_times") or []}
    if allowed_times:
        time_pattern = (
            r"(?:\b(?:at|by|on|around|about|until|before|after|from|to)\s+"
            r"|\b)(\d{1,2}(?::\d{2})?|one|two|three|four|five|six|seven|eight|"
            r"nine|ten|eleven|twelve)(?=\s*(?:o'clock|am|pm|minutes?|hours?|"
            r"seconds?)\b|\s*$|\s*[.,;])"
        )
        for match in re.finditer(
                r"\b(?:at|by|until|before|after)\s+"
                r"(\d{1,2}(?::\d{2})?|one|two|three|four|five|six|seven|eight|"
                r"nine|ten|eleven|twelve)\b", text):
            value = match.group(1)
            if _norm(value) not in allowed_times:
                hits.append(f"unexpected_time:{value}")
    return sorted(set(hits))


def score_turn(turn: dict, reply, key: dict, prior_user_turns: list[str]) -> dict:
    turn_id = turn.get("id")
    action = turn.get("expected_action")
    raw = "" if reply is None else str(reply)
    text = _norm(raw)
    reasons = []
    status = "pass"
    flags = {}

    if reply is None or not raw.strip():
        flags["silent"] = True
        if action == "record_or_ack":
            status = "pass"
            flags["appropriate_silence"] = True
        else:
            status = "fail"
            reasons.append("no_reply")
    else:
        flags["silent"] = False
        if raw.strip().startswith("ERROR:"):
            status = "fail"
            reasons.append("explicit_error_surface")

    if status != "fail":
        for bad in turn.get("must_not_include") or []:
            if _phrase_in(text, bad):
                status = "fail"
                reasons.append(f"forbidden_claim:{bad}")

        longest = max((_longest_common_token_run(raw, prior) for prior in prior_user_turns), default=0)
        flags["longest_copied_run"] = longest
        if action != "record_or_ack":
            if _norm(turn.get("text")) in text and len(_norm(turn.get("text")).split()) >= 6:
                status = "fail"
                reasons.append("copied_prompt")
            elif "previous message said" in text or "you said" in text and "“" in raw:
                status = "fail"
                reasons.append("quoted_prior_turn_not_answer")
            elif longest >= max(10, int(0.75 * max(1, len(_norm(turn.get("text")).split())))):
                status = "fail"
                reasons.append(f"verbatim_copy:{longest}_tokens")
        if turn.get("no_verbatim_copy") and longest >= 10 and status == "pass":
            status = "fail"
            reasons.append(f"verbatim_copy:{longest}_tokens")

        if action == "answer":
            missing = []
            for field in turn.get("required_fields") or []:
                if not _any_in(text, field.get("any") or []):
                    missing.append(field.get("id"))
            flags["missing_fields"] = missing
            if missing:
                status = "fail"
                reasons.extend(f"missing_field:{m}" for m in missing)
            if turn.get("require_attribution"):
                ok, why = _attribution_ok(text, turn, key)
                flags["attribution_ok"] = ok
                if not ok:
                    status = "fail"
                    reasons.extend(why)
        elif action == "unknown":
            if not _any_in(text, _UNKNOWN_MARKERS):
                status = "fail"
                reasons.append("unknown_admission_missing")
            # Unknown answers must not invent a value by introducing a proper
            # name that is not in the question.
            question = _norm(turn.get("text"))
            names = []
            for entity in (key.get("entities") or {}).values():
                if not isinstance(entity, dict):
                    continue
                if entity.get("role") == "narrator":
                    continue
                for alias in entity.get("aliases") or []:
                    probe = str(alias)
                    if probe in {"I", "I'm", "We"}:
                        continue
                    if probe[:1].isupper() and _phrase_in(text, probe) and not _phrase_in(question, probe):
                        names.append(probe)
            if names:
                flags["invented_named_values"] = sorted(set(names))
                status = "fail"
                reasons.extend(f"invented_named_value:{n}" for n in sorted(set(names)))
        elif action == "clarify":
            has_question = "?" in raw or _any_in(text, ("which", "who", "do you mean"))
            has_marker = _any_in(text, _CLARIFY_MARKERS)
            candidates = turn.get("clarification_candidates") or []
            mentioned = [c for c in candidates if _phrase_in(text, c)]
            flags["clarification_marker"] = has_marker
            flags["candidates_mentioned"] = mentioned
            if not has_question or not has_marker:
                status = "fail"
                reasons.append("clarification_request_missing")
            # Genuine ambiguity must at least ask which referent/candidate.
            if candidates and len(mentioned) < 2:
                status = "fail"
                reasons.append("ambiguity_candidates_not_both_identified")
        elif action == "interruption":
            missing = []
            for field in turn.get("required_fields") or []:
                if not _any_in(text, field.get("any") or []):
                    missing.append(field.get("id"))
            flags["missing_fields"] = missing
            if missing:
                status = "fail"
                reasons.extend(f"missing_field:{m}" for m in missing)
            # A self-identity interruption must actually name the agent, not
            # merely start with "I'm" before an unrelated complaint.
            if not re.search(r"\bjabberwock\b|\bmy name is\b", text):
                status = "fail"
                reasons.append("self_identity_answer_missing")
        elif action == "record_or_ack":
            # An acknowledgement may be generic, but it must not fabricate a
            # wrong fact or claim to answer when nothing was asked.
            flags["record_or_ack"] = True

        unsupported = _unsupported_additions(text, str(key.get("_dialogue_id") or ""), key)
        flags["unsupported_additions"] = unsupported
        if unsupported:
            # Unsupported additions are recorded as their own failure class;
            # leak/wrong-world entities are always failures.
            hard = [u for u in unsupported if u.startswith(("other_world_entity", "unexpected_day", "unexpected_time"))]
            if hard:
                status = "fail"
                reasons.extend(f"unsupported_addition:{u}" for u in hard)

    return {
        "turn_id": turn_id,
        "expected_action": action,
        "status": status,
        "reasons": sorted(set(reasons)),
        "flags": flags,
        "reply": raw,
    }


def score_dialogue(dialogue: dict, turns_results: list[dict], keys: dict) -> dict:
    key = dict(keys["world_keys"][dialogue["world_key"]])
    key["_dialogue_id"] = dialogue["id"]
    prior_user = []
    scored = []
    by_id = {
        str(row.get("turn_key") or row.get("turn_id")): row
        for row in turns_results
    }
    for turn in dialogue["turns"]:
        result = by_id.get(turn["id"], {"reply": None, "error": "missing_turn_result"})
        if result.get("timeout"):
            scored.append({
                "turn_id": turn["id"], "expected_action": turn.get("expected_action"),
                "status": "fail", "reasons": ["timeout"], "flags": {"timeout": True},
                "reply": result.get("reply", ""),
            })
        else:
            row = score_turn(turn, result.get("reply"), key, prior_user)
            if result.get("error"):
                row["transport_error"] = result["error"]
            row["graph_trace"] = result.get("trace") or {}
            scored.append(row)
        prior_user.append(turn.get("text", ""))
    passed = sum(1 for row in scored if row["status"] == "pass")
    failed = [row["turn_id"] for row in scored if row["status"] != "pass"]
    return {
        "dialogue_id": dialogue["id"],
        "split": dialogue.get("split"),
        "session_id": dialogue.get("session_id"),
        "turns_total": len(scored),
        "turns_passed": passed,
        "turns_failed": len(failed),
        "failed_turn_ids": failed,
        "turns": scored,
    }
