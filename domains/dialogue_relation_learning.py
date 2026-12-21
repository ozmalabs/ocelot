"""Source-linked quantity evidence for the opt-in dialogue-relation experiment.

The adapter only projects a narrow, explicit quantity clause onto typed graph
evidence. Native seed rules decide whether examples support a reusable mapping
and whether an answer is licensed. No expected answer or expression is stored
in this module.
"""
from __future__ import annotations

import json
import hashlib
import re


_NUMBER_WORDS = {
    "zero": 0, "one": 1, "two": 2, "three": 3, "four": 4,
    "five": 5, "six": 6, "seven": 7, "eight": 8, "nine": 9,
    "ten": 10, "eleven": 11, "twelve": 12, "thirteen": 13,
    "fourteen": 14, "fifteen": 15, "sixteen": 16, "seventeen": 17,
    "eighteen": 18, "nineteen": 19, "twenty": 20,
}
_NUMBER_SURFACE = (
    r"(?:\d+|zero|one|two|three|four|five|six|seven|eight|nine|ten|"
    r"eleven|twelve|thirteen|fourteen|fifteen|sixteen|seventeen|"
    r"eighteen|nineteen|twenty)")
_QUANTITY = re.compile(
    r"(?:^|\b)(?:the\s+notes\s+say\s+|notes\s+say\s+|"
    r"from\s+what\s+(?:i've|i\s+have)\s+got\s+in\s+(?:the\s+)?notes[, ]+|"
    r"from\s+(?:the\s+)?notes[, ]+|"
    r"my\s+notes\s+have\s+|someone\s+said\s+|"
    r"(?:correction\s*:\s*)?)"
    r"(?P<entity>[a-z][a-z0-9_-]*)\s+"
    r"(?P<predicate>holds?|hosts?|sleeps?|has)\s+"
    r"(?P<number>\d+|zero|one|two|three|four|five|six|seven|eight|nine|"
    r"ten|eleven|twelve|thirteen|fourteen|fifteen|sixteen|seventeen|"
    r"eighteen|nineteen|twenty)\s+"
    r"(?P<unit>[a-z][a-z-]*)\b",
    re.IGNORECASE,
)
_ALIAS_CAPACITY_EQUIVALENCE = re.compile(
    r"\b(?P<entity>[a-z][a-z0-9_-]*)['’]s\s+"
    r"(?P<alias_value>\d+|zero|one|two|three|four|five|six|seven|eight|nine|"
    r"ten|eleven|twelve|thirteen|fourteen|fifteen|sixteen|seventeen|"
    r"eighteen|nineteen|twenty)\s+(?P<alias>[a-z][a-z0-9_-]*)\s+"
    r"(?:means|is)\s+(?P<amount>\d+|zero|one|two|three|four|five|six|seven|"
    r"eight|nine|ten|eleven|twelve|thirteen|fourteen|fifteen|sixteen|"
    r"seventeen|eighteen|nineteen|twenty)\s+"
    r"(?P<unit>[a-z][a-z-]*)\b", re.I)
_POSSESSIVE_ALIAS_QUANTITY = re.compile(
    rf"\b(?P<entity>[A-Z][a-z0-9_-]*)['’]s\s+"
    rf"(?P<alias>[a-z][a-z0-9_-]*)\s+"
    rf"(?P<predicate>is|holds?|hosts?|sleeps?|has)\s+"
    rf"(?P<amount>{_NUMBER_SURFACE})\s+"
    rf"(?P<unit>[a-z][a-z-]*)\b", re.I)
_POSSESSIVE_NAMED_ALIAS = re.compile(
    r"\b(?!(?i:i|you|he|she|it|we|they|let|who|what|where|when|why|how|"
    r"there|here|that|this|someone|anyone|everyone|nobody|everybody|"
    r"something|anything|nothing)\b)"
    r"(?P<entity>[A-Z][a-z0-9_-]*)['’]s\s+"
    rf"(?P<alias>(?!(?:{_NUMBER_SURFACE})\b)[a-z][a-z0-9_-]*)\b")
_COORDINATED_SLEEP_CAPACITY = re.compile(
    rf"\b(?P<entity>[A-Z][a-z0-9_-]*)\s+(?P<predicate>can\s+sleep|sleeps?)\s+"
    rf"(?P<number>{_NUMBER_SURFACE})\b(?P<tail>"
    rf"(?:\s*,\s*(?:and\s+)?[A-Z][a-z0-9_-]*\s+{_NUMBER_SURFACE}\b)*)", re.I)
_COORDINATED_ITEM = re.compile(
    rf"(?:,\s*(?:and\s+)?|\band\b\s*)"
    rf"(?P<entity>[A-Z][a-z0-9_-]*)\s+"
    rf"(?P<number>{_NUMBER_SURFACE})\b", re.I)
_COORDINATED_ALIAS_COUNT = re.compile(
    rf"\bhow\s+many\s+(?P<alias>[a-z][a-z-]*)\s+each\s+[a-z][a-z-]*\s+has\b"
    rf".*?\b(?P<entity>[A-Z][a-z0-9_-]*)['’]s\s+"
    rf"(?P<number>{_NUMBER_SURFACE})\b(?P<tail>"
    rf"(?:\s*,\s*(?:and\s+)?[A-Z][a-z0-9_-]*['’]s\s+{_NUMBER_SURFACE}\b)*)",
    re.I)
_NOTES_CAPACITY_PAIR = re.compile(
    rf"\bthe\s+notes\s+also\s+say\s+"
    rf"(?P<first>[A-Z][a-z0-9_-]*)\s+sleeps?\s+"
    rf"(?P<first_n>{_NUMBER_SURFACE})\s+guests?\s+and\s+"
    rf"(?P<second>[A-Z][a-z0-9_-]*)\s+sleeps?\s+"
    rf"(?P<second_n>{_NUMBER_SURFACE})(?:\s+guests?)?\b", re.I)
_UNITLESS_SLEEP = re.compile(
    rf"\b(?P<entity>[A-Z][a-z0-9_-]*)\s+(?:can\s+)?sleeps?\s+"
    rf"(?P<number>{_NUMBER_SURFACE})\b", re.I)
_ELLIPTICAL_CAPACITY = re.compile(
    rf"\b(?P<entity>[A-Z][a-z0-9_-]*)['’]s\s+(?:the\s+)?"
    rf"(?:biggest|largest)\s+at\s+(?P<number>{_NUMBER_SURFACE})\b", re.I)
_ALIAS_CUE = re.compile(
    r"[\"'“](?P<alias>[a-z][a-z0-9_-]*)[\"'”]\s+(?:meant|mean|means)\b|"
    r"\b(?:i['’]m|i\s+am)\s+(?:reading|taking)\s+"
    r"[\"'“](?P<alias3>[a-z][a-z0-9_-]*)[\"'”]\s+as\b|"
    r"\b(?:we(?:\s+all)?\s+say|our\s+group\s+uses)\s+"
    r"[\"'“](?P<alias4>[a-z][a-z0-9_-]*)[\"'”]\s+(?:for|to\s+mean)\b|"
    r"\b(?P<alias2>[a-z][a-z0-9_-]*)\s+is\s+(?:just\s+)?"
    r"(?:their\s+)?shorthand\b", re.I)
_POSSESSIVE_ALIAS_TOPIC = re.compile(
    r"\b(?:each|every|a|the|this|that)\s+"
    r"(?:place|spot|room|cabin|site|shelter|lodging)"
    r"['’]s\s+(?P<alias>[a-z][a-z0-9_-]*)\b", re.I)
_ALIAS = re.compile(r"\b(?:its|their)\s+(?P<alias>[a-z][a-z0-9_-]*)\b", re.I)
_ALIAS_QUERY_PATTERNS = (
    ("possessive_what_is", re.compile(
        r"^\s*(?:what\s+(?:is|was)|what's|remind\s+me\s+what\s+(?:is|was))\s+"
        r"(?P<entity>[a-z][a-z0-9_-]*)['’]s\s+"
        r"(?P<alias>[a-z][a-z0-9_-]*)\s*(?:again|now)?\s*\?\s*$", re.I)),
    ("possessive_what_means", re.compile(
        r"^\s*what\s+does\s+(?P<entity>[a-z][a-z0-9_-]*)['’]s\s+"
        r"(?P<alias>[a-z][a-z0-9_-]*)\s+(?:mean|refer\s+to|tell\s+us)\s*\?\s*$", re.I)),
    ("delayed_named_reference", re.compile(
        r"^\s*(?:and\s+)?(?:after\s+all\s+that[, ]*)?"
        r"(?:remind\s+me[, ]*)?what\s+(?:is|was)\s+"
        r"(?P<entity>[a-z][a-z0-9_-]*)['’]s\s+"
        r"(?P<alias>[a-z][a-z0-9_-]*)\s+again\s*\?\s*$", re.I)),
)
_DIRECT_QUERY = re.compile(
    r"^\s*how\s+many\s+(?P<unit>[a-z][a-z-]*)\s+"
    r"(?:(?:can|does)\s+)?(?P<entity>[a-z][a-z0-9_-]*)\s+"
    r"(?P<predicate>hold|host|sleep|have)s?\s*\?\s*$", re.I)
_COMPOSITION_QUERY = re.compile(
    r"^\s*can\s+(?P<demand>\d+|zero|one|two|three|four|five|six|seven|eight|nine|"
    r"ten|eleven|twelve|thirteen|fourteen|fifteen|sixteen|seventeen|"
    r"eighteen|nineteen|twenty)\s+(?P<unit>[a-z][a-z-]*)\s+"
    r"(?:fit|stay|be accommodated)\s+(?:in|within)\s+"
    r"(?P<entity>[a-z][a-z0-9_-]*)['’]s\s+"
    r"(?P<alias>[a-z][a-z0-9_-]*)\s*\?\s*$", re.I)
_DENIAL = re.compile(
    r"\b(?:nobody|no one|no-one|not anyone|never)\s+"
    r"(?:ever\s+)?(?:said|says|claimed|told|used)\b|"
    r"\b(?:that|this)\s+(?:isn't|is not|wasn't|was not)\s+what\b", re.I)
_NO_KNOWLEDGE = re.compile(
    r"\b(?:i\s+)?(?:have|had)\s+no\s+idea\s+(?:what|whether|if)\b|"
    r"\b(?:i\s+)?(?:don't|do not|can't|cannot)\s+know\s+(?:what|whether|if)\b|"
    r"\bnot\s+sure\s+(?:what|whether|if)\b", re.I)
_UNCERTAINTY = re.compile(
    r"\b(?:maybe|perhaps|possibly|probably|might|may|i\s+think|"
    r"i\s+guess|not\s+certain|uncertain|not\s+sure|figure\s+out|"
    r"find\s+out|need\s+to\s+know)\b", re.I)
_HYPOTHESIS = re.compile(
    r"\b(?:suppose|hypothesi[sz]e|hypothetically|imagine|let's\s+say|"
    r"what\s+if|i['’]m\s+(?:reading|taking)|i\s+am\s+(?:reading|taking))\b", re.I)
_REPORTED_SPEECH = re.compile(
    r"\b(?P<source>someone|somebody|they|we(?:\s+all)?|"
    r"the\s+[a-z][a-z-]*|"
    r"[A-Z][a-z][a-z-]*)\s+(?:once\s+)?(?:said|say|says|claimed|told\s+me|"
    r"mentioned|reported)\b|\baccording\s+to\s+(?P<source2>[^,.;]+)", re.I)
_CORRECTION = re.compile(
    r"\b(?:correction|corrected|verified|confirmed|checked\s+"
    r"(?:the|a)?\s*(?:record|source|booking)|was\s+a\s+typo)\b", re.I)
_CONSTRUCTION_CORRECTION_PREFIX = re.compile(
    r"^\s*(?:correction\s*[:—–-]\s*|actually\s*[, :]\s*|"
    r"no\s*[,;:]\s*i\s+meant\s*[:,]?\s*|i\s+meant\s*[:,]?\s*|"
    r"(?:you['’]?re\s+right[, ]+)?(?:i\s+should|let\s+me|i\s+need\s+to)\s+"
    r"clarify\s*[—–,:-]\s*when\s+i\s+said\s+[\"“][^\"”]+[\"”][, ]*)", re.I)
_QUOTED_SELF_REPAIR = re.compile(
    r"\bwhen\s+i\s+said\s+[\"“](?P<prior>[^\"”]+)[\"”]"
    r".*?\b(?:i\s+agree|i\s+meant|what\s+i\s+mean(?:t)?)\s+"
    r"(?:that\s+)?(?P<revised>[^.!?]+)", re.I)
