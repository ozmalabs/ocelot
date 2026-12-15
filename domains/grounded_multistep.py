"""Execute a bounded, source-grounded multi-step request from one turn.

This consumer handles a small compositional contract: a note gives named
entities and quantities; an ordered instruction asks for the facts, their
total, and a name=count rendering. It returns one outcome per clause so a
partial run cannot be mistaken for a complete answer. Unsupported note shapes
or instructions abstain for another faculty or an honest clarification.
"""
from __future__ import annotations

import re
from typing import Any


_FACT_RE = re.compile(
    r"^\s*(?P<name>[A-Z][A-Za-z'-]*)\s+"
    r"(?P<relation>has|owns|brought|packed|carried|collected)\s+"
    r"(?P<count>\d+)\s+(?P<item>[^.;]+?)\s*$", re.IGNORECASE)
_STEP_RE = re.compile(r"\b(first|second|third|fourth|finally)\b\s*[, :]?", re.I)
_STRUCTURAL = {"first": 1, "second": 2, "third": 3, "fourth": 4,
               "finally": 5}
_FACT_CAPTURE_RE = re.compile(
    r"\b(?P<name>[A-Z][A-Za-z'-]*)\s+"
    r"(?P<relation>has|owns|brought|packed|carried|collected)\s+"
    r"(?P<count>\d+)\s+(?P<item>[^;,.!?]+)", re.IGNORECASE)
_PRIOR_OPTION_RE = re.compile(
    r"\b(?P<name>[A-Za-z][A-Za-z0-9'-]*)\s*\(\s*\$\s*"
    r"(?P<cost>\d+(?:\.\d{1,2})?)\s*,\s*"
    r"(?P<minutes>\d+(?:\.\d+)?)\s*(?:minutes?|mins?)\s*\)",
    re.IGNORECASE)


def _parse_note(text: str) -> tuple[str, list[dict[str, Any]]] | None:
    match = re.search(
        r"\b(?:use|using)\s+(?:only\s+)?(?:this\s+)?note\s*:\s*",
        text, flags=re.IGNORECASE)
    if not match:
        return None
    tail = text[match.end():]
    step = _STEP_RE.search(tail)
    if step is None:
        return None
    source = tail[:step.start()].strip().strip("\"'“”").rstrip(" .!?\t\r\n")
    if not source:
        return None
    facts = []
    for clause in re.split(r"\s*(?:;|\band\b)\s*", source, flags=re.I):
        found = _FACT_RE.fullmatch(clause.strip().strip("\"'“”"))
        if not found:
            return None
        facts.append({
            "name": found.group("name"),
            "relation": found.group("relation").lower(),
            "count": int(found.group("count")),
            "item": found.group("item").strip(),
            "source_clause": clause.strip(),
        })
    if len(facts) < 2 or len({fact["name"].casefold() for fact in facts}) != len(facts):
        return None
    return source, facts


def _instruction_steps(text: str, source: str) -> list[tuple[str, str]] | None:
    # Only clauses after the source note are task instructions. This avoids
    # interpreting digits or connective words inside the evidence as requests.
    marker = re.search(
        r"\b(?:use|using)\s+(?:only\s+)?(?:this\s+)?note\s*:\s*",
        text, flags=re.IGNORECASE)
    if not marker:
        return None
    tail = text[marker.end():]
    first = _STEP_RE.search(tail)
    if first is None:
        return None
    task_text = tail[first.start():]
    matches = list(_STEP_RE.finditer(task_text))
    steps = []
    for index, item in enumerate(matches):
        end = matches[index + 1].start() if index + 1 < len(matches) else len(task_text)
        label = item.group(1).casefold()
        clause = task_text[item.end():end].strip(" \t\r\n,;:.!?\"'“”")
        if not clause:
            return None
        steps.append((label, clause))
    return steps if len(steps) >= 2 else None


def _conversation_facts(text: str, prior_turns: list[str]) -> list[dict[str, Any]]:
    """Read the latest explicit person/count facts from a bounded dialogue."""
    facts: dict[str, dict[str, Any]] = {}
    for turn in [*prior_turns, text]:
        for match in _FACT_CAPTURE_RE.finditer(str(turn or "")):
            name = match.group("name").strip()
            fact = {
                "name": name,
                "relation": match.group("relation").casefold(),
                "count": int(match.group("count")),
                "item": match.group("item").strip(),
            }
            facts[name.casefold()] = fact
    return list(facts.values())


