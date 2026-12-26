"""Ground an explicit competing claim against source text in the same turn.

This is a deliberately small comparison faculty. It reports only what the
provided source says; it does not decide which source is true in the world.
"""
from __future__ import annotations

import re
from typing import Any


_SOURCE_LABEL = re.compile(
    r"\b(?:official\s+(?:notice|sign|policy)|(?:the\s+)?(?:notice|sign|"
    r"policy|recipe|source))\s*(?::|says?\b|states?\b|reads?\b)?\s*",
    re.IGNORECASE)
_CLAIM_LABEL = re.compile(
    r"\b(?:my\s+(?:trusted\s+)?[A-Za-z][\w'-]*(?:\s+[A-Za-z][\w'-]*){0,2}|"
    r"customer\s+service|(?:the|a|an)\s+(?:teacher|friend|blog|website|"
    r"customer\s+service|colleague))\s+(?:says?|said|claims?|claimed|told\s+me)\s+",
    re.IGNORECASE)
_QUOTED = re.compile(r"['\"“‘](?P<text>[^'\"”’]+)['\"”’]")
_TIME = re.compile(
    r"\b(?P<hour>\d{1,2})(?::(?P<minute>\d{2}))?\s*"
    r"(?P<ampm>a\.?m\.?|p\.?m\.?)\b", re.IGNORECASE)
_TEMPERATURE = re.compile(
    r"\b(?P<n>\d+(?:\.\d+)?)\s*°?\s*(?P<u>°?\s*f|°?\s*c|"
    r"fahrenheit|celsius)\b", re.IGNORECASE)
_DURATION = re.compile(
    r"\b(?P<n>\d+(?:\.\d+)?)\s*(?:-\s*)?(?P<u>minutes?|mins?|"
    r"hours?|hrs?|days?|weeks?)\b", re.IGNORECASE)
_WEEKDAY = re.compile(
    r"\b(?:monday|tuesday|wednesday|thursday|friday|saturday|sunday)s?\b",
    re.IGNORECASE)
_ANCHOR_STOPWORDS = frozenset({
    "a", "an", "and", "as", "at", "by", "for", "from", "in", "is",
    "it", "me", "my", "of", "on", "or", "said", "says", "that",
    "the", "this", "to", "was", "within",
})


def _source_text(text: str) -> str | None:
    """Extract one explicitly labelled or quoted source excerpt."""
    label = _SOURCE_LABEL.search(text)
    if label is None:
        return None
    tail = text[label.end():].lstrip()
    quoted = _QUOTED.match(tail)
    if quoted:
        return quoted.group("text").strip()
    end = re.search(r"[.!?;\n]", tail)
    value = tail[:end.start()] if end else tail
    return value.strip(" \t\r\n\"'“”‘’") or None


def _competing_claim(text: str) -> str | None:
    label = _CLAIM_LABEL.search(text)
    if label is None:
        return None
    tail = text[label.end():]
    end = re.search(r"[.!?;\n]", tail)
    value = tail[:end.start()] if end else tail
    return value.strip(" \t\r\n\"'“”‘’") or None


def _measurements(text: str) -> list[tuple[str, str]]:
    """Read a few explicit comparison values with their units."""
    values: list[tuple[str, str]] = []
    for match in _TIME.finditer(text):
        hour = int(match.group("hour")) % 12
        if match.group("ampm").lower().startswith("p"):
            hour += 12
        minute = int(match.group("minute") or 0)
        values.append(("time_of_day", f"{hour:02d}:{minute:02d}"))
    for match in _TEMPERATURE.finditer(text):
        unit = match.group("u").casefold().replace("°", "").strip()
        unit = "f" if unit.startswith("f") else "c"
        values.append((f"temperature_{unit}", str(float(match.group("n")))))
    for match in _DURATION.finditer(text):
        unit = match.group("u").casefold().replace("mins", "minute")
        unit = unit.rstrip("s")
        if unit == "min":
            unit = "minute"
        if unit == "hr":
            unit = "hour"
        values.append((f"duration_{unit}", str(float(match.group("n")))))
    for match in _WEEKDAY.finditer(text):
        values.append(("weekday", match.group(0).casefold().rstrip("s")))
    return values


def _comparison_anchors(text: str) -> set[str]:
    """Require a shared subject/action cue before comparing same-unit values."""
    return {token for token in re.findall(r"[a-z]+", text.casefold())
            if len(token) > 2 and token not in _ANCHOR_STOPWORDS}


def compare_source_claim(text: str) -> dict[str, Any]:
    """Return a grounded supported/contradicted/insufficient comparison.

    A match requires an explicit source label and an attributed competing
    claim. Only comparable explicit values are judged; missing or unmatched
    values remain insufficient rather than being guessed from general
    knowledge or source prestige.
    """
    source = _source_text(text)
    claim = _competing_claim(text)
    if not source or not claim:
        return {"status": "insufficient", "source": source,
                "claim": claim, "reply": (
                    "I cannot compare the claim without a clearly identified "
                    "source excerpt and an attributed claim.")}

    source_values = _measurements(source)
    claim_values = _measurements(claim)
    anchored = bool(_comparison_anchors(source)
                    & _comparison_anchors(claim))
    source_by_kind: dict[str, set[str]] = {}
    for kind, value in source_values:
        source_by_kind.setdefault(kind, set()).add(value)
    matched = []
    conflicts = []
    for kind, value in (claim_values if anchored else []):
        available = source_by_kind.get(kind)
        if not available:
            continue
        if value in available:
            matched.append((kind, value))
        else:
            conflicts.append((kind, value, sorted(available)))

    if conflicts:
        status = "contradicted"
        verdict = "not supported by the supplied source"
    elif matched and anchored:
        status = "supported"
        verdict = "supported by the supplied source"
    else:
        status = "insufficient"
        verdict = "not established by the supplied source"

    reply = (f"The claim is {verdict}. The source says: \"{source}\" "
             f"The attributed claim says: \"{claim}\"")
    return {"status": status, "source": source, "claim": claim,
            "source_values": source_values, "claim_values": claim_values,
            "reply": reply}


def evidence_disagreement_span(text: str) -> tuple[int, int] | None:
    """Locate one explicit comparison among the other asks in a turn."""
    text = str(text or "")
    question = re.search(r"\b(?:supported|match|consistent|right)\b", text, re.IGNORECASE)
    source = _SOURCE_LABEL.search(text)
    claim = _CLAIM_LABEL.search(text)
    if not (question and source and claim and _source_text(text) and _competing_claim(text)):
        return None
    start = min(source.start(), claim.start(), question.start())
    last = max(source.end(), claim.end(), question.end())
    end = re.search(r"[.!?;\n]", text[last:])
    return start, last + end.end() if end else len(text)


def is_evidence_disagreement_request(text: str) -> bool:
    """Recognize only explicit source/claim questions this operation serves."""
    return evidence_disagreement_span(text) is not None


__all__ = ["compare_source_claim", "evidence_disagreement_span",
           "is_evidence_disagreement_request"]