_NATURAL_QUOTED_SELF_REPAIR = re.compile(
    r"\bi\s+said(?:\s+(?:earlier|before))?\s+"
    r"[\"“](?P<prior>[^\"”]+)[\"”]"
    r".*?\b(?:i\s+meant|what\s+i\s+mean(?:t)?(?:\s+was)?|i\s+agree)\s+"
    r"(?:that\s+)?(?P<revised>[^.!?]+)", re.I)
_QUOTED_REPAIR_CONSTRUCTION = "QUOTED_SAME_SPEAKER_REPAIR"
_INHERITED_REPORT_BINDINGS = {
    "inherit_previous_clause_subject",
    "pronoun_inherits_previous_clause_subject",
    "inherit_previous_clause_subject_pronoun",
    "pronoun_refers_to_previous_clause_subject",
}
_POSSESSIVE_SUBJECT_ANCHORS = {"participant_slot", "plural_group",
                               "possessive_participant"}
_QUOTED_PRIOR_MENTION = re.compile(
    r"\b(?:when\s+(?:i|you|we)\s+said|you\s+said|"
    r"what\s+(?:i|you)\s+meant)\s+[\"“][^\"”]+[\"”]", re.I)
_EXPLICIT_TEMPORAL_REPLACEMENT = re.compile(
    r"\b(?P<new>Monday|Tuesday|Wednesday|Thursday|Friday|Saturday|Sunday)"
    r"\s*,?\s*(?:not|rather than|instead of)\s+"
    r"(?P<old>Monday|Tuesday|Wednesday|Thursday|Friday|Saturday|Sunday)\b",
    re.I)
_RELATION_CLARIFICATION_FOLLOWUP = re.compile(
    r"\bwhat\s+(?:were|are)\s+you\s+(?:checking|asking|trying)\b", re.I)
_RELATION_TOPIC_PAUSE = re.compile(
    r"\b(?:park|set\s+aside|drop|leave)\s+(?:that\s+)?"
    r"(?:word|term|label|jargon)\b|\buse\s+plain\s+numbers\b|"
    r"\bstop\s+leaning\s+on\s+it\b", re.I)
_VERIFIED_REVISION = re.compile(
    rf"\b(?P<source>the\s+(?:host|owner|organizer|booking\s+record|official\s+record))\s+"
    rf"(?:has\s+)?(?:checked|verified|confirmed)\b.*?"
    rf"\b(?P<entity>[A-Z][a-z0-9_-]*)"
    rf"(?:['’]s\s+|\s+(?:sleeps?|holds?|hosts?)\s+)"
    rf"(?P<current>{_NUMBER_SURFACE})\b.*?"
    rf"\b(?:earlier|previous|old)\s+(?P<old>{_NUMBER_SURFACE})\b"
    rf".*?\b(?:was|is|turned\s+out\s+to\s+be)\s+(?:a\s+)?"
    rf"(?:typo|mistake|wrong|incorrect)\b", re.I)
_VERIFIED_REVISION_SOURCE_LAST = re.compile(
    rf"\b(?P<entity>[A-Z][a-z0-9_-]*)"
    rf"(?:['’]s\s+|\s+(?:sleeps?|holds?|hosts?)\s+)"
    rf"(?P<current>{_NUMBER_SURFACE})\b.*?"
    rf"\b(?P<source>the\s+(?:host|owner|organizer|booking\s+record|official\s+record))\s+"
    rf"(?:has\s+)?(?:checked|verified|confirmed)\b.*?"
    rf"\b(?:earlier|previous|old)\s+(?P<old>{_NUMBER_SURFACE})\b"
    rf".*?\b(?:was|is|turned\s+out\s+to\s+be)\s+(?:a\s+)?"
    rf"(?:typo|mistake|wrong|incorrect)\b", re.I)


def classify_relation_claim(text: str, agent=None, *,
                            inherited_reporter: str = "") -> dict[str, str]:
    """Classify how an alias-to-relation claim is presented in this turn.

    This deliberately prefers abstention: an alias mentioned inside a denial,
    question, uncertainty, hypothesis, or reported speech is not an assertion
    that can support a reusable mapping.
    """
    raw = str(text or "")
    cue = _ALIAS_CUE.search(raw)
    possessive_alias = _ALIAS.search(raw)
    possessive_topic = _POSSESSIVE_ALIAS_TOPIC.search(raw)
    possessive_named_alias = _POSSESSIVE_NAMED_ALIAS.search(raw)
    equivalence = _ALIAS_CAPACITY_EQUIVALENCE.search(raw)
    possessive_quantity = _POSSESSIVE_ALIAS_QUANTITY.search(raw)
    mention = (cue or possessive_alias or possessive_topic or equivalence
               or possessive_quantity or possessive_named_alias)
    if cue:
        alias = str(cue.group("alias") or cue.group("alias2")
                    or cue.group("alias3") or cue.group("alias4") or "")
    elif possessive_alias:
        alias = str(possessive_alias.group("alias") or "")
    elif possessive_topic:
        alias = str(possessive_topic.group("alias") or "")
    elif possessive_quantity:
        alias = str(possessive_quantity.group("alias") or "")
    elif possessive_named_alias:
        alias = str(possessive_named_alias.group("alias") or "")
    else:
        alias = str(equivalence.group("alias") or "") if equivalence else ""

    learned_match = None

    def classify(fragment: str):
        nonlocal learned_match
        correction_prefix = _CONSTRUCTION_CORRECTION_PREFIX.match(fragment)
        if correction_prefix:
            corrected_surface = fragment[correction_prefix.end():].strip()
            corrected_stance, _, corrected_source = classify(corrected_surface)
            if corrected_stance not in {"assertion", "question", "hypothesis"}:
                return ("correction", "explicit_construction_correction",
                        corrected_source)
        if agent is not None:
            try:
                from domains.proposition_commitment_constructions import (
                    match_learned_commitment,
                )
                learned = match_learned_commitment(
                    agent, fragment, inherited_reporter=inherited_reporter)
            except (ImportError, AttributeError, TypeError):
                learned = None
            if learned:
                learned_match = learned
                semantic_effect = learned.get("semantic_effect") or {}
                modifier_effects = [modifier.get("semantic_effect") or {}
                                    for modifier in
                                    learned.get("matched_modifiers") or []]
                outer_commitment = (semantic_effect.get("outer_commitment")
                                    or next((effect.get("outer_commitment")
                                             for effect in modifier_effects
                                             if effect.get("outer_commitment")),
                                            None))
                report_construction = (
                    learned.get("commitment") == "reported_speech"
                    and semantic_effect.get("source_binding")
                    in _INHERITED_REPORT_BINDINGS)
                learned_stance = (
                    "reported_speech" if report_construction else
                    "negated_attitude"
                    if learned.get("matched_polarity") == "negated" else
                    str(outer_commitment or learned["commitment"]))
                return (learned_stance,
                        "learned_subject_inherited_report" if report_construction
                        else "negated_learned_attitude"
                        if learned_stance == "negated_attitude" else
                        "learned_outer_proposition_scope",
                        str(semantic_effect.get("outer_source")
                            or ("speaker" if outer_commitment else
                                learned.get("commitment_source") or "")))
        source = ""
        if _DENIAL.search(fragment):
            return "denial", "explicit_negative_polarity", source
        if _NO_KNOWLEDGE.search(fragment):
            return "uncertainty", "explicit_lack_of_knowledge", source
        if "?" in fragment:
            return "question", "interrogative_punctuation", source
        if _HYPOTHESIS.search(fragment):
            return "hypothesis", "hypothetical_marker", source
        if _UNCERTAINTY.search(fragment):
            return "uncertainty", "epistemic_hedge", source
        reported = _REPORTED_SPEECH.search(fragment)
        if reported:
            source = str(reported.group("source") or
                         reported.group("source2") or "unspecified")
            return "reported_speech", "reported_speech_verb", source
        if _CORRECTION.search(fragment):
            return "correction", "correction_or_verification_marker", source
        return "assertion", "unmarked_positive_clause", source

    stance, marker, reported_source = classify(raw)
    if learned_match and alias:
        matched_prefix = [
            str(token).casefold()
            for token in (learned_match.get("matched_prefix_tokens") or [])]
        if alias.casefold() in matched_prefix[1:]:
            alias = ""
            mention = None
    link_stance = stance
    if mention:
        if possessive_quantity and mention is possessive_quantity:
            start, end = possessive_quantity.span("alias")
        elif possessive_named_alias and mention is possessive_named_alias:
            start, end = possessive_named_alias.span("alias")
        elif possessive_topic and mention is possessive_topic:
            start, end = possessive_topic.span("alias")
        else:
            start, end = mention.span()
        left = max((raw.rfind(mark, 0, start) for mark in ".;!?—–"), default=-1) + 1
        right_candidates = [p for mark in ".;!?—–"
                            if (p := raw.find(mark, end)) >= 0]
        right = min(right_candidates) if right_candidates else len(raw)
        if right < len(raw) and raw[right] == "?":
            right += 1
        link_stance, _, local_source = classify(raw[left:right])
        if local_source:
            reported_source = local_source
    if link_stance == "correction":
        # A correction can assert a relation while revising a quantity.
        link_stance = "assertion"

    # Once the learner has retained construction evidence, an alias relation
    # embedded after an unrecognized clause prefix is not promoted as a bare
    # assertion. Keep the claim open and route it through existing clarification.
    if (agent is not None and possessive_named_alias is not None
            and mention in {possessive_named_alias, possessive_quantity}
            and not learned_match and stance == "assertion"):
        retained_scopes = [node for node in agent.s.nodes(
            "LearnedPropositionCommitmentConstruction")
            if agent.s.node(node)["attrs"].get("status") == "retained"]
        preceding_clause = raw[:possessive_named_alias.start()].strip()
        if retained_scopes and preceding_clause:
            stance = "uncertainty"
            link_stance = "uncertainty"
            marker = "unrecognized_outer_scope_requires_clarification"

    # Preserve nested scope as an ordered graph-readable frame description.
    # The outermost frame remains the acquisition gate: a report, denial, or
    # uncertainty cannot be flattened into a positive alias assertion.
    def composition(fragment: str, depth: int = 0,
                    inherited_reporter: str = ""):
        nonlocal learned_match
        if depth >= 8:
            return []
        correction_prefix = _CONSTRUCTION_CORRECTION_PREFIX.match(fragment)
        if correction_prefix:
            remainder = fragment[correction_prefix.end():].strip()
            frame = {"kind": "correction", "commitment": "correction",
                     "source": "speaker", "surface": fragment[:correction_prefix.end()]}
            return [frame, *composition(remainder, depth + 1,
                                         inherited_reporter)]
        try:
            from domains.proposition_commitment_constructions import (
                _surface_tokens, match_learned_commitment,
            )
            matched = (match_learned_commitment(
                agent, fragment, inherited_reporter=inherited_reporter)
                       if agent is not None else None)
        except (ImportError, AttributeError, TypeError):
            matched = None
            _surface_tokens = lambda value: re.findall(
                r"[\w’'-]+", str(value or "").casefold())

        token_spans = list(re.finditer(r"[\w’'-]+", fragment, flags=re.UNICODE))
        frames = []
        if matched:
            if learned_match is None:
                learned_match = matched
            modifiers = list(matched.get("matched_modifiers") or [])
            if modifiers and len(token_spans) > len(
                    matched.get("matched_modifier_tokens") or []):
                offset = 0
                frames = []
                for modifier in modifiers:
                    count = len(modifier.get("tokens") or [])
                    if not count or offset + count > len(token_spans):
                        break
                    surface = fragment[
                        token_spans[offset].start():token_spans[offset + count - 1].end()]
                    frames.append({
                        "kind": "learned_discourse_modifier",
                        "commitment": "none",
                        "source": "speaker",
                        "surface": surface,
                        "teacher_source": matched.get("teacher_source"),
                        "semantic_effect": modifier.get("semantic_effect") or {},
                    })
                    offset += count
                if offset:
                    remainder = fragment[token_spans[offset - 1].end():]
                    return [*frames, *composition(remainder.strip(
                        " \t\r\n.,;:!?\"'“”‘’"), depth + 1)]
            prefix = list(matched.get("matched_prefix_tokens") or [])
            suffix = list(matched.get("matched_suffix_tokens") or [])
            token_values = _surface_tokens(fragment)
            prefix_n = len(prefix)
            suffix_n = len(suffix)
            prefix_start = int(matched.get("matched_prefix_start") or 0)
            if (prefix_n and len(token_spans) > prefix_start + prefix_n + suffix_n
                    and token_values[prefix_start:prefix_start + prefix_n] == prefix
                    and (not suffix_n or token_values[-suffix_n:] == suffix)):
                inner_end = len(token_spans) - suffix_n if suffix_n else len(token_spans)
                inner = fragment[token_spans[prefix_start + prefix_n - 1].end():
                                 token_spans[inner_end].start()
                                 if inner_end < len(token_spans) else len(fragment)]
                inner = re.sub(r"^\s*(?:that|whether)\b\s*", "", inner,
                               flags=re.I)
                frame = {
                    "kind": "learned_commitment",
                    "construction": matched.get("construction_key"),
                    "commitment": matched.get("commitment"),
                    "polarity": matched.get("matched_polarity", "affirmed"),
                    "source": (
                        matched.get("commitment_source")
                        if matched.get("commitment_source_anchor")
                        in _POSSESSIVE_SUBJECT_ANCHORS else
                        "speaker"
                        if matched.get("commitment_source_anchor")
                        == "first_person" else
                        inherited_reporter or
                        matched.get("commitment_source") or "speaker"),
                    "holder_role": (
                        "provisional_discourse_participant"
                        if matched.get("commitment_source_anchor")
                        in {"participant_slot", "possessive_participant"} else
                        "plural_discourse_group"
                        if matched.get("commitment_source_anchor")
                        == "plural_group" else "utterance_source"),
                    "surface": fragment,
                    "teacher_source": matched.get("teacher_source"),
                    "semantic_effect": matched.get("semantic_effect") or {},
                }
                semantic_effect = matched.get("semantic_effect") or {}
                report_binding = semantic_effect.get("source_binding")
                if (matched.get("commitment") == "reported_speech"
                        and report_binding in _INHERITED_REPORT_BINDINGS):
                    report_source = str(
                        inherited_reporter or matched.get("commitment_source")
                        or "")
                    report = {
                        "kind": "reported_speech",
                        "commitment": "reported",
                        "source": report_source,
                        "surface": fragment,
                        "teacher_source": matched.get("teacher_source"),
                        "source_binding": report_binding,
                        "source_resolution": (
                            "pronoun_resolved_to_previous_clause_subject"
                            if report_binding
                            != "inherit_previous_clause_subject" else
                            "inferred_from_coordinated_clause"),
                        "semantic_effect": semantic_effect,
                    }
                    return [report, *composition(
                        inner.strip(" \t\r\n.,;:!?\"'“”‘’"),
                        depth + 1, report_source)]
                if semantic_effect.get("outer_commitment"):
                    outer = {
                        "kind": str(semantic_effect.get("family") or "evidential"),
                        "commitment": str(semantic_effect["outer_commitment"]),
                        "source": str(semantic_effect.get("outer_source") or "speaker"),
                        "surface": fragment,
                        "semantic_effect": semantic_effect,
                    }
                    return [outer, frame, *composition(
                        inner.strip(" \t\r\n.,;:!?\"'“”‘’"),
                        depth + 1, inherited_reporter)]
                return [frame, *composition(inner.strip(" \t\r\n.,;:!?\"'“”‘’"),
                                             depth + 1, inherited_reporter)]

        reported = _REPORTED_SPEECH.search(fragment)
        if reported and reported.start() == 0:
            remainder = fragment[reported.end():].lstrip(" \t,:;—–")
            remainder = re.sub(r"^(?:that|whether)\b\s*", "", remainder,
                               flags=re.I)
            remainder = remainder.lstrip(" \t\"'“”‘’")
            source = str(reported.group("source") or reported.group("source2")
                         or "unspecified").strip()
            frame = {"kind": "reported_speech", "commitment": "reported",
                     "source": source, "surface": fragment}
            return [frame, *composition(remainder.rstrip(" \t\"'“”‘’.,;!?"),
                                         depth + 1, source)]
        return [{"kind": "assertion", "commitment": "assertion",
                 "source": "speaker", "surface": fragment}]

    commitment_frames = composition(raw, inherited_reporter=inherited_reporter)
    if marker == "unrecognized_outer_scope_requires_clarification":
        commitment_frames = [{
            "kind": "unrecognized_outer_scope",
            "commitment": "unresolved",
            "source": "speaker",
            "surface": raw,
        }]
    return {"stance": stance, "alias": alias.casefold(),
            "alias_link_stance": link_stance, "marker": marker,
            "reported_source": reported_source,
            "construction_id": (str(learned_match.get("construction_key") or "")
                                if learned_match else ""),
            "construction_node_id": (str(learned_match.get("node_id") or "")
                                     if learned_match else ""),
            "construction_teacher_source": (
                str(learned_match.get("teacher_source") or "")
                if learned_match else ""),
            "construction_source_call_id": (
                str(learned_match.get("source_call_id") or "")
                if learned_match else ""),
            "commitment_frames": commitment_frames}