def _compose_context_followup(text: str,
                             facts: list[dict[str, Any]]) -> dict[str, Any]:
    """Answer supported follow-ups from explicit facts in the dialogue."""
    folded = text.casefold()
    outcomes = []
    if ("more" in folded and any(word in folded for word in
                                  ("which person", "who has", "who brought"))):
        if len(facts) < 2:
            return {"ok": False, "reason": "comparison needs two retained facts"}
        ordered = sorted(facts, key=lambda fact: int(fact["count"]), reverse=True)
        difference = int(ordered[0]["count"]) - int(ordered[1]["count"])
        outcomes.append({
            "ordinal": len(outcomes) + 1,
            "family": "grounded_comparison",
            "instruction": "which person has more",
            "position": max(0, folded.find("which person")),
            "status": "completed",
            "reply": (f"{ordered[0]['name']} has more, by {difference} "
                      f"{ordered[0]['item']}.")})
    if "total" in folded or "sum" in folded:
        total_position = folded.find("total")
        if total_position < 0:
            total_position = folded.find("sum")
        outcomes.append({
            "ordinal": len(outcomes) + 1,
            "family": "grounded_quantity_aggregation",
            "instruction": "give the total",
            "position": max(0, total_position),
            "status": "completed",
            "reply": f"Total: {sum(int(fact['count']) for fact in facts)} items."})
    if ("name=count" in folded or "mapping" in folded
            or ("list" in folded and "count" in folded)):
        mapping_position = folded.find("name=count")
        if mapping_position < 0:
            mapping_position = folded.find("mapping")
        if mapping_position < 0:
            mapping_position = folded.find("list")
        outcomes.append({
            "ordinal": len(outcomes) + 1,
            "family": "requested_mapping_format",
            "instruction": "list the requested name=count mapping",
            "position": max(0, mapping_position),
            "status": "completed",
            "reply": "\n".join(
                f"{fact['name']}={fact['count']} ({fact['item']})"
                for fact in facts)})
    addition = re.search(
        r"\badd\s+(\d+)\s+to\s+(?:the\s+)?(?:corrected\s+)?count\b",
        folded)
    if addition:
        corrected = [fact for fact in facts
                     if re.search(r"\b(?:correction|instead|not)\b", folded)
                     and re.search(rf"\b{re.escape(fact['name'].casefold())}\b", folded)]
        target = corrected[-1] if corrected else facts[-1] if facts else None
        if target is not None:
            addition_position = folded.find("add")
            outcomes.append({
                "ordinal": len(outcomes) + 1,
                "family": "grounded_quantity_transformation",
                "instruction": f"add {addition.group(1)} to the corrected count",
                "position": max(0, addition_position),
                "status": "completed",
                "reply": (f"{target['name']} after adding {addition.group(1)}: "
                          f"{int(target['count']) + int(addition.group(1))}")})
    if not outcomes:
        return {"ok": False, "reason": "no supported follow-up operation was found"}
    for ordinal, outcome in enumerate(outcomes, start=1):
        outcome["ordinal"] = ordinal
    return {"ok": True, "source": "explicit prior conversation facts",
            "facts": facts, "subtasks": outcomes,
            "rendered": "\n".join(item["reply"] for item in outcomes)}