def _verified_revision_match(text: str):
    return (_VERIFIED_REVISION.search(text)
            or _VERIFIED_REVISION_SOURCE_LAST.search(text))


def _render_commitment_frames(frames):
    """Render a bounded acknowledgement from ordered learned graph frames."""
    frames = [frame for frame in frames if isinstance(frame, dict)]
    assertion = next((frame for frame in reversed(frames)
                      if frame.get("kind") == "assertion"), None)
    proposition = str((assertion or {}).get("surface") or "the proposition")
    proposition = proposition.strip().rstrip(" .!?;,")
    content = proposition
    for frame in reversed([frame for frame in frames
                           if frame.get("kind") == "learned_commitment"]):
        source = str(frame.get("source") or "speaker")
        subject = ("you" if source.casefold() in {"speaker", "i"}
                   else "the group" if source.casefold() == "we" else source)
        third_person = subject not in {"you", "we", "they"}
        def verb_s(base):
            if not third_person:
                return base
            if base.endswith("y") and len(base) > 1 and base[-2] not in "aeiou":
                return base[:-1] + "ies"
            return base + "s"
        effect = frame.get("semantic_effect") or {}
        commitment = frame.get("commitment")
        polarity = str(frame.get("polarity") or "affirmed")
        if polarity == "negated" and commitment == "belief":
            content = f"{subject} does not believe that {content}"
        elif polarity == "negated" and commitment == "uncertainty":
            content = f"{subject} does not express doubt that {content}"
        elif polarity == "negated" and commitment == "denial":
            content = f"{subject} does not deny that {content}"
        elif commitment == "cessation":
            content = (
                f"{subject}'s earlier doubt that {content} has ceased; "
                f"{subject}'s replacement attitude is unspecified")
        elif effect.get("operator") == "cannot_confirm":
            temporal = " yet" if effect.get("temporal") == "not_yet" else ""
            content = f"{subject} cannot{temporal} confirm that {content}"
        elif commitment == "uncertainty":
            qualifiers = []
            if effect.get("frequency") == "sometimes":
                qualifiers.append("sometimes")
            if effect.get("strength") == "high":
                qualifiers.append("seriously")
            elif effect.get("strength") == "low":
                qualifiers.append("slightly")
            modifier = (" ".join(qualifiers) + " ") if qualifiers else ""
            content = f"{subject} {modifier}{verb_s('doubt')} that {content}"
        elif commitment == "belief":
            content = f"{subject} {verb_s('believe')} that {content}"
        elif commitment == "denial":
            content = f"{subject} {verb_s('deny')} that {content}"
    outer = []
    for frame in frames:
        effect = frame.get("semantic_effect") or {}
        if frame.get("kind") == "reported_speech":
            outer.append(("reported", str(frame.get("source") or "someone")))
        elif frame.get("kind") in {"evidential", "reportative"}:
            outer.append((str(frame.get("kind")),
                          str(frame.get("source") or "speaker")))
        elif (frame.get("kind") == "learned_discourse_modifier"
              and effect.get("operator") in {"apparent", "reported", "frankness"}):
            outer.append((str(effect["operator"]), str(frame.get("source") or "speaker")))
    for kind, source in reversed(outer):
        if kind == "apparent":
            content = f"Apparently, {content}"
        elif kind == "reported":
            content = f"{source} said that {content}"
        elif kind in {"reportative", "reported"}:
            content = f"Reportedly, {content}"
        elif kind == "frankness":
            content = f"Frankly, {content}"
    if outer:
        content += (
            ". This framing does not independently establish the proposition "
            "or the attributed attitude")
    return content, proposition


def _number(surface: str) -> int | None:
    value = surface.casefold()
    if value.isdigit():
        return int(value)
    return _NUMBER_WORDS.get(value)


def _unit(surface: str) -> str:
    value = surface.casefold().rstrip(".,;:!?'")
    if value.endswith("ies") and len(value) > 3:
        return value[:-3] + "y"
    if value.endswith("s") and not value.endswith("ss"):
        return value[:-1]
    return value


def _capacity_unit(surface: str) -> str:
    value = _unit(surface)
    if value in {"guest", "person", "people", "hiker", "camper", "traveler"}:
        return "guest"
    return value


def _relation_key(predicate: str, unit: str) -> str:
    if predicate.casefold().rstrip("s") in {"hold", "host", "sleep"}:
        return f"capacity:{_capacity_unit(unit)}"
    return f"count:{_unit(unit)}"


def _one(nodes):
    return nodes[0] if len(nodes) == 1 else None


def _retained_quoted_repair_construction(agent) -> bool:
    return any(agent.s.node(node)["attrs"].get("status") == "retained"
               and agent.s.node(node)["attrs"].get("construction_key")
               == _QUOTED_REPAIR_CONSTRUCTION
               for node in agent.s.nodes("LearnedQuotedRepairConstruction"))


def _record_scoped_construction_correction(agent, message, frames):
    """Link an explicit same-speaker correction without erasing prior evidence."""
    current_text = str(agent.s.node(message)["attrs"].get("text") or "")
    quoted_repair = _QUOTED_SELF_REPAIR.search(current_text)
    if quoted_repair is None:
        natural_repair = _NATURAL_QUOTED_SELF_REPAIR.search(current_text)
        if natural_repair is not None and _retained_quoted_repair_construction(agent):
            quoted_repair = natural_repair
    if (not quoted_repair
            and not any(frame.get("kind") == "correction" for frame in frames)):
        return None
    current_assertion = next((str(frame.get("surface") or "").strip()
                              for frame in reversed(frames)
                              if frame.get("kind") == "assertion"), "")
    current_assertion = current_assertion.rstrip(" .!?;,").casefold()
    current_attitude = next((frame for frame in frames
                             if frame.get("kind") == "learned_commitment"), None)
    if not quoted_repair and not current_assertion:
        return None
    current_senders = set(agent.inner.neighbours(message, "sent_by"))
    if not current_senders:
        return None
    if quoted_repair:
        quoted_prior = quoted_repair.group("prior").strip(
            " \t\r\n.,;:!?").casefold()
        revised = quoted_repair.group("revised").strip().rstrip(" ,;—–")
        # A quoted antecedent is strong enough only when it occurs in exactly
        # one earlier message from this same speaker. Keep the original turn
        # as evidence and treat the replacement as an attributed correction.
        quoted_candidates = []
        normalized_prior = quoted_prior.replace("’", "'")
        for candidate in agent.s.nodes("Message"):
            if int(candidate.value) >= int(message.value):
                continue
            if not current_senders.intersection(
                    agent.inner.neighbours(candidate, "sent_by")):
                continue
            candidate_text = str(agent.s.node(candidate)["attrs"].get("text") or "")
            if (normalized_prior in candidate_text.replace("’", "'").casefold()
                    and not _QUOTED_PRIOR_MENTION.search(candidate_text)):
                quoted_candidates.append(candidate)
        if len(quoted_candidates) != 1 or not revised:
            return None
        target = quoted_candidates[0]
        target_text = str(agent.s.node(target)["attrs"].get("text") or "")
        session_id = str(agent.s.node(agent.agent)["attrs"].get(
            "active_persistent_conversation_id") or "default")
        correction = agent.s.add_node("PropositionCommitmentCorrection", {
            "schema": "proposition_commitment_correction.v1",
            "status": "applied",
            "session_id": session_id,
            "source_message_id": int(message.value),
            "target_message_id": int(target.value),
            "proposition": revised,
            "superseded_proposition": quoted_repair.group("prior").strip(
                " \t\r\n.,;:!?"),
            "corrected_proposition": revised,
            "correction_alignment": "unique_same_speaker_quoted_antecedent",
            "previous_commitment": "assertion",
            "corrected_commitment": "correction",
            "prior_evidence_retained": True,
            "same_speaker": True,
            "target_text_sha256": hashlib.sha256(
                target_text.encode("utf-8")).hexdigest(),
        })
        agent.inner.add_edge_unchecked(message,
                                       "has_proposition_commitment_correction",
                                       correction)
        agent.inner.add_edge_unchecked(correction,
                                       "supported_by_source_message", message)
        agent.inner.add_edge_unchecked(correction, "corrects_message", target)
        agent.inner.add_edge_unchecked(correction, "recorded_by_message", message)
        agent.inner.set_attr(target, "proposition_commitment_revision_status",
                             "superseded_but_retained")
        return correction
    replacement = _EXPLICIT_TEMPORAL_REPLACEMENT.search(current_text)
    prior = sorted((node for node in agent.s.nodes("Message")
                    if int(node.value) < int(message.value)
                    and agent.s.node(node)["attrs"].get("from") == "interlocutor"),
                   key=lambda node: int(node.value), reverse=True)
    candidates = []
    for candidate in prior:
        if not current_senders.intersection(
                agent.inner.neighbours(candidate, "sent_by")):
            continue
        attrs = agent.s.node(candidate)["attrs"]
        try:
            candidate_frames = json.loads(attrs.get(
                "relation_claim_commitment_frames_json") or "[]")
        except (TypeError, json.JSONDecodeError):
            continue
        proposition = next((str(frame.get("surface") or "").strip()
                            for frame in reversed(candidate_frames)
                            if frame.get("kind") == "assertion"), "")
        proposition = proposition.rstrip(" .!?;,").casefold()
        candidate_attitude = next((frame for frame in candidate_frames
                                   if frame.get("kind") == "learned_commitment"), None)
        if (current_attitude is not None and proposition == current_assertion
                and candidate_attitude is not None):
            candidates.append((candidate, proposition, candidate_attitude,
                               "exact_proposition"))
        elif replacement and re.search(
                rf"\b{re.escape(replacement.group('old'))}\b", proposition, re.I):
            prior_attitude = candidate_attitude or {
                "source": "speaker", "commitment": "assertion"}
            corrected_proposition = re.sub(
                rf"\b{re.escape(replacement.group('old'))}\b",
                replacement.group("new"), proposition, count=1, flags=re.I)
            candidates.append((candidate, corrected_proposition, prior_attitude,
                               "explicit_old_value_replacement"))
    # Applying an elliptical correction is safe only when one same-speaker
    # earlier proposition contains the explicitly rejected value.
    if len(candidates) != 1:
        return None
    target, corrected_proposition, previous_attitude, alignment = candidates[0]
    corrected_attitude = current_attitude or previous_attitude
    previous_frames = json.loads(agent.s.node(target)["attrs"].get(
        "relation_claim_commitment_frames_json") or "[]")
    previous_assertion = next((str(frame.get("surface") or "").strip()
                               for frame in reversed(previous_frames)
                               if frame.get("kind") == "assertion"), "")
    previous_assertion = previous_assertion.rstrip(" .!?;,").casefold()
    correction = agent.s.add_node("PropositionCommitmentCorrection", {
        "schema": "proposition_commitment_correction.v1",
        "status": "applied",
        "source_message_id": int(message.value),
        "target_message_id": int(target.value),
        "proposition": corrected_proposition,
        "superseded_proposition": previous_assertion,
        "corrected_proposition": corrected_proposition,
        "correction_alignment": alignment,
        "rejected_value": replacement.group("old") if replacement else "",
        "replacement_value": replacement.group("new") if replacement else "",
        "previous_holder": str(previous_attitude.get("source") or ""),
        "corrected_holder": str(corrected_attitude.get("source") or ""),
        "previous_commitment": str(previous_attitude.get("commitment") or ""),
        "corrected_commitment": str(corrected_attitude.get("commitment") or ""),
        "prior_evidence_retained": True,
        "same_speaker": True,
    })
    agent.inner.add_edge_unchecked(message,
                                   "has_proposition_commitment_correction",
                                   correction)
    agent.inner.add_edge_unchecked(correction,
                                   "supported_by_source_message", message)
    agent.inner.add_edge_unchecked(correction, "corrects_message", target)
    agent.inner.add_edge_unchecked(correction, "recorded_by_message", message)
    agent.inner.set_attr(target, "proposition_commitment_revision_status",
                         "superseded_but_retained")
    return correction


def _match_alias_query(text: str):
    for parser_id, pattern in _ALIAS_QUERY_PATTERNS:
        match = pattern.match(text)
        if match:
            return parser_id, match
    return None, None


def _contextual_capacity(agent, entity: str | None = None):
    """Return a unique prior attributed capacity frame for a clear ellipsis."""
    rows = []
    for evidence in agent.s.nodes("DialogueRelationEvidence"):
        attrs = agent.s.node(evidence)["attrs"]
        if (attrs.get("status") != "provisional"
                or not str(attrs.get("relation_key") or "").startswith("capacity:")
                or not attrs.get("alias")):
            continue
        if entity and str(attrs.get("entity_key") or "").casefold() != entity.casefold():
            continue
        rows.append({"relation_key": attrs["relation_key"],
                     "unit": attrs["unit"], "alias": attrs["alias"],
                     "prior_evidence_id": int(evidence.value)})
    unique = {(row["relation_key"], row["unit"], row["alias"])
              for row in rows}
    if len(unique) != 1:
        return None
    relation, unit, alias = next(iter(unique))
    row = next(row for row in rows if
               (row["relation_key"], row["unit"], row["alias"])
               == (relation, unit, alias))
    return {"relation_key": relation, "unit": unit, "alias": alias,
            "prior_evidence_id": row["prior_evidence_id"]}


def _pending_example_mapping(agent, text: str, entities: set[str]):
    """Link an explicit second-example reply to the open alias request.

    The current turn must answer a still-selected request with distinct named
    items. This provides the conversational relation between the utterance's
    quantity facts and the alias; it does not infer the mapping from quantities.
    """
    if not re.search(r"\b(?:second|another)\s+example\b", text, re.I):
        return None
    plans = [p for p in agent.s.nodes("DialogueRelationLearningReplyPlan")
             if agent.s.node(p)["attrs"].get("status") == "selected"
             and agent.s.node(p)["attrs"].get("basis")
             == "provisional_relation_needs_independent_example"]
    if not plans:
        return None
    plan = max(plans, key=lambda p: int(p.value))
    attrs = agent.s.node(plan)["attrs"]
    alias, relation = str(attrs.get("alias") or ""), str(attrs.get("relation_key") or "")
    prior = list(agent.inner.neighbours(plan, "based_on_relation_evidence"))
    prior_entities = {str(agent.s.node(e)["attrs"].get("entity_key") or "")
                      for e in prior if agent.s.has_node(e)}
    if not alias or not relation or not any(e and e not in prior_entities for e in entities):
        return None
    return {"alias": alias, "relation_key": relation}


def _add_relation_evidence(agent, message, event, parsed, comprehension,
                           *, entity, amount, unit, relation, alias, kind,
                           parser_id, predicate_surface, uncertainty=0.5,
                           provenance_kind="parsed_attributed_statement",
                           inference_basis="", claim_stance="assertion",
                           alias_link_stance="assertion", reported_source="",
                           commitment_construction_id="",
                           commitment_construction_node_id="",
                           commitment_construction_source="",
                           commitment_construction_source_call_id=""):
    message_id = int(message.value)
    speaker_nodes = list(agent.inner.neighbours(message, "sent_by"))
    speaker = (agent.s.node(speaker_nodes[0])["attrs"].get("name")
               if len(speaker_nodes) == 1 else "unknown")
    if message not in list(agent.inner.neighbours(event, "describes_message")):
        return None
    parsed_relation = getattr(comprehension, "relation", None)
    parsed_predicate = (parsed_relation.get("predicate")
                        if isinstance(parsed_relation, dict) else None)
    parsed_surface = (parsed_predicate.get("surface")
                      if isinstance(parsed_predicate, dict) else None)
    evidence = agent.s.add_node("DialogueRelationEvidence", {
        "schema": "dialogue_relation_evidence.v1",
        "evidence_kind": kind,
        "entity_key": entity,
        "relation_key": relation,
        "quantity": float(amount),
        "unit": unit,
        "alias": alias,
        "status": "provisional",
        "uncertainty": float(uncertainty),
        "source_message_id": message_id,
        "source_speaker": str(speaker or "unknown"),
        "claim_status": "attributed_speech_not_verified_world_fact",
        "claim_stance": claim_stance,
        "alias_link_stance": alias_link_stance,
        "reported_source": reported_source,
        "provenance_kind": provenance_kind,
        "observation_status": "not_observed",
        "parser_id": parser_id,
        "parser_predicate": str(parsed_surface or predicate_surface),
        "interpretation_id": int(parsed.value) if parsed is not None else -1,
        "inference_basis": inference_basis,
        "commitment_construction_id": commitment_construction_id,
        "commitment_construction_node_id": commitment_construction_node_id,
        "commitment_construction_source": commitment_construction_source,
        "commitment_construction_source_call_id": commitment_construction_source_call_id,
    })
    agent.inner.add_edge_unchecked(agent.agent, "has_dialogue_relation_evidence", evidence)
    agent.inner.add_edge_unchecked(evidence, "from_message", message)
    agent.inner.add_edge_unchecked(evidence, "from_event", event)
    if parsed is not None:
        agent.inner.add_edge_unchecked(evidence, "from_interpretation", parsed)
    return evidence


def _resolve_verified_revision(agent, message, evidence, raw: str) -> bool:
    """Supersede conflicting values only when a named source is explicit."""
    match = _verified_revision_match(raw)
    if not match or evidence is None:
        return False
    attrs = agent.s.node(evidence)["attrs"]
    current = _number(match.group("current"))
    previous = _number(match.group("old"))
    entity = match.group("entity").casefold()
    if (current is None or previous is None or current == previous
            or attrs.get("entity_key") != entity
            or float(attrs.get("quantity", -1)) != float(current)):
        return False
    relation = str(attrs.get("relation_key") or "")
    prior = [row for row in agent.inner.neighbours(
        agent.agent, "has_dialogue_relation_evidence")
        if row != evidence and agent.s.has_node(row)
        and agent.s.node(row)["attrs"].get("entity_key") == entity
        and agent.s.node(row)["attrs"].get("relation_key") == relation]
    if not any(float(agent.s.node(row)["attrs"].get("quantity", -1))
               == float(previous) for row in prior):
        return False
    source = match.group("source")
    speaker_nodes = list(agent.inner.neighbours(message, "sent_by"))
    reporting_speaker = (agent.s.node(speaker_nodes[0])["attrs"].get("name")
                         if len(speaker_nodes) == 1 else "unknown")
    revision = agent.s.add_node("ResolvedDialogueRelationRevision", {
        "schema": "resolved_dialogue_relation_revision.v1",
        "status": "resolved_by_attributed_source_report",
        "entity_key": entity,
        "relation_key": relation,
        "previous_quantity": float(previous),
        "current_quantity": float(current),
        "reported_verifier": source.casefold(),
        "reporting_speaker": str(reporting_speaker or "unknown"),
        "source_message_id": int(message.value),
        "uncertainty": 0.35,
    })
    agent.inner.add_edge_unchecked(
        message, "records_relation_revision", revision)
    agent.inner.add_edge_unchecked(
        revision, "resolved_by_evidence", evidence)
    for old in prior:
        old_attrs = agent.s.node(old)["attrs"]
        old_status = str(old_attrs.get("status") or "unknown")
        agent.inner.set_attr(old, "status", "superseded")
        agent.inner.set_attr(old, "superseded_by_message_id", int(message.value))
        agent.inner.set_attr(old, "superseded_status", old_status)
        resolution = ("corroborated_by_resolved_correction"
                      if float(old_attrs.get("quantity", -1)) == float(current)
                      else "rejected_by_resolved_correction")
        agent.inner.set_attr(old, "revision_resolution", resolution)
        agent.inner.add_edge_unchecked(revision, "supersedes_evidence", old)
        agent.inner.add_edge_unchecked(old, "superseded_by", evidence)
    agent.inner.set_attr(evidence, "revision_status", "resolved_revision")
    agent.inner.set_attr(evidence, "revision_reported_verifier", source.casefold())
    agent.inner.set_attr(evidence, "revision_previous_quantity", float(previous))
    agent.inner.set_attr(message, "relation_revision_status", "resolved")
    agent.inner.set_attr(message, "relation_revision_reported_verifier",
                         source.casefold())
    return True