def _context_notice_fact_lookup(text: str,
                                prior_turns: list[str]) -> dict[str, Any] | None:
    """Resolve a simple fact question against explicit prior-turn notice text.

    This deliberately returns only a source span that matches the requested
    slot. If a slot is absent or has conflicting values, it records an explicit
    unresolved outcome rather than guessing or dropping that part. It composes
    with the existing adopted dialogue-context construction and does not
    summarize or infer new facts from the notice.
    """
    folded = text.casefold()
    source = "\n".join(str(turn) for turn in prior_turns if str(turn).strip())
    if not source:
        return None

    def unique(values):
        normalized = []
        for value in values:
            value = re.sub(r"\s+", " ", value.strip(" ,.;:!?\t\r\n"))
            if value and value.casefold() not in {item.casefold() for item in normalized}:
                normalized.append(value)
        return normalized[0] if len(normalized) == 1 else None

    time_requested = (bool(re.search(r"\btime\b", folded)) or
                      ("when" in folded and any(word in folded for word in
                                                ("door", "open"))))
    date_requested = (any(word in folded for word in ("date", "day"))
                      or ("when" in folded and not time_requested))
    place_requested = any(word in folded for word in
                          ("where", "place", "location"))
    requested = []
    for slot, cue in (("time", r"\btime\b|\bwhen\b"),
                      ("date", r"\bdate\b|\bday\b|\bwhen\b"),
                      ("place", r"\bwhere\b|\bplace\b|\blocation\b")):
        enabled = {"time": time_requested, "date": date_requested,
                   "place": place_requested}[slot]
        match = re.search(cue, folded)
        if enabled and match:
            requested.append((match.start(), slot))
    if not requested:
        return None

    date_pattern = re.compile(
        r"\b(?:(?:Monday|Tuesday|Wednesday|Thursday|Friday|Saturday|Sunday)"
        r"s?\s+)?(?:\d{1,2}\s+(?:January|February|March|April|May|June|July|"
        r"August|September|October|November|December)|(?:January|February|"
        r"March|April|May|June|July|August|September|October|November|"
        r"December)\s+\d{1,2})(?:\s+\d{4})?\b|"
        r"\b(?:Monday|Tuesday|Wednesday|Thursday|Friday|Saturday|Sunday)s?\b",
        flags=re.IGNORECASE)
    outcomes = []
    facts = []
    for ordinal, (_position, slot) in enumerate(sorted(requested), start=1):
        value = None
        if slot == "time":
            if "door" in folded:
                matches = re.findall(
                    r"\bdoors?\s+(?:will\s+)?open(?:s)?\s+(?:at\s+)?"
                    r"(\d{1,2}(?::\d{2})?\s*(?:a\.?m\.?|p\.?m\.?))\b",
                    source, flags=re.IGNORECASE)
                value = unique(matches)
            if value is None:
                matches = re.findall(
                    r"\b(?:at|by|from)\s+(\d{1,2}(?::\d{2})?\s*"
                    r"(?:a\.?m\.?|p\.?m\.?))\b",
                    source, flags=re.IGNORECASE)
                value = unique(matches)
            label = "The doors open" if "door" in folded else "The time is"
        elif slot == "date":
            dates = [match.group(0) for match in date_pattern.finditer(source)]
            if "start" in folded and "starting" in source.casefold():
                starting = re.search(r"\bstarting\s+([^.;,]+)", source,
                                     flags=re.IGNORECASE)
                if starting:
                    date_value = starting.group(1).strip()
                    weekday = re.search(
                        r"\bon\s+(Monday|Tuesday|Wednesday|Thursday|Friday|"
                        r"Saturday|Sunday)s?\b", source, flags=re.IGNORECASE)
                    dates = ([f"{weekday.group(1)}s, starting {date_value}"]
                             if weekday else [date_value])
            value = unique(dates)
            label = "The date is"
        else:
            locations = re.findall(
                r"\b(?:in|at)\s+((?:the\s+)?(?:[A-Z][A-Za-z'-]*\s+){0,3}"
                r"(?:Room|Hall)\s+[A-Z0-9]+|(?:the\s+)?(?:main\s+)?"
                r"(?:auditorium|library|community centre|community center))\b",
                source, flags=re.IGNORECASE)
            value = unique(locations)
            label = "The location is"
        status = "completed" if value else "explicitly_unresolved"
        reply = (f"{label} {value}." if value else
                 f"I could not find an unambiguous {slot} in the earlier messages.")
        facts.append({"slot": slot, "value": value})
        outcomes.append({
            "ordinal": ordinal, "family": "grounded_context_fact_lookup",
            "instruction": text.strip(), "position": _position,
            "status": status, "reply": reply,
        })
    rendered = "\n".join(item["reply"] for item in outcomes)
    return {
        "ok": all(item["status"] == "completed" for item in outcomes),
        "source": "explicit prior-turn notice text",
        "facts": facts, "subtasks": outcomes, "rendered": rendered,
    }