def observe_turn(agent, message, text: str, comprehension=None) -> None:
    """Record one ordinary inbound turn if the isolated experiment is enabled."""
    # Mechanical situation-model parse projection (the ordinary conversation
    # path). It translates the turn into graph tokens; all situation decisions
    # live in seeds/situation_conversation.json executed by the Rust runtime.
    try:
        policies = list(agent.s.nodes("SituationObservationPolicy"))
        if len(policies) == 1 and agent.s.node(policies[0])["attrs"].get("enabled") == 1:
            from domains import situation_conversation as _situation_conversation
            _situation_conversation.observe_turn(agent, message, text, comprehension)
    except Exception as exc:  # translation failure stays local and diagnosable
        try:
            if message is not None and agent.s.has_node(message):
                agent.inner.set_attr(
                    message, "situation_observe_error",
                    f"{type(exc).__name__}: {str(exc)[:240]}")
        except Exception:
            pass
    policies = list(agent.s.nodes("DialogueRelationLearningPolicy"))
    if (len(policies) != 1
            or agent.s.node(policies[0])["attrs"].get("enabled") != 1.0
            or not agent.s.has_node(message)
            or agent.s.node(message)["attrs"].get("from") != "interlocutor"):
        return
    attrs = agent.s.node(message)["attrs"]
    message_id = int(message.value)
    if attrs.get("dialogue_relation_observed") == 1.0:
        return
    parsed = None
    try:
        parsed = next((i for i in agent.inner.neighbours(message, "has_interpretation")
                       if agent.s.has_node(i)), None)
    except Exception:
        pass
    event = next((e for e in agent.s.nodes("EpisodicEvent")
                  if agent.s.node(e)["attrs"].get("source_message_id") == message_id), None)
    if event is None:
        return

    raw = str(text or "").strip()
    claim = classify_relation_claim(raw, agent=agent)
    try:
        from domains.persistent_conversation import capture_turn
        capture_turn(agent, message, event, raw, claim)
    except Exception as exc:  # isolated semantic projection remains fail-closed
        agent.inner.set_attr(
            message, "persistent_conversation_capture_error",
            f"{type(exc).__name__}: {str(exc)[:240]}")
    agent.inner.set_attr(message, "relation_claim_stance", claim["stance"])
    agent.inner.set_attr(message, "relation_claim_stance_marker", claim["marker"])
    agent.inner.set_attr(message, "relation_claim_alias", claim["alias"])
    agent.inner.set_attr(message, "relation_claim_alias_link_stance",
                         claim["alias_link_stance"])
    agent.inner.set_attr(message, "relation_claim_reported_source",
                         claim["reported_source"])
    agent.inner.set_attr(
        message, "relation_claim_commitment_frames_json",
        json.dumps(claim.get("commitment_frames") or [], ensure_ascii=False,
                   sort_keys=True))
    correction = _record_scoped_construction_correction(
        agent, message, claim.get("commitment_frames") or [])
    if (correction is not None
            and agent.s.node(correction)["attrs"].get("correction_alignment")
            == "unique_same_speaker_quoted_antecedent"):
        agent.inner.set_attr(message, "proposition_commitment_correction_id",
                             int(correction.value))
        try:
            from domains.persistent_conversation import project_corrected_report
            projection = project_corrected_report(agent, correction)
            agent.inner.set_attr(
                correction, "corrected_report_projection_status",
                str(projection.get("status") or "unsupported"))
            if projection.get("proposition_id") is not None:
                agent.inner.set_attr(
                    correction, "corrected_report_proposition_id",
                    int(projection["proposition_id"]))
        except (ImportError, AttributeError, TypeError, ValueError):
            # The correction record remains valid historical evidence when a
            # persistent report successor cannot be safely projected.
            agent.inner.set_attr(
                correction, "corrected_report_projection_status",
                "projection_failed_closed")
        # Once an explicit, uniquely linked same-speaker repair is recorded,
        # incidental uncertainty or vocabulary cues in the rest of the turn
        # must not divert the reply into an unrelated clarification path.
        agent.inner.set_attr(message, "relation_claim_stance", "correction")
        agent.inner.set_attr(message, "relation_claim_stance_marker",
                             "unique_same_speaker_quoted_antecedent")
    if claim.get("construction_id"):
        agent.inner.set_attr(message, "relation_claim_construction_id",
                             claim["construction_id"])
        agent.inner.set_attr(message, "relation_claim_construction_node_id",
                             claim["construction_node_id"])
        agent.inner.set_attr(message, "relation_claim_construction_teacher_source",
                             claim["construction_teacher_source"])
        agent.inner.set_attr(message, "relation_claim_construction_source_call_id",
                             claim["construction_source_call_id"])
    alias_parser_id, alias_query = _match_alias_query(raw)
    if alias_query:
        agent.inner.set_attr(message, "relation_claim_stance", "question")
        agent.inner.set_attr(message, "relation_claim_stance_marker", "alias_definition_query")
        agent.inner.set_attr(message, "relation_claim_alias",
                             alias_query.group("alias").casefold())
        agent.inner.set_attr(message, "dialogue_relation_query_kind", "alias")
        agent.inner.set_attr(message, "requested_relation_entity",
                             alias_query.group("entity").casefold())
        agent.inner.set_attr(message, "requested_relation_alias",
                             alias_query.group("alias").casefold())
        agent.inner.set_attr(message, "dialogue_relation_parser_id", alias_parser_id)
        agent.inner.add_edge_unchecked(
            agent.agent, "has_dialogue_relation_query", message)
        agent.inner.set_attr(message, "dialogue_relation_observed", 1.0)
        return

    composition_query = _COMPOSITION_QUERY.match(raw)
    if composition_query:
        demand = _number(composition_query.group("demand"))
        if demand is not None:
            agent.inner.set_attr(message, "dialogue_relation_query_kind", "composition")
            agent.inner.set_attr(message, "requested_relation_entity",
                                 composition_query.group("entity").casefold())
            agent.inner.set_attr(message, "requested_relation_alias",
                                 composition_query.group("alias").casefold())
            agent.inner.set_attr(message, "requested_relation_unit",
                                 _capacity_unit(composition_query.group("unit")))
            agent.inner.set_attr(message, "requested_relation_demand", float(demand))
            agent.inner.add_edge_unchecked(
                agent.agent, "has_dialogue_relation_query", message)
            agent.inner.set_attr(message, "dialogue_relation_observed", 1.0)
        return

    direct_query = _DIRECT_QUERY.match(raw)
    if direct_query:
        unit = _unit(direct_query.group("unit"))
        predicate = direct_query.group("predicate").casefold()
        relation = _relation_key(predicate, unit)
        agent.inner.set_attr(message, "dialogue_relation_query_kind", "direct")
        agent.inner.set_attr(message, "requested_relation_entity",
                             direct_query.group("entity").casefold())
        agent.inner.set_attr(message, "requested_relation_key", relation)
        agent.inner.add_edge_unchecked(
            agent.agent, "has_dialogue_relation_query", message)
        agent.inner.set_attr(message, "dialogue_relation_observed", 1.0)
        return

    notes_pair = _NOTES_CAPACITY_PAIR.search(raw)
    possessive_quantity = _POSSESSIVE_ALIAS_QUANTITY.search(raw)
    alias_equivalence = _ALIAS_CAPACITY_EQUIVALENCE.search(raw)
    verified_revision = _verified_revision_match(raw)
    alias_count = _COORDINATED_ALIAS_COUNT.search(raw)
    coordinated_candidate = _COORDINATED_SLEEP_CAPACITY.search(raw)
    alias_cue_candidate = _ALIAS_CUE.search(raw)
    quantity = _QUANTITY.search(raw)
    # A coordinated utterance has richer evidence than its first quantity;
    # preserve every explicitly linked example instead of truncating at Kora.
    if (coordinated_candidate and
            (coordinated_candidate.group("tail").strip()
             or alias_cue_candidate)):
        quantity = None
    if notes_pair:
        items = [(notes_pair.group("first"), notes_pair.group("first_n")),
                 (notes_pair.group("second"), notes_pair.group("second_n"))]
        linked = _pending_example_mapping(
            agent, raw, {str(entity).casefold() for entity, _ in items})
        # A single reply may offer several alternative examples. Bind one
        # candidate to the open request; retain the other reported quantities
        # without multiplying one conversational source into duplicate rules.
        linked_entity = str(items[0][0]).casefold() if linked else ""
        evidence_rows = []
        for entity, amount_surface in items:
            amount = _number(amount_surface)
            if amount is None:
                continue
            is_linked = bool(linked and str(entity).casefold() == linked_entity)
            evidence_rows.append({
                "entity": str(entity).casefold(), "amount": amount,
                "unit": "guest", "relation": "capacity:guest",
                "alias": linked["alias"] if is_linked else "",
                "kind": "paired_example" if is_linked else "quantity_fact",
                "parser_id": "notes_capacity_pair_reply_to_example_request_v1",
                "predicate": "reported_sleeping_capacity",
                "uncertainty": 0.55,
                "provenance": "reported_notes_with_explicit_reply_to_alias_example_request",
                "inference_basis": "reply_to_relation_example_request" if is_linked else "",
                "claim_stance": claim["stance"],
                "alias_link_stance": "assertion" if is_linked else claim["alias_link_stance"],
                "reported_source": "the notes",
            })
    elif alias_count:
        alias_surface = _unit(alias_count.group("alias"))
        link_stance = claim["alias_link_stance"]
        alias = (alias_surface if link_stance == "assertion" else "")
        items = [(alias_count.group("entity"), alias_count.group("number"))]
        items.extend((match.group("entity"), match.group("number"))
                     for match in re.finditer(
                         rf"(?:,\s*(?:and\s+)?)(?P<entity>[A-Z][a-z0-9_-]*)['’]s\s+"
                         rf"(?P<number>{_NUMBER_SURFACE})\b",
                         alias_count.group("tail"), re.I))
        evidence_rows = [{
            "entity": entity.casefold(), "amount": amount, "unit": alias_surface,
            "relation": f"count:{alias_surface}", "alias": alias,
            "kind": "paired_example",
            "parser_id": "coordinated_possessive_alias_count_v1",
            "predicate": "possessive_count_ellipsis",
            "uncertainty": 0.65,
            "provenance": "parsed_attributed_alias_count_statement",
            "inference_basis": "explicit_how_many_alias_each_entity_has_frame",
            "claim_stance": claim["stance"],
            "alias_link_stance": link_stance,
            "reported_source": claim["reported_source"],
        } for entity, surface in items if (amount := _number(surface)) is not None]
    elif possessive_quantity:
        amount = _number(possessive_quantity.group("amount"))
        if amount is None:
            return
        entity = possessive_quantity.group("entity").casefold()
        alias = possessive_quantity.group("alias").casefold()
        predicate_surface = possessive_quantity.group("predicate").casefold()
        predicate = (predicate_surface if predicate_surface == "is"
                     else predicate_surface.rstrip("s"))
        unit = _unit(possessive_quantity.group("unit"))
        relation = (f"capacity:{_capacity_unit(unit)}"
                    if predicate_surface == "is" and _capacity_unit(unit) == "guest"
                    else _relation_key(predicate, unit))
        if relation.startswith("capacity:"):
            unit = relation.split(":", 1)[1]
        if claim["alias_link_stance"] != "assertion":
            alias = ""
        evidence_rows = [{
            "entity": entity, "amount": amount, "unit": unit,
            "relation": relation, "alias": alias,
            "kind": "paired_example" if alias else "quantity_fact",
            "parser_id": "possessive_alias_quantity_v1",
            "predicate": possessive_quantity.group("predicate"),
            "uncertainty": 0.6,
            "provenance": "parsed_attributed_possessive_alias_quantity",
            "inference_basis": "explicit_possessive_alias_quantity_clause",
            "claim_stance": claim["stance"],
            "alias_link_stance": claim["alias_link_stance"],
            "reported_source": claim["reported_source"],
        }]
    elif alias_equivalence:
        alias_value = _number(alias_equivalence.group("alias_value"))
        amount = _number(alias_equivalence.group("amount"))
        # An explicit equivalence only grounds a quantity when both sides
        # agree; otherwise retain the utterance without teaching a relation.
        if amount is None or amount != alias_value:
            return
        entity = alias_equivalence.group("entity").casefold()
        unit = _capacity_unit(alias_equivalence.group("unit"))
        relation = f"capacity:{unit}"
        alias = alias_equivalence.group("alias").casefold()
        if claim["alias_link_stance"] != "assertion":
            alias = ""
        evidence_rows = [{
            "entity": entity, "amount": amount, "unit": unit,
            "relation": relation, "alias": alias,
            "kind": ("quantity_fact" if verified_revision else "paired_example"),
            "parser_id": "entity_possessive_alias_equivalence_v1",
            "predicate": "explicit_alias_capacity_equivalence",
            "uncertainty": 0.5,
            "provenance": "parsed_explicit_attributed_equivalence",
            "inference_basis": "",
            "claim_stance": claim["stance"],
            "alias_link_stance": claim["alias_link_stance"],
            "reported_source": claim["reported_source"],
        }]
    elif quantity:
        amount = _number(quantity.group("number"))
        if amount is None:
            return
        entity = quantity.group("entity").casefold()
        predicate = quantity.group("predicate").casefold().rstrip("s")
        unit = _unit(quantity.group("unit"))
        relation = _relation_key(predicate, unit)
        if relation.startswith("capacity:"):
            unit = relation.split(":", 1)[1]
        alias_match = _ALIAS.search(raw)
        alias = alias_match.group("alias").casefold() if alias_match else ""
        link_stance = claim["alias_link_stance"]
        if link_stance != "assertion":
            alias = ""
        kind = ("quantity_fact" if verified_revision else
                ("paired_example" if alias else "quantity_fact"))
        evidence_rows = [{
            "entity": entity, "amount": amount, "unit": unit,
            "relation": relation, "alias": alias, "kind": kind,
            "parser_id": "quantity_entity_predicate_v1",
            "predicate": quantity.group("predicate"),
            "uncertainty": 0.5,
            "provenance": "parsed_attributed_statement",
            "inference_basis": "",
            "claim_stance": claim["stance"],
            "alias_link_stance": link_stance,
            "reported_source": claim["reported_source"],
        }]
    else:
        evidence_rows = []
        coordinated = _COORDINATED_SLEEP_CAPACITY.search(raw)
        alias_cue = _ALIAS_CUE.search(raw)
        if (coordinated and
                (coordinated.group("tail").strip() or alias_cue)):
            alias = (str(alias_cue.group("alias") or alias_cue.group("alias2")
                     or alias_cue.group("alias3") or alias_cue.group("alias4")
                     or "").casefold()
                     if alias_cue and claim["alias_link_stance"] == "assertion"
                     else "")
            items = [(coordinated.group("entity"), coordinated.group("number"))]
            items.extend((match.group("entity"), match.group("number"))
                         for match in _COORDINATED_ITEM.finditer(
                             coordinated.group("tail")))
            for item_entity, item_amount in items:
                amount = _number(item_amount)
                if amount is not None:
                    evidence_rows.append({
                        "entity": item_entity.casefold(), "amount": amount,
                        "unit": "guest", "relation": "capacity:guest",
                        "alias": alias,
                        "kind": "paired_example" if alias else "quantity_fact",
                        "parser_id": "coordinated_elliptical_sleeping_capacity_v1",
                        "predicate": coordinated.group("predicate"),
                        "uncertainty": 0.65,
                        "provenance": ("parsed_coordinated_statement_with_implicit_occupant_unit"
                                       if alias else "parsed_coordinated_quantity_without_alias"),
                        "inference_basis": "sleeping_capacity_predicate_implies_occupant_count",
                        "claim_stance": "assertion",
                        "alias_link_stance": claim["alias_link_stance"],
                        "reported_source": claim["reported_source"],
                    })
        if not evidence_rows:
            elliptical = _ELLIPTICAL_CAPACITY.search(raw)
            if elliptical:
                context_frame = _contextual_capacity(agent)
                amount = _number(elliptical.group("number"))
                if context_frame and amount is not None:
                    evidence_rows.append({
                        "entity": elliptical.group("entity").casefold(),
                        "amount": amount, "unit": context_frame["unit"],
                        "relation": context_frame["relation_key"],
                        "alias": context_frame["alias"],
                        "kind": "paired_example",
                        "parser_id": "elliptical_comparative_capacity_v1",
                        "predicate": "comparative_capacity_at_number",
                        "uncertainty": 0.65,
                        "provenance": "parsed_elliptical_attributed_statement",
                        "inference_basis": "unique_prior_attributed_capacity_frame",
                        "claim_stance": claim["stance"],
                        "alias_link_stance": claim["stance"],
                        "reported_source": claim["reported_source"],
                    })
        if not evidence_rows:
            unitless = _UNITLESS_SLEEP.search(raw)
            if unitless:
                context_frame = _contextual_capacity(
                    agent, entity=unitless.group("entity"))
                amount = _number(unitless.group("number"))
                if context_frame and amount is not None:
                    evidence_rows.append({
                        "entity": unitless.group("entity").casefold(),
                        "amount": amount, "unit": context_frame["unit"],
                        "relation": context_frame["relation_key"],
                        "alias": context_frame["alias"],
                        "kind": "paired_example",
                        "parser_id": "unitless_sleep_capacity_with_prior_frame_v1",
                        "predicate": "sleeping_capacity_ellipsis",
                        "uncertainty": 0.65,
                        "provenance": "parsed_elliptical_attributed_statement",
                        "inference_basis": "unique_same_entity_prior_capacity_frame",
                        "claim_stance": claim["stance"],
                        "alias_link_stance": claim["stance"],
                        "reported_source": claim["reported_source"],
                    })
        if not evidence_rows:
            unitless = _UNITLESS_SLEEP.search(raw)
            if unitless:
                amount = _number(unitless.group("number"))
                if amount is not None:
                    evidence_rows.append({
                        "entity": unitless.group("entity").casefold(),
                        "amount": amount, "unit": "guest",
                        "relation": "capacity:guest", "alias": "",
                        "kind": "quantity_fact",
                        "parser_id": "unitless_sleep_capacity_fact_v1",
                        "predicate": "sleeping_capacity_predicate",
                        "uncertainty": 0.65,
                        "provenance": "parsed_attributed_sleep_capacity_without_unit",
                        "inference_basis": "sleeping_capacity_predicate_implies_occupant_count",
                        "claim_stance": claim["stance"],
                        "alias_link_stance": claim["stance"],
                        "reported_source": claim["reported_source"],
                    })
        if not evidence_rows:
            return

    # A resolved correction contains two distinct kinds of information: the
    # new quantity and the still-valid alias relation. Keep both graph nodes
    # so value revision does not erase lexical evidence.
    if verified_revision:
        correction_links = []
        for row in evidence_rows:
            if row["kind"] == "quantity_fact" and row["alias"]:
                correction_links.append({
                    **row,
                    "kind": "paired_example",
                    "parser_id": f"{row['parser_id']}_resolved_alias_link",
                    "provenance": "explicit_alias_link_in_verified_correction",
                    "inference_basis": "resolved_correction_preserves_alias_relation",
                })
        evidence_rows.extend(correction_links)

    created_evidence = []
    for row in evidence_rows:
        evidence = _add_relation_evidence(
            agent, message, event, parsed, comprehension,
            entity=row["entity"], amount=row["amount"], unit=row["unit"],
            relation=row["relation"], alias=row["alias"], kind=row["kind"],
            parser_id=row["parser_id"], predicate_surface=row["predicate"],
            uncertainty=row["uncertainty"], provenance_kind=row["provenance"],
            inference_basis=row["inference_basis"],
            claim_stance=row["claim_stance"],
            alias_link_stance=row["alias_link_stance"],
            reported_source=row["reported_source"],
            commitment_construction_id=claim.get("construction_id", ""),
            commitment_construction_node_id=claim.get("construction_node_id", ""),
            commitment_construction_source=claim.get("construction_teacher_source", ""),
            commitment_construction_source_call_id=claim.get(
                "construction_source_call_id", ""),
        )
        if (claim["stance"] == "correction" and verified_revision
                and row["kind"] == "quantity_fact"):
            _resolve_verified_revision(agent, message, evidence, raw)
        if evidence is not None:
            created_evidence.append(evidence)
    agent.inner.set_attr(message, "dialogue_relation_observed", 1.0)


def release_selected_answer(agent, message):
    """Render only a unique answer plan selected by the native graph rules."""
    try:
        from domains.persistent_conversation import release_selected_answer as _release_persistent
        persistent_reply = _release_persistent(agent, message)
    except Exception as exc:  # preserve an isolated trace for failed bridge paths
        agent.inner.set_attr(
            message, "persistent_conversation_query_error",
            f"{type(exc).__name__}: {str(exc)[:240]}")
        persistent_reply = None
    if persistent_reply is not None:
        return persistent_reply
    plans = [p for p in agent.inner.neighbours(message, "has_dialogue_relation_answer")
             if agent.s.has_node(p)
             and agent.s.node(p)["attrs"].get("status") == "selected"]
    if len(plans) != 1:
        return None
    plan = plans[0]
    evidence = list(agent.inner.neighbours(plan, "based_on_relation_evidence"))
    if len(evidence) != 1:
        return None
    pa = agent.s.node(plan)["attrs"]
    ea = agent.s.node(evidence[0])["attrs"]
    basis = pa.get("answer_basis")
    if basis == "composed_learned_capacity":
        mappings = list(agent.inner.neighbours(plan, "uses_relation_mapping"))
        if len(mappings) != 1:
            return None
        ma = agent.s.node(mappings[0])["attrs"]
        demand = float(pa.get("demand_quantity", -1))
        capacity = float(pa.get("capacity_quantity", -1))
        difference = float(pa.get("difference", -1))
        outcome = pa.get("outcome")
        if (ma.get("status") != "supported"
                or ma.get("relation_key") != ea.get("relation_key")
                or ea.get("quantity") != capacity
                or ea.get("entity_key") != pa.get("entity_key")
                or pa.get("relation_key") != ma.get("relation_key")
                or pa.get("alias") != ma.get("alias")
                or not list(agent.inner.neighbours(evidence[0], "from_message"))):
            return None
        if outcome == "shortage" and demand > capacity and difference == demand - capacity:
            surface = f"Short by {int(difference)} {ea.get('unit', 'item')}{'' if difference == 1 else 's'}."
        elif outcome == "exact_fit" and demand == capacity and difference == 0:
            surface = "It fits exactly."
        elif outcome == "spare_capacity" and capacity > demand and difference == capacity - demand:
            surface = f"There is room for {int(difference)} more {ea.get('unit', 'item')}{'' if difference == 1 else 's'}."
        else:
            return None
        agent.inner.set_attr(message, "communication_route", "replayed_dialogue_relation_graph")
        agent.inner.set_attr(message, "dialogue_relation_answer_plan_id", int(plan.value))
        agent._form_reply_intent_for_text("answer", surface)
        return agent._finish_turn_reply(message, surface, source="agent")
    if (pa.get("quantity") != ea.get("quantity")
            or pa.get("relation_key") != ea.get("relation_key")
            or not list(agent.inner.neighbours(evidence[0], "from_message"))):
        return None
    quantity = int(float(pa["quantity"]))
    unit = str(pa.get("unit") or "items")
    surface = f"{quantity} {unit}{'' if quantity == 1 else 's'}."
    agent.inner.set_attr(message, "communication_route", "replayed_dialogue_relation_graph")
    agent.inner.set_attr(message, "dialogue_relation_answer_plan_id", int(plan.value))
    agent._form_reply_intent_for_text("answer", surface)
    return agent._finish_turn_reply(message, surface, source="agent")


def release_provisional_learning_acknowledgement(agent, message):
    """Ask for discriminating evidence when an enabled learner parsed a claim."""
    policies = list(agent.s.nodes("DialogueRelationLearningPolicy"))
    if (len(policies) != 1
            or agent.s.node(policies[0])["attrs"].get("enabled") != 1.0):
        return None
    current = []
    for evidence in agent.inner.neighbours(agent.agent,
                                           "has_dialogue_relation_evidence"):
        if not agent.s.has_node(evidence):
            continue
        if message in list(agent.inner.neighbours(evidence, "from_message")):
            current.append(evidence)
    if not current:
        return None
    frames = {(agent.s.node(e)["attrs"].get("alias"),
               agent.s.node(e)["attrs"].get("relation_key")) for e in current}
    frames.discard(("", ""))
    if len(frames) != 1:
        return None
    alias, relation = next(iter(frames))
    if not alias or not relation:
        return None
    if any(agent.s.node(e)["attrs"].get("status") == "disputed"
           for e in current):
        surface = (
            f"I have conflicting attributed notes about '{alias}'. I can't "
            "settle them from these claims alone; can we check the source?"
        )
        basis = "conflicting_attributed_evidence_requires_check"
    else:
        mappings = [m for m in agent.inner.neighbours(
            agent.agent, "has_dialogue_relation_mapping")
            if agent.s.has_node(m)
            and agent.s.node(m)["attrs"].get("status") == "supported"
            and agent.s.node(m)["attrs"].get("alias") == alias
            and agent.s.node(m)["attrs"].get("relation_key") == relation]
        if mappings:
            return None
        distinct_examples = {
            (agent.s.node(e)["attrs"].get("entity_key"),
             agent.s.node(e)["attrs"].get("source_message_id"))
            for e in current
        }
        relation_label = ("sleeping capacity" if relation.startswith("capacity:")
                          else f"count of {relation.split(':', 1)[-1]}s")
        surface = (
            f"I've recorded provisional attributed notes about '{alias}' and "
            f"{relation_label} from {len(distinct_examples)} example(s). "
            "Could you give me another example with a different item?"
        )
        basis = "provisional_relation_needs_independent_example"
    plan = agent.s.add_node("DialogueRelationLearningReplyPlan", {
        "schema": "dialogue_relation_learning_reply.v1",
        "status": "selected",
        "basis": basis,
        "alias": alias,
        "relation_key": relation,
        "evidence_count": len(current),
        "uncertainty": max(float(agent.s.node(e)["attrs"].get("uncertainty") or 0.0)
                            for e in current),
        "source_message_id": int(message.value),
    })
    agent.inner.add_edge_unchecked(
        message, "has_dialogue_relation_learning_reply", plan)
    for evidence in current:
        agent.inner.add_edge_unchecked(plan, "based_on_relation_evidence", evidence)
    agent.inner.set_attr(message, "communication_route",
                         "provisional_dialogue_relation_learning_ack")
    agent.inner.set_attr(message, "dialogue_relation_learning_reply_plan_id",
                         int(plan.value))
    agent._form_reply_intent_for_text("inform", surface)
    return agent._finish_turn_reply(message, surface, source="agent")