def _preference_update(text: str,
                       prior_turns: list[str]) -> dict[str, Any] | None:
    """Re-rank explicit options when a later turn changes priority.

    This bounded operation requires at least two earlier options with both a
    dollar cost and travel duration, plus an explicit current-turn comparison
    of which attribute matters more. It never fills missing values or guesses
    an axis from a vague request.
    """
    folded = text.casefold()
    if not re.search(
            r"\b(?:actually|instead|on second thought|change my priority|"
            r"change my criteria|prioriti[sz]e|matters? more|more important)\b",
            folded):
        return None
    options_by_name: dict[str, dict[str, Any]] = {}
    for source in prior_turns:
        for match in _PRIOR_OPTION_RE.finditer(str(source or "")):
            name = match.group("name").strip()
            options_by_name[name.casefold()] = {
                "name": name,
                "cost": float(match.group("cost")),
                "minutes": float(match.group("minutes")),
            }
    options = list(options_by_name.values())
    if len(options) < 2:
        return None

    change = re.search(
        r"(?P<left>[^.!?]{0,100}?)\b(?:matters? more|is more important)"
        r"[^.!?]{0,40}\bthan\s+(?P<right>[^.!?]{1,80})", folded)
    if change:
        left, right = change.group("left"), change.group("right")
    else:
        change = re.search(
            r"\bprioriti[sz]e\s+(?P<left>[^.!?]{1,60}?)\s+over\s+"
            r"(?P<right>[^.!?]{1,60})", folded)
        if not change:
            return None
        left, right = change.group("left"), change.group("right")

    def axis(segment: str) -> str | None:
        time_axis = bool(re.search(
            r"\b(?:quick(?:ly)?|fast(?:er)?|speed|time|duration|arriv\w*)\b",
            segment))
        cost_axis = bool(re.search(
            r"\b(?:cost|price|money|cheap\w*|saving|save|dollar\w*)\b",
            segment))
        if time_axis == cost_axis:
            return None
        return "time" if time_axis else "cost"

    preferred, deprioritized = axis(left), axis(right)
    if preferred is None or deprioritized is None or preferred == deprioritized:
        return None
    key = "minutes" if preferred == "time" else "cost"
    ranked = sorted(options, key=lambda item: (item[key], item["name"].casefold()))
    chosen, alternative = ranked[0], ranked[1]
    difference = abs(chosen[key] - alternative[key])

    def number(value: float) -> str:
        return str(int(value)) if value.is_integer() else f"{value:g}"

    if preferred == "time":
        cost_difference = chosen["cost"] - alternative["cost"]
        if cost_difference > 0:
            tradeoff = f" It costs ${number(cost_difference)} more."
        elif cost_difference < 0:
            tradeoff = f" It costs ${number(abs(cost_difference))} less."
        else:
            tradeoff = " It costs the same."
        detail = (f"{number(chosen['minutes'])} minutes, "
                  f"{number(difference)} minutes faster than "
                  f"{alternative['name']}.{tradeoff}")
    else:
        time_difference = chosen["minutes"] - alternative["minutes"]
        if time_difference > 0:
            tradeoff = f" It takes {number(time_difference)} minutes longer."
        elif time_difference < 0:
            tradeoff = f" It is {number(abs(time_difference))} minutes faster."
        else:
            tradeoff = " It takes the same time."
        detail = (f"${number(chosen['cost'])}, ${number(difference)} less than "
                  f"{alternative['name']}.{tradeoff}")

    reply = (f"{chosen['name']} is the better fit under your updated priority: "
             f"{detail}")
    outcome = {
        "ordinal": 1,
        "family": "grounded_preference_update",
        "instruction": "re-rank the prior options under the updated priority",
        "position": 0,
        "status": "completed",
        "reply": reply,
    }
    return {"ok": True,
            "source": "explicit prior comparison and updated preference",
            "options": options, "preference_axis": preferred,
            "subtasks": [outcome], "rendered": reply}


def execute_grounded_multistep(text: str, *,
                               prior_turns: list[str] | None = None,
                               enable_context: bool = False,
                               ) -> dict[str, Any]:
    """Resolve supported ordered asks from a short factual note.

    The function is deterministic and source-bound. It never supplies a
    missing fact or silently drops a clause; unsupported asks return ``ok``
    false with a reason.
    """
    prior_turns = ([str(value) for value in (prior_turns or [])[-6:]]
                   if enable_context else [])
    parsed = _parse_note(text)
    if parsed is None:
        if not enable_context:
            return {"ok": False, "reason": "no supported multi-entity note was found"}
        facts = _conversation_facts(text, prior_turns)
        if facts:
            result = _compose_context_followup(text, facts)
            if result.get("ok"):
                return result
        preference = _preference_update(text, prior_turns)
        if preference is not None:
            return preference
        lookup = _context_notice_fact_lookup(text, prior_turns)
        if lookup is not None:
            return lookup
        return {"ok": False, "reason": "no supported multi-entity note was found"}
    source, facts = parsed
    steps = _instruction_steps(text, source)
    if steps is None:
        return {"ok": False, "reason": "ordered task clauses were not found"}

    outcomes = []
    for ordinal, (_label, clause) in enumerate(steps, start=1):
        folded = clause.casefold()
        if ("who" in folded and any(word in folded for word in
                                    ("each item", "which item", "what each"))):
            answer = "; ".join(fact["source_clause"].rstrip(".") for fact in facts) + "."
            family = "grounded_fact_extraction"
        elif ("total" in folded and any(word in folded for word in
                                        ("item", "number", "count"))):
            total = sum(fact["count"] for fact in facts)
            answer = f"Total: {total} items."
            family = "grounded_quantity_aggregation"
        elif re.search(r"\bname\s*=\s*count\b", folded):
            answer = "\n".join(f"{fact['name']}={fact['count']}" for fact in facts)
            family = "requested_mapping_format"
        else:
            return {"ok": False,
                    "reason": f"step {ordinal} has no supported grounded operation",
                    "completed_subtasks": outcomes}
        outcomes.append({
            "ordinal": ordinal, "instruction": clause, "family": family,
            "status": "completed", "reply": answer,
        })
    if len(outcomes) != len(steps):
        return {"ok": False, "reason": "not every ordered task has an outcome",
                "completed_subtasks": outcomes}
    rendered = "\n".join(f"{item['ordinal']}. {item['reply']}" for item in outcomes)
    return {"ok": True, "source": source, "subtasks": outcomes,
            "rendered": rendered}


__all__ = ["execute_grounded_multistep"]