def release_relation_claim_clarification(agent, message):
    """Ask for grounded clarification instead of treating mentions as claims."""
    policies = list(agent.s.nodes("DialogueRelationLearningPolicy"))
    if (len(policies) != 1
            or agent.s.node(policies[0])["attrs"].get("enabled") != 1.0
            or not agent.s.has_node(message)):
        return None
    attrs = agent.s.node(message)["attrs"]
    correction_id = attrs.get("proposition_commitment_correction_id")
    correction = next((node for node in agent.s.nodes(
        "PropositionCommitmentCorrection")
        if correction_id is not None and int(node.value) == int(correction_id)), None)
    if correction is None:
        linked = [node for node in agent.s.nodes("PropositionCommitmentCorrection")
                  if agent.s.node(node)["attrs"].get("status") == "applied"
                  and agent.s.node(node)["attrs"].get("source_message_id")
                  == int(message.value)]
        correction = linked[0] if len(linked) == 1 else None
    if correction is not None:
        correction_attrs = agent.s.node(correction)["attrs"]
        old = str(correction_attrs.get("superseded_proposition") or "").strip()
        revised = str(correction_attrs.get("corrected_proposition") or "").strip()
        if old and revised:
            if correction_attrs.get("correction_alignment") == \
                    "unique_same_speaker_quoted_antecedent":
                surface = (f"I linked your correction to the earlier statement “{old}” "
                           f"and recorded the revised claim “{revised}”. The earlier "
                           "statement remains in the conversation; I have not verified "
                           "either version independently.")
            else:
                surface = (f"Correction recorded: the same speaker revised their "
                           f"earlier claim to “{revised}”. The earlier statement remains "
                           "in the history; I have not independently verified the revision.")
            plan = agent.s.add_node("DialogueRelationClarificationPlan", {
                "schema": "dialogue_relation_clarification.v1",
                "status": "selected", "claim_stance": "correction",
                "alias": "", "source_message_id": int(message.value),
                "reported_source": "speaker",
                "clarification_basis": "unique_same_speaker_quoted_antecedent",
                "clarification_kind": "correction_acknowledgement",
                "correction_id": int(correction.value),
            })
            agent.inner.add_edge_unchecked(
                message, "has_relation_claim_clarification", plan)
            agent.inner.add_edge_unchecked(
                plan, "based_on_proposition_correction", correction)
            agent.inner.set_attr(message, "communication_route",
                                 "proposition_commitment_clarification")
            agent.inner.set_attr(message, "relation_claim_clarification_plan_id",
                                 int(plan.value))
            agent._form_reply_intent_for_text("inform", surface)
            return agent._finish_turn_reply(message, surface, source="agent")
    overall_stance = str(attrs.get("relation_claim_stance") or "")
    link_stance = str(attrs.get("relation_claim_alias_link_stance") or "")
    stance = (link_stance if link_stance and link_stance != "assertion"
              else overall_stance)
    alias = str(attrs.get("relation_claim_alias") or "").strip()
    continued_from = None
    continued_evidence = []
    continued_pause = False
    current_text = str(attrs.get("text") or "")
    current_evidence = [evidence for evidence in agent.inner.neighbours(
        agent.agent, "has_dialogue_relation_evidence")
        if agent.s.has_node(evidence)
        and message in list(agent.inner.neighbours(evidence, "from_message"))]
    current_capacity_facts = [evidence for evidence in current_evidence
                              if agent.s.node(evidence)["attrs"].get(
                                  "evidence_kind") == "quantity_fact"
                              and str(agent.s.node(evidence)["attrs"].get(
                                  "relation_key") or "").startswith("capacity:")]
    if not alias:
        inbound = sorted(
            (node for node in agent.s.nodes("Message")
             if agent.s.node(node)["attrs"].get("from") == "interlocutor"
             and int(node.value) < int(message.value)),
            key=lambda node: int(node.value), reverse=True)
        recent_ids = {int(node.value) for node in inbound[:4]}
        prior_plans = [
            plan for plan in agent.s.nodes("DialogueRelationClarificationPlan")
            if int(agent.s.node(plan)["attrs"].get("source_message_id", -1))
            in recent_ids
            and agent.s.node(plan)["attrs"].get("clarification_kind")
            == "useful_nonanswer"
            and agent.s.node(plan)["attrs"].get("alias")]
        if prior_plans:
            continued_from = max(
                prior_plans, key=lambda plan: int(
                    agent.s.node(plan)["attrs"].get("source_message_id", -1)))
            prior_attrs = agent.s.node(continued_from)["attrs"]
            alias = str(prior_attrs.get("alias") or "").strip()
            if any(agent.s.has_node(mapping)
                   and agent.s.node(mapping)["attrs"].get("alias") == alias
                   and agent.s.node(mapping)["attrs"].get("status") == "supported"
                   for mapping in agent.inner.neighbours(
                       agent.agent, "has_dialogue_relation_mapping")):
                alias = ""
                continued_from = None
            else:
                alias_surface_mentioned = bool(re.search(
                    rf"\b{re.escape(alias)}s?\b", current_text, re.I))
                is_followup = bool(_RELATION_CLARIFICATION_FOLLOWUP.search(
                    current_text))
                continued_pause = bool(_RELATION_TOPIC_PAUSE.search(current_text))
                if (is_followup or continued_pause or alias_surface_mentioned
                        or current_capacity_facts):
                    stance = "question"
                    continued_evidence = list(agent.inner.neighbours(
                        continued_from, "based_on_relation_evidence"))
                    agent.inner.set_attr(message, "relation_context_alias", alias)
                else:
                    alias = ""
                    continued_from = None
    has_construction_or_applied_correction = bool(
        attrs.get("relation_claim_construction_id")
        or (stance == "correction"
            and attrs.get("proposition_commitment_correction_id")))
    try:
        observed_frames = json.loads(attrs.get(
            "relation_claim_commitment_frames_json") or "[]")
    except (TypeError, json.JSONDecodeError):
        observed_frames = []
    has_attributed_report_frame = (
        stance == "reported_speech"
        and any(frame.get("kind") == "reported_speech"
                and str(frame.get("source") or "").strip()
                for frame in observed_frames)
        and any(frame.get("kind") == "assertion"
                and str(frame.get("surface") or "").strip()
                for frame in observed_frames))
    has_supported_commitment_scope = (
        stance in {"uncertainty", "belief", "denial", "negated_attitude", "cessation",
                   "reported_speech", "correction"}
        and (has_construction_or_applied_correction
             or has_attributed_report_frame))
    if not alias and has_supported_commitment_scope:
        try:
            frames = json.loads(attrs.get(
                "relation_claim_commitment_frames_json") or "[]")
        except (TypeError, json.JSONDecodeError):
            frames = []
        commitment = next((frame for frame in frames
                           if frame.get("kind") == "learned_commitment"), None)
        commitment_source = str(commitment.get("source") or "") if commitment else ""
        is_named_participant = commitment_source.casefold() not in {
            "", "speaker", "i", "we", "you", "they"}
        is_plural_group = commitment_source.casefold() == "we"
        child = next((frame for frame in frames
                      if frame.get("kind") == "assertion"), None)
        proposition = str(child.get("surface") or "the embedded claim").strip()
        proposition = proposition.rstrip(" .!?;,")
        if stance == "correction":
            correction_id = attrs.get("proposition_commitment_correction_id")
            correction_node = next((node for node in agent.s.nodes(
                "PropositionCommitmentCorrection")
                if correction_id is not None
                and int(node.value) == int(correction_id)), None)
            if correction_node is not None:
                correction_attrs = agent.s.node(correction_node)["attrs"]
                corrected_proposition = str(
                    correction_attrs.get("corrected_proposition") or "").strip()
                if corrected_proposition:
                    surface = (
                        "Correction recorded: the same speaker revised their "
                        f"earlier {correction_attrs.get('previous_commitment') or 'claim'} "
                        f"to “{corrected_proposition}”. The earlier statement remains "
                        "in the history; I have not independently verified the revision.")
                else:
                    rendered, _ = _render_commitment_frames(frames)
                    surface = (
                        f"Correction recorded: {rendered.rstrip(' .')}. "
                        "I kept the earlier statement as historical evidence and use this revised reading now.")
                basis = "explicit_same_speaker_scope_correction_applied"
                source = "speaker"
            else:
                if commitment:
                    rendered, _ = _render_commitment_frames(frames)
                    attribution = (
                        " This records an attributed view, not independent confirmation."
                        if commitment.get("commitment") == "belief" else "")
                    surface = (
                        f"I read that as {rendered.rstrip(' .')}.{attribution} "
                        "I can't match it to an earlier statement from this speaker. "
                        "Which earlier claim should I revise?")
                else:
                    surface = (
                        "I see a possible correction, but I can't match it to an earlier "
                        "statement from this speaker. Which earlier claim should I revise?")
                basis = "correction_target_or_speaker_unresolved"
                source = "speaker"
        elif commitment and stance == "reported_speech":
            reporters = [frame for frame in frames
                         if frame.get("kind") == "reported_speech"]
            source = str(reporters[0].get("source") if reporters
                         else attrs.get("relation_claim_reported_source") or "speaker")
            rendered, proposition = _render_commitment_frames(frames)
            surface = rendered.rstrip(" .") + ". Is that the intended layered reading?"
            basis = "released_nested_report_and_participant_scope"
        elif stance == "reported_speech" and has_attributed_report_frame:
            reporter = next(frame for frame in frames
                            if frame.get("kind") == "reported_speech")
            reported_proposition = next(frame for frame in frames
                                        if frame.get("kind") == "assertion")
            source = str(reporter["source"])
            proposition = str(reported_proposition["surface"]).strip().rstrip(
                " .!?;, ")
            surface = (
                f"You report that {source} says “{proposition}”. "
                "I have not independently verified that claim. "
                "Should I treat it as attributed evidence?")
            basis = "reported_source_claim_preserved_without_independent_verification"
        elif commitment and is_named_participant:
            source = str(commitment["source"])
            semantic_effect = commitment.get("semantic_effect") or {}
            nested_commitments = [frame for frame in frames
                                  if frame.get("kind") == "learned_commitment"]
            if stance == "negated_attitude" and commitment.get("commitment") == "belief":
                surface = (
                    f"The conversation records {source} as not believing that "
                    f"{proposition}. That does not mean {source} believes the "
                    "opposite; the underlying claim remains unverified. Is that right?")
                basis = "released_negated_participant_belief_scope"
            elif stance == "negated_attitude":
                surface = (
                    f"The conversation records a negated {commitment.get('commitment')} "
                    f"attitude from {source} toward {proposition}. This does not "
                    "establish the opposite attitude or the underlying claim.")
                basis = "released_negated_participant_attitude_scope"
            elif stance in {"uncertainty", "belief", "denial"} \
                    and len(nested_commitments) > 1:
                rendered, _ = _render_commitment_frames(frames)
                surface = (
                    f"I read this as {rendered.rstrip(' .')}. This preserves "
                    "the nested attitude scope; none of these attributed views "
                    "independently establishes the underlying claim. Is that "
                    "the intended reading?")
                basis = f"released_nested_{stance}_scope"
            elif stance == "cessation":
                surface = (
                    f"{source}'s earlier doubt that {proposition} has ceased; "
                    "the replacement attitude is unspecified, so I won't infer "
                    "that the proposition is true.")
                basis = "released_cessation_scope_with_unresolved_replacement"
            elif stance == "uncertainty" and semantic_effect.get("operator") == "cannot_confirm":
                temporal = " yet" if semantic_effect.get("temporal") == "not_yet" else ""
                surface = (
                    f"{source} cannot{temporal} confirm that {proposition}; "
                    "its truth remains open.")
                basis = "released_participant_bound_confirmation_scope"
            elif stance == "uncertainty":
                strength = semantic_effect.get("strength")
                frequency = semantic_effect.get("frequency")
                intensifier = {"high": "seriously ", "low": "slightly "}.get(
                    strength, "")
                frequency_surface = "sometimes " if frequency == "sometimes" else ""
                surface = (
                    f"I read this as {source} {frequency_surface}{intensifier}"
                    f"doubting that {proposition}; "
                    "that doesn't establish the opposite claim. Is that the intended reading?")
                basis = "released_participant_bound_uncertainty_scope"
            elif stance == "belief":
                surface = (
                    f"I read this as {source} believing that {proposition}; "
                    "that records the holder's view, not independent confirmation. Is that right?")
                basis = "released_participant_bound_belief_scope"
            else:
                surface = (
                    f"I read this as {source} denying that {proposition}. "
                    "What evidence supports that denial?")
                basis = "released_participant_bound_denial_scope"
        elif commitment and is_plural_group:
            source = "the group"
            semantic_effect = commitment.get("semantic_effect") or {}
            if stance == "cessation":
                surface = (
                    f"The group's earlier doubt that {proposition} has ceased; "
                    "its replacement attitude is unspecified.")
                basis = "released_cessation_scope_with_unresolved_replacement"
            elif stance == "uncertainty" and semantic_effect.get("operator") == "cannot_confirm":
                temporal = " yet" if semantic_effect.get("temporal") == "not_yet" else ""
                surface = (
                    f"The group cannot{temporal} confirm that {proposition}; "
                    "its truth remains open.")
                basis = "released_participant_bound_confirmation_scope"
            elif stance == "uncertainty":
                strength = semantic_effect.get("strength")
                frequency = semantic_effect.get("frequency")
                intensifier = {"high": "seriously ", "low": "slightly "}.get(
                    strength, "")
                frequency_surface = "sometimes " if frequency == "sometimes" else ""
                surface = (
                    f"I read this as the group {frequency_surface}{intensifier}"
                    f"doubting that {proposition}; "
                    "that doesn't establish the opposite claim. Is that right?")
                basis = "learned_uncertain_proposition_scope_needs_evidence"
            elif stance == "belief":
                surface = (
                    f"I read this as the group believing that {proposition}; "
                    "that records the group's view, not independent confirmation. Is that right?")
                basis = "released_speaker_belief_scope"
            else:
                surface = (
                    f"I read this as the group denying that {proposition}. "
                    "What evidence supports that denial?")
                basis = "learned_denial_scope_needs_attribution_or_evidence"
        else:
            source = str(attrs.get("relation_claim_reported_source") or "speaker")
            if stance == "uncertainty":
                surface = (
                    f"I understand this as uncertainty about: “{current_text[:240].strip()}”. "
                    "That doesn't establish the opposite claim. What evidence should I consider?")
                basis = "learned_uncertain_proposition_scope_needs_evidence"
            elif stance == "belief":
                surface = (
                    f"I understand that you believe: “{current_text[:240].strip()}”. "
                    "I will keep that as your view rather than independent confirmation. Is that right?")
                basis = "released_speaker_belief_scope"
            else:
                surface = (
                    f"I understand that as a denial attributed to {source}: “{current_text[:240].strip()}”. "
                    "What evidence or source supports ruling out the claim?")
                basis = "learned_denial_scope_needs_attribution_or_evidence"
        plan = agent.s.add_node("DialogueRelationClarificationPlan", {
            "schema": "dialogue_relation_clarification.v1",
            "status": "selected",
            "claim_stance": stance,
            "alias": "",
            "source_message_id": int(message.value),
            "reported_source": source,
            "clarification_basis": basis,
            "clarification_kind": (
                "correction_acknowledgement" if stance == "correction"
                and attrs.get("proposition_commitment_correction_id")
                else
                "scope_restatement"
                if commitment and is_named_participant
                else "useful_nonanswer"),
            "construction_id": attrs.get("relation_claim_construction_id"),
            "commitment_frames_json": json.dumps(
                frames, ensure_ascii=False, sort_keys=True),
        })
        agent.inner.add_edge_unchecked(
            message, "has_relation_claim_clarification", plan)
        agent.inner.set_attr(message, "communication_route",
                             "proposition_commitment_clarification")
        agent.inner.set_attr(message, "relation_claim_clarification_plan_id",
                             int(plan.value))
        agent._form_reply_intent_for_text("ask", surface)
        return agent._finish_turn_reply(message, surface, source="agent")
    if not alias or stance not in {
            "question", "denial", "uncertainty", "belief", "cessation", "hypothesis",
            "reported_speech", "correction"}:
        return None
    resolved_revision = attrs.get("relation_revision_status") == "resolved"
    candidate_evidence = list(current_evidence)
    candidate_facts = [evidence for evidence in candidate_evidence
                       if agent.s.node(evidence)["attrs"].get("evidence_kind")
                       == "quantity_fact"]
    if continued_evidence:
        candidate_evidence = list(dict.fromkeys([
            *[evidence for evidence in continued_evidence
              if agent.s.has_node(evidence)], *candidate_evidence]))
        candidate_facts = [evidence for evidence in candidate_evidence
                           if agent.s.node(evidence)["attrs"].get("evidence_kind")
                           == "quantity_fact"]
    clarification_basis = "stance_without_grounded_candidate"
    if continued_pause:
        surface = (f"Understood. I'll leave '{alias}' unconfirmed and use the "
                   "explicit quantities for now.")
        kind = "useful_nonanswer"
        clarification_basis = "interlocutor_requested_relation_topic_pause"
    elif continued_from is not None and current_capacity_facts:
        facts = [agent.s.node(evidence)["attrs"]
                 for evidence in current_capacity_facts[:3]]
        reported = "; ".join(
            f"{str(fact.get('entity_key') or 'that item').title()} has "
            f"{int(float(fact.get('quantity') or 0))} "
            f"{str(fact.get('unit') or 'items')}"
            f"{'' if int(float(fact.get('quantity') or 0)) == 1 else 's'}"
            for fact in facts)
        surface = (
            f"That gives me {reported} for planning, though the notes don't "
            f"say how much room the gear needs. I still can't tell whether "
            f"'{alias}' means sleeping capacity. Could you confirm it with a "
            "separate example from another item?")
        kind = "useful_nonanswer"
        clarification_basis = "answer_capacity_followup_preserve_unresolved_alias"
    elif continued_from is not None and candidate_facts:
        fact = agent.s.node(candidate_facts[0])["attrs"]
        entity = str(fact.get("entity_key") or "that item").title()
        quantity = int(float(fact.get("quantity") or 0))
        unit = str(fact.get("unit") or "items")
        unit_surface = (unit if quantity == 1 or unit.endswith("s") else unit + "s")
        relation = str(fact.get("relation_key") or "")
        relation_label = ("sleeping capacity" if relation.startswith("capacity:")
                          else f"a count of {unit}s")
        surface = (
            f"I was checking whether '{alias}' is the group's term for "
            f"{relation_label}. The note gives {entity} as {quantity} "
            f"{unit_surface}, but that doesn't confirm the word's meaning. "
            "Can you confirm it or give a separate example with another item?")
        kind = "useful_nonanswer"
        clarification_basis = "followup_to_unresolved_relation_question"
    elif resolved_revision:
        verifier = str(attrs.get("relation_revision_reported_verifier") or
                       "the named source")
        surface = (f"I've recorded the correction attributed to {verifier} and "
                   f"linked it to the earlier '{alias}' claim.")
        kind = "resolved_revision_acknowledgement"
    elif stance == "denial":
        surface = (f"I won't treat '{alias}' as having a settled meaning from that denial. "
                   "Has anyone used it explicitly, or should we leave it open?")
        kind = "useful_nonanswer"
    elif stance == "question":
        if candidate_facts:
            fact = agent.s.node(candidate_facts[0])["attrs"]
            entity = str(fact.get("entity_key") or "that item").title()
            quantity = int(float(fact.get("quantity") or 0))
            unit = str(fact.get("unit") or "items")
            unit_surface = (unit if quantity == 1 or unit.endswith("s")
                            else unit + "s")
            relation = str(fact.get("relation_key") or "")
            relation_label = ("sleeping capacity" if relation.startswith("capacity:")
                              else f"a count of {unit}s")
            source = str(attrs.get("relation_claim_reported_source") or "the note")
            source_label = ("The notes" if source.casefold() in {
                "the note", "the notes"} else source.capitalize())
            surface = (
                f"{source_label} report {entity} at {quantity} {unit_surface}, "
                f"but that doesn't confirm what '{alias}' means. Does the group "
                f"use it for {relation_label}? If so, could you give another "
                "distinct example from a different item?")
            clarification_basis = "candidate_quantity_requires_alias_confirmation"
        else:
            surface = (f"I don't have a grounded meaning for '{alias}' yet. "
                       "Are you asking about a confirmed use, or suggesting one?")
            clarification_basis = "alias_question_without_quantity_candidate"
        kind = "useful_nonanswer"
    elif stance == "uncertainty":
        if candidate_facts:
            fact = agent.s.node(candidate_facts[0])["attrs"]
            entity = str(fact.get("entity_key") or "that item").title()
            quantity = int(float(fact.get("quantity") or 0))
            unit = str(fact.get("unit") or "items")
            unit_surface = (unit if quantity == 1 or unit.endswith("s")
                            else unit + "s")
            source = str(attrs.get("relation_claim_reported_source") or "the notes")
            source_label = ("The notes" if source.casefold() in {
                "the note", "the notes", "the notes i have"}
                else source.capitalize())
            surface = (
                f"{source_label} give {entity} as {quantity} {unit_surface}, "
                f"but I can't tell whether '{alias}' names that capacity. "
                "Can you confirm it and give a separate example with another item?")
            clarification_basis = "uncertain_alias_with_attributed_quantity"
        else:
            surface = (f"I'll leave '{alias}' unresolved for now. "
                       "Could you give a direct example or tell me who can confirm it?")
        kind = "useful_nonanswer"
    elif stance == "hypothesis":
        surface = (f"I can keep '{alias}' as a hypothesis, not a learned meaning. "
                   "What observation would check it?")
        kind = "useful_nonanswer"
    elif stance == "reported_speech":
        source = str(attrs.get("relation_claim_reported_source") or "someone")
        if candidate_facts:
            fact = agent.s.node(candidate_facts[0])["attrs"]
            entity = str(fact.get("entity_key") or "that item").title()
            quantity = int(float(fact.get("quantity") or 0))
            unit = str(fact.get("unit") or "items")
            unit_surface = (unit if quantity == 1 or unit.endswith("s")
                            else unit + "s")
            relation = str(fact.get("relation_key") or "")
            relation_label = ("sleeping capacity" if relation.startswith("capacity:")
                              else f"a count of {unit}s")
            surface = (
                f"You report that {source} uses '{alias}' for {relation_label}; "
                f"the note also gives {entity} as {quantity} {unit_surface}. "
                "Can you give a separate example with a different item, or "
                "should I leave the meaning provisional?")
            clarification_basis = "reported_alias_and_candidate_quantity_need_independent_example"
        else:
            surface = (f"That is reported speech about '{alias}'. Who was the source, "
                       "and can we get a direct or checked example?")
        kind = "useful_nonanswer"
    else:
        surface = (f"I have conflicting evidence around '{alias}'. What source "
                   "verified this correction, and which earlier claim does it replace?")
        kind = "useful_nonanswer"
    plan = agent.s.add_node("DialogueRelationClarificationPlan", {
        "schema": "dialogue_relation_clarification.v1",
        "status": "selected",
        "claim_stance": stance,
        "alias": alias,
        "source_message_id": int(message.value),
        "reported_source": attrs.get("relation_claim_reported_source", ""),
        "clarification_basis": clarification_basis,
        "clarification_kind": kind,
    })
    agent.inner.add_edge_unchecked(
        message, "has_relation_claim_clarification", plan)
    if continued_from is not None:
        agent.inner.set_attr(
            plan, "continued_from_message_id",
            int(agent.s.node(continued_from)["attrs"].get("source_message_id", -1)))
        agent.inner.add_edge_unchecked(
            plan, "continues_relation_clarification", continued_from)
    for evidence in candidate_evidence:
        agent.inner.add_edge_unchecked(plan, "based_on_relation_evidence", evidence)
    agent.inner.set_attr(message, "communication_route",
                         "relation_claim_stance_clarification")
    agent.inner.set_attr(message, "relation_claim_clarification_plan_id",
                         int(plan.value))
    agent._form_reply_intent_for_text("ask", surface)
    return agent._finish_turn_reply(message, surface, source="agent")
